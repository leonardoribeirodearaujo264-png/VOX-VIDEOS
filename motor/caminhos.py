"""Onde cada coisa fica, descoberto em tempo de execucao.

Antes os caminhos estavam escritos a mao em sete arquivos: a pasta do agente,
o FFmpeg do WinGet, as fontes, os icones. O app so rodava numa maquina -- a
de quem escreveu. Aqui tudo e derivado da PASTA DO PRODUTO ou procurado no
sistema, para a instalacao funcionar em qualquer lugar.

Regra: nenhum outro arquivo deste projeto pode conter um caminho absoluto.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# raiz = a pasta que contem motor/, backend/, frontend/...
RAIZ = Path(__file__).resolve().parent.parent

MOTOR = RAIZ / "motor"
PROJETOS = RAIZ / "projects"
PRESETS_LEGENDA = RAIZ / "presets" / "legendas"
PRESETS_APP = RAIZ / "presets"
FONTES = RAIZ / "_fontes"
ICONES = RAIZ / "_elementos" / "icones"
MODELOS = RAIZ / "_modelos"

# Fontes do sistema: variam por SO. O editor nao depende delas (as proprias
# viajam em _fontes/), mas algumas ainda sao oferecidas quando existem.
if sys.platform == "win32":
    FONTES_SISTEMA = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
                      Path(os.environ.get("LOCALAPPDATA", "")) /
                      "Microsoft" / "Windows" / "Fonts"]
elif sys.platform == "darwin":
    FONTES_SISTEMA = [Path("/System/Library/Fonts"), Path("/Library/Fonts"),
                      Path.home() / "Library" / "Fonts"]
else:
    FONTES_SISTEMA = [Path("/usr/share/fonts"), Path.home() / ".fonts"]


def fonte_do_sistema(nome: str) -> Path | None:
    """Procura um arquivo de fonte nas pastas do sistema. None se nao houver."""
    for pasta in FONTES_SISTEMA:
        try:
            cam = pasta / nome
            if cam.exists():
                return cam
        except (OSError, ValueError):
            continue
    return None


def _candidatos_ffmpeg() -> list[Path]:
    """Lugares onde o FFmpeg costuma estar, do mais provavel ao menos."""
    fora = []
    # 1. junto do produto (e assim que o instalador vai entregar)
    fora.append(RAIZ / "_ffmpeg" / "bin")
    # 2. variavel de ambiente, para quem quiser mandar
    if os.environ.get("VOX_FFMPEG_DIR"):
        fora.append(Path(os.environ["VOX_FFMPEG_DIR"]))
    # 3. instalacoes comuns no Windows
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if base.exists():
            try:
                for p in base.glob("Gyan.FFmpeg*/**/bin"):
                    fora.append(p)
            except OSError:
                pass
        fora.append(Path("C:/ffmpeg/bin"))
    return fora


def ffmpeg_dir() -> Path | None:
    """Pasta com ffmpeg/ffprobe, ou None se so houver no PATH."""
    for p in _candidatos_ffmpeg():
        exe = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
        if (p / exe).exists():
            return p
    return None


def tem_ffmpeg() -> bool:
    return ffmpeg_dir() is not None or shutil.which("ffmpeg") is not None


# Sinalizador obrigatorio em TODO subprocesso deste app no Windows.
#
# O app roda sob `pythonw.exe`, que nao tem console. Nessa situacao o
# Windows da um console NOVO a cada processo filho que for de console -- e
# ffmpeg, ffprobe e as ferramentas em Python sao todos de console. O
# resultado, visto por uma usuaria em 09/10/2026: janelas pretas pulando na
# frente do editor a cada analise de audio, miniatura ou previa.
#
# Nao aparecia em teste nenhum porque em desenvolvimento se roda com
# `python.exe`, que JA tem console: os filhos herdam o dele e nada e criado.
# So quem abre o app pelo atalho ve o problema.
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0) \
    if sys.platform == "win32" else 0


def _exe(nome: str) -> str:
    """Caminho ABSOLUTO do ffmpeg/ffprobe, com o do produto na frente.

    Chamar `"ffmpeg"` e deixar o PATH decidir e comodo e errado: o PATH da
    maquina do cliente pode ter outra build, mais velha, sem libx264 ou sem
    libass -- e a falha aparece so na hora de exportar, com uma mensagem que
    nao tem relacao aparente com a instalacao. Pior: um FFmpeg alheio pode
    entrar no meio de uma atualizacao do sistema e mudar o resultado do
    render sem ninguem tocar no app.

    Com caminho absoluto, o que roda e o que viajou no instalador. O PATH
    continua valendo so como ultimo recurso, para quem desenvolve numa
    maquina sem `_ffmpeg/`.
    """
    arq = nome + ".exe" if sys.platform == "win32" else nome
    d = ffmpeg_dir()
    if d is not None:
        cam = d / arq
        if cam.exists():
            return str(cam)
    achado = shutil.which(nome)
    if achado:
        return achado
    # Devolver o nome puro faz o subprocess estourar com FileNotFoundError,
    # que e mais honesto do que fingir que existe.
    return nome


def ffmpeg_exe() -> str:
    return _exe("ffmpeg")


def ffprobe_exe() -> str:
    return _exe("ffprobe")


def python_do_motor() -> str:
    """O interpretador que roda as ferramentas.

    Em desenvolvimento e o mesmo que roda o backend. No pacote sera o Python
    embutido, ao lado do produto.
    """
    embutido = RAIZ / "_python" / ("python.exe" if sys.platform == "win32" else "bin/python3")
    return str(embutido) if embutido.exists() else sys.executable


def ambiente() -> dict:
    """Ambiente para os subprocessos: FFmpeg no PATH e UTF-8 garantido.

    PYTHONUTF8: sem isto o Python no Windows le arquivos como cp1252 e
    corrompe acentos ao passar transcricoes entre as ferramentas.
    """
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    d = ffmpeg_dir()
    if d:
        env["PATH"] = str(d) + os.pathsep + env.get("PATH", "")
    env.setdefault("U2NET_HOME", str(MODELOS / "recorte"))
    # TEMP no cache do usuario, nao no do sistema. O FFmpeg escreve
    # arquivos intermediarios grandes ali: num C: apertado isso enche o
    # disco do sistema e derruba o render -- e o cache ja esta no disco que
    # a cliente escolheu.
    try:
        import locais
        tmp = locais.CACHE / "tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = env["TMP"] = str(tmp)
    except Exception:
        pass
    return env


def garantir_pastas() -> None:
    """Pastas do PROGRAMA. A de projetos NAO entra: ela mora na base da
    pessoa (locais.PROJETOS). Criar `projects/` aqui era o resto do tempo em
    que os projetos viviam junto do codigo -- e derrubou o CI da v1.0.5: o
    empacotar sobe o servidor de dentro do pacote para provar que ele roda,
    a pasta nascia ali, e a conferencia "nada proibido no pacote" barrava."""
    # _elementos/cache tambem NAO: o cache dos icones e locais.CACHE_ELEMENTOS,
    # na base da pessoa. Mesma historia (execucao #3: "entrou: cache").
    for p in (PRESETS_APP, FONTES, ICONES, MODELOS):
        p.mkdir(parents=True, exist_ok=True)


def diagnostico() -> dict:
    """O que existe e o que falta -- alimenta a tela de primeiro uso."""
    d = ffmpeg_dir()
    return {
        "raiz": str(RAIZ),
        "ffmpeg": str(d) if d else ("PATH" if shutil.which("ffmpeg") else None),
        "python": python_do_motor(),
        "fontes": len(list(FONTES.glob("*.ttf"))) if FONTES.exists() else 0,
        "icones": len(list(ICONES.glob("*.svg"))) if ICONES.exists() else 0,
        "presets_legenda": len(list(PRESETS_LEGENDA.glob("*.json")))
        if PRESETS_LEGENDA.exists() else 0,
        "modelo_recorte": (MODELOS / "recorte" / "models" / "u2netp" /
                           "u2netp.onnx").exists(),
        "modelo_segmentacao": (MODELOS / "selfie_segmenter.tflite").exists(),
    }
