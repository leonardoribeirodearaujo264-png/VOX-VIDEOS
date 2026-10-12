"""O chat tem de ser VISIVEL e INTERROMPIVEL.

Cada teste aqui trava um comportamento que estava quebrado ou faltando em
09/10/2026:

  - `gravar_historico` estourava UnboundLocalError em toda chamada, e como ela
    e chamada em quatro pontos de `conversar` -- inclusive no fim do laco e na
    entrega das ferramentas do navegador -- o gerador do SSE morria calado. Era
    a causa de "mandei editar e nada aparece".
  - nao havia linha de status: o unico sinal era o nome cru da ferramenta.
  - a acao nao levava o PATCH, so o projeto inteiro, e o preview reiniciava.
  - nao havia como cancelar.

Nada aqui fala com a API de verdade: a resposta em streaming e fabricada.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import chat  # noqa: E402
import tarefas  # noqa: E402


# ======================================================== fabrica de SSE =====
def _quadros(*eventos: dict) -> list[str]:
    """Linhas como a API manda, no formato que `iter_lines` devolve."""
    return ["data: " + json.dumps(e, ensure_ascii=False) for e in eventos]


def _texto(t: str) -> list[dict]:
    return [
        {"type": "message_start", "message": {"usage": {"input_tokens": 10}}},
        {"type": "content_block_start", "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta",
         "delta": {"type": "text_delta", "text": t}},
        {"type": "content_block_stop"},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
         "usage": {"output_tokens": 5}},
    ]


def _pede(nome: str, args: dict, bid: str = "tu1") -> list[dict]:
    return [
        {"type": "message_start", "message": {"usage": {"input_tokens": 10}}},
        {"type": "content_block_start",
         "content_block": {"type": "tool_use", "id": bid, "name": nome}},
        {"type": "content_block_delta",
         "delta": {"type": "input_json_delta",
                   "partial_json": json.dumps(args)}},
        {"type": "content_block_stop"},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"},
         "usage": {"output_tokens": 5}},
    ]


class _Resposta:
    def __init__(self, linhas):
        self.status_code = 200
        self._linhas = linhas

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def iter_lines(self):
        yield from self._linhas

    def read(self):
        return b""


class _FalsoHttpx:
    """Devolve uma resposta por volta do laco, na ordem."""

    HTTPError = Exception

    def __init__(self, voltas):
        self.voltas = list(voltas)
        self.corpos = []

    def stream(self, _metodo, _url, *, json=None, **_kw):
        self.corpos.append(json)
        if not self.voltas:
            raise AssertionError("o laco pediu mais voltas do que o teste deu")
        return _Resposta(self.voltas.pop(0))


@pytest.fixture
def falso(monkeypatch):
    """`conversar` faz `import httpx` dentro da funcao, entao trocamos o
    modulo em sys.modules -- e nao um atributo de chat."""
    def montar(*voltas):
        h = _FalsoHttpx(voltas)
        monkeypatch.setitem(sys.modules, "httpx", h)
        monkeypatch.setattr(chat.cofre, "chave", lambda: "sk-teste")
        return h
    return montar


@pytest.fixture
def ctx(tmp_path):
    """Projeto de mentira com as cinco funcoes que `ferramentas` usa."""
    estado = {"projeto": {"id": "p1", "video": {"duracao": 30.0, "tem_audio": True},
                          "formato": "9:16", "cortes": [], "elementos": [],
                          "legenda": {"estilo": None, "ajustes": {}, "ativa": True},
                          "auto": {}, "fundo": {"modo": "original"},
                          "marca": {}, "cenas": [],
                          "proxy": {"largura": 540, "altura": 960}}}

    def aplicar(patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(estado["projeto"].get(k), dict):
                estado["projeto"][k].update(v)
            else:
                estado["projeto"][k] = v
        return estado["projeto"]

    return {
        "pasta": tmp_path,
        "ctx": {"projeto": lambda: estado["projeto"],
                "palavras": lambda: [{"text": "oi", "start": 0.0, "end": 0.4}],
                "aplicar": aplicar,
                "gravar_palavra": lambda i, t: None,
                "tarefa": lambda n, a: "tarefa %s comecou" % n},
    }


def _rodar(ctx, **extra):
    eventos = []
    for linha in chat.conversar(
            pasta=ctx["pasta"], projeto_fn=ctx["ctx"]["projeto"],
            palavras_fn=ctx["ctx"]["palavras"], tempo=0.0,
            texto=extra.pop("texto", "edita esse video no automatico"),
            resultados=extra.pop("resultados", None), ctx=ctx["ctx"], **extra):
        assert linha.startswith("data: ") and linha.endswith("\n\n")
        eventos.append(json.loads(linha[6:]))
    return eventos


def _tipos(eventos):
    return [e["tipo"] for e in eventos]


# ===================================================== o defeito original ====
def test_gravar_historico_grava_em_vez_de_estourar(tmp_path):
    """Era `msgs = sanear(msgs)` com `msgs` inexistente: UnboundLocalError em
    toda chamada, nos quatro pontos de `conversar`."""
    chat.gravar_historico(tmp_path, [{"role": "user", "content": "oi"}])
    assert chat.historico(tmp_path) == [{"role": "user", "content": "oi"}]


def test_gravar_historico_sai_saneado_do_disco(tmp_path):
    """O bloco vazio nasce NESTA rodada. Se chegar ao disco, o projeto fica
    envenenado e a API devolve 400 no pedido seguinte -- foi o que matou dois
    projetos reais. Sanear na gravacao fecha o ciclo."""
    chat.gravar_historico(tmp_path, [
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": [{"type": "text", "text": ""}]},
    ])
    cru = json.loads((tmp_path / "chat.json").read_text(encoding="utf-8"))
    assert cru["mensagens"] == [{"role": "user", "content": "oi"}]


def test_rodada_simples_chega_ao_fim(falso, ctx):
    """Sem o conserto acima, `fim` nunca era emitido: o gerador estourava na
    gravacao e o stream morria depois do ultimo `texto`."""
    falso(_quadros(*_texto("Pronto, cortei os silencios.")))
    eventos = _rodar(ctx)
    assert "fim" in _tipos(eventos)
    assert eventos[-1]["tipo"] == "fim"
    assert eventos[-1]["uso"]["tokens_entrada"] == 10


def test_ferramenta_do_navegador_entrega_os_pedidos(falso, ctx):
    """O `return` que entrega as ferramentas do navegador tambem passava pela
    gravacao. Era por isso que "edita no automatico" nunca cortava nada: os
    cortes moram em `cortes.js`, e o pedido nunca chegava la."""
    falso(_quadros(*_pede("manter_trechos", {"trechos": [[0, 5], [9, 20]]})))
    eventos = _rodar(ctx)
    aguarda = [e for e in eventos if e["tipo"] == "aguardando_navegador"]
    assert len(aguarda) == 1
    assert aguarda[0]["pedidos"][0]["ferramenta"] == "manter_trechos"
    assert aguarda[0]["pedidos"][0]["args"]["trechos"] == [[0, 5], [9, 20]]


# ============================================== o que a pessoa tem de VER ====
def test_a_rodada_comeca_anunciando_a_chave_e_uma_etapa(falso, ctx):
    """O botao Parar precisa existir ANTES da primeira ferramenta rodar: a
    janela em que nao se pode cancelar seria justamente a mais longa."""
    falso(_quadros(*_texto("ok")))
    eventos = _rodar(ctx, rodada="r-abc")
    assert eventos[0] == {"tipo": "rodada", "id": "r-abc"}
    assert eventos[1]["tipo"] == "etapa"


def test_cada_ferramenta_emite_etapa_com_rotulo_em_portugues(falso, ctx):
    falso(_quadros(*_pede("cortar_silencios", {"minimo_s": 0.8})),
          _quadros(*_texto("Cortei.")))
    etapas = [e for e in _rodar(ctx) if e["tipo"] == "etapa"]
    rotulos = [e["rotulo"] for e in etapas]
    assert "cortando silêncios" in rotulos
    # nome de funcao interna nao aparece em rotulo nenhum
    assert not any("_" in r for r in rotulos)


def test_etapa_numera_as_ferramentas_da_mesma_leva(falso, ctx):
    """Duas ferramentas na mesma vez do modelo viram "1/2" e "2/2" -- a
    contagem sai da leva, nao de palpite."""
    falso(_quadros(
        {"type": "message_start", "message": {"usage": {"input_tokens": 1}}},
        {"type": "content_block_start",
         "content_block": {"type": "tool_use", "id": "a", "name": "configurar_zoom"}},
        {"type": "content_block_delta",
         "delta": {"type": "input_json_delta",
                   "partial_json": '{"ligado": true}'}},
        {"type": "content_block_stop"},
        {"type": "content_block_start",
         "content_block": {"type": "tool_use", "id": "b", "name": "configurar_audio"}},
        {"type": "content_block_delta",
         "delta": {"type": "input_json_delta", "partial_json": '{"normalizar": true}'}},
        {"type": "content_block_stop"},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"},
         "usage": {"output_tokens": 2}},
    ), _quadros(*_texto("feito")))
    etapas = [e for e in _rodar(ctx) if e["tipo"] == "etapa" and e.get("n")]
    assert [(e["i"], e["n"]) for e in etapas] == [(1, 2), (2, 2)]


def test_acao_leva_o_patch_e_as_areas(falso, ctx):
    """O patch e o que deixa o preview tocando: a interface o funde no projeto
    que ja tem, entao `proxy` -- de onde sai o src do <video> -- nao e tocado.
    Mandar o projeto inteiro trocava o objeto e reiniciava o player."""
    # definir_formato, e nao cortar_silencios: desde o Agente A o
    # cortar_silencios MEDE o audio de verdade (um flag nao mudava um quadro
    # do render), e este projeto de mentira nao tem arquivo. O que se testa
    # aqui e o formato do evento, nao a ferramenta.
    falso(_quadros(*_pede("definir_formato", {"formato": "1:1"})),
          _quadros(*_texto("feito")))
    acoes = [e for e in _rodar(ctx) if e["tipo"] == "acao"]
    assert len(acoes) == 1
    assert acoes[0]["patch"] == {"formato": "1:1"}
    assert acoes[0]["areas"] == ["formato"]
    assert acoes[0]["rotulo"] == "mudando o formato"
    # o projeto inteiro continua indo como rede de seguranca
    assert acoes[0]["projeto"]["id"] == "p1"


def test_rotulo_conta_o_que_os_argumentos_dizem():
    assert chat.rotulo_de("manter_trechos", {"trechos": [[0, 1], [2, 3]]}) \
        == "aplicando 2 cortes na timeline"
    assert chat.rotulo_de("manter_trechos", {"trechos": [[0, 1]]}) \
        == "aplicando 1 corte na timeline"
    assert chat.rotulo_de("adicionar_elemento", {"icone": "seta"}) \
        == "colocando seta na tela"
    # sem argumentos uteis, cai no rotulo base -- nunca no nome cru
    assert chat.rotulo_de("ler_transcricao") == "analisando o áudio"


def test_areas_do_patch_mapeia_campo_para_lugar_da_tela():
    assert chat.areas_do_patch({"cortes": [], "legenda": {}}) \
        == ["timeline", "legenda"]
    # campo que a tela nao desenha nao inventa area
    assert chat.areas_do_patch({"atualizado_em": "x"}) == []
    assert chat.areas_do_patch(None) == []


# ========================================================= cancelamento ======
def test_cancelar_antes_de_comecar_nao_gasta_chamada(falso, ctx):
    """A pessoa desiste enquanto o POST ia pela rede. Nao ha por que pagar uma
    chamada de API para descobrir isso."""
    h = falso()   # nenhuma volta: se o laco chamar a API, estoura
    tarefas.pedir_cancelamento("r-1")
    try:
        eventos = _rodar(ctx, rodada="r-1")
    finally:
        tarefas.esquecer_cancelamento("r-1")
    assert _tipos(eventos) == ["rodada", "etapa", "cancelado"]
    assert h.corpos == []


def test_cancelar_no_meio_da_leva_para_antes_da_proxima_ferramenta(falso, ctx):
    """Tres ferramentas pedidas; o cancelamento chega durante a primeira. A
    segunda e a terceira NAO rodam."""
    quadros = [{"type": "message_start", "message": {"usage": {"input_tokens": 1}}}]
    for i, nome in enumerate(("cortar_silencios", "configurar_zoom",
                              "configurar_audio")):
        quadros += [
            {"type": "content_block_start",
             "content_block": {"type": "tool_use", "id": "t%d" % i, "name": nome}},
            {"type": "content_block_delta",
             "delta": {"type": "input_json_delta", "partial_json": "{}"}},
            {"type": "content_block_stop"},
        ]
    quadros.append({"type": "message_delta",
                    "delta": {"stop_reason": "tool_use"},
                    "usage": {"output_tokens": 2}})
    falso(_quadros(*quadros))

    chamadas = []
    executar = chat.ferramentas.executar

    def espiar(nome, args, c):
        chamadas.append(nome)
        if nome == "cortar_silencios":
            tarefas.pedir_cancelamento("r-2")   # chega durante a primeira
        return executar(nome, args, c)

    chat.ferramentas.executar = espiar
    try:
        eventos = _rodar(ctx, rodada="r-2")
    finally:
        chat.ferramentas.executar = executar
        tarefas.esquecer_cancelamento("r-2")

    assert chamadas == ["cortar_silencios"]
    assert eventos[-1]["tipo"] == "cancelado"
    assert eventos[-1]["acoes"] == 1


def test_cancelar_fecha_todo_tool_use_em_aberto(falso, ctx):
    """A API exige um `tool_result` para CADA `tool_use`. Parar no meio da leva
    deixaria pedidos em aberto e o proximo pedido da pessoa levaria 400 -- a
    mesma familia de defeito que `sanear` existe para evitar."""
    quadros = [{"type": "message_start", "message": {"usage": {"input_tokens": 1}}}]
    for i, nome in enumerate(("cortar_silencios", "configurar_zoom")):
        quadros += [
            {"type": "content_block_start",
             "content_block": {"type": "tool_use", "id": "t%d" % i, "name": nome}},
            {"type": "content_block_delta",
             "delta": {"type": "input_json_delta", "partial_json": "{}"}},
            {"type": "content_block_stop"},
        ]
    quadros.append({"type": "message_delta", "delta": {"stop_reason": "tool_use"},
                    "usage": {"output_tokens": 2}})
    falso(_quadros(*quadros))

    executar = chat.ferramentas.executar

    def espiar(nome, args, c):
        tarefas.pedir_cancelamento("r-3")
        return executar(nome, args, c)

    chat.ferramentas.executar = espiar
    try:
        _rodar(ctx, rodada="r-3")
    finally:
        chat.ferramentas.executar = executar
        tarefas.esquecer_cancelamento("r-3")

    msgs = chat.historico(ctx["pasta"])
    pedidos, respostas = set(), set()
    for m in msgs:
        for b in m["content"] if isinstance(m["content"], list) else []:
            if b.get("type") == "tool_use":
                pedidos.add(b["id"])
            elif b.get("type") == "tool_result":
                respostas.add(b["tool_use_id"])
    assert pedidos and pedidos == respostas, "sobrou tool_use sem resultado"


def test_cancelar_durante_a_escrita_para_o_texto(falso, ctx):
    """Parar enquanto o modelo escreve tem de surtir efeito na hora. Antes, o
    unico ponto de parada seria depois do texto inteiro -- e e exatamente
    durante uma resposta longa que a pessoa clica."""
    tarefas.pedir_cancelamento("r-4")
    falso(_quadros(*_texto("um texto bem comprido " * 50)))
    try:
        eventos = _rodar(ctx, rodada="r-4")
    finally:
        tarefas.esquecer_cancelamento("r-4")
    assert eventos[-1]["tipo"] == "cancelado"
    assert "fim" not in _tipos(eventos)


def test_historico_fica_valido_depois_de_cancelar_durante_a_escrita(
        falso, ctx, monkeypatch):
    """A vez do modelo ficou pela metade. Guardar os blocos truncados pediria
    `tool_result` para pedido que nunca existiu; guardamos o texto escrito mais
    a nota do cancelamento, para a IA saber na proxima vez que foi
    interrompida -- e nao que concluiu."""
    falso(_quadros(*_texto("comecando a escrever uma resposta longa")))

    # O cancelamento chega DEPOIS do laco entrar no stream: a primeira
    # checagem (no topo da volta) passa, a seguinte -- ja dentro de
    # `iter_lines` -- pega.
    chamadas = {"n": 0}

    def cancelado(chave):
        chamadas["n"] += 1
        return chave == "r-5" and chamadas["n"] > 2

    monkeypatch.setattr(tarefas, "cancelado", cancelado)
    eventos = _rodar(ctx, rodada="r-5")

    assert eventos[-1]["tipo"] == "cancelado"
    assert "fim" not in _tipos(eventos)

    msgs = chat.historico(ctx["pasta"])
    assert msgs, "o historico nao pode sair vazio de um cancelamento"
    assert msgs[-1]["role"] == "assistant"
    assert "interrompido" in msgs[-1]["content"]
    # e nada de tool_use pendurado na cauda
    for m in msgs:
        if isinstance(m["content"], list):
            assert not any(b.get("type") == "tool_use" for b in m["content"])


def test_sem_rodada_nada_cancela(falso, ctx):
    """Chave vazia nunca cancela: senao uma rodada sem id nasceria cancelada
    toda vez que alguem tivesse clicado em Parar em qualquer outra."""
    tarefas.pedir_cancelamento("r-6")
    falso(_quadros(*_texto("ok")))
    try:
        eventos = _rodar(ctx, rodada=None)
    finally:
        tarefas.esquecer_cancelamento("r-6")
    assert eventos[-1]["tipo"] == "fim"


# ============================================== registro de cancelamento =====
def test_registro_de_cancelamento():
    assert tarefas.pedir_cancelamento("x1") is True
    assert tarefas.cancelado("x1") is True
    tarefas.esquecer_cancelamento("x1")
    assert tarefas.cancelado("x1") is False
    # chave vazia nao marca nada e nunca da cancelado
    assert tarefas.pedir_cancelamento("") is False
    assert tarefas.cancelado("") is False
    assert tarefas.cancelado(None) is False


def test_cancelamento_antigo_e_esquecido(monkeypatch):
    """Sem validade, a marca ficaria para sempre e a rodada seguinte que
    reusasse a chave nasceria cancelada."""
    tarefas.pedir_cancelamento("x2")
    agora = tarefas.time.time() + tarefas._VALIDADE_S + 1
    monkeypatch.setattr(tarefas.time, "time", lambda: agora)
    tarefas.pedir_cancelamento("x3")     # qualquer escrita poda as antigas
    assert tarefas.cancelado("x2") is False
    tarefas.esquecer_cancelamento("x3")


# ============================================== bloco de raciocinio =========
def _pensa(texto: str, assinatura: str = "sig-abc") -> list[dict]:
    return [
        {"type": "content_block_start",
         "content_block": {"type": "thinking", "thinking": ""}},
        {"type": "content_block_delta",
         "delta": {"type": "thinking_delta", "thinking": texto}},
        {"type": "content_block_delta",
         "delta": {"type": "signature_delta", "signature": assinatura}},
        {"type": "content_block_stop"},
    ]


def test_o_raciocinio_do_modelo_e_guardado_inteiro(falso, ctx):
    """Medido em 09/10/2026 contra a API de verdade: o modelo manda `thinking`
    em deltas proprios. Sem junta-los o bloco ia ao disco vazio e o pedido
    SEGUINTE levava 400 "each thinking block must contain thinking" -- o chat
    vivia uma vez por projeto, igualzinho ao bug do bloco de texto vazio."""
    falso(_quadros(
        {"type": "message_start", "message": {"usage": {"input_tokens": 1}}},
        *_pensa("preciso cortar os silencios primeiro"),
        {"type": "content_block_start", "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta",
         "delta": {"type": "text_delta", "text": "Pronto."}},
        {"type": "content_block_stop"},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
         "usage": {"output_tokens": 3}},
    ))
    _rodar(ctx)
    msgs = chat.historico(ctx["pasta"])
    pensamentos = [b for m in msgs if isinstance(m["content"], list)
                   for b in m["content"] if b.get("type") == "thinking"]
    assert len(pensamentos) == 1
    assert pensamentos[0]["thinking"] == "preciso cortar os silencios primeiro"
    assert pensamentos[0]["signature"] == "sig-abc"


def test_segundo_pedido_nao_reenvia_raciocinio_vazio(falso, ctx):
    """O chat.json de um projeto ja envenenado tem `thinking: ""`. Sanear na
    leitura conserta sem ninguem apagar nada -- e sem isto o projeto da
    cliente fica morto para sempre."""
    chat.gravar_historico(ctx["pasta"], [
        {"role": "user", "content": "primeiro pedido"},
        {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "", "signature": ""},
            {"type": "text", "text": "fiz"}]},
    ])
    h = falso(_quadros(*_texto("ok")))
    _rodar(ctx)
    for m in h.corpos[0]["messages"]:
        for b in m["content"] if isinstance(m["content"], list) else []:
            if b.get("type") == "thinking":
                assert (b.get("thinking") or "").strip(), \
                    "bloco de raciocinio vazio foi enviado de novo"
                assert b.get("signature")


def test_raciocinio_sem_assinatura_tambem_sai(falso, ctx):
    """A API precisa da assinatura para verificar que o raciocinio e dela.
    Conteudo sem assinatura e recusado igual."""
    limpas = chat.sanear([
        {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "pensei bastante"},
            {"type": "text", "text": "pronto"}]},
    ])
    blocos = limpas[0]["content"]
    assert [b["type"] for b in blocos] == ["text"]


# ===================================== o saneamento continua no lugar ========
def test_sanear_continua_valendo_na_montagem_do_pedido(falso, ctx):
    """O corpo enviado a API nao pode levar bloco de texto vazio, venha ele do
    disco ou desta rodada. Este e o conserto de 72db6fb e nao pode voltar."""
    chat.gravar_historico(ctx["pasta"], [
        {"role": "user", "content": "primeiro pedido"},
        {"role": "assistant", "content": [
            {"type": "text", "text": ""},
            {"type": "text", "text": "isso ficou"}]},
    ])
    h = falso(_quadros(*_texto("ok")))
    _rodar(ctx)
    enviado = h.corpos[0]["messages"]
    for m in enviado:
        if isinstance(m["content"], list):
            for b in m["content"]:
                if b.get("type") == "text":
                    assert b["text"].strip(), "bloco de texto vazio foi enviado"


def test_acao_leva_a_tarefa_que_a_ferramenta_disparou(falso, ctx):
    """A tela so consegue acompanhar na barra se o evento disser qual tarefa
    comecou (Fazer tudo num video sem transcricao, export)."""
    def tarefa(nome, args):
        ctx["ctx"]["tarefa_iniciada"] = "t-123"
        return "tarefa %s comecou" % nome
    ctx["ctx"]["tarefa"] = tarefa
    ctx["ctx"]["palavras"] = lambda: []
    falso(_quadros(*_pede("editar_automaticamente", {})),
          _quadros(*_texto("rodando")))
    acoes = [e for e in _rodar(ctx) if e["tipo"] == "acao"]
    assert len(acoes) == 1
    assert acoes[0]["tarefa"] == "t-123"
    assert "tarefa_iniciada" not in ctx["ctx"], "a marca tem de ser consumida"


# ======================================= etapa 4: a conexao cai DEPOIS das acoes
class _HttpxQueCai(_FalsoHttpx):
    """Primeira volta normal (o modelo pede uma ferramenta); a segunda volta
    estoura como uma queda de rede no meio do stream."""
    class HTTPError(Exception):
        pass

    def stream(self, _metodo, _url, *, json=None, **_kw):
        if len(self.corpos) >= 1:
            self.corpos.append(json)
            raise self.HTTPError("rede caiu")
        return super().stream(_metodo, _url, json=json, **_kw)


def test_queda_depois_das_ferramentas_lista_o_que_ja_foi_aplicado(monkeypatch, ctx):
    """Problema real (comando 1 do chat Rapido): a conexao caiu depois de as
    ferramentas rodarem e a pessoa, sem saber o que valeu, repetiria o pedido
    e aplicaria duas vezes. O evento de erro traz `feitas` (rotulos das acoes
    ja aplicadas) e o projeto final para a tela se alinhar."""
    h = _HttpxQueCai([_quadros(*_pede("definir_formato", {"formato": "1:1"}))])
    monkeypatch.setitem(sys.modules, "httpx", h)
    monkeypatch.setattr(chat.cofre, "chave", lambda: "sk-teste")
    eventos = _rodar(ctx)
    assert "acao" in _tipos(eventos)
    erro = next(e for e in eventos if e["tipo"] == "erro")
    assert erro["texto"].startswith("A conexão com a IA caiu")
    assert erro["feitas"] == ["mudando o formato"]
    assert erro["acoes"] == 1
    assert erro["projeto"]["formato"] == "1:1"
