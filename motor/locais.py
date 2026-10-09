"""Onde os dados do USUARIO ficam -- fora da pasta do programa.

Ate aqui tudo morava junto do executavel: projetos em `projects/`, cache em
`_elementos/cache/`, licenca no cofre do sistema. Isso tem tres problemas
que so aparecem quando o produto e instalado de verdade:

1. Uma atualizacao que substitua a pasta do programa leva o trabalho do
   cliente junto.
2. `C:\\Program Files` nao e gravavel sem administrador. Mesmo instalando por
   usuario, gravar video dentro da pasta do programa e pedir problema com
   antivirus e com backup.
3. O cliente nao acha os proprios projetos. Eles ficavam enterrados numa
   subpasta tecnica.

A divisao segue o que o Windows espera:

    Documentos\\VOX Videos\\Projetos   trabalho do cliente, visivel e grande
    %APPDATA%\\VOX Videos             configuracao e licenca, pequeno, sincroniza
    %LOCALAPPDATA%\\VOX Videos        cache, proxies, miniaturas e log

Proxy e miniatura ficam no cache, e nao junto do projeto, de proposito: sao
derivados: podem ser refeitos a qualquer momento a partir do video original,
e nao tem por que ocupar o backup do cliente nem viajar se ele copiar a
pasta de projetos para outro computador.

As tres pastas aceitam troca por variavel de ambiente. E o que permite
testar caminho com acento e espaco sem criar usuario novo no Windows, e o
que o teste de migracao usa para nao encostar nos dados de verdade.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import sys
from pathlib import Path

NOME = "VOX Videos"

# {FDD39AD0-238F-46AF-ADB4-6C85480369C7} = Documentos do usuario
_FOLDERID_DOCUMENTS = "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"


def _pasta_conhecida(guid: str) -> Path | None:
    """Pergunta ao Windows onde fica a pasta, em vez de montar o caminho.

    `USERPROFILE\\Documents` erra em duas situacoes comuns: quando o idioma
    do sistema nao e ingles (aqui e "Documentos") e quando o OneDrive
    redireciona a pasta para dentro dele -- que e o caso desta maquina. A
    API devolve o lugar de verdade.
    """
    if sys.platform != "win32":
        return None
    try:
        from ctypes import windll, wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", ctypes.c_byte * 8)]

        g = GUID()
        if windll.ole32.CLSIDFromString(ctypes.c_wchar_p(guid),
                                        ctypes.byref(g)) != 0:
            return None
        saida = ctypes.c_wchar_p()
        if windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(g), 0, None, ctypes.byref(saida)) != 0:
            return None
        try:
            return Path(saida.value)
        finally:
            windll.ole32.CoTaskMemFree(saida)
    except Exception:
        return None


def _do_ambiente(chave: str) -> Path | None:
    v = (os.environ.get(chave) or "").strip()
    return Path(v) if v else None


def _documentos() -> Path:
    p = _pasta_conhecida(_FOLDERID_DOCUMENTS)
    if p and p.exists():
        return p
    perfil = Path(os.environ.get("USERPROFILE") or Path.home())
    for nome in ("Documentos", "Documents"):
        if (perfil / nome).exists():
            return perfil / nome
    return perfil


def _appdata() -> Path:
    v = os.environ.get("APPDATA")
    return Path(v) if v else Path.home() / ".config"


def _localappdata() -> Path:
    v = os.environ.get("LOCALAPPDATA")
    return Path(v) if v else Path.home() / ".cache"


# ------------------------------------------------------------ as pastas ----
PROJETOS = (_do_ambiente("VOX_DIR_PROJETOS")
            or _documentos() / NOME / "Projetos")
DADOS = _do_ambiente("VOX_DIR_DADOS") or _appdata() / NOME
CACHE = _do_ambiente("VOX_DIR_CACHE") or _localappdata() / NOME

LOG = CACHE / "log" / "vox.log"
CACHE_ELEMENTOS = CACHE / "elementos"
MIGRACAO = DADOS / "migracao.json"


def garantir() -> None:
    for p in (PROJETOS, DADOS, CACHE, CACHE_ELEMENTOS, LOG.parent):
        p.mkdir(parents=True, exist_ok=True)


def cache_do_projeto(pid: str) -> Path:
    """Pasta de derivados de um projeto: proxy, miniaturas, previas."""
    p = CACHE / "projetos" / pid
    p.mkdir(parents=True, exist_ok=True)
    return p


def resumo() -> dict:
    return {
        "projetos": str(PROJETOS),
        "dados": str(DADOS),
        "cache": str(CACHE),
        "log": str(LOG),
    }
