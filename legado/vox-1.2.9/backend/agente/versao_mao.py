"""Versao a mao (contrato CONTRATO-VERSAO-MAO.md, 12/10/2026).

"Ajustar a mao" deixa de criar projeto novo: o editor do MESMO projeto
recebe os campos convertidos da edicao.json de uma versao do agente
(entrar_modo_mao), a pessoa mexe nas camadas, e "Salvar versao a mao"
converte de volta e cria versoes/vN com origem "mao" (salvar_mao). Na
exportacao, renders/final.mp4 e ligado a versao (ligar_render).

Tempos SEMPRE da fonte, nos dois sentidos. Cada camada tem id estavel
("k0", "k1"... na ordem da edicao.json; a marca e "marca") para o agente
saber o que a pessoa mexeu.
"""

from __future__ import annotations

import filecmp
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

from agente import trabalho

CAMPOS_MARCA = ("arroba", "pos", "x", "y", "tamanho", "cor", "cor_fundo", "estilo", "opacidade", "fonte")
# o que a versao resolvida tem e uma versao a mao nova nao herda
FORA_DA_BASE = ("arquivos", "duracao_saida", "sem_render", "versao", "criado_em", "notas", "pedido",
                "origem", "base", "camadas", "manter", "marca", "legenda", "zoom", "audio", "fundo", "correcoes",
                "divisoes", "divisoes_resolvidas")


def _fundo_padrao() -> dict:
    try:
        import composicao
        return dict(composicao.FUNDO_PADRAO)
    except Exception:  # sem o motor no caminho (teste isolado): o minimo do formato
        return {"modo": "nenhum", "arquivo": None, "cenario_id": None, "tipo": None}


def _num(v) -> str:
    return ("%.2f" % float(v)).rstrip("0").rstrip(".").replace(".", ",") if v is not None else "?"


def _seg(v) -> str:
    return ("%.1f" % float(v)).replace(".", ",")


def _ids(camadas: list) -> list[dict]:
    """Copia das camadas com id estavel: o que ja tem fica, o resto ganha kN."""
    out, usados = [], set()
    for i, c in enumerate(camadas or []):
        c = dict(c)
        cid = c.get("id")
        if not cid or cid in usados or cid == "marca":
            cid = "k%d" % i
            while cid in usados:
                cid += "_"
        c["id"] = cid
        usados.add(cid)
        out.append(c)
    return out


def _destino_unico(pasta: Path, origem: Path) -> Path:
    """Nome livre em `pasta`; o mesmo arquivo (mesmo conteudo) e reaproveitado."""
    pasta.mkdir(parents=True, exist_ok=True)
    base, ext = origem.stem, origem.suffix
    n = 1
    while True:
        cand = pasta / ("%s%s" % (base, ext) if n == 1 else "%s-%d%s" % (base, n, ext))
        if not cand.exists():
            return cand
        try:
            if cand.stat().st_size == origem.stat().st_size and filecmp.cmp(cand, origem, shallow=False):
                return cand
        except OSError:
            pass
        n += 1


def _para_midia(trab: Path, pasta_projeto: Path, arquivo: str) -> str | None:
    """assets/x -> <projeto>/midia/<nome unico>; devolve o nome em midia/."""
    if not arquivo:
        return None
    src = (Path(trab) / arquivo).resolve()
    if not src.is_file() or Path(trab).resolve() not in src.parents:
        return None
    dst = _destino_unico(Path(pasta_projeto) / "midia", src)
    if not dst.exists():
        trabalho._ligar_ou_copiar(src, dst)
    return dst.name


def _props_motion(trab: Path, arquivo: str) -> dict:
    f = Path(trab) / (arquivo + ".props.json")
    if not f.exists():
        f = (Path(trab) / arquivo).with_suffix(".props.json")
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _divisoes_para_editor(ed: dict, motion: list, elementos: list) -> list:
    """Tela dividida da versao -> `divisoes` do project.json (mesmo formato que o editor e o render leem).

    Usa `divisoes_resolvidas` (com `oy` e `y_pct_legenda` ja calculados pelo `vox montar`); se so houver o
    `divisoes` bruto, entra o bruto: o render e a legenda comum recalculam `oy` e a posicao da legenda (a premium
    tambem, em `legenda_premium.planos_nas_divisoes`). Sem divisao na versao, a lista fica VAZIA: o
    projeto nao pode mostrar as divisoes de outra versao (sair do modo a mao restaura as de antes). Cada camada
    que cruza uma divisao ganha `divisao: id`; a divisao e `fixa`, entao o `podar` do chat so a tira se a pessoa
    pedir (o `podar` apagava a divisao sem camada ligada)."""
    brutas = ed.get("divisoes_resolvidas") or ed.get("divisoes") or []
    divs = []
    for i, d in enumerate(brutas):
        if not isinstance(d, dict):
            continue
        try:
            t0, t1 = float(d["t0"]), float(d["t1"])
            altura = float(d["altura"]) if d.get("altura") is not None else 0.40
        except (KeyError, TypeError, ValueError):
            continue                                                # divisao sem tempo ou com numero ruim: nao entra
        if not (0 <= t0 < t1):
            continue
        item = {"id": str(d.get("id") or "dv%d" % (i + 1)), "t0": t0, "t1": t1, "altura": altura,
                # `fixa`: veio da versao; o `podar` do chat nao a apaga so porque nenhuma camada a referencia
                # (uma divisao so de cor, ou uma camada que cruza duas, ficariam sem vinculo)
                "fixa": True}
        cor = str(d.get("cor") or "").lstrip("#")
        if re.fullmatch(r"[0-9A-Fa-f]{6}", cor):                    # vai para o filtro do ffmpeg: so hexadecimal
            item["cor"] = cor.upper()
        for k in ("oy", "y_pct_legenda"):
            try:
                if d.get(k) is not None:
                    item[k] = float(d[k])
            except (TypeError, ValueError):
                pass
        if d.get("pessoa") == "cima":
            item["pessoa"] = "cima"
        if d.get("cenario"):
            item["cenario"] = str(d["cenario"])
        divs.append(item)
    for c in list(motion) + list(elementos):
        for d in divs:
            if float(c.get("t0") or 0) < d["t1"] and float(c.get("t1") or 0) > d["t0"]:
                c["divisao"] = d["id"]
                break
    return divs


# ================================================== edicao -> editor =====
def edicao_para_editor(trab, pasta_projeto, ed: dict, projeto: dict) -> dict:
    """Patch do project.json (secao 3 do contrato) a partir de uma edicao.json."""
    trab, pasta_projeto = Path(trab), Path(pasta_projeto)
    patch: dict = {}
    patch["cortes"] = [{"id": "m%d" % i, "inicio": float(a), "fim": float(b), "ativo": True}
                       for i, (a, b) in enumerate(ed.get("manter") or [])]
    motion, elementos = [], []
    for c in _ids(ed.get("camadas")):
        nome = _para_midia(trab, pasta_projeto, c.get("arquivo") or "")
        comum = {"id": c["id"], "t0": float(c.get("t0") or 0), "t1": float(c.get("t1") or 0),
                 "arquivo": nome, "asset": c.get("arquivo")}
        if c.get("rotulo"):
            comum["rotulo"] = c["rotulo"]
        if c.get("tipo") == "motion":
            pj = _props_motion(trab, c.get("arquivo") or "")
            props = dict(pj.get("props") or {})
            motion.append({**comum, "tipo": pj.get("tipo") or c.get("modelo") or "motion",
                           "estado": "ok" if nome else "falhou", "props": props,
                           "x": c.get("x", props.get("x", 0.5)), "y": c.get("y", props.get("y", 0.5)),
                           "escala": c.get("escala", props.get("escala", 1.0)),
                           **({} if nome else {"erro": "o WebM %s nao esta em assets/" % c.get("arquivo")})})
        else:
            elementos.append({**comum, "x": c.get("x", 0.5), "y": c.get("y", 0.5),
                              "escala": c.get("largura", 0.5), "rot": c.get("rot", 0),
                              "opacidade": c.get("opacidade", 1.0),
                              "entrada": c.get("entrada"), "saida": c.get("saida")})
    patch["motion"], patch["elementos"] = motion, elementos
    patch["divisoes"] = _divisoes_para_editor(ed, motion, elementos)

    marca_antes = dict(projeto.get("marca") or {})
    m = ed.get("marca")
    if m:
        patch["marca"] = {**marca_antes, **{k: m[k] for k in CAMPOS_MARCA if k in m}, "ativa": True,
                          "id": "marca"}
    else:
        patch["marca"] = {**marca_antes, "ativa": False, "id": "marca"}

    leg = ed.get("legenda")
    patch["legenda"] = {"estilo": (leg or {}).get("estilo"), "ajustes": dict((leg or {}).get("ajustes") or {}),
                        "ativa": bool((leg or {}).get("estilo"))}
    if (leg or {}).get("planos"):
        # legenda premium: estilo e palavra de destaque de cada bloco
        patch["legenda"]["planos"] = leg["planos"]
    if ed.get("correcoes"):
        patch["legenda"]["correcoes"] = ed["correcoes"]

    z, au = ed.get("zoom") or {}, ed.get("audio") or {}
    auto = dict(projeto.get("auto") or {})
    auto.update({"remover_silencios": False,
                 "zoom_alternado": bool(z.get("alternado")),
                 "zoom_dinamico": bool(z.get("lento")),
                 "zoom_trechos": list(z.get("trechos") or []),
                 "normalizar": bool(au.get("normalizar")),
                 "reduzir_ruido": bool(au.get("reduzir_ruido")),
                 "melhorar_voz": bool(au.get("melhorar_voz"))})
    if z.get("intensidade") is not None:
        auto["zoom_alternado_intensidade"] = z["intensidade"]
    if z.get("lento_intensidade") is not None:
        auto["zoom_intensidade"] = z["lento_intensidade"]
    patch["auto"] = auto

    f = ed.get("fundo")
    fundo = _fundo_padrao()
    if f and (f.get("cenario") or f.get("arquivo")):
        fundo["modo"] = "cenario"
        if f.get("cenario"):
            fundo["cenario_id"] = f["cenario"]
        else:
            fundo["arquivo"] = _para_midia(trab, pasta_projeto, f["arquivo"])
            fundo["asset"] = f["arquivo"]
            fundo["tipo"] = "video" if str(f["arquivo"]).lower().endswith((".mp4", ".mov", ".webm")) else "imagem"
        for k in ("desfoque", "sombra", "color_match", "borda", "contencao", "escala", "pos_x", "pos_y"):
            if k in f:
                fundo[k] = f[k]
    patch["fundo"] = fundo

    trilhas = json.loads(json.dumps(projeto.get("trilhas") or {}))
    if "trechos" in au or "desvinculado" in au:
        patch["audio_trechos"] = [dict(t) for t in (au.get("trechos") or [])]
        trilhas.setdefault("A1", {})["desvinculada"] = bool(au.get("desvinculado"))
    else:
        trilhas.setdefault("A1", {}).setdefault("desvinculada", False)
    patch["trilhas"] = trilhas
    return patch


# ================================================== editor -> edicao =====
def _de_midia(trab: Path, pasta_projeto: Path, nome: str | None, asset: str | None) -> str | None:
    """midia/<nome> -> caminho em assets/. Igual ao asset de origem: o mesmo
    caminho; senao o arquivo de midia e ligado em assets/ com nome livre."""
    if not nome:
        return asset
    f = Path(pasta_projeto) / "midia" / nome
    if asset:
        a = Path(trab) / asset
        try:
            if a.is_file() and f.is_file() and filecmp.cmp(a, f, shallow=False):
                return asset
        except OSError:
            pass
    if not f.is_file():
        return asset
    dst = _destino_unico(Path(trab) / "assets", f)
    if not dst.exists():
        trabalho._ligar_ou_copiar(f, dst)
    return "assets/" + dst.name


def _divisoes_para_edicao(projeto: dict) -> tuple[list, list]:
    """Divisoes do editor -> `divisoes` bruto da edicao.json, so as que o `vox montar` aceita (9:16, ao menos 1 s,
    faixa de 35 a 50 % da tela). O que ele recusaria nao e gravado em silencio: volta um aviso para as `notas`."""
    try:
        import divisao as D
        amin, amax = D.ALTURA_MIN, D.ALTURA_MAX
    except Exception:  # sem o motor no caminho (teste isolado)
        amin, amax = 0.35, 0.50
    divs, avisos = [], []
    for d in sorted((x for x in (projeto.get("divisoes") or []) if isinstance(x, dict)),
                    key=lambda x: float(x.get("t0") or 0)):
        try:
            t0, t1 = float(d["t0"]), float(d["t1"])
            altura = float(d["altura"]) if d.get("altura") is not None else 0.40
        except (KeyError, TypeError, ValueError):
            continue
        onde = "%s–%s s" % (_seg(t0), _seg(t1))
        if t1 - t0 < 1.0:
            avisos.append("tela dividida de %s ficou de fora (menos de 1 s)" % onde)
            continue
        if altura >= 1.0:
            avisos.append("tela dividida cobrindo a tela inteira (%s) ficou de fora: a versão aceita faixa de 35 a 50 %%" % onde)
            continue
        item = {"t0": t0, "t1": t1, "altura": round(min(amax, max(amin, altura)), 4)}
        if re.fullmatch(r"[0-9A-Fa-f]{6}", str(d.get("cor") or "").lstrip("#")):
            item["cor"] = str(d["cor"]).lstrip("#").upper()
        if d.get("pessoa") == "cima":
            item["pessoa"] = "cima"
        if d.get("cenario"):
            item["cenario"] = str(d["cenario"])
        divs.append(item)
    return divs, avisos


def editor_para_edicao(projeto: dict, base_ed: dict, trab, pasta_projeto) -> dict:
    """edicao.json nova (origem "mao") a partir do project.json do editor."""
    trab, pasta_projeto = Path(trab), Path(pasta_projeto)
    ed = {k: v for k, v in (base_ed or {}).items() if k not in FORA_DA_BASE}
    cortes = [c for c in (projeto.get("cortes") or []) if isinstance(c, dict) and c.get("ativo", True)]
    ed["manter"] = [[round(float(c["inicio"]), 3), round(float(c["fim"]), 3)]
                    for c in sorted(cortes, key=lambda c: float(c.get("inicio") or 0))]
    ordem = {c["id"]: i for i, c in enumerate(_ids((base_ed or {}).get("camadas")))}
    camadas = []
    for m in projeto.get("motion") or []:
        arq = _de_midia(trab, pasta_projeto, m.get("arquivo"), m.get("asset"))
        if arq and arq != m.get("asset"):
            pj = Path(trab) / (arq + ".props.json")
            if not pj.exists():
                pj.write_text(json.dumps({"tipo": m.get("tipo"), "props": m.get("props") or {}},
                                         ensure_ascii=False), encoding="utf-8")
        c = {"tipo": "motion", "id": m.get("id"), "arquivo": arq, "t0": m.get("t0"), "t1": m.get("t1")}
        # x/y/escala so entram se a pessoa mexeu (o WebM ja vem posicionado pelas props)
        pr = m.get("props") or {}
        for k, padrao in (("x", 0.5), ("y", 0.5), ("escala", 1.0)):
            if m.get(k) is not None and m.get(k) != pr.get(k, padrao):
                c[k] = m[k]
        if any(k in c for k in ("x", "y")):
            c.setdefault("x", m.get("x"))
            c.setdefault("y", m.get("y"))
        if m.get("rotulo"):
            c["rotulo"] = m["rotulo"]
        camadas.append(c)
    for e in projeto.get("elementos") or []:
        if not e.get("arquivo"):
            continue                       # icone do catalogo: nao e camada da edicao.json
        c = {"tipo": "imagem", "id": e.get("id"),
             "arquivo": _de_midia(trab, pasta_projeto, e.get("arquivo"), e.get("asset")),
             "t0": e.get("t0"), "t1": e.get("t1"), "x": e.get("x"), "y": e.get("y"),
             "largura": e.get("escala"), "rot": e.get("rot", 0), "opacidade": e.get("opacidade", 1.0)}
        for k in ("entrada", "saida", "rotulo"):
            if e.get(k):
                c[k] = e[k]
        camadas.append(c)
    camadas.sort(key=lambda c: (ordem.get(c.get("id"), 10 ** 6), float(c.get("t0") or 0)))
    ed["camadas"] = camadas
    divs, avisos_div = _divisoes_para_edicao(projeto)
    if divs:
        ed["divisoes"] = divs                  # o `vox montar` recalcula `oy` e a legenda com o rosto de cada trecho

    m = projeto.get("marca") or {}
    ed["marca"] = {k: m.get(k) for k in CAMPOS_MARCA if k in m} if m.get("ativa") else None
    leg = projeto.get("legenda") or {}
    ed["legenda"] = ({"estilo": leg.get("estilo"), "ajustes": dict(leg.get("ajustes") or {})}
                     if leg.get("ativa", True) and leg.get("estilo") else None)
    if ed["legenda"] and leg.get("planos"):
        ed["legenda"]["planos"] = leg["planos"]
    corr = leg.get("correcoes") or (base_ed or {}).get("correcoes")
    if corr:
        ed["correcoes"] = corr

    a = projeto.get("auto") or {}
    ed["zoom"] = {"alternado": bool(a.get("zoom_alternado")),
                  "intensidade": a.get("zoom_alternado_intensidade"),
                  "lento": bool(a.get("zoom_dinamico")), "lento_intensidade": a.get("zoom_intensidade"),
                  "trechos": list(a.get("zoom_trechos") or [])}
    au = {"normalizar": bool(a.get("normalizar")), "reduzir_ruido": bool(a.get("reduzir_ruido")),
          "melhorar_voz": bool(a.get("melhorar_voz"))}
    a1 = ((projeto.get("trilhas") or {}).get("A1") or {})
    if a1.get("desvinculada") or projeto.get("audio_trechos"):
        au["desvinculado"] = bool(a1.get("desvinculada"))
        au["trechos"] = [dict(t) for t in (projeto.get("audio_trechos") or [])]
    ed["audio"] = au

    f = projeto.get("fundo") or {}
    if f.get("modo") == "cenario" and (f.get("cenario_id") or f.get("arquivo")):
        fd = {"cenario": f["cenario_id"]} if f.get("cenario_id") else \
            {"arquivo": _de_midia(trab, pasta_projeto, f.get("arquivo"), f.get("asset"))}
        for k in ("desfoque", "sombra", "color_match"):
            if k in f:
                fd[k] = f[k]
        ed["fundo"] = fd
    else:
        ed["fundo"] = None

    base = (projeto.get("modo_mao") or {}).get("base") or (base_ed or {}).get("versao")
    ed.update({"origem": "mao", "base": base, "pedido": "ajuste à mão",
               "notas": diferencas(base_ed or {}, ed, base)})
    if avisos_div:
        ed["notas"] += ("; " if not ed["notas"].startswith("sem mudanças") else " | ") + "; ".join(avisos_div)
    return ed


def _nome(c: dict) -> str:
    if c.get("rotulo"):
        return str(c["rotulo"])
    return "%s %s" % ("card" if c.get("tipo") == "motion" else "imagem", Path(str(c.get("arquivo") or "?")).stem)


def _cobertura_falta(manter: list, trechos: list) -> list[tuple[float, float]]:
    """Partes do que ficava (manter) que nenhum trecho de audio cobre mais."""
    falta = []
    for a, b in manter:
        pedacos = [(a, b)]
        for t in trechos:
            t0, t1 = float(t.get("t0") or 0), float(t.get("t1") or 0)
            novo = []
            for x, y in pedacos:
                if t1 <= x or t0 >= y:
                    novo.append((x, y))
                    continue
                if t0 > x:
                    novo.append((x, t0))
                if t1 < y:
                    novo.append((t1, y))
            pedacos = novo
        falta += [(x, y) for x, y in pedacos if y - x >= 0.05]
    return falta


def _chave_divisoes(ed: dict) -> list:
    """As divisoes de uma edicao em forma comparavel: ordenadas, com a altura padrao e so "cima" como pessoa
    (o bruto pode omitir a altura e dizer "baixo"; o que volta do editor sempre traz a altura)."""
    out = []
    for d in ed.get("divisoes") or []:
        try:
            out.append((round(float(d["t0"]), 2), round(float(d["t1"]), 2),
                        round(float(d.get("altura") if d.get("altura") is not None else 0.40), 3), d.get("pessoa") == "cima"))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out)


def diferencas(base_ed: dict, ed: dict, base: str | None = None) -> str:
    """Resumo legivel do que a pessoa mudou em relacao a versao base."""
    partes = []
    bm, nm = base_ed.get("marca"), ed.get("marca")
    if bm and not nm:
        partes.append("@ removido")
    elif nm and not bm:
        partes.append("@ adicionado")
    elif bm and nm:
        if (nm.get("x"), nm.get("y")) != (bm.get("x"), bm.get("y")) and nm.get("x") is not None:
            partes.append("@ movido para x=%s y=%s" % (_num(nm.get("x")), _num(nm.get("y"))))
        elif nm.get("pos") != bm.get("pos"):
            partes.append("@ movido para %s" % nm.get("pos"))
        if "tamanho" in bm and nm.get("tamanho") != bm.get("tamanho"):
            partes.append("@ redimensionado para %s" % nm.get("tamanho"))

    antes = {c["id"]: c for c in _ids(base_ed.get("camadas"))}
    depois = {c["id"]: c for c in ed.get("camadas") or []}
    for cid, c in antes.items():
        if cid not in depois:
            partes.append("%s apagado" % _nome(c))
    for cid, c in depois.items():
        b = antes.get(cid)
        if b is None:
            partes.append("%s adicionado em %s–%s s" % (_nome(c), _seg(c.get("t0") or 0), _seg(c.get("t1") or 0)))
            continue
        if c.get("x") is not None and (c.get("x"), c.get("y")) != (b.get("x"), b.get("y")):
            partes.append("%s movido para x=%s y=%s" % (_nome(c), _num(c.get("x")), _num(c.get("y"))))
        tam_c = c.get("largura", c.get("escala"))
        tam_b = b.get("largura", b.get("escala"))
        if tam_c is not None and tam_b is not None and float(tam_c) != float(tam_b):
            partes.append("%s redimensionado para %s" % (_nome(c), _num(tam_c)))
        if (float(c.get("t0") or 0), float(c.get("t1") or 0)) != (float(b.get("t0") or 0), float(b.get("t1") or 0)):
            partes.append("%s agora em %s–%s s" % (_nome(c), _seg(c.get("t0") or 0), _seg(c.get("t1") or 0)))

    bd, nd = _chave_divisoes(base_ed), _chave_divisoes(ed)
    if bd != nd:
        partes.append("tela dividida mudada (%d trecho%s)" % (len(nd), "" if len(nd) == 1 else "s"))

    # tolerancia de um quadro: gravar() prende os cortes na grade de quadros
    bman, nman = base_ed.get("manter") or [], ed.get("manter") or []
    if len(bman) != len(nman) or any(abs(float(x) - float(y)) > 0.05
                                     for p, q in zip(bman, nman) for x, y in zip(p, q)):
        partes.append("cortes do vídeo mudados (%d trechos)" % len(ed.get("manter") or []))
    au = ed.get("audio") or {}
    if au.get("desvinculado"):
        manter = [(float(a), float(b)) for a, b in (ed.get("manter") or [])]
        for x, y in _cobertura_falta(manter, au.get("trechos") or []):
            partes.append("áudio cortado %s–%s s" % (_seg(x), _seg(y)))
        for t in au.get("trechos") or []:
            if float(t.get("volume", 1) or 0) != 1.0:
                partes.append("volume %s em %s–%s s" % (_num(t.get("volume")), _seg(t.get("t0") or 0),
                                                      _seg(t.get("t1") or 0)))
    bl, nl = base_ed.get("legenda"), ed.get("legenda")
    if bool(bl) != bool(nl):
        partes.append("legenda %s" % ("desligada" if bl else "ligada"))
    elif bl and nl and (bl.get("estilo"), bl.get("ajustes") or {}) != (nl.get("estilo"), nl.get("ajustes") or {}):
        partes.append("legenda ajustada")
    if not partes:
        return "sem mudanças em relação à %s" % (base or "versão base")
    return "; ".join(partes)


# ================================================== modo a mao ==========
def _ler_proj(pasta_projeto: Path) -> dict:
    return json.loads((Path(pasta_projeto) / "project.json").read_text(encoding="utf-8"))


def _escrever_proj(pasta_projeto: Path, p: dict) -> dict:
    (Path(pasta_projeto) / "project.json").write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def edicao_da_versao(pasta_projeto, versao: str) -> dict:
    if not re.fullmatch(r"v\d{1,4}", versao or ""):
        raise ValueError("versao invalida")
    f = trabalho.pasta(pasta_projeto) / "versoes" / versao / "edicao.json"
    if not f.exists():
        raise FileNotFoundError("versao %s nao existe" % versao)
    ed = json.loads(f.read_text(encoding="utf-8"))
    ed.setdefault("versao", versao)
    return ed


def entrar_modo_mao(pasta_projeto, versao: str, gravar=None) -> dict:
    """Editor do MESMO projeto passa a mostrar a versao. O estado anterior
    fica em agente/editor_antes_modo_mao.json (so na primeira vez; nada e
    apagado). `gravar(p)`: a porta de gravacao do app (revisao, cortes)."""
    pasta_projeto = Path(pasta_projeto)
    ed = edicao_da_versao(pasta_projeto, versao)
    p = _ler_proj(pasta_projeto)
    snap = pasta_projeto / "agente" / "editor_antes_modo_mao.json"
    if not snap.exists():
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    p.update(edicao_para_editor(trabalho.pasta(pasta_projeto), pasta_projeto, ed, p))
    p["modo_mao"] = {"base": versao, "desde": datetime.now().isoformat(timespec="seconds")}
    return gravar(p) if gravar else _escrever_proj(pasta_projeto, p)


def _proxima(trab: Path) -> str:
    nums = [int(x.name[1:]) for x in (Path(trab) / "versoes").glob("v*") if x.name[1:].isdigit()]
    return "v%d" % (max(nums, default=0) + 1)


def salvar_mao(pasta_projeto, projeto: dict | None = None, gravar=None) -> dict:
    """project.json atual -> versoes/vN (origem "mao", sem_render ate exportar)."""
    pasta_projeto = Path(pasta_projeto)
    p = projeto if projeto is not None else _ler_proj(pasta_projeto)
    mm = p.get("modo_mao") or {}
    if not mm.get("base"):
        raise ValueError("o projeto nao esta no modo à mão")
    trab = trabalho.pasta(pasta_projeto)
    base_ed = edicao_da_versao(pasta_projeto, mm["base"])
    ed = editor_para_edicao(p, base_ed, trab, pasta_projeto)
    v = _proxima(trab)
    vdir = trab / "versoes" / v
    vdir.mkdir(parents=True)
    ed.update({"versao": v, "criado_em": datetime.now().isoformat(timespec="seconds"), "sem_render": True})
    (vdir / "edicao.json").write_text(json.dumps(ed, indent=1, ensure_ascii=False), encoding="utf-8")
    from agente import sessao
    sessao.historico_add(pasta_projeto, {"papel": "versao", "versao": v,
                                         "texto": "versão %s à mão salva: %s" % (v, ed["notas"])})
    # a proxima gravacao parte desta versao; a exportacao liga o render nela
    p["modo_mao"] = {**mm, "base": v, "ultima": v}
    if gravar:
        gravar(p)
    else:
        _escrever_proj(pasta_projeto, p)
    return {"versao": v, "rotulo": "%s à mão" % v, "versoes": trabalho.versoes(trab)}


def ligar_render(pasta_projeto, final_mp4) -> str | None:
    """Depois de exportar no modo a mao: renders/final.mp4 vira o final.mp4
    da versao a mao mais nova que ainda nao tem render. Devolve a versao."""
    trab = trabalho.pasta(pasta_projeto)
    final_mp4 = Path(final_mp4)
    if not final_mp4.is_file():
        return None
    for v in reversed(trabalho.versoes(trab)):
        if v.get("origem") != "mao":
            continue
        if not v.get("sem_render"):
            return None
        vdir = trab / "versoes" / v["versao"]
        # COPIA, nunca link: a proxima exportacao reescreve renders/final.mp4
        # no mesmo inode e mudaria o final da versao junto
        shutil.copy2(final_mp4, vdir / "final.mp4")
        f = vdir / "edicao.json"
        ed = json.loads(f.read_text(encoding="utf-8"))
        ed["sem_render"] = False
        f.write_text(json.dumps(ed, indent=1, ensure_ascii=False), encoding="utf-8")
        return v["versao"]
    return None


def ligar_render_em(pasta_projeto, final_mp4, versao: str) -> None:
    """Exportar UMA versao a mao escolhida: o render vira o final.mp4 dela
    (copia; a proxima exportacao reescreve renders/final.mp4)."""
    vdir = trabalho.pasta(pasta_projeto) / "versoes" / versao
    shutil.copy2(Path(final_mp4), vdir / "final.mp4")
    f = vdir / "edicao.json"
    ed = json.loads(f.read_text(encoding="utf-8"))
    ed["sem_render"] = False
    f.write_text(json.dumps(ed, indent=1, ensure_ascii=False), encoding="utf-8")


def sair_modo_mao(pasta_projeto, projeto: dict | None = None, gravar=None) -> dict:
    """Volta o editor ao que era antes do modo a mao, sem perder nada.

    1) Se o editor tem mudancas em relacao a versao base (mesmo criterio das
       `notas` de salvar_mao), elas viram uma versao a mao antes de sair.
    2) agente/editor_antes_modo_mao.json volta para o project.json (sem
       `modo_mao`) e o arquivo e RENOMEADO com a hora (nada e apagado), para
       que a proxima entrada no modo a mao guarde o editor daquele momento.
    Devolve {"projeto": <project.json>, "versoes": [...], "salvou": "vN"|None}."""
    pasta_projeto = Path(pasta_projeto)
    p = projeto if projeto is not None else _ler_proj(pasta_projeto)
    mm = p.get("modo_mao") or {}
    trab = trabalho.pasta(pasta_projeto)
    salvou = None
    if mm.get("base"):
        base_ed = edicao_da_versao(pasta_projeto, mm["base"])
        ed = editor_para_edicao(p, base_ed, trab, pasta_projeto)
        if not str(ed.get("notas") or "").startswith("sem mudanças"):
            salvou = salvar_mao(pasta_projeto, p, gravar=gravar)["versao"]
    snap = pasta_projeto / "agente" / "editor_antes_modo_mao.json"
    if snap.exists():
        antes = json.loads(snap.read_text(encoding="utf-8"))
        guardado = snap.with_name("editor_antes_modo_mao.%s.json"
                                  % datetime.now().strftime("%Y%m%d-%H%M%S"))
        snap.replace(guardado)
    else:
        # sem o retrato (projeto antigo): so sai do modo, o editor fica como esta
        antes = _ler_proj(pasta_projeto)
    antes.pop("modo_mao", None)
    proj = gravar(antes) if gravar else _escrever_proj(pasta_projeto, antes)
    return {"projeto": proj, "versoes": trabalho.versoes(trab), "salvou": salvou}
