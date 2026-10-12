"""Tela dividida (motor/divisao.py), os mesmos casos do gemeo em JS."""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))

import divisao  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "divisao.json").read_text(encoding="utf-8"))["casos"]


def test_casos_batem_com_o_arquivo_compartilhado():
    gerados = {c["nome"]: c for c in divisao.casos()}
    assert {c["nome"] for c in CASOS} == set(gerados)
    for c in CASOS:
        assert c["espera"] == gerados[c["nome"]]["espera"], c["nome"]


def test_enquadramento_centra_o_rosto_na_faixa_de_baixo_e_a_legenda_fica_na_divisa():
    rosto = [0.30, 0.20, 0.40, 0.30]              # centro y 0.35
    e = divisao.enquadramento(0.40, rosto)
    assert e["hb"] == 0.6 and e["oy"] == 0.05      # janela 0.05..0.65 centrada no rosto
    r = divisao.rosto_na_tela(rosto, 0.40, e)
    assert r[1] == 0.55 and r[3] == 0.30            # rosto inteiro, abaixo da divisa
    y = divisao.y_pct_legenda(0.40, rosto, e)
    assert 42.0 <= y <= 47.5 and y / 100 < r[1]     # entre a divisa e a testa
    # rosto que ja esta embaixo: a janela nao passa do fim do quadro
    e2 = divisao.enquadramento(0.40, [0.3, 0.6, 0.4, 0.35])
    assert e2["oy"] == 0.4
    # cobrir: a pessoa some e a legenda vai para baixo
    assert divisao.enquadramento(1.0, rosto)["hb"] == 0 and divisao.rosto_na_tela(rosto, 1.0) is None
    assert divisao.y_pct_legenda(1.0, rosto) == 78.0


def test_criar_ou_juntar_e_podar():
    divs, d = divisao.criar_ou_juntar([], 2.0, 5.0, 0.4, cor="112233")
    assert d["id"] == "dv1" and d["cor"] == "112233" and len(divs) == 1
    divs, d2 = divisao.criar_ou_juntar(divs, 4.0, 8.0, 0.5)
    assert d2["id"] == "dv1" and d2["t0"] == 2.0 and d2["t1"] == 8.0 and d2["altura"] == 0.5
    divs, d3 = divisao.criar_ou_juntar(divs, 10.0, 12.0, 0.3)
    assert d3["id"] == "dv2" and d3["altura"] == 0.35
    p = {"divisoes": divs, "motion": [{"id": "mo1", "divisao": "dv2"}], "elementos": []}
    assert [x["id"] for x in divisao.podar(p)] == ["dv2"]
    p["motion"][0]["divisao"] = "dv1"; p["elementos"].append({"id": "e1", "divisao": "dv2"})
    assert divisao.podar(p) is None
    assert divisao.em(divs, 3.0)["id"] == "dv1" and divisao.em(divs, 9.0) is None


def test_fontes_da_faixa_tem_duracao_e_o_overlay_termina_com_o_video():
    """12/10/2026: a fonte `color` da faixa e infinita; sem `d=` o video de
    saida nunca terminava e a exportacao de 35 s passou de 37 min (medido:
    frame 8403 aos 4m40s de saida). Com `d=` e `shortest=1` a replay do
    mesmo filtergraph acabou em 18,8 s."""
    import dividir
    divs = [{"id": "d1", "t0": 5.78, "t1": 10.0, "altura": 0.5, "cor": "0B0B0F", "oy": 0.1}]
    _, partes = dividir.filtros_pessoa("pessoa_src", "pessoa_div", divs, [[0, 35.36]], 1080, 1920, 30.0,
                                       35.36, "dvp", cor_faixa="cor", fundir=False)
    texto = ";".join(partes)
    assert "color=c=0x0B0B0F:s=1080x960:r=30.0:d=36.360" in texto
    assert "overlay=0:0:shortest=1:" in texto
    _, partes = dividir.filtros_pessoa("alfa_src", "alfa_div", divs, [[0, 35.36]], 1080, 1920, 30.0,
                                       35.36, "dva", cor_faixa="black", fundir=False)
    assert "color=c=black:s=1080x960:r=30.0:d=36.360" in ";".join(partes)
    _, partes = dividir.filtros_faixa("bg", "bgf", divs, [[0, 35.36]], 1080, 1920, 30.0, 35.36, "fx")
    texto = ";".join(partes)
    assert ":d=36.360" in texto and "shortest=1" in texto
