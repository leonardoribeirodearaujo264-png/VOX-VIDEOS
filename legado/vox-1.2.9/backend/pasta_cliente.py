"""A pasta do cliente: o video exportado tambem vai para a Area de Trabalho.

`renders/final.mp4` fica dentro do projeto (D:\\VOX Videos\\Projetos\\...), um
lugar que o cliente nao procura. Depois de cada exportacao o VOX copia o
arquivo para <Area de Trabalho>\\VOX Exportados\\<nome>.mp4 e mostra o caminho.
A copia e so de conveniencia: se falhar, a exportacao continua valida.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

NOME_PASTA = "VOX Exportados"
RESERVADOS = {"CON", "PRN", "AUX", "NUL", *("COM%d" % i for i in range(1, 10)), *("LPT%d" % i for i in range(1, 10))}


def area_de_trabalho() -> Path:
    """A Area de Trabalho de verdade (pode estar no OneDrive ou em outro disco)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD),
                            ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

            # FOLDERID_Desktop = B4BFCC3A-DB2C-424C-B029-7FE99A87C641
            fid = GUID(0xB4BFCC3A, 0xDB2C, 0x424C,
                       (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))
            ponteiro = ctypes.c_wchar_p()
            r = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(ponteiro))
            if r == 0 and ponteiro.value:
                caminho = Path(ponteiro.value)
                ctypes.windll.ole32.CoTaskMemFree(ponteiro)
                return caminho
        except Exception:  # noqa: BLE001 -- cai no caminho comum abaixo
            pass
    return Path(os.path.expanduser("~")) / "Desktop"


def nome_seguro(texto: str, padrao: str = "video") -> str:
    limpo = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(texto or "")).strip(" .")
    limpo = re.sub(r"\s+", " ", limpo)[:80] or padrao
    # nomes reservados do Windows (CON, NUL, COM1...) nao viram arquivo
    return limpo + "_" if limpo.split(".")[0].upper() in RESERVADOS else limpo


def copiar(origem: Path, projeto: str, versao: str | None = None, base: Path | None = None) -> Path | None:
    """Copia `origem` para a pasta do cliente. Devolve o destino, ou None se nao deu
    (sem permissao, disco cheio, pasta bloqueada). Nunca sobrescreve outro video:
    ja existindo o nome, o novo ganha " (2)", " (3)"..."""
    try:
        pasta = Path(base) if base is not None else area_de_trabalho() / NOME_PASTA
        pasta.mkdir(parents=True, exist_ok=True)
        nome = nome_seguro(projeto) + ("-%s" % nome_seguro(versao) if versao else "")
        destino = pasta / (nome + ".mp4")
        n = 2
        while destino.exists():
            destino = pasta / ("%s (%d).mp4" % (nome, n))
            n += 1
        tmp = destino.with_name(destino.name + ".parte")
        try:
            shutil.copy2(origem, tmp)
            os.replace(tmp, destino)
        finally:
            tmp.unlink(missing_ok=True)          # disco cheio ou falha: nada pela metade na Area de Trabalho
        return destino
    except OSError:
        return None
