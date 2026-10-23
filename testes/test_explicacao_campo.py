"""Modelo `campo_digitando` (comentario e chat): validacao dos casos de exemplo e regras de determinismo do codigo.

Sem rede e sem Remotion: o desenho em si e conferido olhando os quadros (render_explicacao_teste.py)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
for pasta in ("motor", "backend", "_agente/kit"):
    sys.path.insert(0, str(RAIZ / pasta))

import explicacao_lib as E  # noqa: E402
import motion_lib  # noqa: E402

P = {"formato": "9:16", "video": {"fps": 30, "duracao": 30.0}, "tema": {}}
CASOS = RAIZ / "casos" / "explicacao"
FONTES = sorted((RAIZ / "_remotion" / "src" / "explicacao" / "modelos").glob("CampoDigitando.tsx")) + \
    sorted((RAIZ / "_remotion" / "src" / "explicacao" / "modelos" / "campo").glob("*.tsx"))


@pytest.mark.parametrize("nome,variante", [("campo_digitando.json", "comentario"), ("campo_chat.json", "chat")])
def test_casos_de_exemplo_validam(nome, variante):
    args = json.loads((CASOS / nome).read_text(encoding="utf-8"))
    props = motion_lib.validar("explicacao", args, P)
    b = props["batidas"][0]
    assert b["modelo"] == "campo_digitando" and b["variante"] == variante
    assert b["texto"] and 0 <= b["t"] < props["segundos"]
    assert props["fundo"] in ("claro", "escuro")


def test_variante_invalida_vira_comentario_e_limites_valem():
    args = json.loads((CASOS / "campo_digitando.json").read_text(encoding="utf-8"))
    args["batidas"][0]["variante"] = "story"
    assert motion_lib.validar("explicacao", args, P)["batidas"][0]["variante"] == "comentario"
    args["batidas"][0]["texto"] = "x" * 61
    with pytest.raises(ValueError, match="maximo e 60"):
        motion_lib.validar("explicacao", args, P)


def test_texto_digitado_e_resposta_precisam_ter_sido_ditos():
    fala = E._palavras_norm("comenta edicao agora")
    E.conferir_literal([{"modelo": "campo_digitando", "texto": "EDIÇÃO", "resposta": ""}], fala)
    with pytest.raises(ValueError):
        E.conferir_literal([{"modelo": "campo_digitando", "texto": "EDIÇÃO", "resposta": "Zapier"}], fala)


def test_modelo_e_deterministico_sem_timers_nem_aleatorio():
    assert FONTES, "arquivos do modelo nao encontrados"
    proibido = re.compile(r"Math\.random|setTimeout|setInterval|requestAnimationFrame|Date\.now|new Date\(|<img|https?://")
    for arq in FONTES:
        codigo = arq.read_text(encoding="utf-8")
        assert not proibido.search(codigo), "%s usa fonte nao deterministica ou imagem externa" % arq.name
