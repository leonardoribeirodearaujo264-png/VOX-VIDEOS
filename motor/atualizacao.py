"""Verifica, baixa e instala uma versao nova.

As releases ficam num repositorio PUBLICO separado do codigo
(`vox-videos-releases`): o cliente baixa sem login, e o codigo-fonte segue
privado.

A regra que nao se negocia: **o instalador baixado so roda depois de a
soma SHA-256 bater**. Um executavel vindo da rede que a gente manda rodar
com os privilegios do cliente, sem conferir, e exatamente como se instala
coisa ruim na maquina de alguem. A soma vem do proprio release, publicada
pelo CI junto do arquivo.

O que sobrevive a atualizacao: projetos (ficam na pasta do usuario),
configuracao (%APPDATA%) e licenca e chave de API (cofre do Windows). O
instalador so troca a pasta do programa.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import versao

log = logging.getLogger("vox.atualizacao")

REPO = os.environ.get("VOX_REPO_RELEASES",
                      "leonardoribeirodearaujo264-png/vox-videos-releases")
API = "https://api.github.com/repos/%s/releases/latest" % REPO
TEMPO = 20


class FalhaNaAtualizacao(RuntimeError):
    """Mensagem ja em portugues, pronta para a tela."""


def _pedir(url: str, timeout: int = TEMPO) -> bytes:
    req = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json",
                      "User-Agent": "VOX-Videos/%s" % versao.VERSAO})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ultima() -> dict | None:
    """O que foi publicado por ultimo, ou None se nao der para saber.

    Falha de rede NAO e erro: o cliente pode estar sem internet, e o editor
    funciona offline. Devolver None deixa a interface simplesmente nao
    mostrar aviso nenhum.
    """
    try:
        d = json.loads(_pedir(API))
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
        log.info("nao deu para consultar atualizacao: %s", e)
        return None

    tag = (d.get("tag_name") or "").strip()
    if not tag:
        return None
    # `releases/latest` ja exclui pre-release e rascunho por definicao da
    # API; a conferencia explicita e para nunca oferecer uma versao marcada
    # como pre-release mesmo que a URL mude um dia
    if d.get("prerelease") or d.get("draft"):
        log.info("ultimo release e pre-release/rascunho (%s): nao oferecido", tag)
        return None

    exe = soma = None
    for a in d.get("assets", []):
        nome = a.get("name") or ""
        if nome.lower().endswith(".exe"):
            exe = {"nome": nome, "url": a.get("browser_download_url"),
                   "bytes": a.get("size") or 0}
        elif nome.lower().endswith(".sha256"):
            soma = a.get("browser_download_url")

    return {
        "versao": tag.lstrip("vV"),
        "nova": versao.mais_nova(tag, versao.VERSAO),
        "atual": versao.VERSAO,
        "novidades": (d.get("body") or "").strip(),
        "publicada_em": d.get("published_at"),
        "instalador": exe,
        "soma_url": soma,
        "pagina": d.get("html_url"),
    }


def _soma_publicada(url: str, nome_exe: str) -> str:
    """Le o .sha256 do release e devolve a soma do nosso .exe."""
    texto = _pedir(url).decode("utf-8", "replace")
    for linha in texto.splitlines():
        partes = linha.split()
        if not partes:
            continue
        if len(partes) == 1:
            return partes[0].strip().lower()
        if partes[-1].strip().lstrip("*") == nome_exe:
            return partes[0].strip().lower()
    raise FalhaNaAtualizacao(
        "O arquivo de verificação não menciona %s." % nome_exe)


def baixar(info: dict, destino: Path | None = None, progresso=None) -> Path:
    """Baixa o instalador e SO devolve o caminho se a soma bater.

    Se nao bater, o arquivo e APAGADO antes de levantar o erro: nao se
    deixa um executavel de origem duvidosa no disco de ninguem.
    """
    exe = info.get("instalador") or {}
    if not exe.get("url"):
        raise FalhaNaAtualizacao("Esta versão não traz instalador para baixar.")
    if not info.get("soma_url"):
        raise FalhaNaAtualizacao(
            "Esta versão não publicou a soma de verificação. "
            "Por segurança, não vou baixar.")

    esperada = _soma_publicada(info["soma_url"], exe["nome"])
    if len(esperada) != 64:
        raise FalhaNaAtualizacao("A soma publicada não tem o formato de uma "
                                 "SHA-256.")

    destino = destino or Path(tempfile.gettempdir()) / exe["nome"]
    destino.parent.mkdir(parents=True, exist_ok=True)

    h = hashlib.sha256()
    total = int(exe.get("bytes") or 0)
    lidos = 0
    req = urllib.request.Request(
        exe["url"], headers={"User-Agent": "VOX-Videos/%s" % versao.VERSAO})
    with urllib.request.urlopen(req, timeout=60) as r, \
            open(destino, "wb") as f:
        while True:
            pedaco = r.read(1024 * 256)
            if not pedaco:
                break
            f.write(pedaco)
            h.update(pedaco)
            lidos += len(pedaco)
            if progresso and total:
                progresso(min(1.0, lidos / total))

    obtida = h.hexdigest().lower()
    if obtida != esperada:
        destino.unlink(missing_ok=True)
        log.error("soma divergente: esperada %s, obtida %s", esperada, obtida)
        raise FalhaNaAtualizacao(
            "O arquivo baixado não confere com o que foi publicado. "
            "O download pode ter se corrompido, ou o arquivo foi trocado. "
            "Nada foi instalado.")

    log.info("atualizacao baixada e conferida: %s (%d bytes)",
             destino, lidos)
    return destino


def instalar(instalador: Path, silencioso: bool = False) -> None:
    """Dispara o instalador e devolve. Quem chama deve FECHAR o app.

    O instalador nao consegue substituir arquivos que o proprio app esta
    usando. Por isso ele e lancado solto (sem esperar) e a janela se fecha
    em seguida.
    """
    if not instalador.exists():
        raise FalhaNaAtualizacao("O instalador baixado sumiu do disco.")
    args = [str(instalador)]
    if silencioso:
        args += ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    subprocess.Popen(args, close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    log.info("instalador disparado: %s", instalador)
