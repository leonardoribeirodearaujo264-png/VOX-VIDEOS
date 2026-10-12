"""Fixtures comuns da bateria do VOX.

O Remotion e obrigatorio para a edicao automatica, as tres versoes e os
modelos (Etapa 4): sem ele instalado, `remotion.bloqueio()` devolve o
motivo e essas funcoes recusam. Na maquina de teste ele quase nunca esta
instalado na base de teste, entao a bateria inteira rodaria no modo
"bloqueado". Esta fixture (autouse) libera o bloqueio por padrao; os
testes DO bloqueio o religam com `monkeypatch.setattr(remotion, "bloqueio", ...)`
depois (o ultimo setattr vence).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
for pasta in ("motor", "backend"):
    if str(RAIZ / pasta) not in sys.path:
        sys.path.insert(0, str(RAIZ / pasta))


@pytest.fixture(autouse=True)
def _remotion_liberado(request, monkeypatch):
    if request.node.fspath.basename == "test_remotion.py":      # testa o proprio bloqueio
        yield
        return
    try:
        import remotion
    except Exception:            # ambiente sem backend
        yield
        return
    monkeypatch.setattr(remotion, "bloqueio", lambda: None, raising=False)
    yield
