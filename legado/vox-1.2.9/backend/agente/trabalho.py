"""A pasta de trabalho do agente: <projeto>/_agente/trabalho/.

O agente independente (12/10/2026) edita o video como um editor no Claude
Code: dentro de uma pasta so dele, com o video, a transcricao, os assets que
baixar, os scripts que escrever, as previas que gerar e as versoes que
entregar. O VOX prepara a pasta, le os eventos e as versoes para a tela, e
nunca deixa o agente sair dela (agente/guarda.py).

    entrada/      video (link fisico ou copia), transcricao.json, projeto.json
    assets/       imagens, prints, noticias + fontes.json
    scripts/      o que o agente escrever
    previas/      quadros e previas
    versoes/vN/   final.mp4, sem_legenda.mp4, legenda.ass/.srt, palavras.json, edicao.json, capa.jpg
    eventos.jsonl o passo a passo, para a tela
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

SUBPASTAS = ("entrada", "assets", "scripts", "previas", "versoes")
LIMITE_DISCO_MB = 6000          # por projeto; acima disto a rodada para


def pasta(pasta_projeto: Path) -> Path:
    return Path(pasta_projeto) / "_agente" / "trabalho"


def _ligar_ou_copiar(origem: Path, destino: Path) -> str:
    """Link fisico (nao gasta disco) ou copia (outro disco, FAT)."""
    if destino.exists():
        try:
            if destino.stat().st_size == origem.stat().st_size:
                return "ja existia"
        except OSError:
            pass
        destino.unlink()
    try:
        os.link(origem, destino)
        return "link"
    except OSError:
        shutil.copy2(origem, destino)
        return "copia"


def _dados_leve(arq: Path) -> dict:
    """largura/altura/fps da copia leve (ffprobe)."""
    import subprocess
    try:
        import caminhos
        r = subprocess.run([caminhos.ffprobe_exe(), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,r_frame_rate", "-of", "json", str(arq)],
                           capture_output=True, text=True, timeout=30, creationflags=getattr(caminhos, "SEM_JANELA", 0))
        s = json.loads(r.stdout)["streams"][0]
        n, d = (s.get("r_frame_rate") or "30/1").split("/")
        return {"largura": int(s["width"]), "altura": int(s["height"]), "fps": round(float(n) / float(d or 1), 3)}
    except Exception:  # noqa: BLE001
        return {"largura": 720, "altura": 1280, "fps": 30.0}


def preparar(pasta_projeto: Path, projeto: dict) -> Path:
    """Cria (ou atualiza) a pasta de trabalho. Idempotente."""
    trab = pasta(pasta_projeto)
    for s in SUBPASTAS:
        (trab / s).mkdir(parents=True, exist_ok=True)
    v = projeto.get("video") or {}
    src = Path(pasta_projeto) / "source" / (v.get("arquivo") or "")
    if not src.exists():
        raise FileNotFoundError("o video original do projeto nao esta em source/: %s" % src.name)
    destino = trab / "entrada" / ("video%s" % src.suffix.lower())
    _ligar_ou_copiar(src, destino)
    tr = Path(pasta_projeto) / "captions" / "transcript.json"
    if tr.exists():
        shutil.copy2(tr, trab / "entrada" / "transcricao.json")
    # Copia leve de edicao (720p, 30 fps, SDR, a do preview): prévia, quadros,
    # rosto e conferencia do agente leem DELA; so a exportacao le o original.
    # Visto em 12/10/2026: iPhone 4K 120 fps HDR -> prévia de 30 s levava
    # minutos com o ajuste de cor HDR e a rodada caia no meio.
    leve = None
    try:
        import locais
        prox = locais.cache_do_projeto(projeto.get("id") or Path(pasta_projeto).name) / "proxy" / "preview.mp4"
        if prox.exists() and prox.stat().st_size > 0 and (v.get("copia_edicao") != "original"):
            leve = trab / "entrada" / "video_leve.mp4"
            _ligar_ou_copiar(prox, leve)
    except Exception:  # noqa: BLE001 -- sem copia leve, tudo le o original (como antes)
        leve = None
    info = {"projeto": projeto.get("id"), "nome": projeto.get("nome"),
            "fonte": "entrada/" + destino.name, "duracao": float(v.get("duracao") or 0),
            "largura": v.get("largura"), "altura": v.get("altura"), "fps": v.get("fps"),
            "rotacao": v.get("rotacao", 0), "tem_audio": v.get("tem_audio", True),
            "audio_inicio": v.get("audio_inicio") or 0.0, "hdr": bool(v.get("hdr")),
            "transferencia": v.get("transferencia"),
            "formato": projeto.get("formato") or "9:16",
            "tema": projeto.get("tema") or {},
            "transcrito": tr.exists(), "preparado_em": datetime.now().isoformat(timespec="seconds")}
    if leve is not None:
        info["fonte_leve"] = "entrada/" + leve.name
        info["leve"] = _dados_leve(leve)
    (trab / "entrada" / "projeto.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return trab


def eventos(trab: Path, desde: int = 0) -> tuple[list[dict], int]:
    """Linhas novas de eventos.jsonl a partir do byte `desde`; devolve
    (eventos, nova posicao). Linha incompleta fica para a proxima leitura."""
    f = Path(trab) / "eventos.jsonl"
    if not f.exists():
        return [], 0
    with open(f, "rb") as h:
        h.seek(desde)
        dados = h.read()
    fim = dados.rfind(b"\n")
    if fim < 0:
        return [], desde
    out = []
    for linha in dados[:fim].splitlines():
        try:
            out.append(json.loads(linha.decode("utf-8")))
        except (ValueError, UnicodeDecodeError):
            continue
    return out, desde + fim + 1


def versoes(trab: Path) -> list[dict]:
    """As versoes entregues, da mais antiga para a mais nova."""
    out = []
    for p in sorted((Path(trab) / "versoes").glob("v*"), key=lambda x: int(x.name[1:]) if x.name[1:].isdigit() else 0):
        ed = p / "edicao.json"
        if not ed.exists():
            continue
        try:
            d = json.loads(ed.read_text(encoding="utf-8"))
        except ValueError:
            continue
        # versao a mao (CONTRATO-VERSAO-MAO.md): aparece antes de exportar,
        # com sem_render; as da IA so contam com o final.mp4
        mao = d.get("origem") == "mao"
        tem_final = (p / "final.mp4").exists()
        if not tem_final and not mao:
            continue
        out.append({"versao": p.name, "criado_em": d.get("criado_em"), "duracao": d.get("duracao_saida"),
                    "notas": d.get("notas") or "", "pedido": d.get("pedido") or "",
                    "camadas": len(d.get("camadas") or []), "manter": d.get("manter"),
                    "tem_legenda": bool((d.get("arquivos") or {}).get("legenda_ass")),
                    "origem": "mao" if mao else "ia", "base": d.get("base"),
                    "sem_render": not tem_final,
                    "rotulo": "%s à mão" % p.name if mao else p.name})
    return out


def tamanho_mb(trab: Path) -> int:
    total = 0
    for raiz, _dirs, arqs in os.walk(trab):
        for a in arqs:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                continue
    # o video de entrada e um link fisico: nao conta duas vezes
    for v in (Path(trab) / "entrada").glob("video.*"):
        try:
            if os.stat(v).st_nlink > 1:
                total -= v.stat().st_size
        except OSError:
            pass
    return total // 1048576
