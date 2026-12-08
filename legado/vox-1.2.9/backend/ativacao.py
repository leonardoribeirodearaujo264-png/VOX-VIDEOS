"""Ativacao do VOX por e-mail (codigo de 6 digitos) com o Supabase.

Fluxo:
* `pedir_codigo(email)`: o Supabase Auth manda o codigo (SMTP do Resend).
* `confirmar(email, codigo)`: troca o codigo por uma sessao e pergunta a
  Edge Function `vox-licenca` o status. Ativo -> ela devolve uma LICENCA
  assinada com Ed25519; o app confere a assinatura com a chave PUBLICA
  abaixo e guarda licenca + sessao no cofre do Windows.
* Checagem diaria (`checar_se_preciso`): pergunta o status de novo.
  Bloqueado -> a licenca sai do cofre na hora. Sem internet -> a licenca
  continua valendo ate `valida_ate` (7 dias desde a ultima confirmacao).

No app so existem a URL do projeto, a chave PUBLICA "publishable" do
Supabase (feita para ficar em app) e a chave PUBLICA Ed25519. A chave
privada e a de servico ficam so nos segredos do Supabase.

Sem a chave publica Ed25519 (`chave_publica()` vazia) a ativacao fica
DESLIGADA e o app segue como antes (`configurado() == False`).

As chaves antigas VOX-... (licenca.py) continuam valendo: quem decide o
"licenciado" e o app.py, juntando as duas.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cofre  # noqa: E402
import locais  # noqa: E402
import versao  # noqa: E402

SUPABASE_URL = "https://kowvirpomwjkusskahag.supabase.co"
SUPABASE_CHAVE_PUBLICA = "sb_publishable_Ec733Lvau5H9TJk_Qw7rKQ_aIcrg2QE"
FUNCAO = "/functions/v1/smart-action"  # nome que o painel do Supabase deu (slug nao muda)
# preenchido por _ferramentas/gerar_chave_ativacao.py (so a PUBLICA)
ARQ_CHAVE_PUBLICA = Path(__file__).resolve().parent / "ativacao_chave_publica.txt"

TIMEOUT = 10.0
HORAS_CHECAGEM = 24
INTERVALO_CODIGO_S = 60
VALIDADE_CODIGO_S = 3600

MSG = {
    "email_invalido": "Digite um e-mail válido.",
    "codigo_enviado": "Enviamos um código de 6 dígitos para {email}. Ele vale por 1 hora. Olhe também o spam.",
    "espere": "Espere 1 minuto antes de pedir outro código.",
    "muitos": "Muitos pedidos de código. Espere alguns minutos e tente de novo.",
    "codigo_formato": "O código tem 6 números. Confira o e-mail.",
    "codigo_errado": "Código errado. Confira os 6 dígitos.",
    "codigo_expirado": "Esse código expirou. Peça um novo.",
    "sem_internet": "Sem internet. Confira a conexão e tente de novo.",
    "fora": "O servidor de ativação não respondeu. Tente de novo em alguns minutos.",
    "pendente": "Pedido recebido. Você recebe um e-mail assim que o seu acesso for liberado.",
    "bloqueado": "Seu acesso foi suspenso. Fale com o suporte.",
    "ativado": "VOX ativado.",
    "entrar_de_novo": "Entre de novo: peça um código para o seu e-mail.",
    "so_admin": "Só o administrador pode fazer isso.",
    "licenca_invalida": "A licença recebida não confere. Fale com o suporte.",
}

_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")
_acesso: dict[str, object] = {}  # access token so em memoria: {"token", "ate"}


class Falha(RuntimeError):
    """Erro com mensagem pronta para a tela e o status HTTP para o app.py."""

    def __init__(self, http: int, mensagem: str):
        super().__init__(mensagem)
        self.http = http


# ------------------------------------------------------------- config ----
def url_base() -> str:
    return (os.environ.get("VOX_SUPABASE_URL") or SUPABASE_URL).rstrip("/")


def chave_api() -> str:
    return os.environ.get("VOX_SUPABASE_CHAVE") or SUPABASE_CHAVE_PUBLICA


def chave_publica() -> str:
    try:
        return ARQ_CHAVE_PUBLICA.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def configurado() -> bool:
    return bool(chave_publica())


def _cfg() -> dict:
    d = locais._ler_config().get("ativacao")
    return d if isinstance(d, dict) else {}


def _gravar_cfg(**campos) -> dict:
    d = {**_cfg(), **campos}
    locais.gravar_config({"ativacao": d})
    return d


def _agora() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------- http ----
def _req(caminho: str, corpo: dict, token: str | None = None) -> tuple[int | None, dict]:
    """POST JSON. (None, {}) = sem internet / servidor nao respondeu."""
    cab = {"Content-Type": "application/json", "apikey": chave_api()}
    if token:
        cab["Authorization"] = "Bearer " + token
    pedido = urllib.request.Request(url_base() + caminho, data=json.dumps(corpo).encode(),
                                    headers=cab, method="POST")
    try:
        with urllib.request.urlopen(pedido, timeout=TIMEOUT) as r:
            cru, st = r.read(), r.status
    except urllib.error.HTTPError as e:
        cru, st = e.read(), e.code
    except (urllib.error.URLError, OSError, TimeoutError):
        return None, {}
    try:
        d = json.loads(cru or b"{}")
    except ValueError:
        d = {}
    return st, d if isinstance(d, dict) else {}


# ------------------------------------------------------------ licenca ----
def _de_b64url(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def conferir_licenca(texto: str, email: str | None = None) -> dict:
    """Assinatura Ed25519 + campos. Devolve os dados ou levanta ValueError."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    pub = chave_publica()
    if not pub:
        raise ValueError("ativação não configurada")
    try:
        dados_b64, ass_b64 = texto.strip().split(".")
        dados = _de_b64url(dados_b64)
        Ed25519PublicKey.from_public_bytes(base64.b64decode(pub)).verify(_de_b64url(ass_b64), dados)
        d = json.loads(dados)
    except (ValueError, InvalidSignature, TypeError) as e:
        raise ValueError("assinatura não confere") from e
    if d.get("v") != 1 or d.get("status") != "ativo":
        raise ValueError("licença fora do formato")
    if email and str(d.get("email", "")).lower() != email.lower():
        raise ValueError("licença de outro e-mail")
    return d


def _licenca_valida() -> dict | None:
    texto = cofre.ativacao_licenca()
    if not texto:
        return None
    try:
        d = conferir_licenca(texto, _cfg().get("email"))
        if _agora() > datetime.fromisoformat(str(d["valida_ate"]).replace("Z", "+00:00")):
            return None
        return d
    except (ValueError, KeyError):
        return None


def ativa() -> bool:
    """Licenca por e-mail valida AGORA (assinatura, e-mail e prazo offline)."""
    if not configurado():
        return False
    try:
        return _cfg().get("status") != "bloqueado" and _licenca_valida() is not None
    except cofre.CofreIndisponivel:
        return False


def estado() -> dict:
    c = _cfg()
    try:
        lic = _licenca_valida() if configurado() else None
    except cofre.CofreIndisponivel:
        lic = None
    status = c.get("status") or "sem"
    if status == "ativo" and not lic:
        # passou dos 7 dias sem confirmar (ou a licenca sumiu do cofre)
        status = "sem" if not c.get("email") else "expirada"
    msg = {"pendente": MSG["pendente"], "bloqueado": MSG["bloqueado"],
           "expirada": "Faz mais de 7 dias que o VOX não confirma o seu acesso. "
                       "Conecte à internet e clique em \"Verificar de novo\"."}.get(status)
    return {
        "configurado": configurado(),
        "email": c.get("email"),
        "status": status,
        "admin": bool(c.get("admin")) and status == "ativo",
        "valida_ate": lic.get("valida_ate") if lic else None,
        "checado_em": c.get("checado_em"),
        "mensagem": msg,
    }


# ------------------------------------------------------------- sessao ----
def _guardar_sessao(d: dict) -> None:
    ref = d.get("refresh_token")
    if ref:
        cofre.guardar_ativacao_sessao(str(ref))
    if d.get("access_token"):
        _acesso["token"] = d["access_token"]
        _acesso["ate"] = time.time() + float(d.get("expires_in") or 3600) - 60


def _token() -> str | None:
    """Access token valido (renova com o refresh token). None = sem sessao."""
    if _acesso.get("token") and float(_acesso.get("ate") or 0) > time.time():
        return str(_acesso["token"])
    ref = cofre.ativacao_sessao()
    if not ref:
        return None
    st, d = _req("/auth/v1/token?grant_type=refresh_token", {"refresh_token": ref})
    if st is None:
        raise Falha(503, MSG["sem_internet"])
    if st != 200 or not d.get("access_token"):
        cofre.remover_ativacao()  # sessao morta: pede codigo de novo
        _acesso.clear()
        _gravar_cfg(status="sem", admin=False)
        return None
    _guardar_sessao(d)
    return str(_acesso["token"])


# -------------------------------------------------------------- fluxo ----
def pedir_codigo(email: str) -> dict:
    email = (email or "").strip().lower()
    if not _EMAIL.match(email):
        raise Falha(400, MSG["email_invalido"])
    c = _cfg()
    if c.get("email") == email and time.time() - float(c.get("codigo_em") or 0) < INTERVALO_CODIGO_S:
        raise Falha(429, MSG["espere"])
    st, _ = _req("/auth/v1/otp", {"email": email, "create_user": True})
    if st is None:
        raise Falha(503, MSG["sem_internet"])
    if st == 429:
        raise Falha(429, MSG["muitos"])
    if st >= 400:
        raise Falha(502, MSG["fora"])
    if c.get("email") != email:
        cofre.remover_ativacao()
        _acesso.clear()
    _gravar_cfg(email=email, codigo_em=time.time(), status="codigo_enviado", admin=False)
    return {"ok": True, "mensagem": MSG["codigo_enviado"].format(email=email)}


def confirmar(email: str, codigo: str) -> dict:
    email = (email or "").strip().lower()
    codigo = re.sub(r"\D", "", codigo or "")
    if not _EMAIL.match(email):
        raise Falha(400, MSG["email_invalido"])
    if len(codigo) != 6:
        raise Falha(400, MSG["codigo_formato"])
    st, d = _req("/auth/v1/verify", {"type": "email", "email": email, "token": codigo})
    if st is None:
        raise Falha(503, MSG["sem_internet"])
    if st != 200 or not d.get("access_token"):
        if st in (400, 401, 403, 422):
            # o Supabase responde igual para errado e expirado; quem sabe a
            # hora do pedido e o app
            velho = time.time() - float(_cfg().get("codigo_em") or 0) > VALIDADE_CODIGO_S
            raise Falha(400, MSG["codigo_expirado" if velho else "codigo_errado"])
        raise Falha(502, MSG["fora"])
    _guardar_sessao(d)
    _gravar_cfg(email=email)
    return consultar()


def consultar() -> dict:
    """Pergunta o status ao servidor agora e guarda o resultado."""
    if not configurado():
        return estado()
    tok = _token()
    if not tok:
        return estado()
    st, d = _req(FUNCAO, {"acao": "status", "versao_app": versao.VERSAO}, tok)
    if st is None:
        raise Falha(503, MSG["sem_internet"])
    if st == 401:
        _acesso.clear()
        cofre.remover_ativacao()
        _gravar_cfg(status="sem", admin=False)
        raise Falha(401, MSG["entrar_de_novo"])
    if st != 200 or d.get("status") not in ("ativo", "pendente", "bloqueado"):
        raise Falha(502, MSG["fora"])
    status = d["status"]
    if status == "ativo":
        try:
            conferir_licenca(str(d.get("licenca") or ""), _cfg().get("email"))
        except ValueError:
            raise Falha(502, MSG["licenca_invalida"])
        cofre.guardar_ativacao_licenca(str(d["licenca"]))
    else:
        cofre.remover_ativacao(so_licenca=True)
    _gravar_cfg(status=status, admin=bool(d.get("admin")),
                checado_em=_agora().isoformat(timespec="seconds"))
    r = estado()
    if status == "ativo":
        r["mensagem"] = MSG["ativado"]
    return r


def checar_se_preciso() -> dict:
    """Checagem diaria, para a thread do app. Nunca levanta."""
    try:
        if not configurado() or not cofre.ativacao_sessao():
            return {"feito": "nada"}
        ult = _cfg().get("checado_em")
        if ult and _agora() - datetime.fromisoformat(ult) < timedelta(hours=HORAS_CHECAGEM):
            return {"feito": "nada"}
        return {"feito": "checado", "status": consultar().get("status")}
    except Falha as e:
        return {"feito": "falhou", "motivo": str(e)}
    except Exception as e:  # noqa: BLE001 - thread de fundo nao pode cair
        return {"feito": "falhou", "motivo": type(e).__name__}


def sair() -> dict:
    cofre.remover_ativacao()
    _acesso.clear()
    locais.gravar_config({"ativacao": {}})
    return {"ok": True}


# -------------------------------------------------------------- admin ----
def admin(nome: str, **corpo) -> dict:
    """Repassa a acao de admin a Edge Function (que confere o admin)."""
    tok = _token()
    if not tok:
        raise Falha(401, MSG["entrar_de_novo"])
    st, d = _req(FUNCAO, {"acao": nome, **corpo}, tok)
    if st is None:
        raise Falha(503, MSG["sem_internet"])
    if st == 403:
        raise Falha(403, MSG["so_admin"])
    if st != 200:
        raise Falha(st if 400 <= st < 500 else 502, str(d.get("mensagem") or MSG["fora"]))
    return d
