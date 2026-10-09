"""Gera o PDF de instrucoes que vai junto com o editor, para o cliente.

    python guia_cliente.py --link "https://..." --suporte "seu@email.com"

O link de download e o contato entram por parametro de proposito: eles mudam
a cada entrega, e PDF com link velho e pior do que PDF nenhum -- o cliente
tenta, falha, e liga achando que o produto esta quebrado.

As fontes sao as proprias do editor (_fontes/), nao as do sistema: o PDF tem
de sair igual em qualquer maquina que o gere.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas

RAIZ = Path(__file__).resolve().parent
FONTES = RAIZ / "_fontes"

TINTA = colors.HexColor("#17171C")
SUAVE = colors.HexColor("#6B6B78")
VERDE = colors.HexColor("#0E9F6E")
VERDE_CLARO = colors.HexColor("#E6F6F0")
AMBAR = colors.HexColor("#B45309")
AMBAR_CLARO = colors.HexColor("#FEF3C7")
LINHA = colors.HexColor("#E3E3E8")

L, A = A4
MARGEM = 20 * mm


def _fontes() -> tuple[str, str]:
    """Registra as fontes do editor. Cai no Helvetica se faltar alguma."""
    try:
        pdfmetrics.registerFont(TTFont("VoxTitulo", str(FONTES / "Montserrat-ExtraBold.ttf")))
        pdfmetrics.registerFont(TTFont("VoxTexto", str(FONTES / "Inter.ttf")))
        return "VoxTitulo", "VoxTexto"
    except Exception:
        return "Helvetica-Bold", "Helvetica"


TITULO, TEXTO = None, None


class Folha:
    """Cursor de escrita com quebra de pagina automatica."""

    def __init__(self, c: rl_canvas.Canvas):
        self.c = c
        self.y = A - MARGEM
        self.pagina = 1

    def espaco(self, h: float) -> None:
        if self.y - h < 24 * mm:
            self._rodape()
            self.c.showPage()
            self.pagina += 1
            self.y = A - MARGEM

    def pular(self, h: float) -> None:
        self.y -= h

    def _rodape(self) -> None:
        self.c.setFont(TEXTO, 7.5)
        self.c.setFillColor(SUAVE)
        self.c.drawString(MARGEM, 12 * mm, "VOX Videos — guia de instalação")
        self.c.drawRightString(L - MARGEM, 12 * mm, str(self.pagina))

    def fim(self) -> None:
        self._rodape()


def paragrafo(f: Folha, txt: str, *, tam=9.5, cor=TINTA, fonte=None,
              recuo=0.0, entrelinha=4.6) -> None:
    fonte = fonte or TEXTO
    largura = L - 2 * MARGEM - recuo
    palavras = txt.split()
    linha = ""
    linhas = []
    for p in palavras:
        teste = (linha + " " + p).strip()
        if pdfmetrics.stringWidth(teste, fonte, tam) <= largura:
            linha = teste
        else:
            linhas.append(linha)
            linha = p
    if linha:
        linhas.append(linha)
    f.espaco(len(linhas) * (tam + entrelinha))
    f.c.setFont(fonte, tam)
    f.c.setFillColor(cor)
    for ln in linhas:
        f.c.drawString(MARGEM + recuo, f.y, ln)
        f.y -= tam + entrelinha


def passo(f: Folha, n: int, titulo: str, corpo: list[str]) -> None:
    f.espaco(30 * mm)
    f.pular(4 * mm)
    # bola com o numero
    r = 4.6 * mm
    cx, cy = MARGEM + r, f.y - r + 2 * mm
    f.c.setFillColor(VERDE)
    f.c.circle(cx, cy, r, stroke=0, fill=1)
    f.c.setFillColor(colors.white)
    f.c.setFont(TITULO, 10)
    f.c.drawCentredString(cx, cy - 3.4, str(n))

    f.c.setFillColor(TINTA)
    f.c.setFont(TITULO, 12)
    f.c.drawString(MARGEM + 2 * r + 3 * mm, f.y - 2 * mm, titulo)
    f.y -= 9 * mm
    for linha in corpo:
        paragrafo(f, linha, recuo=2 * r + 3 * mm)
    f.pular(1.5 * mm)


def caixa(f: Folha, titulo: str, linhas: list[str], *, fundo, borda,
          cor_titulo) -> None:
    fonte_t, tam_t = TITULO, 9.5
    alt = 9 * mm + len(linhas) * 13
    f.espaco(alt + 8 * mm)
    f.pular(3 * mm)
    y0 = f.y - alt
    f.c.setFillColor(fundo)
    f.c.setStrokeColor(borda)
    f.c.setLineWidth(0.8)
    f.c.roundRect(MARGEM, y0, L - 2 * MARGEM, alt, 3 * mm, stroke=1, fill=1)
    f.c.setFillColor(cor_titulo)
    f.c.setFont(fonte_t, tam_t)
    f.c.drawString(MARGEM + 4 * mm, f.y - 6 * mm, titulo)
    f.c.setFont(TEXTO, 9)
    f.c.setFillColor(TINTA)
    yy = f.y - 11.5 * mm
    for ln in linhas:
        f.c.drawString(MARGEM + 4 * mm, yy, ln)
        yy -= 13
    f.y = y0 - 4 * mm


def secao(f: Folha, txt: str) -> None:
    f.espaco(18 * mm)
    f.pular(6 * mm)
    f.c.setFont(TITULO, 13)
    f.c.setFillColor(TINTA)
    f.c.drawString(MARGEM, f.y, txt)
    f.y -= 3 * mm
    f.c.setStrokeColor(LINHA)
    f.c.setLineWidth(1)
    f.c.line(MARGEM, f.y, L - MARGEM, f.y)
    f.y -= 6 * mm


def capa(f: Folha, link: str) -> None:
    f.c.setFillColor(TINTA)
    f.c.rect(0, A - 46 * mm, L, 46 * mm, stroke=0, fill=1)
    f.c.setFillColor(colors.white)
    f.c.setFont(TITULO, 26)
    f.c.drawString(MARGEM, A - 26 * mm, "VOX")
    w = pdfmetrics.stringWidth("VOX ", TITULO, 26)
    f.c.setFillColor(VERDE)
    f.c.drawString(MARGEM + w, A - 26 * mm, "VIDEOS")
    f.c.setFillColor(colors.HexColor("#9A9AA8"))
    f.c.setFont(TEXTO, 10.5)
    f.c.drawString(MARGEM, A - 34 * mm, "Como instalar e começar a usar")
    f.c.setFont(TEXTO, 8.5)
    f.c.drawRightString(L - MARGEM, A - 34 * mm, "leva de 5 a 15 minutos")
    f.y = A - 56 * mm


def gerar(saida: Path, link: str, suporte: str) -> Path:
    global TITULO, TEXTO
    TITULO, TEXTO = _fontes()

    c = rl_canvas.Canvas(str(saida), pagesize=A4)
    c.setTitle("VOX Videos — guia de instalação")
    c.setAuthor("VOX Videos")
    f = Folha(c)

    capa(f, link)

    paragrafo(f, "O VOX Videos roda no seu computador. Seus vídeos não são "
                 "enviados para a internet: corte, legenda, recorte e "
                 "exportação acontecem na sua máquina.", tam=10)
    f.pular(2 * mm)
    paragrafo(f, "Você não precisa saber programar e não vai digitar nenhum "
                 "comando. São três passos.", tam=10, cor=SUAVE)

    secao(f, "Instalação")

    passo(f, 1, "Baixe o arquivo", [
        link,
        "São cerca de 13 MB. Ele vai para a sua pasta de Downloads.",
    ])

    passo(f, 2, "Descompacte", [
        "Clique com o botão DIREITO no arquivo baixado e escolha "
        "\u201cExtrair tudo\u201d. Confirme na janela que abrir.",
        "Vai aparecer uma pasta chamada VOX-Videos. Abra ela.",
    ])

    passo(f, 3, "Dê dois cliques em INSTALAR.bat", [
        "É o arquivo com esse nome, dentro da pasta que você acabou de "
        "abrir.",
        "Ele pergunta em que pasta instalar. Aperte Enter para usar a pasta "
        "padrão, ou digite outra — por exemplo D:\\VOX-Videos, se os seus "
        "vídeos ficam em outro disco. Reserve cerca de 2,5 GB.",
        "A partir daí é automático: ele prepara tudo e mostra o "
        "progresso. Se a sua máquina ainda não tiver Python ou FFmpeg, "
        "ele baixa sozinho.",
        "Leva de 5 a 15 minutos, dependendo da sua internet. Pode sair e "
        "voltar depois — não precisa ficar olhando.",
        "Ao terminar, aparece o atalho VOX Videos na sua área de trabalho.",
    ])

    caixa(f, "O Windows vai mostrar um aviso azul. Isso é normal.", [
        "A mensagem é \"O Windows protegeu o computador\".",
        "Clique em  Mais informações  e depois em  Executar assim mesmo.",
        "",
        "Isso acontece com todo programa baixado da internet que não pagou",
        "por um certificado de assinatura. Não é vírus.",
    ], fundo=AMBAR_CLARO, borda=colors.HexColor("#FCD34D"), cor_titulo=AMBAR)

    passo(f, 4, "Abra pelo atalho", [
        "O editor abre no seu navegador, no endereço localhost:8000.",
        "Não é um site: é o seu próprio computador. Por isso funciona mesmo "
        "sem internet.",
    ])

    secao(f, "Ativação")

    passo(f, 5, "Cole a chave de licença", [
        "No editor, clique na engrenagem, no canto superior direito.",
        "Cole a chave que você recebeu na compra (ela começa com VOX-) e "
        "clique em Ativar.",
        "Sem a chave o editor abre e edita, mas não exporta o vídeo final.",
    ])

    passo(f, 6, "Cole a chave de IA  (opcional)", [
        "O chat e a edição automática usam inteligência artificial, cobrada "
        "por uso na sua própria conta.",
        "Crie a chave em console.anthropic.com, cole no mesmo lugar "
        "(engrenagem) e clique em Salvar.",
        "O editor testa a chave na hora, para você saber na hora se está "
        "certa.",
        "Sem essa chave você perde o chat e a edição automática. Todo o "
        "resto continua funcionando.",
    ])

    caixa(f, "Onde a sua chave fica guardada", [
        "No Gerenciador de Credenciais do Windows — o mesmo cofre onde o",
        "sistema guarda as suas senhas. Nunca em arquivo de texto, e nunca",
        "enviada para nós: as chamadas saem do seu computador direto para",
        "o provedor.",
    ], fundo=VERDE_CLARO, borda=colors.HexColor("#A7E3CD"), cor_titulo=VERDE)

    secao(f, "Primeiro vídeo")

    passo(f, 7, "Arraste o vídeo para a tela", [
        "O editor prepara uma versão leve para o preview e transcreve a fala "
        "automaticamente. Isso leva alguns minutos na primeira vez.",
    ])

    passo(f, 8, "Peça a edição no Chat IA", [
        "Na aba Chat IA, escreva em português o que você quer. Por exemplo:",
        "     \"Edita esse vídeo no automático\"",
        "     \"Remove os silêncios\"",
        "     \"Deixa a legenda amarela e maior\"",
        "     \"Coloca um ícone de relógio quando eu falo do prazo\"",
        "As abas ao lado (Estilos, Legendas, Fundo, Elementos, Efeitos, "
        "Áudio) fazem tudo na mão, quando você quiser ajustar você mesmo.",
    ])

    passo(f, 9, "Escolha o formato e exporte", [
        "Vertical 9:16 para Reels, TikTok e Shorts. 16:9 para YouTube. "
        "1:1 para o feed.",
        "Trocar o formato reposiciona legenda, marca e elementos sozinho.",
        "Clique em EXPORTAR. O arquivo final fica na pasta do projeto.",
    ])

    secao(f, "Se algo der errado")

    itens = [
        ("\"Nenhum Python com as dependências\"", "Rode o INSTALAR.bat"),
        ("\"FFmpeg não encontrado\"", "Rode o INSTALAR.bat"),
        ("\"Falta construir a interface\"", "Rode o INSTALAR.bat"),
        ("\"A chave de API não foi aceita\"", "Copie a chave inteira, sem espaços"),
        ("\"Você atingiu o limite de uso\"", "É o limite da sua conta no provedor"),
        ("O editor não abre no navegador", "Feche tudo e clique no atalho de novo"),
        ("Exportação muito lenta", "Normal sem placa de vídeo dedicada"),
    ]
    f.espaco(len(itens) * 13 + 10 * mm)
    col = L / 2 + 6 * mm
    for esq, dir_ in itens:
        f.c.setFont(TEXTO, 9)
        f.c.setFillColor(TINTA)
        f.c.drawString(MARGEM, f.y, esq)
        f.c.setFillColor(SUAVE)
        f.c.drawString(col, f.y, dir_)
        f.y -= 13
    f.pular(3 * mm)
    paragrafo(f, "O relatório da instalação fica em _instalacao\\instalacao.log, "
                 "dentro da pasta do editor. Mande esse arquivo junto se "
                 "precisar de suporte — ele diz exatamente onde parou.",
              tam=8.5, cor=SUAVE)

    secao(f, "Bom saber")

    for t in [
        "Nada é instalado no Windows. Tudo fica dentro da pasta do editor. "
        "Para desinstalar, rode DESINSTALAR.bat ou apague a pasta.",
        "O vídeo original nunca é alterado. O editor sempre escreve uma "
        "cópia nova em renders/.",
        "Internet só é necessária na instalação e para usar a IA. Cortar, "
        "legendar e exportar funcionam offline.",
        "Requisitos: Windows 10 ou 11 de 64 bits, 8 GB de memória e cerca "
        "de 2,5 GB livres em disco.",
    ]:
        paragrafo(f, "•  " + t, tam=9)
        f.pular(1.5 * mm)

    if suporte:
        f.pular(4 * mm)
        caixa(f, "Suporte", [suporte], fundo=colors.HexColor("#F4F4F7"),
              borda=LINHA, cor_titulo=TINTA)

    f.fim()
    c.save()
    return saida


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--link", default="(cole aqui o link de download)",
                    help="endereco de onde o cliente baixa o .zip")
    ap.add_argument("--suporte", default="",
                    help="e-mail ou WhatsApp para o cliente falar com voce")
    ap.add_argument("--out", type=Path,
                    default=RAIZ / "_pacote" / "VOX-Videos-como-instalar.pdf")
    a = ap.parse_args()

    a.out.parent.mkdir(parents=True, exist_ok=True)
    p = gerar(a.out, a.link, a.suporte)
    print("PDF gerado: %s  (%.0f KB)" % (p, p.stat().st_size / 1024))
    if a.link.startswith("("):
        print()
        print("AVISO: o PDF saiu com o link de exemplo. Gere de novo com:")
        print('  python guia_cliente.py --link "https://..." '
              '--suporte "seu@email.com"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
