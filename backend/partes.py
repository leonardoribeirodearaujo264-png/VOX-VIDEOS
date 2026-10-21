"""Exportar UMA parte da serie como arquivo proprio (<projeto>-parte-N.mp4).

A parte e so um recorte dos trechos mantidos: o motor de render recebe como
`blocos` apenas os trechos da parte e tudo o mais (legenda, audio, zoom,
camadas) se ajusta sozinho, no mesmo tempo da FONTE de sempre. O que este
modulo faz e escolher os trechos e tirar da exportacao as camadas que ficam
inteiras em outra parte (o grafo recusa uma camada sem nenhum quadro).
Funcoes puras: nada aqui le ou grava o projeto.
"""
from __future__ import annotations

import re
import unicodedata

import selos
import tempo as T

# listas do projeto cujos itens tem t0/t1 em tempo da fonte
LISTAS_COM_TEMPO = ("elementos", "elementos3d", "motion", "cenas", "divisoes")


def validar(q: dict, parte) -> int:
    """`parte` valida (1..N) para a serie do projeto; ValueError em portugues se nao."""
    if isinstance(parte, bool) or not isinstance(parte, int):
        raise ValueError("parte precisa ser o numero da parte (1, 2, ...)")
    dur = float((q.get("video") or {}).get("duracao") or 0)
    lista = selos.partes_da_serie(q.get("serie"), q.get("cortes") or [], dur)
    if len(lista) < 2:
        raise ValueError("este projeto nao esta dividido em partes: crie a serie antes de exportar uma parte")
    if not 1 <= parte <= len(lista):
        raise ValueError("a parte %d nao existe: o projeto tem %d partes" % (parte, len(lista)))
    if not lista[parte - 1]["trechos"]:
        raise ValueError("a parte %d nao tem nenhum trecho mantido (tudo nela foi cortado)" % parte)
    if q.get("audio_trechos"):
        raise ValueError("exportar uma parte ainda nao funciona com o audio solto da V1 (A1 desvinculada): "
                         "volte o audio a seguir o video ou exporte o video inteiro")
    return parte


def nome_arquivo(q: dict, parte: int) -> str:
    """`<projeto>-parte-N.mp4`, so com letras, numeros, hifen e sublinhado."""
    nome = unicodedata.normalize("NFKD", str(q.get("nome") or "video")).encode("ascii", "ignore").decode("ascii")
    nome = re.sub(r"[^A-Za-z0-9_-]+", "-", nome).strip("-")[:60] or "video"
    return "%s-parte-%d.mp4" % (nome, parte)


def blocos_da_parte(blocos, serie, dur: float, parte: int) -> list[list[float]]:
    """Os trechos mantidos DESTA exportacao (`blocos`, ou o video inteiro) dentro da parte."""
    lista = selos.partes_da_serie(serie, blocos or [], dur)
    return [list(t) for t in lista[parte - 1]["trechos"]]


def _toca(item, trechos) -> bool:
    try:
        t0, t1 = float(item["t0"]), float(item["t1"])
    except (KeyError, TypeError, ValueError):
        return True                                   # sem tempo definido: nao e deste filtro
    return any(min(b, t1) - max(a, t0) > T.EPS for a, b in trechos)


def so_da_parte(q: dict, trechos) -> dict:
    """Copia de `q` so com as camadas que tocam os `trechos`. Nao altera `q`."""
    fora = dict(q)
    for chave in LISTAS_COM_TEMPO:
        if isinstance(q.get(chave), list):
            fora[chave] = [x for x in q[chave] if not isinstance(x, dict) or _toca(x, trechos)]
    auto = q.get("auto")
    if isinstance(auto, dict) and isinstance(auto.get("zoom_trechos"), list):
        fora["auto"] = {**auto, "zoom_trechos": [z for z in auto["zoom_trechos"]
                                                 if not isinstance(z, dict) or _toca(z, trechos)]}
    return fora
