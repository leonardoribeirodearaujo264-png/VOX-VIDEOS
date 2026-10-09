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
import shutil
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
DADOS = _do_ambiente("VOX_DIR_DADOS") or _appdata() / NOME
CACHE = _do_ambiente("VOX_DIR_CACHE") or _localappdata() / NOME
CONFIG = DADOS / "config.json"


def livre_em(p: Path) -> int:
    """Bytes livres no disco onde `p` fica (ou ficaria)."""
    alvo = Path(p)
    while not alvo.exists() and alvo != alvo.parent:
        alvo = alvo.parent
    try:
        return shutil.disk_usage(alvo).free
    except OSError:
        return 0


# Video ocupa muito: abaixo disto a pasta nao serve para trabalhar.
MINIMO_RECOMENDADO = 20 * 1024 ** 3


def sugestao_projetos() -> Path:
    """Onde propor que os projetos fiquem, na primeira abertura.

    Duas regras, as duas aprendidas doendo:

    FORA do OneDrive. `Documentos` costuma estar redirecionado para dentro
    dele (e esta, nesta maquina), e ai cada exportacao de 50 MB vira
    upload sem o cliente ter pedido.

    NUM DISCO COM ESPACO. A primeira versao sugeria sempre o perfil do
    usuario, no C:. Medido em 09/10/2026 nesta maquina: C: com 0,1 GB
    livre e D: com 202 GB -- a migracao estourou com `WinError 112,
    espaco insuficiente` em 6 dos 8 projetos. Sugerir a pasta certa e
    melhor do que explicar o erro depois.
    """
    perfil = Path(os.environ.get("USERPROFILE") or Path.home())
    candidatas = [perfil / NOME]

    if sys.platform == "win32":
        for letra in "DEFGHIJ":
            raiz = Path("%s:/" % letra)
            if raiz.exists():
                candidatas.append(raiz / NOME)

    # a que tiver mais espaco ganha, desde que passe do minimo
    melhor, espaco = candidatas[0], livre_em(candidatas[0])
    for c in candidatas[1:]:
        e = livre_em(c)
        if e > espaco:
            melhor, espaco = c, e
    if livre_em(candidatas[0]) >= MINIMO_RECOMENDADO:
        return candidatas[0]      # o perfil basta: e o lugar mais familiar
    return melhor


def dentro_do_onedrive(p: Path) -> bool:
    try:
        partes = [x.lower() for x in Path(p).resolve().parts]
    except OSError:
        partes = [x.lower() for x in Path(p).parts]
    if any("onedrive" in x for x in partes):
        return True
    for chave in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        raiz = os.environ.get(chave)
        if raiz:
            try:
                Path(p).resolve().relative_to(Path(raiz).resolve())
                return True
            except (ValueError, OSError):
                continue
    return False


def _ler_config() -> dict:
    try:
        import json
        d = json.loads(CONFIG.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_config(novo: dict) -> None:
    import json
    d = _ler_config()
    d.update(novo)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(CONFIG)


def configurado() -> bool:
    """O cliente ja escolheu onde guardar os projetos?"""
    if _do_ambiente("VOX_DIR_PROJETOS"):
        return True
    return bool(_ler_config().get("projetos"))


def pasta_projetos() -> Path:
    forcado = _do_ambiente("VOX_DIR_PROJETOS")
    if forcado:
        return forcado
    escolhido = _ler_config().get("projetos")
    if escolhido:
        return Path(escolhido)
    return sugestao_projetos()


def definir_projetos(p: Path) -> Path:
    """Grava a escolha e devolve a pasta, ja criada."""
    global PROJETOS
    p = Path(p).expanduser()
    p.mkdir(parents=True, exist_ok=True)
    gravar_config({"projetos": str(p)})
    PROJETOS = p
    return p


PROJETOS = pasta_projetos()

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
