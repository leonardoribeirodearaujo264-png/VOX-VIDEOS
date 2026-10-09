"""Esteira do _motion: render -> PNG com alfa -> WebM VP9 com alfa -> provas.

Nao importa nada do app. Nada daqui vai para o instalador do cliente: o
Blender fica so nesta maquina, e o que o app recebe sao os .webm e o .json.

    python pipeline.py medir
    python pipeline.py render  [--variante dourado] [--clipe parado]
    python pipeline.py webm
    python pipeline.py provas

Armadilha ja medida neste projeto e registrada em PENDENCIAS.md: o
decodificador nativo de VP9 do FFmpeg DESCARTA o alfa. Toda leitura de .webm
aqui passa `-c:v libvpx-vp9` ANTES do `-i`. Sem isso o elemento vira caixa
opaca e a prova mente.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
BLENDER = RAIZ / "blender" / "blender.exe"
CENA = RAIZ / "cenas" / "calendario.py"
SAIDA = RAIZ / "saida"
PROVAS = RAIZ / "provas"
TMP = RAIZ / "_tmp"

FFMPEG = Path("C:/Users/leona/AppData/Local/Microsoft/WinGet/Packages/"
              "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/"
              "ffmpeg-9.0.1-full_build/bin/ffmpeg.exe")
FONTE = Path("D:/VOX-VIDEOS/_fontes/Montserrat-ExtraBold.ttf")

VARIANTES = ("dourado", "azul")
CLIPES = ("entrada", "parado", "saida")
AMOSTRAS = 32


def rodar(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], capture_output=True,
                          text=True, **kw)


def blender(args: list[str]) -> None:
    ambiente = {"TEMP": str(TMP), "TMP": str(TMP)}
    import os
    amb = dict(os.environ, **ambiente)
    cmd = [BLENDER, "-b", "--factory-startup", "-noaudio", "-P", CENA, "--"] + args
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                       env=amb)
    if r.returncode != 0:
        print(r.stdout[-3000:], file=sys.stderr)
        raise SystemExit("blender falhou: %s" % " ".join(str(a) for a in args))


# ================================ medir ====================================
def medir() -> None:
    for v in VARIANTES:
        destino = SAIDA / ("calendario-%s.json" % v)
        blender(["--modo", "medir", "--variante", v, "--saida", destino])
        print("  %s" % destino.name)


# ================================ render ===================================
def render(variantes, clipes, amostras: int) -> None:
    for v in variantes:
        for c in clipes:
            pasta = TMP / "png" / v / c
            print("[render] %s/%s ..." % (v, c), flush=True)
            blender(["--modo", "render", "--variante", v, "--clipe", c,
                     "--saida", pasta, "--amostras", str(amostras)])
            n = len(list(pasta.glob("*.png")))
            print("  %d quadros em %s" % (n, pasta))


# ================================= webm ====================================
def webm() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    for v in VARIANTES:
        for c in CLIPES:
            pasta = TMP / "png" / v / c
            if not pasta.exists() or not list(pasta.glob("*.png")):
                print("  (sem PNG) %s/%s" % (v, c))
                continue
            destino = SAIDA / ("calendario-%s-%s.webm" % (v, c))
            r = rodar([
                FFMPEG, "-y", "-framerate", "30",
                "-i", str(pasta / "%04d.png"),
                "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                "-b:v", "0", "-crf", "26", "-row-mt", "1",
                # alt-ref com alfa: o libvpx monta quadros de referencia sem
                # o plano alfa e o canal pisca. Desligar e obrigatorio.
                "-auto-alt-ref", "0", "-lag-in-frames", "0",
                "-an", str(destino)])
            if r.returncode != 0:
                print(r.stderr[-1200:], file=sys.stderr)
                raise SystemExit("ffmpeg falhou em %s" % destino.name)
            kb = destino.stat().st_size / 1024
            print("  %-34s %7.1f kB" % (destino.name, kb))


def conferir_alfa(caminho: Path) -> dict:
    """O .webm mantem alfa de verdade? Mede, nao confia.

    Le o canal alfa de um quadro e devolve quanto dele e transparente. Caixa
    opaca da 0%% -- e o sintoma de ter lido sem `-c:v libvpx-vp9`.
    """
    r = subprocess.run(
        [str(FFMPEG), "-v", "error", "-c:v", "libvpx-vp9", "-i", str(caminho),
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
        capture_output=True)
    dados = r.stdout
    if not dados:
        return {"ok": False, "motivo": "sem quadro"}
    alfa = dados[3::4]
    transp = sum(1 for a in alfa if a < 8)
    opaco = sum(1 for a in alfa if a > 247)
    return {"ok": True, "pixels": len(alfa),
            "transparente_pct": round(100.0 * transp / len(alfa), 1),
            "opaco_pct": round(100.0 * opaco / len(alfa), 1)}


def main() -> None:
    ap = argparse.ArgumentParser(prog="pipeline.py")
    ap.add_argument("acao", choices=("medir", "render", "webm", "conferir"))
    ap.add_argument("--variante", choices=VARIANTES)
    ap.add_argument("--clipe", choices=CLIPES)
    ap.add_argument("--amostras", type=int, default=AMOSTRAS)
    a = ap.parse_args()

    if a.acao == "medir":
        medir()
    elif a.acao == "render":
        render([a.variante] if a.variante else VARIANTES,
               [a.clipe] if a.clipe else CLIPES, a.amostras)
    elif a.acao == "webm":
        webm()
    else:
        for f in sorted(SAIDA.glob("*.webm")):
            print("  %-34s %s" % (f.name, conferir_alfa(f)))


if __name__ == "__main__":
    main()
