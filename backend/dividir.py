"""Tela dividida no render (ffmpeg) -- a mesma conta de motor/divisao.py.

Durante uma divisao a pessoa e CORTADA (crop, escala 1) numa janela de
altura `hb` que comeca em `oy` e e desenhada a partir de y = altura; a
faixa de cima recebe a cor do modelo (ou o cenario) e o elemento. A troca
de enquadramento e um CORTE SECO, no render e no Palco (as referencias
cortam; um fundido da pessoa reenquadrada exigiria dois videos no preview).
A animacao de entrada/saida e a do proprio elemento (0,3-0,45 s). `fundir`
existe para quem quiser o fade da faixa.

`filtros_pessoa` serve para a pessoa E para o alfa do recorte (quando ha
composicao com fundo trocado), para os dois andarem juntos; nesse caso a
faixa colorida vai sobre o fundo (`filtros_faixa`), nao sobre a pessoa.
"""

from __future__ import annotations

from pathlib import Path

import divisao as D
import tempo as T


def _par(v: float) -> int:
    n = int(round(v))
    return n if n % 2 == 0 else n + 1


def _janelas(divisoes, blocos, dur_fonte: float) -> list[dict]:
    """Divisoes com a janela de SAIDA [s0, s1] (ver grafo._janela_na_saida) e
    o enquadramento guardado; as que cairam inteiras num corte somem."""
    import grafo
    fora = []
    for d in divisoes or []:
        try:
            t0, t1 = float(d.get("t0", 0)), float(d.get("t1", 0))
        except (TypeError, ValueError):
            continue
        if t1 <= t0:
            continue
        j = grafo._janela_na_saida(t0, t1, blocos, dur_fonte)
        if j is None:
            continue
        a = max(0.0, min(1.0, float(d.get("altura") or D.ALTURA_MIN)))
        enq = D.enquadramento(a, None)
        if d.get("oy") is not None:
            enq["oy"] = max(0.0, min(1.0 - enq["hb"], float(d["oy"])))
        fora.append({**d, "s0": j[0], "s1": j[1], "altura": a, "hb": enq["hb"], "oy": enq["oy"]})
    return fora


def _fade(s0: float, s1: float) -> str:
    d = min(D.TRANSICAO, max(0.05, (s1 - s0) / 2.0))
    return "fade=t=in:st=%.3f:d=%.3f:alpha=1,fade=t=out:st=%.3f:d=%.3f:alpha=1" % (s0, d, max(s0, s1 - d), d)


def filtros_pessoa(rotulo_in: str, rotulo_out: str, divisoes, blocos, larg: int, alt: int, fps,
                   dur_fonte: float, prefixo: str, cor_faixa: str | None = "cor", fundir: bool = True,
                   cenarios_caminho=None) -> tuple[list[list[str]], list[str]]:
    """Reenquadra `[rotulo_in]` (pessoa ou alfa) durante cada divisao.

    `cor_faixa`: "cor" = a cor/cenario de cada divisao preenche a faixa de
    cima (pessoa sem composicao); "black" = preto (o alfa: faixa sem pessoa);
    None = nao preenche (pessoa em composicao: a faixa vai sobre o fundo).
    Devolve (entradas_extra, partes); sem divisao, `[in]null[out]`.
    """
    divs = _janelas(divisoes, blocos, dur_fonte)
    if not divs:
        return [], ["[%s]null[%s]" % (rotulo_in, rotulo_out)]
    entradas: list[list[str]] = []
    partes = ["[%s]split=%d%s" % (rotulo_in, 1 + len(divs),
                                  "".join("[%s_b%d]" % (prefixo, i) for i in range(1 + len(divs))))]
    corrente = "%s_b0" % prefixo
    for i, d in enumerate(divs, start=1):
        s0, s1 = d["s0"], d["s1"]
        ah = _par(d["altura"] * alt)
        cima = D.eh_cima(d.get("pessoa"))
        yf = (alt - ah) if cima else 0           # onde comeca a faixa do elemento
        yp = 0 if cima else ah                    # onde comeca a pessoa
        fade = _fade(s0, s1) if fundir else None
        en = "enable='between(t,%.3f,%.3f)'" % (s0, s1)
        r = "%s_d%d" % (prefixo, i)
        # faixa de cima
        if cor_faixa:
            cam = None
            if cor_faixa == "cor" and d.get("cenario") and cenarios_caminho:
                cam = cenarios_caminho(d["cenario"])
            if cam is not None:
                entradas.append(["-loop", "1", "-framerate", str(fps), "-i", str(Path(cam))])
                partes.append("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,format=rgba%s[%s_f]"
                              % (-1, larg, max(2, ah), larg, max(2, ah), ("," + fade) if fade else "", r))
                # o indice real da entrada e preenchido pelo chamador (ver `renumerar`)
            else:
                cor = "0x" + (d.get("cor") or D.COR_PADRAO).lstrip("#") if cor_faixa == "cor" else "black"
                # `d=`: a fonte `color` e INFINITA; sem duracao, o video de
                # saida nunca termina e o `-shortest` nao salva (a exportacao
                # de um video de 35 s passou de 37 min em 12/10/2026, medido:
                # frame 8403 aos 4m40s de saida). O mesmo vale para o cenario
                # em loop: por isso o overlay da faixa leva shortest=1.
                partes.append("color=c=%s:s=%dx%d:r=%s:d=%.3f,format=rgba%s[%s_f]"
                              % (cor, larg, max(2, ah), fps, dur_fonte + 1.0, ("," + fade) if fade else "", r))
            partes.append("[%s][%s_f]overlay=0:%d:shortest=1:%s[%s_a]" % (corrente, r, yf, en, r))
            corrente = "%s_a" % r
        # pessoa cortada para a faixa de baixo
        if d["hb"] > 0:
            # em cima, a janela da pessoa ocupa exatamente o que a faixa do elemento deixa (sem fresta de 1 px)
            hb = (alt - ah) if cima else _par(d["hb"] * alt)
            oy = max(0, min(alt - hb, int(round(d["oy"] * alt))))
            partes.append("[%s_b%d]crop=%d:%d:0:%d,format=rgba%s[%s_p]"
                          % (prefixo, i, larg, hb, oy, ("," + fade) if fade else "", r))
            partes.append("[%s][%s_p]overlay=0:%d:%s[%s_c]" % (corrente, r, yp, en, r))
            corrente = "%s_c" % r
        else:
            partes.append("[%s_b%d]nullsink" % (prefixo, i))
    partes.append("[%s]null[%s]" % (corrente, rotulo_out))
    return entradas, partes


def renumerar(partes: list[str], entradas: list[list[str]], idx: int) -> int:
    """As entradas de cenario foram escritas como `[-1:v]`: troca pelo indice
    real, em ordem, a partir de `idx`. Devolve o proximo indice livre."""
    for k in range(len(partes)):
        while "[-1:v]" in partes[k]:
            partes[k] = partes[k].replace("[-1:v]", "[%d:v]" % idx, 1)
            idx += 1
    return idx


def filtros_faixa(rotulo_in: str, rotulo_out: str, divisoes, blocos, larg: int, alt: int, fps,
                  dur_fonte: float, prefixo: str, cenarios_caminho=None, fundir: bool = False) -> tuple[list[list[str]], list[str]]:
    """So a faixa de cima (cor ou cenario), sobre o fundo da composicao.
    Corte seco por padrao (= Palco); `fundir` liga o fade de TRANSICAO s."""
    divs = _janelas(divisoes, blocos, dur_fonte)
    if not divs:
        return [], ["[%s]null[%s]" % (rotulo_in, rotulo_out)]
    entradas: list[list[str]] = []
    partes: list[str] = []
    corrente = rotulo_in
    for i, d in enumerate(divs, start=1):
        s0, s1 = d["s0"], d["s1"]
        ah = _par(d["altura"] * alt)
        yf = (alt - ah) if D.eh_cima(d.get("pessoa")) else 0
        r = "%s_x%d" % (prefixo, i)
        cam = cenarios_caminho(d["cenario"]) if (d.get("cenario") and cenarios_caminho) else None
        if cam is not None:
            entradas.append(["-loop", "1", "-framerate", str(fps), "-i", str(Path(cam))])
            partes.append("[-1:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,format=rgba%s[%s_f]"
                          % (larg, max(2, ah), larg, max(2, ah), ("," + _fade(s0, s1)) if fundir else "", r))
        else:
            partes.append("color=c=0x%s:s=%dx%d:r=%s:d=%.3f,format=rgba%s[%s_f]"
                          % ((d.get("cor") or D.COR_PADRAO).lstrip("#"), larg, max(2, ah), fps, dur_fonte + 1.0,
                             ("," + _fade(s0, s1)) if fundir else "", r))
        partes.append("[%s][%s_f]overlay=0:%d:shortest=1:enable='between(t,%.3f,%.3f)'[%s]" % (corrente, r, yf, s0, s1, r))
        corrente = r
    partes.append("[%s]null[%s]" % (corrente, rotulo_out))
    return entradas, partes


def divisoes_para_legenda(q: dict, blocos, rosto_por_divisao=None) -> list[dict]:
    """[{t0, t1, y_pct}] no tempo da SAIDA, para o caption_styles por a
    legenda na divisa durante cada divisao."""
    v = q.get("video") or {}
    dur = float(v.get("duracao") or 0)
    fora = []
    for d in _janelas(q.get("divisoes"), blocos, dur):
        y = d.get("y_pct_legenda")
        if y is None:
            y = D.y_pct_legenda(d["altura"], None, {"altura": d["altura"], "hb": d["hb"], "oy": d["oy"]},
                                d.get("pessoa"))
        fora.append({"t0": round(d["s0"], 3), "t1": round(d["s1"], 3), "y_pct": float(y)})
    return fora


def rosto_uniao_para(ctx_trilha, t0: float, t1: float):
    """Caixa do rosto no trecho (uniao, margem 4%), ou None."""
    import rosto as _rosto
    try:
        return _rosto.uniao(ctx_trilha, t0, t1, margem=0.04) if ctx_trilha else None
    except Exception:
        return None


__all__ = ["filtros_pessoa", "filtros_faixa", "renumerar", "divisoes_para_legenda", "rosto_uniao_para", "T"]
