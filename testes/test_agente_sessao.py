"""A rodada do agente, do pedido ao `fim`, com o SDK FALSIFICADO.

    python -m pytest testes/test_agente_sessao.py -q

Nada aqui fala com a API nem sobe o claude.exe: `ClaudeSDKClient` e trocado
por um duble que devolve mensagens prontas e, no meio, chama uma ferramenta
do VOX pelo servidor MCP de verdade -- e assim que o agente real age.

Travado aqui:
  * as opcoes passadas ao SDK: Bash/Edit/Write em `disallowed_tools`,
    permission_mode "default", hook PreToolUse presente, so a chave no `env`,
    CLAUDE_CONFIG_DIR fora de ~/.claude, teto de gasto e max_turns;
  * a ordem dos eventos SSE (rodada, pensando, texto, etapa, acao, fim) e o
    `uso` com custo somado no registro que a Configuracao le;
  * sem chave: `erro` claro com codigo sem_chave e `fim`, sem travar;
  * chave invalida (401): `erro` com codigo chave_invalida;
  * cancelar no meio RESTAURA o project.json e as midias novas somem;
  * pergunta (AskUserQuestion) vira evento `pergunta` e a resposta chega
    ao SDK como `answers`;
  * a sessao e guardada para a proxima rodada retomar (resume).
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import claude_agent_sdk as sdk  # noqa: E402
import cofre  # noqa: E402
import locais  # noqa: E402
from agente import custo, sessao  # noqa: E402
from mcp.types import CallToolRequestParams  # noqa: E402

DUR = 23.0


def projeto_base() -> dict:
    return {"id": "teste", "formato": "9:16",
            "video": {"arquivo": "t.mp4", "duracao": DUR, "fps": 30, "largura": 1080, "altura": 1920},
            "legenda": {"estilo": None, "ajustes": {}, "ativa": True},
            "auto": {"remover_silencios": True, "normalizar": True},
            "cortes": [], "elementos": [], "cenas": [], "marca": {"ativa": False},
            "fundo": {"modo": "nenhum"}}


def fazer_ctx(pasta: Path):
    pj = pasta / "project.json"
    pj.write_text(json.dumps(projeto_base()), encoding="utf-8")
    estado = {"p": json.loads(pj.read_text(encoding="utf-8"))}

    def aplicar(patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(estado["p"].get(k), dict):
                estado["p"][k].update(v)
            else:
                estado["p"][k] = v
        pj.write_text(json.dumps(estado["p"]), encoding="utf-8")
        return estado["p"]

    def recarregar():
        estado["p"] = json.loads(pj.read_text(encoding="utf-8"))
        return estado["p"]

    return {"projeto": lambda: estado["p"], "palavras": lambda: [], "aplicar": aplicar,
            "pasta": pasta, "tarefa": lambda n, a: "ok", "recarregar": recarregar}


# ======================================================== duble do SDK ======
def resultado(**k):
    base = dict(subtype="success", duration_ms=1200, duration_api_ms=1000, is_error=False,
                num_turns=3, session_id="sess-1", total_cost_usd=0.0421,
                usage={"input_tokens": 1000, "cache_read_input_tokens": 4000,
                       "cache_creation_input_tokens": 0, "output_tokens": 300},
                result="feito")
    base.update(k)
    return sdk.ResultMessage(**base)


def texto_parcial(t: str):
    return sdk.StreamEvent(uuid="u1", session_id="s", parent_tool_use_id=None,
                           event={"type": "content_block_delta",
                                  "delta": {"type": "text_delta", "text": t}})


class Duble:
    """Um `ClaudeSDKClient` que segue um roteiro.

    O roteiro e uma lista; o item "vox:<ferramenta>:<json>" chama a
    ferramenta pelo servidor MCP que veio nas opcoes -- o caminho real.
    """
    roteiro: list = []
    opcoes_vistas: list = []
    perguntar: dict | None = None
    excecao: Exception | None = None
    esperar_cancelamento = False

    def __init__(self, options):
        Duble.opcoes_vistas.append(options)
        self.options = options
        self.interrompido = False
        self.respostas_pergunta = None

    async def connect(self):
        if Duble.excecao:
            raise Duble.excecao

    async def query(self, prompt, session_id="default"):
        self.prompt = prompt

    async def interrupt(self):
        self.interrompido = True

    async def disconnect(self):
        pass

    async def _vox(self, nome, args):
        inst = self.options.mcp_servers["vox"]["instance"]
        h = inst._request_handlers["tools/call"].handler
        return await h(None, CallToolRequestParams(name=nome, arguments=args))

    async def receive_response(self):
        if Duble.perguntar is not None:
            r = await self.options.can_use_tool("AskUserQuestion", Duble.perguntar, None)
            self.respostas_pergunta = getattr(r, "updated_input", {}).get("answers")
        for item in Duble.roteiro:
            if isinstance(item, str) and item.startswith("vox:"):
                _, nome, args = item.split(":", 2)
                await self._vox(nome, json.loads(args))
                continue
            if item == "esperar":
                for _ in range(200):
                    if self.interrompido:
                        return
                    await asyncio.sleep(0.02)
                continue
            yield item


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    Duble.roteiro = []
    Duble.opcoes_vistas = []
    Duble.perguntar = None
    Duble.excecao = None
    monkeypatch.setattr(sdk, "ClaudeSDKClient", Duble)
    monkeypatch.setattr(cofre, "chave", lambda: "sk-ant-teste-0001")
    monkeypatch.setattr(locais, "DADOS", tmp_path / "dados")
    monkeypatch.setattr(sessao, "_ATIVAS", {})
    pasta = tmp_path / "proj"
    (pasta / "midia").mkdir(parents=True)
    return pasta, fazer_ctx(pasta)


def eventos_de(pid, pasta, ctx, pedido, **k):
    async def junta():
        fora = []
        async for linha in sessao.correr(pid, pasta, ctx, pedido, **k):
            fora.append(json.loads(linha[len("data: "):]))
        return fora
    return asyncio.run(junta())


# ============================================================== rodada ======
def test_rodada_completa_eventos_opcoes_e_custo(ambiente, tmp_path):
    pasta, ctx = ambiente
    Duble.roteiro = [
        sdk.SystemMessage(subtype="init", data={}),
        texto_parcial("Vou ajustar o áudio."),
        sdk.AssistantMessage(content=[sdk.ToolUseBlock(id="t1", name="WebSearch",
                                                      input={"query": "saidinha temporaria"})],
                             model="claude-opus-5-5"),
        'vox:configurar_audio:{"normalizar": false}',
        resultado(),
    ]
    evs = eventos_de("p1", pasta, ctx, "deixa o áudio sem normalizar", tempo=3.2)
    tipos = [e["tipo"] for e in evs]
    assert tipos[0] == "rodada" and tipos[-1] == "fim"
    assert "texto" in tipos and "acao" in tipos
    assert tipos.index("acao") < tipos.index("fim")
    etapas = [e["rotulo"] for e in evs if e["tipo"] == "etapa"]
    assert any(r.startswith("pesquisando: saidinha") for r in etapas)
    acao = [e for e in evs if e["tipo"] == "acao"][0]
    assert acao["patch"] == {"auto": {"normalizar": False}} and acao["areas"] == ["audio"]
    assert ctx["projeto"]()["auto"]["normalizar"] is False
    fim = evs[-1]
    assert fim["acoes"] == 1
    assert fim["uso"]["custo_usd"] == 0.0421 and fim["uso"]["tokens_entrada"] == 5000
    # o custo entrou no MESMO registro que a Configuracao soma
    linhas = (tmp_path / "dados" / "uso.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1
    d = json.loads(linhas[0])
    assert d["modelo"].startswith("agente/") and d["custo"] == 0.0421 and d["turnos"] == 3
    # a sessao ficou guardada para a proxima rodada retomar
    assert json.loads((pasta / "agente" / "sessao.json").read_text())["session_id"] == "sess-1"
    # o historico da tela
    h = sessao.historico(pasta)
    assert h[0]["papel"] == "eu" and any(x["papel"] == "acao" for x in h)

    # ------------------------------------------------------ as opcoes ------
    o = Duble.opcoes_vistas[0]
    assert {"Bash", "Edit", "Write", "NotebookEdit"} <= set(o.disallowed_tools)
    assert o.permission_mode == "default"
    assert o.can_use_tool is not None
    assert "PreToolUse" in o.hooks and o.hooks["PreToolUse"]
    assert o.env["ANTHROPIC_API_KEY"] == "sk-ant-teste-0001"
    assert ".claude" not in o.env["CLAUDE_CONFIG_DIR"] or "VOX" in o.env["CLAUDE_CONFIG_DIR"]
    assert str(tmp_path) in o.env["CLAUDE_CONFIG_DIR"]
    assert o.max_budget_usd == custo.TETO_PADRAO_USD
    assert o.max_turns == sessao.MAX_TURNOS
    assert o.model == custo.MODELO_PRINCIPAL
    assert "mcp__vox__configurar_audio" in o.allowed_tools
    assert o.resume is None
    assert set(o.agents) == {"pesquisador", "cortador"}
    assert "Bash" not in (o.agents["pesquisador"].tools or [])
    assert Path(o.cwd) == pasta

    # segunda rodada retoma a sessao -- se a conversa ainda existir no CLI
    # (projects/<slug>/<id>.jsonl na pasta de config da base)
    conv = sessao.pasta_config() / "projects" / "D--x" / "sess-1.jsonl"
    conv.parent.mkdir(parents=True, exist_ok=True); conv.write_text("{}")
    Duble.roteiro = [resultado(session_id="sess-2")]
    eventos_de("p1", pasta, ctx, "e agora?")
    assert Duble.opcoes_vistas[1].resume == "sess-1"
    # conversa sumiu (base copiada, config apagada): comeca do zero, sem erro
    conv.unlink()
    Duble.roteiro = [resultado(session_id="sess-3")]
    eventos_de("p1", pasta, ctx, "de novo")
    assert Duble.opcoes_vistas[2].resume is None


def test_sem_chave_da_erro_claro_e_nao_trava(ambiente, monkeypatch):
    pasta, ctx = ambiente
    monkeypatch.setattr(cofre, "chave", lambda: None)
    evs = eventos_de("p2", pasta, ctx, "edita")
    erro = [e for e in evs if e["tipo"] == "erro"][0]
    assert erro["codigo"] == "sem_chave" and "chave" in erro["texto"].lower()
    assert evs[-1]["tipo"] == "fim" and evs[-1]["uso"] is None
    assert Duble.opcoes_vistas == []          # o SDK nem foi chamado


def test_chave_invalida_vira_mensagem_em_portugues(ambiente):
    pasta, ctx = ambiente
    Duble.excecao = RuntimeError("API Error: 401 {\"type\":\"authentication_error\",\"message\":\"invalid x-api-key\"}")
    evs = eventos_de("p3", pasta, ctx, "edita")
    erro = [e for e in evs if e["tipo"] == "erro"][0]
    assert erro["codigo"] == "chave_invalida"
    assert "recusada" in erro["texto"]
    assert evs[-1]["tipo"] == "fim"


def test_estado_sem_chave(monkeypatch):
    monkeypatch.setattr(cofre, "chave", lambda: None)
    e = sessao.estado()
    assert e["pronto"] is False and e["codigo"] == "sem_chave"
    monkeypatch.setattr(cofre, "chave", lambda: "sk-x")
    assert sessao.estado()["pronto"] is True


def test_cancelar_restaura_o_projeto_e_apaga_midias_novas(ambiente):
    pasta, ctx = ambiente
    antes = (pasta / "project.json").read_bytes()
    Duble.roteiro = [
        texto_parcial("Começando."),
        'vox:configurar_audio:{"normalizar": false}',
        "esperar",
        resultado(),
    ]

    async def roda_e_cancela():
        fora = []
        gen = sessao.correr("p4", pasta, ctx, "faz tudo")
        async for linha in gen:
            ev = json.loads(linha[len("data: "):])
            fora.append(ev)
            if ev["tipo"] == "acao":
                # a rodada criou uma midia nova no meio do caminho
                (pasta / "midia" / "manchete_x.png").write_bytes(b"png")
                assert await sessao.cancelar("p4")
        return fora

    evs = asyncio.run(roda_e_cancela())
    tipos = [e["tipo"] for e in evs]
    assert "cancelado" in tipos and tipos[-1] == "fim"
    canc = [e for e in evs if e["tipo"] == "cancelado"][0]
    assert canc["desfeitas"] == 1
    assert canc["projeto"]["auto"]["normalizar"] is True       # voltou
    assert (pasta / "project.json").read_bytes() == antes
    assert not (pasta / "midia" / "manchete_x.png").exists()
    assert ctx["projeto"]()["auto"]["normalizar"] is True


def test_pergunta_chega_a_tela_e_a_resposta_volta_ao_sdk(ambiente):
    pasta, ctx = ambiente
    Duble.perguntar = {"questions": [{"question": "Qual cor da legenda?", "header": "Cor",
                                      "options": [{"label": "amarela"}, {"label": "branca"}]}]}
    Duble.roteiro = [resultado()]

    async def roda():
        fora = []
        async for linha in sessao.correr("p5", pasta, ctx, "muda a legenda"):
            ev = json.loads(linha[len("data: "):])
            fora.append(ev)
            if ev["tipo"] == "pergunta":
                assert ev["perguntas"][0]["question"] == "Qual cor da legenda?"
                assert sessao.responder("p5", {"Qual cor da legenda?": "amarela"})
        return fora

    evs = asyncio.run(roda())
    assert [e["tipo"] for e in evs if e["tipo"] == "pergunta"] == ["pergunta"]
    assert evs[-1]["tipo"] == "fim"
    assert not sessao.responder("p5", {})       # fora da rodada: nada aberto


def test_duas_rodadas_no_mesmo_projeto_nao_se_atropelam(ambiente):
    pasta, ctx = ambiente
    sessao._ATIVAS["p6"] = object()           # ha uma rodada em curso
    evs = eventos_de("p6", pasta, ctx, "outra")
    assert evs[0]["tipo"] == "erro" and "Parar" in evs[0]["texto"]
    assert evs[-1]["tipo"] == "fim"


def test_teto_de_gasto_atingido_vira_aviso(ambiente):
    pasta, ctx = ambiente
    Duble.roteiro = [resultado(subtype="error_max_budget_usd", is_error=True, total_cost_usd=2.0)]
    evs = eventos_de("p7", pasta, ctx, "edita", teto_usd=2.0)
    aviso = [e for e in evs if e["tipo"] == "aviso"][0]
    assert "teto" in aviso["texto"] and "2.00" in aviso["texto"]
    assert Duble.opcoes_vistas[0].max_budget_usd == 2.0


# ================================================================ custo ======
def test_estimativa_cresce_com_a_transcricao():
    curta = custo.estimar([{"text": "oi"}] * 10, "corta")
    longa = custo.estimar([{"text": "palavra"}] * 5000, "corta")
    assert longa["maximo_usd"] > curta["maximo_usd"] > 0
    assert curta["minimo_usd"] < curta["maximo_usd"]
    assert curta["maximo_brl"] == round(curta["maximo_usd"] * custo.DOLAR_EM_REAL, 2)
    assert "estimativa" in curta["aviso"]


def test_estimativa_de_video_longo_conta_mais_turnos():
    curto = custo.estimar([{"text": "p", "end": i * 0.45} for i in range(1300)], "edita")   # ~10 min
    longo = custo.estimar([{"text": "p", "end": i * 0.45} for i in range(4000)], "edita")   # ~30 min
    assert curto["turnos"] == 8
    assert longo["turnos"] >= 26          # medido: 30 turnos numa rodada real de 30 min
    assert longo["maximo_usd"] > 1.5      # a rodada real custou US$ 2,14
