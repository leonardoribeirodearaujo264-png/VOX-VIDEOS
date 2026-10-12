"""vox fonte: baixa uma fonte do Google Fonts para a pasta do projeto.

Para copiar o estilo de uma legenda de referencia o agente precisa da fonte
mais parecida. So o Google Fonts entra (licencas OFL/Apache, livres para
video comercial), e com as mesmas travas do `vox baixar`:

  - so https e SO os hosts do Google Fonts: o CSS vem de fonts.googleapis.com
    e os arquivos de fonts.gstatic.com (inclusive depois de redirecionar);
  - cada host passa pela conferencia de rede de `agente.baixar.conferir_url`
    (nada de IP interno);
  - limite de tamanho lido em pedacos;
  - o arquivo so e aceito se for TrueType/OpenType de verdade (assinatura
    0x00010000, 'OTTO' ou 'true' e tabela de diretorio coerente).

Os arquivos vao para <trabalho>/assets/fontes/ e entram em assets/fontes.json.
O `vox montar` junta essa pasta com RAIZ/_fontes para o libass achar a fonte.
"""

from __future__ import annotations

import re
import struct
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOSTS_CSS = frozenset({"fonts.googleapis.com"})
HOSTS_ARQUIVO = frozenset({"fonts.gstatic.com"})
LIMITE_CSS = 512 * 1024
LIMITE_FONTE = 12 * 1024 * 1024
REDIRECOES = 3
TEMPO = 20
# Com um agente "simples" o Google Fonts devolve o CSS com arquivos .ttf
# (navegadores modernos recebem woff2, que o libass nao le).
AGENTE = "VOX-Videos/agente (fontes para legenda)"
ASSINATURAS = (b"\x00\x01\x00\x00", b"OTTO", b"true")
LICENCA = "OFL/Apache (Google Fonts)"


class FonteRecusada(RuntimeError):
    """Mensagem em portugues, pronta para o modelo e para a tela."""


def _conferir_rede(url: str) -> None:
    from agente import baixar
    try:
        baixar.conferir_url(url)
    except baixar.DownloadRecusado as e:
        raise FonteRecusada(str(e))


def conferir_host(url: str, hosts: frozenset) -> None:
    u = urllib.parse.urlparse(url)
    if u.scheme != "https":
        raise FonteRecusada("fonte so por https do Google Fonts, nao %r" % (u.scheme or url))
    if u.username or u.password or (u.hostname or "").lower() not in hosts:
        raise FonteRecusada("so baixo fontes do Google Fonts (%s); recusado: %s"
                            % (", ".join(sorted(hosts)), u.hostname or url))


class _SemRedirecao(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None     # seguimos a mao, conferindo cada destino


_abridor = urllib.request.build_opener(_SemRedirecao)


def _abrir(url: str):
    """Abre a URL (sem seguir redirecionamento). Devolve (codigo, location, resposta|None)."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "*/*"})
    try:
        return 200, None, _abridor.open(req, timeout=TEMPO)
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise FonteRecusada("nao consegui baixar %s: %s" % (url, e))


def buscar(url: str, hosts: frozenset, limite: int) -> bytes:
    atual = url
    for _ in range(REDIRECOES + 1):
        conferir_host(atual, hosts)
        _conferir_rede(atual)
        codigo, local, resp = _abrir(atual)
        if codigo in (301, 302, 303, 307, 308) and local:
            atual = urllib.parse.urljoin(atual, local)
            continue
        if codigo != 200 or resp is None:
            raise FonteRecusada("o Google Fonts respondeu HTTP %d para %s (nome ou peso inexistente?)"
                                % (codigo, atual))
        with resp:
            pedacos, total = [], 0
            while True:
                p = resp.read(256 * 1024)
                if not p:
                    break
                total += len(p)
                if total > limite:
                    raise FonteRecusada("o arquivo passa de %d KB" % (limite // 1024))
                pedacos.append(p)
        return b"".join(pedacos)
    raise FonteRecusada("redirecionamentos demais a partir de %s" % url)


def validar_familia(nome: str) -> str:
    nome = " ".join((nome or "").split())
    if not nome or len(nome) > 60 or not re.fullmatch(r"[A-Za-z0-9 ]+", nome):
        raise FonteRecusada("nome de fonte invalido: %r (use o nome do Google Fonts, ex.: \"Poppins\")" % nome)
    return nome


def validar_pesos(pesos) -> list[int]:
    if isinstance(pesos, str):
        pesos = [x for x in re.split(r"[,; ]+", pesos) if x]
    out = sorted({int(p) for p in (pesos or [400, 700])})
    if not out or any(p < 100 or p > 900 or p % 100 for p in out):
        raise FonteRecusada("pesos validos: 100 a 900, de 100 em 100 (ex.: 400,700,800)")
    return out


def url_css(familia: str, pesos: list[int]) -> str:
    fam = urllib.parse.quote(familia).replace("%20", "+")
    return "https://fonts.googleapis.com/css2?family=%s:wght@%s&display=swap" % (fam, ";".join(map(str, pesos)))


def ler_css(css: str) -> list[dict]:
    """Os blocos @font-face com arquivo .ttf/.otf: [{peso, estilo, url}]."""
    itens = []
    for bloco in re.findall(r"@font-face\s*{(.*?)}", css, flags=re.S):
        peso = re.search(r"font-weight:\s*(\d+)", bloco)
        estilo = re.search(r"font-style:\s*(\w+)", bloco)
        url = re.search(r"src:\s*url\(([^)]+)\)", bloco)
        if not url:
            continue
        u = url.group(1).strip("'\" ")
        if not re.search(r"\.(ttf|otf)(\?|$)", u, flags=re.I):
            continue
        itens.append({"peso": int(peso.group(1)) if peso else 400,
                      "estilo": estilo.group(1) if estilo else "normal", "url": u})
    return itens


def validar_fonte(dados: bytes) -> str:
    """TrueType/OpenType de verdade; devolve a extensao ('ttf' ou 'otf')."""
    if len(dados) < 64 or dados[:4] not in ASSINATURAS:
        raise FonteRecusada("o arquivo baixado nao e uma fonte TrueType/OpenType")
    n_tabelas = struct.unpack(">H", dados[4:6])[0]
    if not 1 <= n_tabelas <= 100 or len(dados) < 12 + 16 * n_tabelas:
        raise FonteRecusada("o arquivo baixado nao e uma fonte TrueType/OpenType valida (diretorio de tabelas)")
    return "otf" if dados[:4] == b"OTTO" else "ttf"


def baixar_familia(familia: str, pesos, destino: Path) -> list[dict]:
    """Baixa os pesos pedidos (estilo normal). Um peso que a familia nao tem
    nao derruba os outros; nenhum peso -> FonteRecusada."""
    familia = validar_familia(familia)
    pesos = validar_pesos(pesos)
    try:
        itens = ler_css(buscar(url_css(familia, pesos), HOSTS_CSS, LIMITE_CSS).decode("utf-8", "replace"))
    except FonteRecusada:
        itens = []
        for p in pesos:                     # a familia pode nao ter algum peso: tenta um a um
            try:
                itens += ler_css(buscar(url_css(familia, [p]), HOSTS_CSS, LIMITE_CSS).decode("utf-8", "replace"))
            except FonteRecusada:
                continue
    itens = [i for i in itens if i["estilo"] == "normal"]
    if not itens:
        raise FonteRecusada("o Google Fonts nao tem \"%s\" nos pesos %s (confira o nome em fonts.google.com)"
                            % (familia, ",".join(map(str, pesos))))
    destino.mkdir(parents=True, exist_ok=True)
    base = familia.replace(" ", "")
    feitos, vistos = [], set()
    for it in itens:
        if it["peso"] in vistos:
            continue                        # varios subconjuntos (latin, cyrillic...) do mesmo peso
        conferir_host(it["url"], HOSTS_ARQUIVO)
        dados = buscar(it["url"], HOSTS_ARQUIVO, LIMITE_FONTE)
        ext = validar_fonte(dados)
        arq = destino / ("%s-%d.%s" % (base, it["peso"], ext))
        arq.write_bytes(dados)
        vistos.add(it["peso"])
        feitos.append({"familia": familia, "peso": it["peso"], "arquivo": arq, "url": it["url"],
                       "bytes": len(dados)})
    return feitos
