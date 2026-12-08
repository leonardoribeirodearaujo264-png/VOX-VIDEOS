"""Cortes invisiveis: a emenda cai entre palavras, com folga, e respiro
dentro da frase fica (motor/emendas.py, casos/emendas.json).

    python -m pytest testes/test_emendas.py -q

Os mesmos casos rodam em frontend/src/emendas.test.js.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))

import emendas  # noqa: E402

DADOS = json.loads((RAIZ / "casos" / "emendas.json").read_text(encoding="utf-8"))
CASOS = DADOS["casos"]


@pytest.mark.parametrize("c", CASOS, ids=[c["nome"][:60] for c in CASOS])
def test_caso_compartilhado(c):
    r = emendas.ajustar(c["blocos"], c["palavras"], c["duracao"], c["margem"],
                        c["pausa_frase"], c["fim_frase"])
    assert r == c["esperado"]


def test_arquivo_de_casos_esta_em_dia():
    """`python motor/emendas.py` regenera; o arquivo gravado tem de bater."""
    assert [c["esperado"] for c in emendas.casos()] == [c["esperado"] for c in CASOS]
    assert DADOS["intensidades"] == emendas.INTENSIDADES


def test_nunca_corta_dentro_de_palavra():
    for c in CASOS:
        P = emendas._palavras(c["palavras"])
        r = emendas.ajustar(c["blocos"], c["palavras"], c["duracao"], c["margem"],
                            c["pausa_frase"], c["fim_frase"])
        bordas = [b[0] for b in r[1:]] + [b[1] for b in r[:-1]]
        for t in bordas:
            for s, e, _ in P:
                assert not (s + 1e-6 < t < e - 1e-6), (c["nome"], t, s, e)


def test_os_cortes_do_agente_em_12_10_sao_os_do_caso_real():
    """Os 6 cortes gravados no projeto do cliente: no normal nenhum sobrevive
    (eram respiros de 0,17-0,40 s); no agressivo ficam 2, com folga."""
    agente = [[0, 1.466667], [2.166667, 2.8], [3.1, 5.4], [5.666667, 14.466667],
              [14.633333, 15.4], [15.566667, 17.766667], [17.966667, 35.3]]
    N = emendas.parametros("normal")
    assert emendas.ajustar(agente, emendas.SAIDINHA, 35.36, N["silencio_margem"],
                           N["pausa_frase"], N["silencio_minimo"]) == [[0.0, 35.3]]
    A = emendas.parametros("agressiva")
    r = emendas.ajustar(agente, emendas.SAIDINHA, 35.36, A["silencio_margem"],
                        A["pausa_frase"], A["silencio_minimo"])
    assert len(r) == 3


def test_parametros():
    assert emendas.parametros("agressiva")["silencio_minimo"] == 0.45
    assert emendas.parametros(None) == emendas.INTENSIDADES["normal"]
    assert emendas.parametros("LEVE")["silencio_margem"] == 0.25
    assert emendas.termina_frase("regime.") and not emendas.termina_frase("regime,")


def test_pausas_da_transcricao_entram_como_silencio():
    """O silencedetect nao achou nada no 'Video saidinha' (ruido alto); a
    fala para por 0,88 s depois de 'pessoal,'. A transcricao decide."""
    # (a lista de teste e um recorte da fala: os buracos de 7,2-13,24 e 16-16,92 sao do recorte)
    assert emendas.pausas(emendas.SAIDINHA, 0.8) == [[1.38, 2.26], [7.2, 13.24], [16.0, 16.92]]
    assert [p for p in emendas.pausas(emendas.SAIDINHA, 0.45)][:3] == [[1.38, 2.26], [2.7, 3.2], [5.3, 5.78]]
    u = emendas.silencios_com_transcricao([[1.3, 1.6], [30.0, 31.0]], emendas.SAIDINHA, 0.8)
    assert u == [[1.3, 2.26], [7.2, 13.24], [16.0, 16.92], [30.0, 31.0]]
    assert emendas.silencios_com_transcricao([], [], 0.8) == []
