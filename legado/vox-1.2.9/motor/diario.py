"""Log em arquivo, para o suporte ter o que ler quando algo falha.

Ate aqui o unico registro do app era o que aparecia no console -- e o
objetivo desta versao e justamente nao ter console nenhum. Sem isto, uma
falha na maquina do cliente nao deixa rastro.

O arquivo fica em %LOCALAPPDATA%\\VOX Videos\\log\\vox.log e o caminho dele
aparece no "Copiar diagnostico", para o cliente so precisar mandar o texto.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path

import locais

_pronto = False


def iniciar(nivel: int = logging.INFO) -> Path:
    """Liga o log. Pode ser chamado varias vezes sem duplicar linha."""
    global _pronto
    if _pronto:
        return locais.LOG

    locais.LOG.parent.mkdir(parents=True, exist_ok=True)
    raiz = logging.getLogger()
    raiz.setLevel(nivel)

    # Rotaciona: um cliente que use o editor todo dia por um ano nao pode
    # acabar com um log de varios GB dentro do LOCALAPPDATA.
    h = logging.handlers.RotatingFileHandler(
        locais.LOG, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)-16s %(message)s",
        datefmt="%d/%m %H:%M:%S"))
    raiz.addHandler(h)

    # Em desenvolvimento ainda e util ver no terminal; com pythonw.exe nao
    # ha stderr e este handler e simplesmente ignorado.
    #
    # O console do Windows responde em cp1252. Um nome de arquivo vindo de
    # iPhone traz acento COMBINANTE (́), que o cp1252 nao representa:
    # o handler estourava UnicodeEncodeError dentro do proprio logging, e
    # isso derrubava a inicializacao inteira do app. Medido em 09/10/2026 --
    # o editor nao abria, e a causa nao tinha nenhuma relacao aparente com
    # texto. Forcar UTF-8 com `errors="replace"` resolve: na pior hipotese
    # um caractere sai trocado no terminal, e nunca mais derruba nada.
    if sys.stderr is not None:
        try:
            fluxo = sys.stderr
            if hasattr(fluxo, "reconfigure"):
                fluxo.reconfigure(encoding="utf-8", errors="replace")
            c = logging.StreamHandler(fluxo)
            c.setFormatter(logging.Formatter("%(levelname)-7s %(message)s"))
            raiz.addHandler(c)
        except (ValueError, OSError):
            pass

    _pronto = True
    logging.getLogger("vox").info("log iniciado em %s", locais.LOG)
    return locais.LOG


def ler_fim(linhas: int = 60) -> str:
    """As ultimas linhas do log, para o botao Copiar diagnostico."""
    try:
        t = locais.LOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "(sem log)"
    return "\n".join(t.splitlines()[-linhas:])
