"""Mapa de tempo: FONTE <-> SAIDA.

Gemeo de frontend/src/tempo.js. Os dois leem os mesmos casos de
casos/tempo.json nos testes; se divergirem, o teste de paridade quebra.

O PROBLEMA QUE ISTO RESOLVE

Os cortes guardam os trechos MANTIDOS em tempo da fonte. O player tocava o
proxy inteiro e ignorava os buracos: num projeto com cortes em
[0-14,1] [14,6-22,7] [23-34,9], o preview passava reto por 14,1 -> 15,4,
mostrando material que nao vai para o arquivo final. O contador dizia 35,1 s
e o MP4 saia com 34,1 s. Quem editava nao via o que ia exportar.

A partir daqui existe UM lugar que converte entre os dois tempos, e preview,
timeline, legendas, elementos e export passam todos por ele.

VOCABULARIO
  fonte  tempo no arquivo original (e no proxy, que tem a mesma duracao)
  saida  tempo no video final, ja sem os trechos removidos

Tudo aqui e funcao pura: sem estado, sem IO, sem React, sem FFmpeg.
"""

from __future__ import annotations

import math

# Abaixo disto dois instantes sao o mesmo instante. Um quadro a 60 fps dura
# 16,7 ms; 1 ms e fino o bastante para nao confundir quadros e grosso o
# bastante para absorver erro de ponto flutuante.
EPS = 0.001


def _arredonda_como_js(x: float) -> int:
    """O Math.round() do JavaScript, em Python.

    Nao da para usar nenhum dos dois atalhos obvios:

      round(x)           arredonda empate para o PAR: round(2.5) == 2, mas o
                         JavaScript devolve 3. Num instante exatamente entre
                         dois quadros os gemeos escolheriam quadros
                         diferentes.

      floor(x + 0.5)     parece equivalente e nao e. Para
                         x = 0.49999999999999994, a soma ja arredonda para
                         1.0 dentro do proprio float, e o resultado vem 1 --
                         mas o inteiro mais proximo e 0, e o JavaScript
                         devolve 0. O erro nasce da soma, nao do floor.

    Comparar a PARTE FRACIONARIA com 0.5 nao soma nada e nao perde nada.
    """
    piso = math.floor(x)
    return piso + 1 if x - piso >= 0.5 else piso


def quantizar(t: float, fps: float) -> float:
    """Prende o instante na grade de quadros.

    Um corte em 14,1037 s num video de 30 fps nao existe: o quadro mais
    proximo comeca em 14,1000 e o seguinte em 14,1333. Guardar o valor cru
    faz o `select` do ffmpeg escolher um quadro e o player do preview
    escolher outro, e a diferenca aparece como meio quadro de descompasso
    que ninguem consegue explicar.

    Arredondamento para o quadro MAIS PROXIMO, igual nos dois gemeos.
    """
    fps = float(fps or 0)
    if fps <= 0:
        return round(float(t), 6)
    return round(_arredonda_como_js(float(t) * fps) / fps, 6)


def quantizar_cortes(cortes, fps: float):
    """Alinha os dois lados de cada corte a grade de quadros."""
    fora = []
    for c in cortes or []:
        if isinstance(c, dict):
            d = dict(c)
            d["inicio"] = quantizar(d.get("inicio", 0), fps)
            d["fim"] = quantizar(d.get("fim", 0), fps)
            fora.append(d)
        else:
            fora.append([quantizar(c[0], fps), quantizar(c[1], fps)])
    return fora


def ultimo_quadro(cortes, duracao: float, fps: float) -> float:
    """Instante da FONTE do ultimo quadro que o video final mostra.

    Nao e o fim do ultimo trecho: aquele instante e a BORDA depois do ultimo
    quadro. Mandar o player para la mostra preto, ou faz o <video> disparar
    `ended` e voltar ao inicio. O que se quer ver e o quadro de antes.
    """
    tr = trechos(cortes, duracao)
    if not tr:
        return 0.0
    inicio, fim = tr[-1]
    passo = (1.0 / float(fps)) if fps and fps > 0 else 0.0
    return quantizar(max(inicio, fim - passo), fps)


def trechos(cortes, duracao: float) -> list[list[float]]:
    """Normaliza os trechos mantidos: ordenados, dentro do video, sem sobrepor.

    Lista vazia significa "o video inteiro" -- e a convencao que a timeline ja
    usa quando ninguem cortou nada.
    """
    duracao = max(0.0, float(duracao or 0.0))
    if not cortes:
        return [[0.0, duracao]] if duracao > 0 else []

    crus = []
    for c in cortes:
        if isinstance(c, dict):
            if c.get("ativo") is False:
                continue
            a, b = float(c.get("inicio", 0)), float(c.get("fim", 0))
        else:
            a, b = float(c[0]), float(c[1])
        a = max(0.0, min(a, duracao))
        b = max(0.0, min(b, duracao))
        if b - a > EPS:
            crus.append([a, b])
    crus.sort()

    # Sobreposicao vira um trecho so: dois trechos que se cruzam fariam o
    # ffmpeg repetir o pedaco comum, e o mapa de tempo deixaria de ser
    # monotonico -- duas posicoes de saida para o mesmo instante da fonte.
    fundidos: list[list[float]] = []
    for a, b in crus:
        if fundidos and a <= fundidos[-1][1] + EPS:
            fundidos[-1][1] = max(fundidos[-1][1], b)
        else:
            fundidos.append([a, b])
    return fundidos


def duracao_saida(cortes, duracao: float) -> float:
    return round(sum(b - a for a, b in trechos(cortes, duracao)), 6)


def recortar(cortes, duracao: float, ini: float, fim: float) -> list[list[float]]:
    """Os trechos mantidos que caem dentro de [ini, fim], em tempo da FONTE.

    Nao muda o que o corte ja decidiu: e o que uma parte da serie exporta.
    Intervalo vazio, invertido ou todo dentro de um buraco devolve [] (quem
    chama recusa a parte). Gemeo de `recortar` em frontend/src/tempo.js.
    """
    ini, fim = float(ini or 0.0), float(fim or 0.0)
    if fim - ini <= EPS:
        return []
    fora = []
    for a, b in trechos(cortes, duracao):
        x, y = max(a, ini), min(b, fim)
        if y - x > EPS:
            fora.append([round(x, 6), round(y, 6)])
    return fora


def fonte_para_saida(t: float, cortes, duracao: float):
    """Instante da fonte -> instante da saida. None se o trecho foi removido."""
    acumulado = 0.0
    for a, b in trechos(cortes, duracao):
        if t < a - EPS:
            return None                      # cai num buraco antes deste trecho
        if t <= b + EPS:
            return round(acumulado + (t - a), 6)
        acumulado += b - a
    return None                              # depois do ultimo trecho


def saida_para_fonte(t: float, cortes, duracao: float) -> float:
    """Instante da saida -> instante da fonte. Preso dentro do video."""
    t = max(0.0, float(t))
    tr = trechos(cortes, duracao)
    acumulado = 0.0
    for i, (a, b) in enumerate(tr):
        fim = acumulado + (b - a)
        if t < fim - EPS:
            return round(a + (t - acumulado), 6)
        if abs(t - fim) <= EPS:
            # EMENDA. Este instante da saida e, ao mesmo tempo, o fim deste
            # trecho e o comeco do proximo. Para um player, o que importa e o
            # quadro que vem A SEGUIR: quem arrasta o cursor ate a emenda
            # quer ver o trecho de baixo comecar, nao o de cima terminar.
            return round(tr[i + 1][0] if i + 1 < len(tr) else b, 6)
        acumulado = fim
    return round(tr[-1][1], 6) if tr else 0.0


def dentro(t: float, cortes, duracao: float) -> bool:
    """O instante da fonte sobrevive ao corte?"""
    return fonte_para_saida(t, cortes, duracao) is not None


def proximo_salto(t: float, cortes, duracao: float):
    """Para onde o player deve pular, estando em `t` na fonte.

    None quer dizer "siga tocando" -- ou porque `t` esta no meio de um trecho
    mantido, ou porque o video acabou. Quem chama distingue pelo fim.
    """
    for a, b in trechos(cortes, duracao):
        if t < a - EPS:
            return round(a, 6)               # estava num buraco: pula adiante
        if t < b - EPS:
            return None                      # dentro de um trecho: segue
    return None                              # passou do ultimo


def acabou(t: float, cortes, duracao: float) -> bool:
    tr = trechos(cortes, duracao)
    return not tr or t >= tr[-1][1] - EPS


def blocos_para_ffmpeg(cortes, duracao: float) -> list[list[float]]:
    """O mesmo que `trechos`, no formato que grafo.py espera.

    Existe para deixar explicito que o select do ffmpeg e o player do preview
    recebem a MESMA lista, e nao duas interpretacoes parecidas dos cortes.
    """
    return trechos(cortes, duracao)


def quadros_mantidos(cortes, duracao: float, fps: float) -> list[list[int]]:
    """Os trechos mantidos como faixas de QUADRO, meio-abertas [ini, fim).

    Meio-aberto e a convencao que faz as contas fecharem. Com [ini, fim]
    inclusivo, o quadro da borda pertence aos dois trechos vizinhos e a soma
    da um quadro a mais por trecho. Com [ini, fim), a soma das faixas e
    exatamente o numero de quadros do arquivo final.
    """
    fps = float(fps or 0)
    if fps <= 0:
        return []
    fora = []
    for a, b in trechos(cortes, duracao):
        qa = int(_arredonda_como_js(a * fps))
        qb = int(_arredonda_como_js(b * fps))
        if qb > qa:
            fora.append([qa, qb])
    return fora


def select_por_quadro(cortes, duracao: float, fps: float) -> str | None:
    """Expressao de `select` do ffmpeg, em numero de quadro.

    POR QUE NAO POR TEMPO. `between(t,a,b)` compara um tempo em ponto
    flutuante com o PTS do quadro. O quadro que cai exatamente na borda entra
    ou sai conforme o arredondamento, e o erro se acumula por trecho: medido
    num video de 35,36s com tres trechos, o contador dizia 34,100s, a conta
    inclusiva previa 34,200s e o MP4 saiu com 34,000s -- tres numeros
    diferentes para o mesmo corte.

    Numero de quadro e inteiro. Nao ha borda ambigua.
    """
    faixas = quadros_mantidos(cortes, duracao, fps)
    if not faixas:
        return None
    return "+".join("between(n,%d,%d)" % (a, b - 1) for a, b in faixas)


def duracao_saida_em_quadros(cortes, duracao: float, fps: float) -> int:
    return sum(b - a for a, b in quadros_mantidos(cortes, duracao, fps))


def tempos_mantidos(cortes, duracao: float, fps: float) -> list[list[float]]:
    """Os mesmos trechos das faixas de quadro, convertidos de volta a tempo.

    Serve para o AUDIO, onde `aselect` conta quadros de audio e nao de video:
    la o corte tem de ser por tempo. Derivar o tempo do indice do quadro
    mantem o audio alinhado ao video -- usar os valores originais dos cortes
    traria de volta a ambiguidade de borda que o select por quadro resolveu.
    """
    fps = float(fps or 0)
    if fps <= 0:
        return [list(x) for x in trechos(cortes, duracao)]
    return [[round(a / fps, 6), round(b / fps, 6)]
            for a, b in quadros_mantidos(cortes, duracao, fps)]


def aselect_por_tempo(cortes, duracao: float, fps: float) -> str | None:
    """Expressao de `aselect`, meio-aberta nos mesmos limites do video.

    `between(t,a,b)` e inclusivo nos dois lados e faria a amostra da borda
    pertencer a dois trechos. gte/lt e meio-aberto, igual as faixas de quadro.
    """
    faixas = tempos_mantidos(cortes, duracao, fps)
    if not faixas:
        return None
    return "+".join("(gte(t,%.6f)*lt(t,%.6f))" % (a, b) for a, b in faixas)


def amostras_mantidas(cortes, duracao: float, fps: float,
                      sr: int = 48000) -> list[list[int]]:
    """Os trechos mantidos como faixas de AMOSTRA de audio, meio-abertas.

    Derivadas do indice do QUADRO, nao do tempo: a 48kHz e 30fps sao 1600
    amostras por quadro, exatas. Cortar por amostra faz a soma do audio bater
    com a soma do video no inteiro, sem a folga de meio quadro de audio
    (~21ms) que o `aselect` deixava em cada emenda.
    """
    fps = float(fps or 0)
    if fps <= 0:
        return []
    por_quadro = sr / fps
    return [[int(round(a * por_quadro)), int(round(b * por_quadro))]
            for a, b in quadros_mantidos(cortes, duracao, fps)]


# ---------------------------------------------------------------- legenda ----
def remapear_palavras(palavras, cortes, duracao: float) -> list[dict]:
    """Palavras da transcricao: tempo da FONTE -> tempo da SAIDA.

    A legenda e QUEIMADA no video depois do corte. No filtergraph a ordem e
    `select` -> `setpts` -> `ass`, entao quando o libass desenha, o relogio
    ja e o da SAIDA. O ASS, porem, nasce da transcricao crua, que esta em
    tempo da FONTE -- e ninguem traduzia entre os dois.

    O estrago, medido num video de 23,23 s cortado para 15,67 s: o ASS ia de
    1,30 s a 19,72 s. A primeira legenda entrava 1,15 s atrasada, o desvio
    crescia a cada corte, e os ultimos ~4 s de texto -- a frase de
    fechamento -- nao tinham legenda nenhuma, porque caiam depois do fim do
    arquivo. No meio sobravam buracos de legenda onde a fala era continua.

    Palavra que caiu inteira num trecho removido desaparece, que e o certo:
    ela nao esta mais no audio. Palavra cortada pela metade fica com a
    metade que sobrou. Duas palavras separadas por um silencio removido
    ficam encostadas, e e assim que tem de ser -- no arquivo final elas sao
    mesmo seguidas, e o agrupador de `caption_styles` passa a ver o gap real
    da saida em vez de um silencio que nao existe mais.

    Serve tambem para a janela das previas: `-ss inicio -t dur` zera o
    relogio, o que e o mesmo que manter um unico trecho [inicio, inicio+dur].
    Entao nao ha dois mecanismos de deslocamento, so este.
    """
    tr = trechos(cortes, duracao)
    if not tr:
        return []

    fora: list[dict] = []
    for w in palavras:
        try:
            s = float(w.get("start", 0.0))
            e = float(w.get("end", s))
        except (TypeError, ValueError):
            continue
        if e < s:
            s, e = e, s
        degenerada = (e - s) <= EPS

        ini = fim = None
        acumulado = 0.0
        for a, b in tr:
            x, y = max(s, a), min(e, b)
            # Palavra de duracao zero nao tem intersecao com largura, so
            # pertencimento. Sem este caso ela seria descartada sempre.
            dentro_dela = degenerada and a - EPS <= s <= b + EPS
            if y - x > EPS or dentro_dela:
                if ini is None:
                    ini = acumulado + (x - a)
                fim = acumulado + (y - a)
            acumulado += b - a

        if ini is None:
            continue                      # sumiu junto com o trecho removido
        nova = dict(w)
        nova["start"] = round(ini, 6)
        nova["end"] = round(max(fim, ini), 6)
        fora.append(nova)
    return fora
