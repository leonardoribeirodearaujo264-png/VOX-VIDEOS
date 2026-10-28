"""vox montar: renderiza uma versao a partir do edicao.json do agente.

O agente decide tudo (o que fica, onde cada camada entra, legenda, fundo,
zoom) e escreve num edicao.json. Este modulo so EXECUTA, com o mesmo
renderizador da exportacao do VOX (backend/grafo.py + motor.filtro_audio):
corte por quadro e por amostra, fade nas emendas, legenda por ultimo,
recorte da pessoa quando ha fundo trocado. Assim a versao que o agente
entrega sai igual a uma exportacao do app.

Formato do edicao.json (tempos SEMPRE da fonte, como na transcricao):

    {
      "manter":  [[0.0, 1.46], [2.18, 35.3]],          # trechos que ficam; vazio = inteiro
      "legenda": {"estilo": "08-juridico-premium",      # vox estilos; null = sem legenda
                  "ajustes": {"y_pct": 72, "cor_destaque": "C9A227"}},
      "camadas": [
        {"tipo": "motion", "arquivo": "assets/card.webm", "t0": 5.8, "t1": 10.8,
         "rotulo": "card da noticia"},                 # WebM do `vox motion` (tela cheia, ja posicionado)
        {"tipo": "imagem", "arquivo": "assets/logo.png", "t0": 1, "t1": 4,
         "x": 0.5, "y": 0.18, "largura": 0.5,          # centro e largura em fracao da tela
         "entrada": {"tipo": "aparecer", "dur": 0.3}, "saida": {"tipo": "aparecer", "dur": 0.3}}
      ],
      "fundo":   {"arquivo": "assets/escritorio.jpg", "desfoque": 4, "sombra": 0.4,
                  "color_match": 0.45, "escala": 1, "pos_x": 0, "pos_y": 0},   # null = fundo original
      "zoom":    {"alternado": true, "intensidade": 1.07,           # troca de enquadramento nos cortes
                  "lento": false, "lento_intensidade": 1.04,       # aproximacao lenta no video inteiro
                  "trechos": [{"t0": 12.0, "t1": 14.0, "intensidade": 1.12}]},
      "audio":   {"normalizar": true, "reduzir_ruido": false, "melhorar_voz": true},
      "marca":   {"arroba": "@perfil", "pos": "sup-esq"},                 # opcional
      "divisoes": [{"t0": 12.0, "t1": 17.5, "altura": 0.40,              # tela dividida (tempo da FONTE, >= 1 s):
                    "cor": "0B0B0F", "pessoa": "baixo"}],                # a pessoa fica EMBAIXO (padrao); "cima" so a pedido
      "notas":   "o que voce decidiu e por que"
    }

Saida em versoes/vN/: final.mp4, sem_legenda.mp4, legenda.ass, legenda.srt,
palavras.json (tempo da SAIDA), edicao.json (o pedido + o que foi resolvido)
e capa.jpg. Com --previa: 540 px, rapido, em previas/previa_vN.mp4.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path


class ErroMontar(RuntimeError):
    pass


def _proxima_versao(trab: Path) -> Path:
    vs = [int(p.name[1:]) for p in (trab / "versoes").glob("v*") if p.is_dir() and p.name[1:].isdigit()]
    return trab / "versoes" / ("v%d" % ((max(vs) if vs else 0) + 1))


def _dentro(trab: Path, rel: str) -> Path:
    q = Path(rel)
    q = (q if q.is_absolute() else trab / q).resolve()
    try:
        q.relative_to(trab)
    except ValueError:
        raise ErroMontar("%s fica fora da pasta de trabalho" % rel)
    if not q.exists():
        raise ErroMontar("arquivo nao encontrado: %s" % rel)
    return q


def _chave_imagem(q: dict, blocos, motions: dict, pngs: dict, fundo, marca: dict | None) -> str:
    """O que muda o video SEM a legenda. Duas versoes com a mesma chave tem o
    mesmo sem_legenda.mp4: "sobe a legenda" so queima a legenda de novo."""
    def assinatura(p):
        try:
            st = Path(p).stat()
            return [str(p), st.st_size, int(st.st_mtime)]
        except OSError:
            return [str(p), None]
    base = {"blocos": blocos, "auto": q.get("auto"), "fundo": q.get("fundo"), "formato": q.get("formato"),
            "motion": q.get("motion"), "elementos": q.get("elementos"), "marca": marca or None,
            **({"divisoes": q["divisoes"]} if q.get("divisoes") else {}),
            # audio montado a mao (A1 desvinculada) muda o sem_legenda tambem
            "trilhas": q.get("trilhas"), "audio_trechos": q.get("audio_trechos"),
            "versao_audio": "48k",
            "arquivos": sorted(assinatura(p) for p in list(motions.values()) + list(pngs.values()))
                        + ([assinatura(fundo)] if fundo else [])}
    return hashlib.sha1(json.dumps(base, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def _sem_legenda_igual(trab: Path, chave: str) -> Path | None:
    for p in sorted((trab / "versoes").glob("v*/_chave.txt"), reverse=True):
        try:
            if p.read_text(encoding="utf-8").strip() == chave and (p.parent / "sem_legenda.mp4").exists():
                return p.parent / "sem_legenda.mp4"
        except OSError:
            continue
    return None


def _ligar(origem: Path, destino: Path) -> None:
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def _transcricao_corrigida(trab: Path, ed: dict, vdir: Path, avisar) -> Path:
    """A transcricao que a legenda usa: a da entrada com as `correcoes` do
    edicao.json aplicadas (legenda_texto.aplicar_correcoes). Erro de ASR como
    "saí da temporárias" sai da legenda sem mexer na transcricao original."""
    tr = trab / "entrada" / "transcricao.json"
    corr = ed.get("correcoes") or []
    if not corr or not tr.exists():
        return tr
    import legenda_texto
    dados = json.loads(tr.read_text(encoding="utf-8"))
    palavras, notas = legenda_texto.aplicar_correcoes(dados.get("words") or [], corr)
    destino = vdir / "transcricao_corrigida.json"
    destino.write_text(json.dumps({**dados, "words": palavras}, ensure_ascii=False), encoding="utf-8")
    if avisar:
        for n in notas:
            avisar("passo", "legenda: %s" % n)
    return destino


def _planos_na_corrigida(trab: Path, tr: Path, planos: list) -> list:
    """Os `planos` da legenda premium apontam para os indices de `vox
    transcricao --palavras` (a transcricao da entrada). As `correcoes` podem
    juntar ou separar palavras ("semi -aberto" -> "semiaberto"), e ai o
    indice muda: cada indice vira a palavra da transcricao corrigida que
    esta no mesmo instante."""
    orig = trab / "entrada" / "transcricao.json"
    if Path(tr) == orig or not orig.exists():
        return planos
    a = json.loads(orig.read_text(encoding="utf-8")).get("words") or []
    b = json.loads(Path(tr).read_text(encoding="utf-8")).get("words") or []
    if len(a) == len(b) or not b:
        return planos

    def novo(i):
        try:
            t0 = float(a[int(i)].get("start", 0))
        except (IndexError, TypeError, ValueError):
            return i
        dentro = [k for k, w in enumerate(b) if float(w.get("start", 0)) - 1e-3 <= t0 <= float(w.get("end", 0)) + 1e-3]
        return dentro[0] if dentro else min(range(len(b)), key=lambda k: abs(float(b[k].get("start", 0)) - t0))
    out = []
    for pl in planos:
        if isinstance(pl, dict) and all(k in pl for k in ("de", "ate", "destaque")):
            pl = {**pl, "de": novo(pl["de"]), "ate": novo(pl["ate"]), "destaque": novo(pl["destaque"])}
        out.append(pl)
    return out


def _chave_remotion():
    try:
        import cofre
        return cofre.chave_remotion()
    except Exception:  # noqa: BLE001 -- sem cofre: licenca gratuita
        return None


def _srt(palavras: list[dict], destino: Path, por_bloco: int = 4) -> None:
    def ts(s):
        ms = int(round(s * 1000))
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    linhas, n, bloco = [], 1, []
    for w in palavras:
        bloco.append(w)
        fim_frase = str(w.get("text", "")).strip()[-1:] in ".!?,"
        if len(bloco) >= por_bloco or fim_frase:
            linhas += [str(n), "%s --> %s" % (ts(bloco[0]["start"]), ts(bloco[-1]["end"])),
                       " ".join(str(x.get("text", "")).strip() for x in bloco), ""]
            n += 1
            bloco = []
    if bloco:
        linhas += [str(n), "%s --> %s" % (ts(bloco[0]["start"]), ts(bloco[-1]["end"])),
                   " ".join(str(x.get("text", "")).strip() for x in bloco), ""]
    destino.write_text("\n".join(linhas), encoding="utf-8")


def _trilha_rosto(trab: Path, pj: dict, dur: float):
    """A trilha de rosto do projeto (a mesma do `vox rosto`, com cache), ou None se o detector
    nao puder rodar: a divisao entao supoe o rosto no meio e o `vox montar` avisa."""
    import rosto
    rel = pj.get("fonte_leve") if pj.get("fonte_leve") and (trab / pj["fonte_leve"]).exists() else pj.get("fonte")
    if not rel:
        return None
    try:
        return rosto.trilha(trab / rel, int(pj.get("largura") or 1080), int(pj.get("altura") or 1920), dur,
                            cache=trab / "entrada" / "rosto.json")
    except rosto.RostoIndisponivel:
        return None


def _divisoes(ed: dict, dur: float, trilha) -> list[dict]:
    """`divisoes` do edicao.json -> as divisoes do projeto (motor/divisao.py), com o enquadramento da pessoa
    (`oy`) e o lugar da legenda (`y_pct_legenda`) calculados com o rosto do trecho. A pessoa fica EMBAIXO,
    a menos que o pedido traga `"pessoa": "cima"`."""
    import divisao as D
    import rosto as R
    brutas = ed.get("divisoes") or []
    if not isinstance(brutas, list):
        raise ErroMontar('"divisoes" precisa ser uma lista de {"t0", "t1", "altura"?, "cor"?, "pessoa"?}')
    if brutas and (ed.get("formato") or "9:16") != "9:16":
        raise ErroMontar("a tela dividida so funciona no formato 9:16 (o enquadramento da pessoa e calculado para o quadro vertical)")
    itens = []
    for i, d in enumerate(brutas):
        if not isinstance(d, dict) or "t0" not in d or "t1" not in d:
            raise ErroMontar('divisao %d: precisa de "t0" e "t1" (segundos da fonte)' % (i + 1))
        try:
            t0, t1 = float(d["t0"]), float(d["t1"])
            altura = float(d.get("altura") if d.get("altura") is not None else 0.40)
        except (TypeError, ValueError):
            raise ErroMontar("divisao %d: t0, t1 e altura precisam ser numeros" % (i + 1))
        if not (0.0 <= t0 < t1 <= dur + 1e-6):
            raise ErroMontar("divisao %d: %.2f a %.2f s fica fora do video (0 a %.2f s)" % (i + 1, t0, t1, dur))
        if t1 - t0 < 1.0:
            raise ErroMontar("divisao %d: precisa durar pelo menos 1 s (tem %.2f s)" % (i + 1, t1 - t0))
        if not (D.ALTURA_MIN - 1e-9 <= altura <= D.ALTURA_MAX + 1e-9):
            raise ErroMontar("divisao %d: altura %.2f fora de %.2f a %.2f (fracao da tela ocupada pela faixa do elemento)"
                             % (i + 1, altura, D.ALTURA_MIN, D.ALTURA_MAX))
        cor = str(d.get("cor") or "").lstrip("#")
        if cor and not re.fullmatch(r"[0-9A-Fa-f]{6}", cor):
            raise ErroMontar('divisao %d: "cor" precisa ser hexadecimal de 6 digitos (ex.: "0B0B0F"); veio %r' % (i + 1, d.get("cor")))
        pessoa = d.get("pessoa")
        if pessoa not in (None, "baixo", "cima"):
            raise ErroMontar('divisao %d: "pessoa" e "baixo" (padrao) ou "cima" (so quando a pessoa pedir); veio %r'
                             % (i + 1, pessoa))
        itens.append((t0, t1, altura, pessoa, d))
    itens.sort(key=lambda x: x[0])
    for (a0, a1, *_), (b0, b1, *_) in zip(itens, itens[1:]):
        if b0 < a1 - 1e-9:
            raise ErroMontar("as divisoes %.2f-%.2f s e %.2f-%.2f s se sobrepoem: a pessoa so pode estar num "
                             "enquadramento por vez" % (a0, a1, b0, b1))
    fora = []
    for n, (t0, t1, altura, pessoa, d) in enumerate(itens, start=1):
        pes = "cima" if pessoa == "cima" else None
        rosto = R.uniao(trilha, t0, t1, margem=0.04) if trilha else None
        enq = D.enquadramento(altura, rosto, pes)
        item = {"id": "dv%d" % n, "t0": round(t0, 4), "t1": round(t1, 4), "altura": round(altura, 4),
                "cor": str(d.get("cor") or D.COR_PADRAO).lstrip("#").upper(), "oy": enq["oy"],
                "y_pct_legenda": D.y_pct_legenda(altura, rosto, enq, pes)}
        if pes:
            item["pessoa"] = "cima"
        if d.get("cenario"):
            item["cenario"] = str(d["cenario"])
        fora.append(item)
    return fora


def _conferir_camadas_nas_divisoes(divs: list[dict], camadas: list[dict]) -> None:
    """Durante uma divisao o elemento vive na faixa dele (a de cima, ou a de baixo com a pessoa em cima,
    dentro da area segura). Camada cujo centro cai fora dela, ou imagem que nao cabe, e recusada com o
    lugar certo na mensagem: a pessoa ja foi reenquadrada e o card cairia em cima do rosto."""
    import divisao as D
    tol = 0.02
    for dv in divs:
        pes = dv.get("pessoa")
        bx, by, bw, bh = D.caixa_elemento(dv["altura"], pes)
        cx0, cy0 = D.centro_elemento(dv["altura"], pes)
        for c in camadas:
            t0, t1 = float(c["t0"]), float(c["t1"])
            if not (t0 < dv["t1"] and t1 > dv["t0"]):
                continue
            nome = c.get("rotulo") or c.get("arquivo")
            x, y = c.get("x"), c.get("y")
            if x is None or y is None:
                x, y = c.get("_x"), c.get("_y")
            if x is None or y is None:
                continue                               # sem posicao conhecida (motion sem props): o `vox divisao` orienta
            dentro = (bx - tol <= x <= bx + bw + tol) and (by - tol <= y <= by + bh + tol)
            if dentro and c.get("_alt") is not None:
                dentro = (y - c["_alt"] / 2 >= by - tol) and (y + c["_alt"] / 2 <= by + bh + tol)
            if not dentro:
                raise ErroMontar(
                    "a camada '%s' (%.1f a %.1f s) fica fora da faixa do elemento da tela dividida %.1f a %.1f s "
                    "(%s). A faixa vai de y=%.2f a y=%.2f; o centro certo e x=%.2f, y=%.2f%s. Renderize o card de novo "
                    "nesse lugar (veja `vox divisao`), ou divida a camada em duas: uma fora e outra dentro da divisao. "
                    "(Para motion o `vox montar` confere o CENTRO; a altura do card e com voce: confira o quadro.)"
                    % (nome, t0, t1, dv["t0"], dv["t1"], "pessoa em cima, elemento embaixo" if D.eh_cima(pes) else "pessoa embaixo, elemento em cima",
                       by, by + bh, cx0, cy0, ("; altura maxima do card %.0f%% da tela" % (bh * 100)) if c.get("_alt") else ""))


def _imagens_registradas(trab: Path) -> set[str]:
    """Imagens com origem conhecida: as que `vox baixar`, `vox print` e `vox recorte` gravam em assets/fontes.json
    e as da propria pessoa (pasta entrada/ e midia/). Uma imagem fora disso foi gerada por script."""
    out: set[str] = set()
    f = Path(trab) / "assets" / "fontes.json"
    try:
        for e in json.loads(f.read_text(encoding="utf-8")):
            if isinstance(e, dict) and e.get("arquivo"):
                out.add(str(e["arquivo"]).replace("\\", "/"))
    except (OSError, ValueError):
        pass
    for pasta in ("entrada", "midia"):
        d = Path(trab) / pasta
        if d.is_dir():
            out |= {pasta + "/" + p.name for p in d.iterdir() if p.is_file()}
    return out


def montar(trab: Path, arquivo: Path, previa: bool = False, avisar=None, destino: Path | None = None,
           codificacao: dict | None = None) -> dict:
    """`destino`: renderiza nessa pasta (exportacao de uma versao que ja existe),
    sem criar vN nova e sem reaproveitar sem_legenda antigo.

    `codificacao` (so com `destino`): {"fps": N ou None, "video": [args do
    encoder]} -- a exportacao com FPS/qualidade escolhidos na tela. O video sai
    da FONTE numa passada so (legenda e FPS no mesmo filtro), sem intermediario:
    uma geracao de codificacao, nao duas."""
    import composicao
    import motor
    import tempo
    avisar = avisar or (lambda *a, **k: None)
    trab = Path(trab).resolve()
    ed = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    pj = json.loads((trab / "entrada" / "projeto.json").read_text(encoding="utf-8"))
    # Prévia e versões de conferência: a COPIA LEVE de edicao (720p, 30 fps,
    # SDR); so a exportacao (`destino`) le o original. Medido em 12/10/2026
    # num iPhone 4K 120 fps HDR: a prévia do original passava de 15 min (ajuste
    # de cor HDR em ponto flutuante) e a rodada caia no meio.
    leve = (pj.get("leve") or {}) if destino is None and pj.get("fonte_leve")         and (trab / pj["fonte_leve"]).exists() else None
    formato = ed.get("formato") or pj.get("formato") or "9:16"
    larg, alt = {"16:9": (1920, 1080), "1:1": (1080, 1080)}.get(formato, (1080, 1920))
    # Exportacao de fonte pesada (4K HDR 120 fps): le a copia MESTRE (1080p, 30 fps,
    # SDR, backend/mestre.py), feita uma vez, em vez de decodificar o original de novo.
    # Com fundo trocado o recorte da pessoa le o original em resolucao cheia: fica nele.
    import mestre
    # (o mestre e 30 fps: quem pede 60 fps da fonte de 120 continua lendo o original)
    mest = (mestre.usar(trab, pj, larg, alt)
            if destino is not None and not ed.get("fundo") and float((codificacao or {}).get("fps") or 0) <= 30.5
            else None)
    src = _dentro(trab, pj["fonte_leve"] if leve is not None else mest["fonte_usada"] if mest else pj["fonte"])
    if leve is not None:
        pj = {**pj, "largura": leve.get("largura") or 720, "altura": leve.get("altura") or 1280,
              "fps": leve.get("fps") or 30, "rotacao": 0, "hdr": False, "fonte_usada": pj["fonte_leve"]}
    elif mest is not None:
        pj = {**pj, **mest}
    dur = float(pj["duracao"])
    fps = float(pj.get("fps") or 30)

    # ---- trechos que ficam ----
    manter = [[float(a), float(b)] for a, b in (ed.get("manter") or [])]
    cortes = [{"id": "c%d" % i, "inicio": a, "fim": b, "ativo": True} for i, (a, b) in enumerate(manter)]
    if cortes:
        cortes = [{**c, "inicio": tempo.quantizar(c["inicio"], fps), "fim": tempo.quantizar(c["fim"], fps)} for c in cortes]
    blocos = sorted([[c["inicio"], c["fim"]] for c in cortes]) or None
    if blocos and sum(b - a for a, b in blocos) < 0.25 * dur and not str(ed.get("corte_grande") or "").strip():
        # Trava contra corte por engano (tempos errados). Escolher UM take entre
        # varios gravados e legitimo: o agente diz o motivo em `corte_grande`.
        # Visto em 12/10/2026: video com 9 gravacoes da mesma fala; a melhor era 11%.
        raise ErroMontar("o 'manter' deixa menos de 25% do video. Se for de proposito (ex.: varias "
                         "gravacoes e so a melhor fica), escreva o motivo em \"corte_grande\" no edicao.json")

    zoom = ed.get("zoom") or {}
    aud = ed.get("audio") or {}
    q = {
        "video": {"arquivo": src.name, "duracao": dur, "largura": int(pj.get("largura") or 1080),
                  "altura": int(pj.get("altura") or 1920), "fps": fps, "rotacao": pj.get("rotacao", 0),
                  "tem_audio": pj.get("tem_audio", True), "audio_inicio": float(pj.get("audio_inicio") or 0.0),
                  "hdr": bool(pj.get("hdr")),
                  # HLG ou PQ (a exportacao do HLG usa a LUT): projeto antigo sem o campo pergunta ao arquivo
                  "transferencia": pj.get("transferencia") or (motor.transferencia(src) if pj.get("hdr") else None)},
        "formato": formato, "cortes": cortes,
        "auto": {"normalizar": aud.get("normalizar", True), "reduzir_ruido": aud.get("reduzir_ruido", False),
                 "melhorar_voz": aud.get("melhorar_voz", False),
                 "zoom_dinamico": bool(zoom.get("lento")),
                 "zoom_intensidade": float(zoom.get("lento_intensidade") or 1.04),
                 "zoom_trechos": zoom.get("trechos") or [],
                 "zoom_alternado": bool(zoom.get("alternado")),
                 "zoom_alternado_intensidade": float(zoom.get("intensidade") or 1.07)},
        "legenda": {"estilo": None, "ajustes": {}, "ativa": False},
        # FPS pedido na exportacao (60): sem ele, video acima de 30 fps sai a 30 (grafo)
        "render": {"fps": (codificacao or {}).get("fps")},
        "marca": {"ativa": False}, "cenas": [], "elementos": [], "elementos3d": [], "motion": [],
        "divisoes": [], "trilhas": {},
    }
    # A1 desvinculada (versao a mao, CONTRATO-VERSAO-MAO.md secao 4): o audio sai
    # SO dos trechos, com a MESMA regra da exportacao do app (motor.filtro_audio
    # -> filtro_audio_trechos). Sem isto um pedido no chat depois da versao a
    # mao desfazia o corte de audio que a pessoa fez.
    if aud.get("desvinculado"):
        q["trilhas"] = {"A1": {"desvinculada": True}}
        q["audio_trechos"] = [dict(t) for t in (aud.get("trechos") or [])]

    # ---- camadas ----
    registradas = _imagens_registradas(trab)
    pngs, motions, resolvidas, calculadas = {}, {}, [], []
    for i, c in enumerate(ed.get("camadas") or []):
        arq = _dentro(trab, c["arquivo"])
        t0, t1 = float(c["t0"]), float(c["t1"])
        cid = "k%d" % i
        if c.get("tipo") == "motion" or arq.suffix.lower() == ".webm":
            meta = arq.with_suffix(".props.json")
            props = json.loads(meta.read_text(encoding="utf-8")).get("props", {}) if meta.exists() else {}
            px, py = float(props.get("x", 0.5)), float(props.get("y", 0.5))
            q["motion"].append({"id": cid, "tipo": c.get("tipo_motion") or "motion", "t0": t0, "t1": t1,
                                "x": float(c.get("x", px)), "y": float(c.get("y", py)),
                                "escala": float(c.get("escala", props.get("escala", 1.0))),
                                "props": {"x": px, "y": py, "escala": float(props.get("escala", 1.0))},
                                "estado": "ok", "arquivo": arq.name,
                                **({k: c[k] for k in ("entrada", "saida", "opacidade") if k in c})})
            motions[cid] = arq
            c = {**c, "_x": float(c.get("x", px)), "_y": float(c.get("y", py))}
        else:
            from PIL import Image
            with Image.open(arq) as im:
                prop = im.height / max(1, im.width)
            if str(c["arquivo"]).replace("\\", "/") not in registradas:
                avisar("passo", "ATENCAO: a imagem %s nao tem origem registrada (vox baixar, print, recorte ou arquivo da pessoa). "
                                "Se foi desenhada por script (botoes, icones, cartoes em PNG), nao use: o painel certo e "
                                "`vox explicacao` (Remotion, com as palavras certas na hora certa)." % c["arquivo"])
            q["elementos"].append({"id": cid, "arquivo": arq.name, "t0": t0, "t1": t1,
                                   "x": float(c.get("x", 0.5)), "y": float(c.get("y", 0.3)),
                                   "escala": float(c.get("largura", 0.6)), "proporcao": prop,
                                   "rot": float(c.get("rot", 0)), "opacidade": float(c.get("opacidade", 1.0)),
                                   **({k: c[k] for k in ("entrada", "saida") if k in c})})
            pngs[cid] = arq
            # altura do PNG na tela (fracao): largura x proporcao x (larg / alt)
            c = {**c, "_x": float(c.get("x", 0.5)), "_y": float(c.get("y", 0.3)),
                 "_alt": float(c.get("largura", 0.6)) * prop * larg / alt}
        sa = tempo.fonte_para_saida(t0, blocos or [], dur)
        sb = tempo.fonte_para_saida(t1, blocos or [], dur)
        resolvidas.append({**{k: v for k, v in c.items() if not k.startswith("_")}, "saida_t0": sa, "saida_t1": sb})
        calculadas.append(c)

    # ---- tela dividida: so o que o agente pediu; a pessoa fica embaixo a menos que peca "cima" ----
    if ed.get("divisoes"):
        avisar("passo", "tela dividida: localizando o rosto (so na primeira vez)")
        trilha = _trilha_rosto(trab, pj, dur)
        if trilha is None:
            avisar("passo", "tela dividida: sem trilha de rosto, supus a pessoa no meio do quadro")
        q["divisoes"] = _divisoes({**ed, "formato": formato}, dur, trilha)
        for dv in q["divisoes"]:
            if blocos and not any(a < dv["t1"] and b > dv["t0"] for a, b in blocos):
                avisar("passo", "a tela dividida de %.1f a %.1f s cai inteira num trecho cortado: nao vai aparecer" % (dv["t0"], dv["t1"]))
        # versao que veio do "Ajustar a mao": a pessoa pode ter movido o card; avisa em vez de recusar
        if ed.get("origem") == "mao":
            try:
                _conferir_camadas_nas_divisoes(q["divisoes"], calculadas)
            except ErroMontar as e:
                avisar("passo", "atencao: %s" % e)
        else:
            _conferir_camadas_nas_divisoes(q["divisoes"], calculadas)

    # ---- fundo trocado (recorte da pessoa) ----
    caminho_matte = caminho_fundo = None
    ganho = None
    f = ed.get("fundo")
    if f:
        import cenarios
        import matte
        if f.get("cenario"):
            caminho_fundo = cenarios.caminho(str(f["cenario"]))
            if caminho_fundo is None:
                raise ErroMontar("cenario '%s' nao existe; veja `vox cenarios`" % f["cenario"])
        else:
            caminho_fundo = _dentro(trab, f["arquivo"])
        tipo = "video" if caminho_fundo.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv") else "imagem"
        q["fundo"] = {**composicao.FUNDO_PADRAO, "modo": "cenario", "tipo": tipo, "arquivo": caminho_fundo.name,
                      "desfoque": float(f.get("desfoque", 4)), "sombra": float(f.get("sombra", 0.4)),
                      "color_match": float(f.get("color_match", 0.45)), "escala": float(f.get("escala", 1)),
                      "pos_x": float(f.get("pos_x", 0)), "pos_y": float(f.get("pos_y", 0)),
                      "encaixe": f.get("encaixe", "cover")}
        if not matte.disponivel():
            raise ErroMontar("o modelo de recorte da pessoa nao esta instalado; sem ele nao da para trocar o fundo")
        avisar("passo", "recortando a pessoa para trocar o fundo (sem GPU leva alguns minutos)")
        caminho_matte = trab / "entrada" / "_alfa.mp4"
        matte.gerar(src, caminho_matte, motor.ENV, dur, fps, float(q["fundo"]["contencao"]),
                    float(q["fundo"]["borda"]), passo=3, suavizar=3, largura_tela=larg)
        if q["fundo"]["color_match"] > 0:
            inst = [dur * k for k in (0.15, 0.35, 0.55, 0.75)]
            mp = matte.medias_de_cor(src, motor.ENV, inst)
            mf = matte.medias_de_cor(caminho_fundo, motor.ENV, [0.0])
            ganho = composicao.ganho_color_match(mp, mf, q["fundo"]["color_match"])
    else:
        q["fundo"] = {**composicao.FUNDO_PADRAO, "modo": "nenhum"}

    # ---- marca d'agua (gerada em _render, dentro da pasta da versao) ----
    m = ed.get("marca")
    vdir = Path(destino) if destino is not None else ((trab / "previas") if previa else _proxima_versao(trab))
    criada = not vdir.exists()
    vdir.mkdir(parents=True, exist_ok=True)
    try:
        return _render(trab, ed, pj, q, src, dur, fps, formato, larg, alt, blocos, pngs, motions, resolvidas,
                       caminho_matte, caminho_fundo, ganho, m, vdir, previa, avisar,
                       reaproveitar=destino is None,
                       codificacao=codificacao if destino is not None else None)
    except BaseException:
        # versao que nao terminou nao fica pela metade na pasta
        if criada and not previa:
            shutil.rmtree(vdir, ignore_errors=True)
        raise


def _render(trab, ed, pj, q, src, dur, fps, formato, larg, alt, blocos, pngs, motions, resolvidas,
            caminho_matte, caminho_fundo, ganho, m, vdir, previa, avisar, reaproveitar: bool = True,
            codificacao: dict | None = None) -> dict:
    import caminhos
    import motor
    import tempo
    marca_png = None
    if m and (m.get("arroba") or "").strip():
        marca_png = vdir / "_marca.png"
        r = motor.ferramenta("watermark", *args_marca(m, marca_png, larg, alt))
        if r.returncode != 0 or not marca_png.exists():
            raise ErroMontar("marca d'agua falhou: " + (r.stderr or "")[-300:])

    # ---- legenda (ASS no tempo da saida, mesmo motor do app) ----
    ass = None
    leg = ed.get("legenda")
    tr = _transcricao_corrigida(trab, ed, vdir, avisar)
    camada_leg = None
    if leg and leg.get("estilo") and tr.exists():
        q["legenda"] = {"estilo": leg["estilo"], "ajustes": leg.get("ajustes") or {}, "ativa": True}
        if leg.get("planos"):
            q["legenda"]["planos"] = _planos_na_corrigida(trab, tr, leg["planos"])
        ass = motor.ass_do_projeto(q, tr, vdir / "legenda.ass", larg, alt, blocos=blocos)
        import legenda_premium
        if ass is None and legenda_premium.eh_premium(q):
            # preset premium (gradiente, brilho): camada do Remotion no lugar do ASS
            avisar("passo", "desenhando a legenda premium")
            if q.get("divisoes"):
                avisar("passo", "tela dividida com legenda premium: a legenda premium NAO acompanha a divisa; "
                                "confira o quadro no meio de cada divisao")
            try:
                camada_leg = legenda_premium.camada(
                    q, tr, vdir / ("legenda_premium%s.webm" % ("_previa" if previa else "")), larg, alt,
                    blocos, legenda_premium.duracao_saida(q, blocos), licenca=_chave_remotion())
            except (RuntimeError, ValueError) as e:
                raise ErroMontar(str(e))

    fontes = pasta_fontes(trab)          # VOX + as baixadas com `vox fonte`
    # ---- render: sem legenda primeiro; a legenda e queimada por cima ----
    sufixo = "_previa" if previa else ""
    sem_leg = vdir / ("sem_legenda%s.mp4" % sufixo)
    final = vdir / ("final%s.mp4" % sufixo) if not previa else (trab / "previas" / ("previa_%s.mp4" % _proxima_versao(trab).name))
    chave = _chave_imagem(q, blocos, motions, pngs, caminho_fundo, m)
    reuso = None if (previa or not reaproveitar) else _sem_legenda_igual(trab, chave)
    t0 = time.time()
    if previa:
        # Previa = UM passo so: a legenda entra no mesmo filtro, antes de reduzir
        # para 540 px. Medido em 12/10/2026: a previa gastava 32-42 s no render e
        # mais 26-31 s num segundo passo que decodificava, subia para 1080x1920,
        # queimava a legenda e reduzia de novo. A previa nao guarda sem_legenda.
        _render_imagem(q, src, marca_png, blocos, larg, alt, caminho_matte, caminho_fundo, ganho, pngs, motions,
                       fps, previa, final, vdir, avisar, ass=ass, fontsdir=fontes, camada_leg=camada_leg)
        segundos = round(time.time() - t0, 1)
        return _fechar_versao(trab, ed, pj, tempo, blocos, dur, formato, larg, alt, resolvidas, final, final,
                              ass, marca_png, vdir, previa, segundos, avisar, None, divisoes=q.get("divisoes"))
    if codificacao is not None:
        # exportacao com FPS/qualidade da tela: uma passada da fonte ao final
        _render_imagem(q, src, marca_png, blocos, larg, alt, caminho_matte, caminho_fundo, ganho, pngs, motions,
                       fps, False, final, vdir, avisar, ass=ass, codificacao=codificacao,
                       fontsdir=fontes, camada_leg=camada_leg)
        try:
            motor.exigir_mp4_compativel(final)
        except RuntimeError as e:
            raise ErroMontar(str(e))
        segundos = round(time.time() - t0, 1)
        return _fechar_versao(trab, ed, pj, tempo, blocos, dur, formato, larg, alt, resolvidas, final, final,
                              ass, marca_png, vdir, False, segundos, avisar, None, divisoes=q.get("divisoes"))
    if reuso is not None:
        avisar("passo", "so a legenda mudou: reaproveitando o video da %s" % reuso.parent.name)
        _ligar(reuso, sem_leg)
    else:
        _render_imagem(q, src, marca_png, blocos, larg, alt, caminho_matte, caminho_fundo, ganho, pngs, motions,
                       fps, previa, sem_leg, vdir, avisar, fontsdir=fontes)
    (vdir / "_chave.txt").write_text(chave, encoding="utf-8")
    if ass is not None or camada_leg is not None:
        avisar("passo", "queimando a legenda")
        if camada_leg is not None:
            # a camada premium por cima do video sem legenda (alfa via libvpx)
            entrada_leg = ["-c:v", "libvpx-vp9", "-i", str(camada_leg),
                           "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto:eof_action=pass[v]",
                           "-map", "[v]", "-map", "0:a?"]
        else:
            entrada_leg = ["-vf", _filtro_ass(ass, fontes)]
        codigo2, erro2 = _rodar_ffmpeg(
            [caminhos.ffmpeg_exe(), "-hide_banner", "-y", "-i", str(sem_leg)] + entrada_leg + [
                "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "26" if previa else "17", "-pix_fmt", "yuv420p", "-profile:v", "high",
                "-c:a", "copy",
                "-movflags", "+faststart", str(final)],
            None, tempo.duracao_saida(blocos or [], dur), avisar, "queimando a legenda")
        if codigo2 != 0 or not final.exists():
            raise ErroMontar("a legenda nao entrou no video: %s" % erro2[-800:])
    else:
        _ligar(sem_leg, final)
    # todo final.mp4 abre em qualquer player: H.264 yuv420p + AAC 48 kHz estereo
    try:
        motor.exigir_mp4_compativel(final)
    except RuntimeError as e:
        raise ErroMontar(str(e))
    segundos = round(time.time() - t0, 1)
    return _fechar_versao(trab, ed, pj, tempo, blocos, dur, formato, larg, alt, resolvidas, final, sem_leg,
                          ass, marca_png, vdir, previa, segundos, avisar, reuso, divisoes=q.get("divisoes"))


def args_marca(m: dict, saida: Path, larg: int, alt: int) -> list[str]:
    """Argumentos do `watermark` para a marca do edicao.json. Posicao livre
    (`x`/`y`, 0-1, vinda da versao a mao) vale sobre o `pos` de canto, como na
    exportacao do app; sem isto o @ voltava para o canto num pedido no chat."""
    args = ["--out", str(saida), "--arroba", m["arroba"],
            "--estilo", m.get("estilo") or "pilula", "--pos", m.get("pos") or "sup-esq",
            "--tamanho", str(int(m.get("tamanho") or 34)), "--opacidade", str(float(m.get("opacidade") or 0.85)),
            "--cor", m.get("cor") or "FFFFFF", "--cor-fundo", m.get("cor_fundo") or "000000",
            "--fonte", m.get("fonte") or "Montserrat ExtraBold", "--largura", str(larg), "--altura", str(alt)]
    if m.get("x") is not None and m.get("y") is not None:
        args += ["--x", str(float(m["x"])), "--y", str(float(m["y"]))]
    if m.get("rot"):
        args += ["--rot", str(float(m["rot"]))]
    if m.get("sublinha"):
        args += ["--sublinha", str(m["sublinha"])]
    return args


EXTENSOES_FONTE = (".ttf", ".otf", ".ttc")


def pasta_fontes(trab: Path, raiz_fontes: Path | None = None) -> Path:
    """Pasta de fontes do render. O libass aceita UMA pasta (fontsdir); as
    fontes do VOX ficam em RAIZ/_fontes e as baixadas pelo agente (`vox fonte`)
    em <trabalho>/assets/fontes. Sem fonte baixada, usa RAIZ/_fontes direto;
    com, junta as duas em previas/_fontes_render (link fisico; copia se o
    disco for outro). A baixada pelo agente vale sobre a do VOX de mesmo nome."""
    if raiz_fontes is None:
        import caminhos
        raiz_fontes = caminhos.RAIZ / "_fontes"
    proprias = Path(trab) / "assets" / "fontes"
    extras = sorted(f for f in proprias.glob("*") if f.suffix.lower() in EXTENSOES_FONTE) if proprias.is_dir() else []
    if not extras:
        return Path(raiz_fontes)
    junta = Path(trab) / "previas" / "_fontes_render"
    junta.mkdir(parents=True, exist_ok=True)
    quer = {}
    if Path(raiz_fontes).is_dir():
        for f in Path(raiz_fontes).glob("*"):
            if f.is_file() and f.suffix.lower() in EXTENSOES_FONTE:
                quer[f.name] = f
    for f in extras:
        quer[f.name] = f
    for velho in junta.glob("*"):          # so arquivos desta pasta; nada de apagar arvore
        if velho.is_file() and (velho.name not in quer or velho.stat().st_size != quer[velho.name].stat().st_size):
            velho.unlink()
    for nome, origem in quer.items():
        if not (junta / nome).exists():
            _ligar(origem, junta / nome)
    return junta


def _filtro_ass(ass: Path, fontsdir: Path | None = None) -> str:
    """Filtro ffmpeg que queima o ASS (com as fontes do VOX e as do projeto)."""
    import caminhos
    esc = str(ass).replace("\\", "/").replace(":", "\\:")
    fonts = str(fontsdir or (caminhos.RAIZ / "_fontes")).replace("\\", "/").replace(":", "\\:")
    return "ass='%s':fontsdir='%s'" % (esc, fonts)


def _rodar_ffmpeg(args: list, cwd, duracao: float, avisar, rotulo: str, timeout: int = 7200):
    """ffmpeg com progresso de verdade: `-progress pipe:1` entrega `out_time_us=` e o chat recebe "rotulo: 37%".

    Antes era subprocess.run(capture_output): a tela ficava parada durante todo o render (medido: 4 min 21 s
    entre "renderizando" e "pronta" sem nenhum evento). O evento tem tipo proprio ("progresso") para NAO
    entrar no historico nem empilhar na lista de passos. Devolve (codigo, stderr).
    """
    import caminhos
    import motor
    import threading
    cmd = [args[0], "-progress", "pipe:1", "-nostats"] + list(args[1:])
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                            errors="replace", cwd=str(cwd) if cwd else None, env=motor.ENV,
                            creationflags=caminhos.SEM_JANELA)
    erro: list[str] = []

    def drenar():
        for linha in proc.stderr:
            erro.append(linha)
            if len(erro) > 400:
                del erro[:200]
    th = threading.Thread(target=drenar, daemon=True)
    th.start()
    inicio = time.time()
    ultimo_pct, ultimo_t = -100, 0.0
    for linha in proc.stdout:
        if time.time() - inicio > timeout:
            proc.kill()
            raise ErroMontar("%s passou de %d s" % (rotulo, timeout))
        if not linha.startswith("out_time_us="):
            continue
        try:
            pct = int(max(0, min(99, float(linha.split("=", 1)[1]) / 1e6 / max(duracao, 0.1) * 100)))
        except ValueError:
            continue
        agora = time.time()
        if pct - ultimo_pct >= 5 or (pct != ultimo_pct and agora - ultimo_t >= 5):
            ultimo_pct, ultimo_t = pct, agora
            avisar("progresso", "%s: %d%%" % (rotulo, pct), pct=pct)
    proc.wait()
    th.join(timeout=5)
    return proc.returncode, "".join(erro)


def _render_imagem(q, src, marca_png, blocos, larg, alt, caminho_matte, caminho_fundo, ganho, pngs, motions,
                   fps, previa, sem_leg, vdir, avisar, ass=None, codificacao: dict | None = None,
                   fontsdir: Path | None = None, camada_leg: Path | None = None) -> None:
    import caminhos
    import grafo
    import motor
    fontsdir = fontsdir or (caminhos.RAIZ / "_fontes")
    entradas, vf, _ = grafo.montar(q, None, marca_png, blocos, larg, alt, caminho_matte, caminho_fundo, {}, ganho,
                                   fontsdir=str(fontsdir), pngs_elementos=pngs, caminhos_motion=motions,
                                   legenda_camada=camada_leg)
    af = motor.filtro_audio(q, blocos, fps)
    args = [caminhos.ffmpeg_exe(), "-hide_banner", "-y", "-i", str(src)]
    for e in entradas:
        args += e
    tem_audio = bool(q["video"].get("tem_audio"))
    filtros = vf + (";" + af if tem_audio else "")
    if previa:
        # a legenda (so na previa) entra aqui, no tamanho da tela, antes de reduzir
        filtros += ";[v]%sscale=540:-2[vp]" % ((_filtro_ass(ass, fontsdir) + ",") if ass is not None else "")
    saida_v = "[vp]" if previa else "[v]"
    import tempo
    # Limite DURO de duracao. O `fps=` do fim da cadeia (exportacao com FPS escolhido) nao encerra o
    # video quando o grafo tem overlay: o export de um video de 54 s saiu com 1802 s (30 min de ultimo
    # quadro congelado, 25 min de encoder e 171 MB; 28/10/2026), e `-shortest` nao pega porque o audio
    # tem `apad`. O planejado + meio quadro a 30 fps e o fim do video, nunca mais que isso.
    planejada = tempo.duracao_saida(blocos or [], float(q["video"].get("duracao") or 0))
    # sem duracao conhecida nao ha o que limitar (nunca cortar a 0 s)
    limite_t = ["-t", "%.3f" % (planejada + 0.034)] if planejada > 0.25 else []
    if codificacao is not None and not previa:
        fim = ([_filtro_ass(ass, fontsdir)] if ass is not None else []) + (
            ["fps=%s" % codificacao["fps"]] if codificacao.get("fps") else [])
        if fim:
            filtros += ";[v]%s[vo]" % ",".join(fim)
            saida_v = "[vo]"
    args += ["-filter_complex", filtros, "-map", saida_v]
    if tem_audio:
        args += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", *motor.AUDIO_SAIDA]
    # intermediario de alta qualidade e rapido (medido: medium 108 s x veryfast 24 s
    # para 35 s de video neste i5; tamanho igual); a legenda e queimada por cima
    if codificacao is not None and not previa:
        args += [*codificacao["video"], "-shortest", *limite_t, "-movflags", "+faststart", str(sem_leg)]
    else:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26" if previa else "16",
                 "-pix_fmt", "yuv420p", "-profile:v", "high", "-shortest", *limite_t,
                 "-movflags", "+faststart", str(sem_leg)]
    avisar("passo", "renderizando %s" % ("a previa" if previa else "a versao %s" % vdir.name))
    codigo, erro = _rodar_ffmpeg(args, vdir, tempo.duracao_saida(blocos or [], float(q["video"].get("duracao") or 0)),
                                 avisar, "renderizando a previa" if previa else "renderizando")
    if codigo != 0 or not sem_leg.exists():
        raise ErroMontar("o render falhou: %s" % erro[-1200:])


def _fechar_versao(trab, ed, pj, tempo, blocos, dur, formato, larg, alt, resolvidas, final, sem_leg, ass,
                   marca_png, vdir, previa, segundos, avisar, reuso, divisoes=None) -> dict:
    import caminhos
    # ---- palavras na saida, srt, capa, edicao.json resolvido ----
    tr = _transcricao_corrigida(trab, ed, vdir, None)
    pal = []
    if tr.exists():
        pal = tempo.remapear_palavras(json.loads(tr.read_text(encoding="utf-8")).get("words") or [], blocos or [], dur)
    duracao_saida = round(tempo.duracao_saida(blocos or [], dur), 3)
    resultado = {"arquivo": str(final.relative_to(trab)).replace("\\", "/"),
                 "sem_legenda": str(sem_leg.relative_to(trab)).replace("\\", "/"),
                 "duracao": duracao_saida, "segundos_render": segundos}
    if previa:
        avisar("previa", "previa pronta (%.1f s de video)" % duracao_saida, arquivo=resultado["arquivo"])
        return resultado
    (vdir / "palavras.json").write_text(json.dumps({"words": pal}, ensure_ascii=False), encoding="utf-8")
    _srt(pal, vdir / "legenda.srt")
    subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-ss", "%.2f" % min(1.5, duracao_saida / 3), "-i", str(final),
                    "-frames:v", "1", "-vf", "scale=360:-2", str(vdir / "capa.jpg")],
                   creationflags=caminhos.SEM_JANELA, timeout=120)
    resolvido = {**ed, "versao": vdir.name, "criado_em": datetime.now().isoformat(timespec="seconds"),
                 "formato": formato, "largura": larg, "altura": alt,
                 # de qual video saiu: "entrada/video_leve.mp4" = copia leve (a
                 # exportacao renderiza de novo do original)
                 "fonte": pj.get("fonte_usada") or pj["fonte"],
                 "duracao_fonte": dur, "duracao_saida": duracao_saida, "segundos_render": segundos,
                 "reaproveitou": reuso.parent.name if reuso is not None else None,

                 "manter": blocos or [[0.0, dur]], "camadas": resolvidas,
                 **({"divisoes_resolvidas": divisoes} if divisoes else {}),
                 "arquivos": {"final": "final.mp4", "sem_legenda": "sem_legenda.mp4",
                              "legenda_ass": "legenda.ass" if ass else None, "legenda_srt": "legenda.srt",
                              "palavras": "palavras.json", "capa": "capa.jpg"}}
    (vdir / "edicao.json").write_text(json.dumps(resolvido, ensure_ascii=False, indent=1), encoding="utf-8")
    if marca_png and marca_png.exists():
        marca_png.unlink()
    resultado["versao"] = vdir.name
    avisar("versao", "versao %s pronta (%.1f s)" % (vdir.name, duracao_saida), versao=vdir.name,
           arquivo=resultado["arquivo"])
    return resultado


def voltar(trab: Path, nome: str, avisar=None) -> dict:
    """"Volta para a versao anterior": uma versao NOVA igual a `nome`, sem
    render (links fisicos). O historico nunca anda para tras: v4 = copia de v2."""
    avisar = avisar or (lambda *a, **k: None)
    trab = Path(trab).resolve()
    nome = str(nome).strip().lower()
    nome = nome if nome.startswith("v") else "v" + nome
    origem = trab / "versoes" / nome
    if not (origem / "final.mp4").exists() or not (origem / "edicao.json").exists():
        raise ErroMontar("a versao %s nao existe (veja a pasta versoes/)" % nome)
    destino = _proxima_versao(trab)
    destino.mkdir(parents=True)
    try:
        for f in origem.iterdir():
            if f.is_file():
                if f.suffix.lower() == ".mp4":
                    _ligar(f, destino / f.name)
                else:
                    shutil.copy2(f, destino / f.name)
        ed = json.loads((destino / "edicao.json").read_text(encoding="utf-8"))
        ed.update({"versao": destino.name, "criado_em": datetime.now().isoformat(timespec="seconds"),
                   "copia_de": nome, "notas": "volta para a %s" % nome, "segundos_render": 0})
        (destino / "edicao.json").write_text(json.dumps(ed, ensure_ascii=False, indent=1), encoding="utf-8")
    except BaseException:
        shutil.rmtree(destino, ignore_errors=True)
        raise
    avisar("versao", "versao %s = %s" % (destino.name, nome), versao=destino.name,
           arquivo="versoes/%s/final.mp4" % destino.name)
    return {"versao": destino.name, "copia_de": nome, "arquivo": "versoes/%s/final.mp4" % destino.name}
