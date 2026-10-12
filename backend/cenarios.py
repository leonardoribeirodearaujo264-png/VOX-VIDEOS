"""Troca de cenario: imagem ou video atras da pessoa recortada.

Biblioteca em `_cenarios/`: cada cenario e um arquivo `<id>.jpg` (ou .mp4)
com uma linha em `_cenarios/LICENCAS.md` -- arquivo, titulo, autor, licenca,
URL de origem e data. **So entra na lista o que tem licenca registrada E
aceita para uso comercial sem credito obrigatorio** (CC0 / dominio publico /
Unsplash / Pexels / gerado aqui). A regra e dura de proposito: o cenario vai
parar no video de um cliente, e la nao cabe linha de credito.

O modo de fundo `cenario` guarda no projeto:

    fundo = {modo: "cenario", cenario_id: "biblioteca-classica" | None,
             arquivo: "meu-escritorio.jpg" | None (relativo a midia/),
             tipo: "imagem" | "video", desfoque: px, sombra: 0..1,
             color_match: 0..1, escala, pos_x, pos_y, encaixe}

No render o cenario e UMA entrada do ffmpeg (`entrada_ffmpeg`: imagem em
`-loop 1`, video em `-stream_loop -1`) posicionada por `filtros_cenario`
(mesma conta do grafo._colocar / layout.encaixar que o preview usa),
desfocada por `gblur` com sigma 1:1 com o `blur(px)` do canvas; a sombra de
contato vem de `filtros_sombra` com os numeros de composicao.SOMBRA, que o
Palco.jsx tambem usa. Ver o relatorio da Etapa 4 para o encaixe em
grafo.montar, ao lado dos modos `cor` e `desfoque`.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))

import caminhos  # noqa: E402
import composicao as C  # noqa: E402
import layout as L  # noqa: E402

PASTA = caminhos.RAIZ / "_cenarios"
LICENCAS_MD = PASTA / "LICENCAS.md"
EXT_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}
EXT_VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
# Licencas que permitem uso comercial sem credito obrigatorio no video.
# CC BY fica de fora de proposito: exige credito onde a obra aparece.
LICENCAS_ACEITAS = {"cc0", "cc0 1.0", "public domain", "dominio publico",
                    "domínio público", "unsplash license", "pexels license",
                    "procedural (vox)", "gerado (vox)"}
NOMES = {
    "biblioteca-classica": "Biblioteca clássica",
    "estante-juridica": "Estante jurídica",
    "escritorio-lounge": "Escritório lounge",
    "sala-reuniao": "Sala de reunião",
    "parede-concreto": "Parede de concreto",
    "cidade-luzes": "Cidade à noite",
    "sala-moderna": "Sala moderna",
    "biblioteca-moderna": "Biblioteca moderna",
    "estudio-escuro": "Estúdio escuro",
    "parede-neutra": "Parede neutra",
}
PROCEDURAIS = ("estudio-escuro", "parede-neutra")
LIMITES = {"desfoque": (0.0, 40.0), "sombra": (0.0, 1.0), "color_match": (0.0, 1.0),
           "escala": (0.5, 3.0), "pos_x": (-0.5, 0.5), "pos_y": (-0.5, 0.5)}


# ----------------------------------------------------------- biblioteca -----
def ler_licencas(arquivo: Path = LICENCAS_MD) -> dict:
    """As linhas da tabela de LICENCAS.md, por id.

    Formato (uma linha por cenario, colunas separadas por `|`):
        | id | arquivo | titulo | autor | licenca | origem (URL) | data |
    Linhas que nao tem 7 colunas ou sao o cabecalho sao ignoradas.
    """
    out = {}
    try:
        texto = arquivo.read_text(encoding="utf-8")
    except OSError:
        return out
    for linha in texto.splitlines():
        if not linha.strip().startswith("|"):
            continue
        cols = [c.strip() for c in linha.strip().strip("|").split("|")]
        if len(cols) != 7 or cols[0] in ("id", "") or set(cols[0]) <= set("-: "):
            continue
        cid, arq, titulo, autor, lic, origem, data = cols
        out[cid] = {"id": cid, "arquivo": arq, "titulo": titulo, "autor": autor,
                    "licenca": lic, "origem": origem, "data": data}
    return out


def licenca_aceita(lic: str) -> bool:
    return (lic or "").strip().lower() in LICENCAS_ACEITAS


def _dimensoes_imagem(p: Path):
    from PIL import Image
    with Image.open(p) as im:
        return im.width, im.height


def listar(pasta: Path = PASTA) -> list[dict]:
    """Os cenarios utilizaveis: com arquivo presente E licenca registrada e
    aceita. Um arquivo solto na pasta sem linha em LICENCAS.md NAO aparece --
    e assim que a regra de licenca se sustenta sozinha."""
    regs = ler_licencas(pasta / "LICENCAS.md")
    out = []
    for cid in sorted(regs):
        r = regs[cid]
        arq = pasta / r["arquivo"]
        if not arq.exists() or not licenca_aceita(r["licenca"]):
            continue
        ext = arq.suffix.lower()
        tipo = "video" if ext in EXT_VIDEO else "imagem" if ext in EXT_IMAGEM else None
        if tipo is None:
            continue
        item = {"id": cid, "nome": NOMES.get(cid, cid.replace("-", " ").capitalize()),
                "arquivo": arq.name, "tipo": tipo, "titulo": r["titulo"], "autor": r["autor"],
                "licenca": r["licenca"], "origem": r["origem"], "data": r["data"],
                "largura": 0, "altura": 0}
        if tipo == "imagem":
            try:
                item["largura"], item["altura"] = _dimensoes_imagem(arq)
            except Exception:
                continue
        item["orientacao"] = "retrato" if item["altura"] > item["largura"] else "paisagem"
        out.append(item)
    return out


def caminho(cid: str, pasta: Path = PASTA) -> Path | None:
    """Caminho do arquivo de um cenario da biblioteca, ou None."""
    for c in listar(pasta):
        if c["id"] == cid:
            return pasta / c["arquivo"]
    return None


def miniatura(cid: str, largura: int = 240, pasta: Path = PASTA) -> Path:
    """JPEG pequeno do cenario para a aba Fundo, em cache em
    `<cache>/cenarios/`; refeito se o arquivo original mudar."""
    import locais
    arq = caminho(cid, pasta)
    if arq is None:
        raise FileNotFoundError("cenario \"%s\" nao esta na biblioteca" % cid)
    pasta_cache = locais.CACHE / "cenarios"
    pasta_cache.mkdir(parents=True, exist_ok=True)
    dest = pasta_cache / ("%s-%d.jpg" % (cid, largura))
    if dest.exists() and dest.stat().st_mtime >= arq.stat().st_mtime:
        return dest
    if arq.suffix.lower() in EXT_VIDEO:
        r = subprocess.run([caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                            "-ss", "0.5", "-i", str(arq), "-frames:v", "1",
                            "-vf", "scale=%d:-2" % largura, str(dest)],
                           capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
        if r.returncode != 0 or not dest.exists():
            raise RuntimeError("nao consegui tirar a miniatura do cenario %s: %s"
                               % (cid, (r.stderr or "")[-300:]))
        return dest
    from PIL import Image
    with Image.open(arq) as im:
        im = im.convert("RGB")
        im.thumbnail((largura, largura * 4))
        im.save(dest, "JPEG", quality=82, optimize=True)
    return dest


# ------------------------------------------------------------ validar -------
# O que ha em midia/ que NAO e cenario: o card da manchete (PNG gerado por
# cartao_manchete) e os WebM dos motion graphics. Em 11/10/2026 o agente
# respondeu a "poe a noticia atras de mim" com trocar_cenario(manchete_*.png):
# o card virou fundo, a pessoa ficou na frente de um retangulo branco e o
# preview parecia quebrado. O manifesto (midia/assets.json) diz o tipo.
TIPOS_QUE_NAO_SAO_CENARIO = {"manchete": "o card da manchete", "card": "um card",
                             "motion": "um motion graphics", "print": "um print de pagina"}


def nao_serve_de_cenario(pasta_projeto: Path, nome: str) -> str | None:
    """Motivo (frase) para recusar `nome` como cenario, ou None."""
    if nome.startswith("motion_") or nome.lower().endswith(".webm"):
        return ("\"%s\" e um motion graphics renderizado, nao um cenario. Para por um "
                "elemento na tela use adicionar_motion; cenario e so o ambiente atras "
                "da pessoa (biblioteca ou foto/video seu)." % nome)
    manifesto = Path(pasta_projeto) / "midia" / "assets.json"
    try:
        lista = json.loads(manifesto.read_text(encoding="utf-8")) if manifesto.exists() else []
    except ValueError:
        lista = []
    for e in lista:
        if isinstance(e, dict) and e.get("arquivo") == nome:
            tipo = str(e.get("tipo") or "")
            if tipo in TIPOS_QUE_NAO_SAO_CENARIO:
                return ("\"%s\" e %s, nao um cenario. Para mostrar a noticia use "
                        "adicionar_motion(tipo=card_noticia) ou cartao_manchete; cenario e so "
                        "o ambiente atras da pessoa (biblioteca ou uma foto/video de ambiente)."
                        % (nome, TIPOS_QUE_NAO_SAO_CENARIO[tipo]))
    return None


def validar_arquivo(p: Path) -> dict:
    """Confere que `p` e imagem ou video legivel; devolve
    {tipo, largura, altura, duracao}. ValueError diz o que esta errado."""
    p = Path(p)
    if not p.exists():
        raise ValueError("o arquivo do cenario nao existe: %s" % p.name)
    ext = p.suffix.lower()
    if ext in EXT_IMAGEM:
        try:
            w, h = _dimensoes_imagem(p)
        except Exception as e:
            raise ValueError("nao consegui ler a imagem \"%s\" (%s). Use JPG, PNG ou WebP."
                             % (p.name, e)) from None
        if w < 320 or h < 320:
            raise ValueError("a imagem \"%s\" tem %dx%d px: pequena demais para cenario "
                             "(minimo 320 px de lado; ideal 1080x1920)." % (p.name, w, h))
        return {"tipo": "imagem", "largura": w, "altura": h, "duracao": 0.0}
    if ext in EXT_VIDEO:
        r = subprocess.run([caminhos.ffprobe_exe(), "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height:format=duration",
                            "-of", "json", str(p)],
                           capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
        try:
            d = json.loads(r.stdout or "{}")
            st = (d.get("streams") or [{}])[0]
            w, h = int(st.get("width") or 0), int(st.get("height") or 0)
            dur = float((d.get("format") or {}).get("duration") or 0)
        except (ValueError, IndexError):
            w = h = 0
            dur = 0.0
        if r.returncode != 0 or not w or not h:
            raise ValueError("nao consegui ler o video \"%s\". Use MP4 (H.264) ou MOV." % p.name)
        if dur < 1.0:
            raise ValueError("o video \"%s\" tem menos de 1 s; curto demais para ficar em loop." % p.name)
        return {"tipo": "video", "largura": w, "altura": h, "duracao": dur}
    raise ValueError("\"%s\" nao e imagem nem video. Use JPG, PNG, WebP, MP4 ou MOV." % p.name)


# ------------------------------------------------------------ aplicar -------
def _limitar(nome: str, v):
    lo, hi = LIMITES[nome]
    return max(lo, min(hi, float(v)))


def aplicar(p: dict, id_ou_arquivo: str, desfoque=None, sombra=None, color_match=None,
            escala=None, pos_x=None, pos_y=None, encaixe=None,
            pasta_projeto: Path | None = None) -> dict:
    """Poe um cenario atras da pessoa. Grava em p["fundo"] e devolve o patch
    {"fundo": {...}} para o chamador aplicar/registrar.

    `id_ou_arquivo`: id da biblioteca (ver listar()) OU nome de arquivo em
    midia/ do projeto (imagem ou video; video toca em loop). Com
    `pasta_projeto` o arquivo proprio e validado de verdade.
    """
    chave = (id_ou_arquivo or "").strip()
    if not chave:
        raise ValueError("diga qual cenario: um id da biblioteca ou um arquivo enviado para midia/.")
    atual = {**C.FUNDO_PADRAO, **(p.get("fundo") or {})}
    novo = dict(atual)
    novo["modo"] = "cenario"
    bib = {c["id"]: c for c in listar()}
    if chave in bib:
        novo["cenario_id"] = chave
        novo["arquivo"] = None
        novo["tipo"] = bib[chave]["tipo"]
    else:
        nome = Path(chave).name
        if pasta_projeto is not None:
            motivo = nao_serve_de_cenario(Path(pasta_projeto), nome)
            if motivo:
                raise ValueError(motivo)
            info = validar_arquivo(Path(pasta_projeto) / "midia" / nome)
            novo["tipo"] = info["tipo"]
        else:
            ext = Path(nome).suffix.lower()
            if ext in EXT_VIDEO:
                novo["tipo"] = "video"
            elif ext in EXT_IMAGEM:
                novo["tipo"] = "imagem"
            else:
                raise ValueError(
                    "\"%s\" nao e um cenario da biblioteca (%s) nem um arquivo de "
                    "imagem/video." % (chave, ", ".join(sorted(bib)) or "vazia"))
        novo["cenario_id"] = None
        novo["arquivo"] = nome
    for nome_p, v in (("desfoque", desfoque), ("sombra", sombra), ("color_match", color_match),
                      ("escala", escala), ("pos_x", pos_x), ("pos_y", pos_y)):
        if v is not None:
            novo[nome_p] = _limitar(nome_p, v)
    if encaixe is not None:
        if encaixe not in L.MODOS:
            raise ValueError("encaixe \"%s\" nao existe; use contain, cover ou livre." % encaixe)
        novo["encaixe"] = encaixe
    elif "encaixe" not in novo or novo.get("encaixe") not in L.MODOS:
        # cenario cobre o quadro por padrao: e um fundo, nao uma manchete
        novo["encaixe"] = "cover"
    p["fundo"] = novo
    return {"fundo": novo}


def remover(p: dict) -> dict:
    """Volta ao fundo original (modo nenhum), mantendo os outros ajustes."""
    novo = {**C.FUNDO_PADRAO, **(p.get("fundo") or {}), "modo": "nenhum"}
    p["fundo"] = novo
    return {"fundo": novo}


def resolver(fundo: dict, pasta_projeto: Path | None) -> Path | None:
    """Caminho do arquivo do cenario de um `fundo` em modo cenario: da
    biblioteca (cenario_id) ou de midia/ (arquivo). None se nao existir."""
    if (fundo or {}).get("modo") != "cenario":
        return None
    if fundo.get("cenario_id"):
        return caminho(fundo["cenario_id"])
    if fundo.get("arquivo") and pasta_projeto is not None:
        cand = Path(pasta_projeto) / "midia" / fundo["arquivo"]
        return cand if cand.exists() else None
    return None


# ---------------------------------------------------------- filtergraph -----
def entrada_ffmpeg(arquivo: Path, tipo: str, fps=None) -> list[str]:
    """O `-i` do cenario: video em loop infinito, imagem como quadro fixo.
    (Os dois sao infinitos: o overlay da pessoa tem shortest=1.)"""
    if tipo == "video":
        return ["-stream_loop", "-1", "-i", str(arquivo)]
    ent = ["-loop", "1"]
    if fps:
        ent += ["-framerate", str(fps)]
    return ent + ["-i", str(arquivo)]


def filtros_cenario(i_bg: int, fundo: dict, larg: int, alt: int, fps,
                    saida: str = "bg0") -> list[str]:
    """Trechos do filter_complex que transformam a entrada `i_bg` no fundo
    `[saida]` do tamanho da tela: encaixe (cover/contain/livre + zoom +
    posicao, a MESMA conta de layout.encaixar que o Palco usa) e desfoque
    (gblur, sigma = desfoque * larg/1080, igual ao blur(px) do canvas)."""
    import grafo
    f = {**C.FUNDO_PADRAO, **(fundo or {})}
    sigma = C.sigma_desfoque(f.get("desfoque"), larg)
    extra = (",gblur=sigma=%.2f" % sigma) if sigma >= 0.3 else ""
    return grafo._colocar("%d:v" % i_bg, larg, alt, float(f.get("escala") or 1.0),
                          float(f.get("pos_x") or 0.0), float(f.get("pos_y") or 0.0),
                          fps, saida, extra, L.modo_de(f, "video"))


def filtros_sombra(fundo: dict, larg: int, alt: int, fps, rotulo_alfa: str,
                   rotulo_in: str, rotulo_out: str) -> list[str]:
    """Sombra de contato: `[rotulo_alfa]` (alfa da pessoa, cinza) borrado,
    atenuado e pintado de preto, deslocado sobre `[rotulo_in]`. Sem sombra,
    consome o alfa num nullsink e liga in -> out com null."""
    s = C.parametros_sombra((fundo or {}).get("sombra", 0), larg, alt)
    if s is None:
        return ["[%s]nullsink" % rotulo_alfa, "[%s]null[%s]" % (rotulo_in, rotulo_out)]
    return [
        "[%s]gblur=sigma=%.1f,lutyuv=y='val*%.3f'[sombra_a]" % (rotulo_alfa, s["sigma"], s["opacidade"]),
        "color=c=black:s=%dx%d:r=%s[preto]" % (larg, alt, fps),
        "[preto][sombra_a]alphamerge[sombra]",
        "[%s][sombra]overlay=%d:%d[%s]" % (rotulo_in, s["dx"], s["dy"], rotulo_out),
    ]


# ------------------------------------------------------------ procedural ----
def gerar_procedural(cid: str, destino: Path, largura: int = 1080, altura: int = 1920) -> Path:
    """Cenario gerado aqui, sem foto: gradiente, luz e textura sutil.
    Serve de reserva quando nao ha foto com licenca segura para um tema."""
    import numpy as np
    from PIL import Image, ImageFilter
    yy, xx = np.mgrid[0:altura, 0:largura].astype(np.float32)
    nx, ny = xx / largura, yy / altura
    rng = np.random.default_rng(abs(hash(cid)) % (2 ** 32))
    if cid == "estudio-escuro":
        base = np.array([26, 27, 31], np.float32)
        luz = np.exp(-(((nx - 0.5) ** 2) / 0.09 + ((ny - 0.28) ** 2) / 0.12))
        img = base[None, None, :] + luz[..., None] * np.array([54, 48, 40], np.float32)
        chao = np.clip((ny - 0.72) / 0.28, 0, 1)[..., None] * np.array([-10, -10, -8], np.float32)
        img = img + chao
    elif cid == "parede-neutra":
        base = np.array([214, 206, 194], np.float32)
        luz = np.exp(-(((nx - 0.35) ** 2) / 0.25 + ((ny - 0.2) ** 2) / 0.3))
        img = base[None, None, :] + luz[..., None] * np.array([30, 28, 24], np.float32)
        img = img - (ny[..., None] * np.array([22, 24, 26], np.float32))
    else:
        raise ValueError("nao sei gerar o cenario \"%s\"; os procedurais sao: %s"
                         % (cid, ", ".join(PROCEDURAIS)))
    # textura sutil (ruido suave) e vinheta leve nas bordas
    ruido = rng.normal(0, 1, (altura // 4, largura // 4)).astype(np.float32)
    ruido = np.array(Image.fromarray(np.clip(ruido * 40 + 128, 0, 255).astype(np.uint8))
                     .resize((largura, altura), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.2)),
                     np.float32)
    img = img + ((ruido - 128.0) / 40.0 * 2.2)[..., None]
    vinheta = 1.0 - 0.22 * np.clip(((nx - 0.5) ** 2 * 2.2 + (ny - 0.5) ** 2 * 1.2) ** 0.5 - 0.35, 0, 1) / 0.5
    img = img * vinheta[..., None]
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").save(
        destino, "JPEG", quality=86, optimize=True)
    return destino


def preparar_imagem(origem: Path, destino: Path, retrato: bool | None = None,
                    limite_kb: int = 600) -> Path:
    """Reduz uma foto da biblioteca para 1080x1920 (retrato) ou 1920x1080
    (paisagem), cobrindo e cortando o centro, em JPEG abaixo de `limite_kb`."""
    from PIL import Image, ImageOps
    with Image.open(origem) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if retrato is None:
            retrato = im.height > im.width
        alvo = (1080, 1920) if retrato else (1920, 1080)
        im = ImageOps.fit(im, alvo, Image.LANCZOS, centering=(0.5, 0.5))
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        for q in (88, 84, 80, 76, 72, 68, 64, 60):
            im.save(destino, "JPEG", quality=q, optimize=True, progressive=True)
            if destino.stat().st_size <= limite_kb * 1024:
                break
    return destino


def nome_valido(cid: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", cid or ""))
