"""Licenca conferida no site: ativar, revalidar, reenviar a chave e comprar.

    python -m pytest testes/test_licenca_online.py -q

O "site" e um servidor HTTP local (127.0.0.1, porta livre) com respostas
programadas; o cofre do Windows e trocado por um dicionario e as pastas de
dados por tmp_path. Nada aqui toca a internet nem o cofre de verdade.
"""

from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import cofre  # noqa: E402
import licenca as lic  # noqa: E402
import licenca_online as lo  # noqa: E402
import locais  # noqa: E402


class Site:
    """Servidor falso. `respostas[caminho] = (status, corpo)`; guarda os pedidos."""

    def __init__(self):
        self.respostas: dict[str, tuple[int, object]] = {}
        self.pedidos: list[tuple[str, dict]] = []
        site = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("content-length") or 0)
                corpo = json.loads(self.rfile.read(n) or b"{}")
                site.pedidos.append((self.path, corpo))
                status, resp = site.respostas.get(self.path, (404, {}))
                cru = resp if isinstance(resp, bytes) else json.dumps(resp).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(cru)))
                self.end_headers()
                self.wfile.write(cru)

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def fechar(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    guardado: dict[str, str] = {}
    monkeypatch.setattr(cofre, "licenca", lambda: guardado.get("k"))
    monkeypatch.setattr(cofre, "guardar_licenca",
                        lambda v: guardado.__setitem__("k", v))
    monkeypatch.setattr(cofre, "remover_licenca",
                        lambda: guardado.pop("k", None) is not None)
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(locais, "CONFIG", tmp_path / "Config" / "config.json")
    monkeypatch.setattr(lic, "SEGREDO", b"segredo-so-do-teste")
    monkeypatch.setattr(lo, "TIMEOUT", 3.0)
    abertos: list[str] = []
    monkeypatch.setattr(lo.webbrowser, "open", lambda u: abertos.append(u) or True)
    site = Site()
    monkeypatch.setenv("VOX_SITE_URL", site.url)
    yield {"cofre": guardado, "site": site, "abertos": abertos,
           "chave": lic.emitir("Cliente Teste", 2)}
    site.fechar()


def _sem_internet(monkeypatch):
    # porta 9 em 127.0.0.1: conexao recusada na hora
    monkeypatch.setenv("VOX_SITE_URL", "http://127.0.0.1:9")


# ------------------------------------------------------------ site_url ----
def test_site_url_ambiente_ganha_do_config_que_ganha_do_padrao(mundo, monkeypatch):
    locais.gravar_config({"site_url": "https://config.exemplo/"})
    assert lo.site_url() == mundo["site"].url
    monkeypatch.delenv("VOX_SITE_URL")
    assert lo.site_url() == "https://config.exemplo"
    locais.gravar_config({"site_url": ""})
    assert lo.site_url() == lo.SITE_PADRAO
    locais.gravar_config({"site_url": "javascript:alert(1)"})
    assert lo.site_url() == lo.SITE_PADRAO


# -------------------------------------------------------------- ativar ----
def test_ativar_confirmada_no_site(mundo):
    mundo["site"].respostas["/api/licenca/validar"] = (
        200, {"ok": True, "maquinas": 2, "usadas": 1})
    r = lo.ativar(mundo["chave"])
    assert r["cliente"] == "Cliente Teste"
    assert r["validacao"]["status"] == "ok"
    assert r["mensagem"] == lo.MSG_ATIVADA
    assert mundo["cofre"]["k"] == mundo["chave"]
    caminho, corpo = mundo["site"].pedidos[0]
    assert caminho == "/api/licenca/validar"
    assert corpo["chave"] == mundo["chave"]
    assert corpo["maquina"] == lic.impressao_da_maquina()
    # o arquivo de validacao nao guarda a chave
    assert mundo["chave"] not in lo._arquivo().read_text(encoding="utf-8")


@pytest.mark.parametrize("motivo", ["revogada", "limite_maquinas", "inexistente"])
def test_ativar_recusada_nao_grava(mundo, motivo):
    mundo["site"].respostas["/api/licenca/validar"] = (
        403, {"ok": False, "motivo": motivo})
    with pytest.raises(lo.Recusada) as e:
        lo.ativar(mundo["chave"])
    assert e.value.motivo == motivo
    assert str(e.value) == lo.MSG_RECUSA[motivo]
    assert "k" not in mundo["cofre"]


def test_ativar_chave_falsa_nem_chega_no_site(mundo):
    with pytest.raises(lic.LicencaInvalida):
        lo.ativar("VOX-AAAA-BBBB")
    assert mundo["site"].pedidos == []


def test_ativar_sem_internet_ativa_pendente(mundo, monkeypatch):
    _sem_internet(monkeypatch)
    r = lo.ativar(mundo["chave"])
    assert r["validacao"]["status"] == "pendente"
    assert r["mensagem"] == lo.MSG_PENDENTE
    assert mundo["cofre"]["k"] == mundo["chave"]


@pytest.mark.parametrize("resp", [(500, {"erro": "x"}), (200, b"<html>"), (200, {})])
def test_site_fora_do_ar_ou_resposta_estranha_conta_como_sem_internet(mundo, resp):
    mundo["site"].respostas["/api/licenca/validar"] = resp
    r = lo.ativar(mundo["chave"])
    assert r["validacao"]["status"] == "pendente"


# ----------------------------------------------------------- revalidar ----
def _ativa_ok(mundo, quando: datetime):
    mundo["cofre"]["k"] = mundo["chave"]
    lo._gravar(mundo["chave"], "ok")
    d = lo.ler_validacao()
    d["em"] = quando.isoformat(timespec="seconds")
    lo._arquivo().write_text(json.dumps(d), encoding="utf-8")


def test_revalida_so_depois_de_7_dias(mundo):
    _ativa_ok(mundo, datetime.now() - timedelta(days=3))
    assert lo.revalidar_se_preciso() == {"feito": "nada"}
    assert mundo["site"].pedidos == []
    _ativa_ok(mundo, datetime.now() - timedelta(days=8))
    mundo["site"].respostas["/api/licenca/validar"] = (200, {"ok": True})
    assert lo.revalidar_se_preciso() == {"feito": "confirmada"}
    assert len(mundo["site"].pedidos) == 1


def test_sem_licenca_nao_revalida(mundo):
    assert lo.revalidar_se_preciso() == {"feito": "nada"}
    assert mundo["site"].pedidos == []


@pytest.mark.parametrize("motivo", ["revogada", "inexistente"])
def test_revogada_ou_inexistente_desativa(mundo, motivo):
    _ativa_ok(mundo, datetime.now() - timedelta(days=30))
    mundo["site"].respostas["/api/licenca/validar"] = (
        403, {"ok": False, "motivo": motivo})
    r = lo.revalidar_se_preciso()
    assert r == {"feito": "desativada", "motivo": motivo}
    assert "k" not in mundo["cofre"]
    assert lo.resumo_validacao()["status"] == motivo
    assert lo.resumo_validacao()["mensagem"] == lo.MSG_RECUSA[motivo]


def test_limite_de_maquinas_na_revalidacao_nao_desativa(mundo):
    _ativa_ok(mundo, datetime.now() - timedelta(days=30))
    mundo["site"].respostas["/api/licenca/validar"] = (
        403, {"ok": False, "motivo": "limite_maquinas"})
    assert lo.revalidar_se_preciso()["feito"] == "mantida"
    assert mundo["cofre"]["k"] == mundo["chave"]


def test_sem_internet_na_revalidacao_nunca_desativa(mundo, monkeypatch):
    _ativa_ok(mundo, datetime.now() - timedelta(days=60))
    _sem_internet(monkeypatch)
    assert lo.revalidar_se_preciso() == {"feito": "sem_internet"}
    assert mundo["cofre"]["k"] == mundo["chave"]


def test_pendente_tenta_de_novo_na_proxima_abertura(mundo, monkeypatch):
    _sem_internet(monkeypatch)
    lo.ativar(mundo["chave"])
    assert lo.precisa_revalidar()
    monkeypatch.setenv("VOX_SITE_URL", mundo["site"].url)
    mundo["site"].respostas["/api/licenca/validar"] = (200, {"ok": True})
    assert lo.revalidar_se_preciso() == {"feito": "confirmada"}
    assert not lo.precisa_revalidar()


def test_chave_antiga_sem_registro_so_cai_se_revogada(mundo):
    """Chave ativada antes desta versao: o site pode nao conhece-la."""
    mundo["cofre"]["k"] = mundo["chave"]          # sem licenca_validacao.json
    mundo["site"].respostas["/api/licenca/validar"] = (
        404, {"ok": False, "motivo": "inexistente"})
    assert lo.revalidar_se_preciso()["feito"] == "mantida"
    assert mundo["cofre"]["k"] == mundo["chave"]


def test_revalidar_nunca_levanta(mundo, monkeypatch):
    mundo["cofre"]["k"] = mundo["chave"]

    def explode(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(lo, "validar_online", explode)
    assert lo.revalidar_se_preciso()["feito"] == "erro"


# ------------------------------------------------------------ reenviar ----
def test_reenviar(mundo, monkeypatch):
    s = mundo["site"]
    s.respostas["/api/licenca/reenviar"] = (200, {"ok": True})
    r = lo.reenviar(" pessoa@exemplo.com ")
    assert r == {"ok": True, "mensagem": lo.MSG_REENVIO_OK, "http": 200}
    assert s.pedidos[-1] == ("/api/licenca/reenviar", {"email": "pessoa@exemplo.com"})

    n = len(s.pedidos)
    assert lo.reenviar("sem-arroba")["http"] == 400
    assert len(s.pedidos) == n                       # nem foi ao site

    s.respostas["/api/licenca/reenviar"] = (429, {"ok": False})
    assert lo.reenviar("a@b.co") == {"ok": False, "mensagem": lo.MSG_MUITOS, "http": 429}
    s.respostas["/api/licenca/reenviar"] = (500, {})
    assert lo.reenviar("a@b.co")["http"] == 502
    _sem_internet(monkeypatch)
    assert lo.reenviar("a@b.co") == {"ok": False, "mensagem": lo.MSG_SEM_INTERNET, "http": 503}


# ------------------------------------------------------------- comprar ----
def test_comprar_abre_so_o_site_configurado(mundo):
    r = lo.comprar("a@b.co")
    assert r["ok"] is True
    assert r["url"] == mundo["site"].url + "/comprar?email=a%40b.co"
    assert mundo["abertos"] == [r["url"]]
    assert lo.abrir_no_navegador("https://outro.exemplo/comprar") is False
    assert lo.abrir_no_navegador(mundo["site"].url + ".evil.com/x") is False
    assert lo.comprar("nao-e-email")["http"] == 400


# -------------------------------------------------------------- rotas ----
@pytest.fixture
def cliente(mundo):
    import app as backend
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False)


def test_rotas_da_licenca(mundo, cliente):
    s = mundo["site"]
    d = cliente.get("/api/licenca").json()
    assert d["ativa"] is False
    assert d["preco"] == "R$ 470,00"
    assert d["url_comprar"] == s.url + "/comprar"

    s.respostas["/api/licenca/validar"] = (403, {"ok": False, "motivo": "revogada"})
    r = cliente.post("/api/licenca", json={"chave": mundo["chave"]})
    assert r.status_code == 403
    assert r.json()["detail"]["mensagem"] == lo.MSG_RECUSA["revogada"]

    r = cliente.post("/api/licenca", json={"chave": "VOX-XX-YY"})
    assert r.status_code == 400

    s.respostas["/api/licenca/validar"] = (200, {"ok": True})
    r = cliente.post("/api/licenca", json={"chave": mundo["chave"]})
    assert r.status_code == 200 and r.json()["validacao"]["status"] == "ok"
    d = cliente.get("/api/licenca").json()
    assert d["ativa"] is True and d["validacao"]["status"] == "ok"
    assert cliente.get("/api/config").json()["licenca"]["preco"] == "R$ 470,00"

    s.respostas["/api/licenca/reenviar"] = (200, {"ok": True})
    r = cliente.post("/api/licenca/reenviar", json={"email": "a@b.co"})
    assert r.status_code == 200 and r.json()["mensagem"] == lo.MSG_REENVIO_OK
    r = cliente.post("/api/licenca/reenviar", json={"email": "x"})
    assert r.status_code == 400 and r.json()["detail"] == lo.MSG_EMAIL_INVALIDO

    r = cliente.post("/api/licenca/comprar")
    assert r.status_code == 200
    assert r.json() == {"aberto": True, "url": s.url + "/comprar", "preco": "R$ 470,00"}


# ------------------------------------------------------------ sem site ----
def test_sem_site_configurado_vale_a_conferencia_offline(mundo, monkeypatch):
    """14/10/2026: o padrao antigo (vox-site.vercel.app) nao era nosso. Sem
    site, a chave ativa so pela conferencia offline e nada vai para a rede;
    comprar e reenviar respondem indisponivel e a tela esconde os dois."""
    monkeypatch.delenv("VOX_SITE_URL")
    assert lo.site_url() == "" and not lo.tem_site()
    r = lo.ativar(mundo["chave"])
    assert r["mensagem"] == lo.MSG_ATIVADA and mundo["cofre"]["k"] == mundo["chave"]
    assert mundo["site"].pedidos == []
    assert lo.url_comprar() == ""
    assert lo.comprar()["http"] == 503 and mundo["abertos"] == []
    assert lo.reenviar("a@b.com")["http"] == 503
