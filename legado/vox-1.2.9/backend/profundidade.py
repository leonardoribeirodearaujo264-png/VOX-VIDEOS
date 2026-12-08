"""Profundidade das camadas: o que fica na frente, atras da pessoa ou no fundo.

Toda camada (icone/imagem em `elementos[]`, 3D em `elementos3d[]`, motion em
`motion[]`) tem um campo `profundidade`:

  frente   por cima de tudo (padrao; e o que sempre existiu)
  atras    atras da pessoa: a cabeca e os ombros cobrem parte do titulo
  fundo    atras da pessoa E abaixo do cenario trocado -- na pratica igual a
           `atras` enquanto nao ha cenario; com cenario, so aparece onde o
           cenario deixa (cenario com alfa ou `contain` com sobra)

Ordem de composicao no render (grafo.montar, ligado pelo integrador):

  fundo (cor | cenario | desfoque) -> camadas "fundo" -> cenas do trecho
    -> camadas "atras" -> sombra -> pessoa recortada (alphamerge)
      -> camadas "frente" -> legenda -> @

Qualquer camada atras exige o RECORTE da pessoa (matte.gerar), mesmo sem
fundo trocado -- e `precisa_recorte()` que diz isso ao app.py.

Este modulo tambem concentra o DESENHO de cada tipo de camada no
filtergraph (`filtros_elemento`, `filtros_motion`, `filtros_3d`), extraido
de grafo.montar para servir as tres profundidades com o mesmo codigo: a
unica diferenca entre uma manchete na frente e atras e o rotulo de entrada
sobre o qual ela e composta. Preview (frontend/src/profundidade.js) e render
separam pelo mesmo criterio.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))

import animacao  # noqa: E402
import grafo  # noqa: E402

PROFUNDIDADES = ("frente", "atras", "fundo")
PADRAO = "frente"
# Tipos de camada e a lista do projeto onde cada um vive.
LISTAS = (("elemento", "elementos"), ("3d", "elementos3d"), ("motion", "motion"))


def profundidade_de(item: dict | None) -> str:
    """A profundidade de um item; valor ausente ou desconhecido e `frente`,
    para projeto antigo continuar saindo igual."""
    p = (item or {}).get("profundidade")
    return p if p in PROFUNDIDADES else PADRAO


def separar(q: dict) -> dict:
    """{"frente": [(tipo, item), ...], "atras": [...], "fundo": [...]}.

    Dentro de cada profundidade a ordem e a do projeto: elementos, depois
    3D, depois motion -- a mesma ordem em que grafo.montar sempre compos a
    frente, para nada mudar de lugar em projeto antigo.
    """
    out = {p: [] for p in PROFUNDIDADES}
    for tipo, lista in LISTAS:
        for item in (q.get(lista) or []):
            if isinstance(item, dict):
                out[profundidade_de(item)].append((tipo, item))
    return out


def camadas_atras(q: dict) -> list:
    """As camadas que ficam atras da pessoa, de baixo para cima: primeiro
    `fundo`, depois `atras`."""
    s = separar(q)
    return s["fundo"] + s["atras"]


def precisa_recorte(q: dict) -> bool:
    """Ha algo que so se compoe com a pessoa recortada?

    Fundo trocado (qualquer modo que nao `nenhum`), cena `atras` com arquivo
    ou qualquer camada com profundidade `atras`/`fundo`. B-roll (`cobrir`)
    nao conta: ele tapa a tela e nao precisa de alfa.
    """
    fundo = q.get("fundo") or {}
    if (fundo.get("modo") or "nenhum") != "nenhum":
        return True
    for c in (q.get("cenas") or []):
        if c.get("arquivo") and c.get("modo", "atras") != "cobrir":
            return True
    return bool(camadas_atras(q))


# ------------------------------------------------------------ desenho -------
def _rotacao(rot: float) -> list[str]:
    if abs(rot) <= 0.01:
        return []
    r = rot * 3.14159265 / 180.0
    # fillcolor none mantem o fundo transparente; ow/oh crescem para o
    # canto girado nao ser cortado
    return ["rotate=a=%.5f:c=none:ow='rotw(%.5f)':oh='roth(%.5f)'" % (r, r, r)]


def _janela(item: dict, quem: str, rotulo: str, blocos, dur_fonte: float):
    """[t0,t1] da fonte -> janela na saida, com as mesmas mensagens de erro
    que grafo.montar sempre deu (nenhum erro escondido)."""
    t0, t1 = float(item.get("t0", 0)), float(item.get("t1", 0))
    if t1 <= t0:
        raise RuntimeError(
            "o %s \"%s\" entra em %.2fs e sai em %.2fs: nao ha tempo nenhum "
            "para ele aparecer. Ajuste \"Entra em\" e \"Sai em\"." % (rotulo, quem, t0, t1))
    janela = grafo._janela_na_saida(t0, t1, blocos, dur_fonte)
    if janela is None:
        raise RuntimeError(
            "o %s \"%s\" esta inteiro dentro de um trecho que o corte remove, "
            "entao nao sobra nenhum quadro para mostra-lo. Mova-o para um "
            "trecho que fica, ou desligue a remocao de silencios." % (rotulo, quem))
    return janela


def filtros_elemento(el: dict, n: int, i_el: int, janela: tuple, larg: int, alt: int,
                     rotulo_in: str, rotulo_out: str, prefixo: str = "") -> list[str]:
    """Icone/imagem (PNG em `-loop 1`, indice `i_el`) sobre `rotulo_in`.

    Mesma cadeia que grafo.montar sempre usou: format=rgba -> (scale da
    imagem) -> rotate -> alfa por quadro (grafo.cadeia_alfa) -> scale por
    quadro -> setpts -> overlay com deslize e shortest=1.
    """
    t0, t1 = janela
    tipo_cam = "imagem" if el.get("arquivo") else "icone"
    anim = animacao.normalizar(el, tipo_cam)
    cx, cy = float(el.get("x", 0.5)), float(el.get("y", 0.3))
    ex = animacao.expressoes(anim, t0, t1, larg, alt, cx, cy)
    op = max(0.0, min(1.0, float(el.get("opacidade", 1.0))))
    r = "%sel%d" % (prefixo, n)
    cad = ["[%d:v]format=rgba" % i_el]
    if el.get("arquivo"):
        # imagem de midia/: cabe em `escala` da largura da tela
        cad.append("scale=%d:-1" % max(16, int(round(
            max(0.05, min(1.0, float(el.get("escala", 0.8)))) * larg))))
    cad += _rotacao(float(el.get("rot") or 0))
    partes = [",".join(cad) + "[%s_p]" % r]
    # alfa por quadro ANTES do scale por quadro (ver animacao.expressoes)
    # saida "_f": a cadeia_alfa ja usa "<r>_a" para o ramo do alfa do split
    partes += grafo.cadeia_alfa("%s_p" % r, "%.3f*(%s)" % (op, ex["alpha_geq"]), "%s_f" % r, r)
    partes.append("[%s_f]%s[%s]" % (r, ",".join(ex["pre"] + ["setpts=PTS-STARTPTS+%.3f/TB" % t0]), r))
    # eof_action=pass: o PNG entra com -loop 1 mas limitado por `-t` (ver
    # `duracao_entrada`); quando ele acaba o video de baixo segue sem ele.
    # Antes era shortest=1 com PNG infinito, e cada camada rodava a edicao
    # inteira no geq do alfa (medido: 15 camadas = 93% dos 290 s do final).
    partes.append("[%s][%s]overlay=x='%s':y='%s':eof_action=pass:enable='between(t,%.3f,%.3f)'[%s]"
                  % (rotulo_in, r, ex["x"], ex["y"], t0, t1, rotulo_out))
    return partes


def duracao_entrada(janela: tuple) -> float:
    """Quanto o PNG do elemento precisa durar: a janela na saida mais uma folga
    de alguns quadros (o setpts empurra a entrada para t0, entao o tempo do
    proprio PNG vai de 0 a t1 - t0)."""
    t0, t1 = janela
    return max(0.1, t1 - t0) + 0.1


def filtros_motion(mo: dict, n: int, i_mo: int, janela: tuple, larg: int, alt: int,
                   rotulo_in: str, rotulo_out: str, prefixo: str = "") -> list[str]:
    """WebM com alfa do Remotion (indice `i_mo`, decodificado com
    `-c:v libvpx-vp9`) sobre `rotulo_in`. O WebM e do tamanho da tela com o
    conteudo centrado em props.x/y: mover = deslocar o quadro inteiro."""
    s0, s1 = janela
    props = mo.get("props") or {}
    # O WebM e o que esta GRAVADO (props); x/y/escala do item sao o que a
    # pessoa quer. Enquanto a fila re-renderiza, a diferenca e aplicada aqui
    # -- deslocar E escalar em torno do ponto renderizado, a MESMA conta do
    # Preview (CSS). Sem a escala, o quadro de conferencia e a exportacao
    # mostravam o card no tamanho antigo durante os 47-213 s do render
    # (teste de uso real de 12/10/2026: "aumenta o card" saia igual).
    px, py = float(props.get("x", 0.5)), float(props.get("y", 0.3))
    pe = float(props.get("escala") or 1.0) or 1.0
    k = max(0.05, float(mo.get("escala") or pe) / pe)
    if abs(k - 1.0) < 1e-3:
        k = 1.0
    lk, ak = max(2, int(round(larg * k / 2)) * 2), max(2, int(round(alt * k / 2)) * 2)
    dx = float(mo.get("x", px)) * larg - px * lk
    dy = float(mo.get("y", py)) * alt - py * ak
    op = max(0.0, min(1.0, float(mo.get("opacidade", 1.0))))
    anim = animacao.normalizar(mo, "motion")
    r = "%smo%d" % (prefixo, n)
    cad = ["[%d:v]format=rgba" % i_mo, "scale=%d:%d" % (lk, ak)]
    partes = []
    animado = anim["entrada"]["tipo"] != "nenhuma" or anim["saida"]["tipo"] != "nenhuma"
    if animado or op < 1.0:
        ex = animacao.expressoes(anim, s0, s1, larg, alt, 0.5, 0.5)
        partes.append(",".join(cad) + "[%s_p]" % r)
        expr = "%.3f*(%s)" % (op, ex["alpha_geq"]) if animado else "%.3f" % op
        partes += grafo.cadeia_alfa("%s_p" % r, expr, "%s_f" % r, r)
        resto = (ex["pre"] if animado else []) + ["setpts=PTS-STARTPTS+%.3f/TB" % s0]
        partes.append("[%s_f]%s[%s]" % (r, ",".join(resto), r))
        if animado:
            # ex["x"] e "centro - w/2 + deslize"; com w = largura da tela isso
            # da 0 + deslize. Soma-se o deslocamento da posicao livre.
            xo, yo = "(%s)+%.3f" % (ex["x"], dx), "(%s)+%.3f" % (ex["y"], dy)
        else:
            xo, yo = "%.3f" % dx, "%.3f" % dy
    else:
        cad.append("setpts=PTS-STARTPTS+%.3f/TB" % s0)
        partes.append(",".join(cad) + "[%s]" % r)
        xo, yo = "%.3f" % dx, "%.3f" % dy
    partes.append("[%s][%s]overlay=x='%s':y='%s':enable='between(t,%.3f,%.3f)'[%s]"
                  % (rotulo_in, r, xo, yo, s0, s1, rotulo_out))
    return partes


def filtros_3d(el: dict, d3: dict, n: int, i_e: int, i_p: int, i_s: int, janela: tuple,
               larg: int, alt: int, rotulo_in: str, rotulo_out: str,
               fontsdir_escapado: str, prefixo: str = "") -> list[str]:
    """Os tres clipes do 3D (entrada, parado, saida) sobre `rotulo_in`:
    e tres_d.filtros, com os rotulos internos prefixados para a mesma
    camada poder existir em duas profundidades sem colidir."""
    from agente import tres_d
    partes = tres_d.filtros(el, d3, janela, larg, alt, i_e, i_p, i_s, rotulo_in,
                            rotulo_out, n, fontsdir_escapado)
    if prefixo:
        partes = [p.replace("[e3d%d" % n, "[%se3d%d" % (prefixo, n)) for p in partes]
    return partes


def compor_camadas(q: dict, camadas: list, rotulo_in: str, rotulo_out: str, idx: int,
                   blocos, larg: int, alt: int, fps, pngs_elementos: dict | None,
                   caminhos_motion: dict | None, prefixo: str,
                   fontsdir_escapado: str | None = None):
    """Compoe `camadas` (lista de (tipo, item), como `separar` devolve) na
    ordem dada, de `rotulo_in` ate `rotulo_out`.

    Devolve (entradas_extra, partes, idx_seguinte). `entradas_extra` sao as
    listas `-i` a acrescentar ao comando NA MESMA ORDEM, comecando no indice
    `idx`; `partes` sao os trechos do filter_complex (um por filtro, para o
    chamador juntar com ";"). Lista vazia: um `null` liga os dois rotulos.

    Mesmas regras de grafo.montar: elemento sem PNG e erro (nao sumico
    calado); motion sem arquivo e PULADO (quem avisa e a exportacao);
    item inteiro dentro de um trecho cortado e erro com o que fazer.
    """
    v = q.get("video") or {}
    dur_fonte = float(v.get("duracao") or 0)
    entradas: list[list[str]] = []
    partes: list[str] = []
    corrente = rotulo_in
    cont = {"elemento": 0, "3d": 0, "motion": 0}
    for tipo, item in camadas:
        n = cont[tipo]
        cont[tipo] += 1
        quem = grafo._quem(item, n, tipo)
        if tipo == "elemento":
            png = (pngs_elementos or {}).get(item.get("id"))
            if png is None:
                raise RuntimeError(
                    "o elemento \"%s\" nao tem desenho para compor. Ele precisa "
                    "de um `icone` do catalogo (/api/elementos); remova-o e "
                    "escolha de novo na aba Elementos." % quem)
            janela = _janela(item, quem, "elemento", blocos, dur_fonte)
            # -loop 1 e obrigatorio: um PNG sem loop entrega UM quadro em t=0
            entradas.append(["-loop", "1", "-framerate", str(fps), "-t", "%.3f" % duracao_entrada(janela), "-i", str(png)])
            saida = "%scomel%d" % (prefixo, n)
            partes += filtros_elemento(item, n, idx, janela, larg, alt, corrente, saida, prefixo)
            idx += 1
        elif tipo == "motion":
            cam = (caminhos_motion or {}).get(item.get("id"))
            if cam is None:
                continue
            janela = _janela(item, quem, "motion", blocos, dur_fonte)
            entradas.append(["-c:v", "libvpx-vp9", "-i", str(cam)])
            saida = "%scommo%d" % (prefixo, n)
            partes += filtros_motion(item, n, idx, janela, larg, alt, corrente, saida, prefixo)
            idx += 1
        elif tipo == "3d":
            from agente import tres_d
            try:
                d3 = tres_d.ler(str(item.get("elemento") or ""))
            except ValueError as e:
                raise RuntimeError("o elemento 3D \"%s\": %s" % (quem, e))
            janela = _janela(item, quem, "elemento 3D", blocos, dur_fonte)
            entradas += tres_d.entradas_ffmpeg(d3, tres_d.voltas_do_parado(d3, janela))
            saida = "%scom3d%d" % (prefixo, n)
            partes += filtros_3d(item, d3, n, idx, idx + 1, idx + 2, janela, larg, alt,
                                 corrente, saida,
                                 fontsdir_escapado or grafo.escapar_caminho(tres_d.FONTE_TEXTO),
                                 prefixo)
            idx += 3
        else:
            continue
        corrente = saida
    # Um `null` liga a ultima camada ao rotulo pedido. Custa nada e mantem o
    # rotulo de cada camada ([comel0], [commo0], [com3d0]...) no grafo: e por
    # ele que os testes e o diagnostico (ARQUITETURA) encontram cada overlay.
    partes.append("[%s]null[%s]" % (corrente, rotulo_out))
    return entradas, partes, idx
