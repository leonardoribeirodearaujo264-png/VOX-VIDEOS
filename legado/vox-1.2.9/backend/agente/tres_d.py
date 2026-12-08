"""Elementos 3D pre-renderizados (os .webm com alfa + o .json da face).

Eles moram em `_elementos/3d/<nome>-<variante>-{entrada,parado,saida}.webm`
com `<nome>-<variante>.json` ao lado. O render (grafo.py) sobrepoe os tres
clipes em sequencia e desenha o TEXTO na face plana durante o `parado`,
usando a geometria do JSON -- o .webm nao traz numero nenhum, por decisao de
projeto: o texto e do app.

Aqui ficam o catalogo, a validacao do pedido e o poster (um PNG com o texto
ja desenhado) que o preview da tela mostra no lugar do video.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import caminhos

# O instalador entrega em _elementos/3d; em desenvolvimento os renders
# saem do Blender em _motion/saida. A primeira pasta que existir vale.
_CANDIDATAS = [caminhos.RAIZ / "_elementos" / "3d", caminhos.RAIZ / "_motion" / "saida"]
PASTA = next((c for c in _CANDIDATAS if c.exists()), _CANDIDATAS[0])
FONTE_TEXTO = caminhos.FONTES / "Montserrat-ExtraBold.ttf"


def catalogo() -> list[dict]:
    fora = []
    for j in sorted(PASTA.glob("*.json")):
        try:
            d = json.loads(j.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        nome, variante = d.get("elemento"), d.get("variante")
        clipes = d.get("clipes") or {}
        if not (nome and variante and all(k in clipes for k in ("entrada", "parado", "saida"))):
            continue
        if not all((PASTA / clipes[k]["arquivo"]).exists() for k in ("entrada", "parado", "saida")):
            continue
        fora.append({
            "nome": nome, "variante": variante, "id": "%s-%s" % (nome, variante),
            "duracao_entrada": clipes["entrada"]["duracao"],
            "duracao_saida": clipes["saida"]["duracao"],
            "loop": clipes["parado"]["duracao"],
            "aceita_texto": bool(d.get("face")),
            "descricao": "%s %s, 3D, com face para texto (ex.: a data)" % (nome, variante),
        })
    return fora


def ler(id_: str) -> dict:
    j = PASTA / ("%s.json" % id_)
    if not j.exists():
        raise ValueError("elemento 3D '%s' nao existe; os disponiveis: %s"
                         % (id_, ", ".join(x["id"] for x in catalogo()) or "nenhum"))
    d = json.loads(j.read_text(encoding="utf-8"))
    d["_pasta"] = str(PASTA)
    d["id"] = id_            # o JSON traz elemento+variante; o id e o nome do arquivo
    return d


def duracao_minima(d: dict) -> float:
    c = d["clipes"]
    return float(c["entrada"]["duracao"]) + float(c["saida"]["duracao"]) + 0.5


def normalizar(pedido: dict, dur_video: float) -> dict:
    """Valida e completa um elemento 3D vindo do agente ou da tela."""
    d = ler(str(pedido.get("id") or ""))
    t0 = float(pedido.get("t0", 0)); t1 = float(pedido.get("t1", 0))
    if t1 <= t0:
        raise ValueError("t1 tem de ser maior que t0")
    minimo = duracao_minima(d)
    if t1 - t0 < minimo:
        t1 = t0 + minimo
    if dur_video and t1 > dur_video:
        t1 = dur_video
        t0 = max(0.0, t1 - minimo)
    texto = str(pedido.get("texto") or "").strip()
    if len(texto) > 12:
        raise ValueError("o texto na face cabe ate 12 caracteres (ex.: 15/03, 2026, SEX)")
    return {
        "id": pedido.get("uid") or ("e3d%d" % int(abs(hash((d["variante"], t0, t1))) % 100000)),
        "tipo": "3d", "elemento": d["id"],
        "t0": round(t0, 3), "t1": round(t1, 3), "texto": texto,
        "x": float(pedido.get("x", 0.5)), "y": float(pedido.get("y", 0.32)),
        "escala": max(0.15, min(1.0, float(pedido.get("escala", 0.42)))),
    }


# ---------------------------------------------------------------- poster ----
def poster(d: dict, texto: str, destino: Path, ffmpeg: str) -> Path:
    """PNG do primeiro quadro do `parado`, com o texto desenhado na face.

    E o que a tela mostra no preview. Nao e um render: e um retrato fiel
    o bastante para a pessoa ver onde e como o elemento fica.
    """
    from PIL import Image, ImageDraw, ImageFont
    destino.parent.mkdir(parents=True, exist_ok=True)
    quadro = destino.with_suffix(".quadro.png")
    parado = Path(d["_pasta"]) / d["clipes"]["parado"]["arquivo"]
    # libvpx-vp9 ANTES de -i, senao o alfa e descartado
    r = subprocess.run([ffmpeg, "-y", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(parado),
                        "-frames:v", "1", "-pix_fmt", "rgba", str(quadro)],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    if r.returncode != 0 or not quadro.exists():
        raise RuntimeError("nao consegui extrair o quadro do elemento 3D: %s" % (r.stderr or "")[-300:])
    im = Image.open(quadro).convert("RGBA")
    if texto:
        m = d["clipes"]["parado"]["movimento"]
        cx, cy = float(m["cx"]), float(m["cy_centro"])
        alt_face = float(m["alt"])
        tam = int(0.62 * alt_face)
        fonte = ImageFont.truetype(str(FONTE_TEXTO), tam)
        draw = ImageDraw.Draw(im)
        # centrar pela TINTA (bbox real), como o JSON manda
        l, t, r_, b = draw.textbbox((0, 0), texto, font=fonte)
        draw.text((cx - (l + r_) / 2, cy - (t + b) / 2), texto, font=fonte, fill=(20, 20, 20, 255))
    im.save(destino)
    quadro.unlink(missing_ok=True)
    return destino


# ------------------------------------------------------------- filtergraph ----
def filtros(el: dict, d: dict, janela: tuple[float, float], larg: int, alt: int,
            idx_entrada: int, idx_parado: int, idx_saida: int, rotulo_in: str,
            rotulo_out: str, n: int, fontsdir_escapado: str) -> list[str]:
    """Trechos do filter_complex que compoe UM elemento 3D sobre `rotulo_in`.

    Linha do tempo (em tempo da SAIDA): entrada em [t0, t0+de], parado em
    loop em [t0+de, t1-ds], saida em [t1-ds, t1]. O texto so existe durante
    o parado: la a face esta de frente e a geometria e um seno conhecido;
    na entrada e na saida ela gira, e o texto deformaria.
    """
    # Rotacao (`rot`), entrada/saida e flutuacao (motor/animacao.py) valem
    # para o 3D como para qualquer camada: o preview gira a caixa e anima
    # por cima dos tres <video>; aqui cada clipe recebe o mesmo tratamento,
    # com a curva continuando de um clipe para o outro (`origem`). O texto
    # da face e desenhado NO CLIPE `parado`, antes de girar, para girar e
    # escalar junto com a face -- antes era desenhado no quadro composto e
    # ficaria parado com o elemento girado.
    import animacao
    import grafo
    c = d["clipes"]
    de, ds = float(c["entrada"]["duracao"]), float(c["saida"]["duracao"])
    t0, t1 = janela
    tp0, tp1 = t0 + de, max(t0 + de, t1 - ds)
    W = int(round(el["escala"] * larg))
    s = W / float(d["largura"])
    rot = float(el.get("rot") or 0.0)
    anim = animacao.normalizar(el, "3d")
    partes = []
    atual = rotulo_in
    texto = (el.get("texto") or "").replace("\\", "").replace("'", "").replace(":", "\\:")
    etapas = [("ent", idx_entrada, t0, tp0), ("par", idx_parado, tp0, tp1), ("sai", idx_saida, tp1, t1)]
    for tag, idx, a, b in etapas:
        if b - a <= 0.01:
            continue
        rot_ = "e3d%d%s" % (n, tag)
        ex = animacao.expressoes(anim, t0, t1, larg, alt, float(el["x"]), float(el["y"]),
                                 origem=a - t0)
        cad = ["[%d:v]format=rgba" % idx, "setpts=PTS-STARTPTS", "scale=%d:%d" % (W, W)]
        if tag == "par" and texto:
            m = c["parado"]["movimento"]
            tam = int(0.62 * float(m["alt"]) * s)
            # centro da face em pixels do CLIPE (ja na escala W), com o seno
            # do loop no tempo proprio do clipe
            cy = "(%0.4f+%0.4f*sin(2*PI*t/%0.3f))*%0.5f" % (
                float(m["cy_centro"]), float(m["coef_px"]), float(m["periodo_s"]), s)
            cx = "%0.4f*%0.5f" % (float(m["cx"]), s)
            comp = float(d.get("texto", {}).get("compensacao_ffmpeg", 0.057))
            cad.append("drawtext=fontfile=%s:text='%s':fontsize=%d:fontcolor=0x141414:"
                       "x=%s-text_w/2:y=%s-text_h/2+%0.3f*%d"
                       % (fontsdir_escapado, texto, tam, cx, cy, comp, tam))
        if abs(rot) > 0.01:
            r = rot * 3.14159265 / 180.0
            cad.append("rotate=a=%.5f:c=none:ow='rotw(%.5f)':oh='roth(%.5f)'" % (r, r, r))
        partes.append(",".join(cad) + "[%s_p]" % rot_)
        partes += grafo.cadeia_alfa("%s_p" % rot_, ex["alpha_geq"], "%s_f" % rot_, rot_)
        partes.append("[%s_f]%s[%s]" % (rot_, ",".join(ex["pre"] + ["setpts=PTS+%.3f/TB" % a]), rot_))
        prox = "%s_o" % rot_
        partes.append("[%s][%s]overlay=x='%s':y='%s':enable='between(t,%.3f,%.3f)'[%s]"
                      % (atual, rot_, ex["x"], ex["y"], a, b, prox))
        atual = prox
    partes.append("[%s]null[%s]" % (atual, rotulo_out))
    return partes


def voltas_do_parado(d: dict, janela: tuple[float, float]) -> int:
    """Quantas voltas do clipe `parado` cobrem a janela [t0+entrada, t1-saida].

    Um numero FINITO de proposito. `-stream_loop -1` deixaria a entrada
    infinita, e um overlay com entrada infinita nao termina sozinho: a
    exportacao de 35 s passou de 15 minutos antes de ser interrompida
    (medido em 10/10/2026). Com N voltas, todas as entradas acabam e o
    ffmpeg fecha o arquivo quando o video principal acaba.
    """
    import math
    c = d["clipes"]
    de, ds = float(c["entrada"]["duracao"]), float(c["saida"]["duracao"])
    loop = max(0.1, float(c["parado"]["duracao"]))
    t0, t1 = janela
    parado = max(0.0, (t1 - ds) - (t0 + de))
    return max(1, int(math.ceil(parado / loop)) + 1)


def entradas_ffmpeg(d: dict, voltas: int = 1) -> list[list[str]]:
    """Os tres -i, com o decodificador que preserva o alfa. `voltas` e o
    numero de repeticoes a MAIS do `parado` (ver voltas_do_parado)."""
    p = Path(d["_pasta"]); c = d["clipes"]
    return [["-c:v", "libvpx-vp9", "-i", str(p / c["entrada"]["arquivo"])],
            ["-c:v", "libvpx-vp9", "-stream_loop", str(max(0, int(voltas) - 1)), "-i",
             str(p / c["parado"]["arquivo"])],
            ["-c:v", "libvpx-vp9", "-i", str(p / c["saida"]["arquivo"])]]


def validar_texto(t: str) -> str:
    t = (t or "").strip()
    if not re.fullmatch(r"[\w/\-\.:,% ]{0,12}", t, flags=re.UNICODE):
        raise ValueError("texto da face: ate 12 caracteres, letras, numeros e / - . :")
    return t
