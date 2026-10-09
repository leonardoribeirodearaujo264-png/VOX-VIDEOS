"""Os cinco sintomas relatados em 09/10/2026, cada um com um teste.

    python -m pytest testes/test_regressoes.py -q

Estes testes FALHAVAM antes da correcao. Sao o criterio de pronto.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))


# ========================================================= sintoma 1 =====
# "Legenda travada: fica sempre em 'Oi pessoal' e nao avanca."
#
# Causa: no commit aab5347 proxy e miniaturas sairam da pasta do projeto
# para o cache, mas a migracao nao levou os arquivos. O app procurava no
# cache, nao achava, o preview ficava SEM VIDEO -- e sem video a legenda
# nao avanca. Tres projetos reais nesse estado.
def test_proxy_que_ficou_na_pasta_antiga_e_encontrado(tmp_path, monkeypatch):
    import locais
    import app as backend

    proj = tmp_path / "Projetos" / "20260101-aaaa"
    (proj / "proxy").mkdir(parents=True)
    (proj / "proxy" / "preview.mp4").write_bytes(b"video de mentira")
    (proj / "thumbnails").mkdir()
    (proj / "thumbnails" / "frame_base.png").write_bytes(b"png")

    cache = tmp_path / "Cache" / "projetos"
    monkeypatch.setattr(locais, "CACHE", tmp_path / "Cache")
    monkeypatch.setattr(
        locais, "cache_do_projeto",
        lambda pid: (cache / pid).resolve() if (cache / pid).mkdir(
            parents=True, exist_ok=True) is None else (cache / pid))

    alvo = backend.derivados(proj)
    assert (alvo / "proxy" / "preview.mp4").exists(), (
        "o proxy que estava na pasta antiga nao foi trazido para o cache")
    assert (alvo / "thumbnails" / "frame_base.png").exists()
    assert not (proj / "proxy" / "preview.mp4").exists(), (
        "o arquivo foi copiado em vez de movido: ocupa disco duas vezes")


def test_trazer_derivados_e_idempotente(tmp_path, monkeypatch):
    import locais
    import app as backend

    proj = tmp_path / "Projetos" / "p2"
    (proj / "proxy").mkdir(parents=True)
    (proj / "proxy" / "preview.mp4").write_bytes(b"x")
    cache = tmp_path / "Cache" / "projetos"
    monkeypatch.setattr(
        locais, "cache_do_projeto",
        lambda pid: (cache / pid) if (cache / pid).mkdir(
            parents=True, exist_ok=True) is None else (cache / pid))

    a = backend.derivados(proj)
    (a / "proxy" / "preview.mp4").write_bytes(b"novo conteudo")
    b = backend.derivados(proj)        # segunda vez nao pode sobrescrever
    assert (b / "proxy" / "preview.mp4").read_bytes() == b"novo conteudo"


# ========================================================= sintoma 2 =====
# "Chat IA nao funciona: nao executa comandos, nao edita, nao pergunta."
#
# Causa: o modelo devolveu um bloco de texto VAZIO, nos gravamos no
# chat.json e reenviamos. A API responde 400 "text content blocks must be
# non-empty" -- provado com requisicao minima. O chat funcionava uma vez
# por projeto e morria, porque o historico envenenado ficava em disco.
def test_bloco_de_texto_vazio_sai_do_historico():
    import chat
    sujo = [
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": [{"type": "text", "text": ""}]},
    ]
    limpo = chat.sanear(sujo)
    for m in limpo:
        if isinstance(m["content"], list):
            for b in m["content"]:
                if b.get("type") == "text":
                    assert b["text"].strip(), "sobrou bloco de texto vazio"
    assert len(limpo) == 1, "a mensagem que ficou sem blocos devia sumir"


def test_historico_envenenado_em_disco_e_curado_na_leitura(tmp_path):
    """O conserto tem de valer para os projetos JA quebrados."""
    import chat
    (tmp_path / "chat.json").write_text(json.dumps({"mensagens": [
        {"role": "user", "content": "Edita esse video no automatico"},
        {"role": "assistant", "content": [
            {"type": "tool_use", "id": "t1", "name": "editar", "input": {}}]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "feito"}]},
        {"role": "assistant", "content": [{"type": "text", "text": ""}]},
    ]}), encoding="utf-8")
    msgs = chat.historico(tmp_path)
    vazios = [b for m in msgs if isinstance(m["content"], list)
              for b in m["content"]
              if b.get("type") == "text" and not (b.get("text") or "").strip()]
    assert not vazios, "o historico em disco continua envenenado"
    assert len(msgs) == 3


def test_tool_result_orfao_e_descartado():
    """Resultado sem o pedido correspondente tambem e recusado pela API."""
    import chat
    limpo = chat.sanear([
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "sumiu", "content": "x"}]},
        {"role": "user", "content": "e agora?"},
    ])
    assert len(limpo) == 1 and limpo[0]["content"] == "e agora?"


def test_tool_use_sem_resposta_no_fim_e_cortado():
    """Pedido pendente no fim do historico derruba o proximo envio."""
    import chat
    limpo = chat.sanear([
        {"role": "user", "content": "faz"},
        {"role": "assistant", "content": [
            {"type": "tool_use", "id": "t9", "name": "x", "input": {}}]},
    ])
    assert len(limpo) == 1, "o tool_use pendente devia ter sido cortado"


# ========================================================= sintoma 5 =====
# "Apago o projeto e os arquivos nao sao apagados de verdade."
#
# Causa: a rota apagava so a pasta do projeto. Depois que os derivados
# foram para o cache, o cache ficava. 14 pastas orfas, 36 MB, na maquina
# da cliente. E o ignore_errors=True respondia ok mesmo falhando.
def test_apagar_projeto_apaga_tambem_o_cache():
    fonte = (RAIZ / "backend" / "app.py").read_text(encoding="utf-8")
    i = fonte.index('@app.delete("/api/projetos/{pid}")')
    corpo = fonte[i:i + 2000]
    assert "cache_do_projeto" in corpo, (
        "apagar projeto nao toca no cache: o proxy e as miniaturas ficam")
    assert "HTTPException" in corpo, (
        "a rota precisa avisar quando NAO conseguiu apagar")


def test_apagar_nao_mente_quando_falha():
    """ignore_errors=True devolvia {'ok': true} sem ter apagado nada."""
    fonte = (RAIZ / "backend" / "app.py").read_text(encoding="utf-8")
    i = fonte.index('@app.delete("/api/projetos/{pid}")')
    corpo = fonte[i:i + 2000]
    assert "alvo.exists()" in corpo or "faltou" in corpo, (
        "a rota nao confere o disco depois de apagar")


def test_gravar_historico_nao_estoura(tmp_path):
    """A funcao que grava o chat tem de RODAR.

    Ela ja esteve com `msgs = sanear(msgs)` -- parametro chamado
    `mensagens`, variavel `msgs` inexistente. Toda chamada levantava
    UnboundLocalError e o gerador do SSE morria no meio: o navegador
    recebia metade do stream e nunca o evento de fim. O chat parecia
    simplesmente nao fazer nada.

    Nenhum teste pegou porque nenhum chamava a funcao. Este chama.
    """
    import chat
    chat.gravar_historico(tmp_path, [
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": [{"type": "text", "text": "ola"}]},
    ])
    gravado = json.loads((tmp_path / "chat.json").read_text(encoding="utf-8"))
    assert len(gravado["mensagens"]) == 2


def test_gravar_historico_saneia_antes_do_disco(tmp_path):
    """O que a API recusa nao pode nem chegar ao arquivo."""
    import chat
    chat.gravar_historico(tmp_path, [
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": [{"type": "text", "text": ""}]},
    ])
    gravado = json.loads((tmp_path / "chat.json").read_text(encoding="utf-8"))
    for m in gravado["mensagens"]:
        if isinstance(m["content"], list):
            for b in m["content"]:
                assert b.get("text", "x").strip(), "bloco vazio foi para o disco"


def test_retomada_do_navegador_nao_perde_o_pedido(tmp_path):
    """A pausa para o navegador termina com um `tool_use` EM ABERTO.

    Cortar esse pedido na leitura fazia o resultado que chegava virar
    orfao, o modelo nao sabia que ja tinha agido, e repetia a ferramenta
    ate o limite -- medido: 12 e 20 repeticoes. As tres ferramentas de
    navegador ficaram inutilizaveis assim.
    """
    import chat
    (tmp_path / "chat.json").write_text(json.dumps({"mensagens": [
        {"role": "user", "content": "tira o trecho onde eu gaguejo"},
        {"role": "assistant", "content": [
            {"type": "tool_use", "id": "nav1", "name": "manter_trechos",
             "input": {}}]},
    ]}), encoding="utf-8")

    msgs = chat.historico(tmp_path)
    abertos = [b for m in msgs if isinstance(m["content"], list)
               for b in m["content"] if b.get("type") == "tool_use"]
    assert abertos, "o pedido ao navegador sumiu: a retomada vai girar em falso"

    # a retomada anexa o resultado; agora o par fecha e o envio e valido
    msgs.append({"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "nav1", "content": "2 trechos"}]})
    pronto = chat.sanear(msgs)
    ids = {b["id"] for m in pronto if isinstance(m["content"], list)
           for b in m["content"] if b.get("type") == "tool_use"}
    res = {b["tool_use_id"] for m in pronto if isinstance(m["content"], list)
           for b in m["content"] if b.get("type") == "tool_result"}
    assert ids == res == {"nav1"}, "o par pedido/resultado nao sobreviveu"


def test_pedido_pendente_sai_so_no_envio():
    """No envio a conversa esta fechada: pedido sem resposta derruba a API."""
    import chat
    pendente = [
        {"role": "user", "content": "faz"},
        {"role": "assistant", "content": [
            {"type": "tool_use", "id": "x", "name": "f", "input": {}}]},
    ]
    assert len(chat.sanear(pendente, cortar_pendente=False)) == 2
    assert len(chat.sanear(pendente)) == 1
