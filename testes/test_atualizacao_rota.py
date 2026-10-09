"""O botao "Atualizar" dentro do app: consulta, baixa, confere e abre o
instalador -- e fecha o app para ele trocar os arquivos.

    python -m pytest testes/test_atualizacao_rota.py -q

Tudo aqui e com GitHub e instalador FALSOS: o teste nunca toca a rede nem
roda executavel nenhum.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import atualizacao  # noqa: E402
import versao  # noqa: E402

NOVA = {
    "versao": "9.9.9", "nova": True, "atual": versao.VERSAO,
    "novidades": "- legenda na regua certa\n- desfazer por pedido",
    "publicada_em": "2026-10-10T00:00:00Z",
    "instalador": {"nome": "VOX-Videos-Setup-9.9.9.exe",
                   "url": "https://exemplo/setup.exe", "bytes": 1234},
    "soma_url": "https://exemplo/setup.sha256",
    "pagina": "https://exemplo/release",
}


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    """Backend com cache isolado e o encerramento do app trocado por um
    registro -- senao `os._exit` derrubaria o pytest junto."""
    import app as backend
    import locais
    monkeypatch.setattr(locais, "CACHE", tmp_path / "cache")
    registro = {"encerrou": 0, "instalou": [], "baixou": []}
    monkeypatch.setattr(backend, "_encerrar_para_instalar",
                        lambda *a, **k: registro.__setitem__(
                            "encerrou", registro["encerrou"] + 1))
    monkeypatch.setattr(atualizacao, "instalar",
                        lambda caminho, **k: registro["instalou"].append(caminho))
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False), registro


def esperar(cliente, tid: str) -> dict:
    for _ in range(200):
        t = cliente.get("/api/tarefas/%s" % tid).json()
        if t["estado"] != "rodando":
            return t
        time.sleep(0.02)
    raise AssertionError("a tarefa de atualizacao nao terminou")


# ------------------------------------------------------------ consulta ----
def test_sem_internet_nao_e_erro(mundo, monkeypatch):
    cliente, _ = mundo
    monkeypatch.setattr(atualizacao, "ultima", lambda: None)
    r = cliente.get("/api/atualizacao")
    assert r.status_code == 200
    d = r.json()
    assert d["offline"] is True and d["disponivel"] is False
    assert d["atual"] == versao.VERSAO


def test_versao_nova_aparece_com_o_que_a_tela_mostra(mundo, monkeypatch):
    cliente, _ = mundo
    monkeypatch.setattr(atualizacao, "ultima", lambda: dict(NOVA))
    d = cliente.get("/api/atualizacao").json()
    assert d["disponivel"] is True and d["offline"] is False
    assert d["versao"] == "9.9.9" and d["bytes"] == 1234
    assert "legenda" in d["novidades"]


def test_ja_na_ultima_versao(mundo, monkeypatch):
    cliente, _ = mundo
    monkeypatch.setattr(atualizacao, "ultima",
                        lambda: {**NOVA, "versao": versao.VERSAO, "nova": False})
    d = cliente.get("/api/atualizacao").json()
    assert d["disponivel"] is False and d["incompleta"] is False


def test_publicada_sem_soma_nao_e_oferecida(mundo, monkeypatch):
    """Release sem .sha256: existe, mas nao se baixa. A tela diz isso."""
    cliente, _ = mundo
    monkeypatch.setattr(atualizacao, "ultima", lambda: {**NOVA, "soma_url": None})
    d = cliente.get("/api/atualizacao").json()
    assert d["disponivel"] is False and d["incompleta"] is True


def test_config_traz_a_versao(mundo):
    cliente, _ = mundo
    assert cliente.get("/api/config").json()["versao"] == versao.VERSAO


# ------------------------------------------------------------ instalar ----
def test_instalar_baixa_confere_abre_e_fecha_o_app(mundo, monkeypatch):
    cliente, reg = mundo
    import locais
    monkeypatch.setattr(atualizacao, "ultima", lambda: dict(NOVA))

    def baixar_falso(info, destino=None, progresso=None):
        # o destino tem de ficar na base da pessoa (fora do C:), nao no TEMP
        assert destino is not None
        assert Path(destino).is_relative_to(locais.CACHE)
        for f in (0.5, 1.0):
            progresso(f)
        Path(destino).parent.mkdir(parents=True, exist_ok=True)
        Path(destino).write_bytes(b"MZ-de-mentira")
        reg["baixou"].append(destino)
        return Path(destino)
    monkeypatch.setattr(atualizacao, "baixar", baixar_falso)

    t = cliente.post("/api/atualizacao/instalar").json()
    fim = esperar(cliente, t["id"])
    assert fim["estado"] == "ok", fim.get("erro")
    assert fim["resultado"]["versao"] == "9.9.9"
    assert [e["estado"] for e in fim["etapas"]] == ["ok"] * 4
    assert reg["instalou"] == reg["baixou"] and len(reg["instalou"]) == 1
    assert reg["encerrou"] == 1, "o app tem de fechar para o instalador trocar os arquivos"


def test_soma_errada_nao_instala_nem_fecha(mundo, monkeypatch):
    cliente, reg = mundo
    monkeypatch.setattr(atualizacao, "ultima", lambda: dict(NOVA))

    def baixar_falso(info, destino=None, progresso=None):
        raise atualizacao.FalhaNaAtualizacao(
            "O arquivo baixado não confere com o que foi publicado. "
            "Nada foi instalado.")
    monkeypatch.setattr(atualizacao, "baixar", baixar_falso)

    t = cliente.post("/api/atualizacao/instalar").json()
    fim = esperar(cliente, t["id"])
    assert fim["estado"] == "erro"
    assert "não confere" in fim["erro"]
    assert reg["instalou"] == [] and reg["encerrou"] == 0


def test_instalar_sem_internet_explica(mundo, monkeypatch):
    cliente, reg = mundo
    monkeypatch.setattr(atualizacao, "ultima", lambda: None)
    fim = esperar(cliente, cliente.post("/api/atualizacao/instalar").json()["id"])
    assert fim["estado"] == "erro" and "internet" in fim["erro"]
    assert reg["encerrou"] == 0


def test_instalar_quando_ja_esta_na_ultima(mundo, monkeypatch):
    cliente, reg = mundo
    monkeypatch.setattr(atualizacao, "ultima",
                        lambda: {**NOVA, "versao": versao.VERSAO, "nova": False})
    fim = esperar(cliente, cliente.post("/api/atualizacao/instalar").json()["id"])
    assert fim["estado"] == "erro" and "mais recente" in fim["erro"]
    assert reg["instalou"] == [] and reg["encerrou"] == 0
