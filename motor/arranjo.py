"""Layout inteligente: onde um elemento novo cabe sem tapar o rosto.

Gemeo de frontend/src/arranjo.js. Os dois leem casos/arranjo.json nos
testes: o que o preview decide e o que o render decide e a MESMA conta.

Regua: tudo em fracao da tela. Caixa = [x, y, w, h] do canto superior
esquerdo; posicao de elemento = CENTRO (x, y), como o projeto guarda.

Zonas ocupadas num intervalo de tempo:
  * rosto (uniao das posicoes no intervalo, com margem) -- motor/rosto.py;
  * legenda (caixa estimada do preset);
  * areas seguras do Instagram/TikTok: faixa de cima (ate 10%) e de baixo
    (ultimos 20%) em 9:16; menores em 16:9 e 1:1;
  * outras camadas ja na tela no mesmo intervalo.

Ordem de preferencia (decisao da cliente, 2026-10-11, depois de ver as
referencias): ACIMA DA CABECA, inteiro, sem tocar a caixa do rosto (que ja
vem com 4% de margem) -> TELA DIVIDIDA (a pessoa vai para a faixa de baixo,
o elemento para a de cima; motor/divisao.py) -> COBRIR tudo, so quando a
ferramenta pedir. Elementos PEQUENOS (ate PEQUENO_W x PEQUENO_H, como um
icone 2,5D ou uma pilula) tambem podem ficar ao lado do rosto, como na
referencia 1. Reduzir abaixo de 80% do tamanho pedido nao e solucao, e erro
de layout: a reducao para em ESCALA_MINIMA e dai vai para a tela dividida.
Nada vai para o terco de cima por cima da testa, e "atras da pessoa" nunca e
uma saida do layout.
"""

from __future__ import annotations

SEGURA_TOPO = {"9:16": 0.10, "16:9": 0.06, "1:1": 0.06}
SEGURA_BASE = {"9:16": 0.20, "16:9": 0.10, "1:1": 0.10}
MARGEM_LATERAL = 0.04
FOLGA = 0.015              # respiro entre caixas
ESCALA_MINIMA = 0.80       # abaixo disto e tela dividida, nao elemento menor
PASSOS_ESCALA = (1.0, 0.9, ESCALA_MINIMA)
PEQUENO_W, PEQUENO_H = 0.36, 0.22          # ate isto pode ficar ao lado do rosto
ROSTO_SUPOSTO = [0.30, 0.28, 0.40, 0.30]   # quando nao ha trilha: pessoa no meio


def formato_de(larg: float, alt: float) -> str:
    r = larg / max(1.0, alt)
    if r < 0.8:
        return "9:16"
    if r > 1.25:
        return "16:9"
    return "1:1"


def cruza(a, b, folga: float = 0.0) -> bool:
    return not (a[0] + a[2] + folga <= b[0] or b[0] + b[2] + folga <= a[0]
                or a[1] + a[3] + folga <= b[1] or b[1] + b[3] + folga <= a[1])


def area_cruzada(a, b) -> float:
    x0 = max(a[0], b[0]); y0 = max(a[1], b[1])
    x1 = min(a[0] + a[2], b[0] + b[2]); y1 = min(a[1] + a[3], b[1] + b[3])
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def livre(caixa, ocupadas, limites) -> bool:
    x0, y0, x1, y1 = limites
    if caixa[0] < x0 - 1e-6 or caixa[1] < y0 - 1e-6:
        return False
    if caixa[0] + caixa[2] > x1 + 1e-6 or caixa[1] + caixa[3] > y1 + 1e-6:
        return False
    return not any(cruza(caixa, o, FOLGA) for o in ocupadas)


def _candidatos(rosto, w, h, limites, legenda):
    """Centros candidatos, na ordem de preferencia, por regiao."""
    x0, y0, x1, y1 = limites
    rx, ry, rw, rh = rosto
    cx_rosto = rx + rw / 2
    fora: list[tuple[str, float, float]] = []
    # 1. acima da cabeca: logo acima do rosto, centrado nele e depois na tela
    y_acima = ry - FOLGA - h / 2
    for cx in (cx_rosto, 0.5, cx_rosto - 0.1, cx_rosto + 0.1):
        fora.append(("acima", cx, y_acima))
    # 2. ao lado do rosto, so para elementos pequenos (icone, pilula, selo),
    #    na altura dos olhos / do meio do rosto -- referencia 1
    if w <= PEQUENO_W and h <= PEQUENO_H:
        for cy in (ry + rh * 0.35, ry + rh * 0.6, ry + rh * 0.1):
            esq = rx - FOLGA - w / 2
            dir_ = rx + rw + FOLGA + w / 2
            # o lado com mais espaco primeiro
            if (rx - x0) >= (x1 - rx - rw):
                fora += [("lado", esq, cy), ("lado", dir_, cy)]
            else:
                fora += [("lado", dir_, cy), ("lado", esq, cy)]
    return fora


def tela_dividida(quer_w: float, quer_h: float, rosto_real: bool, cobrir: bool = False, pessoa=None) -> dict:
    """A saida quando nada cabe na frente: a composicao muda de estado.
    `cobrir` = a faixa de cima ocupa a tela toda (a pessoa some). `pessoa="cima"`: a pessoa
    fica em cima e o elemento na faixa de baixo (dentro da area segura)."""
    import divisao
    cima = divisao.eh_cima(pessoa) and not cobrir
    altura = 1.0 if cobrir else divisao.altura_para(quer_h, "cima" if cima else None)
    cx, cy = divisao.centro_elemento(altura, "cima" if cima else None) if not cobrir else (0.5, 0.5)
    return {"x": cx, "y": cy, "escala": 1.0, "modo": "cobrir" if cobrir else "tela_dividida",
            "regiao": "tela_cheia" if cobrir else ("faixa_de_baixo" if cima else "faixa_de_cima"), "altura": altura,
            "rosto_suposto": not rosto_real, **({"pessoa": "cima"} if cima else {})}


def encaixar(quer_w: float, quer_h: float, *, tela, rosto=None, legenda=None,
             ocupadas=None, preferido=None, forcar=False, sem_rosto=False, cobrir=False, pessoa=None) -> dict:
    """Decide centro (x, y), escala e modo para um elemento de `quer_w` x `quer_h`.

    `preferido` = (x, y) pedido pelo usuario/agente: e tentado primeiro e,
    se nao cruzar nada, vale. `forcar=True` devolve o preferido sem conferir
    (a pessoa mandou). `pessoa="cima"` (so quando a pessoa PEDE): tela dividida com a pessoa
    em cima, mesmo que o elemento coubesse acima da cabeca -- o pedido explicito vale.
    `sem_rosto=True` (camada ATRAS da pessoa, Etapa 4):
    o rosto nao conta como ocupado -- a pessoa fica por cima -- mas os
    candidatos continuam saindo em volta dele, e legenda/areas seguras/
    outras camadas seguem valendo.
    """
    larg, alt = tela
    fmt = formato_de(larg, alt)
    limites = (MARGEM_LATERAL, SEGURA_TOPO[fmt], 1.0 - MARGEM_LATERAL, 1.0 - SEGURA_BASE[fmt])
    rosto_real = rosto is not None
    rosto = list(rosto) if rosto else list(ROSTO_SUPOSTO)
    ocup = [list(o) for o in (ocupadas or [])] + ([] if sem_rosto else [rosto]) + ([list(legenda)] if legenda else [])
    if cobrir:
        return tela_dividida(quer_w, quer_h, rosto_real, cobrir=True)
    if forcar and preferido:
        return {"x": preferido[0], "y": preferido[1], "escala": 1.0, "modo": "forcado",
                "regiao": "preferido", "rosto_suposto": not rosto_real}
    if pessoa == "cima":
        return tela_dividida(quer_w, quer_h, rosto_real, pessoa="cima")
    for esc in PASSOS_ESCALA:
        w, h = quer_w * esc, quer_h * esc
        if w > (limites[2] - limites[0]) or h > (limites[3] - limites[1]):
            continue
        if preferido:
            cx, cy = preferido
            caixa = [cx - w / 2, cy - h / 2, w, h]
            if livre(caixa, ocup, limites):
                return {"x": round(cx, 4), "y": round(cy, 4), "escala": esc,
                        "modo": "livre" if esc == 1.0 else "reduzido", "regiao": "preferido",
                        "rosto_suposto": not rosto_real}
        for regiao, cx, cy in _candidatos(rosto, w, h, limites, legenda):
            # encosta nos limites em vez de descartar o candidato
            cx = min(max(cx, limites[0] + w / 2), limites[2] - w / 2)
            cy = min(max(cy, limites[1] + h / 2), limites[3] - h / 2)
            caixa = [cx - w / 2, cy - h / 2, w, h]
            if livre(caixa, ocup, limites):
                return {"x": round(cx, 4), "y": round(cy, 4), "escala": esc,
                        "modo": "livre" if esc == 1.0 else "reduzido", "regiao": regiao,
                        "rosto_suposto": not rosto_real}
    # nada coube inteiro na frente: tela dividida (nunca encolher para a
    # testa, nunca atras da pessoa)
    return tela_dividida(quer_w, quer_h, rosto_real)


def caixa_legenda(preset: dict | None, tela, linhas: int = 2) -> list | None:
    """Caixa aproximada que a legenda ocupa, a partir do preset (y_pct e o
    PE do bloco, contado do topo; tamanho em px num quadro 1080 de largura)."""
    if not preset:
        return None
    larg, alt = tela
    tam = float(preset.get("tamanho") or 80) * (larg / 1080.0)
    altura_linha = tam * 1.25
    h = (altura_linha * max(1, linhas)) / alt
    y_pe = float(preset.get("y_pct") or 73) / 100.0
    m = float(preset.get("margem_lateral_pct") or 6) / 100.0
    return [m, round(max(0.0, y_pe - h), 4), round(1.0 - 2 * m, 4), round(h, 4)]


def cobre_rosto(caixa_el, rosto, tolerancia: float = 0.0) -> bool:
    """Teste "nada no rosto": o elemento cruza a caixa do rosto?"""
    if not rosto or not caixa_el:
        return False
    return area_cruzada(caixa_el, rosto) > tolerancia
