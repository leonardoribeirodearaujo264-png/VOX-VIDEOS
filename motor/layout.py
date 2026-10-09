"""Onde cada midia fica na tela, e com que tamanho.

Gemeo de frontend/src/layout.js. Os dois leem casos/layout.json nos testes.

O PROBLEMA QUE ISTO RESOLVE

O preview desenhava imagem com `object-cover` fixo, sem alternativa. Uma
manchete 16:9 ou um print quadrado entravam num quadro 9:16 ampliados ate
cobrir, e o que sobrava era cortado -- em geral justamente o texto, que fica
nas bordas. Nao havia como pedir "cabe inteira".

Aqui existe um modo por item:

  contain   cabe INTEIRA, sobra espaco. E o padrao para imagem e print:
            uma manchete cortada nao serve para nada.
  cover     COBRE a tela, corta o excedente. E o padrao para B-roll em tela
            cheia, onde a borda nao carrega informacao.
  livre     a pessoa manda na escala; nada e ajustado automaticamente.

A mesma funcao calcula o retangulo para o preview (em pixels de tela) e para
o `filter_complex` (em pixels do video de saida). Uma conta so, dois
consumidores -- igual a `composicao`, `legenda` e `tempo`.

Tudo aqui e funcao pura.
"""

from __future__ import annotations

MODOS = ("contain", "cover", "livre")

# Modo de quem nao disse nada. Projetos antigos nao tem o campo, e abrir um
# deles NAO pode mudar o que a pessoa ja viu: o comportamento antigo era
# cover para tudo, entao e isso que um item sem campo recebe.
PADRAO_ANTIGO = "cover"

# Modos para material NOVO, por tipo. Imagem e print entram inteiros; video
# de tela cheia cobre.
PADRAO_NOVO = {"imagem": "contain", "video": "cover", "cena": "cover"}


def razao(sw: float, sh: float, lw: float, lh: float, encaixe: str) -> float:
    """Fator de escala que leva sw x sh para dentro de lw x lh."""
    if not sw or not sh:
        return 1.0
    if encaixe == "livre":
        return 1.0
    por_largura = lw / sw
    por_altura = lh / sh
    # cover pega o MAIOR: o menor lado passa a caber, o maior sobra e e
    # cortado. contain pega o MENOR: o maior lado passa a caber, o menor
    # sobra como espaco vazio.
    return max(por_largura, por_altura) if encaixe == "cover" \
        else min(por_largura, por_altura)


def encaixar(sw: float, sh: float, lw: float, lh: float,
             encaixe: str = PADRAO_ANTIGO, escala: float = 1.0,
             pos_x: float = 0.0, pos_y: float = 0.0) -> dict:
    """Retangulo da midia dentro do canvas.

    sw, sh   dimensoes da midia (imagem, video, PNG)
    lw, lh   dimensoes do canvas (quadro de saida, ou do preview)
    escala   multiplicador de quem edita, por cima do encaixe
    pos_x    deslocamento horizontal em FRACAO da largura do canvas
    pos_y    idem, vertical

    Devolve {x, y, w, h} em pixels do canvas. x e y podem ser negativos: em
    `cover` parte da midia fica fora, e e isso mesmo.
    """
    if encaixe not in MODOS:
        encaixe = PADRAO_ANTIGO
    if not sw or not sh:
        return {"x": 0.0, "y": 0.0, "w": float(lw), "h": float(lh)}

    r = razao(sw, sh, lw, lh, encaixe) * (escala if escala else 1.0)
    w = sw * r
    h = sh * r
    return {
        "x": (lw - w) / 2.0 + pos_x * lw,
        "y": (lh - h) / 2.0 + pos_y * lh,
        "w": w,
        "h": h,
    }


def modo_de(item: dict, tipo: str = "imagem") -> str:
    """O encaixe de um item, respeitando quem nao tem o campo.

    Item antigo (sem `encaixe`) continua em cover, que era o comportamento
    de antes. Item novo recebe o padrao do tipo. A diferenca importa: abrir
    um projeto antigo nao pode reposicionar nada.
    """
    m = (item or {}).get("encaixe")
    if m in MODOS:
        return m
    return PADRAO_ANTIGO if item is not None and "encaixe" not in (item or {}) \
        else PADRAO_NOVO.get(tipo, "contain")


# ------------------------------------------------------------- ffmpeg ------
def filtro_scale(lw: int, lh: int, encaixe: str) -> str:
    """O trecho de `scale` que corresponde a este encaixe.

    contain  decrease + pad   cabe inteira, o resto fica transparente
    cover    increase + crop  cobre e corta o excedente
    livre    scale simples na razao pedida por quem edita

    `force_original_aspect_ratio` existe justamente para nao distorcer: sem
    ele, `scale=w:h` estica a imagem para o retangulo, e um print 16:9 num
    quadro 9:16 sairia achatado.
    """
    if encaixe == "cover":
        return ("scale=%d:%d:force_original_aspect_ratio=increase,"
                "crop=%d:%d" % (lw, lh, lw, lh))
    if encaixe == "contain":
        return ("scale=%d:%d:force_original_aspect_ratio=decrease,"
                "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black@0" % (lw, lh, lw, lh))
    return "scale=%d:%d:force_original_aspect_ratio=decrease" % (lw, lh)


# Folga de proporcao abaixo da qual nao vale a pena trocar de modo. 4% cobre
# arredondamento de resolucao (1080x1920 contra 1082x1920, por exemplo) sem
# criar barra por nada.
FOLGA_PROPORCAO = 0.04


def modo_do_quadro(sw: float, sh: float, lw: float, lh: float,
                   compondo: bool) -> str:
    """Como o VIDEO PRINCIPAL entra no quadro de saida.

    Nao e o mesmo caso de uma imagem solta. Aqui:

      sem composicao   sempre cover. Encaixar deixaria tarjas pretas em volta
                       da pessoa, que e pior do que cortar a borda.
      com composicao   depende da proporcao. Gravacao vertical indo para o
                       YouTube precisa CABER (a pessoa aparece inteira) e
                       deixar as laterais para o fundo desfocado. Proporcoes
                       parecidas continuam em cover, que nao corta nada
                       relevante.

    O preview e o filter_complex chamam esta funcao -- e o que impede o
    enquadramento de divergir entre a tela e o arquivo.
    """
    if not (compondo and sw and sh and lw and lh):
        return "cover"
    alvo = lw / lh
    origem = sw / sh
    return "contain" if abs(origem - alvo) / alvo > FOLGA_PROPORCAO else "cover"
