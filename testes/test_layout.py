"""Encaixe de midia: casos compartilhados com o gemeo em JavaScript.

    python -m pytest testes/test_layout.py -q

Os mesmos casos rodam em frontend/src/layout.test.js. Se as duas
implementacoes divergirem, a imagem sai num lugar no preview e noutro no
MP4 -- que e exatamente o que este arquivo existe para impedir.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import layout  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "layout.json").read_text(encoding="utf-8"))
TOL = 1e-3


def ids(lista):
    return [c["nome"] for c in lista]


def chamar(c):
    sw, sh = c["midia"]
    lw, lh = c["canvas"]
    return layout.encaixar(sw, sh, lw, lh, c["encaixe"],
                           c.get("escala", 1.0),
                           c.get("pos_x", 0.0), c.get("pos_y", 0.0))


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_retangulo(c):
    r = chamar(c)
    for k, esperado in c["esperado"].items():
        assert r[k] == pytest.approx(esperado, abs=TOL), (
            "%s: %s esperado %s, veio %s" % (c["nome"], k, esperado, r[k]))


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_proporcao_preservada(c):
    """Nenhum encaixe pode distorcer. E a razao de existirem os dois modos."""
    sw, sh = c["midia"]
    if not sw or not sh:
        return
    r = chamar(c)
    assert r["w"] / r["h"] == pytest.approx(sw / sh, rel=1e-6), (
        "a imagem saiu esticada")


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_centrado_quando_nao_ha_deslocamento(c):
    if c.get("pos_x") or c.get("pos_y"):
        return
    lw, lh = c["canvas"]
    r = chamar(c)
    assert r["x"] + r["w"] / 2 == pytest.approx(lw / 2, abs=TOL)
    assert r["y"] + r["h"] / 2 == pytest.approx(lh / 2, abs=TOL)


def test_contain_cabe_inteira_dentro_do_canvas():
    for midia in ([1920, 1080], [1000, 1000], [4000, 500], [300, 2000]):
        r = layout.encaixar(midia[0], midia[1], 1080, 1920, "contain")
        assert r["x"] >= -TOL and r["y"] >= -TOL
        assert r["x"] + r["w"] <= 1080 + TOL
        assert r["y"] + r["h"] <= 1920 + TOL


def test_cover_nao_deixa_buraco():
    for midia in ([1920, 1080], [1000, 1000], [4000, 500], [300, 2000]):
        r = layout.encaixar(midia[0], midia[1], 1080, 1920, "cover")
        assert r["x"] <= TOL and r["y"] <= TOL
        assert r["x"] + r["w"] >= 1080 - TOL
        assert r["y"] + r["h"] >= 1920 - TOL


def test_item_antigo_sem_campo_continua_em_cover():
    """Abrir um projeto de ontem nao pode reposicionar nada."""
    assert layout.modo_de({"arquivo": "x.png"}) == "cover"


def test_item_novo_de_imagem_entra_em_contain():
    assert layout.modo_de({"encaixe": None}, "imagem") == "contain"
    assert layout.modo_de({"encaixe": None}, "video") == "cover"


def test_campo_explicito_manda():
    for m in layout.MODOS:
        assert layout.modo_de({"encaixe": m}, "imagem") == m


@pytest.mark.parametrize("c", CASOS["ffmpeg"],
                         ids=[c["encaixe"] for c in CASOS["ffmpeg"]])
def test_filtro_do_ffmpeg(c):
    lw, lh = c["canvas"]
    f = layout.filtro_scale(lw, lh, c["encaixe"])
    for pedaco in c["contem"]:
        assert pedaco in f, "falta '%s' em: %s" % (pedaco, f)
    for pedaco in c["nao_contem"]:
        assert pedaco not in f, "nao devia ter '%s' em: %s" % (pedaco, f)


def test_filtro_nunca_distorce():
    """scale=w:h sem force_original_aspect_ratio estica a imagem."""
    for m in layout.MODOS:
        f = layout.filtro_scale(1080, 1920, m)
        assert "force_original_aspect_ratio" in f


def test_contain_no_ffmpeg_preenche_com_transparente():
    """pad com cor opaca criaria tarjas pretas por cima do que esta atras."""
    f = layout.filtro_scale(1080, 1920, "contain")
    assert "color=black@0" in f


# --------------------------------------------- enquadramento do principal --
@pytest.mark.parametrize("c", CASOS["quadro_principal"],
                         ids=ids(CASOS["quadro_principal"]))
def test_modo_do_quadro(c):
    sw, sh = c["midia"]
    lw, lh = c["canvas"]
    assert layout.modo_do_quadro(sw, sh, lw, lh, c["compondo"]) == c["esperado"]


def test_grafo_usa_a_mesma_decisao():
    """O filter_complex nao pode ter uma segunda regra de enquadramento."""
    import grafo
    for sw, sh, lw, lh, compondo in (
            (1080, 1920, 1080, 1920, True), (1080, 1920, 1920, 1080, True),
            (1080, 1920, 1920, 1080, False), (1080, 1920, 1080, 1080, True)):
        v = {"largura": sw, "altura": sh}
        filtro = grafo._como_enquadrar(v, lw, lh, compondo)
        esperado = layout.modo_do_quadro(sw, sh, lw, lh, compondo)
        tem_pad = "pad=" in filtro
        assert tem_pad == (esperado == "contain"), (
            "%dx%d -> %dx%d compondo=%s: layout diz %s, grafo gerou %s"
            % (sw, sh, lw, lh, compondo, esperado, filtro[:60]))
