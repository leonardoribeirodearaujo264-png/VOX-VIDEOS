"""Chave de API colada com sujeira nunca vira "Internal Server Error".

    python -m pytest testes/test_chave_api_suja.py -q

Visto num cliente em 20/10/2026 (1.2.4): a chave copiada do WhatsApp/e-mail
veio com quebra de linha, espaco invisivel ou aspas curvas; o httpx recusou
o cabecalho (LocalProtocolError / UnicodeEncodeError), ninguem tratava e a
tela mostrou "Internal Server Error". Agora a sujeira sai antes do teste e
qualquer erro vira mensagem.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import ia  # noqa: E402

BOA = "sk-ant-api03-" + "A1b2_C3-d4" * 9


@pytest.mark.parametrize("colada", [
    BOA[:30] + "\n" + BOA[30:],             # quebra de linha (e-mail)
    BOA[:30] + "​" + BOA[30:],         # espaco de largura zero (WhatsApp)
    "“" + BOA + "”",              # aspas curvas
    "  " + BOA + " \r\n",              # espaco duro e Enter no fim
])
def test_sujeira_sai_e_sobra_a_chave(colada):
    assert ia.limpar_chave(colada) == BOA


@pytest.fixture
def cliente(monkeypatch):
    from fastapi.testclient import TestClient
    import app as backend
    import cofre
    guardadas = []
    monkeypatch.setattr(cofre, "guardar_chave", guardadas.append)
    monkeypatch.setattr(backend.ia, "testar", lambda v: {"modelo": "m", "segundos": 0.1})
    return TestClient(backend.app, raise_server_exceptions=False), guardadas, backend, cofre


def test_chave_com_quebra_de_linha_e_salva_limpa(cliente):
    c, guardadas, *_ = cliente
    r = c.post("/api/config/chave", json={"chave": BOA[:30] + "\n" + BOA[30:]})
    assert r.status_code == 200, r.text
    assert guardadas == [BOA]


@pytest.mark.parametrize("colada,trecho", [
    ("VOX-PMRGGIR2EJQWI5TB-VX2NWCAX5R4Z7CBD", "LICENCA do VOX"),
    ("minha chave", "nao parece uma chave"),
    ("sk-ant-curta", "nao parece uma chave"),
])
def test_coisa_errada_no_campo_vira_mensagem(cliente, colada, trecho):
    c, guardadas, *_ = cliente
    r = c.post("/api/config/chave", json={"chave": colada})
    assert r.status_code == 400 and trecho in r.json()["detail"]
    assert guardadas == []


def test_erro_inesperado_ao_guardar_vira_mensagem(cliente, monkeypatch):
    c, _, backend, cofre = cliente

    def quebra(v):
        raise RuntimeError("cofre do windows recusou")
    monkeypatch.setattr(cofre, "guardar_chave", quebra)
    r = c.post("/api/config/chave", json={"chave": BOA})
    assert r.status_code == 500
    assert "Nao consegui salvar a chave (RuntimeError)" in r.json()["detail"]


def test_cabecalho_recusado_pelo_httpx_vira_erro_tratado(monkeypatch):
    """Mesmo sem passar pela limpeza (ex.: chave antiga guardada suja)."""
    with pytest.raises(ia.ErroIA) as e:
        ia.Anthropic("sk-ant-api03-abc\ndef").responder("oi", max_tokens=1)
    assert e.value.codigo == "chave_suja"
