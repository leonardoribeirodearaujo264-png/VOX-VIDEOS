"""Marca d'agua: dez estilos, ciente da safe area do Reels.

Sobre o icone do Instagram: NAO ha asset licenciado neste projeto, entao a
marca sai como texto. O glifo da camera e marca registrada da Meta e o uso tem
regras proprias. Com --logo voce poe a SUA imagem, que e o caminho honesto.

Posicoes respeitam a UI do Reels/TikTok:
  sup-esq / sup-dir   abaixo da barra de status (y >= 8,5% da altura)
  inf-esq / inf-dir   acima da faixa de controles (base <= 82% da altura)
A posicao inferior central NAO existe de proposito: e onde ficam legenda do
post, @usuario e audio.

Uso:
    python watermark.py --out marca.png --arroba @usuario
        [--estilo pilula] [--pos sup-esq] [--tamanho 34] [--opacidade .78]
        [--cor FFFFFF] [--cor-fundo 000000] [--fonte "Montserrat ExtraBold"]
        [--logo logo.png] [--sublinha "texto pequeno"]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Tamanho do quadro: a marca e posicionada em porcentagem, entao trocar o
# par reposiciona corretamente para YouTube (1920x1080) sem outro codigo.
W, H = 1080, 1920

# margens de seguranca
MARG_X = int(W * 0.063)
TOPO_MIN = int(H * 0.085)
BASE_MAX = int(H * 0.82)

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from caminhos import FONTES as PASTA_FONTES, fonte_do_sistema

ESTILOS = {
    "texto": "So o texto, com sombra. Discreto.",
    "pilula": "Chip escuro arredondado atras do texto.",
    "contorno": "Texto com contorno grosso, sem fundo. Le em qualquer imagem.",
    "barra": "Faixa horizontal atravessando, texto alinhado a esquerda.",
    "assinatura": "Letra manuscrita, sem fundo. Parece assinatura.",
    "neon": "Texto com brilho na cor de destaque.",
    "caixa": "Retangulo solido de cantos retos.",
    "minimal": "Pequeno, letra espacada, opacidade baixa.",
    "selo": "Pilula com ponto colorido, estilo 'editado por I.A.'.",
    "logo": "Sua imagem PNG, com o @ opcional ao lado.",
}


def achar_fonte(nome: str, tam: int) -> ImageFont.FreeTypeFont:
    """Resolve a familia pelo nome, procurando nas fontes do app e do sistema."""
    # As do produto viajam junto; as do sistema sao oferecidas quando existem
    proprias = {
        "Anton": "Anton.ttf", "Bangers": "Bangers.ttf",
        "Bebas Neue": "BebasNeue.ttf", "Inter": "Inter.ttf",
        "Inter Tight": "InterTight.ttf", "JetBrains Mono": "JetBrainsMono.ttf",
        "Luckiest Guy": "LuckiestGuy.ttf", "Oswald": "Oswald.ttf",
        "Poppins": "Poppins-Bold.ttf", "Poppins Black": "Poppins-Black.ttf",
        "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
        "Instrument Serif": "InstrumentSerif.ttf",
        "Montserrat ExtraBold": "Montserrat-ExtraBold.ttf",
    }
    do_sistema = {
        "Segoe UI Black": "seguibl.ttf", "Segoe UI Semibold": "seguisb.ttf",
        "Segoe Script": "segoesc.ttf", "Segoe Print": "segoepr.ttf",
        "Ink Free": "Inkfree.ttf", "Impact": "impact.ttf",
        "Arial": "arialbd.ttf", "Bahnschrift": "bahnschrift.ttf",
    }
    mapa = {k: PASTA_FONTES / v for k, v in proprias.items()}
    for k, v in do_sistema.items():
        achada = fonte_do_sistema(v)
        if achada:
            mapa[k] = achada

    cam = mapa.get(nome)
    if cam and cam.exists():
        return ImageFont.truetype(str(cam), tam)
    # qualquer fonte propria serve de reserva: elas sempre viajam com o app
    for alt in (PASTA_FONTES / "InterTight.ttf", PASTA_FONTES / "Inter.ttf",
                *sorted(PASTA_FONTES.glob("*.ttf"))):
        if alt.exists():
            return ImageFont.truetype(str(alt), tam)
    return ImageFont.load_default()


def _rgb(c: str) -> tuple[int, int, int]:
    h = str(c or "FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    n = int(h, 16)
    return ((n >> 16) & 255, (n >> 8) & 255, n & 255)


def _larg(d: ImageDraw.ImageDraw, txt: str, f) -> int:
    return int(d.textlength(txt, font=f))


def desenhar_instagram(d: ImageDraw.ImageDraw, x: int, cy: int, g: int, cor) -> None:
    """Glifo simplificado de camera (quadrado arredondado, circulo, ponto),
    desenhado por nos: nao e a logo oficial da Meta. As proporcoes sao as
    MESMAS do <svg> do preview (frontend/src/componentes/Preview.jsx):
    viewBox 100, moldura 4.5..95.5 raio 28 traco 9, circulo r 23, ponto
    (72, 28) r 7."""
    k = g / 100.0
    tr = max(2, int(round(9 * k)))
    top = cy - g // 2
    d.rounded_rectangle((x + 4.5 * k, top + 4.5 * k, x + 95.5 * k, top + 95.5 * k),
                        radius=int(28 * k), outline=cor, width=tr)
    d.ellipse((x + 50 * k - 23 * k, top + 50 * k - 23 * k, x + 50 * k + 23 * k, top + 50 * k + 23 * k),
              outline=cor, width=tr)
    d.ellipse((x + 72 * k - 7 * k, top + 28 * k - 7 * k, x + 72 * k + 7 * k, top + 28 * k + 7 * k),
              fill=cor)


def montar_chip(estilo: str, arroba: str, size: int, cor: str, cor_fundo: str,
                fonte: str, logo: Path | None, sublinha: str,
                instagram: bool = False) -> Image.Image:
    """Desenha so a marca, num canvas justo. O posicionamento vem depois."""
    rgb_t, rgb_f = _rgb(cor), _rgb(cor_fundo)
    nome_fonte = fonte
    if estilo == "assinatura" and fonte in (None, "", "Montserrat ExtraBold"):
        nome_fonte = "Segoe Script"
    f = achar_fonte(nome_fonte, size)
    fs = achar_fonte(nome_fonte, max(10, int(size * 0.52))) if sublinha else None

    medidor = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    tw = _larg(medidor, arroba, f)
    th = size
    sw = _larg(medidor, sublinha, fs) if fs else 0

    ic = None
    ic_w = 0
    # glifo do Instagram, opcional, antes do texto (mesmo tamanho da letra)
    glifo = int(size * 1.0) if (instagram and estilo != "logo") else 0
    glifo_gap = int(size * 0.32) if glifo else 0
    if estilo == "logo" and logo and logo.exists():
        ic = Image.open(logo).convert("RGBA")
        r = (size * 1.35) / ic.height
        ic = ic.resize((max(1, int(ic.width * r)), int(size * 1.35)), Image.LANCZOS)
        ic_w = ic.width + (int(size * 0.38) if arroba else 0)

    pad_x = int(size * (0.30 if estilo in ("texto", "assinatura", "minimal",
                                           "contorno", "neon") else 0.62))
    pad_y = int(size * (0.18 if estilo in ("texto", "assinatura", "minimal",
                                           "contorno", "neon") else 0.40))
    ponto = int(size * 0.34) if estilo == "selo" else 0
    ponto_gap = int(size * 0.34) if ponto else 0

    corpo_w = ic_w + max(tw, sw) + ponto + ponto_gap + glifo + glifo_gap
    pw = corpo_w + pad_x * 2
    ph = th + pad_y * 2 + (int(size * 0.72) if fs else 0)
    if estilo == "barra":
        pw = max(pw, int(W * 0.46))
    # folga para o brilho e o contorno nao serem cortados
    folga = int(size * (0.9 if estilo == "neon" else 0.45))
    img = Image.new("RGBA", (pw + folga * 2, ph + folga * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox, oy = folga, folga

    # ---- fundo ----
    if estilo in ("pilula", "selo"):
        d.rounded_rectangle((ox, oy, ox + pw - 1, oy + ph - 1), ph // 2,
                            fill=(*rgb_f, 165))
    elif estilo == "caixa":
        d.rectangle((ox, oy, ox + pw - 1, oy + ph - 1), fill=(*rgb_f, 205))
    elif estilo == "barra":
        d.rectangle((ox, oy, ox + pw - 1, oy + ph - 1), fill=(*rgb_f, 150))
        d.rectangle((ox, oy, ox + max(3, int(size * 0.12)), oy + ph - 1),
                    fill=(*rgb_t, 255))

    x = ox + pad_x
    centro_y = oy + pad_y + th // 2

    if ponto:
        d.ellipse((x, centro_y - ponto // 2, x + ponto, centro_y + ponto // 2),
                  fill=(*_rgb("E0533D"), 255))
        x += ponto + ponto_gap

    if ic is not None:
        img.alpha_composite(ic, (x, oy + (ph - ic.height) // 2))
        x += ic_w

    if glifo:
        desenhar_instagram(d, x, centro_y, glifo, (*rgb_t, 255))
        x += glifo + glifo_gap

    # ---- texto ----
    if estilo == "neon":
        brilho = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(brilho).text((x, centro_y), arroba, font=f,
                                    fill=(*rgb_t, 255), anchor="lm")
        img.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(size * 0.30)))
        img.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(size * 0.12)))
    elif estilo == "contorno":
        d.text((x, centro_y), arroba, font=f, fill=(0, 0, 0, 235), anchor="lm",
               stroke_width=max(2, int(size * 0.16)), stroke_fill=(0, 0, 0, 235))

    if estilo in ("texto", "assinatura", "minimal"):
        # Sombra em vez de fundo: nao tampa a imagem. A assinatura leva duas
        # passadas porque a letra e fina e sumia contra parede clara.
        passadas = 2 if estilo == "assinatura" else 1
        for _ in range(passadas):
            sombra = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(sombra).text((x + 2, centro_y + 3), arroba, font=f,
                                        fill=(0, 0, 0, 215), anchor="lm")
            img.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(size * 0.09)))

    d.text((x, centro_y), arroba, font=f, fill=(*rgb_t, 255), anchor="lm")

    if fs and sublinha:
        d.text((x, oy + pad_y + th + int(size * 0.40)), sublinha, font=fs,
               fill=(*rgb_t, 190), anchor="lm")

    return img


def posicionar(chip: Image.Image, pos: str, opac: float,
               x: float | None = None, y: float | None = None, rot: float = 0.0):
    """Coloca o chip no canvas.

    Dois modos: por canto (os quatro presets) ou por coordenada livre, quando
    x e y vem preenchidos. A coordenada e o CENTRO do chip, em fracao da tela
    -- a mesma convencao dos elementos graficos, para arrastar no preview
    funcionar igual nos dois.

    Mesmo no modo livre o chip e mantido dentro da area util: fora dela o
    Reels cobre com a propria interface.
    """
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    chip = chip.copy()
    chip.putalpha(chip.getchannel("A").point(lambda a: int(a * opac)))
    if abs(float(rot or 0)) > 0.01:
        # girado em torno do proprio centro, como o preview (CSS rotate);
        # sentido horario positivo, igual ao `rot` das outras camadas
        chip = chip.rotate(-float(rot), expand=True, resample=Image.BICUBIC)
    pw, ph = chip.size

    if x is not None and y is not None:
        cx, cy = int(x * W), int(y * H)
        px = max(MARG_X, min(W - MARG_X - pw, cx - pw // 2))
        py = max(TOPO_MIN, min(BASE_MAX - ph, cy - ph // 2))
        xy = (px, py)
    elif pos == "sup-esq":
        xy = (MARG_X, TOPO_MIN)
    elif pos == "sup-dir":
        xy = (W - MARG_X - pw, TOPO_MIN)
    elif pos == "inf-esq":
        xy = (MARG_X, BASE_MAX - ph)
    elif pos == "inf-dir":
        xy = (W - MARG_X - pw, BASE_MAX - ph)
    else:
        raise SystemExit("posicao invalida: %s" % pos)
    img.alpha_composite(chip, xy)
    return img, (xy[0], xy[1], pw, ph)


def main() -> None:
    # `global` tem de vir antes de QUALQUER uso de W nesta funcao,
    # e o argparse le W no default -- por isso abre o main.
    global W, H
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arroba", default="")
    ap.add_argument("--estilo", default="pilula", choices=sorted(ESTILOS))
    ap.add_argument("--rot", type=float, default=0.0, help="rotacao em graus (horario)")
    ap.add_argument("--pos", default="sup-esq",
                    choices=["sup-esq", "sup-dir", "inf-esq", "inf-dir"])
    ap.add_argument("--tamanho", type=int, default=34)
    ap.add_argument("--opacidade", type=float, default=0.78)
    ap.add_argument("--cor", default="FFFFFF")
    ap.add_argument("--cor-fundo", dest="cor_fundo", default="000000")
    ap.add_argument("--fonte", default="Montserrat ExtraBold")
    ap.add_argument("--sublinha", default="")
    ap.add_argument("--logo", type=Path, default=None)
    ap.add_argument("--instagram", action="store_true",
                    help="glifo simplificado de camera antes do @ (desenho nosso)")
    ap.add_argument("--x", type=float, default=None,
                    help="centro do chip, fracao da largura (ignora --pos)")
    ap.add_argument("--y", type=float, default=None,
                    help="centro do chip, fracao da altura")
    ap.add_argument("--largura", type=int, default=W,
                    help="largura do quadro (1080 vertical, 1920 YouTube)")
    ap.add_argument("--altura", type=int, default=H,
                    help="altura do quadro (1920 vertical, 1080 YouTube)")
    ap.add_argument("--fundo", type=int, default=None,
                    help="compatibilidade: 0 equivale a --estilo texto")
    a = ap.parse_args()
    # trocar o quadro aqui reposiciona tudo que e calculado
    # em porcentagem, sem tocar em preset nenhum
    W, H = a.largura, a.altura


    estilo = a.estilo
    if a.fundo == 0 and estilo == "pilula":
        estilo = "texto"
    if estilo == "logo" and not (a.logo and a.logo.exists()):
        raise SystemExit("estilo 'logo' precisa de --logo com um arquivo existente")
    if not a.arroba and estilo != "logo":
        raise SystemExit("sem --arroba nao ha o que escrever")

    chip = montar_chip(estilo, a.arroba, a.tamanho, a.cor, a.cor_fundo,
                       a.fonte, a.logo, a.sublinha, instagram=a.instagram)
    img, caixa = posicionar(chip, a.pos, a.opacidade, a.x, a.y, rot=a.rot)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    img.save(a.out)

    x, y, w, h = caixa
    print("marca   %-11s %s  %dpx  opacidade %.2f"
          % (estilo, a.arroba or "(logo)", a.tamanho, a.opacidade))
    print("caixa   x %d-%d  y %d-%d  (base em %.1f%% da altura)"
          % (x, x + w, y, y + h, (y + h) / H * 100))
    print("safe    lateral %dpx (%.1f%%) | fora dos controles do Reels: %s"
          % (min(x, W - (x + w)), min(x, W - (x + w)) / W * 100,
             "sim" if (y >= TOPO_MIN - 1 and y + h <= BASE_MAX + 1) else "NAO"))
    print("salvo   %s" % a.out)


if __name__ == "__main__":
    main()
