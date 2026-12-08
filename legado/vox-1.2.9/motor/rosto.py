"""Trilha de rosto: onde esta a cara da pessoa em cada instante do video.

Para que serve: o layout inteligente (motor/arranjo.py) nao poe titulo,
cartao, icone, 3D ou motion em cima do rosto. Para isso precisa saber ONDE
o rosto esta -- e ele se mexe. Aqui o video e amostrado a AMOSTRAS_POR_S
quadros por segundo, reduzido a LARGURA_ANALISE px de largura, e cada
quadro passa pelo YuNet (OpenCV Zoo, MIT, 232 kB, `_modelos/rosto/`), que
roda no OpenCV que ja vai no instalador. Entre amostras a caixa e
interpolada; buracos curtos (ate 1 s) sao preenchidos com a caixa vizinha,
porque o rosto nao some de verdade quando a pessoa pisca ou vira.

O resultado fica em cache no derivado do projeto (`analise/rosto.json`), com
a impressao do arquivo: 30 min de video sao 9 000 quadros e uns 2 min de
conta -- nao se repete.

Coordenadas: fracao da tela (0 a 1), caixa = [x, y, w, h] do canto superior
esquerdo -- a mesma regua que o resto do layout usa.
"""

from __future__ import annotations

import json
import logging
import threading
import os
import subprocess
from pathlib import Path

import caminhos

AMOSTRAS_POR_S = 5.0
LARGURA_ANALISE = 320
MODELO = caminhos.RAIZ / "_modelos" / "rosto" / "face_detection_yunet_2023mar.onnx"
CONFIANCA = 0.6
PREENCHER_BURACO_S = 1.0
FORMATO = 2


class RostoIndisponivel(RuntimeError):
    """O detector nao pode rodar (modelo ausente, OpenCV sem dnn...)."""


def _impressao(src: Path) -> dict:
    try:
        st = src.stat()
        return {"tamanho": st.st_size, "mtime": int(st.st_mtime)}
    except OSError:
        return {"tamanho": 0, "mtime": 0}


def detector(largura: int, altura: int):
    """Um FaceDetectorYN pronto, ou RostoIndisponivel com o motivo."""
    try:
        import cv2
    except ImportError as e:
        raise RostoIndisponivel("OpenCV nao esta instalado: %s" % e)
    if not MODELO.exists():
        raise RostoIndisponivel("modelo do detector de rosto ausente: %s" % MODELO)
    if not hasattr(cv2, "FaceDetectorYN_create"):
        raise RostoIndisponivel("este OpenCV nao tem o FaceDetectorYN")
    return cv2.FaceDetectorYN_create(str(MODELO), "", (int(largura), int(altura)), CONFIANCA)


def _quadros(src: Path, largura: int, altura: int, duracao: float, aofracao=None, cancelado=None):
    """Gera (t, quadro BGR) a AMOSTRAS_POR_S, decodificando uma vez so."""
    import numpy as np
    cmd = [caminhos.ffmpeg_exe(), "-v", "error", "-i", str(src), "-an",
           "-vf", "fps=%g,scale=%d:%d:flags=fast_bilinear" % (AMOSTRAS_POR_S, largura, altura),
           "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=caminhos.SEM_JANELA)
    tam = largura * altura * 3
    esperado = max(1, int(duracao * AMOSTRAS_POR_S))
    i = 0
    try:
        while True:
            if cancelado and cancelado():
                proc.kill()
                raise RuntimeError("deteccao de rosto cancelada")
            b = proc.stdout.read(tam)
            if len(b) < tam:
                break
            yield i / AMOSTRAS_POR_S, np.frombuffer(b, dtype=np.uint8).reshape(altura, largura, 3)
            i += 1
            if aofracao and i % 10 == 0:
                aofracao(min(0.99, i / esperado))
        proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()


def medir(src: Path, largura_video: int, altura_video: int, duracao: float,
          aofracao=None, cancelado=None, detectar=None) -> dict:
    """Roda o detector no video inteiro. `detectar(quadro)` pode ser injetado
    (testes); por padrao e o YuNet. Devolve a trilha crua, sem interpolar."""
    lw = LARGURA_ANALISE
    lh = max(16, int(round(lw * altura_video / max(1, largura_video))))
    if detectar is None:
        det = detector(lw, lh)

        def detectar(q):
            _, faces = det.detect(q)
            if faces is None or len(faces) == 0:
                return None
            # a de maior confianca; YuNet devolve x,y,w,h em px + pontos + score
            f = max(faces, key=lambda r: float(r[-1]))
            x, y, w, h = (float(v) for v in f[:4])
            return [x / lw, y / lh, w / lw, h / lh, float(f[-1])]
    amostras = []
    for t, q in _quadros(src, lw, lh, duracao, aofracao, cancelado):
        c = detectar(q)
        amostras.append([round(t, 3)] + ([round(v, 4) for v in c] if c else [None]))
    return {"formato": FORMATO, "amostras_por_s": AMOSTRAS_POR_S, "amostras": amostras}


def preencher(trilha: dict) -> dict:
    """Interpola e tapa buracos curtos. Devolve copia com `caixas` continuas:
    lista paralela a `amostras`, cada uma [x,y,w,h] ou None (sem rosto)."""
    am = trilha.get("amostras") or []
    fps = float(trilha.get("amostras_por_s") or AMOSTRAS_POR_S)
    n = len(am)
    caixas: list = [a[1:5] if a[1] is not None else None for a in am]
    max_buraco = int(round(PREENCHER_BURACO_S * fps))
    i = 0
    while i < n:
        if caixas[i] is not None:
            i += 1
            continue
        j = i
        while j < n and caixas[j] is None:
            j += 1
        tam = j - i
        ant = caixas[i - 1] if i > 0 else None
        prox = caixas[j] if j < n else None
        if tam <= max_buraco and (ant or prox):
            for k in range(i, j):
                if ant and prox:
                    f = (k - i + 1) / (tam + 1)
                    caixas[k] = [round(ant[d] + (prox[d] - ant[d]) * f, 4) for d in range(4)]
                else:
                    caixas[k] = list(ant or prox)
        i = j
    return {**trilha, "caixas": caixas}


def trilha(src: Path, largura_video: int, altura_video: int, duracao: float,
           cache: Path | None = None, aofracao=None, cancelado=None, detectar=None) -> dict:
    """A trilha pronta (com cache). Levanta RostoIndisponivel se nao der para
    detectar -- quem chama decide o que fazer sem rosto (o layout usa o
    'meio da tela' como suposicao e diz isso)."""
    chave = {"impressao": _impressao(src), "formato": FORMATO, "fps": AMOSTRAS_POR_S,
             "largura": LARGURA_ANALISE, "modelo": MODELO.name}
    if cache is not None and cache.exists():
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("chave") == chave:
                return d["trilha"]
        except (OSError, ValueError, KeyError):
            pass
    t = preencher(medir(src, largura_video, altura_video, duracao, aofracao, cancelado, detectar))
    t["cobertura"] = round(sum(1 for c in t["caixas"] if c) / max(1, len(t["caixas"])), 3)
    if cache is not None:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            # temporario unico: a trilha pode ser pedida em paralelo (tela e
            # edicao automatica) e as duas gravacoes nao podem se atropelar
            tmp = cache.with_name("%s.%d.%d.parte" % (cache.stem, os.getpid(), threading.get_ident()))
            tmp.write_text(json.dumps({"chave": chave, "trilha": t}), encoding="utf-8")
            os.replace(tmp, cache)
        except OSError as e:
            # cache e conveniencia: a trilha calculada vale; so fica sem guardar
            logging.getLogger("vox").warning("nao gravei o cache do rosto %s: %s", cache, e)
    return t


# ------------------------------------------------------------- consultas ----
def caixa_em(trilha: dict | None, t: float) -> list | None:
    """[x,y,w,h] interpolada no instante t, ou None."""
    if not trilha or not trilha.get("caixas"):
        return None
    fps = float(trilha.get("amostras_por_s") or AMOSTRAS_POR_S)
    cx = trilha["caixas"]
    p = max(0.0, t * fps)
    i = int(p)
    if i >= len(cx) - 1:
        return list(cx[-1]) if cx[-1] else None
    a, b = cx[i], cx[i + 1]
    if a is None or b is None:
        return list(a or b) if (a or b) else None
    f = p - i
    return [round(a[d] + (b[d] - a[d]) * f, 4) for d in range(4)]


def uniao(trilha: dict | None, t0: float, t1: float, margem: float = 0.08) -> list | None:
    """Caixa que cobre TODAS as posicoes do rosto entre t0 e t1, com margem
    (fracao da largura/altura). E o que um elemento que fica na tela esse
    tempo todo precisa evitar."""
    if not trilha or not trilha.get("caixas"):
        return None
    fps = float(trilha.get("amostras_por_s") or AMOSTRAS_POR_S)
    cx = trilha["caixas"]
    i0 = max(0, int(t0 * fps))
    i1 = min(len(cx) - 1, int(t1 * fps) + 1)
    xs0 = ys0 = 1.0
    xs1 = ys1 = 0.0
    achou = False
    for i in range(i0, i1 + 1):
        c = cx[i]
        if not c:
            continue
        achou = True
        xs0 = min(xs0, c[0]); ys0 = min(ys0, c[1])
        xs1 = max(xs1, c[0] + c[2]); ys1 = max(ys1, c[1] + c[3])
    if not achou:
        return None
    x0 = max(0.0, xs0 - margem); y0 = max(0.0, ys0 - margem)
    x1 = min(1.0, xs1 + margem); y1 = min(1.0, ys1 + margem)
    return [round(x0, 4), round(y0, 4), round(x1 - x0, 4), round(y1 - y0, 4)]
