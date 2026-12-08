"""Entrada e saida animadas de uma camada -- gemeo de frontend/src/animacao.js.

Uma camada (icone, imagem, 3D, motion, @, cartao) tem:
    entrada = {"tipo", "dur", "ease"}      saida = {"tipo", "dur", "ease"}
    flutuar = True/False                    (balanco leve enquanto esta na tela)

Tipos: aparecer, deslizar_cima, deslizar_baixo, deslizar_esq, deslizar_dir,
crescer, encolher, desfocar, revelar, nenhuma. (maquina de escrever, palavra
por palavra e contador sao do Remotion: vivem nas composicoes.)
Suavizacoes: linear, suave, elastica, rebote.

Este modulo faz duas coisas:
  1. `estado(anim, t, dur_total)` -> o estado numerico no instante t
     (opacidade, deslocamento, escala, desfoque, revelado). E o que o JS
     tambem calcula para o preview; os dois sao comparados em
     casos/animacao.json.
  2. `expressoes(...)` -> as expressoes do ffmpeg que reproduzem o MESMO
     estado por quadro (overlay x/y, fade de alfa, scale eval=frame, crop
     para revelar). Quem monta o filtergraph e grafo.py.

Convencao: `p` e o progresso 0->1 da entrada (ou da saida); `e(p)` e a
suavizacao. Na saida tudo e espelhado: o elemento volta pelo caminho que
entrou (sai para onde veio), que e o padrao de edicao de Reels.
"""

from __future__ import annotations

import math

TIPOS = ("aparecer", "deslizar_cima", "deslizar_baixo", "deslizar_esq", "deslizar_dir",
         "crescer", "encolher", "desfocar", "revelar", "nenhuma")
EASES = ("linear", "suave", "elastica", "rebote")
DESLOC = 0.12            # fracao da tela que o deslize percorre
ESCALA_CRESCER = 0.55    # de onde o "crescer" parte (e para onde o "encolher" volta)
ESCALA_ENCOLHER = 1.35
DESFOQUE_PX = 24         # desfoque inicial, em px num quadro 1080
FLUTUA_AMPL = 0.006      # fracao da altura
FLUTUA_PERIODO = 2.6     # s

# padroes por tipo de camada (o pedido: manchete desliza de cima e sai para
# cima; icone faz pop; os outros aparecem suave)
PADRAO = {
    "icone": {"entrada": {"tipo": "crescer", "dur": 0.35, "ease": "rebote"},
              "saida": {"tipo": "encolher", "dur": 0.25, "ease": "suave"}},
    "imagem": {"entrada": {"tipo": "deslizar_cima", "dur": 0.45, "ease": "suave"},
               "saida": {"tipo": "deslizar_cima", "dur": 0.35, "ease": "suave"}},
    "manchete": {"entrada": {"tipo": "deslizar_cima", "dur": 0.45, "ease": "suave"},
                 "saida": {"tipo": "deslizar_cima", "dur": 0.35, "ease": "suave"}},
    "3d": {"entrada": {"tipo": "aparecer", "dur": 0.3, "ease": "suave"},
           "saida": {"tipo": "aparecer", "dur": 0.3, "ease": "suave"}},
    "motion": {"entrada": {"tipo": "nenhuma", "dur": 0.0, "ease": "linear"},
               "saida": {"tipo": "nenhuma", "dur": 0.0, "ease": "linear"}},
    "marca": {"entrada": {"tipo": "aparecer", "dur": 0.4, "ease": "suave"},
              "saida": {"tipo": "aparecer", "dur": 0.4, "ease": "suave"}},
}
LEGADO = {"pop": "crescer", "fade": "aparecer", "subir": "deslizar_baixo", "nenhuma": "nenhuma"}


# ---------------------------------------------------------------- eases ----
def ease(nome: str, p: float) -> float:
    p = max(0.0, min(1.0, float(p)))
    if nome == "linear":
        return p
    if nome == "elastica":
        if p in (0.0, 1.0):
            return p
        return math.pow(2.0, -10.0 * p) * math.sin((p * 10.0 - 0.75) * (2.0 * math.pi / 3.0)) + 1.0
    if nome == "rebote":
        n1, d1 = 7.5625, 2.75
        if p < 1 / d1:
            return n1 * p * p
        if p < 2 / d1:
            p -= 1.5 / d1
            return n1 * p * p + 0.75
        if p < 2.5 / d1:
            p -= 2.25 / d1
            return n1 * p * p + 0.9375
        p -= 2.625 / d1
        return n1 * p * p + 0.984375
    # suave (ease-out cubic)
    return 1.0 - math.pow(1.0 - p, 3)


def normalizar(camada: dict, tipo_camada: str = "icone") -> dict:
    """Entrada/saida completas a partir do que o projeto guarda, inclusive o
    formato antigo (`entrada: "pop"` + `transicao: 0.25`)."""
    pad = PADRAO.get(tipo_camada, PADRAO["icone"])
    ent = camada.get("entrada")
    sai = camada.get("saida")
    dur_legado = float(camada.get("transicao") or 0) or None
    if isinstance(ent, str) or ent is None:
        tipo = LEGADO.get(ent or "", pad["entrada"]["tipo"]) if ent is not None else pad["entrada"]["tipo"]
        ent = {"tipo": tipo, "dur": dur_legado or pad["entrada"]["dur"], "ease": pad["entrada"]["ease"]}
        if ent["tipo"] == "nenhuma":
            ent["dur"] = 0.0
    if isinstance(sai, str) or sai is None:
        tipo = LEGADO.get(sai or "", pad["saida"]["tipo"]) if sai is not None else pad["saida"]["tipo"]
        sai = {"tipo": tipo, "dur": dur_legado or pad["saida"]["dur"], "ease": pad["saida"]["ease"]}
        if sai["tipo"] == "nenhuma":
            sai["dur"] = 0.0
    def _ok(a):
        return {"tipo": a.get("tipo") if a.get("tipo") in TIPOS else "aparecer",
                "dur": max(0.0, min(3.0, float(a.get("dur") or 0))),
                "ease": a.get("ease") if a.get("ease") in EASES else "suave"}
    return {"entrada": _ok(ent), "saida": _ok(sai), "flutuar": bool(camada.get("flutuar"))}


# ---------------------------------------------------------------- estado ----
def _parcial(tipo: str, q: float) -> dict:
    """Estado com `q` = quanto do caminho ja foi percorrido (0 = fora, 1 = em
    repouso). Deslocamentos em fracao da tela; escala relativa; desfoque px."""
    s = {"opacidade": 1.0, "dx": 0.0, "dy": 0.0, "escala": 1.0, "desfoque": 0.0, "revelado": 1.0}
    if tipo == "aparecer":
        s["opacidade"] = q
    elif tipo == "deslizar_cima":
        s["dy"] = -DESLOC * (1 - q); s["opacidade"] = min(1.0, q * 1.6)
    elif tipo == "deslizar_baixo":
        s["dy"] = DESLOC * (1 - q); s["opacidade"] = min(1.0, q * 1.6)
    elif tipo == "deslizar_esq":
        s["dx"] = -DESLOC * (1 - q); s["opacidade"] = min(1.0, q * 1.6)
    elif tipo == "deslizar_dir":
        s["dx"] = DESLOC * (1 - q); s["opacidade"] = min(1.0, q * 1.6)
    elif tipo == "crescer":
        s["escala"] = ESCALA_CRESCER + (1 - ESCALA_CRESCER) * q; s["opacidade"] = min(1.0, q * 2.0)
    elif tipo == "encolher":
        s["escala"] = ESCALA_ENCOLHER - (ESCALA_ENCOLHER - 1) * q; s["opacidade"] = min(1.0, q * 2.0)
    elif tipo == "desfocar":
        s["desfoque"] = DESFOQUE_PX * (1 - q); s["opacidade"] = min(1.0, q * 1.5)
    elif tipo == "revelar":
        s["revelado"] = q
    return {k: round(v, 5) for k, v in s.items()}


def estado(anim: dict, t: float, dur_total: float) -> dict:
    """Estado no instante t (0 = inicio da camada). Fora de [0, dur_total]
    a camada nao esta na tela (opacidade 0)."""
    ent, sai = anim["entrada"], anim["saida"]
    if t < 0 or t > dur_total:
        return {**_parcial("aparecer", 0.0), "visivel": False}
    de = min(ent["dur"], dur_total / 2.0)
    ds = min(sai["dur"], dur_total / 2.0)
    if de > 0 and t < de and ent["tipo"] != "nenhuma":
        s = _parcial(ent["tipo"], ease(ent["ease"], t / de))
    elif ds > 0 and t > dur_total - ds and sai["tipo"] != "nenhuma":
        s = _parcial(sai["tipo"], ease(sai["ease"], (dur_total - t) / ds))
    else:
        s = _parcial("aparecer", 1.0)
    if anim.get("flutuar"):
        s["dy"] = round(s["dy"] + FLUTUA_AMPL * math.sin(2 * math.pi * t / FLUTUA_PERIODO), 5)
    return {**s, "visivel": True}


# ------------------------------------------------------------ expressoes ----
def _expr_ease(nome: str, p: str) -> str:
    """A suavizacao como expressao do ffmpeg sobre `p` (ja clampado 0..1)."""
    if nome == "linear":
        return p
    if nome == "elastica":
        return "(pow(2,-10*%s)*sin((%s*10-0.75)*2*PI/3)+1)" % (p, p)
    if nome == "rebote":
        # a mesma piecewise do ease(): if(p<1/d1, ..., if(p<2/d1, ..., ...))
        n1, d1 = 7.5625, 2.75
        return ("if(lt(%s,%.6f),%.4f*%s*%s,"
                "if(lt(%s,%.6f),%.4f*(%s-%.6f)*(%s-%.6f)+0.75,"
                "if(lt(%s,%.6f),%.4f*(%s-%.6f)*(%s-%.6f)+0.9375,"
                "%.4f*(%s-%.6f)*(%s-%.6f)+0.984375)))"
                % (p, 1 / d1, n1, p, p,
                   p, 2 / d1, n1, p, 1.5 / d1, p, 1.5 / d1,
                   p, 2.5 / d1, n1, p, 2.25 / d1, p, 2.25 / d1,
                   n1, p, 2.625 / d1, p, 2.625 / d1))
    return "(1-pow(1-%s,3))" % p


def expr_progresso(anim: dict, s0: float, s1: float) -> str:
    """`q(t)` do ffmpeg: 0->1 na entrada, 1 no meio, 1->0 na saida, com as
    suavizacoes, para a camada que vive de s0 a s1 na regua de quem avalia."""
    dur = max(0.01, s1 - s0)
    ent, sai = anim["entrada"], anim["saida"]
    de = min(ent["dur"], dur / 2.0)
    ds = min(sai["dur"], dur / 2.0)
    qe = _expr_ease(ent["ease"], "clip((t-%.3f)/%.3f,0,1)" % (s0, de)) if de > 0 and ent["tipo"] != "nenhuma" else "1"
    qs = _expr_ease(sai["ease"], "clip((%.3f-t)/%.3f,0,1)" % (s1, ds)) if ds > 0 and sai["tipo"] != "nenhuma" else "1"
    return "min(%s,%s)" % (qe, qs)


def expressoes(anim: dict, s0: float, s1: float, larg: int, alt: int, cx: float, cy: float,
               origem: float = 0.0) -> dict:
    """Pecas para o filtergraph de UMA camada centrada em (cx, cy) (fracao).

    `origem`: quando a camada e composta por mais de um clipe em sequencia
    (o 3D: entrada, parado, saida), cada clipe comeca em s0+origem e o seu
    `t` proprio comeca em 0 ali. As expressoes da regua da camada (alpha,
    pre) sao entao escritas com t+origem, para a curva continuar de onde o
    clipe anterior parou.

    Duas reguas de tempo, de proposito:
      * `alpha_geq` e `pre` (scale por quadro) rodam ANTES do `setpts` que
        desloca a camada para s0 -- o `t` deles comeca em 0 na propria
        camada; por isso sao escritos com s0'=0 e s1'=s1-s0;
      * `x` e `y` sao avaliados pelo `overlay`, DEPOIS do setpts, no tempo
        da saida: usam s0 e s1 absolutos.
    Ordem obrigatoria na cadeia: format=rgba -> (rotate) -> geq(alpha_geq)
    -> pre -> setpts. O geq tem de vir ANTES do scale por quadro: o ffmpeg
    8 corrompe a memoria quando o geq recebe quadros de tamanho variavel
    (medido em 11/10/2026: codigo 0xC0000374 em todo crescer/encolher).
    """
    dur = max(0.01, s1 - s0)
    ent, sai = anim["entrada"], anim["saida"]
    de = min(ent["dur"], dur / 2.0)
    ds = min(sai["dur"], dur / 2.0)
    q_out = expr_progresso(anim, s0, s1)          # overlay: tempo da saida
    q_in = expr_progresso(anim, 0.0, dur)         # geq/scale: tempo da camada
    fase_out = "lt(t,%.3f)" % (s0 + de) if de > 0 else "0"
    fase_in = "lt(t,%.3f)" % de if de > 0 else "0"

    def desloc(tipo):
        return {"deslizar_cima": (0.0, -DESLOC), "deslizar_baixo": (0.0, DESLOC),
                "deslizar_esq": (-DESLOC, 0.0), "deslizar_dir": (DESLOC, 0.0)}.get(tipo, (0.0, 0.0))
    exd, eyd = desloc(ent["tipo"]); sxd, syd = desloc(sai["tipo"])
    dx = "(if(%s,%.5f,%.5f)*(1-(%s)))*%d" % (fase_out, exd, sxd, q_out, larg)
    dy = "(if(%s,%.5f,%.5f)*(1-(%s)))*%d" % (fase_out, eyd, syd, q_out, alt)
    if anim.get("flutuar"):
        dy += "+%.4f*%d*sin(2*PI*(t-%.3f)/%.3f)" % (FLUTUA_AMPL, alt, s0, FLUTUA_PERIODO)
    x = "%.3f-w/2+(%s)" % (cx * larg, dx)
    y = "%.3f-h/2+(%s)" % (cy * alt, dy)

    def esc(tipo, qexp):
        if tipo == "crescer":
            return "(%.3f+%.3f*(%s))" % (ESCALA_CRESCER, 1 - ESCALA_CRESCER, qexp)
        if tipo == "encolher":
            return "(%.3f-%.3f*(%s))" % (ESCALA_ENCOLHER, ESCALA_ENCOLHER - 1, qexp)
        return None
    pre = []
    e_ent = esc(ent["tipo"], q_in); e_sai = esc(sai["tipo"], q_in)
    if e_ent or e_sai:
        f = "if(%s,%s,%s)" % (fase_in, e_ent or "1", e_sai or "1")
        pre.append("scale=w='2*trunc(iw*%s/2)':h='2*trunc(ih*%s/2)':eval=frame" % (f, f))
    if ent["tipo"] == "desfocar" or sai["tipo"] == "desfocar":
        # desfoque -> nitido: reduz e amplia de volta por quadro (bicubico).
        # Nao e o gaussiano do CSS, mas e o mesmo gesto, curva e duracao;
        # gblur nao aceita expressao no tempo.
        fator = "(1+%.1f*(1-(%s)))" % (DESFOQUE_PX / 4.0, q_in)
        pre.append("scale=w='2*trunc(iw/%s/2)':h='2*trunc(ih/%s/2)':eval=frame" % (fator, fator))
        pre.append("scale=w=iw:h=ih:eval=frame:flags=bicubic")
    k = {"aparecer": 1.0, "revelar": 0.0, "nenhuma": 0.0}.get(ent["tipo"], 1.6)
    ks = {"aparecer": 1.0, "revelar": 0.0, "nenhuma": 0.0}.get(sai["tipo"], 1.6)
    if ent["tipo"] in ("crescer", "encolher"):
        k = 2.0
    if sai["tipo"] in ("crescer", "encolher"):
        ks = 2.0
    kk = "if(%s,%.2f,%.2f)" % (fase_in, k, ks)
    alpha = "if(eq(%s,0),1,min(1,(%s)*%s))" % (kk, q_in, kk)
    if origem:
        alpha = desloca_t(alpha, origem)
        pre = [desloca_t(x, origem) for x in pre]
        q_in = desloca_t(q_in, origem)
    alpha_geq = para_geq(alpha)
    if ent["tipo"] == "revelar" or sai["tipo"] == "revelar":
        # mascara da esquerda para a direita, por coluna do geq
        alpha_geq = "(%s)*if(lt(X,W*(%s)),1,0)" % (alpha_geq, para_geq(q_in))
    return {"pre": pre, "alpha": alpha, "alpha_geq": alpha_geq, "x": x, "y": y, "q": q_out,
            "dur_ent": de, "dur_sai": ds,
            "desfoque": ent["tipo"] == "desfocar" or sai["tipo"] == "desfocar"}


def desloca_t(expr: str, origem: float) -> str:
    """A mesma expressao com o tempo deslocado: t -> (t+origem)."""
    import re
    return re.sub(r"(?<![A-Za-z_0-9.])t(?![A-Za-z_0-9(])", "(t+%.3f)" % origem, expr)


def para_geq(expr: str) -> str:
    """A mesma expressao com a variavel de tempo do `geq` (T em vez de t).
    So a variavel: `lt(`, `clip(` e companhia ficam como estao."""
    import re
    return re.sub(r"(?<![A-Za-z_0-9.])t(?![A-Za-z_0-9(])", "T", expr)
