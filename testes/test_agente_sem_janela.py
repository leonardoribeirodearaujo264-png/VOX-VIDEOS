"""O processo do agente (a CLI que o SDK abre) nao pode criar janela de console.

    python -m pytest testes/test_agente_sem_janela.py -q

Sob `pythonw.exe` (o app instalado) cada filho sem CREATE_NO_WINDOW ganha um
console novo: uma janela preta "claude" na frente do editor a cada rodada
(prints do cliente, 12/10/2026). O SDK chama `anyio.open_process` sem a
flag; `agente/sem_janela.py` embrulha a funcao no import de `sessao`.

A prova e um filho de verdade: um Python que pergunta ao Windows se tem
janela de console (`GetConsoleWindow`). Sem a flag, sob pytest (python.exe,
com console), o filho herda o console e responde um handle != 0; com a
flag, responde 0. Antes da correcao este teste falhava.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import anyio
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="janela de console e coisa do Windows")

PERGUNTA = "import ctypes;print(int(bool(ctypes.windll.kernel32.GetConsoleWindow())))"


async def _filho_tem_console() -> bool:
    proc = await anyio.open_process([sys.executable, "-c", PERGUNTA],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL)
    saida = b""
    async for pedaco in proc.stdout:
        saida += pedaco
    await proc.wait()
    return saida.strip() == b"1"


def test_sessao_instala_o_embrulho_no_import():
    from agente import sessao, sem_janela  # noqa: F401
    assert sem_janela.ativo()
    assert anyio.open_process is sem_janela.abrir_sem_janela


def test_filho_do_agente_nao_ganha_janela_de_console():
    from agente import sem_janela
    sem_janela.ativar()
    assert anyio.run(_filho_tem_console) is False


def test_sem_o_embrulho_o_filho_herdaria_o_console():
    """Confirma que a prova acima mede algo: a funcao original do anyio, sob
    um pytest com console, da um filho COM console."""
    from agente import sem_janela
    import ctypes
    if not bool(ctypes.windll.kernel32.GetConsoleWindow()):
        pytest.skip("este pytest nao tem console: nao da para medir a heranca")
    original = anyio.open_process
    anyio.open_process = sem_janela._original
    try:
        assert anyio.run(_filho_tem_console) is True
    finally:
        anyio.open_process = original


def test_flag_explicita_do_chamador_e_respeitada():
    """Quem ja passa creationflags continua mandando."""
    from agente import sem_janela
    visto = {}

    async def falso(command, **kw):
        visto.update(kw)

        class P:
            pass
        return P()

    original = sem_janela._original
    sem_janela._original = falso
    try:
        anyio.run(lambda: sem_janela.abrir_sem_janela(["x"], creationflags=0))
        assert visto["creationflags"] == 0
        visto.clear()
        anyio.run(lambda: sem_janela.abrir_sem_janela(["x"]))
        assert visto["creationflags"] == sem_janela.SEM_JANELA
    finally:
        sem_janela._original = original
