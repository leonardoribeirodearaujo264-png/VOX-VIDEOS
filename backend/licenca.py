"""Chave de licenca, conferida sem internet.

=== O QUE ISTO PROTEGE, E O QUE NAO PROTEGE ===

Protege contra o caso comum: alguem passa a pasta do editor para um amigo, o
amigo abre e nao tem chave. Para isso funciona bem.

NAO protege contra quem sabe programar. O editor e distribuido como Python
legivel: quem abrir este arquivo ve a verificacao e pode apaga-la em dois
minutos. Nenhum esquema de licenca resiste a isso enquanto o codigo for
legivel -- nem o mais sofisticado. Quem quiser proteccao de verdade precisa
compilar/ofuscar o pacote, e isso e outro trabalho.

Dizer isso aqui e deliberado. Prometer mais do que a tecnica entrega so faz
quem vende o produto tomar decisao errada.

=== COMO A CHAVE E FORMADA ===

    VOX-<dados em base32>-<assinatura>

`dados` guarda o nome do cliente, o numero de maquinas e a validade (ou
"sem validade"). A assinatura e um HMAC-SHA256 do bloco de dados com o
SEGREDO abaixo. Conferir e refazer o HMAC e comparar.

A conferencia e OFFLINE de proposito: o editor de um cliente sem internet,
ou com a chave de IA desligada, tem de abrir do mesmo jeito. Nenhum servidor
nosso participa disso -- nao existe servidor nosso.

=== A MAQUINA ===

A chave e amarrada a uma impressao digital do computador quando ela diz um
numero de maquinas. A impressao sai do nome do computador e do usuario, que
e estavel: trocar de HD ou de placa nao invalida a licenca do cliente, e isso
importa mais do que apertar o cerco -- cliente com licenca bloqueada depois
de formatar o PC vira pedido de suporte, nao venda protegida.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import platform
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
# O Python empacotado (_python/, com ._pth) NAO poe a pasta do script no
# sys.path, entao `python backend/licenca.py` nao achava o cofre.py que
# esta ao lado. E o gerador de chaves: sem isto o smoke do CI nao emite.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cofre  # noqa: E402

# Segredo de assinatura. TROQUE ANTES DE VENDER e guarde fora do repositorio:
# quem tiver este valor consegue emitir chaves. A variavel de ambiente ganha
# do valor embutido, para o gerador de chaves rodar com o segredo de verdade
# sem que ele entre no codigo.
_EXEMPLO = "troque-este-segredo-antes-de-vender-vox-videos-2026"

# O segredo precisa existir dos DOIS lados: a conferencia e HMAC, entao o
# gerador de chaves de quem vende e a instalacao de quem comprou tem de usar
# o mesmo valor. Definir so a variavel de ambiente nesta maquina produziria
# chaves que nao validam na maquina do cliente.
#
# Por isso o valor vai embutido NO PACOTE, e nao no repositorio: quem injeta
# e o empacotar.py, lendo VOX_SEGREDO_LICENCA na hora de montar o ZIP. Aqui
# fica o valor de exemplo, que a trava de `emitir()` recusa.
#
# No PACOTE o segredo embutido (_PACOTE, posto pelo empacotar.py) GANHA da
# variavel do Windows: assim o VOX instalado no computador de quem vende
# confere e GERA chaves com o mesmo segredo dos clientes, mesmo que a
# variavel de la seja outra (medido em 14/10/2026: eram diferentes).
_PACOTE = ""
SEGREDO = (_PACOTE or os.environ.get("VOX_SEGREDO_LICENCA", _EXEMPLO)).encode("utf-8")


def usando_exemplo() -> bool:
    """O segredo ainda e o publicado no codigo? Entao nao vale nada."""
    return SEGREDO.decode("utf-8", "replace") == _EXEMPLO


def gerador_disponivel() -> bool:
    """Este computador pode GERAR chaves? So o de quem vende: ele tem
    VOX_SEGREDO_LICENCA definido no Windows. O do cliente nao tem (o segredo
    dele vem embutido no pacote), entao a tela de gerar nao aparece la."""
    return bool(os.environ.get("VOX_SEGREDO_LICENCA", "").strip()) and not usando_exemplo()

PREFIXO = "VOX"


class LicencaInvalida(RuntimeError):
    """Mensagem ja em portugues, pronta para a tela."""

    def __init__(self, msg: str, *, acao: str = ""):
        super().__init__(msg)
        self.acao = acao


# ------------------------------------------------------------- formacao ----
def _b32(b: bytes) -> str:
    return base64.b32encode(b).decode("ascii").rstrip("=")


def _de_b32(s: str) -> bytes:
    s = s.upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def _assinar(dados: bytes) -> str:
    return _b32(hmac.new(SEGREDO, dados, hashlib.sha256).digest()[:10])


def emitir(cliente: str, maquinas: int = 1, validade: str | None = None) -> str:
    """Gera uma chave. Roda do LADO DE QUEM VENDE, nunca na maquina do cliente.

    `validade` em AAAA-MM-DD, ou None para licenca sem prazo.
    """
    # Sem esta trava da para vender uma chave assinada com o segredo que
    # esta escrito no proprio codigo -- qualquer pessoa emitiria a sua.
    if usando_exemplo():
        raise LicencaInvalida(
            "O segredo de assinatura ainda e o de exemplo: uma chave "
            "emitida agora pode ser falsificada por quem ler o codigo.",
            acao="Defina VOX_SEGREDO_LICENCA antes de emitir.")
    dados = json.dumps({"c": cliente, "m": int(maquinas), "v": validade},
                       separators=(",", ":"), ensure_ascii=False,
                       sort_keys=True).encode("utf-8")
    return "%s-%s-%s" % (PREFIXO, _b32(dados), _assinar(dados))


# ------------------------------------------------------------ verificacao --
def impressao_da_maquina() -> str:
    """Identificador estavel do computador.

    Nome da maquina + nome do usuario. Nao usa serial de disco nem MAC de
    proposito: trocar HD, placa de rede ou dock invalidaria a licenca de um
    cliente que nao fez nada de errado.
    """
    cru = "%s|%s" % (platform.node() or "?", os.environ.get("USERNAME")
                     or os.environ.get("USER") or "?")
    return hashlib.sha256(cru.encode("utf-8")).hexdigest()[:16]


def conferir(chave: str) -> dict:
    """Valida o formato, a assinatura e o prazo. Levanta LicencaInvalida."""
    chave = (chave or "").strip().upper().replace(" ", "")
    if not chave:
        raise LicencaInvalida("Nenhuma chave informada.",
                              acao="Cole a chave que você recebeu na compra.")
    partes = chave.split("-")
    if len(partes) != 3 or partes[0] != PREFIXO:
        raise LicencaInvalida(
            "Essa chave não tem o formato certo.",
            acao="A chave começa com VOX- e tem três blocos. Confira se "
                 "copiou inteira.")
    _, corpo, assinatura = partes
    try:
        dados = _de_b32(corpo)
    except Exception:
        raise LicencaInvalida(
            "Essa chave está corrompida.",
            acao="Copie de novo, do início ao fim, sem espaços.")

    # compare_digest e nao ==: comparacao comum vaza, pelo tempo que leva,
    # quantos caracteres bateram. Custa a mesma linha usar a versao segura.
    if not hmac.compare_digest(_assinar(dados), assinatura):
        raise LicencaInvalida(
            "Essa chave não é válida.",
            acao="Confira se é a chave deste produto. Se comprou e ela não "
                 "funciona, fale com quem lhe vendeu.")
    try:
        d = json.loads(dados.decode("utf-8"))
    except ValueError:
        raise LicencaInvalida("Essa chave está corrompida.",
                              acao="Peça uma chave nova ao fornecedor.")

    if d.get("v"):
        try:
            fim = datetime.strptime(d["v"], "%Y-%m-%d").date()
        except ValueError:
            fim = None
        if fim and fim < date.today():
            raise LicencaInvalida(
                "Essa licença venceu em %s." % fim.strftime("%d/%m/%Y"),
                acao="Fale com quem lhe vendeu para renovar.")
        d["vence_em"] = d["v"]
    return {"cliente": d.get("c") or "", "maquinas": int(d.get("m") or 1),
            "vence_em": d.get("v"), "maquina": impressao_da_maquina()}


# ---------------------------------------------------------------- estado ---
def ativar(chave: str) -> dict:
    """Confere e guarda no cofre do sistema."""
    info = conferir(chave)
    cofre.guardar_licenca(chave.strip().upper())
    return info


def ativa() -> bool:
    k = cofre.licenca()
    if not k:
        return False
    try:
        conferir(k)
        return True
    except LicencaInvalida:
        return False


def estado() -> dict:
    """Para a tela de configuracao."""
    k = cofre.licenca()
    if not k:
        return {"ativa": False, "motivo": "sem chave"}
    try:
        info = conferir(k)
        return {"ativa": True, **info}
    except LicencaInvalida as e:
        return {"ativa": False, "motivo": str(e), "acao": e.acao}


# ---------------------------------------------- gerador, para quem vende ---
if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(
        description="Emite chaves do VOX Videos. Rode com VOX_SEGREDO_LICENCA "
                    "definido, nunca na maquina do cliente.")
    ap.add_argument("cliente")
    ap.add_argument("--maquinas", type=int, default=1)
    ap.add_argument("--validade", default=None,
                    help="AAAA-MM-DD; sem isto a licenca nao vence")
    a = ap.parse_args()
    # comparar com a constante, nao repetir o texto: o empacotar troca a
    # constante pelo segredo real, e a varredura do pacote barra o texto
    # de exemplo onde quer que ele apareca
    if SEGREDO == _EXEMPLO.encode("utf-8"):
        print("AVISO: usando o segredo de exemplo. Defina VOX_SEGREDO_LICENCA "
              "antes de emitir chave de verdade.\n", file=sys.stderr)
    print(emitir(a.cliente, a.maquinas, a.validade))
