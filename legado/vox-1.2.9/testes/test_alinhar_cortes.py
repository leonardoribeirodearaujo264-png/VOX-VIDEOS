"""Os cortes sao alinhados a grade de quadros UMA VEZ, no backend.

    python -m pytest testes/test_alinhar_cortes.py -q

A regra que estes testes protegem: o valor que esta em disco ja esta na
grade. O ffmpeg e o navegador leem o mesmo numero, ninguem recalcula, e nao
ha como um deles escolher um quadro e o outro escolher o vizinho.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import app as backend  # noqa: E402
import tempo  # noqa: E402


def projeto(fps=30, cortes=None):
    return {"video": {"duracao": 35.36, "fps": fps},
            "cortes": cortes if cortes is not None else []}


def test_alinha_os_dois_lados_e_guarda_o_quadro():
    p = backend.alinhar_cortes(projeto(cortes=[
        {"id": "c1", "inicio": 14.1037, "fim": 22.6988, "ativo": True}]))
    c = p["cortes"][0]
    assert c["inicio"] == pytest.approx(14.1, abs=1e-6)
    assert c["fim"] == pytest.approx(22.7, abs=1e-6)
    assert c["quadro_inicio"] == 423      # 14.1 * 30
    assert c["quadro_fim"] == 681         # 22.7 * 30
    assert c["id"] == "c1" and c["ativo"] is True


def test_o_indice_do_quadro_bate_com_o_instante():
    fps = 30
    p = backend.alinhar_cortes(projeto(fps, [[0.0, 14.1], [14.6, 22.7]]))
    for c in p["cortes"]:
        assert c["quadro_inicio"] / fps == pytest.approx(c["inicio"], abs=1e-6)
        assert c["quadro_fim"] / fps == pytest.approx(c["fim"], abs=1e-6)


def test_lista_de_pares_vira_dicionario():
    """Cortes vindos como [a, b] (do motor, da IA) entram no mesmo formato."""
    p = backend.alinhar_cortes(projeto(cortes=[[0.0, 14.1037]]))
    c = p["cortes"][0]
    assert isinstance(c, dict)
    assert c["quadro_fim"] == 423


def test_alinhar_duas_vezes_nao_move_nada():
    """Idempotente: reabrir e regravar o projeto nao desloca os cortes."""
    p = backend.alinhar_cortes(projeto(cortes=[[0.0, 14.1037], [14.5988, 22.7]]))
    primeiro = [dict(c) for c in p["cortes"]]
    backend.alinhar_cortes(p)
    assert p["cortes"] == primeiro


def test_sem_fps_nao_inventa_grade():
    """Video sem fps conhecido: melhor nao mexer do que mexer errado."""
    p = backend.alinhar_cortes(projeto(fps=0, cortes=[[0.0, 14.1037]]))
    assert p["cortes"] == [[0.0, 14.1037]]


def test_projeto_sem_cortes_passa_limpo():
    p = backend.alinhar_cortes(projeto(cortes=[]))
    assert p["cortes"] == []


def test_60fps_tem_grade_mais_fina():
    p = backend.alinhar_cortes(projeto(fps=60, cortes=[[0.0, 14.1037]]))
    c = p["cortes"][0]
    assert c["quadro_fim"] == 846          # 14.1 * 60
    assert c["fim"] == pytest.approx(14.1, abs=1e-6)


def test_o_resultado_bate_com_o_gemeo_do_frontend():
    """O que o backend grava e o que tempo.quantizar calcula -- a mesma conta
    que o tempo.js usa nos testes de paridade."""
    fps = 30
    crus = [0.0, 0.0166, 0.017, 14.1037, 22.6988, 35.36]
    p = backend.alinhar_cortes(projeto(fps, [[a, a + 1] for a in crus]))
    for cru, c in zip(crus, p["cortes"]):
        assert c["inicio"] == tempo.quantizar(cru, fps)
