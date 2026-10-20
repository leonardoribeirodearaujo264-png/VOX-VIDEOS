"""Camada de IA: uma porta so, para trocar de provedor sem mexer no resto.

Hoje existe um provedor (API direta da Anthropic). A interface `Provedor`
existe mesmo assim porque o dia em que entrar outro, o resto do app nao pode
precisar saber: `ia.responder(...)` continua igual.

O QUE ESTE MODULO NAO FAZ, de proposito:

  * nao guarda a chave -- isso e do cofre.py, no cofre do sistema;
  * nao manda nada para servidor nosso -- nao existe servidor nosso. A
    chamada vai do computador do cliente direto para a API do provedor;
  * nao faz login com conta de assinatura. E chave de API, cobrada por uso,
    na conta do proprio cliente.

Custo: a API devolve a contagem EXATA de tokens de cada chamada, e e isso
que registramos. O valor em dinheiro depende da tabela de precos em PRECOS,
que precisa ser conferida no painel do provedor -- numero inventado aqui
viraria cobranca errada na tela do cliente. Enquanto nao houver preco, a
interface mostra os tokens e deixa o dinheiro em branco.
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402
import locais  # noqa: E402

import cofre  # noqa: E402

MODELO_PADRAO = "claude-opus-5-5"

# Modelos oferecidos. O cliente NAO escolhe: a tela de configuracao so pede a
# chave, e o app usa o padrao. A lista existe para quem der suporte.
MODELOS = [
    {"id": "claude-opus-5-5", "nome": "Opus 5.5", "uso": "qualidade"},
    {"id": "claude-sonnet-5-5", "nome": "Sonnet 5.5", "uso": "equilibrio"},
    {"id": "claude-haiku-5-5", "nome": "Haiku 5.5", "uso": "velocidade"},
]

# Preco por MILHAO de tokens, em dolar: {"modelo": (entrada, saida)}.
# Deixar em None e deliberado -- ver o cabecalho deste arquivo.
PRECOS: dict[str, tuple[float, float] | None] = {
    "claude-opus-5-5": None,
    "claude-sonnet-5-5": None,
    "claude-haiku-5-5": None,
}

# Na base da pessoa, nunca na pasta do programa: o desinstalador deixava
# _uso/ para tras (CI da v1.0.5, execucao #8) e a pasta do programa e
# so leitura por principio.
REGISTRO = locais.DADOS / "uso.jsonl"


class ErroIA(RuntimeError):
    """Erro ja traduzido para portugues, pronto para a interface mostrar."""

    def __init__(self, msg: str, *, acao: str = "", codigo: str = ""):
        super().__init__(msg)
        self.acao = acao        # o que a pessoa pode fazer a respeito
        self.codigo = codigo    # para o log, nao para a tela


class Resposta:
    def __init__(self, texto, modelo, entrada, saida, segundos):
        self.texto = texto
        self.modelo = modelo
        self.tokens_entrada = entrada
        self.tokens_saida = saida
        self.segundos = segundos

    @property
    def custo(self) -> float | None:
        p = PRECOS.get(self.modelo)
        if not p:
            return None
        return (self.tokens_entrada * p[0] + self.tokens_saida * p[1]) / 1e6

    def resumo(self) -> dict:
        return {"modelo": self.modelo, "tokens_entrada": self.tokens_entrada,
                "tokens_saida": self.tokens_saida,
                "segundos": round(self.segundos, 2), "custo": self.custo}


# ------------------------------------------------------------- provedor ----
class Provedor:
    """A porta. Quem usar IA no app fala com isto, nunca com o HTTP."""

    id = ""
    nome = ""

    def responder(self, pedido: str, *, sistema: str = "",
                  modelo: str = "", max_tokens: int = 1024) -> Resposta:
        raise NotImplementedError


class Anthropic(Provedor):
    id = "anthropic"
    nome = "Anthropic (API direta)"
    URL = "https://api.anthropic.com/v1/messages"
    VERSAO = "2023-06-01"

    def __init__(self, chave: str):
        self._chave = chave

    def responder(self, pedido, *, sistema="", modelo="",
                  max_tokens=1024) -> Resposta:
        import httpx

        modelo = modelo or MODELO_PADRAO
        corpo = {"model": modelo, "max_tokens": max_tokens,
                 "messages": [{"role": "user", "content": pedido}]}
        if sistema:
            corpo["system"] = sistema

        t0 = time.monotonic()
        try:
            r = httpx.post(
                self.URL, json=corpo, timeout=120.0,
                headers={"x-api-key": self._chave,
                         "anthropic-version": self.VERSAO,
                         "content-type": "application/json"})
        except httpx.ConnectError as e:
            raise ErroIA(
                "Nao consegui falar com o servidor da IA.",
                acao="Confira sua conexao com a internet e tente de novo.",
                codigo=type(e).__name__) from e
        except httpx.TimeoutException as e:
            raise ErroIA(
                "A IA demorou demais para responder.",
                acao="Tente de novo. Se repetir, o servico pode estar lento.",
                codigo="timeout") from e
        except (UnicodeError, httpx.LocalProtocolError) as e:
            # caractere escondido na chave (quebra de linha, espaco invisivel,
            # aspas curvas): virava "Internal Server Error" (20/10/2026)
            raise ErroIA(
                "A chave tem um caractere que nao faz parte dela.",
                acao="Copie a chave de novo direto do console.anthropic.com e cole aqui.",
                codigo="chave_suja") from e
        except httpx.HTTPError as e:
            raise ErroIA(
                "Nao consegui falar com o servidor da IA.",
                acao="Confira sua conexao com a internet e tente de novo.",
                codigo=type(e).__name__) from e

        segundos = time.monotonic() - t0
        if r.status_code != 200:
            raise _traduzir(r)

        d = r.json()
        texto = "".join(b.get("text", "") for b in d.get("content", [])
                        if b.get("type") == "text")
        u = d.get("usage") or {}
        resp = Resposta(texto, d.get("model", modelo),
                        int(u.get("input_tokens", 0)),
                        int(u.get("output_tokens", 0)), segundos)
        _registrar(resp)
        return resp


def _traduzir(r) -> ErroIA:
    """HTTP cru -> frase que o cliente entende e sabe o que fazer."""
    try:
        detalhe = (r.json().get("error") or {}).get("message", "")
    except Exception:
        detalhe = ""
    c = r.status_code
    if c == 401:
        return ErroIA("A chave de API nao foi aceita.",
                      acao="Confira se copiou a chave inteira, sem espacos, "
                           "em Configuracao.", codigo="401")
    if c == 403:
        return ErroIA("Esta chave nao tem permissao para usar a IA.",
                      acao="Confira a conta no painel do provedor.",
                      codigo="403")
    if c == 404:
        return ErroIA("O modelo pedido nao existe nesta conta.",
                      acao="Avise o suporte: pode ser preciso atualizar o app.",
                      codigo="404")
    if c == 429:
        return ErroIA("Voce atingiu o limite de uso da sua conta.",
                      acao="Espere alguns minutos e tente de novo, ou aumente "
                           "o limite no painel do provedor.", codigo="429")
    if c == 400 and "credit" in detalhe.lower():
        return ErroIA("A conta da chave esta sem creditos.",
                      acao="Adicione creditos no painel do provedor.",
                      codigo="creditos")
    if c in (500, 502, 503, 529):
        return ErroIA("O servico de IA esta sobrecarregado agora.",
                      acao="Tente de novo em alguns minutos.", codigo=str(c))
    return ErroIA("A IA recusou o pedido.",
                  acao=detalhe[:160] or "Tente reformular o pedido.",
                  codigo=str(c))


def _registrar(r: Resposta) -> None:
    """Uma linha por chamada: da para auditar consumo sem servidor nenhum."""
    try:
        REGISTRO.parent.mkdir(parents=True, exist_ok=True)
        with REGISTRO.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "em": datetime.now().isoformat(timespec="seconds"),
                **r.resumo()}, ensure_ascii=False) + "\n")
    except OSError:
        pass  # registro e conveniencia; nunca derruba a edicao


# ------------------------------------------------------------- fachada -----
def provedor() -> Provedor | None:
    """O provedor configurado, ou None se o cliente ainda nao pos a chave."""
    k = cofre.chave()
    return Anthropic(k) if k else None


def disponivel() -> bool:
    try:
        return provedor() is not None
    except cofre.CofreIndisponivel:
        return False


def responder(pedido: str, *, sistema: str = "", modelo: str = "",
              max_tokens: int = 1024) -> Resposta:
    p = provedor()
    if p is None:
        raise ErroIA("A IA ainda nao foi configurada.",
                     acao="Abra Configuracao e cole sua chave de API.",
                     codigo="sem_chave")
    return p.responder(pedido, sistema=sistema, modelo=modelo,
                       max_tokens=max_tokens)


# o que aparece grudado numa chave copiada do WhatsApp, e-mail ou PDF
_SUJEIRA = re.compile(r"[\s\u00a0\u200b-\u200f\u2028\u2029\u2060\ufeff\"'\u201c\u201d\u2018\u2019`<>]")
_FORMATO = re.compile(r"^sk-ant-[A-Za-z0-9_\-]{20,}$")


def limpar_chave(valor: str) -> str:
    """Tira espaco, quebra de linha, caractere invisivel e aspas."""
    return _SUJEIRA.sub("", valor or "")


def conferir_formato(chave: str) -> None:
    """Antes de gastar uma chamada: o formato tem de ser o da Anthropic."""
    if chave.upper().startswith("VOX-"):
        raise ErroIA("Essa e a chave de LICENCA do VOX, nao a da IA.",
                     acao="Cole-a em Licenca (no alto desta tela). Aqui vai a chave "
                          "da Anthropic, que comeca com sk-ant-.", codigo="chave_licenca")
    if not _FORMATO.match(chave):
        raise ErroIA("Isso nao parece uma chave de API da Anthropic.",
                     acao="Ela comeca com sk-ant-. Copie de novo no console.anthropic.com "
                          "(API Keys) e cole aqui.", codigo="formato")


def testar(chave_crua: str | None = None) -> dict:
    """Chamada minima de verdade, para dizer se a chave serve.

    Nao da para validar uma chave por formato: 'sk-ant-' seguido de lixo tem
    o formato certo. So a API sabe. Por isso o teste gasta alguns tokens --
    poucos: max_tokens=1.
    """
    k = (chave_crua or "").strip() or cofre.chave()
    if not k:
        raise ErroIA("Nenhuma chave informada.",
                     acao="Cole a chave no campo acima.", codigo="sem_chave")
    r = Anthropic(k).responder("oi", max_tokens=1)
    return {"ok": True, "modelo": r.modelo, "segundos": round(r.segundos, 2)}


def consumo() -> dict:
    """Soma do registro local, para a tela de configuracao."""
    n = ent = sai = 0
    custo = 0.0
    tem_preco = False
    try:
        for linha in REGISTRO.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            n += 1
            ent += int(d.get("tokens_entrada") or 0)
            sai += int(d.get("tokens_saida") or 0)
            if d.get("custo"):
                custo += float(d["custo"])
                tem_preco = True
    except OSError:
        pass
    return {"chamadas": n, "tokens_entrada": ent, "tokens_saida": sai,
            "custo": round(custo, 4) if tem_preco else None}
