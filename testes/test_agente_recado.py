"""Parar rapido e recado no meio da edicao (14/10/2026).

    python -m pytest testes/test_agente_recado.py -q

Medido antes da mudanca: taskkill leva ~0,2 s por pid (mesmo ja morto) e o
Parar chamava um por um, duas vezes, em TODOS os pids da rodada -- numa
rodada longa, dezenas de segundos. Agora o Job Object mata tudo de uma vez e
o taskkill fica so para o que nao entrou no Job, em paralelo, uma vez.

Recado: a pessoa escreve com o editor trabalhando; o texto entra no proximo
passo (hook PostToolUse, sem interromper) ou, se a rodada acabar antes, vira
a proxima mensagem da mesma conversa.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "testes"))

from agente import sessao  # noqa: E402
from test_agente_trabalho import _ClienteFalso, _projeto  # noqa: E402


# ------------------------------------------------------------- parar ----
class _GrupoFalso:
    def __init__(self):
        self.mortes = 0

    def prender(self, pid):
        return pid % 2 == 0          # pares entram no Job, impares ficam fora

    def matar(self):
        self.mortes += 1


def test_parar_so_usa_taskkill_no_que_ficou_fora_do_job(tmp_path, monkeypatch):
    mortos = []
    monkeypatch.setattr(sessao, "matar_arvore", lambda pid: mortos.append(pid))
    r = sessao.Rodada("p", tmp_path, {}, "oi", None, None)
    r.grupo = _GrupoFalso()
    for pid in range(1, 11):
        r._ao_abrir(pid)
    asyncio.run(r._matar_tudo())
    asyncio.run(r._matar_tudo())     # o _fechar chama de novo: nao repete
    assert sorted(mortos) == [1, 3, 5, 7, 9]
    assert r.grupo.mortes == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Job Object e do Windows")
def test_parar_de_verdade_e_rapido_com_20_processos(tmp_path):
    r = sessao.Rodada("p", tmp_path, {}, "oi", None, None)
    r.grupo = sessao.GrupoDeProcessos()
    procs = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                              creationflags=subprocess.CREATE_NO_WINDOW) for _ in range(20)]
    for p in procs:
        r._ao_abrir(p.pid)
    t = time.time()
    asyncio.run(r._matar_tudo())
    gasto = time.time() - t
    for p in procs:
        p.wait(5)                     # todos morreram
    # antes: 20 x ~0,2 s de taskkill (x2 no _fechar); agora o Job mata de uma vez
    assert gasto < 2.0, "parar levou %.1f s" % gasto


# ------------------------------------------------------------ recado ----
def test_recado_entra_no_proximo_passo_sem_parar(tmp_path):
    r = sessao.Rodada("p", tmp_path, {}, "oi", None, None)
    assert asyncio.run(r._entregar_recados({"hook_event_name": "PostToolUse"}, "t1", None)) == {}
    r.mandar("deixa a legenda amarela")
    ev = r.fila.get_nowait()
    assert ev == {"tipo": "recado", "texto": "deixa a legenda amarela"}
    # dentro do pesquisador (subagente): nao entrega, guarda para o principal
    assert asyncio.run(r._entregar_recados({"hook_event_name": "PostToolUse", "agent_id": "x"}, "t", None)) == {}
    out = asyncio.run(r._entregar_recados({"hook_event_name": "PostToolUse"}, "t2", None))
    esp = out["hookSpecificOutput"]
    assert esp["hookEventName"] == "PostToolUse"
    assert "deixa a legenda amarela" in esp["additionalContext"]
    assert r.pendentes == []
    assert asyncio.run(r._entregar_recados({"hook_event_name": "PostToolUseFailure"}, "t3", None)) == {}


def test_sem_rodada_o_recado_e_recusado():
    assert sessao.mandar("nao-existe", "oi") is False


class _ClienteRecado(_ClienteFalso):
    """A pessoa manda um recado com a rodada quase no fim (depois do ultimo
    passo): ele tem de virar a proxima mensagem da MESMA conversa."""
    TEXTOS: list[str] = []

    async def query(self, texto):
        _ClienteRecado.TEXTOS.append(texto)
        await super().query(texto)

    async def receive_response(self):
        from claude_agent_sdk import ResultMessage
        if len(_ClienteRecado.TEXTOS) == 1:
            assert sessao.mandar("p1", "agora com a legenda amarela")
            async for m in super().receive_response():
                yield m
            return
        yield ResultMessage(subtype="success", duration_ms=5, duration_api_ms=5, is_error=False,
                            num_turns=2, session_id="s-1", total_cost_usd=0.2,
                            usage={"input_tokens": 10, "output_tokens": 5})


def test_recado_depois_do_ultimo_passo_vira_mensagem_seguinte(tmp_path, monkeypatch):
    import claude_agent_sdk
    import cofre
    import locais
    d, p = _projeto(tmp_path)
    monkeypatch.setattr(cofre, "chave", lambda: "sk-teste")
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(claude_agent_sdk, "ClaudeSDKClient", _ClienteRecado)
    _ClienteRecado.TEXTOS = []
    ctx = {"projeto": lambda: p, "transcrever": lambda: pytest.fail("nao devia transcrever")}

    async def rodar():
        out = []
        async for linha in sessao.correr("p1", d, ctx, "edita no automatico", teto_usd=1.0):
            out.append(json.loads(linha.split("data: ", 1)[1]))
        return out
    evs = asyncio.run(rodar())
    assert len(_ClienteRecado.TEXTOS) == 2
    assert "agora com a legenda amarela" in _ClienteRecado.TEXTOS[1]
    assert any(e["tipo"] == "recado" for e in evs)
    assert evs[-1]["tipo"] == "fim" and evs[-1]["uso"]["custo_usd"] == 0.2
    hooks = _ClienteFalso.ULTIMO.hooks
    assert {"PreToolUse", "PostToolUse", "PostToolUseFailure"} <= set(hooks)
    hist = sessao.historico(d)
    assert any(h.get("papel") == "eu" and h.get("no_meio") for h in hist)
    assert not sessao.ativa("p1")
