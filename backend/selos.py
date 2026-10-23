"""Selos da serie: "PARTE n" no comeco de cada parte e "Continua na parte n+1" no fim.

Os selos NAO ficam no project.json: saem do `serie` e dos cortes na hora de
exportar, como motion do tipo `titulo` (a mesma composicao do Remotion, sem
composicao nova). Assim nunca ficam velhos quando os cortes mudam, e o
cache de render do Remotion (por props) faz "PARTE 2" render uma vez so.

Tempo: as janelas saem em tempo da FONTE (como todo motion); a duracao
pedida (3 s, 2,5 s) vale na SAIDA, ja descontando o que o corte removeu.
Gemeo, para as partes, de frontend/src/serie.js (casos/serie.json).
"""
from __future__ import annotations

import math

import tempo as T

DURACAO_SELO_S = 3.0          # "PARTE n" no comeco da parte
DURACAO_CONTINUA_S = 2.5      # "Continua na parte n+1" no fim da parte
FOLGA_FIM_S = 0.05            # o WebM do "Continua" acaba um instante antes do fim da parte
SELO_PADRAO = {"formato": "parte", "continua": True}
Y_SELO = 0.14                 # "PARTE n": faixa de cima, longe da legenda
Y_CONTINUA = 0.07
ESCALA_CONTINUA = 0.75
# posicao em relacao ao rosto (trilha de rosto do projeto): o selo vai ACIMA da cabeca
ALTURA_SELO = 0.057           # altura do texto do titulo, fracao da tela, com escala 1.0
DESVIO_CENTRO = 0.003         # o centro do texto fica um pouco abaixo do `y` pedido
FOLGA_CABELO = 0.15           # o cabelo sobe ~15% da altura do rosto acima da caixa do detector
MARGEM_CABECA = 0.012         # respiro entre o selo e o cabelo
TOPO_MIN = 0.045              # area segura de cima: o selo nao sobe mais que isso
ESCALA_MIN = 0.6              # encolhe o selo ate aqui antes de desistir de caber


def _arred(n: float) -> float:
    return round(float(n), 6)


def _pontos(serie, dur: float) -> list[float]:
    """Ordenados, sem repetir (a menos de EPS), so os que caem dentro do video."""
    brutos = (serie or {}).get("pontos") if isinstance(serie, dict) else None
    v = sorted(float(p) for p in (brutos if isinstance(brutos, list) else [])
               if isinstance(p, (int, float)) and not isinstance(p, bool) and math.isfinite(p))
    unicos = [p for i, p in enumerate(v) if i == 0 or p - v[i - 1] > T.EPS]
    return [p for p in unicos if T.EPS < p < dur - T.EPS]


def partes_da_serie(serie, cortes, dur: float) -> list[dict]:
    """Gemeo de partesDaSerie (serie.js). Sem pontos, uma parte: o video inteiro."""
    lim = [0.0, *_pontos(serie, dur), float(dur)]
    partes = []
    for i in range(len(lim) - 1):
        trs = T.recortar(cortes, dur, lim[i], lim[i + 1])
        partes.append({"n": i + 1, "ini": lim[i], "fim": lim[i + 1], "trechos": trs,
                       "saida": _arred(sum(b - a for a, b in trs))})
    return partes


def rotulo(n: int, total: int, formato: str = "parte") -> str:
    return "PARTE %d/%d" % (n, total) if formato == "parte_de_total" else "PARTE %d" % n


def _fonte_em(trechos: list, s: float, fim_inclusivo: bool) -> float:
    """Instante da FONTE `s` segundos depois do comeco da parte (trechos mantidos
    da parte). Numa emenda: o fim do trecho de cima (`fim_inclusivo`) ou o comeco
    do de baixo."""
    acc = 0.0
    for a, b in trechos:
        tam = b - a
        if s < acc + tam - T.EPS or (fim_inclusivo and s <= acc + tam + T.EPS):
            return _arred(a + (s - acc))
        acc += tam
    return _arred(trechos[-1][1]) if trechos else 0.0


def janelas(serie, cortes, dur: float) -> list[dict]:
    """Uma janela por selo: {id, tipo_selo, n, t0, t1, segundos, texto}. t0/t1 em
    tempo da fonte; `segundos` e a duracao na saida. Sem 2 partes ou mais: nenhum."""
    partes = partes_da_serie(serie, cortes, dur)
    if len(partes) < 2:
        return []
    selo = {**SELO_PADRAO, **((serie or {}).get("selo") or {})}
    total = len(partes)
    saida = []
    for p in partes:
        if not p["trechos"] or p["saida"] < 1.0:
            continue                          # parte vazia: nada onde pendurar o selo
        d = min(DURACAO_SELO_S, p["saida"])
        saida.append({"id": "selo-parte-%d" % p["n"], "tipo_selo": "parte", "n": p["n"],
                      "t0": _arred(p["trechos"][0][0]), "t1": _fonte_em(p["trechos"], d, True),
                      "segundos": _arred(d), "da_parte": p["n"], "texto": "*PARTE* %s" % rotulo(p["n"], total, selo["formato"]).split(" ", 1)[1]})
        if selo.get("continua") and p["n"] < total:
            c = min(DURACAO_CONTINUA_S, p["saida"])
            saida.append({"id": "selo-continua-%d" % p["n"], "tipo_selo": "continua", "n": p["n"] + 1,
                          "t0": _fonte_em(p["trechos"], p["saida"] - c, False),
                          "t1": _arred(p["trechos"][-1][1]), "da_parte": p["n"],
                          # o WebM termina um pouco ANTES do fim da parte: o overlay segue ate o fim do
                          # maior dos dois, e um selo que chegasse ao ultimo quadro (parte exportada
                          # sozinha) acrescentava um quadro ao arquivo
                          "segundos": _arred(c - FOLGA_FIM_S),
                          "texto": "Continua na *parte* %d" % (p["n"] + 1)})
    return saida


def topo_do_cabelo(trilha, t0: float, t1: float):
    """O ponto mais alto da cabeca (fracao da tela) entre t0 e t1, ou None sem trilha.
    Amostra por amostra: a caixa-uniao esticaria o cabelo junto com o movimento da cabeca."""
    if not trilha or not trilha.get("caixas"):
        return None
    fps = float(trilha.get("amostras_por_s") or 5.0)
    cx = trilha["caixas"]
    i0, i1 = max(0, int(t0 * fps)), min(len(cx) - 1, int(t1 * fps) + 1)
    topos = [c[1] - FOLGA_CABELO * c[3] for c in cx[i0:i1 + 1] if c]
    return min(topos) if topos else None


def acima_da_cabeca(topo_cabelo, y: float, escala: float) -> tuple[float, float, bool]:
    """(y, escala, coube) para um selo que fica acima de uma cabeca cujo cabelo comeca
    em `topo_cabelo` (fracao da tela; veja `topo_do_cabelo`).

    Sem rosto (None), nada muda. Com rosto, o texto termina um pouco antes do cabelo: sobe
    ate o limite de cima e, se ainda nao couber, encolhe ate ESCALA_MIN. `coube` False:
    nem assim deu (rosto colado no topo); o selo fica no topo, no menor tamanho.
    y sai com 3 casas e a escala com 2, sempre arredondadas para o lado que nao invade."""
    if topo_cabelo is None:
        return y, escala, True
    fim_max = float(topo_cabelo) - MARGEM_CABECA               # onde o texto deve acabar
    alt = ALTURA_SELO * escala
    if fim_max - alt >= TOPO_MIN:
        centro = min(y + DESVIO_CENTRO, fim_max - alt / 2)
        return math.floor((centro - DESVIO_CENTRO) * 1000 + 1e-9) / 1000, escala, True
    cabe = (fim_max - TOPO_MIN) / ALTURA_SELO                  # escala maxima que ainda cabe
    coube = cabe >= ESCALA_MIN
    nova = math.floor(min(escala, cabe) * 100 + 1e-9) / 100 if coube else ESCALA_MIN   # para baixo: nunca invade
    return round(TOPO_MIN + ALTURA_SELO * nova / 2 - DESVIO_CENTRO, 3), nova, coube


def itens(q: dict, cortes=None, parte=None, rosto=None) -> list[dict]:
    """Os selos como itens `motion` (sem arquivo ainda, sem gravar no projeto).
    `cortes`: os trechos mantidos que o export usa (`blocos`); sem eles, os do projeto.
    `parte`: so os selos que ficam nessa parte (exportar uma parte so)."""
    import motion_lib
    dur = float((q.get("video") or {}).get("duracao") or 0)
    if dur <= 0:
        return []
    fora = []
    for j in janelas(q.get("serie"), q.get("cortes") or [] if cortes is None else cortes, dur):
        if parte is not None and j["da_parte"] != parte:
            continue
        continua = j["tipo_selo"] == "continua"
        y0, esc0 = (Y_CONTINUA, ESCALA_CONTINUA) if continua else (Y_SELO, 1.0)
        # o rosto que o selo enfrenta: onde ele esteve durante a janela do selo (tempo da fonte)
        y, esc, coube = acima_da_cabeca(topo_do_cabelo(rosto, j["t0"], j["t1"]), y0, esc0)
        props = motion_lib.validar("titulo", {
            "texto": j["texto"], "segundos": j["segundos"], "y": y, "escala": esc,
            "estilo": "destaque", "marcador": "pilula", "entrada": "pop", "maiusculas": True,
        }, q)
        fora.append({"id": j["id"], "tipo": "titulo", "t0": j["t0"], "t1": j["t1"], "props": props,
                     "x": props["x"], "y": props["y"], "escala": props["escala"],
                     "estado": "fila", "origem": "serie", "da_parte": j["da_parte"], "erro": None,
                     **({} if coube else {"aviso": "o rosto ocupa o topo do quadro: o selo ficou sobre o cabelo"})})
    return fora


def preparar(q: dict, pasta, renderizar, licenca=None, cortes=None, parte=None, rosto=None) -> tuple[list[dict], dict, list[str]]:
    """Renderiza (ou pega do cache) o WebM de cada selo. Devolve (itens com
    arquivo, {id: caminho}, avisos). Nada levanta: se o Remotion falhar o VOX
    exporta sem os selos e diz isso, como com qualquer motion."""
    from pathlib import Path
    import remotion
    pasta = Path(pasta)
    try:
        itens_ = itens(q, cortes, parte, rosto)
    except ValueError as e:
        return [], {}, ["selos da serie ficaram de fora: %s" % e]
    if not itens_:
        return [], {}, []
    if not remotion.disponivel():
        return [], {}, ["selos da serie (PARTE n) ficaram de fora: %s" % remotion.estado()["motivo"]]
    prontos, caminhos, avisos = [], {}, []
    avisos += sorted({"%s: %s" % (it["id"], it["aviso"]) for it in itens_ if it.get("aviso")})
    for it in itens_:
        destino = pasta / "midia" / remotion.novo_nome("titulo", it["props"])
        try:
            renderizar("titulo", it["props"], destino, licenca=licenca)
        except Exception as e:       # noqa: BLE001 - a exportacao segue sem este selo
            avisos.append("selo %s ficou de fora: %s" % (it["id"], e))
            continue
        prontos.append({**it, "arquivo": destino.name, "estado": "ok"})
        caminhos[it["id"]] = destino
    return prontos, caminhos, avisos


def para_previa(itens_: list[dict], pasta, pid: str, *, nome_do_arquivo, situacao, enfileirar, disponivel: bool) -> list[dict]:
    """O estado de cada selo para a PREVIA do player: o mesmo WebM que o export compoe.

    Pronto (arquivo em midia/) -> "ok"; senao entra na fila do Remotion (uma vez) e a tela
    pergunta de novo. `nome_do_arquivo(props)`, `situacao(mid)` e `enfileirar(mid, it, destino)`
    sao do chamador (remotion.novo_nome, FILA.situacao e FILA.enfileirar), para este modulo
    continuar puro e testavel."""
    from pathlib import Path
    pasta = Path(pasta)
    fora = []
    for it in itens_:
        arq = nome_do_arquivo(it["props"])
        destino = pasta / "midia" / arq
        mid = "selo:%s:%s" % (pid, arq)
        erro = None
        if destino.is_file() and destino.stat().st_size > 0:
            estado = "ok"
        else:
            sit = situacao(mid)
            if sit and sit.get("estado") in ("fila", "renderizando", "falhou"):
                estado, erro = sit["estado"], sit.get("erro")
            elif disponivel:
                enfileirar(mid, it, destino)
                estado = "fila"
            else:
                estado, erro = "indisponivel", "Remotion nao esta instalado"
        fora.append({"id": it["id"], "t0": it["t0"], "t1": it["t1"], "x": it["x"], "y": it["y"],
                     "escala": it["escala"], "props": it["props"], "estado": estado,
                     "arquivo": arq if estado == "ok" else None, "erro": erro,
                     "aviso": it.get("aviso")})
    return fora
