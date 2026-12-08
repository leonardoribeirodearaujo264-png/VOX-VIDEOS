"""Monta as tres provas do calendario 3D.

    python provas.py referencia   # rasteriza o SVG do app em alta
    python provas.py lado-a-lado  # prova 1: render ao lado da referencia
    python provas.py fundos       # prova 2: sobre fundo escuro e claro
    python provas.py sobrepor     # prova 3: WebM sobre video 1080x1920 + "07"
    python provas.py tudo

A prova 3 nao usa filmagem de cliente: o fundo e gerado pelo proprio FFmpeg.
Material de prova circula, e este projeto ja vazou dado de cliente dentro de
um pacote uma vez.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PROVAS = RAIZ / "provas"
SAIDA = RAIZ / "saida"
TMP = RAIZ / "_tmp"

FFMPEG = Path("C:/Users/leona/AppData/Local/Microsoft/WinGet/Packages/"
              "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/"
              "ffmpeg-9.0.1-full_build/bin/ffmpeg.exe")
PY_APP = Path("D:/VOX-VIDEOS/_python/python.exe")
SVG = Path("D:/VOX-VIDEOS/_elementos/icones/calendar.svg")
FONTE = "D:/VOX-VIDEOS/_fontes/Montserrat-ExtraBold.ttf"
FONTE_FF = FONTE.replace(":", "\\:")

CINZA = "0x6E7681"
ESCURO = "0x0E1116"
CLARO = "0xF2F4F7"


def ff(args: list, saida_arquivo: Path) -> None:
    r = subprocess.run([str(FFMPEG), "-y", "-v", "error"] + [str(a) for a in args],
                       capture_output=True, text=True)
    if r.returncode != 0 or not saida_arquivo.exists():
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit("ffmpeg falhou: %s" % saida_arquivo.name)
    print("  %s  (%.0f kB)" % (saida_arquivo.name,
                               saida_arquivo.stat().st_size / 1024))


def rotulo(texto: str, x: str, y: int, tam: int = 38,
           cor: str = "white") -> str:
    return ("drawtext=fontfile='%s':text='%s':fontcolor=%s:fontsize=%d"
            ":x=%s:y=%d" % (FONTE_FF, texto, cor, tam, x, y))


# ============================== referencia =================================
def referencia() -> None:
    """Rasteriza o icone 2D que o app ja usa, no tamanho do render.

    Esta e a referencia honesta que tenho em maos: nao recebi as imagens de
    inspiracao 3D, entao o que da para provar e que a silhueta 3D e o mesmo
    desenho que o app mostra hoje.
    """
    PROVAS.mkdir(parents=True, exist_ok=True)
    alvo = PROVAS / "referencia-2d.png"
    codigo = r'''
import sys
from pathlib import Path
from svglib.svglib import svg2rlg
from reportlab.graphics import renderPM
import io

svg = Path(sys.argv[1]).read_text(encoding="utf-8")
# o SVG usa stroke="currentColor"; o app troca pela cor escolhida
svg = svg.replace("currentColor", "#1F2430")
tmp = Path(sys.argv[3])
tmp.write_text(svg, encoding="utf-8")
d = svg2rlg(str(tmp))
lado = 760.0
k = lado / 24.0
d.scale(k, k)
d.width = d.height = lado
renderPM.drawToFile(d, sys.argv[2], fmt="PNG", bg=0xF2F4F7)
print("ok")
'''
    script = TMP / "rasterizar.py"
    TMP.mkdir(parents=True, exist_ok=True)
    script.write_text(codigo, encoding="utf-8")
    r = subprocess.run([str(PY_APP), "-I", str(script), str(SVG), str(alvo),
                        str(TMP / "calendar_cor.svg")],
                       capture_output=True, text=True)
    if r.returncode != 0 or not alvo.exists():
        print(r.stdout, r.stderr, file=sys.stderr)
        raise SystemExit("rasterizacao do SVG falhou")
    print("  %s" % alvo.name)


# ============================ prova 1: lado a lado =========================
def lado_a_lado(quadro: Path) -> None:
    alvo = PROVAS / "prova1-lado-a-lado.png"
    ref = PROVAS / "referencia-2d.png"
    if not ref.exists():
        referencia()
    ff(["-i", ref, "-i", quadro,
        "-filter_complex",
        "color=%s:1080x1080[bgA];color=%s:1080x1080[bgB];"
        "[0:v]scale=760:760[r];[bgA][r]overlay=(W-w)/2:(H-h)/2[a];"
        "[1:v]format=rgba[c];[bgB][c]overlay=0:0[b];"
        "[a][b]hstack=inputs=2[s];"
        "[s]pad=2160:1180:0:100:%s[p];"
        "[p]%s,%s[out]"
        % (CLARO, CLARO, CLARO,
           rotulo("REFERENCIA  icone 2D do app", "180", 32, 40, "0x1F2430"),
           rotulo("RENDER 3D  Cycles 1080x1080", "1320", 32, 40, "0x1F2430")),
        "-map", "[out]", "-frames:v", "1", alvo], alvo)


# ============================= prova 2: fundos =============================
def fundos(quadro: Path) -> None:
    alvo = PROVAS / "prova2-fundos.png"
    ff(["-i", quadro,
        "-filter_complex",
        "color=%s:1080x1080[esc];color=%s:1080x1080[cla];"
        "[0:v]format=rgba,split=2[c1][c2];"
        "[esc][c1]overlay=0:0[a];[cla][c2]overlay=0:0[b];"
        "[a][b]hstack=inputs=2[s];"
        "[s]pad=2160:1180:0:100:0x3A3F47[p];"
        "[p]%s,%s[out]"
        % (ESCURO, CLARO,
           rotulo("SOBRE FUNDO ESCURO  #0E1116", "150", 32),
           rotulo("SOBRE FUNDO CLARO  #F2F4F7", "1250", 32)),
        "-map", "[out]", "-frames:v", "1", alvo], alvo)


# =========================== prova 3: sobreposicao =========================
def sobrepor(variante: str = "dourado") -> None:
    """WebM com alfa sobre video 1080x1920, com o '07' posto pelo JSON.

    O texto NAO esta no render. A posicao vem de `movimento` no JSON: no
    estado parado a face so sobe e desce num seno exato, entao da para
    escrever a posicao como expressao de tempo e dispensar a tabela quadro a
    quadro.
    """
    dados = json.loads((SAIDA / ("calendario-%s.json" % variante)).read_text(
        encoding="utf-8"))
    clipe = dados["clipes"]["parado"]
    webm = SAIDA / clipe["arquivo"]
    if not webm.exists():
        raise SystemExit("falta %s -- rode o render e o webm antes" % webm.name)

    m = clipe["movimento"]
    desloc_y = (1920 - 1080) // 2          # calendario centrado no 9:16
    # coef_px, nao amplitude_px: o coeficiente carrega o sinal. Com
    # amplitude (sempre positiva) o texto anda para o lado contrario
    # da peca, com o dobro do erro.
    periodo, coef = m["periodo_s"], m["coef_px"]
    cy = m["cy_centro"] + desloc_y
    # o tamanho da fonte sai da altura da face, nao de um chute
    tam = int(m["alt"] * 0.62)
    # drawtext centra pela CAIXA da fonte, que inclui o espaco do
    # descendente; digito nenhum usa esse espaco, entao a tinta sobe. Medido
    # em 08/10/2026: 15,1 px numa fonte de 267 px. O JSON traz o fator.
    comp = dados.get("texto", {}).get("compensacao_ffmpeg", 0.0) * tam

    fundo = TMP / "fundo-teste.mp4"
    TMP.mkdir(parents=True, exist_ok=True)
    ff(["-f", "lavfi", "-i",
        "testsrc2=size=1080x1920:rate=30:duration=2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", fundo], fundo)

    alvo = PROVAS / ("prova3-sobreposicao-%s.mp4" % variante)
    ff(["-i", fundo,
        # libvpx-vp9 na ENTRADA: o decodificador nativo descarta o alfa
        "-c:v", "libvpx-vp9", "-i", webm,
        "-filter_complex",
        "[1:v]format=rgba[el];"
        "[0:v][el]overlay=0:%d:format=auto[comp];"
        "[comp]drawtext=fontfile='%s':text='07':fontcolor=0x1F2430"
        ":fontsize=%d:x=(%0.2f-text_w/2)"
        ":y=(%0.2f+(%0.3f)*sin(2*PI*t/%0.4f)-text_h/2+%0.2f)[out]"
        % (desloc_y, FONTE_FF, tam, m["cx"], cy, coef, periodo, comp),
        "-map", "[out]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-t", "2", alvo], alvo)

    # um quadro parado da prova, para olhar sem abrir video
    still = PROVAS / ("prova3-quadro-%s.png" % variante)
    ff(["-i", alvo, "-ss", "0.5", "-frames:v", "1", still], still)


def main() -> None:
    acao = sys.argv[1] if len(sys.argv) > 1 else "tudo"
    quadro = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "provas" / "cheio" / "0001.png"
    PROVAS.mkdir(parents=True, exist_ok=True)
    if acao in ("referencia", "tudo"):
        referencia()
    if acao in ("lado-a-lado", "tudo"):
        lado_a_lado(quadro)
    if acao in ("fundos", "tudo"):
        fundos(quadro)
    if acao in ("sobrepor", "tudo"):
        sobrepor()


if __name__ == "__main__":
    main()
