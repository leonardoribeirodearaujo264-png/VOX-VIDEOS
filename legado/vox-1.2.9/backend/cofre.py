"""Onde a chave de API do cliente fica guardada.

REGRA: a chave nunca e escrita em arquivo, nunca aparece no project.json,
nunca vai para um servidor nosso -- nao existe servidor nosso. Ela fica no
cofre do proprio sistema operacional:

  Windows   Credential Manager (WinVaultKeyring)
  macOS     Keychain
  Linux     SecretService / KWallet

Quem acessa e o Windows, com a conta do usuario. Se outra pessoa entrar na
maquina com outro login, nao le a chave. E se o editor for desinstalado, a
chave continua no cofre ate alguem remover -- por isso existe `remover()`,
exposto na tela de configuracao.

Sobre MOSTRAR a chave: nunca devolvemos a chave inteira para a interface. A
tela precisa saber se existe uma chave e qual e, de relance ("...4Xy2"), nao
o valor. Uma chave que trafega para o navegador pode acabar num log, numa
captura de tela ou no histórico do DevTools.
"""

from __future__ import annotations

SERVICO = "VOX Videos"
CONTA_CHAVE = "anthropic_api_key"
CONTA_LICENCA = "licenca"


class CofreIndisponivel(RuntimeError):
    """O sistema nao tem cofre de credenciais utilizavel."""


def _kr():
    try:
        import keyring
    except ImportError as e:  # pragma: no cover - so acontece em instalacao quebrada
        raise CofreIndisponivel(
            "O componente de seguranca nao esta instalado. "
            "Rode INSTALAR.bat uma vez para completar a instalacao."
        ) from e
    kr = keyring.get_keyring()
    nome = kr.__class__.__name__
    # O backend "fail" e o que o keyring usa quando nao achou cofre nenhum;
    # gravar nele estoura. Melhor dizer isso agora do que na hora de salvar.
    if "Fail" in nome or "Null" in nome:
        raise CofreIndisponivel(
            "Este sistema nao tem um cofre de credenciais disponivel, "
            "entao nao da para guardar a chave com seguranca."
        )
    return keyring


def _ler(conta: str) -> str | None:
    try:
        v = _kr().get_password(SERVICO, conta)
    except CofreIndisponivel:
        raise
    except Exception:
        return None
    return v or None


def _gravar(conta: str, valor: str) -> None:
    _kr().set_password(SERVICO, conta, valor)


def _remover(conta: str) -> bool:
    try:
        _kr().delete_password(SERVICO, conta)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- chave ----
def chave() -> str | None:
    """A chave completa. So o backend chama isto, nunca a interface."""
    return _ler(CONTA_CHAVE)


def guardar_chave(valor: str) -> None:
    valor = (valor or "").strip()
    if not valor:
        raise ValueError("chave vazia")
    _gravar(CONTA_CHAVE, valor)


def remover_chave() -> bool:
    return _remover(CONTA_CHAVE)


def disfarce(valor: str | None = None) -> str | None:
    """A chave como a interface pode ve-la: 'sk-ant-...4Xy2'.

    Mostra o prefixo (para a pessoa reconhecer o provedor) e os 4 ultimos
    (para conferir que e a chave certa, quando tem mais de uma conta). O meio
    nunca sai daqui.
    """
    v = valor if valor is not None else chave()
    if not v:
        return None
    v = v.strip()
    if len(v) <= 12:
        return "..." + v[-4:]
    prefixo = v[:7] if v.startswith("sk-ant-") else v[:6]
    return "%s...%s" % (prefixo, v[-4:])


# ------------------------------------------------------ licenca Remotion ----
CONTA_REMOTION = "remotion_license_key"


def chave_remotion() -> str | None:
    """Chave de licenca do Remotion (plano Automators): vai no `licenseKey`
    do render para o remotion.pro contar os renders. So o backend le."""
    return _ler(CONTA_REMOTION)


def guardar_chave_remotion(valor: str) -> None:
    valor = (valor or "").strip()
    if not valor:
        raise ValueError("chave vazia")
    _gravar(CONTA_REMOTION, valor)


def remover_chave_remotion() -> bool:
    return _remover(CONTA_REMOTION)


# -------------------------------------------------------------- licenca ----
def licenca() -> str | None:
    return _ler(CONTA_LICENCA)


def guardar_licenca(valor: str) -> None:
    _gravar(CONTA_LICENCA, (valor or "").strip())


def remover_licenca() -> bool:
    return _remover(CONTA_LICENCA)


# ---------------------------------------------- ativacao por e-mail ----
# Duas contas separadas (o cofre do Windows aceita textos curtos): a sessao
# do Supabase (refresh token) e a licenca assinada que o servidor devolveu.
CONTA_ATIV_SESSAO = "ativacao_sessao"
CONTA_ATIV_LICENCA = "ativacao_licenca"


def ativacao_sessao() -> str | None:
    return _ler(CONTA_ATIV_SESSAO)


def guardar_ativacao_sessao(valor: str) -> None:
    _gravar(CONTA_ATIV_SESSAO, valor)


def ativacao_licenca() -> str | None:
    return _ler(CONTA_ATIV_LICENCA)


def guardar_ativacao_licenca(valor: str) -> None:
    _gravar(CONTA_ATIV_LICENCA, valor)


def remover_ativacao(so_licenca: bool = False) -> None:
    _remover(CONTA_ATIV_LICENCA)
    if not so_licenca:
        _remover(CONTA_ATIV_SESSAO)


# ---------------------------------------------------------------- estado ---
def estado() -> dict:
    """Resumo para a tela de configuracao. NUNCA inclui a chave."""
    try:
        k = chave()
        return {
            "cofre": True,
            "tem_chave": bool(k),
            "chave_disfarcada": disfarce(k),
            "tem_licenca": bool(licenca()),
        }
    except CofreIndisponivel as e:
        return {
            "cofre": False,
            "erro": str(e),
            "tem_chave": False,
            "chave_disfarcada": None,
            "tem_licenca": False,
        }
