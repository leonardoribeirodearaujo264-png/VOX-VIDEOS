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
    # nenhum teste pode COMPILAR o site do Remotion de verdade: `garantir_site` copia o codigo para a pasta do
    # Remotion da base padrao (D:\VOX Videos\Remotion, a instalacao da dona) e roda o npm la (visto em 27/10/2026,
    # quando o kit passou a chamar `garantir_site` e os testes do motion-lote tentaram recompilar a instalacao real)
    # (o teste que isola `locais.BASE` num tmp_path pega a funcao verdadeira em `remotion.garantir_site_real`)
    monkeypatch.setattr(remotion, "garantir_site_real", remotion.garantir_site, raising=False)
    monkeypatch.setattr(remotion, "garantir_site", lambda *a, **k: False, raising=False)
    yield


@pytest.fixture(autouse=True)
def _area_de_trabalho_falsa(monkeypatch, tmp_path_factory):
    """Nenhum teste de exportacao pode escrever na Area de Trabalho de verdade (pasta_cliente.copiar)."""
    try:
        import pasta_cliente
    except Exception:            # ambiente sem backend
        yield
        return
    falsa = tmp_path_factory.mktemp("area_de_trabalho")
    monkeypatch.setattr(pasta_cliente, "area_de_trabalho", lambda: falsa)
    yield



# ---------------------------------------------------------------------------
# Trava: nenhum teste pode mudar a pasta padrao de projetos do computador.
# Em 12/10/2026 um teste chamou locais.definir_base(<base de teste>), que
# grava o ponteiro (base.txt na pasta do programa e em %APPDATA%): o atalho
# do VOX passou a abrir a base de teste. Le os dois ponteiros no inicio e
# falha a sessao se mudaram -- e os devolve como estavam.
import pathlib as _pl
import pytest as _pytest


@_pytest.fixture(autouse=True, scope="session")
def _ponteiro_da_base_intocado():
    import sys as _sys
    _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent.parent / "motor"))
    import locais as _locais
    arqs = [_locais.PONTEIRO_LOCAL, _locais.PONTEIRO_APPDATA]
    antes = {a: (a.read_text(encoding="utf-8") if a.exists() else None) for a in arqs}
    yield
    mudou = []
    for a, v in antes.items():
        agora = a.read_text(encoding="utf-8") if a.exists() else None
        if agora != v:
            mudou.append("%s: %r -> %r" % (a, v, agora))
            if v is None:
                a.unlink(missing_ok=True)
            else:
                a.write_text(v, encoding="utf-8")
    assert not mudou, "um teste mudou a pasta padrao do computador (restaurada): " + "; ".join(mudou)
