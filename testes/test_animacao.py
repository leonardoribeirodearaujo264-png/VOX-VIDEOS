"""Entrada e saida: o estado numerico e as expressoes do ffmpeg.

    python -m pytest testes/test_animacao.py -q

O JS reproduz os casos (frontend/src/animacao.test.js). Aqui, alem de
sanidade do estado, cada combinacao de tipo e suavizacao vira um
filtergraph REAL que o ffmpeg tem de aceitar e renderizar: um erro de
sintaxe numa expressao so apareceria na exportacao do cliente.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import animacao as A  # noqa: E402
import caminhos  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "animacao.json").read_text(encoding="utf-8"))


def test_casos_batem_com_o_arquivo_compartilhado():
    for c in CASOS["casos"]:
        if "anim" not in c:
            continue
        for a in c["amostras"]:
            assert A.estado(c["anim"], a["t"], c["dur"]) == a["estado"]


@pytest.mark.parametrize("tipo", A.TIPOS)
def test_estado_parte_de_fora_e_chega_em_repouso(tipo):
    anim = {"entrada": {"tipo": tipo, "dur": 0.5, "ease": "suave"},
            "saida": {"tipo": tipo, "dur": 0.5, "ease": "suave"}, "flutuar": False}
    meio = A.estado(anim, 1.5, 3.0)
    assert meio["opacidade"] == 1 and meio["escala"] == 1 and meio["dx"] == meio["dy"] == 0
    ini = A.estado(anim, 0.0, 3.0)
    if tipo in ("aparecer", "deslizar_cima", "deslizar_baixo", "deslizar_esq", "deslizar_dir",
                "crescer", "encolher", "desfocar"):
        assert ini["opacidade"] == 0
    if tipo == "revelar":
        assert ini["revelado"] == 0
    assert A.estado(anim, -0.1, 3.0)["visivel"] is False
    assert A.estado(anim, 3.1, 3.0)["visivel"] is False
    # a saida e o espelho da entrada
    assert A.estado(anim, 3.0, 3.0)["opacidade"] == ini["opacidade"]


def test_normalizar_le_o_formato_antigo_e_os_padroes():
    n = A.normalizar({"entrada": "pop", "transicao": 0.25}, "icone")
    assert n["entrada"] == {"tipo": "crescer", "dur": 0.25, "ease": "rebote"}
    n = A.normalizar({}, "manchete")
    assert n["entrada"]["tipo"] == "deslizar_cima" and n["saida"]["tipo"] == "deslizar_cima"
    n = A.normalizar({"entrada": {"tipo": "foguete", "dur": 99, "ease": "x"}}, "icone")
    assert n["entrada"] == {"tipo": "aparecer", "dur": 3.0, "ease": "suave"}
    assert A.normalizar({"entrada": "nenhuma"}, "icone")["entrada"]["dur"] == 0.0


@pytest.mark.parametrize("ease", A.EASES)
@pytest.mark.parametrize("tipo", A.TIPOS)
def test_ffmpeg_aceita_e_renderiza_a_expressao(tmp_path, tipo, ease):
    """Um PNG 120x120 entra sobre um fundo de 2 s com a animacao pedida. O
    ffmpeg tem de terminar com 0 e produzir quadros."""
    from PIL import Image
    png = tmp_path / "e.png"
    Image.new("RGBA", (120, 120), (255, 200, 0, 255)).save(png)
    anim = {"entrada": {"tipo": tipo, "dur": 0.4, "ease": ease},
            "saida": {"tipo": tipo, "dur": 0.3, "ease": ease}, "flutuar": True}
    ex = A.expressoes(anim, 0.3, 1.7, 540, 960, 0.5, 0.3)
    # a MESMA cadeia de alfa que o grafo de exportacao usa (backend/grafo.py)
    import grafo
    partes = ["color=c=0x224466:s=540x960:r=25:d=2[bg]", "[1:v]format=rgba[p]"]
    partes += grafo.cadeia_alfa("p", ex["alpha_geq"], "a", "t")
    partes.append("[a]%s[el]" % ",".join(ex["pre"] + ["setpts=PTS-STARTPTS+0.3/TB"]))
    partes.append("[bg][el]overlay=x='%s':y='%s':shortest=1:enable='between(t,0.3,1.7)'[v]"
                  % (ex["x"], ex["y"]))
    vf = ";".join(partes)
    saida = tmp_path / "s.mp4"
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "nullsrc=s=16x16:d=2",
                        "-loop", "1", "-framerate", "25", "-i", str(png),
                        "-filter_complex", vf, "-map", "[v]", "-t", "2", "-pix_fmt", "yuv420p", str(saida)],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, (tipo, ease, r.stderr[-600:], vf)
    assert saida.stat().st_size > 1000


def test_para_geq_troca_so_a_variavel_de_tempo():
    assert A.para_geq("lt(t,0.7)*clip((t-0.3)/0.4,0,1)+sin(t)") == "lt(T,0.7)*clip((T-0.3)/0.4,0,1)+sin(T)"
    assert A.para_geq("0.300-t") == "0.300-T"
