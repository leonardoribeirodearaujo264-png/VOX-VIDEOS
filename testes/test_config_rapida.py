"""A Configuracao abre em menos de 1 s: nada pesado dentro de /api/config.

    python -m pytest testes/test_config_rapida.py -q

Medido em 12/10/2026: `remotion.estado()` levava 1,6-1,9 s so para somar o
tamanho da pasta do Remotion (12 mil arquivos), e a tela esperava isso para
abrir. Aqui a medicao e trocada por uma que demora meio segundo de
proposito: `estado()` tem de voltar antes disso (com o tamanho ainda
desconhecido) e, na consulta seguinte, trazer o numero medido em segundo
plano. Antes da correcao, a primeira chamada levava os 0,5 s e o teste
falhava.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import cofre  # noqa: E402
import remotion  # noqa: E402


def _esperar(cond, prazo=3.0):
    fim = time.time() + prazo
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_estado_nao_espera_a_medicao_do_tamanho(tmp_path, monkeypatch):
    pasta = tmp_path / "Remotion"
    pasta.mkdir()
    monkeypatch.setattr(remotion, "pasta", lambda: pasta)
    # o cofre do Windows leva ~0,5 s na PRIMEIRA leitura e e aquecido no
    # startup do app (app._preparar); aqui o que se mede e a medicao da pasta
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)

    def lenta(p):
        time.sleep(0.5)
        return 123
    monkeypatch.setattr(remotion, "_tamanho_mb", lenta)
    remotion._TAMANHO.update({"mb": None, "em": 0.0, "pasta": None, "calculando": False})

    t0 = time.perf_counter()
    e = remotion.estado()
    dt = time.perf_counter() - t0
    assert dt < 0.2, "estado() esperou a medicao: %.2f s" % dt
    assert e["tamanho_mb"] is None          # ainda nao se sabe: a tela diz "calculando"

    assert _esperar(lambda: remotion.tamanho_mb_em_cache() == 123)
    t0 = time.perf_counter()
    e = remotion.estado()
    assert time.perf_counter() - t0 < 0.2
    assert e["tamanho_mb"] == 123


def test_tamanho_vencido_vale_o_antigo_enquanto_remede(tmp_path, monkeypatch):
    pasta = tmp_path / "Remotion"
    pasta.mkdir()
    monkeypatch.setattr(remotion, "pasta", lambda: pasta)
    monkeypatch.setattr(remotion, "_tamanho_mb", lambda p: 7)
    remotion._TAMANHO.update({"mb": 5, "em": time.time() - remotion.VALIDADE_TAMANHO_S - 1,
                              "pasta": str(pasta), "calculando": False})
    assert remotion.tamanho_mb_em_cache() == 5          # vencido: devolve o antigo e remede
    assert _esperar(lambda: remotion.tamanho_mb_em_cache() == 7)


def test_invalidar_depois_de_instalar(tmp_path, monkeypatch):
    pasta = tmp_path / "Remotion"
    pasta.mkdir()
    monkeypatch.setattr(remotion, "pasta", lambda: pasta)
    valores = iter([1, 2])
    monkeypatch.setattr(remotion, "_tamanho_mb", lambda p: next(valores))
    remotion._TAMANHO.update({"mb": None, "em": 0.0, "pasta": None, "calculando": False})
    remotion.tamanho_mb_em_cache()
    assert _esperar(lambda: remotion.tamanho_mb_em_cache() == 1)
    remotion.invalidar_tamanho()
    remotion.tamanho_mb_em_cache()
    assert _esperar(lambda: remotion.tamanho_mb_em_cache() == 2)


def test_sem_pasta_e_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(remotion, "pasta", lambda: tmp_path / "nao-existe")
    assert remotion.tamanho_mb_em_cache() == 0
