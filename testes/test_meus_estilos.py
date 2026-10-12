"""Meus estilos: o visual de uma versao guardado fora dos projetos."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import locais
import meus_estilos


EDICAO = {
    "pedido": "edita",
    "manter": [[0, 5]],
    "legenda": {"estilo": "08-juridico-premium", "ajustes": {"cor_destaque": "D4AF37", "y_pct": 74, "fonte": "Anton"}},
    "marca": {"arroba": "@perfil.da.cliente", "pos": "sup-esq", "cor": "FFFFFF", "estilo": "pilula", "fonte": "Inter"},
    "camadas": [{"tipo": "motion", "arquivo": "assets/card.webm", "t0": 1, "t1": 3, "rotulo": "card da notícia X"},
                {"tipo": "imagem", "arquivo": "assets/a.jpg", "t0": 1, "t1": 2}],
}
PROPS = {"tipo": "CardNoticia", "props": {"titulo": "Texto secreto do vídeo", "texto": "outro texto",
                                           "cor": "#fff", "corDestaque": "#D4AF37", "fonte": "Bebas Neue",
                                           "variante": "escura", "escala": 1.1, "itens": ["a", "b"]}}


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    return tmp_path


def _trab(tmp: Path) -> Path:
    trab = tmp / "trab"
    (trab / "assets").mkdir(parents=True)
    (trab / "assets" / "card.props.json").write_text(json.dumps(PROPS), encoding="utf-8")
    return trab


def test_salvar_carregar_listar_apagar(base):
    trab = _trab(base)
    capa = base / "capa.jpg"
    capa.write_bytes(b"\xff\xd8jpg")
    e = meus_estilos.salvar("Meu Estilo 1", EDICAO, capa, trabalho=trab)
    pasta = base / "Config" / "meus_estilos" / e["id"]
    assert e["id"].startswith("meu-estilo-1-") and (pasta / "estilo.json").exists()
    assert (pasta / "miniatura.jpg").read_bytes() == b"\xff\xd8jpg"
    assert e["legenda"] == {"estilo": "08-juridico-premium", "ajustes": EDICAO["legenda"]["ajustes"]}
    assert e["marca"] == {"estilo": "pilula", "cor": "FFFFFF", "fonte": "Inter", "pos": "sup-esq"}
    assert e["elementos"] == {"CardNoticia": {"cor": "#fff", "corDestaque": "#D4AF37", "fonte": "Bebas Neue",
                                              "variante": "escura", "escala": 1.1}}
    assert {"Anton", "Inter", "Bebas Neue"} <= set(e["fontes"])
    texto = (pasta / "estilo.json").read_text(encoding="utf-8")
    assert "@perfil" not in texto and "arroba" not in texto
    assert "Texto secreto" not in texto and "card da notícia" not in texto

    assert meus_estilos.carregar(e["id"])["nome"] == "Meu Estilo 1"
    assert meus_estilos.carregar("meu estilo 1")["id"] == e["id"]
    with pytest.raises(KeyError):
        meus_estilos.carregar("nao existe")

    meus_estilos.salvar("Outro", {"legenda": None})
    lst = meus_estilos.listar()
    assert [x["nome"] for x in lst][0] in ("Outro", "Meu Estilo 1") and len(lst) == 2
    assert {x["nome"]: x["miniatura"] for x in lst} == {"Meu Estilo 1": "miniatura.jpg", "Outro": None}

    # mesmo nome: sobrescreve, nao duplica
    e2 = meus_estilos.salvar("MEU ESTILO 1", {"legenda": {"estilo": "minimalista"}})
    assert e2["id"] == e["id"] and len(meus_estilos.listar()) == 2
    assert meus_estilos.carregar(e["id"])["legenda"]["estilo"] == "minimalista"

    meus_estilos.apagar(e["id"])
    assert [x["nome"] for x in meus_estilos.listar()] == ["Outro"]
    with pytest.raises(KeyError):
        meus_estilos.apagar(e["id"])


def test_rota_salvar_estilo(base, monkeypatch):
    import app as backend
    from starlette.testclient import TestClient
    monkeypatch.setattr(backend, "PROJETOS", base / "Projetos")
    d = base / "Projetos" / "p1"
    d.mkdir(parents=True)
    (d / "project.json").write_text(json.dumps({"id": "p1"}), encoding="utf-8")
    trab = backend.agente_trabalho.pasta(d)
    v = trab / "versoes" / "v2"
    v.mkdir(parents=True)
    (v / "edicao.json").write_text(json.dumps(EDICAO), encoding="utf-8")
    (v / "capa.jpg").write_bytes(b"\xff\xd8capa")
    (trab / "assets").mkdir()
    (trab / "assets" / "card.props.json").write_text(json.dumps(PROPS), encoding="utf-8")

    c = TestClient(backend.app, raise_server_exceptions=False)
    r = c.post("/api/projetos/p1/agente/salvar-estilo", json={"versao": "v2", "nome": "Meu estilo 1"})
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["nome"] == "Meu estilo 1" and "CardNoticia" in e["elementos"]
    assert "arroba" not in json.dumps(e) and "@perfil" not in json.dumps(e)
    assert not list(d.glob("**/estilo.json"))          # fora do projeto

    lst = c.get("/api/estilos-meus").json()["estilos"]
    assert [x["id"] for x in lst] == [e["id"]] and lst[0]["miniatura"] == "miniatura.jpg"
    m = c.get("/api/estilos-meus/%s/miniatura" % e["id"])
    assert m.status_code == 200 and m.content == b"\xff\xd8capa"

    assert c.post("/api/projetos/p1/agente/salvar-estilo", json={"versao": "v9", "nome": "x"}).status_code == 404
    assert c.post("/api/projetos/p1/agente/salvar-estilo", json={"versao": "../x", "nome": "x"}).status_code == 400
    assert c.delete("/api/estilos-meus/%s" % e["id"]).status_code == 200
    assert c.get("/api/estilos-meus").json()["estilos"] == []
    assert c.delete("/api/estilos-meus/%s" % e["id"]).status_code == 404
