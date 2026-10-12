"""O processo do agente sem janela de console.

O SDK abre a CLI (node) com `anyio.open_process` sem `creationflags`. Sob
`pythonw.exe` -- que e como o app instalado roda -- o Windows cria um console
NOVO para cada filho que precisa de um, e uma janela preta com o titulo
"claude" aparecia na frente do editor a cada rodada do Editar com IA
(prints do cliente em 12/10/2026). Em desenvolvimento, com `python.exe`, o
filho herda o console do pai e ninguem ve.

As 15 chamadas de subprocesso do VOX ja passam `caminhos.SEM_JANELA`
(CREATE_NO_WINDOW). O SDK nao da como passar o flag, entao o `open_process`
do anyio e embrulhado UMA vez, no import: a CLI continua recebendo os
mesmos pipes, cwd e ambiente; so ganha a flag.
"""

from __future__ import annotations

import subprocess
import sys

import anyio

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

_original = anyio.open_process


async def abrir_sem_janela(command, **kw):
    """`anyio.open_process` com CREATE_NO_WINDOW no Windows (quando o
    chamador nao escolheu as flags)."""
    if SEM_JANELA and "creationflags" not in kw:
        kw["creationflags"] = SEM_JANELA
    return await _original(command, **kw)


def ativar() -> None:
    """Instala o embrulho. Idempotente."""
    if anyio.open_process is not abrir_sem_janela:
        anyio.open_process = abrir_sem_janela


def ativo() -> bool:
    return anyio.open_process is abrir_sem_janela


ativar()
