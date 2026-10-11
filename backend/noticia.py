"""Noticia real, com fonte conferida.

Antes de um cartao de manchete entrar no video, a URL e aberta e o titulo
e procurado no texto da pagina: manchete que a pagina nao contem nao
entra. O cartao mostra titulo, veiculo e data (honestidade na tela) e o
manifesto `midia/assets.json` guarda URL, veiculo, data e quando foi
conferida.
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

LIMITE_BYTES = 2_500_000
TEMPO_S = 12
PALAVRAS_MINIMAS = 0.5          # fracao das palavras do titulo que tem de estar na pagina


class NoticiaNaoConfere(ValueError):
    pass


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def _palavras(titulo: str) -> list[str]:
    fora = [w for w in _norm(titulo).split() if len(w) > 3]
    return fora or _norm(titulo).split()


def _texto_da_pagina(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html)
    html = re.sub(r"(?s)<!--.*?-->", " ", html)
    txt = re.sub(r"(?s)<[^>]+>", " ", html)
    txt = (txt.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
           .replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">"))
    return re.sub(r"\s+", " ", txt)


def baixar_pagina(url: str) -> tuple[int, str]:
    """(status, texto) -- GET com limite de tamanho e tempo; so http/https."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.netloc:
        raise NoticiaNaoConfere("a URL da noticia tem de ser http(s): %r" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (VOX Videos; conferencia de fonte)",
                                               "Accept-Language": "pt-BR,pt;q=0.9"})
    with urllib.request.urlopen(req, timeout=TEMPO_S) as r:
        dados = r.read(LIMITE_BYTES)
        status = getattr(r, "status", 200)
    for enc in ("utf-8", "latin-1"):
        try:
            return status, dados.decode(enc)
        except UnicodeDecodeError:
            continue
    return status, dados.decode("utf-8", "replace")


def conferir(url: str, titulo: str, baixar=None) -> dict:
    """Abre a pagina e procura o titulo. Devolve {ok, fracao, dominio,
    titulo_da_pagina}; levanta NoticiaNaoConfere quando nao bate.
    `baixar` resolve na chamada (os testes trocam baixar_pagina por um duble)."""
    if not (titulo or "").strip():
        raise NoticiaNaoConfere("titulo vazio")
    try:
        status, html = (baixar or baixar_pagina)(url)
    except NoticiaNaoConfere:
        raise
    except Exception as e:
        raise NoticiaNaoConfere("nao consegui abrir a pagina da noticia (%s): %s" % (url, e))
    if status != 200:
        raise NoticiaNaoConfere("a pagina da noticia respondeu %s" % status)
    texto = _norm(_texto_da_pagina(html))
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    titulo_pag = re.sub(r"\s+", " ", m.group(1)).strip()[:160] if m else ""
    pal = _palavras(titulo)
    achadas = sum(1 for w in pal if w in texto)
    fr = achadas / max(1, len(pal))
    if fr < PALAVRAS_MINIMAS:
        raise NoticiaNaoConfere("a pagina %s nao contem a manchete informada (so %d de %d palavras do titulo "
                                "aparecem nela). Nao invente manchete: use o titulo como esta na pagina ou avise "
                                "que nao achou noticia confiavel." % (urllib.parse.urlparse(url).netloc, achadas, len(pal)))
    return {"ok": True, "fracao": round(fr, 2), "dominio": urllib.parse.urlparse(url).netloc,
            "titulo_da_pagina": titulo_pag}


def validar_data(data: str | None) -> str:
    """'2026-10-07', '07/10/2026' -> '07/10/2026'; vazio -> ''."""
    s = (data or "").strip()
    if not s:
        return ""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return "%s/%s/%s" % (m.group(3), m.group(2), m.group(1))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return "%02d/%02d/%s" % (int(m.group(1)), int(m.group(2)), m.group(3))
    raise NoticiaNaoConfere("data da noticia em formato desconhecido: %r (use AAAA-MM-DD)" % data)


def desenhar_cartao(pasta: Path, titulo: str, veiculo: str, data: str, url: str,
                    tema: dict | None = None) -> str:
    """PNG 1000x360: titulo grande, 'VEICULO · data' e o dominio. Cores do tema."""
    from PIL import Image, ImageDraw, ImageFont
    import caminhos
    titulo = (titulo or "").strip()
    if not titulo or len(titulo) > 90:
        raise ValueError("titulo da manchete: de 1 a 90 caracteres")
    veiculo = (veiculo or "").strip()[:40] or "fonte nao informada"
    tema = tema or {}
    destaque = _rgb(tema.get("cor_destaque") or "FFD60A")
    f_t = ImageFont.truetype(str(caminhos.FONTES / "Montserrat-ExtraBold.ttf"), 52)
    f_f = ImageFont.truetype(str(caminhos.FONTES / "Inter.ttf"), 28)
    W, H = 1000, 360
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, W, H), radius=28, fill=(12, 12, 16, 222))
    d.rectangle((0, 0, 14, H), fill=(*destaque, 255))
    palavras, linhas, atual = titulo.split(), [], ""
    for w in palavras:
        teste = (atual + " " + w).strip()
        if d.textlength(teste, font=f_t) > W - 80 and atual:
            linhas.append(atual); atual = w
        else:
            atual = teste
    if atual:
        linhas.append(atual)
    linhas = linhas[:3]
    y = 30
    for l in linhas:
        d.text((44, y), l, font=f_t, fill=(255, 255, 255, 255)); y += 64
    rodape = veiculo.upper() + (" · " + data if data else "")
    d.text((44, H - 64), rodape, font=f_f, fill=(*destaque, 255))
    dom = urllib.parse.urlparse(url or "").netloc.replace("www.", "")
    if dom:
        d.text((W - 44 - d.textlength(dom, font=f_f), H - 64), dom, font=f_f, fill=(200, 200, 200, 230))
    (pasta / "midia").mkdir(parents=True, exist_ok=True)
    nome = "manchete_%s.png" % uuid.uuid4().hex[:6]
    im.save(pasta / "midia" / nome)
    registrar(pasta, {"arquivo": nome, "tipo": "manchete", "titulo": titulo, "veiculo": veiculo, "data": data,
                      "url": url, "fonte": veiculo, "conferida_em": datetime.now().isoformat(timespec="seconds")})
    return nome


FAIXA_PROPORCAO = 110 / 1080.0


def desenhar_faixa(pasta: Path, texto: str, cor_fundo: str, cor_texto: str = "FFFFFF") -> str:
    """Faixa de abertura (ex.: URGENTE): 1080x110, fundo na cor do tema,
    texto condensado em caixa alta. Vai como elemento de imagem."""
    from PIL import Image, ImageDraw, ImageFont
    import caminhos
    W, H = 1080, 110
    im = Image.new("RGBA", (W, H), (*_rgb(cor_fundo), 240))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(caminhos.FONTES / "Anton.ttf"), 76)
    t = (texto or "").strip().upper()[:28]
    tw = d.textlength(t, font=f)
    d.text(((W - tw) / 2, 12), t, font=f, fill=(*_rgb(cor_texto), 255))
    # listras diagonais nas pontas, como faixa de plantao
    for x0 in range(0, 120, 24):
        d.polygon([(x0, 0), (x0 + 12, 0), (x0 - 40 + 12, H), (x0 - 40, H)], fill=(0, 0, 0, 70))
        d.polygon([(W - x0, 0), (W - x0 - 12, 0), (W - x0 + 40 - 12, H), (W - x0 + 40, H)], fill=(0, 0, 0, 70))
    (pasta / "midia").mkdir(parents=True, exist_ok=True)
    nome = "faixa_%s.png" % uuid.uuid4().hex[:6]
    im.save(pasta / "midia" / nome)
    return nome


def _rgb(c: str) -> tuple[int, int, int]:
    s = str(c or "FFD60A").replace("#", "")
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return (255, 214, 10)


def registrar(pasta: Path, entrada: dict) -> None:
    manifesto = pasta / "midia" / "assets.json"
    try:
        lista = json.loads(manifesto.read_text(encoding="utf-8")) if manifesto.exists() else []
    except ValueError:
        lista = []
    lista.append(entrada)
    manifesto.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
