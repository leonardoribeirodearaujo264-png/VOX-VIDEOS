"""Explicacoes: paineis explicativos de varias batidas (composicao `Explicacao` do Remotion).

O agente escreve um JSON pequeno com INDICES de palavra (o que `vox transcricao --indices` mostra), nunca
segundos. Este modulo:

  * troca cada `em` pelo instante da SAIDA em que a palavra e dita (com os cortes do `manter`), para o
    elemento entrar exatamente na palavra, mesmo que um silencio removido caia no meio do painel;
  * confere que tudo o que vai ESCRITO na tela foi DITO na fala daquela janela (titulo, nomes, rotulos de
    menu, o texto digitado, o numero) -- nada de dado inventado;
  * valida contagens e tamanhos de texto (mensagens em portugues, que o kit devolve ao modelo).

So Python puro: o kit (`vox explicacao`) e o catalogo (`motion_lib`) usam as mesmas funcoes.
"""

from __future__ import annotations

import difflib
import re
import unicodedata

MODELOS = ("titulo_painel", "icones", "app_passos", "numero", "campo_digitando")
FUNDOS = ("claro", "escuro", "noite", "cor")
LUGARES = ("faixa", "cartao")
ACOES = ("abrir", "clicar", "digitar", "ligar")
ANTECEDENCIA = 0.05          # a batida entra um tico antes da palavra (o olho precisa de ~1 quadro)
FOLGA_INICIO = 0.25          # o painel comeca um pouco antes da primeira palavra
FOLGA_FIM = 0.5              # e termina um pouco depois da ultima
SEMELHANCA = 0.8             # "Metripool" ~ "Metricool": a transcricao erra e a correcao vem depois


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s).lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def _palavras_norm(s: str) -> list[str]:
    return [w for w in _norm(s).split() if w]


# ------------------------------------------------------------------ literal ----
def fala_da_janela(palavras: list[dict], i0: int, i1: int) -> list[str]:
    """Palavras ditas (normalizadas) entre os indices i0..i1 da transcricao, com folga de 3 palavras de cada lado."""
    a, b = max(0, i0 - 3), min(len(palavras) - 1, i1 + 3)
    out = []
    for w in palavras[a:b + 1]:
        out += _palavras_norm(w.get("text") or "")
    return out


def _dito(trecho: str, fala: list[str], tipo: str, onde: str, *, numeros=True) -> None:
    """Levanta ValueError se uma palavra com 3+ letras (ou um numero) de `trecho` nao esta na fala."""
    ditas = set(fala)
    for w in _palavras_norm(trecho.replace("*", "")):
        if w.isdigit():
            if numeros and w not in ditas and not any(x.isdigit() and x == w for x in ditas):
                raise ValueError("%s: o numero '%s' de %s nao foi dito nesse trecho da fala; "
                                 "use so valores que a pessoa falou" % (tipo, w, onde))
            continue
        if len(w) < 3:
            continue
        if w in ditas or difflib.get_close_matches(w, ditas, n=1, cutoff=SEMELHANCA):
            continue
        raise ValueError("%s: '%s' (%s) nao foi dito nesse trecho da fala; escreva so o que a pessoa disse"
                         % (tipo, w, onde))


def conferir_literal(batidas: list[dict], fala: list[str]) -> None:
    """Texto na tela so pode ser o que foi dito. Rotulos de apoio (kicker, rotulo do numero, placeholder) sao livres."""
    for i, b in enumerate(batidas, 1):
        m, n = b.get("modelo"), "batida %d (%s)" % (i, b.get("modelo"))
        if m == "titulo_painel":
            _dito(b.get("texto", ""), fala, m, n)
        elif m == "icones":
            if b.get("centro"):
                _dito(b["centro"].get("marca", ""), fala, m, n + " centro", numeros=False)
            for it in b.get("itens", []):
                _dito(it.get("marca", ""), fala, m, n + " item")
        elif m == "app_passos":
            _dito(b.get("app", ""), fala, m, n + " app", numeros=False)
            for p in b.get("passos", []):
                _dito(p.get("rotulo", ""), fala, m, n + " passo")
                _dito(p.get("texto", ""), fala, m, n + " texto digitado")
        elif m == "numero":
            v = b.get("valor")
            if v is not None:
                esperado = ("%g" % float(v)).replace(".", ",")
                aceitos = {esperado, ("%g" % float(v)), str(int(v)) if float(v).is_integer() else esperado}
                if not any(a in fala or a.replace(",", " ") in " ".join(fala) for a in aceitos):
                    raise ValueError("numero: o valor %s da batida %d nao foi dito nesse trecho da fala" % (esperado, i))
        elif m == "campo_digitando":
            _dito(b.get("texto", ""), fala, m, n)
            _dito(b.get("resposta", ""), fala, m, n + " resposta")


# ------------------------------------------------------------------- tempo ----
def resolver(spec: dict, palavras: list[dict], manter, duracao: float) -> dict:
    """JSON do agente (indices `em`) -> args do catalogo (segundos relativos ao painel, relogio da SAIDA).

    Devolve {t0, t1 (FONTE), segundos (SAIDA), batidas com `t`, resto do spec} + `fala` (palavras ditas)."""
    import tempo
    try:
        import grafo
        janela = grafo._janela_na_saida
    except Exception:  # sem o grafo no caminho (teste isolado): a mesma conta, sem cortes
        janela = None
    tr = spec.get("trecho") or {}
    try:
        i0, i1 = int(tr["de_palavra"]), int(tr["ate_palavra"])
    except (KeyError, TypeError, ValueError):
        raise ValueError('`trecho` precisa de {"de_palavra": N, "ate_palavra": M} (indices de `vox transcricao --indices`)')
    if not (0 <= i0 <= i1 < len(palavras)):
        raise ValueError("trecho %s-%s fora da transcricao (0 a %d)" % (i0, i1, len(palavras) - 1))
    t0 = max(0.0, float(palavras[i0]["start"]) - FOLGA_INICIO)
    t1 = min(float(duracao), float(palavras[i1]["end"]) + FOLGA_FIM)
    blocos = [list(b) for b in (manter or [])]
    if blocos:
        w = janela(t0, t1, blocos, duracao) if janela else None
        if w is None:
            raise ValueError("o trecho %s-%s cai inteiro num corte: nao sobra nenhum quadro para o painel" % (i0, i1))
        s0, s1 = w
    else:
        s0, s1 = t0, t1

    def saida(idx: int) -> float:
        idx = int(idx)
        if not (i0 <= idx <= i1):
            raise ValueError("a palavra %d esta fora do trecho %d-%d do painel" % (idx, i0, i1))
        ts = tempo.fonte_para_saida(float(palavras[idx]["start"]), blocos, duracao) if blocos else float(palavras[idx]["start"])
        if ts is None:
            raise ValueError("a palavra %d ('%s') cai num trecho cortado: o painel nao pode entrar nela" % (idx, palavras[idx].get("text")))
        return round(max(0.0, ts - s0 - ANTECEDENCIA), 3)

    out = {k: v for k, v in spec.items() if k not in ("trecho", "batidas")}
    out.update(t0=round(t0, 3), t1=round(t1, 3), segundos=round(s1 - s0, 3))
    batidas = []
    for b in spec.get("batidas") or []:
        b = dict(b)
        if "em" in b:
            b["t"] = saida(b.pop("em"))
        elif "t" not in b:
            raise ValueError("cada batida precisa de `em` (indice da palavra em que entra)")
        if b.get("destaque_em") is not None:
            b["destaque_t"] = saida(b.pop("destaque_em")) - b["t"]
        for chave in ("itens", "passos"):
            if chave in b:
                novos = []
                for it in b[chave]:
                    it = dict(it)
                    if "em" in it:
                        it["t"] = saida(it.pop("em"))
                    novos.append(it)
                b[chave] = novos
        batidas.append(b)
    out["batidas"] = batidas
    out["fala"] = fala_da_janela(palavras, i0, i1)
    return out


# ---------------------------------------------------------------- validacao ----
def _txt(d: dict, k: str, maximo: int, onde: str, *, obrigatorio=False, padrao="") -> str:
    v = d.get(k, padrao)
    if v is None:
        v = padrao
    if not isinstance(v, (str, int, float)):
        raise ValueError("%s: `%s` precisa ser texto" % (onde, k))
    s = str(v).strip()
    if obrigatorio and not s:
        raise ValueError("%s precisa de `%s`" % (onde, k))
    if len(s) > maximo:
        raise ValueError("%s: `%s` tem %d caracteres; o maximo e %d. Encurte." % (onde, k, len(s), maximo))
    return s


def _seg(d: dict, k: str, onde: str, segundos: float, *, obrigatorio=True, padrao=None):
    v = d.get(k, padrao)
    if v is None:
        if obrigatorio:
            raise ValueError("%s precisa de `%s` (segundos)" % (onde, k))
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: `%s` precisa ser numero" % (onde, k))
    if f < 0 or f > segundos + 0.01:
        raise ValueError("%s: `%s` = %.2f s fica fora do painel (0 a %.2f s)" % (onde, k, f, segundos))
    return round(f, 3)


def validar_batidas(brutas, segundos: float) -> list[dict]:
    """Batidas com `t` em segundos -> as props que o Remotion espera, ou ValueError."""
    if not isinstance(brutas, list) or not brutas:
        raise ValueError("explicacao precisa de `batidas`: uma lista com 1 a 12 itens")
    if len(brutas) > 12:
        raise ValueError("explicacao com %d batidas; o maximo e 12" % len(brutas))
    out = []
    for i, b in enumerate(brutas, 1):
        if not isinstance(b, dict) or b.get("modelo") not in MODELOS:
            raise ValueError("batida %d: `modelo` precisa ser um de %s" % (i, ", ".join(MODELOS)))
        m = b["modelo"]
        onde = "batida %d (%s)" % (i, m)
        item: dict = {"modelo": m, "t": _seg(b, "t", onde, segundos, padrao=0.0)}
        ate = _seg(b, "ate", onde, segundos, obrigatorio=False)
        if ate is not None:
            item["ate"] = ate
        if m == "titulo_painel":
            item["texto"] = _txt(b, "texto", 60, onde, obrigatorio=True)
            item["kicker"] = _txt(b, "kicker", 28, onde)
            dt = _seg(b, "destaque_t", onde, segundos, obrigatorio=False)
            if dt is not None:
                item["destaque_t"] = dt
        elif m == "icones":
            itens = b.get("itens") or []
            if not (1 <= len(itens) <= 8):
                raise ValueError("%s: `itens` precisa ter de 1 a 8 (tem %d)" % (onde, len(itens)))
            item["arranjo"] = b.get("arranjo") if b.get("arranjo") in ("orbita", "grade") else "grade"
            item["itens"] = [{"marca": _txt(it, "marca", 24, onde, obrigatorio=True), "rotulo": _txt(it, "rotulo", 24, onde),
                              "t": _seg(it, "t", onde + " item", segundos)} for it in itens]
            if b.get("centro"):
                item["centro"] = {"marca": _txt(b["centro"], "marca", 24, onde, obrigatorio=True),
                                  "rotulo": _txt(b["centro"], "rotulo", 24, onde)}
        elif m == "app_passos":
            item["app"] = _txt(b, "app", 24, onde, obrigatorio=True)
            passos = b.get("passos") or []
            if not (1 <= len(passos) <= 8):
                raise ValueError("%s: `passos` precisa ter de 1 a 8 (tem %d)" % (onde, len(passos)))
            item["passos"] = []
            for p in passos:
                if p.get("acao") not in ACOES:
                    raise ValueError("%s: `acao` precisa ser %s" % (onde, ", ".join(ACOES)))
                item["passos"].append({"acao": p["acao"], "rotulo": _txt(p, "rotulo", 28, onde),
                                       "texto": _txt(p, "texto", 60, onde), "t": _seg(p, "t", onde + " passo", segundos)})
        elif m == "numero":
            try:
                item["valor"] = float(b["valor"])
                item["de"] = float(b.get("de", 0.0))
            except (KeyError, TypeError, ValueError):
                raise ValueError("%s precisa de `valor` numerico (o numero que a pessoa disse)" % onde)
            item["prefixo"] = _txt(b, "prefixo", 8, onde)
            item["sufixo"] = _txt(b, "sufixo", 14, onde)
            dec = b.get("decimais")
            item["decimais"] = int(dec) if dec is not None else (0 if item["valor"].is_integer() and item["de"].is_integer() else 1)
            if not 0 <= item["decimais"] <= 2:
                raise ValueError("%s: `decimais` de 0 a 2" % onde)
            item["rotulo"] = _txt(b, "rotulo", 40, onde)
            item["kicker"] = _txt(b, "kicker", 28, onde)
            item["variante"] = b.get("variante") if b.get("variante") in ("odometro", "cronometro") else "odometro"
            try:
                item["duracao"] = min(6.0, max(0.3, float(b.get("duracao", 1.6))))
            except (TypeError, ValueError):
                raise ValueError("%s: `duracao` precisa ser numero" % onde)
        else:  # campo_digitando
            item["texto"] = _txt(b, "texto", 60, onde, obrigatorio=True)
            item["variante"] = b.get("variante") if b.get("variante") in ("comentario", "chat") else "comentario"
            item["placeholder"] = _txt(b, "placeholder", 40, onde)
            item["resposta"] = _txt(b, "resposta", 80, onde)
        out.append(item)
    return sorted(out, key=lambda x: x["t"])
