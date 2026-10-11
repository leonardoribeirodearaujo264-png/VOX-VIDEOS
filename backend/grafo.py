"""Montagem do filter_complex do FFmpeg para a exportacao.

Dois caminhos, de proposito:

  simples      sem troca de fundo e sem cena. E o pipeline que ja existia:
               tonemap -> enquadramento -> zoom -> legenda -> marca. Nao paga
               nada pelo recorte.

  composicao   com fundo ou cena. Entra o alfa gerado pelo RVM e a ordem vira
               fundo -> cena -> sombra -> pessoa -> legenda -> marca.

Legenda e marca ficam SEMPRE por ultimo: sao elementos de tela, nao fazem
parte do mundo atras da pessoa.

E o `setparams` fica no fim de tudo, sempre -- o overlay descarta as
propriedades de cor definidas antes dele e o player acaba convertendo duas
vezes, lavando a imagem.
"""

from __future__ import annotations

from pathlib import Path

import composicao as C
import layout as L
import motor as MT
import animacao  # noqa: E402
import tempo as T

TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
           "tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:p=bt709:r=tv,format=yuv420p")
SETPARAMS = ("setparams=color_primaries=bt709:color_trc=bt709:"
             "colorspace=bt709:range=tv")


def _enquadrar(larg: int, alt: int, escala: float = 1.0) -> str:
    """Cobre o canvas e corta o excedente (equivale ao `fit: cover`)."""
    return ("scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d"
            % (int(larg * escala), int(alt * escala), larg, alt))


def _encaixar(larg: int, alt: int) -> str:
    """Cabe inteiro no canvas e preenche a sobra (equivale ao `fit: contain`).

    Serve para gravacao vertical indo para o YouTube: com `cover`, um video
    9:16 dentro de 16:9 e ampliado ate a largura e perde cabeca e tronco --
    sobra a faixa do meio. Com `contain` a pessoa aparece inteira e as
    laterais ficam para o fundo desfocado cobrir.

    O preenchimento e PRETO de proposito: no video da pessoa ele some sob o
    fundo, porque o alfa daquela area e zero; na mascara, preto E alfa zero.
    Um unico filtro serve para os dois.
    """
    return ("scale=%d:%d:force_original_aspect_ratio=decrease,"
            "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black"
            % (larg, alt, larg, alt))


def _como_enquadrar(v: dict, larg: int, alt: int, compondo: bool) -> str:
    """Escolhe entre cobrir e encaixar.

    So faz sentido encaixar quando HA fundo para preencher a sobra. Sem
    composicao, encaixar deixaria tarjas pretas -- pior que cortar.
    """
    sw, sh = int(v.get("largura") or 0), int(v.get("altura") or 0)
    # A decisao mora em layout.modo_do_quadro(), que o preview tambem
    # chama -- com teste de paridade em testes/test_layout.py.
    modo = L.modo_do_quadro(sw, sh, larg, alt, compondo)
    return _encaixar(larg, alt) if modo == "contain" else _enquadrar(larg, alt)


def _colocar(origem: str, larg: int, alt: int, escala: float, px: float,
             py: float, fps, saida: str, extra: str = "",
             encaixe: str = L.PADRAO_ANTIGO) -> list[str]:
    """Escala a midia e a posiciona sobre um canvas larg x alt.

    Usa overlay em vez de pad+crop porque o overlay aceita deslocamento
    NEGATIVO e recorta sozinho o que sai da tela -- com pad+crop seria preciso
    calcular bordas a mao e o caso de pos_x negativo quebrava.

    O calculo do retangulo e o layout.encaixar(), o mesmo que o preview
    usa -- com casos de paridade em testes/test_layout.py. A midia e medida em tempo de execucao pelo proprio ffmpeg
    (iw/ih), entao vale para qualquer resolucao de cenario.
    """
    # A razão é a MESMA de layout.razao(), escrita como expressão do ffmpeg
    # porque iw/ih só existem em tempo de execução: `max` é cover, `min` é
    # contain. O teste de paridade em testes/test_layout.py garante que os
    # dois concordam para as dimensões conhecidas.
    if encaixe == "livre":
        exp_r = "%.5f" % (escala or 1.0)
    else:
        op = "min" if encaixe == "contain" else "max"
        exp_r = ("%s(%d/iw\\,%d/ih)*%.5f" % (op, larg, alt, escala or 1.0))
    exp_w = "iw*%s" % exp_r
    exp_h = "ih*%s" % exp_r
    x = "(%d-w)/2+%.5f*%d" % (larg, px, larg)
    y = "(%d-h)/2+%.5f*%d" % (alt, py, alt)
    return [
        "color=c=black:s=%dx%d:r=%s[%s_cv]" % (larg, alt, fps, saida),
        # format=rgba antes do overlay: sem isto um PNG com transparencia
        # entra como caixa opaca -- o alfa e descartado na conversao.
        "[%s]scale=w='%s':h='%s'%s,format=rgba[%s_m]"
        % (origem, exp_w, exp_h, extra, saida),
        "[%s_cv][%s_m]overlay=x='%s':y='%s'[%s]" % (saida, saida, x, y, saida),
    ]


def cadeia_alfa(entrada: str, expr: str, saida: str, n: str) -> list[str]:
    """Multiplica o alfa de [entrada] por `expr` (expressao geq, tempo em T)
    quadro a quadro e entrega em [saida].

    Faz isso num plano so: separa o alfa (alphaextract, cinza), aplica a
    curva com geq=lum e junta de volta (alphamerge). Antes era um geq em
    r, g, b e a -- quatro expressoes por pixel por quadro -- e na marca,
    que e um PNG do tamanho da tela, isso custava 80% do render (medido:
    6 s de video em 151 s; sem o geq da marca, 32 s).
    """
    return [
        "[%s]split[%s_c][%s_a]" % (entrada, n, n),
        "[%s_a]alphaextract,geq=lum='p(X,Y)*(%s)'[%s_m]" % (n, expr, n),
        "[%s_c][%s_m]alphamerge[%s]" % (n, n, saida),
    ]


def caixa_opaca(png: Path, margem: int = 2):
    """Caixa (x, y, w, h) da parte nao transparente de um PNG, com uma
    margem; None se nao der para ler (ai o chamador usa o quadro inteiro)."""
    try:
        from PIL import Image
        with Image.open(png) as im:
            if im.mode != "RGBA":
                return None
            bb = im.getchannel("A").getbbox()
            if not bb:
                return None
            x0 = max(0, bb[0] - margem); y0 = max(0, bb[1] - margem)
            x1 = min(im.width, bb[2] + margem); y1 = min(im.height, bb[3] + margem)
            return (x0, y0, x1 - x0, y1 - y0)
    except Exception:
        return None


def _janela_na_saida(t0: float, t1: float, blocos, duracao: float):
    """[t0,t1] da FONTE -> [s0,s1] da SAIDA. None se nada daquele trecho sobra.

    POR QUE ISTO EXISTE. O `select` corta o video e o `setpts` renumera os
    quadros: a partir dai o filtergraph vive no tempo da SAIDA. Mas elemento
    e cena sao guardados no tempo da FONTE -- e o que o usuario ve na
    timeline e no preview. Jogar t0/t1 crus num `enable=between(t,...)`
    depois do corte compara duas reguas diferentes.

    Medido em 09/10/2026, video de 23,23s com remocao de silencio ligada
    (saida de 15,66s): um icone pedido em 2,0-4,0s saiu em 2,25-3,75 em vez
    de 0,69-2,69, e um pedido em 17,5-19,5s NAO SAIU -- 17,5 e depois do fim
    do arquivo de 15,66s. Era o "escolhi o elemento e ele nao entra no
    video": o terco final da timeline inteiro era zona morta.

    Quando o trecho pedido atravessa um silencio removido, as duas pontas
    que sobram ficam COLADAS na saida -- por isso a janela de saida e uma so,
    do primeiro ao ultimo instante sobrevivente, e nao uma lista.
    """
    if not blocos:
        return (float(t0), float(t1))
    ini = fim = None
    acc = 0.0
    for a, b in T.trechos(blocos, duracao):
        a2, b2 = max(a, float(t0)), min(b, float(t1))
        if b2 - a2 > T.EPS:
            if ini is None:
                ini = acc + (a2 - a)
            fim = acc + (b2 - a)
        acc += b - a
    if ini is None or fim is None or fim - ini <= T.EPS:
        return None
    return (round(ini, 6), round(fim, 6))


def _quem(item: dict, n: int, rotulo: str) -> str:
    """Nome do item na mensagem de erro, como o usuario o enxerga."""
    return str(item.get("icone") or item.get("arquivo") or item.get("id")
               or "%s %d" % (rotulo, n + 1))


def escapar_caminho(p) -> str:
    """Caminho como uma opcao de filtro do ffmpeg aceita no Windows.

    A barra invertida escapa dentro do filtergraph ("C:" seguido de barra
    invertida e "x" chegaria como "C:x") e o
    dois-pontos separa opcoes -- entao barra normal e UMA barra invertida
    antes do dois-pontos do drive. Com duas, o ffmpeg le a barra escapada e
    o dois-pontos volta a separar. Espelha motor.ass_para_ffmpeg.
    """
    # Entre aspas simples: medido com o ffmpeg 8.0 -- sem aspas, o valor
    # absoluto da erro "No option name near" mesmo com o dois-pontos
    # escapado; com aspas, renderiza.
    return "'" + str(p).replace("\\", "/").replace(":", r"\:") + "'"


def montar(q: dict, ass: Path | None, marca: Path | None,
           blocos: list | None, larg: int, alt: int,
           matte: Path | None, caminho_fundo: Path | None,
           caminhos_cena: dict, ganho_cm: list | None,
           fontsdir: Path | None = None,
           pngs_elementos: dict | None = None,
           caminhos_motion: dict | None = None):
    """Devolve (entradas_extra, filter_complex_video, esta_compondo)."""
    v = q["video"]
    auto = q.get("auto") or {}
    fps = v.get("fps") or 30
    dur_fonte = float(v.get("duracao") or 0)
    fundo = {**C.FUNDO_PADRAO, **(q.get("fundo") or {})}

    # Cena sem arquivo e cena que o usuario acabou de criar e ainda nao
    # escolheu o video -- a propria interface diz "escolha o arquivo na aba
    # Fundo". Essa passa batido de proposito. Cena COM arquivo que nao esta
    # em `caminhos_cena` e outra coisa: o arquivo sumiu do disco, e isso o
    # usuario precisa saber em vez de receber um video sem a cena.
    todas_cenas = []
    for n, c in enumerate(q.get("cenas") or []):
        if not c.get("id"):
            c["id"] = "cena%d" % n
        if not c.get("arquivo"):
            continue
        if c["id"] not in caminhos_cena:
            raise RuntimeError(
                "a cena \"%s\" aponta para um arquivo que nao esta mais na "
                "pasta do projeto. Escolha o arquivo de novo na aba Fundo, "
                "ou remova a cena." % _quem(c, n, "cena"))
        todas_cenas.append(c)
    # "atras" entra no fundo, com a pessoa recortada na frente;
    # "cobrir" tapa a tela inteira, como um corte de B-roll -- por isso uma
    # vai antes da pessoa e a outra depois.
    cenas = [c for c in todas_cenas if c.get("modo", "atras") != "cobrir"]
    cenas_cobrir = [c for c in todas_cenas if c.get("modo") == "cobrir"]
    compondo = matte is not None and (fundo["modo"] != "nenhum" or bool(cenas))

    entradas: list[list[str]] = []
    idx = 1  # 0 e sempre o video de origem
    partes: list[str] = []

    sel = None
    if blocos:
        # Em QUADRO, nao em tempo: `between(t,...)` compara float com PTS e o
        # quadro da borda entra ou sai conforme o arredondamento. Ver
        # tempo.select_por_quadro() -- o erro medido foi de 3 quadros.
        sel = T.select_por_quadro(blocos, v.get("duracao") or 0, fps)

    # ---------- pessoa: corte, tonemap, enquadramento, zoom ----------
    base = []
    if sel:
        base.append("select='%s',setpts=N/FRAME_RATE/TB" % sel)
    if v.get("hdr"):
        base.append(TONEMAP)
    enq = _como_enquadrar(v, larg, alt, compondo)
    base.append(enq)

    # O zoom e guardado a parte porque a MASCARA do recorte tem de receber
    # exatamente o mesmo movimento. Se so a pessoa aproximar, o alfa fica no
    # lugar antigo e o recorte desliza para fora do corpo conforme o zoom
    # avanca -- um erro que cresce ao longo do video, dificil de notar no
    # primeiro quadro e obvio no ultimo.
    zoom = ""
    # A expressao vem de motor.py: e a MESMA que o caminho simples usa. Zoom
    # global e zoom por trecho sairiam diferentes nos dois pipelines se cada
    # um montasse a sua, e a diferenca so apareceria em projeto com fundo
    # trocado -- justo o caso mais dificil de notar.
    zoom = MT.filtro_zoompan(q, blocos, larg, alt, fps)
    if zoom:
        # zoompan e nao crop: crop so aceita x/y variaveis no tempo, nao w/h
        base.append(zoom)
    # trecho em preto e branco (referencia 4): so a pessoa/video dessatura;
    # legenda, @ e elementos continuam em cor por cima
    pb = MT.filtro_pb(q, blocos)
    if pb:
        base.append(pb)
    partes.append("[0:v]" + ",".join(base) + "[pessoa0]")

    if not compondo:
        corrente = "pessoa0"
    else:
        # ---------- alfa do recorte ----------
        entradas.append(["-i", str(matte)])
        i_matte = idx; idx += 1
        a = ["[%d:v]" % i_matte]
        if sel:
            a.append("select='%s',setpts=N/FRAME_RATE/TB," % sel)
        # A mascara nasce em 320x320 (entrada fixa do modelo), ou seja, uma
        # versao ACHATADA do quadro original. Esticar direto para larg x alt
        # so acerta quando o canvas tem a mesma proporcao da gravacao -- em
        # 16:9 com video vertical o recorte saia deslocado do corpo, com uma
        # borda cortando o queixo. Desfazemos o achatamento voltando as
        # dimensoes da origem e so entao aplicamos o MESMO enquadramento da
        # pessoa. Os dois passam a andar juntos em qualquer formato.
        sw = int(v.get("largura") or larg)
        sh = int(v.get("altura") or alt)
        a.append("scale=%d:%d,%s%s,format=gray,split=2[alfa_p][alfa_s]"
                 % (sw, sh, enq, ("," + zoom) if zoom else ""))
        partes.append("".join(a))

        # ---------- fundo ----------
        if fundo["modo"] == "cor":
            rgb = C.hex_para_rgb(fundo["cor"])
            partes.append("color=c=0x%02X%02X%02X:s=%dx%d:r=%s[bg0]"
                          % (rgb[0], rgb[1], rgb[2], larg, alt, fps))
        elif fundo["modo"] == "desfoque":
            sigma = max(1.0, float(fundo["desfoque_real"]) * larg / 1080.0 / 2.2)
            d = ["[0:v]"]
            if sel:
                d.append("select='%s',setpts=N/FRAME_RATE/TB," % sel)
            if v.get("hdr"):
                d.append(TONEMAP + ",")
            d.append(_enquadrar(larg, alt, 1.12))
            d.append(",gblur=sigma=%.1f[bg0]" % sigma)
            partes.append("".join(d))
        elif caminho_fundo is not None:
            if fundo["modo"] == "video":
                entradas.append(["-stream_loop", "-1", "-i", str(caminho_fundo)])
            else:
                entradas.append(["-loop", "1", "-i", str(caminho_fundo)])
            i_bg = idx; idx += 1
            extra = (",gblur=sigma=%.1f"
                     % max(0.5, float(fundo["profundidade"]) * larg / 1080.0 / 2.2)
                     ) if fundo["profundidade"] else ""
            partes += _colocar("%d:v" % i_bg, larg, alt, float(fundo["escala"]),
                               float(fundo["pos_x"]), float(fundo["pos_y"]),
                               fps, "bg0", extra,
                               L.modo_de(fundo, fundo.get("modo", "imagem")))
        else:
            partes.append("color=c=black:s=%dx%d:r=%s[bg0]" % (larg, alt, fps))

        atual_bg = "bg0"

        # ---------- cenas do trecho ----------
        for n, c in enumerate(cenas):
            cam = caminhos_cena[c["id"]]
            if c.get("tipo", "video") == "video":
                entradas.append(["-stream_loop", "-1", "-i", str(cam)])
            else:
                entradas.append(["-loop", "1", "-i", str(cam)])
            i_c = idx; idx += 1
            d = max(0.05, float(c.get("transicao", 0.4)))
            janela = _janela_na_saida(c["t0"], c["t1"], blocos, dur_fonte)
            if janela is None:
                raise RuntimeError(
                    "a cena \"%s\" esta inteira dentro de um trecho que o "
                    "corte remove, entao nao sobra nenhum quadro para "
                    "mostra-la. Mova a cena para um trecho que fica, ou "
                    "desligue a remocao de silencios."
                    % _quem(c, n, "cena"))
            t0, t1 = janela
            ini, fim = max(0.0, t0 - d), t1 + d
            partes += _colocar("%d:v" % i_c, larg, alt,
                               float(c.get("escala", 1)), float(c.get("pos_x", 0)),
                               float(c.get("pos_y", 0)), fps, "cena%d_p" % n,
                               "", L.modo_de(c, "cena"))
            partes.append(
                "[cena%d_p]format=yuva420p,"
                "fade=t=in:st=0:d=%.2f:alpha=1,"
                "fade=t=out:st=%.2f:d=%.2f:alpha=1,"
                "setpts=PTS-STARTPTS+%.3f/TB[cena%d]"
                % (n, d, max(0.0, (fim - ini) - d), d, ini, n))
            partes.append(
                "[%s][cena%d]overlay=0:0:enable='between(t,%.3f,%.3f)'[bgc%d]"
                % (atual_bg, n, ini, fim, n))
            atual_bg = "bgc%d" % n

        # ---------- sombra: o proprio alfa, borrado e deslocado ----------
        if float(fundo["sombra"]) > 0:
            sig = max(2.0, 26.0 * larg / 1080.0 / 2.2)
            dx, dy = int(-0.012 * larg), int(0.016 * alt)
            partes.append("[alfa_s]gblur=sigma=%.1f,lutyuv=y='val*%.3f'[sombra_a]"
                          % (sig, min(1.0, float(fundo["sombra"]) * 0.8)))
            partes.append("color=c=black:s=%dx%d:r=%s[preto]" % (larg, alt, fps))
            partes.append("[preto][sombra_a]alphamerge[sombra]")
            partes.append("[%s][sombra]overlay=%d:%d[bgs]" % (atual_bg, dx, dy))
            atual_bg = "bgs"
        else:
            partes.append("[alfa_s]nullsink")

        # ---------- pessoa: color match + alfa ----------
        p = ["[pessoa0]"]
        if ganho_cm:
            p.append("colorchannelmixer=rr=%.4f:gg=%.4f:bb=%.4f,"
                     % (ganho_cm[0], ganho_cm[1], ganho_cm[2]))
        p.append("format=yuva420p[pessoa_c]")
        partes.append("".join(p))
        partes.append("[pessoa_c][alfa_p]alphamerge[pessoa]")
        # shortest=1 e obrigatorio aqui: o fundo vem de `color` (infinito) ou
        # de uma midia com -loop/-stream_loop (tambem infinita). Sem isto o
        # render nunca termina -- quem define o fim e a pessoa, que e finita.
        partes.append("[%s][pessoa]overlay=0:0:shortest=1[comp]" % atual_bg)
        corrente = "comp"

    # ---------- B-roll: cobre a tela no trecho escolhido ----------
    for n, c in enumerate(cenas_cobrir):
        cam = caminhos_cena[c["id"]]
        if c.get("tipo", "video") == "video":
            entradas.append(["-stream_loop", "-1", "-i", str(cam)])
        else:
            entradas.append(["-loop", "1", "-framerate", str(fps), "-i", str(cam)])
        i_c = idx; idx += 1
        d = max(0.05, float(c.get("transicao", 0.4)))
        janela = _janela_na_saida(c["t0"], c["t1"], blocos, dur_fonte)
        if janela is None:
            raise RuntimeError(
                "o video/imagem \"%s\" esta inteiro dentro de um trecho que "
                "o corte remove, entao nao sobra nenhum quadro para mostra-lo. "
                "Mova-o para um trecho que fica, ou desligue a remocao de "
                "silencios." % _quem(c, n, "cena"))
        t0, t1 = janela
        ini, fim = max(0.0, t0 - d), t1 + d
        partes += _colocar("%d:v" % i_c, larg, alt, float(c.get("escala", 1)),
                           float(c.get("pos_x", 0)), float(c.get("pos_y", 0)),
                           fps, "broll%d_p" % n, "", L.modo_de(c, "cena"))
        partes.append(
            "[broll%d_p]format=yuva420p,"
            "fade=t=in:st=0:d=%.2f:alpha=1,"
            "fade=t=out:st=%.2f:d=%.2f:alpha=1,"
            "setpts=PTS-STARTPTS+%.3f/TB[broll%d]"
            % (n, d, max(0.0, (fim - ini) - d), d, ini, n))
        partes.append(
            "[%s][broll%d]overlay=0:0:shortest=1:"
            "enable='between(t,%.3f,%.3f)'[combr%d]"
            % (corrente, n, ini, fim, n))
        corrente = "combr%d" % n

    # ---------- elementos graficos, acima do video e abaixo da legenda ----
    # A legenda e o texto principal: um icone por cima dela atrapalha a
    # leitura. Por isso os elementos entram aqui, antes da cadeia de texto.
    for n, el in enumerate(q.get("elementos") or []):
        quem = _quem(el, n, "elemento")
        png = (pngs_elementos or {}).get(el.get("id"))
        if png is None:
            # Antes: `continue`. O elemento sumia do video sem uma palavra --
            # era metade do "escolhi o elemento e ele nao entra".
            raise RuntimeError(
                "o elemento \"%s\" nao tem desenho para compor. Ele precisa "
                "de um `icone` do catalogo (/api/elementos); remova-o e "
                "escolha de novo na aba Elementos." % quem)
        t0, t1 = float(el.get("t0", 0)), float(el.get("t1", 0))
        if t1 <= t0:
            raise RuntimeError(
                "o elemento \"%s\" entra em %.2fs e sai em %.2fs: nao ha "
                "tempo nenhum para ele aparecer. Ajuste \"Entra em\" e "
                "\"Sai em\" na aba Elementos." % (quem, t0, t1))
        janela = _janela_na_saida(t0, t1, blocos, dur_fonte)
        if janela is None:
            raise RuntimeError(
                "o elemento \"%s\" esta inteiro dentro de um trecho que o "
                "corte remove, entao nao sobra nenhum quadro para mostra-lo. "
                "Mova-o para um trecho que fica, ou desligue a remocao de "
                "silencios." % quem)
        t0, t1 = janela
        # -loop 1 e obrigatorio: um PNG sem loop entrega UM quadro em t=0, e
        # depois do deslocamento no tempo nao sobra nada para o overlay
        # mostrar -- o elemento simplesmente nao aparecia no video.
        entradas.append(["-loop", "1", "-framerate", str(fps), "-i", str(png)])
        i_el = idx; idx += 1
        # Entrada e saida (motor/animacao.py, gemeo do preview): o mesmo
        # estado por quadro que o navegador mostra -- deslize, crescer,
        # revelar, desfoque, flutuacao -- vira expressao de overlay/scale/
        # crop/geq. Antes so havia fade, e "pop"/"subir" eram ignorados.
        tipo_cam = "imagem" if el.get("arquivo") else "icone"
        anim = animacao.normalizar(el, tipo_cam)
        cx_el, cy_el = float(el.get("x", 0.5)), float(el.get("y", 0.3))
        ex = animacao.expressoes(anim, t0, t1, larg, alt, cx_el, cy_el)
        op = max(0.0, min(1.0, float(el.get("opacidade", 1.0))))
        cel = ["[%d:v]format=rgba" % i_el]
        if el.get("arquivo"):
            # imagem de midia/: cabe em `escala` da largura da tela
            cel.append("scale=%d:-1" % max(16, int(round(
                max(0.05, min(1.0, float(el.get("escala", 0.8)))) * larg))))
        rot = float(el.get("rot") or 0)
        if abs(rot) > 0.01:
            # fillcolor none mantem o fundo transparente; ow/oh crescem
            # para o canto girado nao ser cortado
            cel.append("rotate=a=%.5f:c=none:ow='rotw(%.5f)':oh='roth(%.5f)'"
                       % (rot * 3.14159265 / 180.0, rot * 3.14159265 / 180.0, rot * 3.14159265 / 180.0))
        # alfa por quadro ANTES do scale por quadro (ver animacao.expressoes)
        partes.append(",".join(cel) + "[elp%d]" % n)
        partes += cadeia_alfa("elp%d" % n, "%.3f*(%s)" % (op, ex["alpha_geq"]), "ela%d" % n, "el%d" % n)
        cel = ["[ela%d]" % n + ",".join(ex["pre"] + ["setpts=PTS-STARTPTS+%.3f/TB" % t0])]
        partes.append(cel[0] + "[el%d]" % n)
        # shortest=1: a entrada do elemento e infinita por causa do -loop 1,
        # e sem isto o render nao terminava -- quem define o fim e o video.
        partes.append("[%s][el%d]overlay=x='%s':y='%s':shortest=1:"
                      "enable='between(t,%.3f,%.3f)'[comel%d]"
                      % (corrente, n, ex["x"], ex["y"], t0, t1, n))
        corrente = "comel%d" % n

    # ---------- elementos 3D: tres .webm com alfa + texto na face ----------
    # Entrada, parado (em loop) e saida, em sequencia, no tempo da SAIDA. O
    # texto (a data, por exemplo) e desenhado por drawtext SO durante o
    # parado, quando a face esta de frente e a geometria e conhecida (ver
    # agente/tres_d.py e o .json de cada elemento).
    for n, el in enumerate(q.get("elementos3d") or []):
        from agente import tres_d
        quem = el.get("id") or ("3d%d" % n)
        try:
            d3 = tres_d.ler(str(el.get("elemento") or ""))
        except ValueError as e:
            raise RuntimeError("o elemento 3D \"%s\": %s" % (quem, e))
        t0, t1 = float(el.get("t0", 0)), float(el.get("t1", 0))
        if t1 <= t0:
            raise RuntimeError("o elemento 3D \"%s\" entra em %.2fs e sai em %.2fs: "
                               "nao ha tempo para ele aparecer." % (quem, t0, t1))
        janela = _janela_na_saida(t0, t1, blocos, dur_fonte)
        if janela is None:
            raise RuntimeError("o elemento 3D \"%s\" esta inteiro dentro de um trecho "
                               "que o corte remove. Mova-o para um trecho que fica." % quem)
        tres = tres_d.entradas_ffmpeg(d3, tres_d.voltas_do_parado(d3, janela))
        entradas += tres
        i_e, i_p, i_s = idx, idx + 1, idx + 2
        idx += 3
        partes += tres_d.filtros(el, d3, janela, larg, alt, i_e, i_p, i_s, corrente,
                                 "com3d%d" % n, n, escapar_caminho(tres_d.FONTE_TEXTO))
        corrente = "com3d%d" % n

    # ---------- motion graphics (Remotion): WebM com alfa, quadro inteiro ----
    # Cada item e um clipe transparente do tamanho da tela, renderizado pelo
    # Remotion (backend/remotion.py). Entra como o 3D: `-c:v libvpx-vp9` na
    # entrada (o decodificador nativo descarta o alfa), overlay em 0:0 no
    # tempo da SAIDA. Item sem arquivo (render falhou ou Remotion ausente)
    # e PULADO aqui de proposito: quem avisa e a exportacao (app.py), que
    # lista os efeitos que ficaram de fora -- o video sai mesmo assim.
    for n, mo in enumerate(q.get("motion") or []):
        cam = (caminhos_motion or {}).get(mo.get("id"))
        if cam is None:
            continue
        t0, t1 = float(mo.get("t0", 0)), float(mo.get("t1", 0))
        if t1 <= t0:
            raise RuntimeError("o motion \"%s\" entra em %.2fs e sai em %.2fs: nao ha tempo "
                               "para ele aparecer." % (mo.get("id") or n, t0, t1))
        janela = _janela_na_saida(t0, t1, blocos, dur_fonte)
        if janela is None:
            raise RuntimeError("o motion \"%s\" esta inteiro dentro de um trecho que o corte "
                               "remove. Mova-o para um trecho que fica." % (mo.get("id") or n))
        s0, s1 = janela
        entradas.append(["-c:v", "libvpx-vp9", "-i", str(cam)])
        i_mo = idx; idx += 1
        # O WebM e do tamanho da tela com o conteudo centrado em props.x/y.
        # Mover o motion depois do render = deslocar o quadro inteiro pela
        # diferenca (sem re-render, sem contar outro render na licenca).
        props = mo.get("props") or {}
        dx = (float(mo.get("x", props.get("x", 0.5))) - float(props.get("x", 0.5))) * larg
        dy = (float(mo.get("y", props.get("y", 0.3))) - float(props.get("y", 0.3))) * alt
        anim = animacao.normalizar(mo, "motion")
        cad = ["[%d:v]format=rgba" % i_mo, "scale=%d:%d" % (larg, alt)]
        if anim["entrada"]["tipo"] != "nenhuma" or anim["saida"]["tipo"] != "nenhuma":
            ex = animacao.expressoes(anim, s0, s1, larg, alt, 0.5, 0.5)
            cad.append("geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*(%s)'" % ex["alpha_geq"])
            cad += ex["pre"]
            # ex["x"] e "centro - w/2 + deslize"; com w = largura da tela isso
            # da 0 + deslize. Soma-se o deslocamento da posicao livre.
            xo = "(%s)+%.3f" % (ex["x"], dx)
            yo = "(%s)+%.3f" % (ex["y"], dy)
        else:
            xo, yo = "%.3f" % dx, "%.3f" % dy
        cad.append("setpts=PTS-STARTPTS+%.3f/TB" % s0)
        partes.append(",".join(cad) + "[mo%d]" % n)
        partes.append("[%s][mo%d]overlay=x='%s':y='%s':enable='between(t,%.3f,%.3f)'[commo%d]"
                      % (corrente, n, xo, yo, s0, s1, n))
        corrente = "commo%d" % n

    # ---------- legenda e marca, sempre por cima ----------
    # fontsdir: as fontes do editor vivem em _fontes/ e NAO estao instaladas
    # no Windows. Sem apontar o diretorio, o libass cai numa fonte qualquer e
    # o video sai com tipografia diferente da escolhida.
    #
    # O caminho chega ABSOLUTO e e escapado aqui: barra normal e "\:" no
    # dois-pontos do drive, exatamente como motor.ass_para_ffmpeg faz com o
    # .ass. Antes chegava RELATIVO a pasta das legendas para fugir do
    # dois-pontos -- e os.path.relpath nao existe entre discos diferentes:
    # programa no D: e projetos no C: estouravam ValueError no export
    # (execucao #7 do CI da v1.0.5, numa maquina limpa).
    cadeia = ""
    if ass is not None:
        cadeia = "ass=%s" % ass.name
        if fontsdir:
            cadeia += ":fontsdir=%s" % escapar_caminho(fontsdir)
    if marca is not None:
        entradas.append(["-loop", "1", "-framerate", str(fps), "-i", str(marca)])
        i_m = idx; idx += 1
        if cadeia:
            partes.append("[%s]%s[telado]" % (corrente, cadeia))
            corrente = "telado"
        # A marca pode ficar o tempo todo ou so em trechos (tempo da FONTE,
        # convertidos para a saida), e tem entrada/saida como as outras
        # camadas. O PNG e do tamanho da tela com o chip ja posicionado (e
        # girado) pelo watermark.py: a animacao desloca/esmaece o quadro.
        mq = q.get("marca") or {}
        trechos_m = [tr for tr in (mq.get("trechos") or []) if isinstance(tr, (list, tuple)) and len(tr) == 2]
        janelas_m = []
        for a_m, b_m in (trechos_m or [[0.0, dur_fonte]]):
            jm = _janela_na_saida(float(a_m), float(b_m), blocos, dur_fonte) if trechos_m else \
                (0.0, sum(b - a for a, b in T.trechos(blocos, dur_fonte)) if blocos else dur_fonte)
            if jm is not None and jm[1] - jm[0] > 0.05:
                janelas_m.append(jm)
        if not janelas_m:
            partes.append("[%s]%s[v]" % (corrente, SETPARAMS))
        else:
            anim_m = animacao.normalizar(mq, "marca")
            # O PNG e do tamanho da tela com o chip ja no lugar: recortar ao
            # chip antes dos filtros por quadro (2 milhoes de pixels -> uns
            # 50 mil) e compensar o recorte na posicao do overlay.
            cx_m, cy_m = 0, 0
            caixa_m = caixa_opaca(marca)
            cad_m = ["[%d:v]format=rgba" % i_m]
            if caixa_m:
                cx_m, cy_m, cw_m, ch_m = caixa_m
                cad_m.append("crop=%d:%d:%d:%d" % (cw_m, ch_m, cx_m, cy_m))
            partes.append(",".join(cad_m) + "[marca_p]")
            # alfa: soma das janelas, cada uma com a sua curva de entrada/saida
            alfas = []
            for (s0m, s1m) in janelas_m:
                exm = animacao.expressoes(anim_m, s0m, s1m, larg, alt, 0.5, 0.5)
                alfas.append("between(T,%.3f,%.3f)*(%s)" % (s0m, s1m, exm["alpha_geq"]))
            partes += cadeia_alfa("marca_p", "min(1,%s)" % "+".join(alfas), "marca_a", "mq")
            ex0 = animacao.expressoes(anim_m, janelas_m[0][0], janelas_m[0][1], larg, alt, 0.5, 0.5)
            dxm = ex0["x"].replace("%.3f-w/2+" % (0.5 * larg), "")
            dym = ex0["y"].replace("%.3f-h/2+" % (0.5 * alt), "")
            enable_m = "+".join("between(t,%.3f,%.3f)" % jm for jm in janelas_m)
            partes.append("[%s][marca_a]overlay=x='%d+%s':y='%d+%s':shortest=1:enable='%s',%s[v]"
                          % (corrente, cx_m, dxm, cy_m, dym, enable_m, SETPARAMS))
    elif cadeia:
        partes.append("[%s]%s,%s[v]" % (corrente, cadeia, SETPARAMS))
    else:
        partes.append("[%s]%s[v]" % (corrente, SETPARAMS))

    return entradas, ";".join(partes), compondo
