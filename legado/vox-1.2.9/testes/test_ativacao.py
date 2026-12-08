"""Ativacao por e-mail, de ponta a ponta, contra um Supabase FALSO.

    python -m pytest testes/test_ativacao.py -q

O Supabase falso (supabase/teste/servidor_falso.ts, roda no node) usa a
MESMA logica da Edge Function de verdade (supabase/functions/vox-licenca/
logica.ts), com banco e caixa de e-mail em memoria. O par de chaves Ed25519
e gerado aqui, so para o teste. O cofre do Windows vira um dicionario e o
config.json vai para tmp_path. Nada toca a internet nem o cofre de verdade.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from datetime import timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import ativacao as at  # noqa: E402
import cofre  # noqa: E402
import locais  # noqa: E402

ADMIN = "dono@vox.teste"
NODE = shutil.which("node")


def _node_roda_ts() -> bool:
    """O Supabase falso e .ts: precisa de node que tire os tipos sozinho
    (22.18+/23.6+). O CI do instalador usa node 20 -> pula, nao falha."""
    if not NODE:
        return False
    try:
        r = subprocess.run([NODE, "-p", "process.features.typescript"],
                           capture_output=True, text=True, timeout=20)
        return r.stdout.strip() in ("strip", "transform")
    except (OSError, subprocess.SubprocessError):
        return False


NODE_TS = _node_roda_ts()
precisa_node = pytest.mark.skipif(not NODE_TS, reason="precisa de node com TypeScript (22.18+)")


def _par():
    k = Ed25519PrivateKey.generate()
    priv = base64.b64encode(k.private_bytes(ser.Encoding.DER, ser.PrivateFormat.PKCS8,
                                            ser.NoEncryption())).decode()
    pub = base64.b64encode(k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)).decode()
    return priv, pub, k


class Falso:
    def __init__(self, privada: str, intervalo_ms: int = 0):
        env = {**os.environ, "FALSO_CHAVE_PRIVADA": privada, "FALSO_ADMIN": ADMIN,
               "FALSO_INTERVALO_MS": str(intervalo_ms), "NODE_NO_WARNINGS": "1"}
        self.p = subprocess.Popen([NODE, str(RAIZ / "supabase" / "teste" / "servidor_falso.ts")],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True)
        linha = self.p.stdout.readline()
        m = re.match(r"PORTA (\d+)", linha)
        assert m, "servidor falso nao subiu: " + linha
        self.url = "http://127.0.0.1:" + m.group(1)

    def _get(self, caminho):
        with urllib.request.urlopen(self.url + caminho, timeout=5) as r:
            return json.loads(r.read())

    def caixa(self, para: str) -> list[dict]:
        return [m for m in self._get("/_teste/caixa") if m["para"] == para]

    def codigo(self, email: str) -> str:
        return re.search(r"(\d{6})", self.caixa(email)[-1]["texto"]).group(1)

    def expirar(self, email: str):
        pedido = urllib.request.Request(self.url + "/_teste/expirar", method="POST",
                                        data=json.dumps({"email": email}).encode(),
                                        headers={"apikey": "x"})
        urllib.request.urlopen(pedido, timeout=5).read()

    def fechar(self):
        self.p.kill()
        self.p.wait()


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    guardado: dict[str, str] = {}
    monkeypatch.setattr(cofre, "_ler", lambda conta: guardado.get(conta))
    monkeypatch.setattr(cofre, "_gravar", lambda conta, v: guardado.__setitem__(conta, v))
    monkeypatch.setattr(cofre, "_remover", lambda conta: guardado.pop(conta, None) is not None)
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(locais, "CONFIG", tmp_path / "Config" / "config.json")
    priv, pub, _ = _par()
    arq = tmp_path / "pub.txt"
    arq.write_text(pub)
    monkeypatch.setattr(at, "ARQ_CHAVE_PUBLICA", arq)
    monkeypatch.setattr(at, "INTERVALO_CODIGO_S", 0)
    monkeypatch.setattr(at, "TIMEOUT", 5.0)
    at._acesso.clear()
    falso = Falso(priv)
    monkeypatch.setenv("VOX_SUPABASE_URL", falso.url)
    yield {"falso": falso, "cofre": guardado, "privada": priv}
    falso.fechar()
    at._acesso.clear()


def _entrar(f: Falso, email: str) -> dict:
    """Simula trocar de computador: sessao e licenca vazias, pede codigo e ativa."""
    at.sair()
    r = at.pedir_codigo(email)
    assert "6 dígitos" in r["mensagem"]
    return at.confirmar(email, f.codigo(email))


# ------------------------------------------------------------ cliente ----
@precisa_node
def test_manual_pedido_fica_pendente_e_avisa_o_admin(mundo):
    f = mundo["falso"]
    r = _entrar(f, "cliente@vox.teste")
    assert r["status"] == "pendente" and r["mensagem"] == at.MSG["pendente"]
    assert not at.ativa()
    assert "cliente@vox.teste" in f.caixa(ADMIN)[-1]["texto"]


@precisa_node
def test_fluxo_manual_completo_admin_aprova_e_cliente_ativa(mundo):
    f = mundo["falso"]
    _entrar(f, "cliente@vox.teste")                       # pedido
    adm = _entrar(f, ADMIN)                               # admin entra
    assert adm["status"] == "ativo" and adm["admin"] is True
    lista = at.admin("admin_listar", busca="", status="pendente")["usuarios"]
    assert [u["email"] for u in lista] == ["cliente@vox.teste"]
    assert lista[0]["versao_app"]
    at.admin("admin_acao", operacao="aprovar", email="cliente@vox.teste")
    assert "liberado" in f.caixa("cliente@vox.teste")[-1]["assunto"]

    r = _entrar(f, "cliente@vox.teste")
    assert r["status"] == "ativo" and r["mensagem"] == at.MSG["ativado"]
    assert r["admin"] is False
    assert at.ativa()
    # a licenca guardada no cofre e a assinada pelo servidor
    assert at.conferir_licenca(mundo["cofre"][cofre.CONTA_ATIV_LICENCA], "cliente@vox.teste")


@precisa_node
def test_aprovacao_automatica_libera_na_hora(mundo):
    f = mundo["falso"]
    _entrar(f, ADMIN)
    assert at.admin("admin_aprovacao", modo="automatica")["aprovacao"] == "automatica"
    r = _entrar(f, "novo@vox.teste")
    assert r["status"] == "ativo" and at.ativa()


@precisa_node
def test_liberar_novo_usuario_pelo_admin(mundo):
    f = mundo["falso"]
    _entrar(f, ADMIN)
    m = at.admin("admin_liberar", email="Amigo@Vox.Teste ")["mensagem"]
    assert "amigo@vox.teste liberado" in m
    assert "Receber código" in f.caixa("amigo@vox.teste")[-1]["texto"]  # passo a passo
    r = _entrar(f, "amigo@vox.teste")
    assert r["status"] == "ativo" and at.ativa()


@precisa_node
def test_bloqueio_vale_na_proxima_checagem(mundo, monkeypatch):
    f = mundo["falso"]
    _entrar(f, ADMIN)
    at.admin("admin_liberar", email="alvo@vox.teste")
    _entrar(f, "alvo@vox.teste")
    assert at.ativa()
    sessao_alvo = mundo["cofre"][cofre.CONTA_ATIV_SESSAO]

    _entrar(f, ADMIN)
    at.admin("admin_acao", operacao="bloquear", email="alvo@vox.teste")

    # volta a ser o computador do cliente, com o checado de ontem
    at.sair()
    at._acesso.clear()
    mundo["cofre"][cofre.CONTA_ATIV_SESSAO] = sessao_alvo
    locais.gravar_config({"ativacao": {"email": "alvo@vox.teste", "status": "ativo",
                                       "checado_em": "2020-01-01T00:00:00+00:00"}})
    assert at.checar_se_preciso()["status"] == "bloqueado"
    assert not at.ativa()
    assert cofre.CONTA_ATIV_LICENCA not in mundo["cofre"]
    e = at.estado()
    assert e["status"] == "bloqueado" and e["mensagem"] == "Seu acesso foi suspenso. Fale com o suporte."


@precisa_node
def test_quem_nao_e_admin_leva_403(mundo):
    f = mundo["falso"]
    _entrar(f, ADMIN)
    at.admin("admin_liberar", email="comum@vox.teste")
    _entrar(f, "comum@vox.teste")
    with pytest.raises(at.Falha) as e:
        at.admin("admin_listar")
    assert e.value.http == 403 and str(e.value) == "Só o administrador pode fazer isso."
    with pytest.raises(at.Falha):
        at.admin("admin_acao", operacao="aprovar", email="comum@vox.teste")


# ------------------------------------------------------------- codigo ----
@precisa_node
def test_codigo_errado_e_expirado_tem_mensagens_diferentes(mundo, monkeypatch):
    f = mundo["falso"]
    at.pedir_codigo("c@vox.teste")
    with pytest.raises(at.Falha) as e:
        at.confirmar("c@vox.teste", "000000" if f.codigo("c@vox.teste") != "000000" else "111111")
    assert str(e.value) == "Código errado. Confira os 6 dígitos."
    f.expirar("c@vox.teste")
    cfg = at._cfg()
    at._gravar_cfg(codigo_em=float(cfg["codigo_em"]) - 2 * at.VALIDADE_CODIGO_S)
    with pytest.raises(at.Falha) as e:
        at.confirmar("c@vox.teste", f.codigo("c@vox.teste"))
    assert str(e.value) == "Esse código expirou. Peça um novo."
    with pytest.raises(at.Falha) as e:
        at.confirmar("c@vox.teste", "12")
    assert e.value.http == 400


@precisa_node
def test_limite_de_pedidos_de_codigo(mundo, monkeypatch):
    monkeypatch.setattr(at, "INTERVALO_CODIGO_S", 60)
    at.pedir_codigo("d@vox.teste")
    with pytest.raises(at.Falha) as e:
        at.pedir_codigo("d@vox.teste")
    assert e.value.http == 429 and "1 minuto" in str(e.value)
    with pytest.raises(at.Falha) as e:
        at.pedir_codigo("nao-e-email")
    assert e.value.http == 400


@precisa_node
def test_limite_do_servidor_vira_mensagem_clara(monkeypatch, mundo):
    mundo["falso"].fechar()
    f = Falso(mundo["privada"], intervalo_ms=60_000)
    monkeypatch.setenv("VOX_SUPABASE_URL", f.url)
    try:
        at.pedir_codigo("e@vox.teste")
        at._gravar_cfg(codigo_em=0)  # passa a trava local; o servidor barra
        with pytest.raises(at.Falha) as e:
            at.pedir_codigo("e@vox.teste")
        assert e.value.http == 429 and "Muitos pedidos" in str(e.value)
    finally:
        f.fechar()


# ----------------------------------------------------- offline e fraude ----
@precisa_node
def test_sem_internet_vale_ate_7_dias(mundo, monkeypatch):
    f = mundo["falso"]
    _entrar(f, ADMIN)
    at.admin("admin_liberar", email="off@vox.teste")
    _entrar(f, "off@vox.teste")
    monkeypatch.setenv("VOX_SUPABASE_URL", "http://127.0.0.1:9")
    at._acesso.clear()
    at._gravar_cfg(checado_em="2020-01-01T00:00:00+00:00")
    r = at.checar_se_preciso()
    assert r["feito"] == "falhou" and r["motivo"] == at.MSG["sem_internet"]
    assert at.ativa()                                  # dia 0: vale
    real = at._agora
    monkeypatch.setattr(at, "_agora", lambda: real() + timedelta(days=6, hours=23))
    assert at.ativa()                                  # quase 7 dias: vale
    monkeypatch.setattr(at, "_agora", lambda: real() + timedelta(days=7, hours=1))
    assert not at.ativa()                              # passou de 7: para
    assert at.estado()["status"] == "expirada"
    with pytest.raises(at.Falha) as e:
        at.pedir_codigo("x@vox.teste")
    assert str(e.value) == "Sem internet. Confira a conexão e tente de novo."


@precisa_node
def test_licenca_assinada_por_outra_chave_nao_vale(mundo):
    _, _, outra = _par()
    dados = json.dumps({"v": 1, "email": "f@vox.teste", "status": "ativo",
                        "valida_ate": "2999-01-01T00:00:00Z"}).encode()
    b = lambda x: base64.urlsafe_b64encode(x).decode().rstrip("=")  # noqa: E731
    falsa = b(dados) + "." + b(outra.sign(dados))
    with pytest.raises(ValueError):
        at.conferir_licenca(falsa)
    mundo["cofre"][cofre.CONTA_ATIV_LICENCA] = falsa
    at._gravar_cfg(email="f@vox.teste", status="ativo")
    assert not at.ativa()


@precisa_node
def test_sem_chave_publica_a_ativacao_fica_desligada(mundo, monkeypatch, tmp_path):
    monkeypatch.setattr(at, "ARQ_CHAVE_PUBLICA", tmp_path / "nao-existe.txt")
    assert not at.configurado()
    assert at.estado()["configurado"] is False
    assert not at.ativa()
    assert at.checar_se_preciso() == {"feito": "nada"}


@precisa_node
def test_rotas_do_app_e_trava_de_exportar(mundo, monkeypatch):
    from fastapi.testclient import TestClient
    import app as backend
    monkeypatch.setattr(backend.lic, "ativa", lambda: False)
    c = TestClient(backend.app)
    e = c.get("/api/ativacao").json()
    assert e["configurado"] is True and e["licenciado"] is False and e["via"] is None
    r = c.post("/api/ativacao/codigo", json={"email": "rota@vox.teste"})
    assert r.status_code == 200, r.text
    r = c.post("/api/ativacao/confirmar", json={"email": "rota@vox.teste", "codigo": "1"})
    assert r.status_code == 400 and "6 números" in r.json()["detail"]
    r = c.get("/api/ativacao/admin/usuarios")
    assert r.status_code == 401
    assert backend._licenciado() is False


# ------------------------------------------- gerar chave (quem vende) ----
def test_gerar_chave_so_no_computador_de_quem_vende(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app as backend
    import licenca as lic
    c = TestClient(backend.app)
    monkeypatch.delenv("VOX_SEGREDO_LICENCA", raising=False)
    assert lic.gerador_disponivel() is False
    r = c.post("/api/licenca/gerar", json={"cliente": "x@y.com"})
    assert r.status_code == 403

    monkeypatch.setenv("VOX_SEGREDO_LICENCA", "segredo-so-do-teste")
    monkeypatch.setattr(lic, "SEGREDO", b"segredo-so-do-teste")
    assert lic.gerador_disponivel() is True
    assert c.post("/api/licenca/gerar", json={"cliente": "  "}).status_code == 400
    r = c.post("/api/licenca/gerar", json={"cliente": "Cliente  Novo@vox.teste", "maquinas": 3})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cliente"] == "Cliente Novo@vox.teste" and d["maquinas"] == 3
    info = lic.conferir(d["chave"])        # a chave gerada passa na conferencia do app
    assert info["cliente"] == "Cliente Novo@vox.teste"
