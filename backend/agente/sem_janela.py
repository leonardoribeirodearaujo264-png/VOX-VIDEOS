"""O processo do agente sem janela de console, com ambiente minimo.

O SDK abre a CLI (node) com `anyio.open_process` sem `creationflags`. Sob
`pythonw.exe` -- que e como o app instalado roda -- o Windows cria um console
NOVO para cada filho que precisa de um, e uma janela preta com o titulo
"claude" aparecia na frente do editor a cada rodada do Editar com IA
(prints do cliente em 12/10/2026). Em desenvolvimento, com `python.exe`, o
filho herda o console do pai e ninguem ve.

As 15 chamadas de subprocesso do VOX ja passam `caminhos.SEM_JANELA`
(CREATE_NO_WINDOW). O SDK nao da como passar o flag, entao o `open_process`
do anyio e embrulhado UMA vez, no import: a CLI continua recebendo os
mesmos pipes e cwd; ganha a flag.

Desde o agente independente (12/10/2026) o embrulho faz mais duas coisas,
so para a rodada que pediu (ContextVar, entao uma rodada nao enxerga a
outra):
  * troca o ambiente herdado pelo AMBIENTE MINIMO da rodada -- o SDK funde
    o os.environ inteiro do VOX no processo do agente, e com ele iriam
    USERPROFILE, APPDATA e o PATH do sistema;
  * avisa o PID do processo aberto, para o Parar matar a arvore inteira.
"""

from __future__ import annotations

import contextvars
import subprocess
import sys

import anyio

SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

_original = anyio.open_process

# (ambiente exato ou None, funcao que recebe o pid ou None)
RODADA: contextvars.ContextVar = contextvars.ContextVar("vox_rodada_agente", default=(None, None))


async def abrir_sem_janela(command, **kw):
    """`anyio.open_process` com CREATE_NO_WINDOW no Windows (quando o
    chamador nao escolheu as flags), e com o ambiente/registro da rodada."""
    if SEM_JANELA and "creationflags" not in kw:
        kw["creationflags"] = SEM_JANELA
    ambiente, ao_abrir = RODADA.get()
    if ambiente is not None:
        kw["env"] = dict(ambiente)
    proc = await _original(command, **kw)
    if ao_abrir is not None:
        ao_abrir(proc.pid)
    return proc


def ativar() -> None:
    """Instala o embrulho. Idempotente."""
    if anyio.open_process is not abrir_sem_janela:
        anyio.open_process = abrir_sem_janela


def ativo() -> bool:
    return anyio.open_process is abrir_sem_janela


ativar()
