"""Elemento grafico sobre o video: icone de traco, em PNG com fundo vazado.

Os icones vem do Lucide (licenca ISC, uso comercial liberado), guardados como
SVG em _elementos/icones (ver caminhos.ICONES). Sao desenhos de TRACO: a cor e a
espessura nao estao fixadas no arquivo, entao da para recolorir sem perder
qualidade -- e o motivo de guardar SVG e nao PNG pronto.

O svglib rasteriza em Python puro. Foi a escolha por nao exigir DLL de sistema
no Windows, ao contrario do cairosvg.

Uso:
    python elemento.py --icone flame --out e.png --tamanho 220
        [--cor FFE600] [--espessura 2.2] [--sombra 0.45]
"""

from __future__ import annotations

import argparse
import io
import re
from pathlib import Path

from PIL import Image, ImageFilter

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from caminhos import ICONES as PASTA


def listar() -> list[str]:
    return sorted(p.stem for p in PASTA.glob("*.svg"))


def rasterizar(svg: str, lado: int, cor: str) -> Image.Image:
    """Rasteriza o icone com fundo REALMENTE vazado.

    O renderPM nao entrega alfa de forma confiavel: pedir "transparent" ainda
    deixava um retangulo branco atras do desenho, que aparecia por cima do
    video como um adesivo. A saida e desenhar o traco em BRANCO sobre PRETO e
    usar a luminancia como canal alfa -- icone de traco e monocromatico, entao
    a luminancia descreve exatamente onde ha tinta. Depois pinta tudo da cor
    pedida. De quebra, a borda sai suavizada de graca.
    """
    from reportlab.graphics import renderPM
    from svglib.svglib import svg2rlg

    # qualquer que seja a cor final, rasteriza em branco
    svg_branco = re.sub(r'stroke="#[0-9a-fA-F]{3,8}"', 'stroke="#FFFFFF"', svg)
    desenho = svg2rlg(io.BytesIO(svg_branco.encode("utf-8")))
    if desenho is None:
        raise RuntimeError("svg invalido")
    # o Lucide vem num viewBox 24x24; escala antes de rasterizar, para a
    # borda sair limpa em vez de ampliada depois
    k = lado / max(1.0, desenho.width or 24)
    desenho.width *= k
    desenho.height *= k
    desenho.scale(k, k)
    png = renderPM.drawToString(desenho, fmt="PNG", bg=0x000000)
    cinza = Image.open(io.BytesIO(png)).convert("L")

    rgb = _rgb(cor)
    img = Image.new("RGBA", cinza.size, (*rgb, 0))
    img.putalpha(cinza)
    return img


def _rgb(c: str) -> tuple[int, int, int]:
    h = str(c or "FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    n = int(h, 16)
    return ((n >> 16) & 255, (n >> 8) & 255, n & 255)


def gerar(nome: str, lado: int, cor: str, espessura: float,
          sombra: float) -> Image.Image:
    f = PASTA / (nome + ".svg")
    if not f.exists():
        raise SystemExit("icone nao encontrado: %s" % nome)
    svg = f.read_text(encoding="utf-8")
    # currentColor nao significa nada fora de um documento HTML
    svg = svg.replace('stroke="currentColor"', 'stroke="#FFFFFF"')
    svg = re.sub(r'stroke-width="[\d.]+"',
                 'stroke-width="%.2f"' % espessura, svg)

    img = rasterizar(svg, lado, cor)

    if sombra > 0:
        base = Image.new("RGBA", (img.width + lado // 4, img.height + lado // 4),
                         (0, 0, 0, 0))
        sob = Image.new("RGBA", base.size, (0, 0, 0, 0))
        preto = Image.new("RGBA", img.size, (0, 0, 0, 255))
        preto.putalpha(img.getchannel("A"))
        sob.alpha_composite(preto, (lado // 8, lado // 8 + lado // 24))
        sob = sob.filter(ImageFilter.GaussianBlur(lado * 0.045))
        sob.putalpha(sob.getchannel("A").point(lambda a: int(a * sombra)))
        base.alpha_composite(sob)
        base.alpha_composite(img, (lado // 8, lado // 8))
        return base
    return img


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--icone")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--tamanho", type=int, default=220)
    ap.add_argument("--cor", default="FFFFFF")
    ap.add_argument("--espessura", type=float, default=2.2)
    ap.add_argument("--sombra", type=float, default=0.45)
    ap.add_argument("--listar", action="store_true")
    a = ap.parse_args()

    if a.listar:
        for n in listar():
            print(n)
        return
    if not (a.icone and a.out):
        raise SystemExit("use --icone e --out, ou --listar")

    img = gerar(a.icone, a.tamanho, a.cor, a.espessura, a.sombra)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    img.save(a.out)
    print("elemento %s  %dpx  #%s  -> %s" % (a.icone, a.tamanho, a.cor, a.out))


if __name__ == "__main__":
    main()
