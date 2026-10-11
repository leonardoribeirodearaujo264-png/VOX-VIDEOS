"""Profundidade das camadas (backend/profundidade.py): separacao e o
filtergraph das camadas "atras"/"fundo", aceito pelo ffmpeg num render real.

    python -m pytest testes/test_profundidade.py -q

O que fica travado:
  * `separar` agrupa elemento/3D/motion por `profundidade`, com `frente`
    para quem nao tem o campo (projeto antigo nao muda), na ordem do
    projeto;
  * `precisa_recorte` responde sim para fundo trocado, cena atras e qualquer
    camada atras/fundo -- e nao para B-roll (`cobrir`) nem para projeto so
    com camadas na frente;
  * `compor_camadas` gera o filter_complex na ordem fundo -> camadas fundo
    -> camadas atras -> pessoa (alphamerge) -> camadas frente, e o ffmpeg
    RENDERIZA de verdade com video + mascara sinteticos: no quadro de saida
    a pessoa cobre a camada de tras, a camada de tras aparece onde a pessoa
    nao esta e a camada da frente cobre a pessoa;
  * lista vazia liga os rotulos com `null`; elemento sem PNG e erro com o
    que fazer; motion sem arquivo e pulado.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caminhos  # noqa: E402
import profundidade as P  # noqa: E402

W, H, FPS = 270, 480, 25
# "pessoa": retangulo vermelho; a mascara e branca exatamente ali
PX, PY, PW, PH = 85, 160, 100, 320


def test_separar_e_padrao_frente():
    q = {"elementos": [{"id": "a"}, {"id": "b", "profundidade": "atras"},
                       {"id": "c", "profundidade": "fundo"}, {"id": "d", "profundidade": "xyz"}],
         "elementos3d": [{"id": "e", "profundidade": "atras"}],
         "motion": [{"id": "f"}, {"id": "g", "profundidade": "fundo"}]}
    s = P.separar(q)
    assert [i["id"] for _, i in s["frente"]] == ["a", "d", "f"]
    assert [(t, i["id"]) for t, i in s["atras"]] == [("elemento", "b"), ("3d", "e")]
    assert [(t, i["id"]) for t, i in s["fundo"]] == [("elemento", "c"), ("motion", "g")]
    assert [i["id"] for _, i in P.camadas_atras(q)] == ["c", "g", "b", "e"]
    assert P.separar({})["frente"] == []


def test_precisa_recorte():
    assert not P.precisa_recorte({})
    assert not P.precisa_recorte({"elementos": [{"id": "a"}], "fundo": {"modo": "nenhum"}})
    assert not P.precisa_recorte({"cenas": [{"arquivo": "b.mp4", "modo": "cobrir"}]})
    assert not P.precisa_recorte({"cenas": [{"arquivo": None, "modo": "atras"}]})
    assert P.precisa_recorte({"fundo": {"modo": "cenario"}})
    assert P.precisa_recorte({"fundo": {"modo": "cor"}})
    assert P.precisa_recorte({"cenas": [{"arquivo": "b.mp4"}]})
    assert P.precisa_recorte({"elementos": [{"id": "a", "profundidade": "atras"}]})
    assert P.precisa_recorte({"motion": [{"id": "m", "profundidade": "fundo"}]})


def test_lista_vazia_liga_com_null_e_erros_falam():
    q = {"video": {"duracao": 5}}
    ent, partes, idx = P.compor_camadas(q, [], "bg", "bg_f", 3, None, W, H, FPS, {}, {}, "f_")
    assert ent == [] and partes == ["[bg]null[bg_f]"] and idx == 3
    el = {"id": "x", "icone": "estrela", "t0": 1, "t1": 2, "profundidade": "atras"}
    with pytest.raises(RuntimeError, match="nao tem desenho"):
        P.compor_camadas(q, [("elemento", el)], "bg", "o", 1, None, W, H, FPS, {}, {}, "a_")
    el2 = {"id": "x", "icone": "estrela", "t0": 2, "t1": 1}
    with pytest.raises(RuntimeError, match="Entra em"):
        P.compor_camadas(q, [("elemento", el2)], "bg", "o", 1, None, W, H, FPS,
                         {"x": Path("x.png")}, {}, "a_")
    # motion sem arquivo: pulado, nao e erro
    mo = {"id": "m", "t0": 1, "t1": 2, "profundidade": "atras"}
    ent, partes, idx = P.compor_camadas(q, [("motion", mo)], "bg", "o", 1, None, W, H, FPS, {}, {}, "a_")
    assert ent == [] and partes == ["[bg]null[o]"]


# ------------------------------------------------------ render real --------
def _ffmpeg(*args):
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", *args],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr[-1200:]
    return r


def _png(destino: Path, w: int, h: int, cor):
    from PIL import Image
    Image.new("RGBA", (w, h), cor).save(destino)
    return destino


def _pessoa_e_mascara(tmp: Path):
    pessoa = tmp / "pessoa.mp4"
    mascara = tmp / "alfa.mp4"
    box = "drawbox=x=%d:y=%d:w=%d:h=%d:color=%%s:t=fill" % (PX, PY, PW, PH)
    _ffmpeg("-f", "lavfi", "-i", "color=c=0x606060:s=%dx%d:r=%d:d=2,%s" % (W, H, FPS, box % "0xFF0000"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(pessoa))
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=%dx%d:r=%d:d=2,%s,format=gray" % (W, H, FPS, box % "white"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mascara))
    return pessoa, mascara


def montar_exemplo(q: dict, pessoa: Path, mascara: Path, pngs: dict):
    """A ligacao que o integrador faz em grafo.montar, na ordem:
    fundo -> camadas fundo -> camadas atras -> pessoa recortada -> camadas
    frente. Devolve (entradas, filter_complex)."""
    sep = P.separar(q)
    entradas = [["-i", str(pessoa)], ["-i", str(mascara)]]
    idx = 2
    partes = ["[0:v]format=yuv420p[pessoa0]",
              "[1:v]format=gray,split=2[alfa_p][alfa_s]",
              "color=c=0x2040C0:s=%dx%d:r=%d[bg0]" % (W, H, FPS)]
    e, p, idx = P.compor_camadas(q, sep["fundo"], "bg0", "bg_fundo", idx, None, W, H, FPS, pngs, {}, "pf_")
    entradas += e; partes += p
    e, p, idx = P.compor_camadas(q, sep["atras"], "bg_fundo", "bg_atras", idx, None, W, H, FPS, pngs, {}, "pa_")
    entradas += e; partes += p
    partes += ["[alfa_s]nullsink",
               "[pessoa0]format=yuva420p[pessoa_c]",
               "[pessoa_c][alfa_p]alphamerge[pessoa]",
               "[bg_atras][pessoa]overlay=0:0:shortest=1[comp]"]
    e, p, idx = P.compor_camadas(q, sep["frente"], "comp", "comf", idx, None, W, H, FPS, pngs, {}, "")
    entradas += e; partes += p
    partes.append("[comf]format=yuv420p[v]")
    return entradas, ";".join(partes)


def _pixel(video: Path, t: float, x: int, y: int):
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-ss", "%.2f" % t, "-i", str(video),
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, creationflags=caminhos.SEM_JANELA)
    a = np.frombuffer(r.stdout, np.uint8).reshape(H, W, 3)
    return a[y, x].astype(int)


def test_camadas_atras_renderizam_de_verdade(tmp_path):
    pessoa, mascara = _pessoa_e_mascara(tmp_path)
    nen = {"tipo": "nenhuma", "dur": 0}
    q = {"video": {"duracao": 2.0, "fps": FPS, "largura": W, "altura": H},
         "elementos": [
             # faixa verde no meio da tela, ATRAS: a pessoa tem de cobrir o centro
             {"id": "faixa", "arquivo": "faixa.png", "escala": 0.74, "x": 0.5, "y": 0.5, "t0": 0, "t1": 2,
              "profundidade": "atras", "entrada": nen, "saida": nen, "opacidade": 1},
             # quadrado amarelo na FRENTE, em cima da pessoa
             {"id": "selo", "arquivo": "selo.png", "escala": 0.15, "x": 0.5, "y": 0.4, "t0": 0, "t1": 2,
              "entrada": nen, "saida": nen, "opacidade": 1},
             # camada "fundo": tarja ciano no topo, atras de tudo menos do fundo
             {"id": "tarja", "arquivo": "tarja.png", "escala": 1.0, "x": 0.5, "y": 0.1, "t0": 0, "t1": 2,
              "profundidade": "fundo", "entrada": nen, "saida": nen, "opacidade": 1}]}
    pngs = {"faixa": _png(tmp_path / "faixa.png", 200, 60, (0, 255, 0, 255)),
            "selo": _png(tmp_path / "selo.png", 40, 40, (255, 255, 0, 255)),
            "tarja": _png(tmp_path / "tarja.png", 270, 40, (0, 255, 255, 255))}
    entradas, fc = montar_exemplo(q, pessoa, mascara, pngs)
    (tmp_path / "filter_complex.txt").write_text(fc, encoding="utf-8")
    saida = tmp_path / "saida.mp4"
    args = []
    for e in entradas:
        args += e
    _ffmpeg(*args, "-filter_complex", fc, "-map", "[v]", "-t", "2", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", str(saida))
    assert saida.exists() and saida.stat().st_size > 2000

    def perto(p, cor, tol=40):
        return all(abs(int(a) - b) <= tol for a, b in zip(p, cor))
    t = 1.0
    # centro: a pessoa (vermelha) cobre a faixa verde que esta atras
    assert perto(_pixel(saida, t, 135, 240), (255, 0, 0)), _pixel(saida, t, 135, 240)
    # fora da pessoa, a faixa verde aparece
    assert perto(_pixel(saida, t, 50, 240), (0, 255, 0)), _pixel(saida, t, 50, 240)
    # selo amarelo na frente cobre a pessoa
    assert perto(_pixel(saida, t, 135, 192), (255, 255, 0)), _pixel(saida, t, 135, 192)
    # tarja "fundo" no topo, fora da pessoa, visivel sobre o fundo azul
    assert perto(_pixel(saida, t, 30, 48), (0, 255, 255)), _pixel(saida, t, 30, 48)
    # fundo azul onde nao ha nada
    assert perto(_pixel(saida, t, 30, 400), (0x20, 0x40, 0xC0)), _pixel(saida, t, 30, 400)
    # o filter_complex passou pelas tres profundidades com prefixos distintos
    assert "pf_el0" in fc and "pa_el0" in fc and "[bg_atras][pessoa]overlay" in fc
