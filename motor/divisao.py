"""Tela dividida: a pessoa vai para a faixa de baixo, o elemento para a de cima.

Gemeo de frontend/src/divisao.js (casos em casos/divisao.json, gerados por
este modulo e lidos pelos dois testes).

E a resposta do layout quando um cartao, print, manchete, contador, lista
ou titulo de mais de uma linha NAO cabe inteiro acima da cabeca: em vez de
encolher o elemento ou po-lo atras da pessoa, a composicao muda de estado
(as referencias 2 e 3 fazem isso o tempo todo). Move-se a pessoa, nao o
elemento.

Um projeto guarda `divisoes: [{id, t0, t1, altura, cor, cenario}]` no tempo
da FONTE. Durante uma divisao:

  * a faixa de cima ocupa `altura` da tela (ALTURA_MIN a ALTURA_MAX; 1.0 =
    cobrir tudo, a pessoa some) com a cor do modelo ou o cenario;
  * a pessoa e reenquadrada para a faixa de baixo: o quadro dela e CORTADO
    (escala 1, sem deformar) numa janela de altura 1-altura, deslocada para
    o rosto inteiro ficar visivel e centrado (`enquadramento`);
  * a legenda sobe para a divisa (y_pct em `y_pct_legenda`), entre a faixa
    de cima e a cabeca -- nunca sobre o elemento nem sobre o rosto;
  * entrada e saida da faixa duram TRANSICAO s (fundido), no preview e no
    render.

Tudo em fracao da tela; caixas [x, y, w, h] do canto superior esquerdo.
"""

from __future__ import annotations

ALTURA_MIN = 0.35
ALTURA_MAX = 0.50
TRANSICAO = 0.3
FOLGA_ELEMENTO = 0.05         # respiro acima e abaixo do elemento na faixa
FOLGA_LEGENDA = 0.075         # a legenda assenta logo abaixo da divisa
FOLGA_TESTA = 0.05            # e fica a 5% acima da caixa do rosto (o cabelo esta acima dela)
ROSTO_SUPOSTO_CY = 0.40       # sem trilha: o rosto costuma estar no terco de cima
COR_PADRAO = "0B0B0F"


def _r4(v: float) -> float:
    return round(float(v) + 1e-12, 4)


def altura_para(h_elemento: float) -> float:
    """Altura da faixa de cima para um elemento de altura `h_elemento`
    (fracao): o elemento mais a folga, presa a [ALTURA_MIN, ALTURA_MAX]."""
    return _r4(min(ALTURA_MAX, max(ALTURA_MIN, float(h_elemento) + 2 * FOLGA_ELEMENTO)))


def em(divisoes, t: float):
    """A divisao ativa no instante t (tempo da fonte), ou None."""
    for d in divisoes or []:
        try:
            if float(d.get("t0", 0)) <= t < float(d.get("t1", 0)):
                return d
        except (TypeError, ValueError):
            continue
    return None


def enquadramento(altura: float, rosto=None) -> dict:
    """Como a pessoa e reenquadrada: janela de corte de altura `hb` = 1-altura
    comecando em `oy` (fracao da altura do quadro original), desenhada a
    partir de y = altura. O rosto (caixa [x,y,w,h] da uniao no trecho) fica
    centrado na janela quando da; sem rosto, supoe-se o centro em
    ROSTO_SUPOSTO_CY. Com altura 1.0 (cobrir) nao ha janela."""
    a = max(0.0, min(1.0, float(altura)))
    hb = _r4(1.0 - a)
    if hb <= 0:
        return {"altura": 1.0, "hb": 0.0, "oy": 0.0}
    cy = ROSTO_SUPOSTO_CY if not rosto else float(rosto[1]) + float(rosto[3]) / 2.0
    oy = cy - hb / 2.0
    oy = max(0.0, min(1.0 - hb, oy))
    return {"altura": _r4(a), "hb": hb, "oy": _r4(oy)}


def rosto_na_tela(rosto, altura: float, enq: dict | None = None):
    """A caixa do rosto (coordenadas da fonte) no quadro de saida durante a
    divisao: desloca-se para a faixa de baixo e e presa a ela. None quando a
    pessoa some (cobrir) ou nao ha rosto."""
    if not rosto:
        return None
    e = enq or enquadramento(altura, rosto)
    if e["hb"] <= 0:
        return None
    x, y, w, h = [float(v) for v in rosto]
    y2 = e["altura"] + (y - e["oy"])
    topo = max(e["altura"], y2)
    base = min(1.0, y2 + h)
    if base <= topo:
        return None
    return [_r4(x), _r4(topo), _r4(w), _r4(base - topo)]


def caixa_elemento(altura: float) -> list:
    """Onde o elemento vive: a faixa de cima menos as folgas."""
    a = float(altura)
    return [0.04, FOLGA_ELEMENTO, 0.92, _r4(max(0.05, a - 2 * FOLGA_ELEMENTO))]


def centro_elemento(altura: float) -> tuple:
    return (0.5, _r4(float(altura) / 2.0))


def y_pct_legenda(altura: float, rosto=None, enq: dict | None = None) -> float:
    """y_pct (pe do bloco da legenda, % da altura, contado do topo) durante a
    divisao: logo abaixo da divisa, e acima da testa quando o rosto e alto."""
    a = float(altura)
    if a >= 1.0:
        return _r4(78.0)                      # cobrir: legenda embaixo, como num cartao cheio
    pe = a + FOLGA_LEGENDA
    r = rosto_na_tela(rosto, a, enq)
    if r:
        # a caixa do YuNet e o rosto (olhos-queixo): o cabelo comeca acima
        # dela; 5% de folga para a legenda nao encostar na testa (medido 12/10)
        pe = min(pe, r[1] - FOLGA_TESTA)
    pe = max(a + 0.02, pe)
    return _r4(pe * 100.0)


def podar(p: dict) -> list | None:
    """Tira as divisoes que nenhuma camada usa mais (camada apagada). Devolve
    a lista nova se mudou, senao None."""
    divs = list(p.get("divisoes") or [])
    if not divs:
        return None
    usados = set()
    for lista in ("elementos", "elementos3d", "motion"):
        for e in p.get(lista) or []:
            if isinstance(e, dict) and e.get("divisao"):
                usados.add(str(e["divisao"]))
    novas = [d for d in divs if str(d.get("id")) in usados]
    return novas if len(novas) != len(divs) else None


def criar_ou_juntar(divisoes, t0: float, t1: float, altura: float, cor: str | None = None,
                    cenario: str | None = None) -> tuple:
    """Uma divisao para [t0, t1]: reaproveita (e alarga) a que cruzar o
    trecho, senao cria. Devolve (lista_nova, divisao). Duas divisoes nunca
    se sobrepoem: a pessoa so pode estar num enquadramento por vez."""
    divs = [dict(d) for d in (divisoes or [])]
    a = _r4(min(ALTURA_MAX, max(ALTURA_MIN, float(altura)))) if float(altura) < 1.0 else 1.0
    for d in divs:
        if float(d.get("t0", 0)) < t1 and float(d.get("t1", 0)) > t0:
            d["t0"] = _r4(min(float(d["t0"]), t0))
            d["t1"] = _r4(max(float(d["t1"]), t1))
            d["altura"] = _r4(max(float(d.get("altura") or 0), a))
            return divs, d
    usados = {str(d.get("id")) for d in divs}
    n = 1
    while "dv%d" % n in usados:
        n += 1
    d = {"id": "dv%d" % n, "t0": _r4(t0), "t1": _r4(t1), "altura": a,
         "cor": (cor or COR_PADRAO).lstrip("#").upper()}
    if cenario:
        d["cenario"] = cenario
    divs.append(d)
    divs.sort(key=lambda x: float(x.get("t0", 0)))
    return divs, d


# ------------------------------------------------------------- casos ------
def casos() -> list[dict]:
    """Casos compartilhados com o gemeo em JS (casos/divisao.json)."""
    rosto_meio = [0.30, 0.20, 0.40, 0.30]
    rosto_alto = [0.25, 0.05, 0.50, 0.40]
    saida = []
    for nome, altura, rosto in (("rosto no meio, faixa 0.40", 0.40, rosto_meio),
                                ("rosto alto e grande, faixa 0.45", 0.45, rosto_alto),
                                ("sem trilha, faixa 0.35", 0.35, None),
                                ("cobrir tudo", 1.0, rosto_meio)):
        e = enquadramento(altura, rosto)
        saida.append({"nome": nome, "altura": altura, "rosto": rosto,
                      "espera": {"enquadramento": e, "rosto_na_tela": rosto_na_tela(rosto, altura, e),
                                 "y_pct_legenda": y_pct_legenda(altura, rosto, e),
                                 "centro_elemento": list(centro_elemento(altura))}})
    for h in (0.12, 0.26, 0.5):
        saida.append({"nome": "altura_para %.2f" % h, "h_elemento": h, "espera": {"altura": altura_para(h)}})
    return saida
