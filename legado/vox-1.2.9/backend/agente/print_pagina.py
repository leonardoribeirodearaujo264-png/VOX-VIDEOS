"""Print da manchete: o bloco do titulo de uma pagina, como imagem do projeto.

"Tira um print da manchete e poe com moldura": o print e feito pelo
chrome-headless-shell que o Remotion instala (sem navegador extra), por
`_agente/print_pagina.mjs` (CDP pelo WebSocket nativo do Node). O PNG vai
para midia/ e entra no manifesto (tipo "print", url, dominio, titulo lido
na pagina). A moldura e o CardNoticia na variante `print`
(adicionar_motion/cartao_manchete com `imagem`).

Travas, as mesmas do download de imagem: so http/https, nunca rede interna
(`baixar.conferir_url`), tempo limite do processo, PNG conferido antes de
entrar, tamanho maximo.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.parse
from datetime import datetime
from pathlib import Path

import caminhos
import remotion
from agente import baixar as _baixar

SCRIPT = caminhos.RAIZ / "_agente" / "print_pagina.mjs"
TEMPO_S = 60
PNG_MAX_BYTES = 8 * 1024 * 1024


class PrintRecusado(RuntimeError):
    pass


def _executar_node(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Separado para o teste trocar por um duble (o chrome nao roda no CI)."""
    # o ambiente INTEIRO mais o PATH do Node: so o PATH derruba o node.exe
    # (sem SYSTEMROOT nem TEMP ele morre em AES_cbc_encrypt, medido em 12/10)
    env = {**os.environ, **(remotion._env_node() if hasattr(remotion, "_env_node") else {})}
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=caminhos.SEM_JANELA, env=env)


def capturar(pasta_projeto: Path, url: str, largura: int = 1200) -> dict:
    """Grava midia/print_<hash>.png e registra no manifesto. Devolve a entrada."""
    u = _baixar.conferir_url(url)
    node, chrome = remotion._node(), remotion._chrome()
    if not node or not chrome:
        raise PrintRecusado("o print da pagina precisa do motion graphics (Remotion) instalado: "
                            "Configuracao > Motion graphics > Baixar e instalar.")
    midia = Path(pasta_projeto) / "midia"
    midia.mkdir(parents=True, exist_ok=True)
    nome = "print_%s.png" % hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    destino = midia / nome
    try:
        r = _executar_node([str(node), str(SCRIPT), str(chrome), url, str(destino), str(int(largura))],
                           timeout=TEMPO_S)
    except subprocess.TimeoutExpired:
        raise PrintRecusado("a pagina demorou demais para abrir (%d s): tente outra fonte da noticia" % TEMPO_S)
    linha = (r.stdout or "").strip().splitlines()
    try:
        info = json.loads(linha[-1]) if linha else {}
    except ValueError:
        info = {}
    if r.returncode != 0 or info.get("erro") or not destino.exists():
        raise PrintRecusado("nao consegui tirar o print de %s: %s" % (
            u.hostname, info.get("erro") or (r.stderr or "").strip()[-200:] or "sem detalhe"))
    dados = destino.read_bytes()
    if len(dados) > PNG_MAX_BYTES:
        destino.unlink(missing_ok=True)
        raise PrintRecusado("o print saiu grande demais (%.1f MB)" % (len(dados) / 1048576))
    try:
        ext, larg, alt = _baixar._validar_imagem(dados)
    except _baixar.DownloadRecusado as e:
        destino.unlink(missing_ok=True)
        raise PrintRecusado("o print nao e uma imagem valida: %s" % e)
    entrada = {"arquivo": nome, "tipo": "print", "url": url, "dominio": (u.hostname or "").replace("www.", ""),
               "titulo": str(info.get("titulo") or "")[:200], "largura": larg, "altura": alt,
               "capturado_em": datetime.now().isoformat(timespec="seconds")}
    import noticia
    noticia.registrar(Path(pasta_projeto), entrada)
    return entrada


def dominio(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").replace("www.", "")
