"""Tela dividida: a pessoa vai para a faixa de baixo, o elemento para a de cima.

(Por padrao. Quando a pessoa PEDE, a divisao guarda `pessoa: "cima"`: a pessoa
fica na faixa de cima e o elemento na de baixo, sempre dentro da area segura
de baixo -- a interface do app cobre ~20 % dali. Sem o campo, e "baixo".)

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

# --- pessoa em cima (so quando pedida) ---
SEGURA_BAIXO = 0.20           # a interface do app cobre ~20 % embaixo (9:16): o card nao entra nela
RESERVA_LEGENDA_CIMA = 0.14   # espaco abaixo do rosto, acima da divisa, para a legenda (bloco de 2 linhas + folga)
FOLGA_CABELO = 0.15           # o cabelo sobe ~15 % da altura do rosto acima da caixa do detector
TOPO_CABELO_MIN = 0.01        # o cabelo nao encosta na borda de cima
FOLGA_LEGENDA_CIMA = 0.02     # o pe da legenda fica um pouco acima da divisa
BLOCO_LEGENDA = 0.11          # altura de um bloco de legenda de 2 linhas (o pior caso dos presets)
LEGENDA_SOB_O_CARD = 0.88     # sem espaco acima da divisa, a legenda desce para baixo do card
ROSTO_SUPOSTO_H = 0.25        # sem trilha, o rosto supoe-se com 25 % da altura


def _r4(v: float) -> float:
    return round(float(v) + 1e-12, 4)


def eh_cima(pessoa) -> bool:
    """So a string exata "cima" vira pessoa em cima; qualquer outra coisa (ou ausente) e baixo."""
    return pessoa == "cima"


def altura_para(h_elemento: float, pessoa=None) -> float:
    """Altura da faixa do ELEMENTO para um elemento de altura `h_elemento`
    (fracao), presa a [ALTURA_MIN, ALTURA_MAX]. Em cima da pessoa: o elemento mais a
    folga de cima mais a area segura de baixo (o card nao pode ficar sob a interface)."""
    if eh_cima(pessoa):
        return _r4(min(ALTURA_MAX, max(ALTURA_MIN, float(h_elemento) + FOLGA_ELEMENTO + SEGURA_BAIXO)))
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


def _rosto_ou_suposto(rosto):
    """[x, y, w, h] do rosto, ou o rosto suposto (centro em ROSTO_SUPOSTO_CY)."""
    if rosto:
        return [float(v) for v in rosto]
    return [0.30, ROSTO_SUPOSTO_CY - ROSTO_SUPOSTO_H / 2.0, 0.40, ROSTO_SUPOSTO_H]


def pessoa_em(divisoes, t0: float, t1: float):
    """"cima" se alguma divisao que cruza [t0, t1] tem a pessoa em cima; senao None.
    Camada nova nesse trecho tem de ir para a faixa de baixo, onde esta o elemento."""
    for d in divisoes or []:
        try:
            if float(d.get("t0", 0)) < t1 and float(d.get("t1", 0)) > t0 and eh_cima(d.get("pessoa")):
                return "cima"
        except (TypeError, ValueError):
            continue
    return None


def enquadramento(altura: float, rosto=None, pessoa=None) -> dict:
    """Como a pessoa e reenquadrada: janela de corte de altura `hb` = 1-altura
    comecando em `oy` (fracao da altura do quadro original). Por padrao a janela e
    desenhada a partir de y = altura (pessoa embaixo); com `pessoa="cima"`, a partir de
    y = 0 e a faixa do elemento fica embaixo. O rosto (caixa [x,y,w,h] da uniao no
    trecho) fica centrado na janela quando da; sem rosto, supoe-se o centro em
    ROSTO_SUPOSTO_CY. Com altura 1.0 (cobrir) nao ha janela.

    Em cima, a janela deixa RESERVA_LEGENDA_CIMA livre abaixo do rosto (a legenda mora
    ali) e o cabelo inteiro dentro do quadro; se o rosto e grande demais para isso, centra
    na janela inteira e a legenda desce para baixo do card (ver `y_pct_legenda`)."""
    a = max(0.0, min(1.0, float(altura)))
    hb = _r4(1.0 - a)
    cima = eh_cima(pessoa)
    if hb <= 0:
        return {"altura": 1.0, "hb": 0.0, "oy": 0.0, **({"pessoa": "cima"} if cima else {})}
    if not cima:
        cy = ROSTO_SUPOSTO_CY if not rosto else float(rosto[1]) + float(rosto[3]) / 2.0
        oy = cy - hb / 2.0
        oy = max(0.0, min(1.0 - hb, oy))
        return {"altura": _r4(a), "hb": hb, "oy": _r4(oy)}
    fx, fy, fw, fh = _rosto_ou_suposto(rosto)
    cy, base = fy + fh / 2.0, fy + fh
    oy_min = base - (hb - RESERVA_LEGENDA_CIMA)               # a base do rosto ainda deixa a reserva abaixo
    oy_max = fy - FOLGA_CABELO * fh - TOPO_CABELO_MIN          # o cabelo nao sai pela borda de cima
    if oy_min <= oy_max:
        oy = max(oy_min, min(oy_max, cy - (hb - RESERVA_LEGENDA_CIMA) / 2.0))
    else:
        oy = cy - hb / 2.0
    oy = max(0.0, min(1.0 - hb, oy))
    return {"altura": _r4(a), "hb": hb, "oy": _r4(oy), "pessoa": "cima"}


def rosto_na_tela(rosto, altura: float, enq: dict | None = None, pessoa=None):
    """A caixa do rosto (coordenadas da fonte) no quadro de saida durante a
    divisao: desloca-se para a faixa da pessoa (embaixo, ou em cima com
    `pessoa="cima"`) e e presa a ela. None quando a pessoa some (cobrir) ou nao ha rosto."""
    if not rosto:
        return None
    e = enq or enquadramento(altura, rosto, pessoa)
    if e["hb"] <= 0:
        return None
    x, y, w, h = [float(v) for v in rosto]
    if eh_cima(e.get("pessoa") or pessoa):
        y2 = y - e["oy"]                                   # a janela comeca em y = 0
        topo = max(0.0, y2)
        base = min(e["hb"], y2 + h)
    else:
        y2 = e["altura"] + (y - e["oy"])
        topo = max(e["altura"], y2)
        base = min(1.0, y2 + h)
    if base <= topo:
        return None
    return [_r4(x), _r4(topo), _r4(w), _r4(base - topo)]


def caixa_elemento(altura: float, pessoa=None) -> list:
    """Onde o elemento vive: a faixa dele menos as folgas. Com a pessoa em cima a faixa
    e a de baixo e o elemento termina na area segura (nunca sob a interface do app)."""
    a = float(altura)
    if eh_cima(pessoa):
        topo = (1.0 - a) + FOLGA_ELEMENTO
        return [0.04, _r4(topo), 0.92, _r4(max(0.05, (1.0 - SEGURA_BAIXO) - topo))]
    return [0.04, FOLGA_ELEMENTO, 0.92, _r4(max(0.05, a - 2 * FOLGA_ELEMENTO))]


def centro_elemento(altura: float, pessoa=None) -> tuple:
    if eh_cima(pessoa):
        x, y, w, h = caixa_elemento(altura, pessoa)
        return (0.5, _r4(y + h / 2.0))
    return (0.5, _r4(float(altura) / 2.0))


def y_pct_legenda(altura: float, rosto=None, enq: dict | None = None, pessoa=None) -> float:
    """y_pct (pe do bloco da legenda, % da altura, contado do topo) durante a
    divisao: logo abaixo da divisa, e acima da testa quando o rosto e alto.
    Com a pessoa em cima: sobre o peito, logo acima da divisa; se o rosto nao deixa espaco
    ali, a legenda desce para baixo do card. Nunca sobre o rosto."""
    a = float(altura)
    if a >= 1.0:
        return _r4(78.0)                      # cobrir: legenda embaixo, como num cartao cheio
    if eh_cima((enq or {}).get("pessoa") or pessoa):
        hb = 1.0 - a
        pe = hb - FOLGA_LEGENDA_CIMA
        r = rosto_na_tela(rosto, a, enq, "cima")
        if r and r[1] + r[3] > pe - BLOCO_LEGENDA - 0.01:  # o rosto desce ate onde o bloco ficaria
            pe = LEGENDA_SOB_O_CARD
        return _r4(pe * 100.0)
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
    novas = [d for d in divs if d.get("fixa") or str(d.get("id")) in usados]   # `fixa`: veio de uma versao (versao_mao)
    return novas if len(novas) != len(divs) else None


def criar_ou_juntar(divisoes, t0: float, t1: float, altura: float, cor: str | None = None,
                    cenario: str | None = None, pessoa: str | None = None) -> tuple:
    """Uma divisao para [t0, t1]: reaproveita (e alarga) a que cruzar o
    trecho, senao cria. Devolve (lista_nova, divisao). Duas divisoes nunca
    se sobrepoem: a pessoa so pode estar num enquadramento por vez.

    `pessoa`: "cima" cria a divisao com a pessoa em cima (o campo so e gravado nesse caso);
    "baixo" pede explicitamente embaixo; None herda a da divisao que cruzar (ou baixo).
    Pedir uma orientacao diferente da divisao que ja existe no trecho e um erro: as camadas
    dela ja estao na faixa certa e trocar a pessoa de lado as deixaria no lugar errado."""
    divs = [dict(d) for d in (divisoes or [])]
    a = _r4(min(ALTURA_MAX, max(ALTURA_MIN, float(altura)))) if float(altura) < 1.0 else 1.0
    cruzadas = [d for d in divs if float(d.get("t0", 0)) < t1 and float(d.get("t1", 0)) > t0]
    if len({eh_cima(d.get("pessoa")) for d in cruzadas}) > 1:
        raise ValueError("este trecho cruza telas divididas com a pessoa em lados diferentes (uma em cima e outra embaixo); "
                         "escolha um trecho que fique dentro de uma delas")
    for d in divs:
        if float(d.get("t0", 0)) < t1 and float(d.get("t1", 0)) > t0:
            if pessoa is not None and eh_cima(pessoa) != eh_cima(d.get("pessoa")):
                raise ValueError(
                    "neste trecho ja ha uma tela dividida com a pessoa %s; para ter a pessoa %s "
                    "remova antes as camadas dessa divisao" % (
                        "em cima" if eh_cima(d.get("pessoa")) else "embaixo", "em cima" if eh_cima(pessoa) else "embaixo"))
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
    if eh_cima(pessoa):
        d["pessoa"] = "cima"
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
    # --- pessoa em cima: casos ACRESCENTADOS no fim (os de cima ficam como estavam) ---
    rosto_grande = [0.20, 0.10, 0.60, 0.50]
    for nome, altura, rosto in (("cima: rosto no meio, faixa 0.40", 0.40, rosto_meio),
                                ("cima: rosto alto, faixa 0.45", 0.45, rosto_alto),
                                ("cima: sem trilha, faixa 0.35", 0.35, None),
                                ("cima: rosto grande demais, faixa 0.50", 0.50, rosto_grande),
                                ("cima: cobrir tudo", 1.0, rosto_meio)):
        e = enquadramento(altura, rosto, "cima")
        saida.append({"nome": nome, "pessoa": "cima", "altura": altura, "rosto": rosto,
                      "espera": {"enquadramento": e, "rosto_na_tela": rosto_na_tela(rosto, altura, e, "cima"),
                                 "y_pct_legenda": y_pct_legenda(altura, rosto, e, "cima"),
                                 "centro_elemento": list(centro_elemento(altura, "cima")),
                                 "caixa_elemento": caixa_elemento(altura, "cima")}})
    for h in (0.12, 0.15, 0.26):
        saida.append({"nome": "cima: altura_para %.2f" % h, "pessoa": "cima", "h_elemento": h,
                      "espera": {"altura": altura_para(h, "cima")}})
    return saida
