"""O chat de edicao: a IA conversa e executa as ferramentas do editor.

COMO O LACO FUNCIONA

A API devolve, em streaming, texto e pedidos de ferramenta. Para cada pedido:

  ferramenta de BACKEND    executamos aqui mesmo e seguimos o laco;
  ferramenta de NAVEGADOR  o laco PARA. Mandamos o pedido para o frontend,
                           a resposta chega numa nova chamada, e o laco
                           retoma de onde estava.

Parar no meio e o que permite usar `cortes.js` -- a matematica de corte que a
timeline ja usa -- em vez de escrever um gemeo em Python que divergiria na
primeira correcao. O estado da conversa fica em disco, por projeto, entao
retomar e so continuar a lista de mensagens.

O HISTORICO E POR PROJETO, em projects/<id>/chat.json. Nao e so conveniencia:
a IA precisa do que ja foi feito para entender "desfaz isso" e "agora a outra
parte".

O QUE NUNCA SAI DAQUI: o arquivo de video. A API recebe transcricao, estado
da timeline e o instante onde o player esta parado. Nada de quadros, nada de
audio.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))

import cofre  # noqa: E402
import ferramentas  # noqa: E402
import ia  # noqa: E402

URL = "https://api.anthropic.com/v1/messages"
VERSAO = "2023-06-01"
MAX_MENSAGENS = 60     # o historico mais antigo e podado, nao apagado do disco


SISTEMA = """Você é o editor de vídeo do VOX Videos. Conversa em português do Brasil, direto e sem rodeio, e EXECUTA as edições chamando as ferramentas.

COMO AGIR
- Pedido vago: aja com a interpretação mais provável e diga o que fez. Não fique perguntando.
- Pedido destrutivo (apagar trechos grandes, refazer a edição inteira): pergunte antes.
- Encadeie ferramentas quando o pedido pedir. "Edita tudo" é uma sequência, não uma pergunta.
- Antes de decidir cortes ou posicionar ícones, leia a transcrição.
- Depois de editar, resuma em uma ou duas frases. Nada de lista longa.

O QUE ESTE EDITOR AINDA NÃO FAZ
Se pedirem uma destas, diga com franqueza que ainda não está disponível e
ofereça o que dá para fazer com o que existe. NUNCA diga que fez:
- iluminação / relight: exige placa NVIDIA, que esta máquina não tem;
- música de fundo: não há mixagem de trilha;
- kit da marca: o conceito não existe ainda;
- zoom em um trecho específico: o zoom de hoje vale para o vídeo inteiro;
- marcar manualmente uma palavra para destaque: o destaque é automático.

SOBRE A TELA
O vídeo é vertical (9:16). O rosto costuma ficar no meio e a legenda embaixo.
Ícone no meio tapa a pessoa; ícone embaixo tapa a legenda. Os cantos de cima
são seguros. y=0 é o topo.

Quando a pessoa disser "aqui" ou "nessa parte", use o instante em que o player
está parado, informado no contexto."""


# =========================================================== historico ======
def _arquivo(pasta: Path) -> Path:
    return pasta / "chat.json"


def sanear(msgs: list[dict], cortar_pendente: bool = True) -> list[dict]:
    """Tira do historico o que a API recusa, antes de ela recusar.

    POR QUE EXISTE: o modelo as vezes devolve um bloco de texto VAZIO. Nos
    gravavamos esse bloco no chat.json e o reenviavamos no pedido seguinte
    -- e a API responde

        400: messages: text content blocks must be non-empty

    Resultado medido em 09/10/2026: o chat funcionava UMA vez por projeto e
    depois ficava morto para sempre, porque o historico envenenado estava
    em disco. Dois projetos reais nesse estado, com o mesmo padrao no log:
    200, 200, 400.

    Sanear na LEITURA tambem conserta os projetos que ja estao quebrados,
    sem ninguem precisar apagar nada.

    Tira tambem `tool_result` orfao: um resultado cujo `tool_use` sumiu na
    poda do historico faz a API recusar do mesmo jeito.
    """
    limpas: list[dict] = []
    ids_abertos: set[str] = set()

    for m in msgs:
        papel = m.get("role")
        conteudo = m.get("content")

        if isinstance(conteudo, str):
            if conteudo.strip():
                limpas.append({"role": papel, "content": conteudo})
            continue

        if not isinstance(conteudo, list):
            continue

        blocos = []
        for b in conteudo:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "text":
                if (b.get("text") or "").strip():
                    blocos.append(b)
                continue
            if t == "tool_result":
                if b.get("tool_use_id") not in ids_abertos:
                    continue          # orfao: o pedido nao esta mais aqui
                ids_abertos.discard(b["tool_use_id"])
                # conteudo vazio tambem e recusado
                if not str(b.get("content") or "").strip():
                    b = {**b, "content": "(sem retorno)"}
                blocos.append(b)
                continue
            if t == "tool_use":
                ids_abertos.add(b.get("id"))
            blocos.append(b)

        if blocos:
            limpas.append({"role": papel, "content": blocos})

    # Um `tool_use` sem resposta no fim derruba o proximo pedido -- MAS so
    # quando ninguem vai responde-lo.
    #
    # CUIDADO, custou caro: a pausa para o navegador termina de proposito
    # com um `tool_use` em aberto. Quando o navegador devolve o resultado,
    # `conversar()` chama `historico()` e DEPOIS anexa o `tool_result`.
    # Cortando a cauda na leitura, o pedido sumia, o resultado que chegava
    # virava orfao e era descartado tambem -- o modelo recebia o pedido
    # original de novo, sem saber que ja tinha agido, e repetia a
    # ferramenta ate o limite. Medido: 12 e 20 repeticoes. As tres
    # ferramentas de navegador ficaram inutilizaveis assim.
    #
    # Por isso a leitura e a gravacao passam `cortar_pendente=False`: o
    # pedido em aberto e PARTE do estado, nao sujeira. Só o envio corta,
    # porque ali a conversa ja esta fechada.
    if cortar_pendente:
        while limpas:
            c = limpas[-1].get("content")
            if isinstance(c, list) and any(
                    b.get("type") == "tool_use" and b.get("id") in ids_abertos
                    for b in c):
                limpas.pop()
                continue
            break
    return limpas


def historico(pasta: Path) -> list[dict]:
    f = _arquivo(pasta)
    if not f.exists():
        return []
    try:
        bruto = json.loads(f.read_text(encoding="utf-8")).get("mensagens") or []
    except (ValueError, OSError):
        return []
    # cortar_pendente=False: um tool_use esperando o navegador e estado
    # valido, nao sujeira. Ver o comentario em sanear().
    return sanear(bruto, cortar_pendente=False)


def gravar_historico(pasta: Path, mensagens: list[dict]) -> None:
    # Sanear ANTES de gravar, para o disco nunca guardar o que a API recusa.
    #
    # Esta linha ja esteve escrita como `msgs = sanear(msgs)` -- nome errado
    # do parametro e resultado jogado fora. `msgs` nao existe aqui, entao
    # TODA chamada estourava UnboundLocalError e o gerador do SSE morria
    # calado: o navegador recebia metade do stream e nunca o `fim`. Nenhum
    # teste pegou porque nenhum chamava esta funcao. Agora ha um.
    mensagens = sanear(mensagens, cortar_pendente=False)
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        _arquivo(pasta).write_text(json.dumps(
            {"mensagens": mensagens,
             "em": datetime.now().isoformat(timespec="seconds")},
            ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def limpar(pasta: Path) -> None:
    try:
        _arquivo(pasta).unlink()
    except OSError:
        pass


# ============================================================= contexto =====
def _contexto(projeto: dict, palavras: list[dict], tempo: float) -> str:
    """O que a IA sabe sobre o estado atual, antes de cada resposta."""
    linhas = [
        "Vídeo: %.1fs, formato %s."
        % (float((projeto.get("video") or {}).get("duracao") or 0),
           projeto.get("formato") or "9:16"),
        "Player parado em %.1fs." % tempo,
        "Transcrição: %s." % ("%d palavras" % len(palavras) if palavras
                              else "AINDA NÃO FEITA"),
        "Legenda: estilo %s, %s."
        % ((projeto.get("legenda") or {}).get("estilo") or "nenhum",
           "ligada" if (projeto.get("legenda") or {}).get("ativa")
           else "desligada"),
        "Trechos na timeline: %d." % len(projeto.get("cortes") or []),
        "Elementos na tela: %d." % len(projeto.get("elementos") or []),
        "Fundo: %s." % ((projeto.get("fundo") or {}).get("modo") or "original"),
    ]
    return "\n".join(linhas)


# ================================================================ laco ======
def _sse(tipo: str, **dados) -> str:
    return "data: " + json.dumps({"tipo": tipo, **dados},
                                 ensure_ascii=False) + "\n\n"


def conversar(*, pasta: Path, projeto_fn, palavras_fn, tempo: float,
              texto: str | None, resultados: list[dict] | None, ctx: dict):
    """Gerador de eventos SSE. Cada `yield` e uma linha para o navegador.

    `texto` inicia um pedido novo; `resultados` retoma um laco que havia
    parado esperando o navegador.
    """
    chave = cofre.chave()
    if not chave:
        yield _sse("erro", texto="A IA ainda não foi configurada.",
                   acao="Abra Configuração (engrenagem) e cole sua chave.")
        return

    msgs = historico(pasta)

    if texto:
        msgs.append({"role": "user", "content": texto})
    elif resultados:
        # retomada: os resultados do navegador entram como tool_result
        msgs.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": r["id"],
             "content": str(r.get("conteudo") or ""),
             **({"is_error": True} if r.get("erro") else {})}
            for r in resultados]})
    else:
        yield _sse("erro", texto="Pedido vazio.", acao="")
        return

    acoes = 0
    gasto = {"entrada": 0, "saida": 0}

    import httpx

    while True:
        if acoes >= ferramentas.LIMITE_ACOES:
            msgs.append({"role": "assistant",
                         "content": "Parei: passei de %d ações num pedido só."
                                    % ferramentas.LIMITE_ACOES})
            yield _sse("aviso", texto="Parei por segurança: o pedido passou de "
                                      "%d ações." % ferramentas.LIMITE_ACOES)
            break

        projeto = projeto_fn()
        corpo = {
            "model": ia.MODELO_PADRAO,
            "max_tokens": 4000,
            "system": SISTEMA + "\n\nESTADO AGORA:\n"
                      + _contexto(projeto, palavras_fn(), tempo),
            "tools": ferramentas.para_api(),
            # sanear de novo aqui: o bloco vazio pode nascer NESTA
            # volta, antes de o historico ser gravado.
            "messages": sanear(msgs)[-MAX_MENSAGENS:],
            "stream": True,
        }

        blocos: list[dict] = []     # o que o modelo produziu nesta volta
        parcial = {}                # bloco em construcao
        motivo = None

        try:
            with httpx.stream("POST", URL, json=corpo, timeout=180.0,
                              headers={"x-api-key": chave,
                                       "anthropic-version": VERSAO,
                                       "content-type": "application/json"}) as r:
                if r.status_code != 200:
                    r.read()
                    e = ia._traduzir(r)
                    yield _sse("erro", texto=str(e), acao=e.acao)
                    return
                for linha in r.iter_lines():
                    if not linha.startswith("data:"):
                        continue
                    try:
                        ev = json.loads(linha[5:].strip())
                    except ValueError:
                        continue
                    t = ev.get("type")

                    if t == "content_block_start":
                        b = ev.get("content_block") or {}
                        parcial = {**b, "_json": ""}
                        if b.get("type") == "tool_use":
                            yield _sse("pensando", ferramenta=b.get("name"))

                    elif t == "content_block_delta":
                        d = ev.get("delta") or {}
                        if d.get("type") == "text_delta":
                            parcial["text"] = parcial.get("text", "") + d["text"]
                            yield _sse("texto", delta=d["text"])
                        elif d.get("type") == "input_json_delta":
                            parcial["_json"] += d.get("partial_json", "")

                    elif t == "content_block_stop":
                        if parcial.get("type") == "tool_use":
                            try:
                                parcial["input"] = json.loads(
                                    parcial.pop("_json") or "{}")
                            except ValueError:
                                parcial["input"] = {}
                        else:
                            parcial.pop("_json", None)
                        blocos.append(parcial)
                        parcial = {}

                    elif t == "message_delta":
                        motivo = (ev.get("delta") or {}).get("stop_reason")
                        u = ev.get("usage") or {}
                        gasto["saida"] += int(u.get("output_tokens") or 0)

                    elif t == "message_start":
                        u = ((ev.get("message") or {}).get("usage") or {})
                        gasto["entrada"] += int(u.get("input_tokens") or 0)

        except httpx.HTTPError as e:
            yield _sse("erro", texto="A conexão com a IA caiu.",
                       acao="Tente de novo. O que já foi editado está salvo.",
                       detalhe=type(e).__name__)
            gravar_historico(pasta, msgs)
            return

        msgs.append({"role": "assistant", "content": blocos})

        pedidos = [b for b in blocos if b.get("type") == "tool_use"]
        if motivo != "tool_use" or not pedidos:
            break

        # --- executa o que e do backend; para no primeiro do navegador ---
        respostas = []
        para_navegador = []
        for b in pedidos:
            nome, args = b.get("name"), b.get("input") or {}
            acoes += 1
            try:
                lugar = ferramentas.onde(nome)
            except ferramentas.ErroFerramenta as e:
                respostas.append({"type": "tool_result", "tool_use_id": b["id"],
                                  "content": str(e), "is_error": True})
                continue

            if lugar == "navegador":
                para_navegador.append({"id": b["id"], "ferramenta": nome,
                                       "args": args})
                yield _sse("navegador", id=b["id"], ferramenta=nome, args=args)
                continue

            try:
                resumo, patch = ferramentas.executar(nome, args, ctx)
                respostas.append({"type": "tool_result", "tool_use_id": b["id"],
                                  "content": resumo})
                yield _sse("acao", ferramenta=nome, args=args, resumo=resumo,
                           projeto=projeto_fn())
            except ferramentas.ErroFerramenta as e:
                # Erro de parametro volta PARA O MODELO corrigir. O editor
                # nao quebra e a pessoa nem precisa saber que houve tentativa.
                respostas.append({"type": "tool_result", "tool_use_id": b["id"],
                                  "content": "ERRO: %s" % e, "is_error": True})
            except ia.ErroIA as e:
                yield _sse("erro", texto=str(e), acao=e.acao)
                gravar_historico(pasta, msgs)
                return
            except Exception as e:  # nunca derruba o chat
                respostas.append({"type": "tool_result", "tool_use_id": b["id"],
                                  "content": "ERRO inesperado: %s" % e,
                                  "is_error": True})

        if para_navegador:
            # O laco PARA aqui. O que o backend ja resolveu vai junto, para o
            # frontend devolver tudo de uma vez na proxima chamada.
            gravar_historico(pasta, msgs)
            yield _sse("aguardando_navegador", pedidos=para_navegador,
                       ja_resolvidos=[{"id": r["tool_use_id"],
                                       "conteudo": r["content"],
                                       "erro": bool(r.get("is_error"))}
                                      for r in respostas])
            return

        msgs.append({"role": "user", "content": respostas})

    gravar_historico(pasta, msgs)
    yield _sse("fim", uso={"tokens_entrada": gasto["entrada"],
                           "tokens_saida": gasto["saida"], "acoes": acoes},
               projeto=projeto_fn())
