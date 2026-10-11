"""A cerca do agente: o que ele pode tocar no computador do cliente.

Tres camadas, porque cada uma falha de um jeito diferente:

1. `disallowed_tools` com nome puro ("Bash", "Edit", "Write",
   "NotebookEdit") REMOVE a ferramenta do contexto: o modelo nem a ve.
2. `permission_mode="default"` + `can_use_tool` que nega tudo que chegar
   ate ele -- so a pergunta ao usuario (AskUserQuestion) passa, porque e
   ela que a tela responde. Nao usamos "dontAsk" porque nesse modo a
   pergunta ao usuario e negada em vez de chegar ate nos.
3. Hook `PreToolUse` que roda ANTES de qualquer regra e em qualquer modo:
   leitura e busca so dentro da pasta do projeto e da pasta de skills;
   qualquer escrita de arquivo pelo proprio modelo e negada (quem escreve e
   a ferramenta do VOX, pelo MCP); Bash negado de novo, por garantia.

As ferramentas do VOX (mcp__vox__*) nao mexem em caminho vindo do modelo:
recebem nomes de icone, tempos e cores, e gravam onde o app decide.
"""

from __future__ import annotations

import os
from pathlib import Path

FERRAMENTAS_DE_ARQUIVO = {"Read", "Glob", "Grep", "Edit", "Write", "NotebookEdit",
                          "MultiEdit"}
ESCREVEM = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
CAMPOS_DE_CAMINHO = ("file_path", "path", "notebook_path", "cwd")


def _dentro(caminho: str, raizes: list[Path]) -> bool:
    try:
        p = Path(caminho).expanduser().resolve()
    except (OSError, RuntimeError):
        return False
    for r in raizes:
        try:
            p.relative_to(r.resolve())
            return True
        except ValueError:
            continue
    return False


def _negar(evento: str, motivo: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": evento,
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": motivo}}


def fazer_hook_cerca(raizes: list[Path], registrar=None):
    """Hook PreToolUse. `registrar(nome, entrada, decisao)` recebe cada caso."""
    raizes = [Path(r) for r in raizes]

    async def cerca(input_data, tool_use_id, context):
        nome = input_data.get("tool_name", "")
        entrada = input_data.get("tool_input") or {}
        evento = input_data.get("hook_event_name", "PreToolUse")
        decisao = {}
        if nome == "Bash" or nome.startswith("Bash("):
            decisao = _negar(evento, "O agente do VOX nao executa comandos no computador.")
        elif nome in ESCREVEM:
            decisao = _negar(evento, "O agente nao escreve arquivos diretamente; "
                                     "use as ferramentas do VOX (mcp__vox__*).")
        elif nome in FERRAMENTAS_DE_ARQUIVO:
            for campo in CAMPOS_DE_CAMINHO:
                c = entrada.get(campo)
                if c and not _dentro(str(c), raizes):
                    decisao = _negar(evento, "Fora da pasta do projeto: o agente so le "
                                             "a pasta deste projeto e a pasta de skills.")
                    break
            # Glob/Grep sem path explicito usam o cwd (a pasta do projeto): ok
        if registrar:
            try:
                registrar(nome, entrada, "negado" if decisao else "ok")
            except Exception:
                pass
        return decisao

    return cerca


def chave_no_ambiente(chave: str) -> dict:
    """So a chave e o que o processo do agente precisa. Nada do nosso ambiente
    de desenvolvimento vaza para ele (o SDK funde isto com o ambiente herdado;
    o que importa e que a chave nunca e gravada em arquivo nem no nosso
    os.environ)."""
    return {"ANTHROPIC_API_KEY": chave}


def pasta_e_do_agente(p: Path) -> bool:
    """Sanidade para os testes: a pasta de sessoes do agente fica na base da
    pessoa, nunca em ~/.claude."""
    return "VOX" in str(p) or os.environ.get("VOX_DIR_BASE", "") in str(p)
