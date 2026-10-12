"""Revisao de cada ponto de corte de um projeto: lista + folha de quadros.

    python testes/relatorio_cortes.py <pasta-do-projeto> <saida.mp4?> [--saida DIR]

Para cada emenda dos `cortes` do projeto: as palavras antes e depois (da
transcricao), a pausa que sobrou e se a borda caiu dentro de uma palavra.
Com o MP4 exportado, extrai o quadro imediatamente antes e depois de cada
emenda (tempo de SAIDA) e monta uma folha PNG lado a lado -- e assim que se
confere a olho se o corte se ve. Gasta so CPU.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caminhos  # noqa: E402
import tempo  # noqa: E402


def revisar(pasta: Path) -> dict:
    p = json.loads((pasta / "project.json").read_text(encoding="utf-8"))
    dur = float(p["video"]["duracao"])
    fps = float(p["video"].get("fps") or 30)
    palavras = []
    tr = pasta / "captions" / "transcript.json"
    if tr.exists():
        palavras = json.loads(tr.read_text(encoding="utf-8")).get("words") or []
    blocos = tempo.trechos(p.get("cortes") or [], dur)
    emendas = []
    acc = 0.0
    for i in range(len(blocos)):
        a, b = blocos[i]
        acc += b - a
        if i == len(blocos) - 1:
            break
        fim, ini = b, blocos[i + 1][0]
        antes = [w for w in palavras if float(w["end"]) <= fim + 0.02][-2:]
        depois = [w for w in palavras if float(w["start"]) >= ini - 0.02][:2]
        dentro = [w for w in palavras
                  if (float(w["start"]) < fim - 0.001 < float(w["end"]) - 0.001)
                  or (float(w["start"]) + 0.001 < ini < float(w["end"]) - 0.001)]
        pausa_original = (float(depois[0]["start"]) - float(antes[-1]["end"])) if antes and depois else None
        emendas.append({
            "n": i + 1, "fim_fonte": round(fim, 3), "inicio_fonte": round(ini, 3),
            "removido_s": round(ini - fim, 3), "saida_s": round(acc, 3),
            "antes": " ".join("%s[%.2f-%.2f]" % (w["text"], float(w["start"]), float(w["end"])) for w in antes),
            "depois": " ".join("%s[%.2f-%.2f]" % (w["text"], float(w["start"]), float(w["end"])) for w in depois),
            "folga_antes_s": round(fim - float(antes[-1]["end"]), 3) if antes else None,
            "folga_depois_s": round(float(depois[0]["start"]) - ini, 3) if depois else None,
            "pausa_original_s": round(pausa_original, 3) if pausa_original is not None else None,
            "dentro_de_palavra": [w["text"] for w in dentro],
        })
    return {"projeto": p.get("nome"), "duracao": dur, "fps": fps, "blocos": blocos,
            "duracao_saida": round(tempo.duracao_saida(p.get("cortes") or [], dur), 3),
            "intensidade": (p.get("auto") or {}).get("corte_intensidade"),
            "zoom_alternado": (p.get("auto") or {}).get("zoom_alternado"), "emendas": emendas}


def folha(mp4: Path, rel: dict, saida: Path, fps: float) -> Path | None:
    """Quadro antes/depois de cada emenda, lado a lado, em tempo de SAIDA."""
    from PIL import Image, ImageDraw
    if not rel["emendas"]:
        return None
    quadros = []
    for e in rel["emendas"]:
        par = []
        for t in (e["saida_s"] - 1.0 / fps, e["saida_s"] + 0.5 / fps):
            png = saida / ("_q_%d_%s.png" % (e["n"], "a" if t < e["saida_s"] else "d"))
            subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-ss", "%.4f" % max(0, t), "-i", str(mp4),
                            "-frames:v", "1", "-vf", "scale=270:-1", str(png)],
                           creationflags=caminhos.SEM_JANELA, timeout=120)
            par.append(png if png.exists() else None)
        quadros.append((e, par))
    larg, alt = 270, 480
    im = Image.new("RGB", (larg * 2 + 40, (alt + 60) * len(quadros)), (12, 12, 16))
    d = ImageDraw.Draw(im)
    for i, (e, par) in enumerate(quadros):
        y = i * (alt + 60)
        d.text((12, y + 8), "emenda %d: %.2fs -> %.2fs (saida %.2fs) | %s || %s | folga %s/%s s | pausa original %s s%s" % (
            e["n"], e["fim_fonte"], e["inicio_fonte"], e["saida_s"], e["antes"], e["depois"],
            e["folga_antes_s"], e["folga_depois_s"], e["pausa_original_s"],
            " | DENTRO DE PALAVRA: %s" % e["dentro_de_palavra"] if e["dentro_de_palavra"] else ""),
            fill=(230, 230, 240))
        for k, png in enumerate(par):
            if png:
                q = Image.open(png).convert("RGB")
                im.paste(q, (12 + k * (larg + 16), y + 40))
                png.unlink(missing_ok=True)
    out = saida / "cortes-folha.png"
    im.save(out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta")
    ap.add_argument("mp4", nargs="?")
    ap.add_argument("--saida", default=None)
    a = ap.parse_args()
    pasta = Path(a.pasta)
    rel = revisar(pasta)
    saida = Path(a.saida) if a.saida else pasta / "_cortes"
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "cortes.json").write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print("%s: %d blocos, %d emendas, %.2fs -> %.2fs, intensidade %s, zoom alternado %s" % (
        rel["projeto"], len(rel["blocos"]), len(rel["emendas"]), rel["duracao"], rel["duracao_saida"],
        rel["intensidade"], rel["zoom_alternado"]))
    for e in rel["emendas"]:
        print("  %d. %.2f->%.2f (-%.2fs) | %s || %s | folga %s/%s | pausa %s%s" % (
            e["n"], e["fim_fonte"], e["inicio_fonte"], e["removido_s"], e["antes"], e["depois"],
            e["folga_antes_s"], e["folga_depois_s"], e["pausa_original_s"],
            "  <<< DENTRO DE PALAVRA %s" % e["dentro_de_palavra"] if e["dentro_de_palavra"] else ""))
    if a.mp4 and Path(a.mp4).exists():
        f = folha(Path(a.mp4), rel, saida, rel["fps"])
        if f:
            print("folha:", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
