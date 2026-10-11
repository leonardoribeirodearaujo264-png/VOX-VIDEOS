"""Download de imagens pelo agente, com as travas que a rede exige.

O agente roda no computador do cliente e pede para baixar o que achou na
internet. Tudo que entra por aqui e dado nao confiavel, entao:

  - so http/https; nada de file://, ftp:// ou esquemas inventados;
  - o host e resolvido ANTES de conectar e cada endereco e conferido:
    loopback, rede privada, link-local, reservado e multicast sao recusados.
    Isso fecha o caminho classico de "baixa http://127.0.0.1:8000/..." e
    de hosts internos da rede do cliente;
  - redirecionamento e seguido no maximo 3 vezes e CADA destino passa pela
    mesma conferencia (um host publico pode redirecionar para um privado);
  - limite de tamanho lido em pedacos, nao pelo Content-Length (que mente);
  - o arquivo so e aceito se o Pillow conseguir abrir E verificar a imagem.
    Extensao e Content-Type nao provam nada;
  - tudo fica em `midia/` do projeto, com nome gerado por nos, e entra no
    manifesto `midia/assets.json` com fonte, URL, licenca e data.
"""

from __future__ import annotations

import io
import ipaddress
import json
import re
import socket
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

LIMITE_BYTES = 15 * 1024 * 1024
REDIRECOES = 3
TEMPO = 20
AGENTE = "VOX-Videos/agente (+imagens para edicao de video)"
FORMATOS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp", "GIF": "gif"}


class DownloadRecusado(RuntimeError):
    """Mensagem em portugues, pronta para o modelo e para a tela."""


def _enderecos(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise DownloadRecusado("nao consegui resolver o endereco %s (%s)" % (host, e))
    return sorted({i[4][0] for i in infos})


def conferir_url(url: str) -> urllib.parse.ParseResult:
    """Levanta DownloadRecusado para tudo que nao seja um host publico http(s)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https"):
        raise DownloadRecusado("so baixo por http ou https, nao por %r" % (u.scheme or url))
    if not u.hostname:
        raise DownloadRecusado("URL sem host: %s" % url)
    if u.username or u.password:
        raise DownloadRecusado("URL com usuario e senha embutidos nao e aceita")
    host = u.hostname
    if host.lower() in ("localhost",) or host.endswith(".local"):
        raise DownloadRecusado("endereco local nao e permitido: %s" % host)
    for ip in _enderecos(host):
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            raise DownloadRecusado("endereco invalido: %s" % ip)
        if (a.is_private or a.is_loopback or a.is_link_local or a.is_reserved
                or a.is_multicast or a.is_unspecified):
            raise DownloadRecusado(
                "o endereco %s resolve para %s, que e uma rede interna; "
                "o agente so pode baixar da internet publica" % (host, ip))
    return u


class _SemRedirecaoAutomatica(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None     # nos seguimos a mao, conferindo cada destino


_abridor = urllib.request.build_opener(_SemRedirecaoAutomatica)


def _baixar_bytes(url: str) -> tuple[bytes, str]:
    atual = url
    for _ in range(REDIRECOES + 1):
        conferir_url(atual)
        req = urllib.request.Request(atual, headers={"User-Agent": AGENTE,
                                                    "Accept": "image/*,*/*;q=0.5"})
        try:
            resp = _abridor.open(req, timeout=TEMPO)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                atual = urllib.parse.urljoin(atual, e.headers["Location"])
                continue
            raise DownloadRecusado("o servidor respondeu HTTP %d para %s" % (e.code, atual))
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise DownloadRecusado("nao consegui baixar %s: %s" % (atual, e))
        with resp:
            pedacos, total = [], 0
            while True:
                p = resp.read(256 * 1024)
                if not p:
                    break
                total += len(p)
                if total > LIMITE_BYTES:
                    raise DownloadRecusado(
                        "a imagem passa de %d MB; escolha outra" % (LIMITE_BYTES // 1048576))
                pedacos.append(p)
            return b"".join(pedacos), atual
    raise DownloadRecusado("redirecionamentos demais a partir de %s" % url)


def _validar_imagem(dados: bytes) -> tuple[str, int, int]:
    from PIL import Image, UnidentifiedImageError
    try:
        im = Image.open(io.BytesIO(dados))
        im.verify()                       # estrutura
        im = Image.open(io.BytesIO(dados))
        im.load()                         # pixels de verdade
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise DownloadRecusado("o arquivo baixado nao e uma imagem que eu reconheca (%s)" % e)
    fmt = (im.format or "").upper()
    if fmt not in FORMATOS:
        raise DownloadRecusado("formato %s nao e aceito (use PNG, JPEG, WEBP ou GIF)" % (fmt or "?"))
    if im.width < 64 or im.height < 64:
        raise DownloadRecusado("imagem pequena demais (%dx%d)" % (im.width, im.height))
    return FORMATOS[fmt], im.width, im.height


def _nome_seguro(nome: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (nome or "imagem").lower()).strip("-")[:40]
    return base or "imagem"


def baixar_para_projeto(pasta_projeto: Path, url: str, nome: str,
                        fonte: str = "", licenca: str = "") -> dict:
    """Baixa, valida e registra no manifesto. Devolve a entrada gravada."""
    dados, url_final = _baixar_bytes(url)
    ext, larg, alt = _validar_imagem(dados)
    midia = pasta_projeto / "midia"
    midia.mkdir(parents=True, exist_ok=True)
    base = "asset_" + _nome_seguro(nome)
    destino = midia / ("%s.%s" % (base, ext))
    k = 2
    while destino.exists():
        destino = midia / ("%s-%d.%s" % (base, k, ext)); k += 1
    destino.write_bytes(dados)

    entrada = {"arquivo": destino.name, "url": url, "url_final": url_final,
               "fonte": fonte or urllib.parse.urlparse(url_final).hostname or "",
               "licenca": licenca or "nao informada",
               "baixado_em": datetime.now().isoformat(timespec="seconds"),
               "bytes": len(dados), "largura": larg, "altura": alt}
    manifesto = midia / "assets.json"
    try:
        lista = json.loads(manifesto.read_text(encoding="utf-8")) if manifesto.exists() else []
    except ValueError:
        lista = []
    lista.append(entrada)
    manifesto.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    return entrada
