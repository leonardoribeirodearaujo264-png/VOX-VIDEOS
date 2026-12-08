"""Modelo `app_passos` das explicacoes (janela de app generica com cursor, campos que digitam e interruptores).

Sem Remotion e sem rede: confere o exemplo de args contra o catalogo (motion_lib.validar) e as regras de
determinismo do codigo do modelo (nada de acaso, timer ou imagem externa)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
for pasta in ("motor", "backend"):
    sys.path.insert(0, str(RAIZ / pasta))

import motion_lib  # noqa: E402

CASO = RAIZ / "casos" / "explicacao" / "app_passos.json"
PASTA_MODELO = RAIZ / "_remotion" / "src" / "explicacao" / "modelos"
P = {"formato": "9:16", "video": {"fps": 30}, "tema": {"cor": "FFFFFF", "cor_destaque": "FFD400"}}


def args() -> dict:
    return json.loads(CASO.read_text(encoding="utf-8"))


def test_exemplo_valida_no_catalogo_e_mantem_os_passos():
    props = motion_lib.validar("explicacao", args(), P)
    b = props["batidas"][0]
    assert b["modelo"] == "app_passos" and b["app"] == "Claude"
    assert [p["acao"] for p in b["passos"]] == ["abrir", "clicar", "clicar", "clicar", "digitar", "digitar", "clicar"]
    assert [p["t"] for p in b["passos"]] == sorted(p["t"] for p in b["passos"])
    assert b["passos"][5]["texto"].startswith("https://")


def test_seis_passos_e_fundo_escuro_tambem_validam():
    a = args()
    a["fundo"] = "escuro"
    a["batidas"][0]["passos"] = [
        {"acao": "abrir", "t": 0.1}, {"acao": "clicar", "rotulo": "Configuracoes", "t": 1.0},
        {"acao": "ligar", "rotulo": "Notificacoes", "t": 2.0}, {"acao": "ligar", "rotulo": "Modo escuro", "t": 3.0},
        {"acao": "digitar", "rotulo": "Nome", "texto": "Ana", "t": 4.0}, {"acao": "clicar", "rotulo": "Salvar", "t": 5.0},
    ]
    props = motion_lib.validar("explicacao", a, P)
    assert len(props["batidas"][0]["passos"]) == 6 and props["fundo"] == "escuro"


def test_limites_do_contrato_sao_recusados():
    a = args()
    a["batidas"][0]["passos"] = []
    with pytest.raises(ValueError, match="1 a 8"):
        motion_lib.validar("explicacao", a, P)
    a = args()
    a["batidas"][0]["passos"][1]["acao"] = "arrastar"
    with pytest.raises(ValueError):
        motion_lib.validar("explicacao", a, P)
    a = args()
    a["batidas"][0]["passos"][4]["texto"] = "x" * 61
    with pytest.raises(ValueError, match="maximo e 60"):
        motion_lib.validar("explicacao", a, P)


def codigo_do_modelo() -> str:
    arquivos = [PASTA_MODELO / "AppPassos.tsx", *sorted((PASTA_MODELO / "app").glob("*.ts*"))]
    assert len(arquivos) >= 3
    return "\n".join(f.read_text(encoding="utf-8") for f in arquivos)


def test_modelo_e_deterministico_e_autocontido():
    cod = codigo_do_modelo()
    assert "PLACEHOLDER" not in cod
    for proibido in ("Math.random", "setTimeout", "setInterval", "requestAnimationFrame", "Date.now", "new Date", "fetch("):
        assert proibido not in cod, proibido
    assert "http" not in cod, "URL externa no codigo do modelo"
    assert "<img" not in cod and "staticFile" not in cod


def test_modelo_usa_so_o_que_o_contrato_entrega():
    cod = (PASTA_MODELO / "AppPassos.tsx").read_text(encoding="utf-8")
    assert "ModeloProps<BatidaDe<'app_passos'>>" in cod
    for ac in ("abrir", "clicar", "digitar", "ligar"):
        assert ac in codigo_do_modelo()
