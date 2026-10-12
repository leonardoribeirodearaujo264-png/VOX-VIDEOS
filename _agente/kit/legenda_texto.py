"""Correcao do TEXTO da legenda antes de queimar (erros de transcricao).

O Whisper `small` erra palavras em portugues, principalmente quando junta
ou separa silabas: a fala "saida temporaria" vira as palavras "sai" "da"
"temporarias" e a legenda queima "SAI DA TEMPORARIAS". O agente le a
transcricao, lista os erros obvios e grava no edicao.json:

    "correcoes": [{"de": "saí da temporárias", "para": "saída temporária"}]

Este modulo aplica essas correcoes nas palavras (com tempo) que viram a
legenda, e sugere as correcoes mais frequentes (`vox corrigir`).

Regras:
- a busca ignora maiusculas, acentos e pontuacao; troca so palavras
  consecutivas inteiras (nunca pedaco de palavra);
- o tempo do trecho original e dividido entre as palavras novas,
  proporcional ao tamanho de cada uma; o inicio e o fim do trecho ficam;
- a pontuacao do fim da ultima palavra original (e do comeco da primeira)
  continua; as chaves extras da primeira palavra (ex.: "destaque") vao para
  as palavras novas;
- correcao que nao encontrou nada vira nota (nunca some calada);
- REGRA JURIDICA: numero nao se corrige. Se `de` ou `para` tem algarismo e
  os numeros dos dois nao sao iguais, a correcao e recusada com nota (numero,
  data, artigo: quem confirma e a pessoa).

Python puro, sem dependencias.
"""
from __future__ import annotations

import copy
import re
import unicodedata

__all__ = ["normalizar", "aplicar_correcoes", "sugerir_correcoes",
           "texto_sugestoes"]

# pontuacao que fica grudada na palavra (comeco e fim)
_PONT_FIM = re.compile(r"[\.,;:!\?…\"'”’»\)\]]+$")
_PONT_INICIO = re.compile(r"^[\"'“‘«\(\[¿¡]+")
_DIGITOS = re.compile(r"\d+")


def normalizar(texto: str) -> str:
    """Forma de comparar: minusculas, sem acento, so letras e algarismos."""
    sem_acento = unicodedata.normalize("NFD", str(texto or ""))
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return "".join(c for c in sem_acento.lower() if c.isalnum())


def _tokens(frase: str) -> list[str]:
    """Palavras normalizadas de uma frase ("semi -aberto" -> semi, aberto)."""
    return [n for n in (normalizar(p) for p in str(frase or "").split()) if n]


def _numeros(frase: str) -> list[str]:
    return _DIGITOS.findall(str(frase or ""))


def _seg(t: float) -> str:
    return f"{float(t):.2f}".replace(".", ",") + " s"


def _achar(words: list[dict], alvo: list[str], inicio: int) -> tuple[int, int] | None:
    """Primeira sequencia de palavras a partir de `inicio` que bate com `alvo`.

    Devolve (i, j) com j exclusivo. Palavra que e so pontuacao ("-") no meio
    da sequencia e engolida junto (ex.: "semi" "-" "aberto").
    """
    n = len(words)
    norm = [normalizar(w.get("text", "")) for w in words]
    for i in range(inicio, n):
        if norm[i] != alvo[0]:
            continue
        k, j = 1, i + 1
        while k < len(alvo) and j < n:
            if norm[j] == "":
                j += 1
                continue
            if norm[j] != alvo[k]:
                break
            k += 1
            j += 1
        if k == len(alvo):
            return i, j
    return None


def _capitalizar_como(original: str, novo: str) -> str:
    """Mantem a maiuscula inicial da palavra original (comeco de frase)."""
    letra = next((c for c in original if c.isalpha()), "")
    if letra and letra.isupper() and novo[:1].islower():
        return novo[:1].upper() + novo[1:]
    return novo


def _substituir(trecho: list[dict], para: str) -> list[dict]:
    """Palavras novas no lugar de `trecho`, dividindo o tempo dele."""
    primeira, ultima = trecho[0], trecho[-1]
    t0 = float(primeira.get("start", 0.0))
    t1 = float(ultima.get("end", t0))
    if t1 < t0:
        t1 = t0
    novas_txt = str(para).split()
    novas_txt[0] = _capitalizar_como(str(primeira.get("text", "")), novas_txt[0])

    # pontuacao: a do comeco da primeira e a do fim da ultima continuam,
    # a nao ser que o `para` ja traga a sua
    ini = _PONT_INICIO.search(str(primeira.get("text", "")).strip())
    if ini and not _PONT_INICIO.search(novas_txt[0]):
        novas_txt[0] = ini.group(0) + novas_txt[0]
    fim = _PONT_FIM.search(str(ultima.get("text", "")).strip())
    if fim and not _PONT_FIM.search(novas_txt[-1]):
        novas_txt[-1] = novas_txt[-1] + fim.group(0)

    extras = {k: copy.deepcopy(v) for k, v in primeira.items()
              if k not in ("text", "start", "end")}
    pesos = [max(1, len(normalizar(t))) for t in novas_txt]
    total = float(sum(pesos))
    saida, acum = [], t0
    for idx, (txt, peso) in enumerate(zip(novas_txt, pesos)):
        fim_w = t1 if idx == len(novas_txt) - 1 else acum + (t1 - t0) * peso / total
        w = dict(copy.deepcopy(extras))
        w["text"] = txt
        w["start"] = round(acum, 3)
        w["end"] = round(fim_w, 3)
        saida.append(w)
        acum = fim_w
    return saida


def aplicar_correcoes(words: list[dict], correcoes: list[dict]) -> tuple[list[dict], list[str]]:
    """Aplica as correcoes do edicao.json nas palavras da legenda.

    `words`: [{"text", "start", "end", ...}] (nao e alterada; volta copia).
    `correcoes`: [{"de": "saí da temporárias", "para": "saída temporária"}].
    Devolve (palavras novas, notas legiveis). Toda correcao gera nota:
    aplicada (com quantas vezes e onde), nao encontrada ou recusada.
    """
    atuais = [copy.deepcopy(w) for w in (words or [])]
    notas: list[str] = []
    if not correcoes:
        return atuais, notas
    if not isinstance(correcoes, list):
        return atuais, ["correcoes ignoradas: o campo precisa ser uma lista de {\"de\", \"para\"}"]

    for c in correcoes:
        if not isinstance(c, dict):
            notas.append(f"correção recusada: {c!r} não é {{\"de\": ..., \"para\": ...}}")
            continue
        de = str(c.get("de") or "").strip()
        para = str(c.get("para") or "").strip()
        rotulo = f"correção \"{de}\" → \"{para}\""
        alvo = _tokens(de)
        if not alvo or not _tokens(para):
            notas.append(f"{rotulo} recusada: \"de\" e \"para\" precisam ter palavras")
            continue
        if (_numeros(de) or _numeros(para)) and _numeros(de) != _numeros(para):
            notas.append(f"{rotulo} recusada: mexe em número (artigo, data, prazo, valor). "
                         "Número não se corrige na legenda; confirme com a pessoa.")
            continue
        if alvo == _tokens(para) and de.split() == para.split():
            notas.append(f"{rotulo} ignorada: \"de\" e \"para\" são iguais")
            continue

        tempos: list[float] = []
        i = 0
        while True:
            achou = _achar(atuais, alvo, i)
            if not achou:
                break
            a, b = achou
            novas = _substituir(atuais[a:b], para)
            tempos.append(float(atuais[a].get("start", 0.0)))
            atuais[a:b] = novas
            i = a + len(novas)
        if tempos:
            onde = ", ".join(_seg(t) for t in tempos[:5]) + (" …" if len(tempos) > 5 else "")
            vezes = "1 vez" if len(tempos) == 1 else f"{len(tempos)} vezes"
            notas.append(f"{rotulo} aplicada {vezes} (em {onde})")
        else:
            notas.append(f"{rotulo} NÃO encontrada na transcrição: nada mudou. "
                         "Confira o texto exato com `vox transcricao --palavras`.")
    return atuais, notas


# ---------------------------------------------------------------- sugestoes

def _texto_limpo(w: dict) -> str:
    """Texto da palavra sem a pontuacao das pontas (para montar o `de`)."""
    t = str(w.get("text", "")).strip()
    t = _PONT_FIM.sub("", _PONT_INICIO.sub("", t))
    return t


def sugerir_correcoes(words: list[dict]) -> list[dict]:
    """Erros frequentes do Whisper em pt-BR, so os que nao deixam duvida.

    Nao aplica nada: devolve [{"de", "para", "motivo", "t", "ocorrencias"}]
    para o agente conferir e copiar para `correcoes` do edicao.json.
    """
    words = list(words or [])
    norm = [normalizar(w.get("text", "")) for w in words]
    achados: dict[tuple[str, str], dict] = {}

    def anotar(i: int, j: int, para: str, motivo: str) -> None:
        de = " ".join(t for t in (_texto_limpo(w) for w in words[i:j]) if t)
        chave = (normalizar(de) + "|" + " ".join(de.lower().split()), para)
        if chave in achados:
            achados[chave]["ocorrencias"] += 1
            return
        achados[chave] = {"de": de, "para": para, "motivo": motivo,
                          "t": round(float(words[i].get("start", 0.0)), 2),
                          "ocorrencias": 1}

    def proximo(j: int) -> int:
        """Pula palavras que sao so pontuacao ("-")."""
        while j < len(words) and norm[j] == "":
            j += 1
        return j

    for i, n in enumerate(norm):
        # "saí da temporária(s)" / "saí das temporárias" -> "saída(s) temporária(s)"
        if n == "sai":
            j = proximo(i + 1)
            k = proximo(j + 1)
            if j < len(words) and k < len(words) and norm[j] in ("da", "das") \
                    and norm[k] in ("temporaria", "temporarias"):
                plural = norm[k] == "temporarias" or norm[j] == "das"
                para = "saídas temporárias" if plural else "saída temporária"
                anotar(i, k + 1, para,
                       "o Whisper separa \"saída\" em \"saí da\" (saidinha / saída "
                       "temporária). Confira no áudio se é singular ou plural.")
                continue
        # "semi -aberto", "semi- aberto", "semi - aberto", "semi aberto" -> "semiaberto"
        if n == "semi":
            j = proximo(i + 1)
            if j < len(words) and norm[j] in ("aberto", "aberta", "abertos", "abertas"):
                anotar(i, j + 1, "semi" + norm[j],
                       "regime semiaberto se escreve junto; o Whisper separa em duas palavras")
                continue
    return list(achados.values())


def texto_sugestoes(sugestoes: list[dict]) -> str:
    """Texto para o terminal (`vox corrigir`)."""
    if not sugestoes:
        return ("Nenhum erro frequente de transcrição encontrado. Leia a transcrição "
                "mesmo assim: nomes e termos técnicos o Whisper também erra.")
    linhas = ["Sugestões de correção (confira e copie para \"correcoes\" no edicao.json):"]
    for s in sugestoes:
        vezes = "" if s.get("ocorrencias", 1) == 1 else f" ({s['ocorrencias']} vezes)"
        linhas.append(f"- {_seg(s.get('t', 0.0))}: \"{s['de']}\" → \"{s['para']}\"{vezes}"
                      f" — {s['motivo']}")
    linhas.append("Números, datas, artigos e nomes nunca são corrigidos: avise a pessoa.")
    return "\n".join(linhas)
