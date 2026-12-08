"""Legendas premium: os presets do catalogo de legendas com `"premium"`.

Tres estilos (brilho-laranja, impacto-roxo, editorial-espalhado) recriados
do projeto de referencia `vox-legendas-premium` (Remotion), que e a fonte da
verdade: fonte, gradiente, brilho, encaixe das linhas e tempos de animacao.
O ASS (libass) nao desenha texto com gradiente nem halo borrado, entao estes
presets NAO viram ASS: o componente da referencia mora no projeto Remotion do
VOX (`_remotion/src/legendas`, copia 1:1) e sai como camada transparente do
video inteiro, posta por cima de tudo no lugar onde o ASS seria queimado --
o mesmo caminho dos motions (WebM com alfa). O preview desenha o mesmo
componente em CSS (`frontend/src/componentes/LegendasPremium.jsx`) com os
blocos que saem DAQUI (`GET .../legenda/premium`): uma montagem so, dois
desenhos do mesmo componente.

Um bloco = linha de cima (palavras antes do destaque) + destaque grande +
linha de baixo (palavras depois). O que cada bloco tem e o PLANO:

    legenda.planos = [{"estilo": "brilho-laranja", "de": 0, "ate": 7,
                       "destaque": 3, "posicao": {"x": .5, "y": .62}}, ...]

`de`/`ate`/`destaque` sao indices em `transcript.json` -> `words` (a lista
inteira, tempo da FONTE). A IA de edicao escreve os planos (estilo e palavra
de destaque de cada bloco); sem planos, `planejar()` decide sozinho com o
estilo do preset.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import motor

ESTILOS = ("brilho-laranja", "impacto-roxo", "editorial-espalhado")
FPS = 30                      # o componente conta a animacao em QUADROS a 30 fps
FOLGA_FINAL_MS = 300          # montarBlocos.ts
COMPOSICAO = "legendas_premium"

# Agrupamento automatico (sem plano da IA). A referencia tem blocos de 5 a 9
# palavras: 0-4 em cima, o destaque, 0-5 embaixo.
MAX_PALAVRAS = 8
MIN_PALAVRAS = 3
PAUSA_S = 0.45                # mesma pausa que separa blocos no caption_styles

# palavras que nunca sao o destaque de um bloco
_VAZIAS = set("""
a o as os um uma uns umas de da do das dos em na no nas nos por pela pelo
pelas pelos para pra pro com sem sob sobre e ou mas que se ja nao sim eu tu
ele ela nos vos eles elas me te lhe isso isto aquilo esse essa este esta
aquele aquela meu minha seu sua nosso nossa voce voces ai la aqui entao tipo
ate como quando onde porque pois tambem muito mais menos bem so ser ter estar
foi era sao vai vou tem ta to e the a an of to in is it i you we they this that
""".split())


def preset(p: dict) -> dict | None:
    """O JSON do preset de legenda do projeto, se for premium."""
    estilo = ((p.get("legenda") or {}).get("estilo") or "").strip()
    if not estilo:
        return None
    f = Path(motor.PRESETS_LEG) / ("%s.json" % estilo)
    if not f.exists():
        return None
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if d.get("premium") in ESTILOS else None


def eh_premium(p: dict) -> bool:
    return preset(p) is not None


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)))


def _texto(w: dict) -> str:
    return str(w.get("text") or w.get("word") or "").strip()


def _peso(w: dict) -> float:
    """Quanto a palavra merece ser o destaque. Marcada pela pessoa/IA
    (`destaque: true` na transcricao) vence sempre; depois, a palavra de
    conteudo mais longa; palavra vazia ("de", "que", "o") nunca."""
    n = _norm(_texto(w))
    if not n or n in _VAZIAS:
        return -1.0
    return (100.0 if w.get("destaque") else 0.0) + len(n) + (0.5 if n.isdigit() else 0.0)


def planejar(palavras: list[dict], estilo: str) -> list[dict]:
    """Plano automatico: blocos de ate MAX_PALAVRAS, quebrando em fim de
    frase e em pausa; destaque = a palavra de maior `_peso` do bloco."""
    if estilo not in ESTILOS:
        raise ValueError("estilo premium invalido: %s" % estilo)
    grupos: list[list[int]] = []
    atual: list[int] = []
    for i, w in enumerate(palavras):
        if not _texto(w):
            continue
        if atual:
            ant = palavras[atual[-1]]
            pausa = float(w.get("start", 0)) - float(ant.get("end", ant.get("start", 0)))
            fim_frase = _texto(ant)[-1:] in ".?!"
            if len(atual) >= MAX_PALAVRAS or ((pausa >= PAUSA_S or fim_frase) and len(atual) >= MIN_PALAVRAS):
                grupos.append(atual)
                atual = []
        atual.append(i)
    if atual:
        # sobra curta gruda no bloco anterior se couber; senao fica sozinha
        if grupos and len(atual) < MIN_PALAVRAS and len(grupos[-1]) + len(atual) <= MAX_PALAVRAS + 2:
            grupos[-1] += atual
        else:
            grupos.append(atual)
    planos = []
    for g in grupos:
        # empate: a mais para o meio (o destaque com palavras em cima e embaixo
        # e o desenho da referencia)
        meio = (len(g) - 1) / 2
        melhor = max(range(len(g)), key=lambda k: (_peso(palavras[g[k]]), -abs(k - meio)))
        planos.append({"estilo": estilo, "de": g[0], "ate": g[-1], "destaque": g[melhor]})
    return planos


def validar_planos(planos, n_palavras: int) -> list[dict]:
    """Confere o plano que veio da IA/da pessoa; erro em portugues."""
    if not isinstance(planos, list):
        raise ValueError("legenda.planos tem de ser uma lista")
    out = []
    for i, pl in enumerate(planos):
        if not isinstance(pl, dict):
            raise ValueError("legenda.planos[%d] tem de ser um objeto" % i)
        est = pl.get("estilo")
        if est not in ESTILOS:
            raise ValueError("legenda.planos[%d].estilo '%s' nao existe; use %s" % (i, est, ", ".join(ESTILOS)))
        try:
            de, ate, dq = int(pl["de"]), int(pl["ate"]), int(pl["destaque"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("legenda.planos[%d] precisa de de, ate e destaque (indices das palavras)" % i)
        if not (0 <= de <= ate < n_palavras):
            raise ValueError("legenda.planos[%d]: intervalo %d-%d fora das %d palavras" % (i, de, ate, n_palavras))
        if not de <= dq <= ate:
            raise ValueError("legenda.planos[%d]: destaque (%d) fora do intervalo %d-%d" % (i, dq, de, ate))
        novo = {"estilo": est, "de": de, "ate": ate, "destaque": dq}
        pos = pl.get("posicao")
        if pos is not None:
            try:
                x, y = float(pos["x"]), float(pos["y"])
            except (KeyError, TypeError, ValueError):
                raise ValueError("legenda.planos[%d].posicao precisa de x e y (fracao do quadro)" % i)
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError("legenda.planos[%d].posicao fora do quadro (0 a 1)" % i)
            novo["posicao"] = {"x": x, "y": y}
        out.append(novo)
    ordenados = sorted(out, key=lambda pl: pl["de"])
    for a, b in zip(ordenados, ordenados[1:]):
        if b["de"] <= a["ate"]:
            raise ValueError("legenda.planos: os blocos %d-%d e %d-%d se sobrepoem"
                             % (a["de"], a["ate"], b["de"], b["ate"]))
    return ordenados


def montar_blocos(palavras: list[dict], planos: list[dict], tempo_ms=None, fim_ms=None) -> list[dict]:
    """Porte de montarBlocos.ts. `tempo_ms(segundos) -> ms | None` leva o
    relogio da fonte para o da saida (None = a palavra caiu num corte e sai
    do bloco). Sem `tempo_ms`, ms na fonte (preview)."""
    conv = tempo_ms or (lambda s: round(float(s) * 1000))
    vivos = []                                   # (plano, [(idx, palavra, ms_ini, ms_fim)])
    for pl in sorted(planos, key=lambda x: x["de"]):
        itens = []
        for i in range(pl["de"], pl["ate"] + 1):
            w = palavras[i]
            if not _texto(w):
                continue
            s0, s1 = float(w.get("start", 0)), float(w.get("end", w.get("start", 0)))
            ini = conv(s0)
            fim = fim_ms(s0, s1) if fim_ms else conv(s1)
            if ini is None:
                continue
            itens.append((i, w, ini, fim if fim is not None else ini))
        if itens:
            vivos.append((pl, itens))
    blocos = []
    for n, (pl, itens) in enumerate(vivos):
        idxs = [it[0] for it in itens]
        # destaque cortado: vira a palavra viva mais perto dele
        dq = min(idxs, key=lambda i: (abs(i - pl["destaque"]), i))
        k = idxs.index(dq)
        p = lambda it: {"texto": _texto(it[1]), "ms": int(it[2])}
        fim_natural = int(itens[-1][3]) + FOLGA_FINAL_MS
        prox = vivos[n + 1][1][0][2] if n + 1 < len(vivos) else None
        b = {"estilo": pl["estilo"], "topo": [p(it) for it in itens[:k]], "destaque": p(itens[k]),
             "base": [p(it) for it in itens[k + 1:]],
             # nunca invade o proximo bloco
             "fimMs": int(min(fim_natural, prox)) if prox is not None else fim_natural}
        if pl.get("posicao"):
            b["posicao"] = pl["posicao"]
        blocos.append(b)
    return blocos


def _palavras(transcript: Path) -> list[dict]:
    bruto = json.loads(Path(transcript).read_text(encoding="utf-8"))
    return list(bruto.get("words") or [])


def planos_do_projeto(p: dict, palavras: list[dict]) -> list[dict]:
    """Os planos gravados (da IA ou da pessoa) ou, sem eles, o automatico
    com o estilo do preset. Plano gravado que nao bate mais com a
    transcricao (retranscreveu) cai para o automatico, com aviso no log."""
    pr = preset(p)
    if pr is None:
        return []
    leg = p.get("legenda") or {}
    gravados = leg.get("planos")
    if gravados:
        try:
            return validar_planos(gravados, len(palavras))
        except ValueError as e:
            import logging
            logging.getLogger("vox").warning("legenda.planos ignorado (%s); usando o automatico", e)
    return planejar(palavras, pr["premium"])


def planos_nas_divisoes(planos: list[dict], palavras: list[dict], divisoes: list | None) -> list[dict]:
    """Durante uma tela dividida a legenda sobe para a divisa (`y_pct_legenda` da divisao): sem isso a legenda
    premium ficava no y de sempre, em cima do card ou do rosto. O bloco cuja PRIMEIRA palavra cai dentro da
    divisao (tempo da fonte) ganha `posicao`; uma posicao que a pessoa ou a IA ja gravou no plano vale mais."""
    divs = [d for d in (divisoes or []) if isinstance(d, dict) and d.get("t0") is not None and d.get("t1") is not None]
    if not divs:
        return planos
    import divisao as D
    out = []
    for pl in planos:
        if pl.get("posicao") or not (0 <= pl["de"] < min(len(palavras), pl["ate"] + 1)):
            out.append(pl)
            continue
        ini = float(palavras[pl["de"]].get("start", 0))
        fim = float(palavras[min(pl["ate"], len(palavras) - 1)].get("end", ini))
        # a divisao que mais cobre o bloco (nao so a que cobre a primeira palavra)
        melhor, cobre = None, 0.0
        for d in divs:
            c = min(fim, float(d["t1"])) - max(ini, float(d["t0"]))
            if c > cobre:
                melhor, cobre = d, c
        if melhor is None:
            out.append(pl)
            continue
        y = melhor.get("y_pct_legenda")
        if y is None:                                       # so o bruto: calcula como o caminho do ASS (rosto suposto)
            try:
                altura = float(melhor.get("altura") or 0.40)
                pes = melhor.get("pessoa")
                y = D.y_pct_legenda(altura, None, D.enquadramento(altura, None, pes), pes)
            except (TypeError, ValueError):
                out.append(pl)
                continue
        # `y_pct_legenda` e o PE da legenda (o ASS alinha embaixo); `posicao.y` do Remotion e o CENTRO do bloco
        centro = max(D.BLOCO_LEGENDA / 2, float(y) / 100.0 - D.BLOCO_LEGENDA / 2)
        out.append({**pl, "posicao": {"x": 0.5, "y": round(centro, 4)}})
    return out


def blocos_preview(p: dict, transcript: Path) -> list[dict]:
    """Blocos em ms da FONTE (o relogio do preview)."""
    if not eh_premium(p) or not Path(transcript).exists():
        return []
    palavras = _palavras(transcript)
    return montar_blocos(palavras, planos_nas_divisoes(planos_do_projeto(p, palavras), palavras, p.get("divisoes")))


def blocos_saida(p: dict, transcript: Path, blocos: list | None) -> list[dict]:
    """Blocos em ms da SAIDA: `blocos` sao os trechos mantidos em tempo da
    fonte (a MESMA lista do `select`), como no ass_do_projeto."""
    if not eh_premium(p) or not Path(transcript).exists():
        return []
    palavras = _palavras(transcript)
    planos = planos_nas_divisoes(planos_do_projeto(p, palavras), palavras, p.get("divisoes"))
    if not blocos:
        return montar_blocos(palavras, planos)
    import tempo
    dur = float((p.get("video") or {}).get("duracao") or 0.0)
    dur = max(dur, max(float(b) for _, b in blocos))

    def conv(s):
        t = tempo.fonte_para_saida(s, blocos, dur)
        return None if t is None else round(t * 1000)

    trechos = tempo.trechos(blocos, dur)

    def conv_fim(s0, s1):
        # palavra cortada pela metade: fica a metade que sobrou (o fim do
        # trecho mantido onde ela comeca), como no remapear_palavras
        for a, b in trechos:
            if a - 1e-6 <= s0 <= b + 1e-6:
                return conv(min(s1, b))
        return conv(s1)
    return montar_blocos(palavras, planos, conv, conv_fim)


def duracao_saida(p: dict, blocos: list | None) -> float:
    """Duracao do video de saida (a camada cobre o video inteiro)."""
    import tempo
    dur = float((p.get("video") or {}).get("duracao") or 0.0)
    if not blocos:
        return dur
    dur = max(dur, max(float(b) for _, b in blocos))
    return tempo.duracao_saida(blocos, dur)


def camada(p: dict, transcript: Path, destino: Path, larg: int, alt: int,
           blocos: list | None, segundos: float, licenca: str | None = None,
           progresso=None) -> Path | None:
    """Renderiza a camada transparente (WebM vp9 com alfa) do video inteiro
    pelo Remotion do VOX. None quando o preset nao e premium ou nao ha
    palavra. Erro do Remotion sobe como RuntimeError com a frase dele."""
    bl = blocos_saida(p, transcript, blocos)
    if not bl:
        return None
    import remotion
    props = {"blocos": bl, "largura": int(larg), "altura": int(alt),
             "segundos": round(max(0.1, float(segundos)), 3), "fps": FPS}
    try:
        # o video inteiro: ~0,3 s de render por segundo de video a 1080x1920
        remotion.renderizar(COMPOSICAO, props, Path(destino), licenca=licenca, progresso=progresso,
                            timeout_s=max(240, int(segundos * 6) + 120))
    except remotion.ErroRemotion as e:
        raise RuntimeError("legenda premium falhou: %s" % e)
    return Path(destino)


def entrada_ffmpeg(webm: Path) -> list[str]:
    """O WebM com alfa precisa do decodificador libvpx (o nativo ignora o
    canal alfa do vp9)."""
    return ["-c:v", "libvpx-vp9", "-i", str(webm)]
