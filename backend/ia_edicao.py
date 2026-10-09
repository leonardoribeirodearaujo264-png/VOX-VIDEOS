"""A IA editando o video sozinha.

Ela recebe a TRANSCRICAO com tempo palavra a palavra e devolve um plano de
edicao: o que cortar, qual estilo de legenda, onde entra cada icone, se liga
zoom, se tira silencio. Depois o plano passa por validacao e so entao vai
para a tela, para a pessoa aprovar.

Por que a transcricao e nao o video: o que decide uma edicao de corte falado
e o TEXTO e o TEMPO -- onde a frase forte comeca, onde a pessoa se enrolou,
quando ela fala de prazo (e cabe um relogio na tela). Mandar quadros exigiria
visao, custaria muito mais e nao responderia melhor essas perguntas.

=== NADA AQUI E APLICADO AS CEGAS ===

Tudo que o modelo devolve atravessa `validar_plano`. Nao e desconfianca
teatral: o custo do erro cai no arquivo final. Um "manter" invertido corta o
video inteiro; um "tamanho": 9000 quebra o render depois de 20 minutos de
recorte. As travas que importam:

  * trecho fora de [0, duracao] e descartado;
  * trecho com fim <= inicio e descartado;
  * trechos que se sobrepoem sao fundidos, senao o ffmpeg repetiria o pedaco
    comum;
  * se o plano mantiver menos de 25% do video, os cortes sao RECUSADOS
    inteiros -- modelo confuso costuma devolver um unico trecho minusculo, e
    isso apagaria a gravacao da pessoa;
  * icone que nao existe em disco e descartado;
  * numero fora de faixa e preso na faixa, nao rejeitado -- o pedido tinha
    sentido, so a escala estava errada.

Quem aprova e a pessoa: o endpoint devolve o plano e a explicacao; gravar e
outra chamada.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402

import elementos  # noqa: E402
import ia  # noqa: E402

MAX_ELEMENTOS = 8          # mais que isso polui a tela, nao ajuda
MIN_FRACAO_MANTIDA = 0.25  # o plano nao pode engolir o video

# Quanto de fala vai em CADA chamada ao modelo, em segundos de video.
#
# === POR QUE POR TRECHO, E NAO TUDO DE UMA VEZ ===
#
# A primeira versao mandava a transcricao inteira num pedido so, com
# `transcricao_compacta(palavras, limite=1500)`. Em video curto isso esta
# certo e e mais barato. Em video longo tem dois problemas, os dois
# medidos num arquivo de 30 minutos:
#
#   1. CORTE SILENCIOSO NA ENTRADA. 1500 PALAVRAS nao sao 1500 tokens:
#      sao umas 14 minutos de fala. O modelo recebia a primeira metade do
#      video e nunca soube que havia uma segunda. O plano voltava sem
#      nenhum corte depois dos 14 minutos -- e nada na tela dizia que
#      metade do video nao tinha sido analisada. Esse era o pior dos dois:
#      nao falhava, mentia.
#   2. TETO NA SAIDA. `max_tokens=3000` para um plano que, num video de 30
#      minutos, tem dezenas de pares em "manter". Batendo no teto, o JSON
#      volta cortado no meio e a resposta inteira e perdida com "A IA
#      respondeu num formato que nao consegui ler".
#
# 7 minutos por chamada resolve os dois: a entrada de cada pedido fica em
# torno de 1000 palavras (o modelo le o trecho TODO), e a saida de cada
# pedido e um plano de 7 minutos, que sobra em 1500 tokens. Um video de 30
# minutos vira 5 chamadas de trecho mais uma de consolidacao.
#
# Video curto nao paga nada disso: abaixo de um trecho, continua sendo uma
# chamada so, com o mesmo prompt de antes.
SEGMENTO_S = 420.0

VERSAO_PROMPT = 2          # muda junto com os prompts: invalida o cache


# ------------------------------------------------------------- catalogo ----
def estilos_validos() -> set[str]:
    """Lido do disco, nao de uma lista escrita a mao que envelhece."""
    try:
        return {p.stem for p in caminhos.PRESETS_LEGENDA.glob("*.json")
                if not p.stem.startswith("_")}
    except OSError:
        return set()


def _catalogo_icones() -> str:
    """Icone: termos-de-busca -- para o modelo escolher pelo significado."""
    linhas = []
    for cat in elementos.catalogo():
        itens = ", ".join("%s (%s)" % (i["id"], i["busca"])
                          for i in cat["itens"])
        linhas.append("%s: %s" % (cat["nome"], itens))
    return "\n".join(linhas)


def frases_com_tempo(palavras: list[dict]) -> list[tuple[float, float, str]]:
    """A fala agrupada em frases, cada uma com inicio e fim.

    Uma linha por palavra gastaria tokens a toa. Agrupamos por frase, com o
    tempo de cada uma -- e o que o modelo precisa para dizer "corte de 12,4
    a 14,1". E e tambem a unidade em que o video e dividido em trechos:
    partir no meio de uma frase daria dois pedacos sem sentido.
    """
    fora: list[tuple[float, float, str]] = []
    atual: list[str] = []
    t0 = None
    ultimo_fim = 0.0
    for p in palavras:
        texto = (p.get("text") or "").strip()
        if not texto:
            continue
        if t0 is None:
            t0 = float(p.get("start") or 0.0)
        atual.append(texto)
        ultimo_fim = float(p.get("end") or t0)
        if texto.endswith((".", "!", "?")) or len(atual) >= 14:
            fora.append((t0, ultimo_fim, " ".join(atual)))
            atual, t0 = [], None
    if atual and t0 is not None:
        fora.append((t0, ultimo_fim, " ".join(atual)))
    return fora


def transcricao_compacta(palavras: list[dict], limite: int | None = None) -> str:
    """As frases com marca de tempo, uma por linha.

    `limite` e um teto em NUMERO DE PALAVRAS e nasce desligado. Ele existia
    com 1500 como padrao e cortava metade de um video de 30 minutos sem
    avisar ninguem; quem precisar de teto agora tem de pedir.
    """
    ws = palavras[:limite] if limite else palavras
    return "\n".join("[%.1f-%.1f] %s" % f for f in frases_com_tempo(ws))


def segmentar(palavras: list[dict], alvo: float = SEGMENTO_S) -> list[dict]:
    """Divide a fala em trechos de ~`alvo` segundos, sempre entre frases.

    Devolve [{i, inicio, fim, texto, frases}]. Fala curta devolve UM trecho,
    e ai o caminho de uma chamada so continua valendo.
    """
    frases = frases_com_tempo(palavras)
    if not frases:
        return []
    trechos: list[dict] = []
    atual: list[tuple[float, float, str]] = []
    for f in frases:
        atual.append(f)
        if atual[-1][1] - atual[0][0] >= alvo:
            trechos.append(atual)
            atual = []
    if atual:
        # Resto curto vai junto com o trecho anterior em vez de virar uma
        # chamada ao modelo por 40 segundos de fala.
        if trechos and atual[-1][1] - atual[0][0] < alvo / 3:
            trechos[-1].extend(atual)
        else:
            trechos.append(atual)
    return [{"i": i, "inicio": round(t[0][0], 2), "fim": round(t[-1][1], 2),
             "frases": len(t),
             "texto": "\n".join("[%.1f-%.1f] %s" % f for f in t)}
            for i, t in enumerate(trechos)]


# -------------------------------------------------------------- sistema ----
_SISTEMA = """Você é editor de vídeo vertical para redes sociais (Reels, TikTok, Shorts).
Recebe a transcrição com tempos e devolve UM plano de edição em JSON.

Responda SOMENTE o JSON, sem explicação fora dele e sem cercas de código.

Formato:
{
  "estilo": "<id da lista de estilos>",
  "ajustes": {"cor_destaque": "RRGGBB", "y_pct": 0..100},
  "manter": [[inicio, fim], ...],
  "elementos": [{"icone": "<id>", "t0": seg, "t1": seg,
                 "x": 0.0..1.0, "y": 0.0..1.0, "motivo": "curto"}],
  "auto": {"remover_silencios": bool, "normalizar": bool,
           "reduzir_ruido": bool, "melhorar_voz": bool,
           "zoom_dinamico": bool, "zoom_intensidade": 1.0..1.3},
  "resumo": "duas frases dizendo o que você fez e por quê"
}

Regras:
- "manter" são os trechos que FICAM no vídeo, em ordem e sem sobrepor.
  Corte enrolação, repetição e começo arrastado. Nunca corte no meio de uma
  palavra: use os tempos da transcrição. Mantenha pelo menos metade do
  vídeo, a não ser que haja muita enrolação clara.
- Um elemento só entra quando a fala PEDE: relógio quando fala de prazo,
  balança quando fala de direito, fogo quando a frase é de impacto.
  No máximo {MAX} no vídeo inteiro. Menos é melhor.
- x e y são o centro do ícone, em fração da tela; y=0 é o topo.
  Não ponha ícone sobre o rosto (costuma ficar no meio) nem sobre a legenda
  (parte de baixo). Os cantos de cima são seguros.
- Escolha o estilo pelo assunto: jurídico e sério pedem estilo sóbrio;
  venda e impacto pedem estilo forte.
- y_pct conta do TOPO: 62 é mais alto, 82 é mais baixo.

Estilos disponíveis:
{ESTILOS}

Ícones disponíveis (id e para que servem):
{ICONES}"""


_SISTEMA_TRECHO = """Você é editor de vídeo e está cortando UM TRECHO de um vídeo mais longo.

Responda SOMENTE o JSON, sem explicação fora dele e sem cercas de código.

Formato:
{
  "manter": [[inicio, fim], ...],
  "elementos": [{"icone": "<id>", "t0": seg, "t1": seg,
                 "x": 0.0..1.0, "y": 0.0..1.0, "motivo": "curto"}],
  "nota": "uma frase dizendo do que este trecho fala"
}

Regras:
- Os tempos são os do VÍDEO INTEIRO, como aparecem na transcrição. Não
  recomece do zero e não saia do intervalo deste trecho.
- "manter" são os pedaços que FICAM, em ordem e sem sobrepor. Corte
  enrolação, repetição e falso começo. Nunca corte no meio de uma palavra:
  use os tempos da transcrição.
- Mantenha pelo menos metade deste trecho, a não ser que haja muita
  enrolação clara.
- Ícone só quando a fala PEDE, e no máximo 2 neste trecho. x e y são o
  centro, em fração da tela; y=0 é o topo. Não ponha ícone no meio (rosto)
  nem embaixo (legenda); os cantos de cima são seguros.
- "nota" é para quem vai juntar os trechos depois. Uma frase.

Ícones disponíveis (id e para que servem):
{ICONES}"""


_SISTEMA_GLOBAL = """Você está fechando a edição de um vídeo cujos cortes já foram decididos trecho por trecho.

Falta decidir o que vale para o vídeo INTEIRO. Responda SOMENTE o JSON, sem
explicação fora dele e sem cercas de código.

Formato:
{
  "estilo": "<id da lista de estilos>",
  "ajustes": {"cor_destaque": "RRGGBB", "y_pct": 0..100},
  "auto": {"remover_silencios": bool, "normalizar": bool,
           "reduzir_ruido": bool, "melhorar_voz": bool,
           "zoom_dinamico": bool, "zoom_intensidade": 1.0..1.3},
  "resumo": "duas frases dizendo o que foi feito e por quê"
}

Não devolva "manter" nem "elementos": isso já está decidido.

Regras:
- Escolha o estilo pelo assunto: jurídico e sério pedem estilo sóbrio;
  venda e impacto pedem estilo forte.
- y_pct conta do TOPO: 62 é mais alto, 82 é mais baixo.

Estilos disponíveis:
{ESTILOS}"""


# ------------------------------------------------------------ validacao ----
def _num(v, lo, hi, tipo=float):
    """Preso na faixa. None quando nem numero era."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return tipo(max(lo, min(hi, v)))


_AUTO_BOOL = ("remover_silencios", "normalizar", "reduzir_ruido",
              "melhorar_voz", "zoom_dinamico", "cortar_pontas")

_AUTO_NOME = {
    "remover_silencios": "cortar os silêncios",
    "normalizar": "normalizar o volume",
    "reduzir_ruido": "reduzir ruído",
    "melhorar_voz": "melhorar a voz",
    "zoom_dinamico": "zoom dinâmico",
    "cortar_pontas": "aparar as pontas",
}


def validar_plano(bruto: dict, duracao: float) -> tuple[dict, list[str]]:
    """Filtra o plano do modelo. Devolve (plano limpo, o que foi aceito)."""
    plano: dict = {}
    diz: list[str] = []

    # ---- estilo ----
    est = bruto.get("estilo")
    if isinstance(est, str) and est in estilos_validos():
        plano["estilo"] = est
        diz.append("estilo de legenda: %s" % est)

    # ---- ajustes da legenda ----
    aj = bruto.get("ajustes")
    if isinstance(aj, dict):
        limpo = {}
        cor = aj.get("cor_destaque")
        if isinstance(cor, str):
            h = cor.lstrip("#").upper()
            if re.fullmatch(r"[0-9A-F]{6}", h):
                limpo["cor_destaque"] = h
                diz.append("palavra em destaque na cor #%s" % h)
        y = _num(aj.get("y_pct"), 0, 100, int)
        if y is not None:
            limpo["y_pct"] = y
            diz.append("legenda na altura %d%%" % y)
        if limpo:
            plano["ajustes"] = limpo

    # ---- cortes ----
    brutos: list[list[float]] = []
    for par in (bruto.get("manter") or []):
        if not (isinstance(par, (list, tuple)) and len(par) == 2):
            continue
        a = _num(par[0], 0.0, duracao)
        b = _num(par[1], 0.0, duracao)
        if a is None or b is None or b - a < 0.15:
            continue
        brutos.append([round(a, 3), round(b, 3)])
    brutos.sort()
    fundidos: list[list[float]] = []
    for a, b in brutos:
        if fundidos and a <= fundidos[-1][1]:
            fundidos[-1][1] = max(fundidos[-1][1], b)
        else:
            fundidos.append([a, b])
    total = sum(b - a for a, b in fundidos)
    if fundidos and duracao > 0 and total / duracao >= MIN_FRACAO_MANTIDA:
        plano["manter"] = fundidos
        cortado = duracao - total
        if cortado > 0.3:
            diz.append("corta %.1fs de %.1fs — fica %.1fs em %d trecho%s"
                       % (cortado, duracao, total, len(fundidos),
                          "s" if len(fundidos) > 1 else ""))
    elif fundidos:
        diz.append("ignorei os cortes propostos: sobrariam só %.0f%% do vídeo"
                   % (100 * total / max(duracao, 0.001)))

    # ---- elementos ----
    tem = elementos.disponiveis()
    lista: list[dict] = []
    for el in (bruto.get("elementos") or []):
        if len(lista) >= MAX_ELEMENTOS or not isinstance(el, dict):
            continue
        icone = el.get("icone")
        if not isinstance(icone, str) or icone not in tem:
            continue
        t0 = _num(el.get("t0"), 0.0, duracao)
        t1 = _num(el.get("t1"), 0.0, duracao)
        if t0 is None or t1 is None or t1 - t0 < 0.3:
            continue
        x = _num(el.get("x"), 0.05, 0.95)
        y = _num(el.get("y"), 0.05, 0.95)
        novo = {**elementos.ELEMENTO_PADRAO, "id": "ia%d" % len(lista),
                "icone": icone, "t0": round(t0, 2), "t1": round(t1, 2),
                "x": round(x if x is not None else 0.78, 3),
                "y": round(y if y is not None else 0.22, 3)}
        lista.append(novo)
        motivo = el.get("motivo")
        diz.append("ícone %s de %.1fs a %.1fs%s"
                   % (icone, novo["t0"], novo["t1"],
                      (" — %s" % str(motivo)[:60]) if motivo else ""))
    if lista:
        plano["elementos"] = lista

    # ---- ajustes automaticos ----
    au = bruto.get("auto")
    if isinstance(au, dict):
        limpo = {}
        for k in _AUTO_BOOL:
            if isinstance(au.get(k), bool):
                limpo[k] = au[k]
                diz.append("%s: %s" % (_AUTO_NOME[k],
                                       "sim" if au[k] else "não"))
        z = _num(au.get("zoom_intensidade"), 1.0, 1.3)
        if z is not None:
            limpo["zoom_intensidade"] = round(z, 3)
        s = _num(au.get("silencio_minimo"), 0.2, 3.0)
        if s is not None:
            limpo["silencio_minimo"] = round(s, 2)
        if limpo:
            plano["auto"] = limpo

    resumo = bruto.get("resumo")
    if isinstance(resumo, str) and resumo.strip():
        plano["resumo"] = resumo.strip()[:400]

    return plano, diz


# --------------------------------------------------------------- fachada ---
def _so_json(texto: str) -> dict:
    """O modelo as vezes cerca com ```json apesar da instrucao."""
    t = (texto or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-z]*\s*|\s*```$", "", t).strip()
    try:
        d = json.loads(t or "{}")
    except ValueError:
        raise ia.ErroIA(
            "A IA respondeu num formato que não consegui ler.",
            acao="Tente de novo. Se repetir, avise o suporte.",
            codigo="json_invalido")
    return d if isinstance(d, dict) else {}


def _soma_uso(usos: list[dict]) -> dict:
    """Uma linha de custo para o conjunto das chamadas.

    Com analise por trecho o plano deixa de ser uma chamada: sao N+1. Quem
    olha a tela de consumo precisa ver o total do PEDIDO, nao a ultima
    chamada dele.
    """
    ent = sum(int(u.get("tokens_entrada") or 0) for u in usos)
    sai = sum(int(u.get("tokens_saida") or 0) for u in usos)
    custos = [u.get("custo") for u in usos if u.get("custo") is not None]
    return {"modelo": usos[0]["modelo"] if usos else "",
            "chamadas": len(usos),
            "tokens_entrada": ent, "tokens_saida": sai,
            "segundos": round(sum(float(u.get("segundos") or 0)
                                  for u in usos), 2),
            "custo": round(sum(custos), 6) if custos else None}


def _chave_trecho(trecho: dict, formato: str) -> str:
    cru = "%d|%s|%s|%s" % (VERSAO_PROMPT, formato, trecho["texto"],
                           MAX_ELEMENTOS)
    return hashlib.sha256(cru.encode("utf-8")).hexdigest()[:16]


def planejar_trecho(trecho: dict, formato: str, duracao: float,
                    total: int, cache: Path | None = None) -> tuple[dict, dict | None]:
    """Cortes e icones de UM trecho. Devolve (bruto, uso) -- uso None se veio do cache.

    O cache e por trecho, e nao por video, de proposito: se a pessoa fechar
    o app na terceira de cinco chamadas, a volta paga duas, nao cinco. Num
    video de 30 minutos isso e a diferenca entre refazer o pedido e
    refazer so o que falta.
    """
    chave = _chave_trecho(trecho, formato)
    arq = (cache / ("trecho_%s.json" % chave)) if cache else None
    if arq is not None and arq.exists():
        try:
            return json.loads(arq.read_text(encoding="utf-8")), None
        except (OSError, ValueError):
            arq.unlink(missing_ok=True)

    sistema = _SISTEMA_TRECHO.replace("{ICONES}", _catalogo_icones())
    pedido = ("Vídeo de %.1f segundos no total, formato %s.\n"
              "Este é o trecho %d de %d, de %.1fs a %.1fs.\n\n"
              "Transcrição do trecho:\n%s"
              % (duracao, formato, trecho["i"] + 1, total,
                 trecho["inicio"], trecho["fim"], trecho["texto"]))
    # 1500 basta para o plano de 7 minutos de fala e nao deixa o modelo
    # escrever um JSON que vai ser cortado no meio.
    r = ia.responder(pedido, sistema=sistema, max_tokens=1500)
    bruto = _so_json(r.texto)
    if arq is not None:
        try:
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(json.dumps(bruto, ensure_ascii=False),
                           encoding="utf-8")
        except OSError:
            pass          # cache e conveniencia
    return bruto, r.resumo()


def _pares_no_trecho(bruto: dict, a: float, b: float) -> list[list[float]]:
    """Os "manter" deste trecho, presos ao intervalo dele.

    Um trecho nao pode decidir nada fora da sua janela: se o modelo se
    confundir e devolver [0, duracao], sem este corte ele apagaria as
    decisoes de todos os outros trechos.
    """
    fora: list[list[float]] = []
    for par in (bruto.get("manter") or []):
        if not (isinstance(par, (list, tuple)) and len(par) == 2):
            continue
        x = _num(par[0], a, b)
        y = _num(par[1], a, b)
        if x is None or y is None or y - x < 0.15:
            continue
        fora.append([round(x, 3), round(y, 3)])
    return fora


# Buraco entre dois "manter" vizinhos que NAO e uma decisao de edicao.
#
# Os trechos emendam onde uma frase acaba e a seguinte comeca, e entre as
# duas ha o silencio natural da fala -- uns poucos centesimos. Sem colar,
# cada emenda de trecho virava um corte de 40ms no video final: um estalo
# em cada fronteira, num lugar onde ninguem pediu corte nenhum.
COLA_EMENDA = 0.25


def _colar_quase_juntos(pares: list[list[float]],
                        tol: float = COLA_EMENDA) -> list[list[float]]:
    """Junta "manter" vizinhos separados por menos de `tol`."""
    fora: list[list[float]] = []
    for a, b in sorted(pares):
        if fora and a - fora[-1][1] <= tol:
            fora[-1][1] = max(fora[-1][1], b)
        else:
            fora.append([a, b])
    return fora


def planejar(projeto: dict, palavras: list[dict], cache: Path | None = None,
             aoandar=None, cancelado=None) -> dict:
    """Plano de edicao completo para este video.

    Fala curta: uma chamada, como sempre foi. Fala longa: uma chamada por
    trecho de ~7 minutos mais uma de consolidacao -- ver SEGMENTO_S.

    Devolve {plano, entendido, resumo, uso}. Nao grava nada.
    """
    duracao = float((projeto.get("video") or {}).get("duracao") or 0)
    if duracao <= 0:
        raise ia.ErroIA("Este projeto não tem duração conhecida.",
                        acao="Importe o vídeo de novo.", codigo="sem_duracao")
    if not palavras:
        raise ia.ErroIA("Ainda não há transcrição deste vídeo.",
                        acao="Rode a transcrição antes de pedir a edição "
                             "automática.", codigo="sem_transcricao")

    formato = projeto.get("formato") or "9:16"
    trechos = segmentar(palavras)
    if len(trechos) <= 1:
        return _planejar_de_uma_vez(projeto, palavras, duracao, formato)

    def andar(feito: int, total: int, msg: str) -> None:
        if aoandar is not None:
            aoandar({"trecho": feito, "trechos": total, "mensagem": msg})

    usos: list[dict] = []
    manter: list[list[float]] = []
    elementos: list[dict] = []
    notas: list[str] = []
    vazios: list[int] = []      # trechos sem corte proposto
    falhos: list[int] = []      # trechos em que a chamada falhou
    andar(0, len(trechos) + 1, "analisando %d trechos" % len(trechos))
    for trecho in trechos:
        if cancelado is not None and cancelado():
            raise ia.ErroIA(
                "Análise cancelada.",
                acao="Os trechos já analisados ficaram guardados: pedir de "
                     "novo retoma de onde parou.", codigo="cancelado")
        try:
            bruto, uso = planejar_trecho(trecho, formato, duracao,
                                         len(trechos), cache)
        except ia.ErroIA as e:
            # Um trecho que falha NAO pode derrubar a analise inteira: as
            # outras chamadas ja foram pagas. O trecho fica inteiro, o que
            # e o pior que pode acontecer e ainda e correto: nada se perde.
            if e.codigo not in ("json_invalido", "timeout", "429", "500",
                                "502", "503", "529"):
                raise
            bruto, uso = {}, None
            falhos.append(trecho["i"] + 1)
        if uso:
            usos.append(uso)
        pares = _pares_no_trecho(bruto, trecho["inicio"], trecho["fim"])
        if not pares:
            # "manter" e o que FICA. Trecho vazio nao e "nao decidi": e
            # "apague estes minutos". Sem esta linha, um trecho em que o
            # modelo se confundisse sumia do video final -- e a validacao
            # nao teria como saber, porque o plano chegaria coerente.
            pares = [[trecho["inicio"], trecho["fim"]]]
            if trecho["i"] + 1 not in falhos:
                vazios.append(trecho["i"] + 1)
        manter.extend(pares)
        for el in (bruto.get("elementos") or [])[:2]:
            if isinstance(el, dict):
                elementos.append(el)
        nota = bruto.get("nota")
        if isinstance(nota, str) and nota.strip():
            notas.append("%.0fs-%.0fs: %s" % (trecho["inicio"], trecho["fim"],
                                              nota.strip()[:160]))
        andar(trecho["i"] + 1, len(trechos) + 1,
              "trecho %d de %d analisado" % (trecho["i"] + 1, len(trechos)))

    # ---- consolidacao: uma chamada so, sobre o resumo dos trechos ----
    andar(len(trechos), len(trechos) + 1, "fechando o estilo e o tratamento")
    sistema = _SISTEMA_GLOBAL.replace(
        "{ESTILOS}", ", ".join(sorted(estilos_validos())))
    pedido = ("Vídeo de %.1f segundos, formato %s, analisado em %d trechos.\n\n"
              "Do que fala cada trecho:\n%s\n\n"
              "Cortes já decididos: %d pedaços, %.1fs no total."
              % (duracao, formato, len(trechos), "\n".join(notas) or "(sem nota)",
                 len(manter), sum(b - a for a, b in manter)))
    rg = ia.responder(pedido, sistema=sistema, max_tokens=800)
    global_bruto = _so_json(rg.texto)
    usos.append(rg.resumo())

    # Tudo passa pela MESMA validacao de sempre: e la que esta a trava dos
    # 25%, a fusao dos trechos que se sobrepoem e o teto de elementos.
    bruto = {**global_bruto, "manter": _colar_quase_juntos(manter),
             "elementos": elementos}
    plano, diz = validar_plano(bruto, duracao)
    diz.insert(0, "analisei o vídeo em %d trechos de até %.0f min"
                  % (len(trechos), SEGMENTO_S / 60.0))
    # Dito na tela, e nao so no log: o cliente precisa saber que parte do
    # video nao foi mexida, para conferir essa parte na mao.
    if falhos:
        diz.append("trecho%s %s: a IA não respondeu, mantive inteiro"
                   % ("s" if len(falhos) > 1 else "",
                      ", ".join(str(x) for x in falhos)))
    if vazios:
        diz.append("trecho%s %s: nada a cortar"
                   % ("s" if len(vazios) > 1 else "",
                      ", ".join(str(x) for x in vazios)))
    return {"plano": plano, "entendido": diz,
            "resumo": plano.pop("resumo", ""),
            "uso": _soma_uso(usos), "trechos": len(trechos),
            "trechos_mantidos_inteiros": sorted(set(falhos) | set(vazios))}


def _planejar_de_uma_vez(projeto: dict, palavras: list[dict], duracao: float,
                         formato: str) -> dict:
    """O caminho de video curto: um pedido, um plano. Mais barato."""
    sistema = (_SISTEMA
               .replace("{MAX}", str(MAX_ELEMENTOS))
               .replace("{ESTILOS}", ", ".join(sorted(estilos_validos())))
               .replace("{ICONES}", _catalogo_icones()))
    pedido = ("Vídeo de %.1f segundos, formato %s.\n\nTranscrição:\n%s"
              % (duracao, formato, transcricao_compacta(palavras)))
    r = ia.responder(pedido, sistema=sistema, max_tokens=3000)
    plano, diz = validar_plano(_so_json(r.texto), duracao)
    return {"plano": plano, "entendido": diz,
            "resumo": plano.pop("resumo", ""), "uso": _soma_uso([r.resumo()]),
            "trechos": 1}


def plano_para_projeto(plano: dict, projeto: dict) -> dict:
    """Traduz o plano validado para os campos que o projeto entende.

    `manter` vira a lista de `cortes` do projeto: trechos que FICAM, com id
    proprio, no mesmo formato que a timeline ja usa quando a pessoa corta na
    mao. Assim a edicao da IA fica visivel e editavel na timeline, em vez de
    ser uma caixa-preta que so o render conhece.
    """
    patch: dict = {}
    if "estilo" in plano:
        patch.setdefault("legenda", {})["estilo"] = plano["estilo"]
        patch["legenda"]["ajustes"] = plano.get("ajustes", {})
        patch["legenda"]["ativa"] = True
    elif "ajustes" in plano:
        patch.setdefault("legenda", {})["ajustes"] = plano["ajustes"]
    if "manter" in plano:
        patch["cortes"] = [
            {"id": "ia%d" % i, "inicio": a, "fim": b, "ativo": True}
            for i, (a, b) in enumerate(plano["manter"])]
    if "elementos" in plano:
        patch["elementos"] = plano["elementos"]
    if "auto" in plano:
        patch["auto"] = plano["auto"]
    return patch


# --------------------------------------- caixa de pedido em texto livre ----
_SISTEMA_PEDIDO = """Você converte um pedido de edição de vídeo, em português, num JSON.

Responda SOMENTE o JSON, sem explicação e sem cercas de código.
Inclua apenas os campos que o pedido realmente mencionou.

Mesmo formato do plano de edição:
{"estilo":..., "ajustes":{"cor_destaque":"RRGGBB","y_pct":0..100},
 "elementos":[...], "auto":{...}, "resumo":"o que você entendeu"}

Não invente cortes ("manter") a não ser que o pedido fale de cortar trechos.

Estilos disponíveis:
{ESTILOS}

Ícones disponíveis:
{ICONES}"""


def interpretar_pedido(texto: str, projeto: dict) -> dict:
    """A caixa de prompt, agora com modelo de verdade."""
    duracao = float((projeto.get("video") or {}).get("duracao") or 0)
    sistema = (_SISTEMA_PEDIDO
               .replace("{ESTILOS}", ", ".join(sorted(estilos_validos())))
               .replace("{ICONES}", _catalogo_icones()))
    atual = {"legenda": projeto.get("legenda") or {},
             "auto": projeto.get("auto") or {}}
    pedido = ("Configuração atual (não repita o que já está assim):\n"
              + json.dumps(atual, ensure_ascii=False)
              + "\n\nPedido: " + texto)
    r = ia.responder(pedido, sistema=sistema, max_tokens=1200)
    plano, diz = validar_plano(_so_json(r.texto), duracao or 1e6)
    return {"plano": plano, "entendido": diz,
            "resumo": plano.pop("resumo", ""), "uso": r.resumo()}
