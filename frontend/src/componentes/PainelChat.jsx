import { useCallback, useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import * as Cortes from "../cortes.js";
import { ajustar as ajustarEmendas, parametros as parametrosEmenda } from "../emendas.js";
import { fatiarSSE, fundirPatch, linhaDeStatus, rotuloLocal } from "../aovivo.js";

/**
 * Chat de edição: a pessoa conversa e a IA executa as ferramentas do editor.
 *
 * STREAMING: a resposta chega por SSE. Não dá para usar EventSource, que só
 * faz GET — o pedido leva transcrição e estado, então é POST com leitura
 * manual do corpo.
 *
 * FERRAMENTA DO NAVEGADOR: quando o backend manda `aguardando_navegador`, o
 * laço lá parou. Executamos aqui (a matemática de corte mora em cortes.js, a
 * mesma que a timeline usa) e devolvemos numa nova chamada, que retoma de
 * onde parou. Sem gêmeo em Python, sem duas verdades.
 *
 * O QUE A PESSOA VÊ ENQUANTO A IA TRABALHA
 *
 * Três coisas, e as três vêm de eventos do stream, não de palpite:
 *
 *  - uma LINHA DE STATUS ("analisando o áudio", "aplicando 12 cortes na
 *    timeline"), alimentada pelos eventos `etapa`;
 *  - a TELA MUDANDO a cada ação, porque o evento `acao` traz o PATCH e nós o
 *    fundimos no projeto que já está em memória. Mandar o projeto inteiro
 *    para o estado troca a identidade de `projeto.proxy`, de onde sai o `src`
 *    do <video> — e mexer no src reinicia o player. Com patch o campo nem é
 *    tocado, então o preview continua tocando enquanto a edição muda;
 *  - um botão PARAR, que existe desde o primeiro evento do stream.
 *
 * UM SÓ PASSO DE DESFAZER: as mudanças do meio da rodada vão marcadas com
 * `semHistorico`, e só no desfecho a rodada entra UMA vez na pilha. Quem é
 * dono da pilha é o App; daqui nós só marcamos cada aplicação.
 */

const SUGESTOES = [
  "Edita esse vídeo no automático",
  "Remove os silêncios",
  "Deixa a legenda mais chamativa",
  "Coloca elementos gráficos onde fizer sentido",
  "Desfoca o fundo",
];

// Quanto esperamos pelo backend depois de pedir para parar. Ele para entre
// etapas, e a etapa mais longa é uma chamada de API inteira. Passado isso,
// cortamos o stream aqui: ficar preso num "parando…" para sempre é pior do
// que perder o fim do histórico daquela rodada.
const PACIENCIA_CANCELAR_MS = 20000;

export default function PainelChat({
  projeto, api, tempoAtual, aoAplicarProjeto, aoDesfazer, aoTarefa, palavras,
}) {
  // a transcricao, para o manter_trechos do navegador alinhar as emendas
  // entre palavras (emendas.js), como o backend faz nas ferramentas dele
  const palavrasRef = useRef(palavras || []);
  useEffect(() => { palavrasRef.current = palavras || []; }, [palavras]);
  const [msgs, setMsgs] = useState([]);
  const [texto, setTexto] = useState("");
  const [rodando, setRodando] = useState(false);
  const [parando, setParando] = useState(false);
  const [status, setStatus] = useState(null);
  const [uso, setUso] = useState(null);
  const fim = useRef(null);

  // O espelho do projeto é atualizado num efeito, NUNCA durante o render.
  // Escrever ref no corpo do componente já causou bug neste projeto antes
  // (os botões de desfazer congelaram): o React pode renderizar sem commitar,
  // e o ref fica adiantado em relação ao que está na tela.
  const projetoRef = useRef(projeto);
  useEffect(() => { projetoRef.current = projeto; }, [projeto]);

  // Estado da rodada em curso. Em ref, não em state: o laço do stream roda
  // fora do ciclo de render e precisa do valor de agora, não do que valia na
  // renderização em que a callback foi criada.
  const rodada = useRef(null);

  const novaRodada = useCallback(() => {
    rodada.current = {
      // randomUUID não existe em contexto não seguro; o reserva não precisa
      // ser criptográfico, só único entre as rodadas desta aba.
      id: crypto.randomUUID?.()
        ?? `r${Date.now()}${Math.random().toString(36).slice(2)}`,
      corte: new AbortController(),
      mudou: false,
      acumulado: {},        // patches do meio da rodada, fundidos
      projetoFinal: null,   // projeto inteiro, quando o backend manda
      local: {},            // o que SÓ o navegador fez (ver `fecharRodada`)
      cancelada: false,
      fechada: false,
      relogio: null,
    };
    return rodada.current;
  }, []);

  /**
   * Aplica uma mudança SEM entrar no histórico: a rodada inteira vira um
   * passo só, fechado em `fecharRodada`.
   *
   * CONTRATO COM O APP (ele é o dono da pilha e do salvamento):
   *  - `completo` diz que `x` é o PROJETO INTEIRO, não um patch. O App
   *    substitui em vez de fundir — e tem de substituir, senão uma chave que
   *    a IA REMOVEU sobrevive na tela (funde só troca objeto aninhado quando
   *    ele vem vazio). Sempre mandamos a marca, mesmo o App tendo o `x.id`
   *    como rede de proteção.
   *  - aplicação de projeto inteiro NÃO é salva pelo App, de propósito: o
   *    backend já gravou aquilo. Então tudo que o navegador faz sozinho —
   *    `local`, abaixo — precisa sair daqui como PATCH, que é o caminho que
   *    salva.
   */
  const aplicarAoVivo = useCallback((x, { completo = false, local = false } = {}) => {
    const r = rodada.current;
    if (!r) return;
    r.mudou = true;
    if (completo) {
      r.projetoFinal = x;
    } else {
      r.acumulado = fundirPatch(r.acumulado, x);
      // Guardado à parte porque o projeto que o backend manda pode NÃO
      // conter isto ainda: ver `fecharRodada`.
      if (local) r.local = fundirPatch(r.local, x);
    }
    aoAplicarProjeto(x, { rodada: r.id, semHistorico: true, completo });
  }, [aoAplicarProjeto]);

  /**
   * O projeto do backend com o que só o navegador sabe por cima.
   *
   * Uma ferramenta do navegador (`manter_trechos` e companhia) é aplicada
   * AQUI e salva pelo caminho de patch, que tem 700ms de espera. A retomada
   * do laço sai antes disso, e o backend monta o contexto lendo o
   * `project.json` do disco — ainda sem os cortes. O `projeto` que volta no
   * `fim` pode então estar atrasado, e aplicá-lo cru apagaria da tela
   * justamente os cortes que a IA acabou de fazer.
   *
   * `local` só carrega `cortes`, que é um array: a fusão substitui inteiro,
   * então não há risco de ressuscitar chave que a IA tenha removido.
   */
  const comOLocalPorCima = useCallback((projetoDoBackend) => {
    const r = rodada.current;
    if (!r || !Object.keys(r.local).length) return projetoDoBackend;
    return fundirPatch(projetoDoBackend, r.local);
  }, []);

  /**
   * Fecha a rodada no histórico: UM passo de desfazer para tudo que a IA fez.
   *
   * Roda em TODO desfecho — fim, cancelamento, erro, exceção — e não só no
   * sucesso. Uma rodada que mudasse o projeto e terminasse em erro sem fechar
   * deixaria a pilha apontando para o estado de ANTES enquanto a tela mostra
   * o de depois, e o Ctrl+Z seguinte pularia um passo a mais para trás.
   */
  const fecharRodada = useCallback(() => {
    const r = rodada.current;
    if (!r || !r.mudou || r.fechada) return;
    r.fechada = true;
    const completo = !!r.projetoFinal;
    const x = completo ? comOLocalPorCima(r.projetoFinal) : r.acumulado;
    if (x && Object.keys(x).length) {
      aoAplicarProjeto(x, {
        rodada: r.id, semHistorico: false, fimDaRodada: true, completo,
      });
    }
  }, [aoAplicarProjeto, comOLocalPorCima]);

  useEffect(() => {
    if (!projeto?.id) return;
    api.chatHistorico(projeto.id)
      .then((d) => setMsgs(paraTela(d.mensagens || [])))
      .catch(() => { });
  }, [projeto?.id, api]);

  // Trocar de projeto (ou desmontar) no meio de uma rodada tem de cortar o
  // stream: sem isto o leitor segue vivo aplicando patch num projeto que já
  // não está na tela.
  useEffect(() => () => {
    const r = rodada.current;
    if (r) { clearTimeout(r.relogio); r.corte.abort(); }
  }, [projeto?.id]);

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, status]);

  /** Executa no navegador o que só existe aqui. */
  const executarLocal = useCallback((nome, args) => {
    const p = projetoRef.current;
    const dur = Number(p?.video?.duracao) || 0;
    const atuais = p?.cortes || [];
    if (nome === "manter_trechos") {
      const lista = (args.trechos || [])
        .map(([a, b]) => [Number(a), Number(b)])
        .filter(([a, b]) => Number.isFinite(a) && Number.isFinite(b)
          && b > a && a >= 0 && b <= dur + 0.01)
        .sort((x, y) => x[0] - y[0]);
      if (!lista.length) throw new Error("nenhum trecho válido nos tempos dados");
      // cortes invisiveis: emenda entre palavras, com folga; respiro fica
      // (a MESMA regra de motor/emendas.py, casos/emendas.json)
      const au = p?.auto || {};
      const k = parametrosEmenda(au.corte_intensidade);
      const limpa = ajustarEmendas(lista, palavrasRef.current, dur,
        Number(au.silencio_margem ?? k.silencio_margem), k.pausa_frase,
        Number(au.silencio_minimo ?? k.silencio_minimo));
      const total = limpa.reduce((s, [a, b]) => s + (b - a), 0);
      if (dur && total / dur < 0.25) {
        throw new Error(
          `recusei: sobrariam só ${Math.round(100 * total / dur)}% do vídeo`);
      }
      const cortes = limpa.map(([a, b], i) => ({
        id: `ia${i}`, inicio: +a.toFixed(3), fim: +b.toFixed(3), ativo: true,
      }));
      aplicarAoVivo({ cortes }, { local: true });
      return `${cortes.length} trecho(s) mantidos, ${total.toFixed(1)}s de ${dur.toFixed(1)}s`;
    }
    if (nome === "dividir_em") {
      const t = Number(args.tempo);
      if (!Number.isFinite(t) || t <= 0 || t >= dur) {
        throw new Error(`tempo ${args.tempo} fora do vídeo (0 a ${dur.toFixed(1)}s)`);
      }
      const cortes = Cortes.dividir(atuais, dur, t);
      aplicarAoVivo({ cortes }, { local: true });
      return `timeline dividida em ${t.toFixed(1)}s (${cortes.length} trechos)`;
    }
    if (nome === "excluir_trecho") {
      const lista = Cortes.trechos(atuais, dur);
      if (!lista.some((c) => c.id === args.id)) {
        throw new Error(
          `não há trecho com id '${args.id}'. Os que existem: `
          + lista.map((c) => c.id).join(", "));
      }
      // null aqui significa "sobraria um vídeo de duração zero", não id ruim
      const cortes = Cortes.excluir(atuais, dur, args.id);
      if (!cortes) throw new Error("esse é o único trecho: excluir zeraria o vídeo");
      aplicarAoVivo({ cortes }, { local: true });
      return `trecho ${args.id} removido (${cortes.length} restantes)`;
    }
    throw new Error(`ferramenta '${nome}' não existe no navegador`);
  }, [aplicarAoVivo]);

  /** Uma ida e volta. Devolve o próximo corpo quando o laço precisa seguir. */
  const umaRodada = useCallback(async (corpo) => {
    const r = rodada.current;
    const resp = await fetch(`/api/projetos/${projetoRef.current.id}/chat`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      // `rodada` vai em TODA chamada do mesmo pedido, inclusive nas retomadas
      // depois de uma ferramenta do navegador: é a chave que o botão Parar usa
      // e um pedido só vira várias requisições.
      body: JSON.stringify({ ...corpo, tempo: tempoAtual, rodada: r.id }),
      signal: r.corte.signal,
    });
    if (!resp.ok || !resp.body) throw new Error("não consegui falar com o editor");

    const leitor = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    let pendente = null;

    while (true) {
      const { done, value } = await leitor.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const fatia = fatiarSSE(buf);
      buf = fatia.resto;
      for (const ev of fatia.eventos) {
        if (ev.tipo === "texto") {
          setStatus(null);
          setMsgs((m) => {
            const u = m[m.length - 1];
            if (u?.papel === "ia" && u.aberta) {
              return [...m.slice(0, -1), { ...u, texto: u.texto + ev.delta }];
            }
            return [...m, { papel: "ia", texto: ev.delta, aberta: true }];
          });
        } else if (ev.tipo === "etapa") {
          setStatus({ rotulo: ev.rotulo, i: ev.i, n: ev.n, feito: ev.feito });
        } else if (ev.tipo === "pensando") {
          setStatus({ rotulo: ev.rotulo || "preparando a edição" });
        } else if (ev.tipo === "acao") {
          setMsgs((m) => fecharAberta(m).concat({
            papel: "acao", ferramenta: ev.ferramenta, resumo: ev.resumo,
            rotulo: ev.rotulo, areas: ev.areas || [],
          }));
          // O PATCH primeiro: é ele que deixa o preview tocando. O projeto
          // inteiro só entra quando a ferramenta mexeu no disco sem devolver
          // patch — `escolher_versao` recarrega o projeto do zero.
          if (ev.patch && Object.keys(ev.patch).length) {
            aplicarAoVivo(ev.patch);
            if (ev.projeto) r.projetoFinal = ev.projeto;
          } else if (ev.projeto) {
            aplicarAoVivo(comOLocalPorCima(ev.projeto), { completo: true });
          }
          // Tarefa longa disparada pela ferramenta (Fazer tudo num video sem
          // transcricao, export): a tela acompanha na barra, como no botao.
          if (ev.tarefa) aoTarefa?.(ev.tarefa, ev.ferramenta);
        } else if (ev.tipo === "aguardando_navegador") {
          pendente = ev;
        } else if (ev.tipo === "aviso") {
          setMsgs((m) => fecharAberta(m).concat({ papel: "aviso", texto: ev.texto }));
        } else if (ev.tipo === "erro") {
          // A conexao pode cair DEPOIS de as ferramentas terem rodado: o que
          // foi aplicado continua valendo (os patches ja chegaram em "acao").
          // Dizer isso evita a pessoa repetir o pedido e aplicar duas vezes.
          const feitas = ev.feitas || [];
          const quantas = feitas.length === 1
            ? "Uma ação já tinha sido aplicada e continua valendo"
            : feitas.length + " ações já tinham sido aplicadas e continuam valendo";
          const texto = feitas.length
            ? ev.texto + " " + quantas + ": " + feitas.join(", ") + ". Não repita o pedido; Ctrl+Z desfaz."
            : ev.texto;
          if (ev.projeto) r.projetoFinal = ev.projeto;
          setMsgs((m) => fecharAberta(m).concat({
            papel: "erro", texto, acao: feitas.length ? "" : ev.acao,
          }));
        } else if (ev.tipo === "cancelado") {
          r.cancelada = true;
          if (ev.projeto) r.projetoFinal = ev.projeto;
          setStatus(null);
          setMsgs((m) => fecharAberta(m).concat({
            papel: "aviso",
            texto: ev.acoes
              ? (ev.acoes === 1
                ? "Parei a seu pedido. A primeira ação ficou — Ctrl+Z desfaz."
                : `Parei a seu pedido. As ${ev.acoes} primeiras ações ficaram — Ctrl+Z desfaz tudo de uma vez.`)
              : "Parei a seu pedido. Nada foi mudado.",
          }));
        } else if (ev.tipo === "fim") {
          setStatus(null);
          setMsgs((m) => fecharAberta(m));
          setUso(ev.uso);
          if (ev.projeto) {
            aplicarAoVivo(comOLocalPorCima(ev.projeto), { completo: true });
          }
        }
      }
    }

    // Cancelado: não retomamos, mesmo que o backend tenha deixado pedidos de
    // ferramenta em aberto. Ele já fechou o histórico com o motivo escrito.
    if (r.cancelada) return null;

    // o laço do backend parou esperando o navegador: executa aqui e devolve
    if (!pendente) return null;
    const resultados = [...(pendente.ja_resolvidos || [])];
    const n = pendente.pedidos.length;
    for (let i = 0; i < n; i++) {
      const pd = pendente.pedidos[i];
      const rotulo = rotuloLocal(pd.ferramenta, pd.args || {});
      setStatus({ rotulo, i: i + 1, n });
      try {
        const saida = executarLocal(pd.ferramenta, pd.args || {});
        resultados.push({ id: pd.id, conteudo: saida, erro: false });
        setMsgs((m) => m.concat({
          papel: "acao", ferramenta: pd.ferramenta, resumo: saida,
          rotulo, areas: ["timeline"],
        }));
      } catch (e) {
        // o erro volta PARA A IA corrigir, não vira mensagem de erro na tela
        resultados.push({ id: pd.id, conteudo: `ERRO: ${e.message}`, erro: true });
      }
    }
    return { resultados };
  }, [tempoAtual, executarLocal, aplicarAoVivo, comOLocalPorCima]);

  /**
   * Conversa até o fim, incluindo as paradas para o navegador executar.
   *
   * É um LAÇO, não recursão, e vem DEPOIS de `umaRodada` de propósito: um
   * useCallback que cita outro avalia a lista de dependências na hora da
   * definição. Declarado antes, `umaRodada` ainda estaria na zona morta do
   * `const` e isto estouraria ReferenceError no primeiro render.
   */
  const conversar = useCallback(async (primeiro) => {
    let corpo = primeiro;
    for (let volta = 0; volta < 20; volta++) {
      const proximo = await umaRodada(corpo);
      if (!proximo) return;
      corpo = proximo;
    }
    setMsgs((m) => m.concat({
      papel: "aviso",
      texto: "Parei: a conversa deu voltas demais sem concluir.",
    }));
  }, [umaRodada]);

  const enviar = useCallback(async (pedido) => {
    const t = (pedido ?? texto).trim();
    if (!t || rodando || !projetoRef.current?.id) return;
    setTexto("");
    setMsgs((m) => m.concat({ papel: "eu", texto: t }));
    setRodando(true);
    setParando(false);
    setStatus({ rotulo: "falando com a IA" });
    const r = novaRodada();
    try {
      await conversar({ texto: t });
    } catch (e) {
      // Abortar é o NOSSO corte do stream, não uma falha do editor: quem
      // clicou em Parar não precisa levar uma mensagem vermelha por isso.
      if (e.name !== "AbortError") {
        setMsgs((m) => fecharAberta(m).concat({ papel: "erro", texto: e.message }));
      }
    } finally {
      clearTimeout(r.relogio);
      fecharRodada();
      setStatus(null);
      setParando(false);
      setRodando(false);
    }
  }, [texto, rodando, conversar, novaRodada, fecharRodada]);

  /**
   * Parar no meio.
   *
   * Pede ao backend e NÃO corta o stream de saída. Assim ele para entre
   * etapas, grava um histórico coerente — cada ferramenta pedida fica com o
   * seu resultado, senão o pedido seguinte levaria 400 — e ainda manda o
   * evento `cancelado` com o projeto final. O corte local é só a rede de
   * segurança para o caso de ele não responder.
   */
  const parar = useCallback(async () => {
    const r = rodada.current;
    if (!r || parando) return;
    setParando(true);
    r.relogio = setTimeout(() => r.corte.abort(), PACIENCIA_CANCELAR_MS);
    try {
      await fetch(`/api/projetos/${projetoRef.current.id}/chat/cancelar`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ rodada: r.id }),
      });
    } catch {
      // backend inalcançável: corta o stream aqui e agora
      r.corte.abort();
    }
  }, [parando]);

  if (!projeto) {
    return <Vazio>Abra um projeto para conversar sobre a edição.</Vazio>;
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        {!msgs.length && (
          <>
            <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
              Peça a edição em português. Eu executo direto no vídeo e você vê
              acontecer, ação por ação. Dá para parar no meio, e um Ctrl+Z
              desfaz a edição inteira de uma vez.
            </p>
            <div className="space-y-1.5">
              {SUGESTOES.map((s) => (
                <button key={s} onClick={() => enviar(s)}
                  className="block w-full rounded-lg border border-zinc-800 bg-zinc-900/60
                    px-3 py-2 text-left text-[12px] text-zinc-300
                    hover:border-emerald-800 hover:bg-zinc-800/60">
                  {s}
                </button>
              ))}
            </div>
          </>
        )}

        {msgs.map((m, i) => <Mensagem key={i} m={m} />)}

        {rodando && <Status st={status} parando={parando} />}

        {/* UM botão de desfazer para a rodada, no fim dela. Antes havia um em
            cada ação, e isso prometia o que a pilha não entrega: a rodada da
            IA é um passo só. */}
        {!rodando && msgs.some((m) => m.papel === "acao") && (
          <button onClick={aoDesfazer}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg
              border border-zinc-800 px-3 py-1.5 text-[11px] text-zinc-500
              hover:border-zinc-700 hover:text-zinc-300">
            <Ic.Desfazer className="h-3.5 w-3.5" />
            desfazer a edição da IA (Ctrl+Z)
          </button>
        )}
        <div ref={fim} />
      </div>

      {uso && (
        <p className="px-3 pb-1 text-right text-[10px] text-zinc-600">
          {uso.acoes} ação(ões) · {(uso.tokens_entrada + uso.tokens_saida).toLocaleString("pt-BR")} tokens
        </p>
      )}

      <div className="shrink-0 border-t border-zinc-800 p-2">
        <div className="flex gap-2">
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); enviar(); }
            }}
            rows={2}
            placeholder="o que você quer mudar no vídeo?"
            // readOnly, NUNCA disabled. Desabilitar um elemento que está COM
            // O FOCO faz o navegador devolver o foco ao <body>. Dali em
            // diante cada tecla digitada enquanto a IA responde cai nos
            // atalhos globais do editor, que só ignoram o evento quando o
            // alvo é INPUT/TEXTAREA/SELECT: Espaço toca/pausa, `s` divide a
            // timeline, Backspace e Delete apagam o item selecionado. Era a
            // origem da queixa "ao digitar no chat a tela fica preta".
            // `readOnly` impede a digitação e MANTÉM o foco no campo, então o
            // atalho global nunca chega a disparar.
            readOnly={rodando}
            className={`min-h-0 flex-1 resize-none rounded-lg border border-zinc-700
              bg-zinc-950 px-3 py-2 text-[12px] text-zinc-200 outline-none
              placeholder:text-zinc-600 focus:border-emerald-700
              ${rodando ? "opacity-50" : ""}`}
          />
          {rodando ? (
            <button onClick={parar} disabled={parando}
              title="Para a edição onde está. O que já foi feito fica."
              className="shrink-0 self-end rounded-lg border border-red-800
                bg-red-950/60 px-3 py-2 text-[11px] font-medium text-red-200
                hover:bg-red-900/60 disabled:opacity-50">
              {parando ? "parando…" : "Parar"}
            </button>
          ) : (
            <button onClick={() => enviar()} disabled={!texto.trim()}
              className="shrink-0 self-end rounded-lg bg-emerald-700 px-3 py-2
                text-[12px] font-medium text-white hover:bg-emerald-600
                disabled:opacity-40">
              <Ic.Faisca className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ peças --
function Vazio({ children }) {
  return <p className="p-4 text-[12px] text-zinc-500">{children}</p>;
}

/** A linha de status. Fica no fim da conversa, onde a pessoa já está olhando
 *  esperando a resposta aparecer. */
function Status({ st, parando }) {
  return (
    <div className="flex items-center gap-2 px-1 py-0.5">
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full
        ${parando ? "bg-red-400" : "animate-pulse bg-emerald-400"}`} />
      <p className="text-[11px] text-zinc-400">
        {parando ? "parando onde está…" : (linhaDeStatus(st) || "editando…")}
      </p>
      {!parando && st?.feito > 0 && (
        <span className="font-mono text-[10px] text-zinc-600">
          {st.feito} ação(ões)
        </span>
      )}
    </div>
  );
}

function fecharAberta(m) {
  const u = m[m.length - 1];
  return u?.aberta ? [...m.slice(0, -1), { ...u, aberta: false }] : m;
}

/** O histórico do disco vem no formato da API; a tela quer algo simples. */
function paraTela(mensagens) {
  const out = [];
  for (const m of mensagens) {
    const c = m.content;
    if (typeof c === "string") {
      out.push({ papel: m.role === "user" ? "eu" : "ia", texto: c });
      continue;
    }
    for (const b of c || []) {
      if (b.type === "text" && b.text?.trim()) {
        out.push({ papel: "ia", texto: b.text });
      } else if (b.type === "tool_use") {
        out.push({
          papel: "acao", ferramenta: b.name, resumo: "",
          rotulo: rotuloLocal(b.name, b.input || {}),
        });
      }
    }
  }
  return out;
}

function Mensagem({ m }) {
  if (m.papel === "eu") {
    return (
      <div className="ml-6 rounded-lg rounded-br-sm bg-emerald-900/40 px-3 py-2
        text-[12px] leading-relaxed text-emerald-100">
        {m.texto}
      </div>
    );
  }
  if (m.papel === "acao") {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-zinc-800
        bg-zinc-900/70 px-2.5 py-1.5">
        <Ic.Ok className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
        <div className="min-w-0 flex-1">
          {/* O rótulo em português vem primeiro: o nome da ferramenta é
              informação de quem desenvolve, não de quem edita vídeo. */}
          <p className="text-[12px] leading-snug text-zinc-200">
            {m.rotulo || m.ferramenta}
          </p>
          {m.resumo && (
            <p className="text-[11px] leading-snug text-zinc-400">{m.resumo}</p>
          )}
        </div>
      </div>
    );
  }
  if (m.papel === "erro") {
    return (
      <div className="rounded-lg border border-red-900/60 bg-red-950/40 px-3 py-2">
        <p className="text-[12px] leading-relaxed text-red-300">{m.texto}</p>
        {m.acao && <p className="mt-1 text-[11px] text-red-400/80">{m.acao}</p>}
      </div>
    );
  }
  if (m.papel === "aviso") {
    return (
      <p className="rounded-lg border border-amber-900/60 bg-amber-950/30 px-3
        py-2 text-[12px] text-amber-300">{m.texto}</p>
    );
  }
  return (
    <div className="whitespace-pre-wrap text-[12px] leading-relaxed text-zinc-300">
      {m.texto}
      {m.aberta && <span className="ml-0.5 animate-pulse text-emerald-500">▍</span>}
    </div>
  );
}
