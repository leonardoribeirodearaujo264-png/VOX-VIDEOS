"""O agente independente (12/10/2026): pasta de trabalho, sessao, versoes.

    python -m pytest testes/test_agente_trabalho.py -q

Travado aqui, sem rede e sem gastar API:
  * a pasta de trabalho nasce com o video (link fisico), a transcricao e o
    projeto.json; as skills sao copiadas a cada rodada;
  * o processo do agente recebe um ambiente MINIMO: nada do USERPROFILE,
    APPDATA ou PATH reais; PATH so com os programas do VOX;
  * uma rodada (com um SDK falso) leva os eventos do kit (eventos.jsonl)
    para a tela, guarda o historico e termina com `fim` e as versoes;
  * Parar mata a ARVORE de processos (filho e neto), nao so o primeiro;
  * `vox voltar` cria uma versao nova igual a anterior sem renderizar;
  * a mesma imagem tem a mesma chave (so a legenda mudou -> reaproveita);
  * "Ajustar a mao" cria um projeto novo: video da versao como base e a
    legenda como camada, sem cortar/normalizar de novo;
  * os 9 modelos viram guias de estilo em texto.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

from agente import sessao, trabalho  # noqa: E402


def _projeto(tmp_path, transcricao=True):
    d = tmp_path / "Projetos" / "p1"
    (d / "source").mkdir(parents=True)
    (d / "captions").mkdir()
    (d / "source" / "bruto.MOV").write_bytes(b"x" * 1000)
    if transcricao:
        (d / "captions" / "transcript.json").write_text(json.dumps(
            {"words": [{"text": "oi", "start": 0.1, "end": 0.4}]}), encoding="utf-8")
    p = {"id": "p1", "nome": "teste", "formato": "9:16",
         "video": {"arquivo": "bruto.MOV", "duracao": 35.4, "largura": 1080, "altura": 1920, "fps": 30}}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    return d, p


# ============================================================ pasta ========
def test_preparar_cria_a_pasta_com_video_transcricao_e_projeto(tmp_path):
    d, p = _projeto(tmp_path)
    t = trabalho.preparar(d, p)
    assert t == d / "_agente" / "trabalho"
    for s in ("entrada", "assets", "scripts", "previas", "versoes"):
        assert (t / s).is_dir()
    v = t / "entrada" / "video.mov"
    assert v.read_bytes() == b"x" * 1000
    assert os.stat(v).st_nlink == 2          # link fisico: nao gasta disco
    assert json.loads((t / "entrada" / "transcricao.json").read_text(encoding="utf-8"))["words"][0]["text"] == "oi"
    info = json.loads((t / "entrada" / "projeto.json").read_text(encoding="utf-8"))
    assert info["fonte"] == "entrada/video.mov" and info["duracao"] == 35.4 and info["transcrito"]
    assert trabalho.tamanho_mb(t) == 0       # o video ligado nao conta duas vezes
    assert trabalho.preparar(d, p) == t      # idempotente


def test_skills_vao_para_a_pasta_de_trabalho(tmp_path):
    d, p = _projeto(tmp_path)
    t = trabalho.preparar(d, p)
    nomes = sessao.copiar_skills(t)
    assert {"video-editor-pro", "guia-edicao-vox"} <= set(nomes)
    assert (t / ".claude" / "skills" / "video-editor-pro" / "referencias" / "noticias.md").exists()
    sk = (t / ".claude" / "skills" / "video-editor-pro" / "SKILL.md").read_text(encoding="utf-8")
    assert "vox montar" in sk and "license: MIT" in sk
    assert "Claude Code" not in sk


def test_prompt_do_editor_nao_cita_o_produto_de_terceiros():
    for f in [RAIZ / "_agente" / "PROMPT-EDITOR.md", *(RAIZ / "_agente" / ".claude" / "skills").rglob("*.md")]:
        assert "Claude Code" not in f.read_text(encoding="utf-8"), f


# ========================================================= ambiente ========
def test_ambiente_do_agente_e_minimo(tmp_path, monkeypatch):
    d, p = _projeto(tmp_path)
    t = trabalho.preparar(d, p)
    monkeypatch.setenv("USERPROFILE", r"C:\Users\pessoa")
    monkeypatch.setenv("APPDATA", r"C:\Users\pessoa\AppData\Roaming")
    monkeypatch.setenv("SEGREDO_DO_VOX", "nao-pode-vazar")
    env = sessao.ambiente(t, "sk-teste")
    assert env["ANTHROPIC_API_KEY"] == "sk-teste"
    assert "SEGREDO_DO_VOX" not in env
    assert "pessoa" not in env["USERPROFILE"] and "pessoa" not in env["APPDATA"]
    assert env["TEMP"].startswith(str(t))
    assert env["VOX_TRABALHO"] == str(t)
    assert env["CLAUDE_CODE_USE_POWERSHELL_TOOL"] == "1"
    assert int(env["BASH_MAX_TIMEOUT_MS"]) >= 3600000         # render com recorte passa de 10 min
    caminhos_path = env["PATH"].split(os.pathsep)
    assert any(c.endswith(os.path.join("_agente", "kit")) for c in caminhos_path)
    assert not any(c.lower().rstrip("\\").endswith("system32") for c in caminhos_path)
    assert all("Git" not in c and "nodejs" not in c.lower() for c in caminhos_path)


def test_limite_de_tempo_cresce_com_o_video():
    assert sessao.limite_tempo_s(35) == 1200 + 210
    assert sessao.limite_tempo_s(300) == 1200 + 1800
    assert sessao.limite_tempo_s(10_000) == 7200


def test_executaveis_existem():
    exes = sessao.executaveis()
    assert any(e.name == "vox.cmd" for e in exes)
    assert all(e.exists() for e in exes)


# ===================================================== rodada (SDK falso) ==
class _ClienteFalso:
    """Faz o papel do ClaudeSDKClient: o "agente" roda o kit (escreve em
    eventos.jsonl), fala e termina."""

    TOTAL = 0.12           # custo ACUMULADO da conversa, como o SDK devolve
    ULTIMO = None

    def __init__(self, opcoes):
        self.opcoes = opcoes
        _ClienteFalso.ULTIMO = opcoes

    async def connect(self):
        # o embrulho do anyio recebe o ambiente da rodada: confere aqui
        from agente import sem_janela
        env, ao_abrir = sem_janela.RODADA.get()
        assert env is not None and env["VOX_TRABALHO"] == str(self.opcoes.cwd)
        assert ao_abrir is not None

    async def query(self, texto):
        self.texto = texto
        _ClienteFalso.ULTIMO_TEXTO = texto

    async def receive_response(self):
        from claude_agent_sdk import ResultMessage
        trab = Path(self.opcoes.cwd)
        with open(trab / "eventos.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"tipo": "passo", "texto": "cortando os silencios"}) + "\n")
            f.write(json.dumps({"tipo": "quadro", "texto": "folha", "arquivo": "previas/folha_v1.jpg"}) + "\n")
        v = trab / "versoes" / "v1"
        v.mkdir(parents=True)
        (v / "final.mp4").write_bytes(b"mp4")
        (v / "edicao.json").write_text(json.dumps({"versao": "v1", "duracao_saida": 30.0, "pedido": "x"}),
                                       encoding="utf-8")
        with open(trab / "eventos.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"tipo": "versao", "texto": "versao v1 pronta", "versao": "v1",
                                "arquivo": "versoes/v1/final.mp4"}) + "\n")
        await asyncio.sleep(sessao.INTERVALO_VIGIA_S * 1.6)       # a vigia le os eventos
        yield ResultMessage(subtype="success", duration_ms=10, duration_api_ms=10, is_error=False,
                            num_turns=3, session_id="s-1", total_cost_usd=_ClienteFalso.TOTAL,
                            usage={"input_tokens": 100, "output_tokens": 20})

    async def disconnect(self):
        pass


def test_rodada_leva_os_eventos_do_kit_para_a_tela(tmp_path, monkeypatch):
    import claude_agent_sdk
    import cofre
    import locais
    d, p = _projeto(tmp_path)
    monkeypatch.setattr(cofre, "chave", lambda: "sk-teste")
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(claude_agent_sdk, "ClaudeSDKClient", _ClienteFalso)
    ctx = {"projeto": lambda: p, "transcrever": lambda: pytest.fail("nao devia transcrever")}

    async def rodar():
        out = []
        async for linha in sessao.correr("p1", d, ctx, "edita no automatico", teto_usd=1.0):
            out.append(json.loads(linha.split("data: ", 1)[1]))
        return out
    evs = asyncio.run(rodar())
    tipos = [e["tipo"] for e in evs]
    assert tipos[0] == "rodada" and tipos[-1] == "fim"
    assert {"passo", "quadro", "versao"} <= set(tipos)
    v = next(e for e in evs if e["tipo"] == "versao")
    assert v["versao"] == "v1" and v["versoes"][0]["versao"] == "v1"
    fim = evs[-1]
    assert fim["versoes_novas"] == ["v1"] and fim["uso"]["custo_usd"] == 0.12
    hist = sessao.historico(d)
    assert hist[0]["papel"] == "eu" and any(h["papel"] == "versao" for h in hist)
    assert json.loads((d / "agente" / "sessao_trabalho.json").read_text(encoding="utf-8"))["session_id"] == "s-1"
    assert not sessao.ativa("p1")


def test_sem_transcricao_transcreve_antes(tmp_path, monkeypatch):
    import claude_agent_sdk
    import cofre
    import locais
    d, p = _projeto(tmp_path, transcricao=False)
    monkeypatch.setattr(cofre, "chave", lambda: "sk-teste")
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(claude_agent_sdk, "ClaudeSDKClient", _ClienteFalso)
    feito = []

    def transcrever():
        (d / "captions" / "transcript.json").write_text('{"words": []}', encoding="utf-8")
        feito.append(1)

    async def rodar():
        return [json.loads(x.split("data: ", 1)[1]) async for x in
                sessao.correr("p1", d, {"projeto": lambda: p, "transcrever": transcrever}, "edita")]
    evs = asyncio.run(rodar())
    assert feito == [1]
    assert any(e["tipo"] == "passo" and "transcrevendo" in e["texto"] for e in evs)


def test_sem_chave_explica_e_termina(tmp_path, monkeypatch):
    import cofre
    d, p = _projeto(tmp_path)
    monkeypatch.setattr(cofre, "chave", lambda: None)

    async def rodar():
        return [json.loads(x.split("data: ", 1)[1]) async for x in
                sessao.correr("p1", d, {"projeto": lambda: p, "transcrever": lambda: None}, "edita")]
    evs = asyncio.run(rodar())
    erro = next(e for e in evs if e["tipo"] == "erro")
    assert erro["codigo"] == "sem_chave" and evs[-1]["tipo"] == "fim"


# =========================================================== parar =========
@pytest.mark.skipif(sys.platform != "win32", reason="taskkill /T e do Windows")
def test_parar_mata_a_arvore_inteira(tmp_path):
    """Filho que abre um neto (como o agente abre o ffmpeg): os dois morrem."""
    marca = tmp_path / "neto.pid"
    codigo = ("import subprocess,sys,time;"
              "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)']);"
              "open(r'%s','w').write(str(p.pid));time.sleep(120)" % marca)
    filho = subprocess.Popen([sys.executable, "-c", codigo], creationflags=subprocess.CREATE_NO_WINDOW)
    fim = time.time() + 15
    while time.time() < fim and not (marca.exists() and marca.read_text()):
        time.sleep(0.1)
    neto = int(marca.read_text())
    sessao.matar_arvore(filho.pid)
    filho.wait(10)

    def vivo(pid):
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return str(pid) in r.stdout
    fim = time.time() + 10
    while time.time() < fim and vivo(neto):
        time.sleep(0.2)
    assert not vivo(neto), "o neto (ffmpeg, python...) continuou rodando depois do Parar"


# ========================================================== versoes ========
def _versao(trab, nome, legenda="08-juridico-premium"):
    v = trab / "versoes" / nome
    v.mkdir(parents=True)
    (v / "final.mp4").write_bytes(b"final-" + nome.encode())
    (v / "sem_legenda.mp4").write_bytes(b"sem-" + nome.encode())
    (v / "legenda.srt").write_text("1", encoding="utf-8")
    (v / "edicao.json").write_text(json.dumps({"versao": nome, "duracao_saida": 30.0,
                                               "legenda": {"estilo": legenda}}), encoding="utf-8")
    return v


def test_voltar_cria_versao_nova_igual_sem_renderizar(tmp_path):
    import montar
    trab = tmp_path / "t"
    _versao(trab, "v1")
    _versao(trab, "v2", "02-reels-amarelo")
    eventos = []
    r = montar.voltar(trab, "v1", avisar=lambda tipo, texto, **k: eventos.append((tipo, k)))
    assert r["versao"] == "v3" and r["copia_de"] == "v1"
    v3 = trab / "versoes" / "v3"
    assert (v3 / "final.mp4").read_bytes() == b"final-v1"
    ed = json.loads((v3 / "edicao.json").read_text(encoding="utf-8"))
    assert ed["versao"] == "v3" and ed["copia_de"] == "v1" and ed["legenda"]["estilo"] == "08-juridico-premium"
    assert eventos[-1][0] == "versao" and eventos[-1][1]["versao"] == "v3"
    assert [v["versao"] for v in trabalho.versoes(trab)] == ["v1", "v2", "v3"]
    with pytest.raises(montar.ErroMontar):
        montar.voltar(trab, "v9")


def test_mesma_imagem_mesma_chave_legenda_nao_entra(tmp_path):
    import montar
    q = {"auto": {"zoom_alternado": True}, "fundo": {"modo": "nenhum"}, "formato": "9:16",
         "motion": [], "elementos": [], "legenda": {"estilo": "a"}}
    a = montar._chave_imagem(q, [[0, 3]], {}, {}, None, None)
    q2 = {**q, "legenda": {"estilo": "b", "ajustes": {"y_pct": 60}}}
    assert montar._chave_imagem(q2, [[0, 3]], {}, {}, None, None) == a
    assert montar._chave_imagem(q, [[0, 2.9]], {}, {}, None, None) != a
    trab = tmp_path / "t"
    v = _versao(trab, "v1")
    (v / "_chave.txt").write_text(a, encoding="utf-8")
    assert montar._sem_legenda_igual(trab, a) == v / "sem_legenda.mp4"
    assert montar._sem_legenda_igual(trab, "outra") is None


# ===================================================== ajustar a mao =======
def _mp4(destino: Path):
    import caminhos
    subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=108x192:d=1",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "1", "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(destino)],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=60)


def test_ajustar_a_mao_cria_projeto_com_a_versao_como_base(tmp_path, monkeypatch):
    import app as backend
    import locais
    from starlette.testclient import TestClient
    d, p = _projeto(tmp_path)
    trab = trabalho.preparar(d, p)
    v = _versao(trab, "v2")
    _mp4(v / "sem_legenda.mp4")
    (v / "palavras.json").write_text(json.dumps({"words": [{"text": "oi", "start": 0.0, "end": 0.3}]}),
                                     encoding="utf-8")
    (v / "edicao.json").write_text(json.dumps({"versao": "v2", "formato": "9:16", "duracao_saida": 1.0,
                                               "legenda": {"estilo": "08-juridico-premium",
                                                           "ajustes": {"y_pct": 66}}}), encoding="utf-8")
    monkeypatch.setattr(backend, "PROJETOS", tmp_path / "Projetos")
    monkeypatch.setattr(locais, "cache_do_projeto", lambda pid: tmp_path / "Cache" / pid)
    c = TestClient(backend.app, raise_server_exceptions=False)
    r = c.post("/api/projetos/p1/agente/ajustar-a-mao", json={"versao": "v2"})
    assert r.status_code == 200, r.text
    q = r.json()
    novo = tmp_path / "Projetos" / q["id"]
    assert q["id"] != "p1" and "v2" in q["nome"]
    assert q["origem_agente"] == {"projeto": "p1", "versao": "v2"}
    assert q["legenda"] == {"estilo": "08-juridico-premium", "ajustes": {"y_pct": 66}, "ativa": True}
    assert q["auto"]["remover_silencios"] is False and q["auto"]["normalizar"] is False
    assert q["auto"]["zoom_alternado"] is False
    assert (novo / "source" / q["video"]["arquivo"]).exists() and q["video"]["duracao"] > 0.5
    tr = json.loads((novo / "captions" / "transcript.json").read_text(encoding="utf-8"))
    assert tr["words"][0]["text"] == "oi"
    assert (d / "project.json").exists()                                  # o projeto do agente fica
    assert c.post("/api/projetos/p1/agente/ajustar-a-mao", json={"versao": "v9"}).status_code == 404
    assert c.post("/api/projetos/p1/agente/ajustar-a-mao", json={"versao": "../x"}).status_code == 400


# ========================================================== estilos ========
def test_cada_modelo_vira_guia_de_estilo():
    import gerar_estilos
    guias = gerar_estilos.gerar()
    modelos = sorted(f.stem for f in (RAIZ / "presets" / "modelos").glob("*.json"))
    assert sorted(g.stem for g in guias) == modelos and len(modelos) >= 9
    jp = (RAIZ / "_agente" / "estilos" / "juridico-premium.md").read_text(encoding="utf-8")
    assert "08-juridico-premium" in jp and "D4AF37" in jp and "a ferramenta faz sozinha" not in jp


def test_espera_a_cli_iniciar_mesmo_com_a_cpu_ocupada():
    """Com transcricao rodando, a CLI passou de 60 s para iniciar (12/10/2026)."""
    assert int(os.environ["CLAUDE_CODE_STREAM_CLOSE_TIMEOUT"]) >= 300000


def _preparar_falso(tmp_path, monkeypatch):
    import claude_agent_sdk
    import cofre
    import locais
    d, p = _projeto(tmp_path)
    monkeypatch.setattr(cofre, "chave", lambda: "sk-teste")
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(claude_agent_sdk, "ClaudeSDKClient", _ClienteFalso)
    return d, p, {"projeto": lambda: p, "transcrever": lambda: None}


def test_tela_que_cai_nao_para_o_agente(tmp_path, monkeypatch):
    """Fechar a gaveta (Esc), recarregar a pagina ou a conexao cair: o agente
    continua e a versao sai. Antes a rodada era cancelada (12/10/2026)."""
    d, p, ctx = _preparar_falso(tmp_path, monkeypatch)

    async def rodar():
        g = sessao.correr("p1", d, ctx, "edita")
        primeiro = json.loads((await g.__anext__()).split("data: ", 1)[1])
        await g.aclose()                               # a tela foi embora
        assert sessao.ativa("p1")
        fim = time.time() + 20
        while sessao.ativa("p1") and time.time() < fim:
            await asyncio.sleep(0.2)
        return primeiro
    primeiro = asyncio.run(rodar())
    assert primeiro["tipo"] == "rodada"
    assert not sessao.ativa("p1")
    hist = sessao.historico(d)
    assert any(h["papel"] == "versao" for h in hist) and hist[-1]["papel"] == "fim"
    assert (d / "_agente" / "trabalho" / "versoes" / "v1" / "final.mp4").exists()


def test_quem_reconecta_ve_o_que_aconteceu_e_segue_ao_vivo(tmp_path, monkeypatch):
    d, p, ctx = _preparar_falso(tmp_path, monkeypatch)

    async def rodar():
        g = sessao.correr("p1", d, ctx, "edita")
        await g.__anext__()
        await g.aclose()
        evs = [json.loads(x.split("data: ", 1)[1]) async for x in sessao.acompanhar("p1")]
        depois = [json.loads(x.split("data: ", 1)[1]) async for x in sessao.acompanhar("p1")]
        return evs, depois
    evs, depois = asyncio.run(rodar())
    tipos = [e["tipo"] for e in evs]
    assert tipos[0] == "reconectado" and evs[0]["pedido"] == "edita"
    assert "rodada" in tipos and "versao" in tipos and tipos[-1] == "fim"
    assert depois == [{"tipo": "fim", "uso": None, "versoes": [], "sem_rodada": True}]


def test_custo_da_rodada_e_a_diferenca(tmp_path, monkeypatch):
    """O SDK devolve o custo acumulado da conversa retomada: o 1o ajuste veio
    como US$ 1,25 (0,76 da edicao + 0,49 dele). A tela e o contador mostram so
    o da rodada; o teto do SDK ja e por rodada (12/10/2026)."""
    import locais
    d, p, ctx = _preparar_falso(tmp_path, monkeypatch)

    async def rodada(total, versao_existente):
        _ClienteFalso.TOTAL = total
        if versao_existente:
            import shutil
            shutil.rmtree(d / "_agente" / "trabalho" / "versoes" / "v1")
        return [json.loads(x.split("data: ", 1)[1]) async for x in sessao.correr("p1", d, ctx, "edita", teto_usd=2.0)]
    try:
        primeira = asyncio.run(rodada(0.76, False))
        # a conversa existe no CLI: a proxima rodada retoma
        conv = locais.DADOS / "agente" / "projects" / "x"
        conv.mkdir(parents=True)
        (conv / "s-1.jsonl").write_text("{}", encoding="utf-8")
        segunda = asyncio.run(rodada(1.25, True))
    finally:
        _ClienteFalso.TOTAL = 0.12
    assert primeira[-1]["uso"]["custo_usd"] == 0.76
    assert _ClienteFalso.ULTIMO.resume == "s-1"
    assert _ClienteFalso.ULTIMO.max_budget_usd == 2.0               # teto e por rodada
    assert abs(segunda[-1]["uso"]["custo_usd"] - 0.49) < 1e-9
    assert segunda[-1]["uso"]["custo_acumulado_usd"] == 1.25
    linhas = [json.loads(x) for x in (locais.DADOS / "uso.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [round(x["custo"], 2) for x in linhas] == [0.76, 0.49]


class _ClienteComAvisoPendente(_ClienteFalso):
    """Retomada com aviso na fila: o 1o resultado vem com 0 turnos."""
    chamadas = 0

    async def receive_response(self):
        from claude_agent_sdk import ResultMessage
        _ClienteComAvisoPendente.chamadas += 1
        if _ClienteComAvisoPendente.chamadas == 1:
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False,
                                num_turns=0, session_id="s-1", total_cost_usd=0.0, usage={})
            return
        async for m in _ClienteFalso.receive_response(self):
            yield m


def test_resultado_vazio_da_retomada_nao_encerra_a_rodada(tmp_path, monkeypatch):
    import claude_agent_sdk
    d, p, ctx = _preparar_falso(tmp_path, monkeypatch)
    monkeypatch.setattr(claude_agent_sdk, "ClaudeSDKClient", _ClienteComAvisoPendente)
    _ClienteComAvisoPendente.chamadas = 0

    async def rodar():
        return [json.loads(x.split("data: ", 1)[1]) async for x in sessao.correr("p1", d, ctx, "edita")]
    evs = asyncio.run(rodar())
    assert any(e["tipo"] == "versao" for e in evs), [e["tipo"] for e in evs]
    assert evs[-1]["uso"]["turnos"] == 3
    assert not any(e["tipo"] == "aviso" and "sem trabalhar" in e.get("texto", "") for e in evs)


@pytest.mark.skipif(sys.platform != "win32", reason="Job Object e do Windows")
def test_parar_mata_ate_o_neto_orfao(tmp_path):
    """O render que o agente disparou em segundo plano sobreviveu ao fim da
    rodada (12/10/2026): o processo do meio saiu, o neto ficou orfao e o
    taskkill /T nao o achou. O Job Object pega todos os descendentes."""
    marca = tmp_path / "neto.pid"
    codigo = ("import subprocess,sys;"
              "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'],"
              "creationflags=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW);"
              "open(r'%s','w').write(str(p.pid))" % marca)        # o filho sai logo: neto orfao
    grupo = sessao.GrupoDeProcessos()
    filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                             creationflags=subprocess.CREATE_NO_WINDOW)
    grupo.prender(filho.pid)
    # o "agente" abre um processo que abre o neto e sai
    meio = subprocess.Popen([sys.executable, "-c", codigo], creationflags=subprocess.CREATE_NO_WINDOW)
    grupo.prender(meio.pid)
    meio.wait(30)
    neto = int(marca.read_text())

    def vivo(pid):
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return str(pid) in r.stdout
    assert vivo(neto)
    sessao.matar_arvore(filho.pid)          # o jeito antigo nao alcanca o orfao
    assert vivo(neto)
    grupo.matar()
    fim = time.time() + 10
    while time.time() < fim and vivo(neto):
        time.sleep(0.2)
    assert not vivo(neto), "o neto orfao sobreviveu ao Parar"


def test_corte_grande_so_com_motivo(tmp_path, monkeypatch):
    """Video com 9 gravacoes da mesma fala: a melhor e 11% do total. Sem motivo
    o montador recusa (protege de tempo errado); com `corte_grande`, segue."""
    import montar
    d, p = _projeto(tmp_path)
    t = trabalho.preparar(d, {**p, "video": {**p["video"], "duracao": 318.0}})
    ed = t / "scripts" / "edicao.json"
    ed.write_text(json.dumps({"manter": [[35.0, 71.0]], "legenda": None}), encoding="utf-8")
    with pytest.raises(montar.ErroMontar, match="corte_grande"):
        montar.montar(t, ed)
    monkeypatch.setattr(montar, "_render", lambda *a, **k: {"ok": True})
    ed.write_text(json.dumps({"manter": [[35.0, 71.0]], "legenda": None,
                              "corte_grande": "9 gravações da mesma fala; fica a 2ª"}), encoding="utf-8")
    assert montar.montar(t, ed) == {"ok": True}


def test_estimativa_usa_os_custos_medidos():
    from agente import custo
    pal = [{"text": "oi", "start": 0, "end": 35.0}]
    e = custo.estimar(pal, "edita no automático", tem_versao=False)
    assert e["tipo"] == "edicao" and e["minimo_usd"] <= 0.76 <= e["maximo_usd"]
    a = custo.estimar(pal, "sobe a legenda", tem_versao=True)
    # ajuste simples: Sonnet + sessao nova (conta em custo.AJUSTE_USD), < US$ 0,10 no meio da faixa
    assert a["tipo"] == "ajuste" and a["modelo"] == custo.MODELO_AJUSTE
    assert a["minimo_usd"] <= 0.09 <= a["maximo_usd"] and a["maximo_usd"] < 0.45
    c = custo.estimar(pal, "por que voce cortou o comeco?", tem_versao=True)
    assert c["tipo"] == "conversa" and c["modelo"] == custo.MODELO_PRINCIPAL
    assert c["minimo_usd"] <= 0.45 <= c["maximo_usd"]
    longo = custo.estimar([{"text": "x", "start": 0, "end": 1800.0}], "edita", tem_versao=False)
    assert longo["maximo_usd"] > e["maximo_usd"]
    assert custo.TETO_PADRAO_USD >= 1.5 * 0.76


# ================================================= custo: rota e contexto ===
@pytest.mark.parametrize("pedido, leve", [
    ("sobe a legenda", True),
    ("Desce um pouco a legenda", True),
    ("aumenta o card", True),
    ("diminui o tamanho da legenda", True),
    ("deixa a legenda amarela", True),
    ("volta para a versão anterior", True),
    ("volta pra v2", True),
    ("troca o estilo da legenda", True),
    ("coloca uma notícia sobre a reforma tributária", False),
    ("muda o fundo para um escritório", False),
    ("pesquisa uma imagem do STF", False),
    ("corta o trecho do começo", False),
    ("por que você deixou a legenda em cima?", False),
    ("ficou bom, mas acho que falta alguma coisa", False),
    ("edita esse vídeo no automático", False),
])
def test_rota_ajuste_simples_vai_para_o_sonnet(pedido, leve):
    from agente import custo
    r = custo.rotear(pedido, tem_versao=True)
    assert r["leve"] is leve, (pedido, r)
    assert r["modelo"] == (custo.MODELO_AJUSTE if leve else custo.MODELO_PRINCIPAL)


def test_rota_sem_versao_e_opus_e_modelo_da_tela_vale():
    from agente import custo
    r = custo.rotear("sobe a legenda", tem_versao=False)
    assert r == {"modelo": custo.MODELO_PRINCIPAL, "leve": False, "motivo": "primeira edicao"}
    r = custo.rotear("sobe a legenda", tem_versao=True, modelo="claude-opus-5-5")
    assert r["modelo"] == "claude-opus-5-5" and r["leve"]
    r = custo.rotear("muda o fundo", tem_versao=True, modelo="claude-haiku-5-5")
    assert r["modelo"] == "claude-haiku-5-5" and not r["leve"]


def _versao_com_notas(trab, nome, pedido, notas):
    v = trab / "versoes" / nome
    v.mkdir(parents=True)
    (v / "final.mp4").write_bytes(b"mp4")
    (v / "edicao.json").write_text(json.dumps({"versao": nome, "pedido": pedido, "notas": notas}),
                                   encoding="utf-8")


def test_resumo_da_sessao_nova_tem_versoes_notas_e_conversa(tmp_path):
    d, p = _projeto(tmp_path)
    trab = trabalho.preparar(d, p)
    _versao_com_notas(trab, "v1", "edita", "cortei 4 silencios; legenda juridico premium")
    _versao_com_notas(trab, "v2", "sobe a legenda", "legenda 8% mais alta")
    sessao.historico_add(d, {"papel": "eu", "texto": "sobe a legenda"})
    sessao.historico_add(d, {"papel": "ia", "texto": "Subi a legenda.\nFicou na v2."})
    sessao.historico_add(d, {"papel": "eu", "texto": "aumenta o card"})       # o pedido atual
    r = sessao.resumo_sessao_nova(trab, d, "v1")
    assert 'v1: pedido "edita"; notas: cortei 4 silencios' in r
    assert 'v2: pedido "sobe a legenda"; notas: legenda 8% mais alta' in r
    assert "versoes/v1/edicao.json" in r                       # a versao que esta na tela
    assert "voce: Subi a legenda. Ficou na v2." in r
    assert "aumenta o card" not in r                           # vem como pedido, nao repetido
    assert len(r) < 4000                                       # poucos mil tokens, nao 150 mil


async def _coletar(gerador):
    return [json.loads(x.split("data: ", 1)[1]) async for x in gerador]


def test_ajuste_simples_abre_sessao_nova_e_conta_o_custo_certo(tmp_path, monkeypatch):
    """Edicao (Opus, s-1, US$ 0,76) -> "sobe a legenda" (Sonnet, sessao NOVA
    s-2, US$ 0,09: o acumulado comeca do 0) -> pergunta (Opus retoma s-2, a
    ultima guardada, e conta so a diferenca 0,39 - 0,09)."""
    import shutil

    import locais
    d, p, ctx = _preparar_falso(tmp_path, monkeypatch)
    sids = iter(["s-1", "s-2", "s-2"])
    original = _ClienteFalso.receive_response

    async def resposta(self):
        sid = next(sids)
        async for m in original(self):
            m.session_id = sid
            yield m
    monkeypatch.setattr(_ClienteFalso, "receive_response", resposta)
    conv = locais.DADOS / "agente" / "projects" / "x"
    conv.mkdir(parents=True)
    for s in ("s-1", "s-2"):
        (conv / ("%s.jsonl" % s)).write_text("{}", encoding="utf-8")
    versoes = d / "_agente" / "trabalho" / "versoes"

    def rodada(pedido, total):
        _ClienteFalso.TOTAL = total
        if (versoes / "v1").exists():          # o falso sempre entrega a v1
            shutil.rmtree(versoes / "v1")
        evs = asyncio.run(_coletar(sessao.correr("p1", d, ctx, pedido)))
        return evs[-1]["uso"], _ClienteFalso.ULTIMO

    try:
        uso1, op1 = rodada("edita", 0.76)
        _versao_com_notas(d / "_agente" / "trabalho", "v0", "edita", "primeira")
        uso2, op2 = rodada("sobe a legenda", 0.09)
        texto2 = _ClienteFalso.ULTIMO_TEXTO
        uso3, op3 = rodada("por que voce deixou o card ali?", 0.39)
    finally:
        _ClienteFalso.TOTAL = 0.12
    assert op1.model == "claude-opus-5-5" and op1.resume is None
    assert op1.env.get("ENABLE_PROMPT_CACHING_1H") == "1"       # rodada que sera retomada
    assert uso1["custo_usd"] == 0.76
    assert op2.model == "claude-sonnet-5-5" and op2.resume is None   # sessao nova, nao a s-1
    assert "ENABLE_PROMPT_CACHING_1H" not in op2.env
    assert 'v0: pedido "edita"; notas: primeira' in texto2 and texto2.endswith("sobe a legenda")
    assert uso2["custo_usd"] == 0.09 and uso2["custo_acumulado_usd"] == 0.09
    assert uso2["modelo"] == "claude-sonnet-5-5" and uso2["contexto"] == "sessao nova (resumo)"
    assert op3.model == "claude-opus-5-5" and op3.resume == "s-2"     # retoma a ultima sessao
    assert abs(uso3["custo_usd"] - 0.30) < 1e-9 and uso3["contexto"] == "conversa retomada"
    linhas = [json.loads(x) for x in (locais.DADOS / "uso.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(x["modelo"], round(x["custo"], 2)) for x in linhas] == [
        ("agente/claude-opus-5-5", 0.76), ("agente/claude-sonnet-5-5", 0.09), ("agente/claude-opus-5-5", 0.3)]


def _par_origem_e_manual(tmp_path):
    """Projeto do agente com conversa e versao + o projeto do 'Ajustar a mao'."""
    d, p = _projeto(tmp_path)
    trab = trabalho.preparar(d, p)
    v = trab / "versoes" / "v1"
    v.mkdir(parents=True)
    (v / "final.mp4").write_bytes(b"mp4")
    (v / "edicao.json").write_text(json.dumps({"versao": "v1", "duracao_saida": 30.0, "pedido": "edita"}),
                                   encoding="utf-8")
    sessao.historico_add(d, {"papel": "eu", "texto": "edita no automatico"})
    sessao.historico_add(d, {"papel": "ia", "texto": "Pronto, versao 1."})
    m = tmp_path / "Projetos" / "p2"
    m.mkdir(parents=True)
    (m / "project.json").write_text(json.dumps({"id": "p2", "nome": "teste · v1 (à mão)",
                                                "video": {"arquivo": "x.mp4", "duracao": 30},
                                                "origem_agente": {"projeto": "p1", "versao": "v1"}}),
                                    encoding="utf-8")
    return d, m


def test_conversa_continua_no_projeto_do_ajustar_a_mao(tmp_path, monkeypatch):
    """Bug de 12/10/2026: depois do 'Ajustar a mao' o Editar com IA abria
    vazio, porque a conversa e por projeto e o manual e um projeto novo."""
    import app as backend
    from starlette.testclient import TestClient
    d, m = _par_origem_e_manual(tmp_path)
    monkeypatch.setattr(backend, "PROJETOS", tmp_path / "Projetos")
    c = TestClient(backend.app, raise_server_exceptions=False)
    r = c.get("/api/projetos/p2/agente").json()
    assert [x["texto"] for x in r["mensagens"]] == ["edita no automatico", "Pronto, versao 1."]
    assert [v["versao"] for v in r["versoes"]] == ["v1"]
    assert r["projeto_agente"] == "p1"
    assert c.get("/api/projetos/p2/agente/arquivo/versoes/v1/final.mp4").status_code == 200
    # e reabrir o app (nova leitura do disco) traz a mesma conversa
    assert c.get("/api/projetos/p1/agente").json()["mensagens"] == r["mensagens"]
    # "Nova conversa" no projeto manual limpa a conversa do agente, nao as versoes
    assert c.delete("/api/projetos/p2/agente").status_code == 200
    assert c.get("/api/projetos/p1/agente").json()["mensagens"] == []
    assert (d / "_agente" / "trabalho" / "versoes" / "v1" / "final.mp4").exists()


def test_voltar_depois_de_um_tempo_usa_o_resumo_e_nao_a_conversa_inteira(tmp_path, monkeypatch):
    """Conversa fria (>55 min, cache esfriou): sessao nova com o resumo curto.
    Conversa quente: retoma a mesma sessao."""
    import locais
    from datetime import datetime, timedelta
    d, p, ctx = _preparar_falso(tmp_path, monkeypatch)
    trab = trabalho.preparar(d, p)
    v = trab / "versoes" / "v1"
    v.mkdir(parents=True)
    (v / "final.mp4").write_bytes(b"mp4")
    (v / "edicao.json").write_text(json.dumps({"versao": "v1", "pedido": "edita", "notas": "card no peito"}),
                                   encoding="utf-8")
    conv = locais.DADOS / "agente" / "projects" / "x"
    conv.mkdir(parents=True)
    (conv / "s-1.jsonl").write_text("{}", encoding="utf-8")

    def rodada(minutos_atras):
        (d / "agente").mkdir(exist_ok=True)
        (d / "agente" / "sessao_trabalho.json").write_text(json.dumps(
            {"session_id": "s-1", "custo_acumulado_usd": 0.5,
             "em": (datetime.now() - timedelta(minutes=minutos_atras)).isoformat(timespec="seconds")}),
            encoding="utf-8")
        r = sessao.Rodada("p1", d, ctx, "por que voce colocou o card ai?", None, None)
        r.trab = trab
        r._rotear()
        return r
    fria = rodada(120)
    assert fria.sessao_retomada is None and fria.com_resumo
    assert "card no peito" in fria._prompt() and "por que voce colocou" in fria._prompt()
    quente = rodada(10)
    assert quente.sessao_retomada == "s-1" and not quente.com_resumo
    assert quente._prompt().startswith("por que voce colocou")
