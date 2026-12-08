"""Licenca conferida tambem no servidor do site (compra, reenvio e validacao).

A conferencia OFFLINE (licenca.py) continua sendo a primeira e a que manda
no dia a dia: o editor tem de abrir e exportar sem internet. O servidor do
site entra em tres pontos:

* ATIVAR: chave que passa no offline vai ao site. Recusada (revogada,
  inexistente, limite de maquinas) -> nao ativa. Sem internet -> ativa
  aqui com "validacao pendente" e tenta de novo na proxima abertura.
* REVALIDAR: ao abrir o app, se a ultima confirmacao tem mais de 7 dias (ou
  ficou pendente), confere de novo em segundo plano. So DESATIVA quando o
  servidor diz, com todas as letras, "revogada" ou "inexistente". Erro de
  rede, servidor fora do ar ou resposta estranha NUNCA desativa.
* Chave ativada antes desta versao (sem registro de validacao) continua
  ativa depois de atualizar: ela foi emitida a mao, antes do site existir, e
  o servidor pode nem conhece-la. Por isso, para ela, so "revogada" desativa.

O endereco do site sai de um lugar so (`site_url`): VOX_SITE_URL no
ambiente ganha de `site_url` no config.json, que ganha do padrao.

Sem dependencia nova: urllib da biblioteca padrao, timeout de 8 s.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cofre  # noqa: E402
import licenca as lic  # noqa: E402
import locais  # noqa: E402
import versao  # noqa: E402

# Sem site padrao (14/10/2026): vox-site.vercel.app NAO e nosso (responde
# uma pagina de outro projeto) e o site com pagamento esta em pausa. Sem
# site configurado: a chave vale so pela conferencia offline, e comprar /
# reenviar ficam escondidos na tela. Para ligar: VOX_SITE_URL ou site_url
# no config.json.
SITE_PADRAO = ""
TIMEOUT = 8.0
DIAS_REVALIDAR = 7
PRECO = "R$ 470,00"

MSG_ATIVADA = "Licença ativada com sucesso."
MSG_PENDENTE = "Sem internet: ativamos aqui e confirmamos depois."
MSG_RECUSA = {
    "revogada": "Essa chave foi revogada.",
    "limite_maquinas": "Essa chave já está em uso no número máximo de computadores.",
    "inexistente": "Essa chave não foi encontrada entre as compras do VOX. "
                   "Confira se copiou a chave inteira.",
    "chave_invalida": "Essa chave não é válida. Confira se copiou a chave inteira.",
}
MSG_REENVIO_OK = "Se esse e-mail comprou o VOX, enviamos a chave. Olhe também o spam."
MSG_EMAIL_INVALIDO = "E-mail inválido."
MSG_MUITOS = "Muitos pedidos, tente daqui a pouco."
MSG_SEM_INTERNET = "Sem internet. Confira a conexão e tente de novo."
MSG_SITE_FORA = "Não conseguimos falar com o site agora. Tente de novo em alguns minutos."

# motivos que, numa REVALIDACAO, tiram a licenca deste computador
DESATIVA = ("revogada", "inexistente")

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Recusada(RuntimeError):
    """O servidor recusou a chave. Mensagem ja pronta para a tela."""

    def __init__(self, motivo: str, mensagem: str):
        super().__init__(mensagem)
        self.motivo = motivo


# ---------------------------------------------------------------- site ----
def site_url() -> str:
    """Ambiente > config.json > padrao. Sempre sem barra no fim."""
    v = (os.environ.get("VOX_SITE_URL") or "").strip()
    if not v:
        v = str(locais._ler_config().get("site_url") or "").strip()
    v = v or SITE_PADRAO
    if not re.match(r"^https?://", v, re.I):
        v = SITE_PADRAO
    return v.rstrip("/")


def tem_site() -> bool:
    return bool(site_url())


def _post(caminho: str, corpo: dict) -> tuple[int | None, dict]:
    """POST JSON no site. (status, corpo). status None = sem internet."""
    url = site_url() + caminho
    req = urllib.request.Request(
        url, data=json.dumps(corpo).encode("utf-8"), method="POST",
        headers={"content-type": "application/json",
                 "user-agent": "VOX-Videos/%s" % versao.VERSAO})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            status, cru = r.status, r.read()
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            cru = e.read()
        except Exception:
            cru = b""
    except (urllib.error.URLError, OSError, ValueError):
        # sem rede, DNS, recusa de conexao, timeout
        return None, {}
    try:
        d = json.loads(cru.decode("utf-8") or "{}")
    except ValueError:
        d = {}
    return status, d if isinstance(d, dict) else {}


def validar_online(chave: str) -> dict:
    """Pergunta ao site. {status: ok | recusada | sem_internet, ...}.

    Servidor fora do ar (5xx) ou resposta que nao da para entender conta
    como "sem_internet": nao deu para confirmar, e isso nunca pode bloquear
    quem comprou.
    """
    chave = (chave or "").strip().upper().replace(" ", "")
    if not tem_site():
        # sem site: so a conferencia offline (que ja passou) decide
        return {"status": "ok", "mensagem": MSG_ATIVADA, "local": True}
    status, d = _post("/api/licenca/validar", {
        "chave": chave, "maquina": lic.impressao_da_maquina(),
        "versao_app": versao.VERSAO})
    if status is None:
        return {"status": "sem_internet", "mensagem": MSG_PENDENTE}
    if d.get("ok") is True and status < 400:
        return {"status": "ok", "mensagem": MSG_ATIVADA,
                "maquinas": d.get("maquinas"), "usadas": d.get("usadas")}
    motivo = str(d.get("motivo") or "")
    if d.get("ok") is False and motivo:
        msg = MSG_RECUSA.get(motivo) or str(d.get("mensagem") or "") \
            or "O site recusou essa chave."
        return {"status": "recusada", "motivo": motivo, "mensagem": msg}
    return {"status": "sem_internet", "mensagem": MSG_PENDENTE}


# ------------------------------------------------------ registro local ----
def _arquivo() -> Path:
    return Path(locais.DADOS) / "licenca_validacao.json"


def _marca(chave: str) -> str:
    """Qual chave foi validada, sem guardar a chave em arquivo de texto."""
    c = (chave or "").strip().upper().replace(" ", "")
    return hashlib.sha256(c.encode("utf-8")).hexdigest()[:16]


def ler_validacao() -> dict:
    try:
        d = json.loads(_arquivo().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar(chave: str, status: str, **extra) -> dict:
    d = {"status": status, "em": datetime.now().isoformat(timespec="seconds"),
         "chave": _marca(chave), **extra}
    a = _arquivo()
    a.parent.mkdir(parents=True, exist_ok=True)
    tmp = a.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(a)
    return d


def resumo_validacao() -> dict:
    """Para a tela: {status, em, mensagem?}. Nunca a marca da chave."""
    d = ler_validacao()
    if not d:
        return {"status": None, "em": None}
    r = {"status": d.get("status"), "em": d.get("em")}
    if d.get("mensagem"):
        r["mensagem"] = d["mensagem"]
    return r


# ----------------------------------------------------------- operacoes ----
def ativar(chave: str) -> dict:
    """Offline primeiro (levanta LicencaInvalida), depois o site.

    Recusada -> levanta Recusada e NAO grava a chave. Sem internet ->
    ativa e marca "pendente".
    """
    info = lic.conferir(chave)
    r = validar_online(chave)
    if r["status"] == "recusada":
        raise Recusada(r["motivo"], r["mensagem"])
    lic.ativar(chave)
    if r["status"] == "ok":
        v = _gravar(chave, "ok", maquinas=r.get("maquinas"), usadas=r.get("usadas"))
        msg = MSG_ATIVADA
    else:
        v = _gravar(chave, "pendente")
        msg = MSG_PENDENTE
    return {**info, "mensagem": msg,
            "validacao": {"status": v["status"], "em": v["em"]}}


def precisa_revalidar(agora: datetime | None = None) -> bool:
    k = cofre.licenca()
    if not k:
        return False
    d = ler_validacao()
    if not d or d.get("chave") != _marca(k):
        return True                       # nunca confirmada (ou outra chave)
    if d.get("status") != "ok":
        return True                       # pendente: tenta de novo
    try:
        em = datetime.fromisoformat(d.get("em") or "")
    except ValueError:
        return True
    return (agora or datetime.now()) - em > timedelta(days=DIAS_REVALIDAR)


def revalidar_se_preciso(agora: datetime | None = None) -> dict:
    """Chamado ao abrir o app, em segundo plano. Devolve o que fez."""
    try:
        if not precisa_revalidar(agora):
            return {"feito": "nada"}
        k = cofre.licenca()
        anterior = ler_validacao()
        legado = not anterior or anterior.get("chave") != _marca(k)
        r = validar_online(k)
        if r["status"] == "ok":
            _gravar(k, "ok", maquinas=r.get("maquinas"), usadas=r.get("usadas"))
            return {"feito": "confirmada"}
        if r["status"] == "recusada":
            # chave de antes do site: o servidor pode nao conhece-la
            desativa = ("revogada",) if legado else DESATIVA
            if r["motivo"] in desativa:
                cofre.remover_licenca()
                _gravar(k, r["motivo"], mensagem=r["mensagem"])
                return {"feito": "desativada", "motivo": r["motivo"]}
            return {"feito": "mantida", "motivo": r["motivo"]}
        return {"feito": "sem_internet"}
    except Exception as e:  # nada aqui pode impedir o editor de abrir
        return {"feito": "erro", "erro": str(e)}


def reenviar(email: str) -> dict:
    """{ok, mensagem, http}: http e o codigo que a rota devolve."""
    email = (email or "").strip()
    if not _EMAIL.match(email) or len(email) > 254:
        return {"ok": False, "mensagem": MSG_EMAIL_INVALIDO, "http": 400}
    if not tem_site():
        return {"ok": False, "mensagem": MSG_SITE_FORA, "http": 503}
    status, _ = _post("/api/licenca/reenviar", {"email": email})
    if status is None:
        return {"ok": False, "mensagem": MSG_SEM_INTERNET, "http": 503}
    if status == 429:
        return {"ok": False, "mensagem": MSG_MUITOS, "http": 429}
    if status == 400:
        return {"ok": False, "mensagem": MSG_EMAIL_INVALIDO, "http": 400}
    if status < 400:
        return {"ok": True, "mensagem": MSG_REENVIO_OK, "http": 200}
    return {"ok": False, "mensagem": MSG_SITE_FORA, "http": 502}


def url_comprar(email: str | None = None) -> str:
    if not tem_site():
        return ""
    url = site_url() + "/comprar"
    email = (email or "").strip()
    if email:
        url += "?" + urllib.parse.urlencode({"email": email})
    return url


def abrir_no_navegador(url: str) -> bool:
    """So abre o que for do site configurado. Devolve se abriu."""
    base = site_url()
    if not (url == base or url.startswith(base + "/") or url.startswith(base + "?")):
        return False
    return bool(webbrowser.open(url))


def comprar(email: str | None = None) -> dict:
    email = (email or "").strip()
    if email and not _EMAIL.match(email):
        return {"ok": False, "mensagem": MSG_EMAIL_INVALIDO, "http": 400}
    url = url_comprar(email)
    if not url:
        return {"ok": False, "mensagem": MSG_SITE_FORA, "http": 503}
    aberto = abrir_no_navegador(url)
    return {"ok": aberto, "url": url, "http": 200}
