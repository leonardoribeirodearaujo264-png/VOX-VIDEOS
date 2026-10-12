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
import tarefas  # noqa: E402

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

    E tira `thinking` VAZIO, pela mesma razao e com o mesmo efeito medido em
    09/10/2026: o modelo manda o raciocinio em deltas proprios, nos nao os
    juntavamos, e o bloco ia para o disco com `thinking: ""`. O pedido
    seguinte levava

        400: each thinking block must contain thinking

    -- de novo o chat vivo UMA vez por projeto. O conserto de verdade e juntar
    os deltas (ver `conversar`); isto aqui conserta os chat.json que ja estao
    envenenados, sem ninguem precisar apagar nada.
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
            if t == "thinking":
                # sem conteudo OU sem assinatura a API recusa: ela precisa
                # poder verificar que o raciocinio e mesmo dela
                if (b.get("thinking") or "").strip() and b.get("signature"):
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
    """Grava o historico JA SANEADO.

    O saneamento na gravacao nao e redundante com o da leitura: o bloco de
    texto vazio nasce NESTA rodada, e se ele chegasse ao disco o projeto
    ficaria envenenado ate alguem reler. Sanear nos dois lados custa nada e
    fecha o ciclo.

    CUIDADO: esta funcao era `msgs = sanear(msgs)` -- `msgs` nao existia aqui,
    entao TODA chamada estourava UnboundLocalError. E ela e chamada em quatro
    pontos de `conversar`, inclusive no `return` que entrega as ferramentas do
    navegador e no fim normal do laco. O efeito era o gerador do SSE morrer
    calado: o navegador recebia metade do stream, nunca o evento `fim` nem o
    `aguardando_navegador`, e nenhum corte chegava a timeline. Nada na tela
    dizia que algo havia falhado.

    cortar_pendente=False: a pausa para o navegador termina de proposito com
    um `tool_use` em aberto. Cortar esse pedido aqui faria o resultado que
    chega depois virar orfao e o modelo repetir a ferramenta ate o limite.
    """
    msgs = sanear(mensagens, cortar_pendente=False)
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        _arquivo(pasta).write_text(json.dumps(
            {"mensagens": msgs,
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


# ============================================================== rotulos =====
# O nome da ferramenta e para o modelo, nao para quem edita video. Sem esta
# traducao a linha de status dizia "aplicar_estilo_legenda" -- o nome de uma
# funcao interna numa tela de produto. A pessoa tem de LER o que esta
# acontecendo, nao decifrar.
ROTULOS = {
    "ler_transcricao": "analisando o áudio",
    "ler_timeline": "conferindo a timeline",
    "listar_estilos": "escolhendo o estilo de legenda",
    "listar_elementos": "procurando elementos gráficos",
    "aplicar_estilo_legenda": "trocando o estilo da legenda",
    "trecho_preto_e_branco": "deixando um trecho em preto e branco",
    "listar_camadas": "conferindo o que esta na tela",
    "trilha_rosto": "conferindo onde esta o rosto",
    "ajustar_camada": "ajustando uma camada",
    "apagar_camada": "tirando uma camada da tela",
    "duplicar_camada": "duplicando uma camada",
    "limpar_camadas": "limpando a tela",
    "conferir_quadro": "olhando o quadro para conferir",
    "listar_modelos": "vendo os modelos",
    "aplicar_modelo": "aplicando o modelo",
    "salvar_modelo": "salvando o modelo",
    "apagar_modelo": "apagando o modelo",
    "editar_texto_legenda": "corrigindo a legenda",
    "adicionar_elemento": "colocando elemento na tela",
    "remover_elemento": "tirando elemento da tela",
    "definir_formato": "mudando o formato",
    "trocar_fundo": "trocando o fundo",
    "trocar_cenario": "trocando o cenário atrás da pessoa",
    "aplicar_marca_dagua": "pondo a marca d'água",
    "configurar_audio": "ajustando o áudio",
    "adicionar_motion": "renderizando o motion graphics",
    "remover_motion": "removendo um motion graphics",
    "configurar_zoom": "ajustando o zoom",
    "cortar_silencios": "cortando silêncios",
    "manter_trechos": "aplicando os cortes na timeline",
    "dividir_em": "dividindo a timeline",
    "excluir_trecho": "removendo um trecho",
    "editar_automaticamente": "planejando a edição inteira",
    "gerar_tres_versoes": "montando as três versões",
    "escolher_versao": "aplicando a versão escolhida",
    "exportar": "começando a exportação",
}


def rotulo_de(nome: str, args: dict | None = None) -> str:
    """Frase em portugues para a linha de status, com a conta quando existe.

    A conta sai dos ARGUMENTOS, nao de um palpite: `manter_trechos` com 12
    pares vira "aplicando 12 cortes na timeline". E a unica contagem honesta
    disponivel daqui -- o progresso DENTRO de uma ferramenta (silencio 3 de
    12) teria de vir de `ferramentas.py`, que nao e deste agente.
    """
    base = ROTULOS.get(nome) or (nome or "").replace("_", " ")
    a = args or {}
    if nome == "manter_trechos":
        n = len(a.get("trechos") or [])
        if n:
            return "aplicando %d corte%s na timeline" % (n, "" if n == 1 else "s")
    if nome == "dividir_em":
        try:
            return "dividindo a timeline em %.1fs" % float(a.get("tempo"))
        except (TypeError, ValueError):
            pass
    if nome == "adicionar_elemento" and a.get("icone"):
        return "colocando %s na tela" % a["icone"]
    if nome == "aplicar_estilo_legenda" and a.get("estilo"):
        return "aplicando a legenda %s" % a["estilo"]
    return base


# Que parte da TELA cada campo do projeto muda. O frontend usa isto para
# destacar o lugar certo: mexer em `cortes` tem de acender a timeline, mexer
# em `legenda` tem de acender a trilha de legenda. Sem o mapa, o painel teria
# de adivinhar pelo nome da ferramenta -- e `editar_automaticamente` mexe em
# tudo de uma vez.
AREAS = {
    "cortes": "timeline",
    "elementos": "elementos",
    "cenas": "elementos",
    "motion": "elementos",
    "legenda": "legenda",
    "marca": "marca",
    "auto": "audio",
    "fundo": "fundo",
    "divisoes": "elementos",
    "formato": "formato",
    "elementos3d": "elementos",
    "tema": "marca",
    "modelo": "legenda",
}


def areas_do_patch(patch: dict | None) -> list[str]:
    """Areas tocadas, sem repetir e em ordem estavel."""
    fora: list[str] = []
    for campo in (patch or {}):
        a = AREAS.get(campo)
        if a and a not in fora:
            fora.append(a)
    return fora


def conteudo_resultado(resumo: str, imagem: str | None):
    """O resultado de uma ferramenta para o modelo: texto e, quando a
    ferramenta anexou um PNG (conferir_quadro), a imagem junto -- e assim
    que o chat Rapido 'olha' o quadro. Sem imagem, so a string."""
    if not imagem:
        return resumo
    try:
        import base64
        dados = Path(imagem).read_bytes()
        if len(dados) > 4_000_000:
            return resumo + "\n(imagem grande demais para anexar)"
        tipo = "image/jpeg" if Path(imagem).suffix.lower() in (".jpg", ".jpeg") else "image/png"
        return [{"type": "text", "text": resumo},
                {"type": "image", "source": {"type": "base64", "media_type": tipo,
                                             "data": base64.b64encode(dados).decode()}}]
    except OSError:
        return resumo


# ================================================================ laco ======
def _sse(tipo: str, **dados) -> str:
    return "data: " + json.dumps({"tipo": tipo, **dados},
                                 ensure_ascii=False) + "\n\n"


def _cancelar_pendentes(blocos: list[dict], respondidos: set[str]) -> list[dict]:
    """Fecha com `tool_result` todo `tool_use` que ficou sem resposta.

    A API exige que CADA `tool_use` tenha o seu `tool_result` na vez seguinte.
    Parar no meio de uma leva de ferramentas deixa pedidos em aberto, e sem
    isto o proximo pedido da pessoa levaria 400 -- a mesma familia de defeito
    que `sanear` existe para evitar. Aqui fechamos na hora, com a razao
    escrita, em vez de deixar `sanear` cortar a cauda e a IA perder o que fez.
    """
    faltam = [b for b in blocos
              if b.get("type") == "tool_use" and b.get("id") not in respondidos]
    return [{"type": "tool_result", "tool_use_id": b["id"],
             "content": "cancelado: a pessoa interrompeu a edição."}
            for b in faltam]


def conversar(*, pasta: Path, projeto_fn, palavras_fn, tempo: float,
              texto: str | None, resultados: list[dict] | None, ctx: dict,
              rodada: str | None = None):
    """Gerador de eventos SSE. Cada `yield` e uma linha para o navegador.

    `texto` inicia um pedido novo; `resultados` retoma um laco que havia
    parado esperando o navegador.

    `rodada` e a chave de cancelamento, criada pelo NAVEGADOR e repetida em
    todas as chamadas do mesmo pedido -- inclusive nas retomadas depois de uma
    ferramenta do navegador. Tem de ser do navegador porque uma rodada vira
    varias requisicoes HTTP, e quem clica em Parar precisa de uma chave unica
    que valha para todas elas.

    EVENTOS (o painel de chat depende desta lista):
      rodada                a chave em uso, antes de qualquer trabalho
      etapa                 linha de status: o que esta acontecendo agora
      pensando              o modelo comecou a pedir uma ferramenta
      texto                 pedaco da resposta escrita
      acao                  ferramenta executada: patch, areas e projeto
      navegador             ferramenta que so o navegador sabe executar
      aguardando_navegador  o laco parou; o navegador executa e devolve
      aviso / erro          o de sempre
      cancelado             parou por pedido da pessoa
      fim                   acabou, com o gasto e o projeto final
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
    feitas: list[str] = []      # rotulos das acoes JA aplicadas nesta rodada
    gasto = {"entrada": 0, "saida": 0}

    # Primeiro evento do stream. Vai antes de qualquer trabalho de proposito:
    # o botao Parar tem de existir na tela ANTES da primeira ferramenta rodar,
    # senao a janela em que nao da para cancelar e justamente a mais longa.
    yield _sse("rodada", id=rodada or "")
    # As ferramentas empilham o estado por rodada, para o desfazer voltar o
    # pedido inteiro e nao so a ultima ferramenta dele.
    ctx["rodada"] = rodada or None
    yield _sse("etapa", rotulo="pensando no pedido", feito=0)

    # Pedido ja cancelado antes de comecar: a pessoa desistiu enquanto o POST
    # ia pela rede. Nao gastamos uma chamada de API para descobrir isso.
    if tarefas.cancelado(rodada):
        gravar_historico(pasta, msgs)
        yield _sse("cancelado", acoes=0, projeto=projeto_fn())
        return

    import httpx

    while True:
        if tarefas.cancelado(rodada):
            # Entre voltas o historico ja esta coerente: a ultima mensagem e
            # do usuario (texto ou resultados). Grava e sai.
            gravar_historico(pasta, msgs)
            yield _sse("cancelado", acoes=acoes, projeto=projeto_fn())
            return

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
        interrompido = False        # cancelado NO MEIO do stream do modelo

        try:
            with httpx.stream("POST", URL, json=corpo, timeout=180.0,
                              headers={"x-api-key": chave,
                                       "anthropic-version": VERSAO,
                                       "content-type": "application/json"}) as r:
                if r.status_code != 200:
                    r.read()
                    e = ia._traduzir(r)
                    yield _sse("erro", texto=str(e), acao=e.acao, feitas=list(feitas), acoes=acoes,
                               projeto=projeto_fn())
                    return
                for linha in r.iter_lines():
                    # Cancelar enquanto o modelo ESCREVE tambem para na hora.
                    # Sem esta checagem, Parar durante uma resposta longa
                    # ficava sem efeito visivel ate o texto acabar -- e e
                    # justamente ai que a pessoa clica.
                    if tarefas.cancelado(rodada):
                        interrompido = True
                        break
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
                            yield _sse("pensando", ferramenta=b.get("name"),
                                       rotulo=rotulo_de(b.get("name")))

                    elif t == "content_block_delta":
                        d = ev.get("delta") or {}
                        if d.get("type") == "text_delta":
                            parcial["text"] = parcial.get("text", "") + d["text"]
                            yield _sse("texto", delta=d["text"])
                        elif d.get("type") == "input_json_delta":
                            parcial["_json"] += d.get("partial_json", "")
                        # O raciocinio do modelo chega em deltas proprios. Sem
                        # junta-los, o bloco ia para o historico com
                        # `thinking` vazio e o pedido SEGUINTE levava
                        #
                        #   400: each thinking block must contain thinking
                        #
                        # -- a mesma doenca do bloco de texto vazio, em outro
                        # tipo de bloco: o chat funcionava uma vez e morria.
                        # A assinatura vem junto e tem de voltar intacta,
                        # senao a API recusa o bloco por nao poder verifica-lo.
                        elif d.get("type") == "thinking_delta":
                            parcial["thinking"] = (parcial.get("thinking") or "") \
                                + d.get("thinking", "")
                            yield _sse("pensando", rotulo="raciocinando")
                        elif d.get("type") == "signature_delta":
                            parcial["signature"] = (parcial.get("signature") or "") \
                                + d.get("signature", "")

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
            yield _sse("erro", texto="A conexão com a IA caiu.", feitas=list(feitas), acoes=acoes,
                       projeto=projeto_fn(),
                       acao="Tente de novo. O que já foi editado está salvo.",
                       detalhe=type(e).__name__)
            gravar_historico(pasta, msgs)
            return

        if interrompido:
            # A vez do modelo ficou pela metade. Nao guardamos os `tool_use`
            # truncados: eles pediriam resultado que nunca existiu. Guardamos
            # o texto que ele chegou a escrever e a nota do cancelamento, para
            # a IA saber na proxima vez que foi interrompida -- e nao que fez.
            escrito = "".join(b.get("text") or "" for b in blocos
                              if b.get("type") == "text").strip()
            msgs.append({"role": "assistant", "content": (
                (escrito + "\n\n" if escrito else "")
                + "(interrompido pela pessoa antes de eu terminar)")})
            gravar_historico(pasta, msgs)
            yield _sse("cancelado", acoes=acoes, projeto=projeto_fn())
            return

        msgs.append({"role": "assistant", "content": blocos})

        pedidos = [b for b in blocos if b.get("type") == "tool_use"]
        if motivo != "tool_use" or not pedidos:
            break

        # --- executa o que e do backend; para no primeiro do navegador ---
        respostas = []
        para_navegador = []
        total = len(pedidos)
        for i, b in enumerate(pedidos, start=1):
            nome, args = b.get("name"), b.get("input") or {}

            if tarefas.cancelado(rodada):
                # Para ANTES de rodar a proxima ferramenta. O que ja rodou
                # fica: o projeto no disco e a timeline na tela concordam, e a
                # pessoa desfaz num passo se quiser voltar.
                respostas += _cancelar_pendentes(
                    blocos, {r["tool_use_id"] for r in respostas})
                msgs.append({"role": "user", "content": respostas})
                gravar_historico(pasta, msgs)
                yield _sse("cancelado", acoes=acoes, projeto=projeto_fn())
                return

            acoes += 1
            yield _sse("etapa", rotulo=rotulo_de(nome, args), ferramenta=nome,
                       i=i, n=total, feito=acoes)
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
                                  "content": conteudo_resultado(resumo, ctx.pop("anexo_imagem", None))})
                # O PATCH vai junto, e nao so o projeto inteiro. E ele que
                # deixa a tela mudar sem recarregar: a interface funde o patch
                # no projeto que ja tem, entao os campos que a edicao nao
                # tocou -- o `proxy`, de onde sai o src do <video> -- mantem o
                # mesmo valor e o player nao reinicia. `areas` diz o que
                # acender na tela; `projeto` continua indo como rede de
                # seguranca para as ferramentas que mudam o disco sem patch
                # (escolher_versao recarrega o projeto inteiro).
                # Leitura (ler_timeline, ler_transcricao...) devolve JSON
                # para o MODELO; na tela so o rotulo faz sentido. Sem isto o
                # chat mostrava o project.json cru para a pessoa.
                if nome in ferramentas.MUTAM:
                    feitas.append(rotulo_de(nome, args))
                yield _sse("acao", ferramenta=nome, args=args,
                           resumo=resumo if nome in ferramentas.MUTAM else "",
                           rotulo=rotulo_de(nome, args),
                           # tarefa longa que a ferramenta disparou: a tela
                           # passa a acompanha-la na barra, como se a pessoa
                           # tivesse clicado no botao
                           tarefa=ctx.pop("tarefa_iniciada", None),
                           patch=patch or {}, areas=areas_do_patch(patch),
                           projeto=projeto_fn())
            except ferramentas.ErroFerramenta as e:
                # Erro de parametro volta PARA O MODELO corrigir. O editor
                # nao quebra e a pessoa nem precisa saber que houve tentativa.
                respostas.append({"type": "tool_result", "tool_use_id": b["id"],
                                  "content": "ERRO: %s" % e, "is_error": True})
            except ia.ErroIA as e:
                yield _sse("erro", texto=str(e), acao=e.acao, feitas=list(feitas), acoes=acoes,
                           projeto=projeto_fn())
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
        yield _sse("etapa", rotulo="decidindo o próximo passo", feito=acoes)

    gravar_historico(pasta, msgs)
    tarefas.esquecer_cancelamento(rodada)
    yield _sse("fim", uso={"tokens_entrada": gasto["entrada"],
                           "tokens_saida": gasto["saida"], "acoes": acoes},
               projeto=projeto_fn())
