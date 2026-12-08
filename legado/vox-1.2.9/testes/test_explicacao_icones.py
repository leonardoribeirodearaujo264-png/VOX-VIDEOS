"""Modelo `icones` das explicacoes (Remotion): o contrato que o backend aceita e as regras do codigo do modelo.

Sem rede e sem Remotion: valida os casos de `casos/explicacao/icones.json` pelo mesmo caminho do render e confere,
no fonte do modelo, o que nao pode existir (aleatorio, timers, imagem externa) e o que tem de existir (as marcas)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
for pasta in ("motor", "backend"):
    sys.path.insert(0, str(RAIZ / pasta))

import motion_lib  # noqa: E402

P = {"formato": "9:16", "video": {"fps": 30}, "tema": {}}
CASOS = json.loads((RAIZ / "casos" / "explicacao" / "icones.json").read_text(encoding="utf-8"))
PASTA_MODELO = RAIZ / "_remotion" / "src" / "explicacao" / "modelos"
FONTES = [PASTA_MODELO / "Icones.tsx", *sorted((PASTA_MODELO / "icones").glob("*.ts*"))]
MARCAS = ("instagram", "tiktok", "youtube", "linkedin", "facebook", "x", "whatsapp", "telegram", "pinterest", "threads")


@pytest.mark.parametrize("nome", ["grade", "orbita"])
def test_casos_validam_e_preservam_os_itens(nome):
    props = motion_lib.validar("explicacao", CASOS[nome], P)
    ic = next(b for b in props["batidas"] if b["modelo"] == "icones")
    brutos = next(b for b in CASOS[nome]["batidas"] if b["modelo"] == "icones")
    assert [i["marca"] for i in ic["itens"]] == [i["marca"] for i in brutos["itens"]]
    assert [i["t"] for i in ic["itens"]] == sorted(i["t"] for i in ic["itens"])
    assert ic["arranjo"] == nome
    assert ("centro" in ic) == (nome == "orbita")


def test_de_um_a_oito_itens():
    base = CASOS["grade"]
    icones = next(b for b in base["batidas"] if b["modelo"] == "icones")
    for n in (1, 2, 8):
        itens = [{"marca": "Marca %d" % k, "t": 0.5 + k * 0.2} for k in range(n)]
        batidas = [{**icones, "itens": itens}]
        assert len(motion_lib.validar("explicacao", {**base, "batidas": batidas}, P)["batidas"][0]["itens"]) == n
    for n in (0, 9):
        itens = [{"marca": "M%d" % k, "t": 0.5} for k in range(n)]
        with pytest.raises(ValueError):
            motion_lib.validar("explicacao", {**base, "batidas": [{**icones, "itens": itens}]}, P)


def test_fonte_do_modelo_e_deterministico_e_offline():
    assert len(FONTES) >= 4, FONTES
    for f in FONTES:
        txt = f.read_text(encoding="utf-8")
        for proibido in ("Math.random", "setTimeout", "setInterval", "Date.now", "http://", "https://", "<img", "staticFile", "require("):
            assert proibido not in txt, "%s usa %s" % (f.name, proibido)


def test_marcas_conhecidas_e_monograma_existem_no_fonte():
    txt = (PASTA_MODELO / "icones" / "marcas.tsx").read_text(encoding="utf-8")
    for m in MARCAS:
        assert "\n  %s: {" % m in txt, "falta a marca %s" % m
    assert "hash(" in txt and "monograma" in txt


def test_modelo_so_usa_o_contrato_do_tipos():
    txt = (PASTA_MODELO / "Icones.tsx").read_text(encoding="utf-8")
    assert "BatidaDe<'icones'>" in txt and "ModeloProps" in txt
