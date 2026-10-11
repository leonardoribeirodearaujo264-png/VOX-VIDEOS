"""Versao do project.json: gravacao velha nao apaga gravacao nova.

    python -m pytest testes/test_versao_projeto.py -q

O que fica travado:
  * `gravar` sobe `versao` quando o CONTEUDO editavel muda, e nao sobe
    quando so `etapas`/`atualizado_em` mudam (um render que termina nao
    invalida a tela);
  * o PATCH com `versao` mais antiga que a do disco e recusado com 409 e
    nao grava nada; com a versao atual grava e devolve a nova; sem o campo
    (cliente antigo) continua aceitando;
  * o PATCH nao atropela o que e da fila do motion (estado/arquivo/props).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    import app as backend
    projetos = tmp_path / "Projetos"
    projetos.mkdir()
    monkeypatch.setattr(backend, "PROJETOS", projetos)
    d = projetos / "p1"
    (d / "captions").mkdir(parents=True)
    p = {"id": "p1", "criado_em": "2026-10-11T00:00:00",
         "video": {"arquivo": "v.mp4", "duracao": 10.0, "fps": 30, "largura": 1080, "altura": 1920},
         "formato": "9:16", "cortes": [], "elementos": [{"id": "e1", "icone": "gavel", "t0": 1, "t1": 3,
                                                        "x": 0.5, "y": 0.2, "tamanho": 180}],
         "motion": [{"id": "mo1", "tipo": "titulo", "t0": 1, "t1": 4, "estado": "ok", "arquivo": "m.webm",
                     "props": {"x": 0.5, "y": 0.3, "escala": 1, "rot": 0}, "x": 0.5, "y": 0.3}]}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False), backend, d


def test_gravar_sobe_a_versao_so_quando_o_conteudo_muda(mundo):
    _, backend, d = mundo
    p = backend.com_padroes(backend.ler("p1"))
    assert int(p.get("versao") or 0) == 0
    p["elementos"][0]["x"] = 0.6
    p = backend.gravar("p1", p)
    assert p["versao"] == 1
    # so etapas: nao sobe
    p["etapas"]["render"] = True
    p = backend.gravar("p1", p)
    assert p["versao"] == 1
    # igual ao disco: nao sobe
    p = backend.gravar("p1", backend.com_padroes(backend.ler("p1")))
    assert p["versao"] == 1
    assert json.loads((d / "project.json").read_text(encoding="utf-8"))["versao"] == 1


def test_patch_com_versao_antiga_e_recusado_e_nao_grava(mundo):
    cliente, backend, d = mundo
    # a tela A le a versao 0 e muda x; grava -> versao 1
    r = cliente.patch("/api/projetos/p1", json={"versao": 0, "elementos": [{"id": "e1", "icone": "gavel",
                                                "t0": 1, "t1": 3, "x": 0.7, "y": 0.2, "tamanho": 180}]})
    assert r.status_code == 200 and r.json()["versao"] == 1
    # a tela B, ainda na versao 0, tenta gravar x=0.1: recusada, disco intacto
    r = cliente.patch("/api/projetos/p1", json={"versao": 0, "elementos": [{"id": "e1", "icone": "gavel",
                                                "t0": 1, "t1": 3, "x": 0.1, "y": 0.2, "tamanho": 180}]})
    assert r.status_code == 409
    det = r.json()["detail"]
    assert det["motivo"] == "versao_antiga" and det["versao_gravada"] == 1 and det["versao_enviada"] == 0
    disco = json.loads((d / "project.json").read_text(encoding="utf-8"))
    assert disco["elementos"][0]["x"] == 0.7 and disco["versao"] == 1
    # com a versao certa, grava
    r = cliente.patch("/api/projetos/p1", json={"versao": 1, "elementos": [{"id": "e1", "icone": "gavel",
                                                "t0": 1, "t1": 3, "x": 0.1, "y": 0.2, "tamanho": 180}]})
    assert r.status_code == 200 and r.json()["versao"] == 2
    # sem o campo (cliente antigo): aceita
    r = cliente.patch("/api/projetos/p1", json={"cortes": [[0.0, 1.0]]})
    assert r.status_code == 200 and r.json()["versao"] == 3


def test_patch_nao_atropela_o_que_e_da_fila_do_motion(mundo):
    cliente, backend, d = mundo
    # a fila gravou o resultado novo no disco (arquivo, props) enquanto a
    # tela ainda tinha o estado antigo; a tela manda o item com estado velho
    p = backend.com_padroes(backend.ler("p1"))
    p["motion"][0].update({"estado": "fila", "props_pendentes": {"x": 0.5, "y": 0.3, "escala": 2, "rot": 10},
                           "arquivo_novo": "novo.webm"})
    p = backend.gravar("p1", p)
    v = p["versao"]
    r = cliente.patch("/api/projetos/p1", json={"versao": v, "motion": [
        {"id": "mo1", "tipo": "titulo", "t0": 1, "t1": 5, "estado": "ok", "arquivo": "m.webm",
         "props": {"x": 0.5, "y": 0.3, "escala": 1, "rot": 0}, "x": 0.5, "y": 0.3, "escala": 2, "rot": 10}]})
    assert r.status_code == 200
    m = r.json()["motion"][0]
    assert m["t1"] == 5 and m["escala"] == 2            # o que e da tela entrou
    assert m["estado"] == "fila" and m["arquivo_novo"] == "novo.webm"   # o que e da fila ficou
    assert m["props_pendentes"]["escala"] == 2
