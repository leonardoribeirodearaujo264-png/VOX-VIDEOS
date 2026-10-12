"""Resultados de pesquisa como CARDS na tela, numerados, com miniatura.

O agente pesquisa com `WebSearch`/`WebFetch` (ferramentas do SDK, que so
devolvem texto para ele). Para a pessoa ESCOLHER ("usa a segunda"), a lista
precisa aparecer no chat com miniatura, titulo, veiculo, data e link. E o
que `mostrar_resultados` (mcp_vox) faz por este modulo: valida cada item,
baixa a imagem de capa (og:image) com as mesmas travas de `baixar.py`
(so http/https, nunca rede interna, limite de tamanho, imagem de verdade),
guarda uma miniatura pequena em <projeto>/agente/miniaturas/ e devolve a
lista pronta para o evento SSE `resultados`.

Sem miniatura nao e erro: o card sai sem imagem e o motivo vai para o log.
A pessoa nunca ve uma lista vazia por causa de uma capa que nao baixou.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import html
import io
import logging
import re
import urllib.parse
from datetime import datetime
from pathlib import Path

from agente import baixar as _baixar

MAX_ITENS = 8
LARGURA_MINIATURA = 360
TEMPO_MINIATURA_S = 12
registro = logging.getLogger("vox.agente.pesquisa")

_META = re.compile(r'<meta\s+[^>]*?(?:property|name)\s*=\s*["\'](?:og:image|twitter:image(?::src)?)["\'][^>]*?'
                   r'content\s*=\s*["\']([^"\']+)["\']', re.I)
_META_INV = re.compile(r'<meta\s+[^>]*?content\s*=\s*["\']([^"\']+)["\'][^>]*?'
                       r'(?:property|name)\s*=\s*["\'](?:og:image|twitter:image(?::src)?)["\']', re.I)


def pasta_miniaturas(pasta_projeto: Path) -> Path:
    p = Path(pasta_projeto) / "agente" / "miniaturas"
    p.mkdir(parents=True, exist_ok=True)
    return p


def imagem_de_capa(html_pagina: str, url: str) -> str | None:
    """A URL da imagem de capa (og:image / twitter:image), absoluta."""
    m = _META.search(html_pagina or "") or _META_INV.search(html_pagina or "")
    if not m:
        return None
    cand = html.unescape(m.group(1).strip())
    if not cand:
        return None
    return urllib.parse.urljoin(url, cand)


def _miniatura(pasta_projeto: Path, url: str) -> str | None:
    """Baixa a capa de `url` e guarda uma miniatura; nome do arquivo ou None."""
    import noticia
    nome = "m_%s.jpg" % hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    destino = pasta_miniaturas(pasta_projeto) / nome
    if destino.exists():
        return nome
    try:
        _baixar.conferir_url(url)
        status, pagina = noticia.baixar_pagina_cacheada(url) if hasattr(noticia, "baixar_pagina_cacheada") \
            else noticia.baixar_pagina(url)
        capa = imagem_de_capa(pagina, url)
        if not capa:
            registro.info("sem og:image em %s", url)
            return None
        dados, _ = _baixar._baixar_bytes(capa)
        _baixar._validar_imagem(dados)
        from PIL import Image
        im = Image.open(io.BytesIO(dados)).convert("RGB")
        if im.width > LARGURA_MINIATURA:
            im = im.resize((LARGURA_MINIATURA, max(1, round(im.height * LARGURA_MINIATURA / im.width))))
        im.save(destino, "JPEG", quality=82)
        return nome
    except Exception as e:  # noqa: BLE001 -- qualquer falha vira log; o card sai sem capa
        registro.warning("miniatura de %s falhou: %s", url, e)
        return None


def validar_itens(itens) -> list[dict]:
    """Os itens que o modelo mandou, limpos e numerados. ValueError se nao ha nenhum valido."""
    fora = []
    for it in (itens or [])[:MAX_ITENS]:
        if not isinstance(it, dict):
            continue
        url = str(it.get("url") or "").strip()
        titulo = str(it.get("titulo") or "").strip()
        if not url or not titulo:
            continue
        u = urllib.parse.urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            continue
        fora.append({"n": len(fora) + 1, "titulo": titulo[:160], "url": url,
                     "veiculo": str(it.get("veiculo") or u.hostname.replace("www.", ""))[:60],
                     "data": str(it.get("data") or "")[:20],
                     "resumo": str(it.get("resumo") or "")[:240]})
    if not fora:
        raise ValueError("nenhum resultado valido: cada item precisa de titulo e url http(s)")
    return fora


def montar(pasta_projeto: Path, consulta: str, itens, com_miniaturas: bool = True) -> dict:
    """{consulta, itens:[{n, titulo, url, veiculo, data, resumo, miniatura}]}."""
    lista = validar_itens(itens)
    if com_miniaturas:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(_miniatura, pasta_projeto, it["url"]): it for it in lista}
            for f in concurrent.futures.as_completed(futs, timeout=TEMPO_MINIATURA_S * 2):
                try:
                    futs[f]["miniatura"] = f.result()
                except Exception as e:  # noqa: BLE001
                    registro.warning("miniatura: %s", e)
                    futs[f]["miniatura"] = None
    for it in lista:
        it.setdefault("miniatura", None)
    return {"consulta": (consulta or "").strip()[:200], "itens": lista,
            "em": datetime.now().isoformat(timespec="seconds")}


def texto_para_o_modelo(r: dict) -> str:
    """O que volta para o modelo: a lista numerada, para ele lembrar os numeros."""
    linhas = ["%d resultado(s) mostrados na tela, numerados. A pessoa pode escolher pelo numero:" % len(r["itens"])]
    for it in r["itens"]:
        linhas.append("%d. %s -- %s%s -- %s" % (it["n"], it["titulo"], it["veiculo"],
                                                 (" (%s)" % it["data"]) if it["data"] else "", it["url"]))
    return "\n".join(linhas)
