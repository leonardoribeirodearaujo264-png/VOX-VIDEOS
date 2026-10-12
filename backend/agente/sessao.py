"""Uma rodada do "Editar com IA": do pedido em portugues ate o `fim`.

Esta e a ponte entre o Claude Agent SDK e a tela do VOX. O SDK fala em
mensagens (AssistantMessage, StreamEvent, ResultMessage...); a tela fala
nos MESMOS eventos SSE do chat Rapido (`texto`, `etapa`, `acao`, `aviso`,
`erro`, `cancelado`, `fim`) mais dois que so o agente tem: `pergunta`
(o agente quer saber algo antes de seguir) e `custo` (medido no fim).

Como roda: a rota SSE e `async`; aqui criamos uma fila, disparamos a
conversa com o SDK numa task e o gerador escoa a fila. As ferramentas do
VOX (mcp_vox) poem os seus `acao` na mesma fila -- e assim que a timeline
muda ao vivo. Cancelar e `client.interrupt()` + restaurar o project.json
guardado no comeco da rodada: no agente, parar e VOLTAR. Quem quer manter o
que ja foi feito usa o chat Rapido ou o Ctrl+Z depois.

O que NUNCA acontece aqui: login na claude.ai. A unica credencial e a chave
de API do cofre, que vai so para o ambiente do processo do agente.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import caminhos
import locais

from agente import custo as _custo, guarda, mcp_vox
from agente import sem_janela as _sem_janela  # noqa: F401  (embrulha anyio.open_process no import)

NOME_TELA = "Editar com IA"
PASTA_AGENTE = caminhos.RAIZ / "_agente"          # skills, prompt, licencas
MAX_TURNOS = 60
TIMEOUT_PERGUNTA_S = 600

# rodadas vivas, por projeto: a rota de cancelar e a de responder chegam
# por OUTRA conexao e precisam achar a rodada em curso
_ATIVAS: dict[str, "Rodada"] = {}

# ferramentas do SDK que o agente pode usar alem das do VOX
FERRAMENTAS_SDK = ["WebSearch", "WebFetch", "Read", "Glob", "Grep", "Task", "Agent",
                   "AskUserQuestion", "TodoWrite", "Skill", "ToolSearch"]
BLOQUEADAS = ["Bash", "Edit", "Write", "NotebookEdit", "MultiEdit",
              "KillShell", "BashOutput"]

ROTULOS_SDK = {
    "WebSearch": "pesquisando na internet",
    "WebFetch": "lendo uma pagina",
    "Read": "lendo um arquivo do projeto",
    "Glob": "procurando arquivos do projeto",
    "Grep": "procurando no projeto",
    "Task": "chamando um ajudante",
    "Agent": "chamando um ajudante",
    "AskUserQuestion": "perguntando para voce",
    "TodoWrite": "organizando as etapas",
    "Skill": "lendo uma skill",
    "ToolSearch": "escolhendo a ferramenta certa",
}


class SemChave(RuntimeError):
    pass


def estado() -> dict:
    """Para a tela decidir o que mostrar ANTES de qualquer rodada."""
    import cofre
    try:
        from claude_agent_sdk import __version__ as v
    except Exception:  # SDK ausente: o instalador esta errado, e a tela diz
        return {"pronto": False, "motivo": "O motor do %s nao esta instalado neste "
                                            "computador. Reinstale o VOX Videos." % NOME_TELA,
                "codigo": "sem_sdk"}
    tem = bool(cofre.chave())
    return {"pronto": tem, "sdk": v, "modelo": _custo.MODELO_PRINCIPAL,
            "teto_usd": _custo.TETO_PADRAO_USD,
            "motivo": None if tem else "Falta a chave de API. Abra a Configuracao "
                                        "(engrenagem) e cole a sua chave.",
            "codigo": None if tem else "sem_chave",
            "skills": [s.name for s in _skills()]}


def _skills() -> list[Path]:
    p = PASTA_AGENTE / ".claude" / "skills"
    return sorted(x for x in p.iterdir() if (x / "SKILL.md").exists()) if p.exists() else []


def pasta_config() -> Path:
    """Onde o processo do agente guarda sessoes e cache: na base da pessoa
    (fora do C: quando ela escolheu assim), nunca em ~/.claude."""
    p = locais.DADOS / "agente"
    p.mkdir(parents=True, exist_ok=True)
    return p


def sistema(projeto: dict, n_palavras: int) -> str:
    v = projeto.get("video") or {}
    dur = float(v.get("duracao") or 0)
    base = (PASTA_AGENTE / "PROMPT.md")
    texto = base.read_text(encoding="utf-8") if base.exists() else ""
    try:
        import remotion
        motion = ("- motion graphics (Remotion): ATIVADO; adicionar_motion existe e o render "
                  "entra numa fila em segundo plano.\n" if remotion.disponivel() else
                  "- motion graphics (Remotion): NAO ativado nesta instalacao; nao ofereca "
                  "titulo animado/lower third/contador/card -- use adicionar_elemento ou "
                  "cartao_manchete.\n")
    except Exception:
        motion = ""
    return (texto + "\n\n## Este projeto\n" + motion +
            "- duracao do video: %.1f s (%.1f min)\n"
            "- palavras na transcricao: %d%s\n"
            "- formato: %s\n"
            "- a transcricao, a timeline e os estilos vem pelas ferramentas "
            "ler_transcricao, ler_timeline e listar_estilos.\n"
            % (dur, dur / 60.0, n_palavras,
               "" if n_palavras else " (SEM transcricao: para cortes ou legenda, "
                                      "chame editar_automaticamente, que transcreve sozinha)",
               projeto.get("formato") or "9:16"))


# ================================================================ rodada ====
class Rodada:
    def __init__(self, pid: str, pasta: Path, ctx: dict, pedido: str,
                 tempo: float, teto_usd: float | None, modelo: str | None):
        self.id = uuid.uuid4().hex[:12]
        self.pid, self.pasta, self.ctx = pid, pasta, ctx
        self.pedido, self.tempo = pedido, tempo
        self.teto = float(teto_usd or _custo.TETO_PADRAO_USD)
        self.modelo = modelo or _custo.MODELO_PRINCIPAL
        self.fila: asyncio.Queue = asyncio.Queue()
        self.acoes = 0
        self.cancelada = False
        self.client = None
        self.pergunta: asyncio.Future | None = None
        self.inicio = time.time()
        self._snapshot: bytes | None = None
        self._midia_antes: set[str] = set()
        self.registro: list[dict] = []        # hook: cada decisao da cerca
        self._nome_da_chamada: dict[str, str] = {}   # tool_use_id -> ferramenta
        self._tarefa: asyncio.Task | None = None      # a task que le o SDK
        # A pilha de desfazer de ferramentas.py agrupa por `ctx["rodada"]`:
        # com a marca, "desfaz o ultimo" volta a rodada INTEIRA do agente,
        # igual ao Ctrl+Z da tela, e nao so a ultima ferramenta.
        self.ctx["rodada"] = self.id

    # ------------------------------------------------------------ fila --
    def emitir(self, ev: dict) -> None:
        if ev.get("tipo") == "acao":
            self.acoes += 1
            ev.setdefault("rodada", self.id)
        self.fila.put_nowait(ev)

    def _emitir_seguro(self, ev: dict) -> None:
        """Chamado de thread de ferramenta: volta para o loop."""
        try:
            self.loop.call_soon_threadsafe(self.emitir, ev)
        except RuntimeError:
            pass

    # -------------------------------------------------------- snapshot --
    def guardar_estado(self) -> None:
        pj = self.pasta / "project.json"
        self._snapshot = pj.read_bytes() if pj.exists() else None
        m = self.pasta / "midia"
        self._midia_antes = {f.name for f in m.iterdir()} if m.exists() else set()

    def restaurar_estado(self) -> dict | None:
        """Volta o project.json e apaga as midias que a rodada criou."""
        if self._snapshot is not None:
            (self.pasta / "project.json").write_bytes(self._snapshot)
        m = self.pasta / "midia"
        if m.exists():
            for f in m.iterdir():
                if f.name not in self._midia_antes and f.name != "assets.json":
                    try:
                        f.unlink()
                    except OSError:
                        pass
        rec = self.ctx.get("recarregar")
        return rec() if rec else None

    # ----------------------------------------------------------- sessao --
    def _arq_sessao(self) -> Path:
        return self.pasta / "agente" / "sessao.json"

    def _sessao_anterior(self) -> str | None:
        """O id da conversa anterior deste projeto -- so se ela ainda existir
        no CLI (<base>/Config/agente/projects/*/<id>.jsonl). Projeto copiado
        de outra base, config apagada: o ponteiro fica orfao e retomar
        falhava com "No conversation found"; agora comeca conversa nova."""
        try:
            d = json.loads(self._arq_sessao().read_text(encoding="utf-8"))
            sid = d.get("session_id") or None
        except (OSError, ValueError):
            return None
        if not sid:
            return None
        if not any(pasta_config().glob("projects/*/%s.jsonl" % sid)):
            try:
                self._arq_sessao().unlink()
            except OSError:
                pass
            return None
        return sid

    def _guardar_sessao(self, sid: str | None) -> None:
        if not sid:
            return
        self._arq_sessao().parent.mkdir(parents=True, exist_ok=True)
        self._arq_sessao().write_text(json.dumps(
            {"session_id": sid, "em": datetime.now().isoformat(timespec="seconds")}),
            encoding="utf-8")

    # -------------------------------------------------------- permissao --
    async def _pode_usar(self, nome: str, entrada: dict, contexto):
        from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny
        if nome == "AskUserQuestion":
            respostas = await self._perguntar(entrada)
            if respostas is None:
                return PermissionResultDeny(message="a pessoa nao respondeu; siga com a "
                                                    "opcao mais segura e diga o que assumiu")
            return PermissionResultAllow(updated_input={**entrada, "answers": respostas})
        if nome.startswith("mcp__vox__") or nome in FERRAMENTAS_SDK:
            return PermissionResultAllow()
        return PermissionResultDeny(message="O %s nao usa %s neste computador." % (NOME_TELA, nome))

    async def _perguntar(self, entrada: dict) -> dict | None:
        self.pergunta = self.loop.create_future()
        self.emitir({"tipo": "pergunta", "rodada": self.id,
                     "perguntas": entrada.get("questions") or []})
        try:
            return await asyncio.wait_for(self.pergunta, TIMEOUT_PERGUNTA_S)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            return None
        finally:
            self.pergunta = None

    def responder(self, respostas: dict) -> bool:
        f = self.pergunta
        if f is None or f.done():
            return False
        self.loop.call_soon_threadsafe(f.set_result, respostas)
        return True

    # ------------------------------------------------------------ opcoes --
    def _opcoes(self, chave: str, servidor, nomes_vox: list[str]):
        from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher
        raizes = [self.pasta, PASTA_AGENTE]
        hook = guarda.fazer_hook_cerca(raizes, lambda n, e, d: self.registro.append(
            {"ferramenta": n, "decisao": d}))
        pesquisa = [n for n in nomes_vox if n.endswith(("baixar_imagem", "cartao_manchete",
                                                        "inserir_imagem", "ler_transcricao"))]
        corte = [n for n in nomes_vox if n.endswith(("ler_transcricao", "ler_timeline",
                                                     "cortar_silencios", "remover_trecho",
                                                     "zoom_em_trecho"))]
        agentes = {
            "pesquisador": AgentDefinition(
                description="Pesquisa na internet: noticias, manchetes, imagens com "
                            "licenca livre. Baixa a imagem para o projeto e devolve "
                            "arquivo, fonte, licenca e um resumo curto.",
                prompt=(PASTA_AGENTE / "PESQUISADOR.md").read_text(encoding="utf-8")
                if (PASTA_AGENTE / "PESQUISADOR.md").exists() else
                "Voce pesquisa na internet para um editor de video. Responda em "
                "portugues, curto, com fonte e licenca de cada imagem.",
                tools=["WebSearch", "WebFetch"] + pesquisa,
                model="sonnet",
                maxTurns=15),
            "cortador": AgentDefinition(
                description="Le um trecho da transcricao e decide os cortes daquele "
                            "trecho (silencios, repeticoes, erros de fala). Para videos "
                            "longos, um cortador por trecho de ~7 minutos, em paralelo.",
                prompt="Voce decide cortes num trecho de video a partir da transcricao "
                       "com tempo por palavra. Leia SO o seu trecho: chame "
                       "ler_transcricao com t0 e t1 (segundos) que o editor principal "
                       "te passou -- a transcricao inteira nao cabe numa resposta. "
                       "Devolva os cortes como lista de [inicio, fim] em segundos e um "
                       "motivo curto para cada um. Nao aplique nada: quem aplica e o "
                       "editor principal.",
                tools=corte, model="sonnet", maxTurns=10),
        }
        return ClaudeAgentOptions(
            # o agente le os quadros compostos (JPEG ~80 kB); folga para mensagens grandes
            max_buffer_size=8_000_000,
            system_prompt=sistema(self.ctx["projeto"](), len(self.ctx["palavras"]())),
            model=self.modelo,
            mcp_servers={mcp_vox.NOME_SERVIDOR: servidor},
            allowed_tools=nomes_vox + FERRAMENTAS_SDK,
            disallowed_tools=BLOQUEADAS,
            permission_mode="default",
            can_use_tool=self._pode_usar,
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[hook])]},
            cwd=self.pasta,
            add_dirs=[PASTA_AGENTE],
            setting_sources=["project"],
            skills="all",
            agents=agentes,
            env={**guarda.chave_no_ambiente(chave),
                 "CLAUDE_CONFIG_DIR": str(pasta_config()),
                 "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1",
                 "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"},
            max_turns=MAX_TURNOS,
            max_budget_usd=self.teto,
            include_partial_messages=True,
            resume=self._sessao_anterior(),
        )

    # ------------------------------------------------------------- rodar --
    async def rodar(self) -> None:
        """A task: conversa com o SDK e enche a fila. Termina SEMPRE com `fim`."""
        import cofre
        self.loop = asyncio.get_running_loop()
        self._tarefa = asyncio.current_task()
        resultado = None
        try:
            chave = cofre.chave()
            if not chave:
                raise SemChave("Falta a chave de API. Abra a Configuracao (engrenagem) "
                               "e cole a sua chave da Anthropic.")
            self.guardar_estado()
            self.emitir({"tipo": "rodada", "id": self.id, "modo": "agente"})
            servidor, nomes = mcp_vox.montar(self.ctx, self.pasta, self._emitir_seguro,
                                             caminhos.ffmpeg_exe())
            from claude_agent_sdk import ClaudeSDKClient
            self.client = ClaudeSDKClient(self._opcoes(chave, servidor, nomes))
            await self.client.connect()
            self.emitir({"tipo": "pensando", "rotulo": "lendo o pedido"})
            await self.client.query(self._prompt())
            async for m in self.client.receive_response():
                resultado = self._traduzir(m) or resultado
                if self.cancelada:
                    break
        except asyncio.CancelledError:
            # `cancelar()` cortou a leitura porque o interrupt nao voltou a
            # tempo. E cancelamento nosso, nao do servidor: segue para o
            # fecho normal (restaurar + `cancelado` + `fim`).
            if not self.cancelada:
                raise
        except SemChave as e:
            self.emitir({"tipo": "erro", "texto": str(e), "acao": "Configuracao > chave de API",
                         "codigo": "sem_chave"})
        except Exception as e:  # tudo vira mensagem na tela, nunca silencio
            self.emitir({"tipo": "erro", **_traduzir_excecao(e)})
        finally:
            await self._fechar(resultado)

    def _prompt(self) -> str:
        p = self.pedido
        anexos = getattr(self, "anexos", None) or []
        if anexos:
            p += ("\n\n(a pessoa arrastou para o chat e ja estao em midia/ do projeto: %s -- use "
                  "inserir_imagem, trocar_cenario ou cartao_manchete com `imagem` conforme ela pedir)"
                  % ", ".join(anexos))
        return ("%s\n\n(o cursor da pessoa esta em %.1fs do video)" % (p, self.tempo)
                if self.tempo else p)

    async def _fechar(self, resultado) -> None:
        try:
            if self.client is not None:
                await self.client.disconnect()
        except Exception:
            pass
        _ATIVAS.pop(self.pid, None)
        projeto = self.ctx["projeto"]()
        if self.cancelada:
            projeto = self.restaurar_estado() or projeto
            self.emitir({"tipo": "cancelado", "acoes": 0, "projeto": projeto,
                         "desfeitas": self.acoes})
        uso = None
        if resultado is not None:
            linha = _custo.registrar(locais.DADOS / "uso.jsonl", resultado)
            uso = {"custo_usd": resultado.total_cost_usd,
                   "custo_brl": round((resultado.total_cost_usd or 0) * _custo.DOLAR_EM_REAL, 2),
                   "tokens_entrada": linha["tokens_entrada"],
                   "tokens_saida": linha["tokens_saida"],
                   "turnos": resultado.num_turns, "acoes": self.acoes,
                   "segundos": linha["segundos"], "modelo": self.modelo}
            self._guardar_sessao(resultado.session_id)
            if resultado.subtype and resultado.subtype != "success":
                self.emitir({"tipo": "aviso", "texto": _motivo_parada(resultado)})
        self.emitir({"tipo": "fim", "uso": uso, "projeto": projeto,
                     "acoes": self.acoes, "rodada": self.id})
        self.emitir({"tipo": "__fim__"})

    # ---------------------------------------------------------- traducao --
    def _traduzir(self, m) -> Any:
        """Uma mensagem do SDK -> zero ou mais eventos. Devolve o ResultMessage
        quando e ele."""
        from claude_agent_sdk import (AssistantMessage, ResultMessage, StreamEvent,
                                      SystemMessage, TextBlock, ToolUseBlock, UserMessage,
                                      ToolResultBlock)
        if isinstance(m, StreamEvent):
            ev = m.event or {}
            if ev.get("type") == "content_block_delta":
                d = ev.get("delta") or {}
                if d.get("type") == "text_delta" and d.get("text") and not m.parent_tool_use_id:
                    self.emitir({"tipo": "texto", "delta": d["text"]})
            return None
        if isinstance(m, AssistantMessage):
            for b in m.content:
                if isinstance(b, ToolUseBlock):
                    nome = b.name
                    self._nome_da_chamada[b.id] = nome
                    if nome.startswith("mcp__vox__"):
                        continue             # o proprio servidor emite a etapa
                    rot = ROTULOS_SDK.get(nome, nome)
                    if nome in ("Task", "Agent"):
                        rot = "chamando o %s" % (b.input or {}).get("subagent_type", "ajudante")
                    elif nome == "WebSearch" and (b.input or {}).get("query"):
                        rot = "pesquisando: %s" % b.input["query"][:60]
                    elif nome == "Skill" and (b.input or {}).get("skill"):
                        rot = "usando a skill %s" % b.input["skill"]
                    if m.parent_tool_use_id:
                        rot = "ajudante: " + rot
                    self.emitir({"tipo": "etapa", "rotulo": rot, "ferramenta": nome})
                elif isinstance(b, TextBlock) and m.parent_tool_use_id and b.text.strip():
                    self.emitir({"tipo": "etapa", "rotulo": "ajudante: " + b.text.strip()[:80]})
            return None
        if isinstance(m, UserMessage):
            # resultados de ferramenta com erro vindos do SDK (WebFetch falhou etc.)
            if isinstance(m.content, list):
                for b in m.content:
                    if isinstance(b, ToolResultBlock) and b.is_error:
                        # erro de ferramenta do VOX ja virou `aviso` no proprio
                        # servidor MCP; repetir aqui seria o mesmo erro duas vezes
                        if self._nome_da_chamada.get(b.tool_use_id, "").startswith("mcp__vox__"):
                            continue
                        t = b.content if isinstance(b.content, str) else json.dumps(b.content)[:200]
                        if "permission" not in (t or "").lower():
                            self.emitir({"tipo": "aviso", "texto": "uma etapa falhou: %s" % (t or "")[:200]})
            return None
        if isinstance(m, SystemMessage):
            if m.subtype == "init":
                self.emitir({"tipo": "pensando", "rotulo": "agente pronto"})
            return None
        if isinstance(m, ResultMessage):
            return m
        return None

    # ------------------------------------------------------------ cancelar --
    async def cancelar(self) -> None:
        self.cancelada = True
        self.emitir({"tipo": "pensando", "rotulo": "parando e voltando o video"})
        if self.pergunta is not None and not self.pergunta.done():
            self.pergunta.cancel()
        if self.client is not None:
            # O interrupt do SDK e educado: pede ao modelo para parar e espera
            # a confirmacao, que pode levar o resto do turno em andamento.
            # Medido em 10/10/2026: 10 s presos no timeout com a pessoa
            # olhando para "parando...". Tres segundos de cortesia e depois
            # cortamos a leitura; `_fechar` encerra o processo do agente.
            try:
                await asyncio.wait_for(self.client.interrupt(), 3)
            except Exception:
                pass
        if self._tarefa is not None and not self._tarefa.done()                 and self._tarefa is not asyncio.current_task():
            self._tarefa.cancel()


def _motivo_parada(r) -> str:
    s = r.subtype or ""
    if "budget" in s:
        return ("Parei: a rodada chegou ao teto de gasto (US$ %.2f). O que foi feito "
                "ate aqui ficou; peca o resto em outra rodada ou suba o teto." % (r.total_cost_usd or 0))
    if "max_turns" in s:
        return "Parei: a rodada deu voltas demais. O que foi feito ate aqui ficou."
    if r.is_error:
        return "O agente terminou com erro: %s" % ((r.result or "")[:300] or s)
    return "Rodada terminou: %s" % s


def _traduzir_excecao(e: Exception) -> dict:
    nome = type(e).__name__
    t = str(e)
    baixo = t.lower()
    if "401" in t or "authentication" in baixo or "invalid x-api-key" in baixo or "api key" in baixo:
        return {"texto": "A chave de API foi recusada (invalida ou revogada).",
                "acao": "Confira a chave em Configuracao e cole de novo.", "codigo": "chave_invalida"}
    if "402" in t or "credit" in baixo or "billing" in baixo:
        return {"texto": "A conta da API esta sem credito.",
                "acao": "Adicione credito em console.anthropic.com", "codigo": "sem_credito"}
    if "429" in t or "rate" in baixo:
        return {"texto": "A API pediu para esperar (limite de uso).",
                "acao": "Tente de novo em um minuto.", "codigo": "limite"}
    if nome in ("CLINotFoundError",):
        return {"texto": "O motor do %s nao foi encontrado. Reinstale o VOX Videos." % NOME_TELA,
                "codigo": "sem_sdk"}
    if nome in ("CLIConnectionError", "ProcessError"):
        return {"texto": "O motor do %s nao respondeu: %s" % (NOME_TELA, t[:300]),
                "acao": "Confira a internet e a chave de API; se persistir, reinicie o VOX.",
                "codigo": "motor"}
    if "getaddrinfo" in baixo or "connection" in baixo or "network" in baixo:
        return {"texto": "Sem conexao com a internet.", "acao": "Confira a rede e tente de novo.",
                "codigo": "rede"}
    return {"texto": "%s: %s" % (nome, t[:400]), "codigo": "inesperado"}


# ============================================================== entrada ====
async def correr(pid: str, pasta: Path, ctx: dict, pedido: str, tempo: float = 0.0,
                 teto_usd: float | None = None, modelo: str | None = None,
                 anexos: list[str] | None = None):
    """Gerador SSE: UMA rodada, do pedido ao fim. `anexos`: imagens que a
    pessoa arrastou para o chat (ja em midia/), ditas ao agente no pedido."""
    import chat as chat_rapido
    if pid in _ATIVAS:
        yield chat_rapido._sse("erro", texto="Ja ha uma rodada do %s rodando neste projeto. "
                                             "Espere ou clique em Parar." % NOME_TELA)
        yield chat_rapido._sse("fim", uso=None, projeto=ctx["projeto"](), acoes=0)
        return
    ctx["tempo_cursor"] = float(tempo or 0)
    r = Rodada(pid, pasta, ctx, pedido, tempo, teto_usd, modelo)
    r.anexos = [a for a in (anexos or []) if (pasta / "midia" / a).exists()]
    _ATIVAS[pid] = r
    historico_add(pasta, {"papel": "eu", "texto": pedido, **({"anexos": r.anexos} if r.anexos else {})})
    task = asyncio.ensure_future(r.rodar())
    texto_acum = ""
    try:
        while True:
            ev = await r.fila.get()
            if ev.get("tipo") == "__fim__":
                break
            if ev["tipo"] == "texto":
                texto_acum += ev["delta"]
            elif ev["tipo"] in ("acao", "aviso", "erro", "pergunta", "cancelado", "fim",
                                "resultados", "quadro"):
                if texto_acum.strip():
                    historico_add(pasta, {"papel": "ia", "texto": texto_acum})
                    texto_acum = ""
                if ev["tipo"] != "fim":
                    historico_add(pasta, {k: v for k, v in ev.items()
                                          if k in ("tipo", "ferramenta", "resumo", "rotulo", "texto",
                                                   "acao", "perguntas", "areas", "desfeitas",
                                                   "consulta", "itens", "url", "t", "imagem")}
                                  | {"papel": {"acao": "acao", "aviso": "aviso", "erro": "erro",
                                               "pergunta": "pergunta", "cancelado": "aviso",
                                               "resultados": "resultados", "quadro": "quadro"}[ev["tipo"]]})
                else:
                    historico_add(pasta, {"papel": "fim", "uso": ev.get("uso")})
            yield chat_rapido._sse(ev.pop("tipo"), **ev)
    finally:
        if not task.done():
            r.cancelada = True
            task.cancel()
        _ATIVAS.pop(pid, None)


async def cancelar(pid: str) -> bool:
    r = _ATIVAS.get(pid)
    if not r:
        return False
    await r.cancelar()
    return True


def responder(pid: str, respostas: dict) -> bool:
    r = _ATIVAS.get(pid)
    return bool(r and r.responder(respostas))


# ============================================================== historico ===
def _arq_hist(pasta: Path) -> Path:
    return pasta / "agente" / "historico.json"


def historico(pasta: Path) -> list[dict]:
    try:
        return json.loads(_arq_hist(pasta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def historico_add(pasta: Path, item: dict) -> None:
    h = historico(pasta)
    h.append({**item, "em": datetime.now().isoformat(timespec="seconds")})
    _arq_hist(pasta).parent.mkdir(parents=True, exist_ok=True)
    _arq_hist(pasta).write_text(json.dumps(h[-400:], ensure_ascii=False), encoding="utf-8")


def limpar(pasta: Path) -> None:
    """Apaga a conversa E a sessao: a proxima rodada comeca do zero."""
    for f in (_arq_hist(pasta), pasta / "agente" / "sessao.json"):
        try:
            f.unlink()
        except OSError:
            pass
