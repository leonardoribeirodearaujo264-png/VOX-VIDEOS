"""Controle total das camadas por conversa: tudo o que a pessoa faz a mao na
caixa de transformacao (mover, redimensionar, girar, cor, estilo, entrada e
saida, inicio e fim, travar, apagar, duplicar) o agente e o chat Rapido
fazem pelas ferramentas daqui, para QUALQUER camada: @ (`marca`), legenda
(`legenda`), icones e imagens/manchetes (`elementos`), 3D (`elementos3d`) e
motion do Remotion (`motion`).

Uma camada e sempre identificada pelo `id` que `listar_camadas` devolve. As
posicoes podem ser numeros (x, y em fracao da tela) ou um NOME de lugar
("acima_da_cabeca", "embaixo_centro"...), resolvido com a trilha de rosto e
a caixa da legenda e conferido pelo layout inteligente (ferramentas.posicionar):
nada tapa o rosto nem a legenda, a nao ser com `forcar_posicao`.

`relatorio_quadro` e a parte geometrica da autoconferencia visual: para um
instante, diz o que esta na tela, quanto cada camada cobre do rosto e o que
cruza a legenda ou outra camada. O PNG do quadro (app.quadro_composto) e a
outra parte -- o modelo olha a imagem.
"""
from __future__ import annotations

import copy
import json
import re
import uuid
from pathlib import Path

import arranjo
import rosto as _rosto

TELAS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
def tam_motion(cam: dict) -> tuple[float, float]:
    """(w, h) de um motion a escala 1, do CATALOGO (motion_lib) com as
    variantes -- a mesma conta de ferramentas._tam_motion. A tabela local
    que existia aqui chamava o cartao de "card" (o tipo e "card_noticia") e
    nao conhecia as variantes: "largura 0,5" virava escala 0,833 (75 % da
    tela) e o card saia pela borda ao ir para a direita (uso real 12/10/2026)."""
    from ferramentas import _tam_motion
    return _tam_motion(str(cam.get("tipo") or ""), cam.get("props") or {})

# Nomes de cor em portugues que a pessoa usa falando ("dourado", "vermelho").
CORES = {
    "dourado": "FFD700", "ouro": "FFD700", "amarelo": "FFE600", "branco": "FFFFFF",
    "preto": "000000", "vermelho": "FF2B2B", "azul": "2D7CFF", "azul escuro": "1B3A8A",
    "verde": "2ECC71", "laranja": "FF8C00", "roxo": "8E44AD", "rosa": "FF4FA3",
    "cinza": "9A9A9A", "prata": "C0C0C0", "turquesa": "1ABC9C", "marrom": "8B5A2B",
    "bege": "E8D9B5", "vinho": "7B1E3A", "creme": "FFF4D6", "lilas": "C39BD3",
}

POSICOES = ("acima_da_cabeca", "ao_lado_do_rosto", "embaixo_centro", "em_cima_centro",
            "centro", "canto_superior_esquerdo", "canto_superior_direito",
            "canto_inferior_esquerdo", "canto_inferior_direito", "acima_da_legenda",
            "abaixo_da_legenda")

TIPOS_ANIM = ("aparecer", "deslizar_cima", "deslizar_baixo", "deslizar_esq", "deslizar_dir",
              "crescer", "encolher", "desfocar", "revelar", "nenhuma")
EASES = ("linear", "suave", "elastica", "rebote")
ESTILOS_MARCA = ("pilula", "caixa", "barra", "selo", "texto", "assinatura", "minimal",
                 "contorno", "neon", "logo")


class ErroCamada(ValueError):
    pass


# ================================================================ cores =====
def cor_hex(v, padrao: str | None = None) -> str | None:
    """'dourado' -> 'FFD700'; '#ffd700' -> 'FFD700'; nada -> padrao."""
    if v is None:
        return padrao
    s = str(v).strip().lower().replace("#", "")
    if s in CORES:
        return CORES[s]
    if re.fullmatch(r"[0-9a-f]{6}", s):
        return s.upper()
    if re.fullmatch(r"[0-9a-f]{3}", s):
        return "".join(c * 2 for c in s).upper()
    raise ErroCamada("cor '%s' nao reconhecida: use hex RRGGBB ou um nome (%s)"
                     % (v, ", ".join(sorted(CORES))))


# ============================================================ geometria =====
def tela(p: dict) -> tuple[int, int]:
    return TELAS.get(p.get("formato") or "9:16", (1080, 1920))


def _prop_imagem(ctx: dict, arquivo: str) -> float:
    pasta = ctx.get("pasta")
    try:
        from PIL import Image
        with Image.open(Path(pasta) / "midia" / arquivo) as im:
            return im.height / max(1, im.width)
    except Exception:
        return 0.36


def _medida_marca(m: dict, larg: int, alt: int) -> tuple[float, float]:
    """Caixa aproximada do chip do @ (o PNG de verdade sai do watermark)."""
    tam = float(m.get("tamanho") or 34)
    n = len(str(m.get("arroba") or "@perfil"))
    w = (n * tam * 0.62 + tam * (1.3 if m.get("instagram") else 0) + tam * 1.3) / larg
    h = (tam * 1.9 + (tam * 0.8 if m.get("sublinha") else 0)) / alt
    return (round(min(0.95, w), 4), round(min(0.3, h), 4))


def _centro_marca(m: dict, w: float, h: float) -> tuple[float, float]:
    """x,y do @: livre quando existe; senao o canto do preset (como a tela)."""
    if m.get("x") is not None and m.get("y") is not None:
        return float(m["x"]), float(m["y"])
    pos = str(m.get("pos") or "sup-esq")
    mx, topo, base = 0.063, 0.085, 0.82
    x = mx + w / 2 if pos.endswith("esq") else 1 - mx - w / 2
    y = topo + h / 2 if pos.startswith("sup") else base - h / 2
    return round(x, 4), round(y, 4)


def caixa_de(p: dict, ctx: dict, tipo: str, cam: dict) -> list | None:
    """[x, y, w, h] canto superior esquerdo, fracao da tela -- a mesma regua
    de arranjo.py. None para o que nao tem caixa (legenda sem preset)."""
    larg, alt = tela(p)
    if tipo == "marca":
        w, h = _medida_marca(cam, larg, alt)
        cx, cy = _centro_marca(cam, w, h)
        return [round(cx - w / 2, 4), round(cy - h / 2, 4), w, h]
    if tipo == "legenda":
        preset = None
        try:
            preset = ctx["preset_legenda"]() if ctx.get("preset_legenda") else None
        except Exception:
            preset = None
        if not preset:
            return None
        # tela dividida: neste instante a legenda esta na divisa
        import divisao as _dv
        div = _dv.em(p.get("divisoes"), float(ctx["_instante"])) if ctx.get("_instante") is not None else None
        if div and div.get("y_pct_legenda") is not None:
            preset = {**preset, "y_pct": float(div["y_pct_legenda"])}
        return arranjo.caixa_legenda(preset, (larg, alt))
    if tipo == "elemento":
        if cam.get("arquivo"):
            w = float(cam.get("escala") or 0.8)
            h = w * float(cam.get("proporcao") or _prop_imagem(ctx, cam["arquivo"])) * larg / alt
        else:
            w = float(cam.get("tamanho") or 180) / larg
            h = float(cam.get("tamanho") or 180) / alt
        return [round(float(cam.get("x", 0.5)) - w / 2, 4), round(float(cam.get("y", 0.3)) - h / 2, 4),
                round(w, 4), round(h, 4)]
    if tipo == "3d":
        w = float(cam.get("escala") or 0.42)
        h = w * larg / alt
        return [round(float(cam.get("x", 0.5)) - w / 2, 4), round(float(cam.get("y", 0.32)) - h / 2, 4),
                round(w, 4), round(h, 4)]
    if tipo == "motion":
        esc = float(cam.get("escala") or (cam.get("props") or {}).get("escala") or 1.0)
        tw, th = tam_motion(cam)
        # a composicao prende a largura em 90% do quadro (palavra gigante
        # com escala 2,4 nao "sai pelas laterais")
        w, h = min(0.9, tw * esc), th * esc
        x = float(cam.get("x", (cam.get("props") or {}).get("x", 0.5)))
        y = float(cam.get("y", (cam.get("props") or {}).get("y", 0.3)))
        return [round(x - w / 2, 4), round(y - h / 2, 4), round(w, 4), round(h, 4)]
    return None


def achar(p: dict, id_: str) -> tuple[str, dict, str | None]:
    """(tipo, objeto, nome da lista no projeto). Aceita '@' para a marca."""
    s = str(id_ or "").strip()
    if s in ("marca", "@", "arroba", "marca_dagua"):
        return "marca", p.setdefault("marca", {}), None
    if s in ("legenda", "legendas"):
        return "legenda", p.setdefault("legenda", {}), None
    for lista, tipo in (("elementos", "elemento"), ("elementos3d", "3d"), ("motion", "motion")):
        for cam in p.get(lista) or []:
            if str(cam.get("id")) == s:
                return tipo, cam, lista
    raise ErroCamada("nao ha camada com id '%s'. Use listar_camadas para ver os ids." % s)


def _rotulo(tipo: str, cam: dict) -> str:
    if tipo == "marca":
        return "@ " + str(cam.get("arroba") or "")
    if tipo == "legenda":
        return "legenda"
    if tipo == "elemento":
        return ("manchete " if str(cam.get("arquivo") or "").startswith("manchete_") else "imagem ") + str(cam.get("arquivo")) \
            if cam.get("arquivo") else "icone " + str(cam.get("icone"))
    if tipo == "3d":
        return "3D %s%s" % (cam.get("elemento"), (" '%s'" % cam["texto"]) if cam.get("texto") else "")
    if tipo == "motion":
        pr = cam.get("props") or {}
        return "motion %s '%s'" % (cam.get("tipo"), pr.get("texto") or pr.get("nome") or pr.get("titulo") or "")
    return tipo


def _janela(tipo: str, cam: dict, p: dict) -> tuple[float, float]:
    dur = float((p.get("video") or {}).get("duracao") or 0)
    if tipo == "marca":
        tr = [t for t in (cam.get("trechos") or []) if isinstance(t, (list, tuple)) and len(t) == 2]
        return (float(tr[0][0]), float(tr[-1][1])) if tr else (0.0, dur)
    if tipo == "legenda":
        return (0.0, dur)
    return (float(cam.get("t0") or 0), float(cam.get("t1") or 0))


def _visivel(tipo: str, cam: dict, p: dict, t: float) -> bool:
    if tipo == "marca":
        if not cam.get("ativa"):
            return False
        import divisao as _dv
        if _dv.em(p.get("divisoes"), t):
            return False                     # some na tela dividida (grafo e Palco)
        tr = [x for x in (cam.get("trechos") or []) if isinstance(x, (list, tuple)) and len(x) == 2]
        return (not tr) or any(float(a) <= t <= float(b) for a, b in tr)
    if tipo == "legenda":
        return (cam.get("ativa", True) is not False) and bool(cam.get("estilo"))
    if tipo == "motion" and cam.get("estado") not in (None, "ok", "fila", "renderizando"):
        return False
    a, b = _janela(tipo, cam, p)
    return a <= t <= b


def todas(p: dict) -> list[tuple[str, dict]]:
    fora = [("marca", p.get("marca") or {}), ("legenda", p.get("legenda") or {})]
    fora += [("elemento", e) for e in (p.get("elementos") or [])]
    fora += [("3d", e) for e in (p.get("elementos3d") or [])]
    fora += [("motion", m) for m in (p.get("motion") or [])]
    return fora


def _id(tipo: str, cam: dict) -> str:
    return {"marca": "marca", "legenda": "legenda"}.get(tipo) or str(cam.get("id"))


def _ficha(p: dict, ctx: dict, tipo: str, cam: dict) -> dict:
    a, b = _janela(tipo, cam, p)
    cx = caixa_de(p, ctx, tipo, cam)
    f = {"id": _id(tipo, cam), "tipo": tipo, "rotulo": _rotulo(tipo, cam), "t0": round(a, 2), "t1": round(b, 2),
         "caixa": cx, "travado": bool(cam.get("travado") if tipo != "legenda" else (cam.get("ajustes") or {}).get("travado"))}
    if cx:
        f["centro"] = [round(cx[0] + cx[2] / 2, 3), round(cx[1] + cx[3] / 2, 3)]
    if tipo in ("elemento", "3d", "motion"):
        f["profundidade"] = cam.get("profundidade") or "frente"
    if tipo in ("elemento", "3d", "marca", "motion"):
        f["rot"] = cam.get("rot") or (cam.get("props") or {}).get("rot") if tipo == "motion" else cam.get("rot") or 0
        for k in ("entrada", "saida", "flutuar", "opacidade"):
            if cam.get(k) is not None:
                f[k] = cam[k]
    if tipo == "elemento":
        f.update({k: cam.get(k) for k in ("icone", "arquivo", "cor", "tamanho", "escala") if cam.get(k) is not None})
    if tipo == "marca":
        f.update({k: cam.get(k) for k in ("ativa", "arroba", "estilo", "cor", "cor_fundo", "fonte", "tamanho",
                                          "opacidade", "pos", "instagram", "trechos", "sublinha") if cam.get(k) is not None})
    if tipo == "legenda":
        f.update({"estilo": cam.get("estilo"), "ajustes": cam.get("ajustes") or {}, "ativa": cam.get("ativa", True)})
    if tipo == "3d":
        f.update({k: cam.get(k) for k in ("elemento", "texto", "escala") if cam.get(k) is not None})
    if tipo == "motion":
        pr = cam.get("props") or {}
        f.update({"motion_tipo": cam.get("tipo"), "estado": cam.get("estado"),
                  "escala": cam.get("escala", pr.get("escala")),
                  "texto": pr.get("texto") or pr.get("nome") or pr.get("titulo"),
                  "cor": pr.get("cor"), "cor_destaque": pr.get("corDestaque")})
    return f


def _trilha(ctx: dict):
    try:
        return ctx["rosto"]() if ctx.get("rosto") else None
    except Exception:
        return None


# ============================================================== listar =====
def listar(p: dict, ctx: dict, t: float | None = None) -> dict:
    """Todas as camadas; com `t`, o que esta na tela nesse instante, o rosto
    e os conflitos (o que cobre o rosto ou cruza outra camada)."""
    fichas = [_ficha(p, ctx, tipo, cam) for tipo, cam in todas(p)]
    fora: dict = {"formato": p.get("formato"), "duracao": round(float((p.get("video") or {}).get("duracao") or 0), 2),
                  "camadas": fichas}
    if t is not None:
        fora["instante"] = round(float(t), 2)
        fora["na_tela"] = [f["id"] for (tipo, cam), f in zip(todas(p), fichas) if _visivel(tipo, cam, p, float(t))]
        fora["rosto"] = _rosto.caixa_em(_trilha(ctx), float(t))
        fora["conflitos"] = relatorio_quadro(p, ctx, float(t))["conflitos"]
    return fora


# ===================================================== rosto e conflitos ===
def trilha_rosto(p: dict, ctx: dict, t0: float | None = None, t1: float | None = None) -> dict:
    """Resumo da trilha de rosto num trecho: caixa uniao, amostras a cada
    segundo e onde ha espaco livre (acima da cabeca? dos lados?)."""
    trilha = _trilha(ctx)
    dur = float((p.get("video") or {}).get("duracao") or 0)
    a = float(t0 if t0 is not None else 0.0)
    b = float(t1 if t1 is not None else (dur or a + 5))
    if not trilha or not trilha.get("caixas"):
        return {"tem_trilha": False, "t0": a, "t1": b,
                "nota": "trilha de rosto ainda nao calculada (abra o projeto na tela ou chame de novo em alguns segundos); "
                        "o layout supoe a pessoa no meio"}
    uni = _rosto.uniao(trilha, a, b, margem=0.0)
    amostras = []
    t = a
    while t <= b + 1e-6:
        cx = _rosto.caixa_em(trilha, t)
        if cx:
            amostras.append({"t": round(t, 1), "caixa": [round(v, 3) for v in cx]})
        t += 1.0
    fmt = p.get("formato") or "9:16"
    topo = arranjo.SEGURA_TOPO.get(fmt, 0.1)
    livre_acima = round((uni[1] - topo), 3) if uni else None
    lados = None
    if uni:
        lados = {"esquerda": round(uni[0] - arranjo.MARGEM_LATERAL, 3),
                 "direita": round(1 - (uni[0] + uni[2]) - arranjo.MARGEM_LATERAL, 3)}
    return {"tem_trilha": True, "t0": a, "t1": b, "uniao": [round(v, 3) for v in uni] if uni else None,
            "amostras": amostras, "espaco_livre_acima_da_cabeca": livre_acima, "espaco_livre_nos_lados": lados,
            "cobertura": trilha.get("cobertura")}


def _rosto_para_camada(p: dict, ctx: dict, tipo: str, cam: dict, t: float, div: dict | None):
    """A caixa do rosto que ESTA camada precisa evitar: a uniao no trecho
    inteiro da camada (maximo ao longo do tempo), levada para o quadro de
    saida quando ha tela dividida (a pessoa esta na faixa de baixo)."""
    import divisao as _dv
    trilha = _trilha(ctx)
    if tipo in ("legenda", "marca"):
        r = _rosto.caixa_em(trilha, t)
    else:
        a, b = _janela(tipo, cam, p)
        r = _rosto.uniao(trilha, a, b, margem=0.04) or _rosto.caixa_em(trilha, t)
    if not r:
        return None
    if div:
        enq = _dv.enquadramento(float(div.get("altura") or 0.4), r, div.get("pessoa"))
        if div.get("oy") is not None:
            enq["oy"] = max(0.0, min(1.0 - enq["hb"], float(div["oy"])))
        return _dv.rosto_na_tela(r, enq["altura"], enq, div.get("pessoa"))
    return r


def relatorio_quadro(p: dict, ctx: dict, t: float) -> dict:
    """Geometria do instante t: camadas na tela, cobertura do rosto e cruzamentos.

    O rosto conferido e a UNIAO no trecho de cada camada (nao so este quadro)
    e, na tela dividida, a posicao dele no quadro de SAIDA. `cobre_rosto` e o
    que reprova o quadro (conferir_quadro); um titulo de uma palavra gigante
    com profundidade atras e efeito, nao conflito."""
    import divisao as _dv
    larg, alt = tela(p)
    div = _dv.em(p.get("divisoes"), t)
    rosto_q = _rosto.caixa_em(_trilha(ctx), t)
    if rosto_q and div:
        rosto_q = _rosto_para_camada(p, ctx, "legenda", {}, t, div)
    vis = [(tipo, cam) for tipo, cam in todas(p) if _visivel(tipo, cam, p, t)]
    ctx_t = {**ctx, "_instante": float(t)} if isinstance(ctx, dict) else ctx
    caixas = [(tipo, cam, caixa_de(p, ctx_t, tipo, cam)) for tipo, cam in vis]
    conflitos = []
    for tipo, cam, cx in caixas:
        if not cx:
            continue
        if tipo == "legenda" or (tipo == "motion" and cam.get("profundidade") == "atras"):
            continue
        rosto = _rosto_para_camada(p, ctx, tipo, cam, t, div)
        if rosto:
            inter = arranjo.area_cruzada(cx, rosto)
            if inter > 0:
                pct = int(round(100 * inter / max(1e-6, rosto[2] * rosto[3])))
                if pct >= 2:
                    conflitos.append({"tipo": "cobre_rosto", "id": _id(tipo, cam), "pct_do_rosto": pct,
                                      "texto": "%s cobre %d%% do rosto (uniao no trecho %.1f-%.1f s%s)"
                                      % (_rotulo(tipo, cam), pct, *_janela(tipo, cam, p),
                                         ", tela dividida" if div else "")})
    rosto = rosto_q
    for i, (tipo, cam, cx) in enumerate(caixas):
        for tipo2, cam2, cx2 in caixas[i + 1:]:
            if cx and cx2 and arranjo.cruza(cx, cx2) and "legenda" not in (tipo, tipo2) or \
               (cx and cx2 and "legenda" in (tipo, tipo2) and arranjo.area_cruzada(cx, cx2) > 0.002):
                conflitos.append({"tipo": "sobreposicao", "ids": [_id(tipo, cam), _id(tipo2, cam2)],
                                  "texto": "%s cruza %s" % (_rotulo(tipo, cam), _rotulo(tipo2, cam2))})
    fora_da_tela = [_id(tipo, cam) for tipo, cam, cx in caixas
                    if cx and (cx[0] < -0.01 or cx[1] < -0.01 or cx[0] + cx[2] > 1.01 or cx[1] + cx[3] > 1.01)]
    for i_ in fora_da_tela:
        conflitos.append({"tipo": "fora_da_tela", "id": i_, "texto": "%s sai da tela" % i_})
    muitos = [c for c in vis if c[0] in ("elemento", "3d", "motion")]
    if len(muitos) > 2:
        conflitos.append({"tipo": "densidade", "texto": "%d camadas visuais ao mesmo tempo (regra: no maximo 2 alem da legenda e do @)" % len(muitos)})
    return {"instante": round(t, 2), "rosto": rosto,
            "tela_dividida": ({"id": div.get("id"), "altura": div.get("altura"), "t0": div.get("t0"), "t1": div.get("t1"),
                               "pessoa": "cima" if div.get("pessoa") == "cima" else "baixo"}
                              if div else None),
            "na_tela": [{"id": _id(tipo, cam), "rotulo": _rotulo(tipo, cam), "caixa": cx} for tipo, cam, cx in caixas],
            "conflitos": conflitos}


# ============================================================ posicao =======
def resolver_posicao(p: dict, ctx: dict, nome: str, w: float, h: float, t0: float, t1: float) -> tuple[float, float]:
    """Um nome de lugar vira um centro (x, y) preferido; o layout confere depois."""
    larg, alt = tela(p)
    fmt = p.get("formato") or "9:16"
    topo = arranjo.SEGURA_TOPO.get(fmt, 0.1)
    base = 1 - arranjo.SEGURA_BASE.get(fmt, 0.2)
    m = arranjo.MARGEM_LATERAL
    folga = 0.02
    trilha = _trilha(ctx)
    rosto = _rosto.uniao(trilha, t0, t1, margem=0.04) if trilha else [0.3, 0.18, 0.4, 0.3]
    preset = None
    try:
        preset = ctx["preset_legenda"]() if ctx.get("preset_legenda") else None
    except Exception:
        preset = None
    leg = arranjo.caixa_legenda(preset, (larg, alt)) if preset and (p.get("legenda") or {}).get("ativa", True) else None
    cx_rosto = rosto[0] + rosto[2] / 2
    if nome == "acima_da_cabeca":
        return (cx_rosto, max(topo + h / 2, rosto[1] - folga - h / 2))
    if nome == "ao_lado_do_rosto":
        esq = rosto[0] - m
        dir_ = 1 - (rosto[0] + rosto[2]) - m
        cy = rosto[1] + rosto[3] / 2
        if dir_ >= esq:
            return (min(1 - m - w / 2, rosto[0] + rosto[2] + folga + w / 2), cy)
        return (max(m + w / 2, rosto[0] - folga - w / 2), cy)
    if nome == "embaixo_centro":
        y = base - h / 2
        if leg and arranjo.cruza([0.5 - w / 2, y - h / 2, w, h], leg):
            y = leg[1] - folga - h / 2
        return (0.5, y)
    if nome == "em_cima_centro":
        return (0.5, topo + h / 2)
    if nome == "centro":
        return (0.5, 0.5)
    if nome == "acima_da_legenda":
        y = (leg[1] - folga - h / 2) if leg else base - h / 2
        return (0.5, y)
    if nome == "abaixo_da_legenda":
        y = (leg[1] + leg[3] + folga + h / 2) if leg else base - h / 2
        return (0.5, min(base - h / 2, y))
    cantos = {"canto_superior_esquerdo": (m + w / 2, topo + h / 2),
              "canto_superior_direito": (1 - m - w / 2, topo + h / 2),
              "canto_inferior_esquerdo": (m + w / 2, base - h / 2),
              "canto_inferior_direito": (1 - m - w / 2, base - h / 2)}
    if nome in cantos:
        return cantos[nome]
    raise ErroCamada("posicao '%s' nao existe; use uma de: %s" % (nome, ", ".join(POSICOES)))


# ============================================================ ajustar =======
def _anim(v, atual) -> dict:
    """Normaliza {tipo, dur, ease} vindo do modelo (tipo pode vir sozinho)."""
    if isinstance(v, str):
        v = {"tipo": v}
    if not isinstance(v, dict):
        raise ErroCamada("entrada/saida: informe {tipo, dur, ease}")
    base = dict(atual) if isinstance(atual, dict) else {}
    tipo = v.get("tipo", base.get("tipo", "aparecer"))
    if tipo not in TIPOS_ANIM:
        raise ErroCamada("tipo de animacao '%s' nao existe; use %s" % (tipo, ", ".join(TIPOS_ANIM)))
    ease = v.get("ease", base.get("ease", "suave"))
    if ease not in EASES:
        raise ErroCamada("suavizacao '%s' nao existe; use %s" % (ease, ", ".join(EASES)))
    dur = v.get("dur", base.get("dur", 0.4))
    try:
        dur = max(0.0, min(3.0, float(dur)))
    except (TypeError, ValueError):
        raise ErroCamada("dur da animacao tem de ser numero (segundos)")
    return {"tipo": tipo, "dur": round(dur, 2), "ease": ease}


def ajustar(p: dict, ctx: dict, args: dict, posicionar) -> tuple[str, dict]:
    """Aplica os campos de `args` a camada `args['id']`. Devolve (resumo, patch).

    `posicionar` e ferramentas.posicionar (layout inteligente)."""
    tipo, cam, lista = achar(p, args.get("id"))
    larg, alt = tela(p)
    dur_v = float((p.get("video") or {}).get("duracao") or 0)
    mudou: list[str] = []
    notas: list[str] = []
    patch_divisoes = None
    forcar = bool(args.get("forcar_posicao"))
    travada = bool(cam.get("travado") if tipo != "legenda" else (cam.get("ajustes") or {}).get("travado"))
    quer_mover = any(args.get(k) is not None for k in ("x", "y", "posicao"))
    # travado=false no mesmo pedido e o destravar explicito: ai pode mover
    if travada and quer_mover and args.get("travado") is not False and not forcar:
        raise ErroCamada("a camada %s esta TRAVADA (foi posicionada a mao): nao movo. Se a pessoa quiser mesmo, "
                         "destrave com travado=false ou peca forcar_posicao." % _rotulo(tipo, cam))
    if args.get("travado") is False:
        travada = False

    novo = copy.deepcopy(cam)
    # ------------------------------------------------------------ tempos --
    if tipo in ("elemento", "3d", "motion"):
        t0 = float(args["t0"]) if args.get("t0") is not None else float(novo.get("t0") or 0)
        t1 = float(args["t1"]) if args.get("t1") is not None else float(novo.get("t1") or 0)
        if args.get("t0") is not None or args.get("t1") is not None:
            if t1 <= t0 + 0.3:
                raise ErroCamada("tempos invalidos: t0=%.2f t1=%.2f (precisa durar pelo menos 0,3 s)" % (t0, t1))
            if dur_v and t0 >= dur_v:
                raise ErroCamada("t0 (%.1fs) passa do fim do video (%.1fs)" % (t0, dur_v))
            novo["t0"], novo["t1"] = round(t0, 2), round(min(t1, dur_v or t1), 2)
            mudou.append("tempo %.1f-%.1fs" % (novo["t0"], novo["t1"]))
    elif tipo == "marca":
        if args.get("trechos") is not None:
            tr = args["trechos"]
            if not isinstance(tr, list) or any(not (isinstance(x, (list, tuple)) and len(x) == 2) for x in tr):
                raise ErroCamada("trechos: lista de [t0, t1]")
            novo["trechos"] = [[round(float(a), 2), round(float(b), 2)] for a, b in tr]
            mudou.append("trechos")
        elif args.get("t0") is not None and args.get("t1") is not None:
            novo["trechos"] = [[round(float(args["t0"]), 2), round(float(args["t1"]), 2)]]
            mudou.append("trechos")

    # ----------------------------------------------------------- tamanho --
    if tipo == "elemento":
        if args.get("tamanho") is not None and not novo.get("arquivo"):
            novo["tamanho"] = int(max(40, min(500, float(args["tamanho"]))))
            mudou.append("tamanho %d" % novo["tamanho"])
        if args.get("largura") is not None:
            w = max(0.03, min(1.0, float(args["largura"])))
            if novo.get("arquivo"):
                novo["escala"] = round(w, 4)
            else:
                novo["tamanho"] = int(round(w * larg))
            mudou.append("largura %.0f%%" % (w * 100))
    elif tipo == "3d" and (args.get("largura") is not None or args.get("escala") is not None):
        novo["escala"] = round(max(0.15, min(1.0, float(args.get("largura") if args.get("largura") is not None else args["escala"]))), 4)
        mudou.append("escala %.2f" % novo["escala"])
    elif tipo == "motion" and (args.get("largura") is not None or args.get("escala") is not None):
        if args.get("escala") is not None:
            esc = float(args["escala"])
        else:
            tw = tam_motion(novo)[0]
            esc = float(args["largura"]) / tw
        novo["escala"] = round(max(0.2, min(3.0, esc)), 3)
        mudou.append("escala %.2f" % novo["escala"])
    elif tipo == "marca" and args.get("tamanho") is not None:
        novo["tamanho"] = int(max(14, min(120, float(args["tamanho"]))))
        mudou.append("tamanho %d" % novo["tamanho"])
    elif tipo == "legenda":
        aj = dict(novo.get("ajustes") or {})
        if args.get("tamanho") is not None:
            aj["tamanho"] = int(max(30, min(200, float(args["tamanho"]))))
            mudou.append("tamanho da letra %d" % aj["tamanho"])
        if args.get("largura") is not None:
            aj["margem_lateral_pct"] = round(max(2.0, min(30.0, (1 - float(args["largura"])) / 2 * 100)), 2)
            mudou.append("margens %.1f%%" % aj["margem_lateral_pct"])
        novo["ajustes"] = aj

    # ----------------------------------------------------------- rotacao --
    if args.get("rot") is not None:
        if tipo == "legenda":
            raise ErroCamada("a legenda nao gira (o render nao gira o ASS)")
        novo["rot"] = round(max(-180.0, min(180.0, float(args["rot"]))), 1)
        mudou.append("rotacao %.0f°" % novo["rot"])

    # ----------------------------------------------------------- posicao --
    if quer_mover:
        cx = caixa_de(p, ctx, tipo, novo) or [0.4, 0.4, 0.2, 0.1]
        w, h = cx[2], cx[3]
        a, b = _janela(tipo, novo, p)
        if args.get("posicao"):
            px, py = resolver_posicao(p, ctx, str(args["posicao"]), w, h, a, b)
        else:
            atual_c = [cx[0] + w / 2, cx[1] + h / 2]
            px = float(args["x"]) if args.get("x") is not None else atual_c[0]
            py = float(args["y"]) if args.get("y") is not None else atual_c[1]
        if tipo == "legenda":
            aj = dict(novo.get("ajustes") or {})
            m = float(aj.get("margem_lateral_pct", 6.3))
            aj["desloc_x_pct"] = round(max(-m, min(m, (px - 0.5) * 100)), 2)
            aj["y_pct"] = round(max(8.0, min(92.0, (py + h / 2) * 100)), 2)
            novo["ajustes"] = aj
            mudou.append("posicao (y %.0f%%)" % aj["y_pct"])
        else:
            # o @ tambem passa pelo layout: nunca em cima da legenda nem do
            # rosto (decisao da cliente, 2026-10-11); forcar so se pedido
            # o layout decide: acima da cabeca (pequeno tambem ao lado) ->
            # tela dividida -> cobrir; nunca encolhe para a testa (2026-10-12)
            # 'atras' pedido agora (ou ja gravado e nao mudado): o layout ignora o rosto
            atras_ = (args.get("profundidade") == "atras") or (args.get("profundidade") is None and novo.get("profundidade") == "atras")
            if atras_:
                novo.pop("divisao", None)
            arr = posicionar(ctx, p, a, b, w, h, preferido=(px, py), forcar=forcar,
                             ignorar=_id(tipo, cam), ignorar_rosto=atras_)
            if atras_ and arr.get("modo") in ("tela_dividida", "cobrir"):
                # nem atras coube (outra camada no trecho): vai para a faixa na frente
                novo.pop("profundidade", None)
                notas.append("atras da pessoa nao coube neste trecho; ficou na faixa de cima, na frente")
            novo["x"], novo["y"] = arr["x"], arr["y"]
            if arr.get("divisao"):
                novo["divisao"] = arr["divisao"]
                patch_divisoes = arr.get("patch_divisoes")
            elif novo.get("divisao") and arr.get("modo") in ("livre", "reduzido", "forcado"):
                novo.pop("divisao", None)        # saiu da faixa de cima; a divisao orfa e podada depois
            if tipo == "marca":
                novo["pos"] = novo.get("pos") or "sup-esq"
            if arr.get("nota"):
                notas.append(arr["nota"])
            if tipo == "elemento" and arr.get("escala", 1.0) < 0.999 and (arr["modo"] == "reduzido" or arr.get("regiao") == "lado"):
                if novo.get("arquivo"):
                    novo["escala"] = round(float(novo.get("escala") or 0.8) * arr["escala"], 4)
                else:
                    novo["tamanho"] = int(round(float(novo.get("tamanho") or 180) * arr["escala"]))
            elif tipo == "3d" and arr.get("regiao") == "lado" and arr.get("escala", 1.0) < 0.999:
                novo["escala"] = round(float(novo.get("escala") or 0.42) * arr["escala"], 4)
            mudou.append("posicao (%.2f, %.2f)" % (novo["x"], novo["y"]))

    # -------------------------------------------------------------- cor etc --
    if tipo == "marca":
        for k in ("cor", "cor_fundo"):
            if args.get(k) is not None:
                novo[k] = cor_hex(args[k]); mudou.append("%s %s" % (k, novo[k]))
        if args.get("estilo") is not None:
            if args["estilo"] not in ESTILOS_MARCA:
                raise ErroCamada("estilo do @ '%s' nao existe; use %s" % (args["estilo"], ", ".join(ESTILOS_MARCA)))
            novo["estilo"] = args["estilo"]; mudou.append("estilo " + novo["estilo"])
        for k in ("fonte", "arroba", "sublinha"):
            if isinstance(args.get(k), str):
                v = args[k].strip()
                if k == "arroba" and v and not v.startswith("@"):
                    v = "@" + v
                novo[k] = v; mudou.append(k)
        if args.get("instagram") is not None:
            novo["instagram"] = bool(args["instagram"]); mudou.append("icone instagram %s" % ("on" if novo["instagram"] else "off"))
        if args.get("opacidade") is not None:
            novo["opacidade"] = round(max(0.1, min(1.0, float(args["opacidade"]))), 2); mudou.append("opacidade")
        if args.get("ativa") is not None:
            novo["ativa"] = bool(args["ativa"]); mudou.append("ativa" if novo["ativa"] else "desligada")
        novo.setdefault("ativa", True)
    elif tipo == "legenda":
        aj = dict(novo.get("ajustes") or {})
        for k_arg, k_aj in (("cor", "cor"), ("cor_destaque", "cor_destaque"), ("cor_fundo", "caixa_cor")):
            if args.get(k_arg) is not None:
                aj[k_aj] = cor_hex(args[k_arg]); mudou.append(k_aj)
        if isinstance(args.get("fonte"), str) and args["fonte"].strip():
            aj["fonte"] = args["fonte"].strip(); mudou.append("fonte")
        if args.get("estilo") is not None:
            novo["estilo"] = str(args["estilo"]); novo["ajustes"] = {}; aj = {}; mudou.append("estilo " + novo["estilo"])
        if args.get("ativa") is not None:
            novo["ativa"] = bool(args["ativa"]); mudou.append("ativa" if novo["ativa"] else "desligada")
        novo["ajustes"] = aj if aj or "ajustes" in novo else novo.get("ajustes", {})
    elif tipo == "elemento":
        if args.get("cor") is not None and not novo.get("arquivo"):
            novo["cor"] = cor_hex(args["cor"]); mudou.append("cor " + novo["cor"])
        if args.get("opacidade") is not None:
            novo["opacidade"] = round(max(0.05, min(1.0, float(args["opacidade"]))), 2); mudou.append("opacidade")
    elif tipo == "3d":
        if isinstance(args.get("texto"), str):
            from agente import tres_d
            novo["texto"] = tres_d.validar_texto(args["texto"]); mudou.append("texto '%s'" % novo["texto"])
    elif tipo == "motion":
        pr = dict(novo.get("props") or {})
        if args.get("cor") is not None:
            pr["cor"] = cor_hex(args["cor"]); mudou.append("cor")
        if args.get("cor_destaque") is not None:
            pr["corDestaque"] = cor_hex(args["cor_destaque"]); mudou.append("cor de destaque")
        if isinstance(args.get("texto"), str) and args["texto"].strip():
            chave = "nome" if novo.get("tipo") == "lower_third" else "texto"
            pr[chave] = args["texto"].strip()[:220]; mudou.append("texto")
        if isinstance(args.get("fonte"), str) and args["fonte"].strip():
            pr["fonte"] = args["fonte"].strip(); mudou.append("fonte")
        novo["_props_novas"] = pr

    # ---------------------------------------------------- entrada / saida --
    if tipo != "legenda":
        for k in ("entrada", "saida"):
            if args.get(k) is not None:
                novo[k] = _anim(args[k], novo.get(k)); mudou.append("%s %s" % (k, novo[k]["tipo"]))
        if args.get("flutuar") is not None:
            novo["flutuar"] = bool(args["flutuar"]); mudou.append("flutuar")

    # -------------------------------------------------------- profundidade --
    # "atras da pessoa" so para a PALAVRA GIGANTE (decisao da cliente,
    # 2026-10-11): titulo de uma palavra, maior que a cabeca. O resto precisa
    # ser lido inteiro e fica na frente (acima da cabeca ou tela dividida).
    if args.get("profundidade") is not None:
        prof = str(args["profundidade"])
        if prof not in ("frente", "atras"):
            raise ErroCamada("profundidade '%s' nao existe; use frente ou atras" % prof)
        if prof == "atras":
            import ferramentas as _f
            if tipo != "motion":
                raise ErroCamada("so um titulo (motion) de UMA palavra gigante pode ficar atras da pessoa; "
                                 "%s precisa ser lido inteiro e fica na frente" % tipo)
            ok, motivo = _f.pode_ir_atras(str(cam.get("tipo") or ""), novo.get("props") or cam.get("props") or {})
            if not ok:
                raise ErroCamada(motivo)
            props_n = dict(novo.get("props") or cam.get("props") or {})
            if float(props_n.get("escala") or 1.0) < _f.ESCALA_PALAVRA_GIGANTE:
                props_n["escala"] = _f.ESCALA_PALAVRA_GIGANTE
                novo["props"] = props_n
                novo["escala"] = _f.ESCALA_PALAVRA_GIGANTE
                mudou.append("escala %.2f (palavra gigante)" % _f.ESCALA_PALAVRA_GIGANTE)
            novo["profundidade"] = "atras"
            # atras da pessoa nao combina com a faixa de cima (la nao ha pessoa):
            # sai da divisao (podada depois se ficar orfa) e volta a frente do rosto
            if novo.get("divisao") and not any(k in args for k in ("x", "y", "posicao")):
                # sai da faixa de cima e volta ao layout (ignorando o rosto)
                novo.pop("divisao", None)
                cx_ = caixa_de(p, ctx, tipo, novo) or [0.4, 0.4, 0.2, 0.1]
                a_, b_ = _janela(tipo, novo, p)
                arr_ = posicionar(ctx, p, a_, b_, cx_[2], cx_[3], ignorar=_id(tipo, cam), ignorar_rosto=True)
                if arr_.get("modo") in ("tela_dividida", "cobrir"):
                    raise ErroCamada("atras da pessoa nao coube neste trecho (outra camada ocupa o lugar); "
                                     "a palavra fica na faixa de cima, na frente")
                novo["x"], novo["y"] = arr_["x"], arr_["y"]
                mudou.append("posicao (%.2f, %.2f)" % (novo["x"], novo["y"]))
        else:
            novo.pop("profundidade", None)
        mudou.append("profundidade %s" % prof)

    # -------------------------------------------------------------- trava --
    if args.get("travado") is not None:
        if tipo == "legenda":
            novo.setdefault("ajustes", {})["travado"] = bool(args["travado"])
        else:
            novo["travado"] = bool(args["travado"])
        mudou.append("travado" if args["travado"] else "destravado")
    elif quer_mover and tipo != "legenda":
        # mexeu por pedido: trava, como mover a mao
        novo["travado"] = True

    if not mudou:
        raise ErroCamada("nenhum campo para mudar em %s: informe posicao/x/y, largura/tamanho, rot, cor, "
                         "entrada/saida, t0/t1, travado..." % _rotulo(tipo, cam))

    # ----------------------------------------------------------- aplicar --
    if tipo == "marca":
        patch = {"marca": novo}
    elif tipo == "legenda":
        patch = {"legenda": {k: v for k, v in novo.items() if k in ("estilo", "ajustes", "ativa")}}
    else:
        props_novas = novo.pop("_props_novas", None)
        itens = [novo if str(c.get("id")) == str(cam.get("id")) else c for c in (p.get(lista) or [])]
        patch = {lista: itens}
        if patch_divisoes is not None:
            patch["divisoes"] = patch_divisoes
        if tipo == "motion":
            precisa = (props_novas is not None and props_novas != (cam.get("props") or {}))                 or novo.get("escala") != cam.get("escala") or novo.get("rot") != cam.get("rot")
            if precisa:
                pr = dict(props_novas or novo.get("props") or {})
                pr.update({"x": novo.get("x", pr.get("x", 0.5)), "y": novo.get("y", pr.get("y", 0.3)),
                           "escala": float(novo.get("escala") or pr.get("escala") or 1), "rot": float(novo.get("rot") or 0)})
                pr["segundos"] = round(float(novo["t1"]) - float(novo["t0"]), 3)
                ctx["_motion_reenfileirar"] = (novo["id"], pr)
                notas.append("o motion vai ser renderizado de novo (fila, em segundo plano)")
    return ("%s: %s%s" % (_rotulo(tipo, cam), ", ".join(mudou), ("; " + "; ".join(notas)) if notas else ""), patch)


def apagar(p: dict, id_: str) -> tuple[str, dict]:
    tipo, cam, lista = achar(p, id_)
    if tipo == "marca":
        return ("@ desligado", {"marca": {"ativa": False}})
    if tipo == "legenda":
        return ("legenda desligada", {"legenda": {"ativa": False}})
    return ("%s apagado" % _rotulo(tipo, cam),
            {lista: [c for c in (p.get(lista) or []) if str(c.get("id")) != str(cam.get("id"))]})


def duplicar(p: dict, ctx: dict, id_: str, t0=None, t1=None, posicionar=None) -> tuple[str, dict]:
    tipo, cam, lista = achar(p, id_)
    if tipo in ("marca", "legenda"):
        raise ErroCamada("so icones, imagens, 3D e motion podem ser duplicados")
    novo = copy.deepcopy(cam)
    novo.pop("travado", None)
    if tipo == "elemento":
        usados = [int(m.group(1)) for e in (p.get("elementos") or [])
                  if (m := re.match(r"ia(\d+)$", str(e.get("id") or "")))]
        novo["id"] = "ia%d" % ((max(usados) + 1) if usados else 1)
    elif tipo == "3d":
        novo["id"] = "e3d" + uuid.uuid4().hex[:6]
    else:
        usados = [int(m.group(1)) for e in (p.get("motion") or [])
                  if (m := re.match(r"mo(\d+)$", str(e.get("id") or "")))]
        novo["id"] = "mo%d" % ((max(usados) + 1) if usados else 1)
    if t0 is not None and t1 is not None:
        novo["t0"], novo["t1"] = round(float(t0), 2), round(float(t1), 2)
    elif posicionar is not None:
        # mesmo trecho: o layout acha outro lugar livre
        cx = caixa_de(p, ctx, tipo, novo) or [0.4, 0.4, 0.2, 0.1]
        arr = posicionar(ctx, p, float(novo.get("t0") or 0), float(novo.get("t1") or 0), cx[2], cx[3])
        novo["x"], novo["y"] = arr["x"], arr["y"]
        if arr.get("divisao"):
            novo["divisao"] = arr["divisao"]
    if tipo == "motion":
        # o WebM e compartilhado ate um re-render; marca como copia
        novo["estado"] = cam.get("estado", "ok")
    patch = {lista: list(p.get(lista) or []) + [novo]}
    if posicionar is not None and t0 is None and 'arr' in dir() and arr.get("patch_divisoes") is not None:
        patch["divisoes"] = arr["patch_divisoes"]
    return ("%s duplicado como %s de %.1fs a %.1fs" % (_rotulo(tipo, cam), novo["id"],
                                                        float(novo.get("t0") or 0), float(novo.get("t1") or 0)), patch)


def limpar(p: dict, manter: list[str] | None) -> tuple[str, dict]:
    """Tira tudo da tela menos o que estiver em `manter` (tipos ou ids).
    Padrao: fica legenda e @."""
    manter = [str(x) for x in (manter or ["legenda", "marca"])]
    ids_mantidos = set(manter)
    tipos = {"legenda", "marca", "elementos", "icones", "imagens", "3d", "elementos3d", "motion", "cenas"}
    patch: dict = {}
    tirados = []
    for lista, tipo_nome in (("elementos", "elementos"), ("elementos3d", "3d"), ("motion", "motion"), ("cenas", "cenas")):
        atuais = list(p.get(lista) or [])
        if tipo_nome in ids_mantidos or (lista in ids_mantidos):
            continue
        ficam = [c for c in atuais if str(c.get("id")) in ids_mantidos
                 or (lista == "elementos" and (("icones" in ids_mantidos and not c.get("arquivo"))
                                               or ("imagens" in ids_mantidos and c.get("arquivo"))))]
        if len(ficam) != len(atuais):
            patch[lista] = ficam
            tirados.append("%d de %s" % (len(atuais) - len(ficam), tipo_nome))
    if "marca" not in ids_mantidos and "@" not in ids_mantidos and (p.get("marca") or {}).get("ativa"):
        patch["marca"] = {"ativa": False}; tirados.append("@")
    if "legenda" not in ids_mantidos and (p.get("legenda") or {}).get("ativa", True):
        patch["legenda"] = {"ativa": False}; tirados.append("legenda")
    desconhecidos = [m for m in manter if m not in tipos and m not in ("@",)
                     and not any(str(c.get("id")) == m for _, c in todas(p))]
    if not tirados:
        return ("nao havia nada para tirar (ficou: %s)" % ", ".join(manter), {})
    return ("tirei %s; ficou %s%s" % (", ".join(tirados), ", ".join(manter),
                                      (" (ids desconhecidos ignorados: %s)" % ", ".join(desconhecidos)) if desconhecidos else ""), patch)


def resumo_json(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False)
