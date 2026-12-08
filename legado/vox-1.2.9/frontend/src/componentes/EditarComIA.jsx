import { useCallback, useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import BotaoDitado from "./BotaoDitado.jsx";
import { fatiarSSE, linhaDeStatus } from "../aovivo.js";
import { fatiar, linhas } from "../markdown.js";

/**
 * Editar com IA — o editor do VOX (powered by Claude).
 *
 * Desde 12/10/2026 o agente edita sozinho na pasta de trabalho do projeto,
 * como um editor no computador: lê a transcrição, pesquisa, escreve scripts,
 * renderiza, olha os quadros e entrega VERSÕES (versoes/vN/final.mp4). Ele
 * não mexe na timeline do editor manual. Esta tela mostra ao vivo:
 *  - cada passo (o que o agente está rodando);
 *  - os quadros que ele gera para conferir (`quadro`);
 *  - a prévia em baixa assim que existe (`previa`);
 *  - cada versão entregue (`versao`) — o App passa a tocar o final.mp4 dela.
 * Perguntas (`pergunta`) param a rodada até a resposta. Parar mata o agente e
 * tudo o que ele abriu; as versões já entregues ficam.
 */

const SUGESTOES = [
  "Edita esse vídeo no automático, estilo jurídico premium",
  "Edita no automático com uma notícia real sobre o assunto",
  "Corta os silêncios e coloca uma legenda bem legível",
  "O que dá pra melhorar neste vídeo?",
];

const PACIENCIA_CANCELAR_MS = 25000;

/** Um evento do agente -> uma mensagem do chat (ou null). Puro, para teste. */
export function mensagemDoEvento(ev) {
  switch (ev.tipo) {
    case "etapa": return { papel: "etapa", texto: ev.rotulo };
    case "plano": return { papel: "ia", texto: "**Plano**\n" + (ev.texto || "") };
    case "passo": return { papel: "etapa", texto: ev.texto, destaque: true };
    case "asset": case "motion":
      return { papel: "asset", texto: ev.texto, arquivo: ev.arquivo };
    case "quadro": return { papel: "quadro", texto: ev.texto, arquivo: ev.arquivo, t: ev.t };
    case "previa": return { papel: "previa", texto: ev.texto, arquivo: ev.arquivo };
    case "versao": return { papel: "versao", texto: ev.texto, versao: ev.versao, arquivo: ev.arquivo };
    case "resultados": return { papel: "resultados", consulta: ev.consulta, itens: ev.itens || [] };
    case "bloqueado": return { papel: "bloqueado", texto: ev.texto };
    case "aviso": return { papel: "aviso", texto: ev.texto };
    case "erro": return { papel: "erro", texto: ev.texto, acao: ev.acao, continuar: !!ev.continuar };
    case "cancelado": return { papel: "aviso", texto: ev.texto || "Parado. As versões já entregues ficaram." };
    // recado mandado no meio da rodada: aparece como fala da pessoa (vem do
    // servidor, não é desenhado antes, para não sair duplicado)
    case "recado": return { papel: "eu", texto: ev.texto, noMeio: true };
    default: return null;
  }
}

/** Se o pedido vindo de fora deve ser enviado agora: só com `enviar`, texto,
 *  a conversa já lida, nenhuma rodada rodando e ainda não enviado. */
export function deveEnviarSozinho(pedido, jaEnviado, { carregou, rodando }) {
  if (!pedido?.enviar || !pedido.texto?.trim() || !carregou || rodando) return false;
  return jaEnviado !== (pedido.em ?? pedido.texto);
}

export default function EditarComIA({ projeto, api, aoConfigurar, pedidoInicial, versaoAtual, aoVersoes }) {
  const [estado, setEstado] = useState(null);     // /api/agente/estado
  const [carregou, setCarregou] = useState(false); // a conversa (historico) ja foi lida
  const [msgs, setMsgs] = useState([]);
  const [texto, setTexto] = useState("");
  const [rodando, setRodando] = useState(false);
  const [parando, setParando] = useState(false);
  const [status, setStatus] = useState(null);
  const [uso, setUso] = useState(null);
  const [estimativa, setEstimativa] = useState(null);
  const [teto, setTeto] = useState(3);
  const [pergunta, setPergunta] = useState(null);
  // projeto feito pelo "Ajustar à mão": a conversa é a do projeto de origem
  const [dono, setDono] = useState(null);
  const fim = useRef(null);
  const projetoRef = useRef(projeto);
  useEffect(() => { projetoRef.current = projeto; }, [projeto]);
  const rodada = useRef(null);
  const pid = projeto?.id;

  useEffect(() => {
    api.agenteEstado().then((e) => { setEstado(e); if (e?.teto_usd) setTeto(e.teto_usd); })
      .catch((e) => setEstado({ pronto: false, motivo: "não consegui falar com o editor: " + e.message }));
  }, [api]);

  useEffect(() => {
    if (!pid) return;
    api.agenteHistorico(pid)
      .then((d) => {
        const ms = d.mensagens || [];
        aoVersoes?.(d.versoes || [], null);
        setDono(d.projeto_agente && d.projeto_agente !== pid ? (d.nome_projeto_agente || d.projeto_agente) : null);
        if (d.ativa) {
          // a rodada em andamento vem inteira pelo /ao-vivo: mostra so o que veio antes dela
          // o pedido que ABRIU a rodada (recado no meio não conta: ele volta pelo /ao-vivo)
          const ultimoPedido = ms.map((m) => (m.papel === "eu" && !m.no_meio ? "eu" : "")).lastIndexOf("eu");
          setMsgs(paraTela(ultimoPedido >= 0 ? ms.slice(0, ultimoPedido + 1) : ms));
          reconectar();
        } else {
          setMsgs(paraTela(ms));
        }
      })
      .catch((e) => setMsgs([{ papel: "erro", texto: "não consegui ler a conversa: " + e.message }]))
      .finally(() => setCarregou(true));
  }, [pid, api]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!pid) return;
    const t = setTimeout(() => {
      api.agenteEstimativa(pid, texto).then(setEstimativa).catch(() => setEstimativa(null));
    }, 400);
    return () => clearTimeout(t);
  }, [pid, texto, api]);

  useEffect(() => () => {
    const r = rodada.current;
    if (r) { clearTimeout(r.relogio); r.corte.abort(); }
  }, [pid]);

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, status, pergunta]);

  useEffect(() => {
    // pedido com `enviar` vai sozinho (efeito mais abaixo): não fica no campo
    if (pedidoInicial?.texto && !pedidoInicial.enviar) setTexto(pedidoInicial.texto);
  }, [pedidoInicial]);

  const lerStream = useCallback(async (corpo) => {
    const r = rodada.current;
    // corpo null = reconectar a uma rodada que ja esta rodando (gaveta
    // reaberta, pagina recarregada): o agente nao para quando a tela sai
    const resp = corpo === null
      ? await fetch(`/api/projetos/${projetoRef.current.id}/agente/ao-vivo`, { signal: r.corte.signal })
      : await fetch(`/api/projetos/${projetoRef.current.id}/agente`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ...corpo, teto_usd: teto, versao: versaoAtual || undefined }),
        signal: r.corte.signal,
      });
    if (!resp.ok || !resp.body) {
      let m = "não consegui falar com o editor";
      try { m = (await resp.json()).detail || m; } catch { /* sem corpo */ }
      throw new Error(m);
    }
    const leitor = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    let terminou = false;
    for (;;) {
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
            if (u?.papel === "ia" && u.aberta) return [...m.slice(0, -1), { ...u, texto: u.texto + ev.delta }];
            return [...m, { papel: "ia", texto: ev.delta, aberta: true }];
          });
          continue;
        }
        if (ev.tipo === "reconectado") {
          setStatus({ rotulo: `continuando o pedido "${ev.pedido}"` });
          continue;
        }
        if (ev.tipo === "pensando" || ev.tipo === "etapa") setStatus({ rotulo: ev.rotulo });
        if (ev.tipo === "passo") setStatus({ rotulo: ev.texto });
        // progresso do render (ffmpeg): só troca o rótulo ao vivo, não entra no histórico nem na lista de passos
        if (ev.tipo === "progresso") setStatus({ rotulo: ev.texto });
        if (ev.tipo === "pergunta") {
          setStatus(null);
          setPergunta({ perguntas: ev.perguntas || [] });
          continue;
        }
        if (ev.tipo === "versao") aoVersoes?.(ev.versoes || [], ev.versao);
        if (ev.tipo === "cancelado") { r.cancelada = true; terminou = true; setPergunta(null); }
        if (ev.tipo === "fim") {
          terminou = true;
          setStatus(null);
          setPergunta(null);
          if (ev.uso) setUso(ev.uso);
          aoVersoes?.(ev.versoes || [], null);
        }
        const msg = mensagemDoEvento(ev);
        if (msg) setMsgs((m) => fecharAberta(m).concat(msg));
        else if (ev.tipo === "fim") setMsgs((m) => fecharAberta(m));
      }
    }
    if (!terminou && !r.cancelada) {
      setPergunta(null);
      setMsgs((m) => fecharAberta(m).concat({
        papel: "erro",
        texto: "A conexão com o editor caiu antes do fim da rodada. O editor continua trabalhando; feche e abra esta gaveta para acompanhar de novo.",
        acao: "Se o VOX foi fechado, as versões já entregues ficaram em Versões da IA.",
      }));
    }
  }, [teto, versaoAtual, aoVersoes]);

  const reconectarRef = useRef(null);
  reconectarRef.current = async () => {
    if (rodada.current && !rodada.current.fechada) return;
    setRodando(true);
    setParando(false);
    setStatus({ rotulo: "reconectando ao editor" });
    rodada.current = { corte: new AbortController(), cancelada: false, relogio: null };
    const r = rodada.current;
    try {
      await lerStream(null);
    } catch (e) {
      if (e.name !== "AbortError") setMsgs((m) => fecharAberta(m).concat({ papel: "erro", texto: e.message }));
    } finally {
      r.fechada = true;
      clearTimeout(r.relogio);
      setStatus(null);
      setRodando(false);
      setPergunta(null);
    }
  };
  function reconectar() { reconectarRef.current?.(); }

  const [anexos, setAnexos] = useState([]);
  const [arrastando, setArrastando] = useState(false);
  const receberArquivos = useCallback(async (lista) => {
    const id = projetoRef.current?.id;
    if (!id) return;
    for (const f of Array.from(lista || [])) {
      if (!f.type.startsWith("image/")) {
        setMsgs((m) => m.concat({ papel: "aviso", texto: `${f.name} não é imagem: só imagens entram pelo chat.` }));
        continue;
      }
      try {
        const r = await api.enviarMidia(id, "agente", f);
        setAnexos((a) => a.concat(r.arquivo));
      } catch (e) {
        setMsgs((m) => m.concat({ papel: "erro", texto: `não consegui enviar ${f.name}: ${e.message}` }));
      }
    }
  }, [api]);

  const enviar = useCallback(async (pedido) => {
    const t = (pedido ?? texto).trim();
    if (!t || rodando || !projetoRef.current?.id) return;
    if (estado && !estado.pronto) {
      setMsgs((m) => m.concat({ papel: "erro", texto: estado.motivo, acao: "Configuração > chave de API" }));
      return;
    }
    const anexosDoPedido = anexos;
    setTexto("");
    setAnexos([]);
    setMsgs((m) => m.concat({ papel: "eu", texto: t, anexos: anexosDoPedido }));
    setRodando(true);
    setParando(false);
    setStatus({ rotulo: "chamando o editor" });
    rodada.current = { corte: new AbortController(), cancelada: false, relogio: null };
    const r = rodada.current;
    try {
      await lerStream({ texto: t, anexos: anexosDoPedido });
    } catch (e) {
      if (e.name !== "AbortError") setMsgs((m) => fecharAberta(m).concat({ papel: "erro", texto: e.message }));
    } finally {
      r.fechada = true;
      clearTimeout(r.relogio);
      setStatus(null);
      setParando(false);
      setRodando(false);
      setPergunta(null);
    }
  }, [texto, rodando, estado, lerStream, anexos]);

  // pedido iniciado de fora com `enviar: true` (ex.: clique num modelo/estilo
  // da galeria): manda sozinho, uma vez, depois que a conversa carregou e
  // nenhuma rodada está em andamento
  const enviouSozinho = useRef(null);
  useEffect(() => {
    if (!deveEnviarSozinho(pedidoInicial, enviouSozinho.current, { carregou, rodando })) return;
    enviouSozinho.current = pedidoInicial.em ?? pedidoInicial.texto;
    enviar(pedidoInicial.texto);
  }, [pedidoInicial, carregou, rodando, enviar]);

  // recado com o editor trabalhando: não para nada, entra no próximo passo
  const mandarRecado = useCallback(async () => {
    const t = texto.trim();
    if (!t || !projetoRef.current?.id) return;
    setTexto("");
    try {
      await api.agenteMensagem(projetoRef.current.id, t);
    } catch (e) {
      setTexto(t);
      setMsgs((m) => m.concat({ papel: "aviso", texto: e.message.includes("não há edição")
        ? "A edição acabou de terminar. Clique em enviar para mandar o pedido."
        : "Não consegui mandar o recado: " + e.message }));
    }
  }, [api, texto]);

  const parar = useCallback(async () => {
    const r = rodada.current;
    if (!r || parando) return;
    setParando(true);
    r.relogio = setTimeout(() => r.corte.abort(), PACIENCIA_CANCELAR_MS);
    try {
      await fetch(`/api/projetos/${projetoRef.current.id}/agente/cancelar`, { method: "POST" });
    } catch {
      r.corte.abort();
    }
  }, [parando]);

  const responder = useCallback(async (respostas) => {
    try {
      await api.agenteResponder(projetoRef.current.id, respostas);
      setMsgs((m) => m.concat({ papel: "eu", texto: Object.values(respostas).join(" · ") }));
      setPergunta(null);
      setStatus({ rotulo: "continuando" });
    } catch (e) {
      setMsgs((m) => m.concat({ papel: "erro", texto: "não consegui responder: " + e.message }));
    }
  }, [api]);

  const limpar = useCallback(async () => {
    if (!pid || rodando) return;
    try {
      await api.agenteLimpar(pid);
      setMsgs([]);
    } catch (e) {
      setMsgs((m) => m.concat({ papel: "erro", texto: "não consegui limpar a conversa: " + e.message }));
    }
  }, [api, pid, rodando]);

  if (!projeto) return <Vazio>Abra um projeto para editar com IA.</Vazio>;
  const url = (arquivo) => api.agenteArquivo(pid, arquivo);

  return (
    <div className={`relative flex h-full min-h-0 flex-col ${arrastando ? "ring-2 ring-inset ring-emerald-500" : ""}`}
      onDragOver={(e) => { if (e.dataTransfer?.types?.includes("Files")) { e.preventDefault(); setArrastando(true); } }}
      onDragLeave={() => setArrastando(false)}
      onDrop={(e) => { e.preventDefault(); setArrastando(false); receberArquivos(e.dataTransfer.files); }}>
      {arrastando && (
        <div className="pointer-events-none absolute inset-0 z-10 grid place-items-center bg-emerald-950/70">
          <p className="rounded-lg border border-emerald-500 bg-zinc-950/90 px-4 py-2 text-[12px] text-emerald-100">
            solte a imagem aqui: ela vai junto com o seu pedido
          </p>
        </div>
      )}
      <header className="flex items-center gap-2 border-b border-zinc-800 px-3 py-2">
        <Ic.Faisca className="h-4 w-4 text-emerald-300" />
        <div className="min-w-0 flex-1">
          <p className="text-[13px] font-semibold text-zinc-100">Editar com IA</p>
          <p className="text-[11px] text-zinc-500">powered by Claude</p>
        </div>
        {msgs.length > 0 && !rodando && (
          <button onClick={limpar} title="Começar uma conversa nova (as versões ficam)"
            className="rounded-r1 px-1.5 py-0.5 text-[11px] text-zinc-500 hover:text-zinc-200">nova conversa</button>
        )}
        {estado && (
          <span title={estado.pronto ? `modelo ${estado.modelo}` : estado.motivo}
            className={`rounded-full border px-2 py-0.5 text-[11px]
              ${estado.pronto ? "border-emerald-800 text-emerald-300" : "border-amber-800 text-amber-300"}`}>
            {estado.pronto ? "pronto" : "sem chave"}
          </span>
        )}
      </header>

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        {dono && (
          <p className="rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-1.5 text-[11px] text-zinc-400" data-conversa-de>
            Conversa do projeto “{dono}”, de onde veio esta edição. As versões e o que você pedir aqui continuam lá.
          </p>
        )}
        {estado && !estado.pronto && (
          <div className="rounded-lg border border-amber-900/60 bg-amber-950/30 px-3 py-2">
            <p className="text-[12px] text-amber-200">{estado.motivo}</p>
            {estado.codigo === "sem_chave" && (
              <button onClick={aoConfigurar}
                className="mt-1.5 rounded-md border border-amber-700 px-2 py-1 text-[11px] text-amber-200 hover:bg-amber-900/40">
                abrir a Configuração
              </button>
            )}
          </div>
        )}

        {!msgs.length && (
          <>
            <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
              Diga o que quer no vídeo. O editor lê a transcrição, pesquisa se precisar,
              monta a edição, confere os quadros e entrega uma versão — você acompanha cada
              passo aqui. Cada ajuste que pedir vira uma versão nova; dá para voltar a qualquer uma.
            </p>
            <div className="space-y-1.5">
              {SUGESTOES.map((s) => (
                <button key={s} onClick={() => enviar(s)}
                  className="block w-full rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-2 text-left text-[12px] text-zinc-300 hover:border-emerald-800 hover:bg-zinc-800/60">
                  {s}
                </button>
              ))}
            </div>
          </>
        )}

        {msgs.map((m, i) => <Mensagem key={i} m={m} url={url} pid={pid} api={api}
          aoContinuar={!rodando && i === msgs.length - 1 ? () => enviar("Continuar") : null}
          aoEscolher={(n) => enviar(`Usa a ${n}`)} />)}

        {pergunta && <Pergunta p={pergunta} aoResponder={responder} />}
        {rodando && !pergunta && <Status st={status} parando={parando} />}
        <div ref={fim} />
      </div>

      <div className="shrink-0 border-t border-zinc-800 p-2">
        <div className="mb-1.5 flex items-center gap-2 px-1 text-[11px] text-zinc-500">
          {estimativa && (
            <span title={estimativa.aviso}>
              estimativa: US$ {estimativa.minimo_usd.toFixed(2)}–{estimativa.maximo_usd.toFixed(2)}
            </span>
          )}
          <span className="flex-1" />
          <label className="flex items-center gap-1">
            teto US$
            <input type="number" min="0.5" max="50" step="0.5" value={teto}
              onChange={(e) => setTeto(Number(e.target.value) || 3)}
              className="w-14 rounded border border-zinc-700 bg-zinc-950 px-1 py-0.5 text-right text-[11px] text-zinc-300" />
          </label>
          {uso && (
            <span title={`${uso.turnos} turnos`} data-uso>
              última: US$ {(uso.custo_usd ?? 0).toFixed(2)} · {Math.round(uso.segundos || 0)} s
            </span>
          )}
        </div>
        {versaoAtual && !rodando && (
          <p className="mb-1 px-1 text-[11px] text-zinc-500">o pedido vale para a versão {versaoAtual}, que está no preview</p>
        )}
        {anexos.length > 0 && (
          <div className="mb-1.5 flex flex-wrap items-center gap-1.5 px-1">
            {anexos.map((a) => (
              <span key={a} className="flex items-center gap-1 rounded-md border border-emerald-800 bg-emerald-950/40 px-2 py-0.5 text-[11px] text-emerald-200">
                <img src={`/api/projetos/${pid}/arquivo/midia/${encodeURIComponent(a)}`} alt="" className="h-5 w-5 rounded object-cover" />
                {a}
                <button onClick={() => setAnexos((x) => x.filter((y) => y !== a))} title="tirar do pedido"
                  className="text-emerald-400 hover:text-white">×</button>
              </span>
            ))}
          </div>
        )}
        <div className="flex gap-2">
          <label title="enviar uma imagem junto com o pedido (ou arraste para o chat)"
            className="grid shrink-0 cursor-pointer place-items-center self-end rounded-lg border border-zinc-700 px-2 py-2 text-[11px] text-zinc-400 hover:border-emerald-700 hover:text-emerald-200">
            <input type="file" accept="image/*" multiple className="hidden"
              onChange={(e) => { receberArquivos(e.target.files); e.target.value = ""; }} />
            <Ic.Midia t={16} />
          </label>
          <BotaoDitado
            aoTexto={(t) => setTexto((atual) => (atual.trim() ? atual.trimEnd() + " " : "") + t)}
            aoErro={(m) => setMsgs((ms) => ms.concat({ papel: "aviso", texto: m }))} />
          <textarea value={texto} onChange={(e) => setTexto(e.target.value)}
            onPaste={(e) => {
              const fs = Array.from(e.clipboardData?.files || []).filter((f) => f.type.startsWith("image/"));
              if (fs.length) { e.preventDefault(); receberArquivos(fs); }
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (rodando) mandarRecado(); else enviar(); }
            }}
            rows={2}
            placeholder={rodando ? "mande um recado: o editor lê no próximo passo, sem parar" : "o que você quer no vídeo?"}
            className="min-h-0 flex-1 resize-none rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-[12px] text-zinc-200 outline-none placeholder:text-zinc-600 focus:border-emerald-700" />
          {rodando && texto.trim() && (
            <button onClick={mandarRecado} aria-label="Mandar recado ao editor" data-recado
              title="Manda agora, sem parar a edição: o editor lê no próximo passo."
              className="shrink-0 self-end rounded-lg bg-emerald-700 px-3 py-2 text-[12px] font-medium text-white hover:bg-emerald-600">
              <Ic.Faisca className="h-4 w-4" />
            </button>
          )}
          {rodando ? (
            <button onClick={parar} disabled={parando} data-parar
              title="Para o editor e tudo o que ele estiver rodando. As versões já entregues ficam."
              className="shrink-0 self-end rounded-lg border border-red-800 bg-red-950/60 px-3 py-2 text-[11px] font-medium text-red-200 hover:bg-red-900/60 disabled:opacity-50">
              {parando ? "parando…" : "Parar"}
            </button>
          ) : (
            <button onClick={() => enviar()} disabled={!texto.trim()} aria-label="Enviar o pedido"
              className="shrink-0 self-end rounded-lg bg-emerald-700 px-3 py-2 text-[12px] font-medium text-white hover:bg-emerald-600 disabled:opacity-40">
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

function Status({ st, parando }) {
  return (
    <div className="flex items-center gap-2 px-1 py-0.5" data-status-agente>
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${parando ? "bg-red-400" : "animate-pulse bg-emerald-400"}`} />
      <p className="text-[11px] text-zinc-400">
        {parando ? "parando…" : (linhaDeStatus(st) || "trabalhando…")}
      </p>
    </div>
  );
}

/** A pergunta do agente, com as opções que ele ofereceu e um campo livre. */
export function Pergunta({ p, aoResponder }) {
  const [resp, setResp] = useState({});
  const [livre, setLivre] = useState({});
  const completa = p.perguntas.every((q) => (resp[q.question] ?? livre[q.question] ?? "").trim());
  return (
    <div className="rounded-lg border border-emerald-900/60 bg-emerald-950/30 p-3">
      {p.perguntas.map((q) => (
        <div key={q.question} className="mb-3 last:mb-2">
          {q.header && <p className="text-[11px] uppercase tracking-wide text-emerald-300">{q.header}</p>}
          <p className="mb-1.5 text-[12px] text-zinc-100">{q.question}</p>
          <div className="flex flex-wrap gap-1.5">
            {(q.options || []).map((o) => (
              <button key={o.label} title={o.description}
                onClick={() => setResp((r) => ({ ...r, [q.question]: o.label }))}
                className={`rounded-md border px-2 py-1 text-[11px]
                  ${resp[q.question] === o.label ? "border-emerald-400 bg-emerald-700/50 text-white" : "border-zinc-700 text-zinc-300 hover:border-emerald-700"}`}>
                {o.label}
              </button>
            ))}
          </div>
          <input value={livre[q.question] || ""}
            onChange={(e) => {
              setLivre((l) => ({ ...l, [q.question]: e.target.value }));
              setResp((r) => { const c = { ...r }; delete c[q.question]; return c; });
            }}
            placeholder="ou escreva a resposta"
            className="mt-1.5 w-full rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1 text-[11px] text-zinc-200 outline-none focus:border-emerald-700" />
        </div>
      ))}
      <button disabled={!completa}
        onClick={() => aoResponder(Object.fromEntries(
          p.perguntas.map((q) => [q.question, (resp[q.question] ?? livre[q.question] ?? "").trim()])))}
        className="rounded-md bg-emerald-700 px-3 py-1 text-[11px] font-medium text-white hover:bg-emerald-600 disabled:opacity-40">
        responder
      </button>
    </div>
  );
}

function fecharAberta(m) {
  const u = m[m.length - 1];
  return u?.aberta ? [...m.slice(0, -1), { ...u, aberta: false }] : m;
}

/** O histórico do disco (sessao.historico) -> mensagens da tela. */
export function paraTela(itens) {
  return itens
    .filter((x) => x.papel && x.papel !== "fim")
    .map((x) => {
      if (x.papel === "eu" || x.papel === "ia") return { papel: x.papel, texto: x.texto, anexos: x.anexos };
      if (x.papel === "pergunta") {
        return { papel: "etapa", texto: "perguntei: " + (x.perguntas || []).map((q) => q.question).join(" / ") };
      }
      return mensagemDoEvento({ ...x, tipo: x.papel }) || { papel: "etapa", texto: x.texto || "" };
    });
}

/** Os resultados de uma pesquisa, numerados: miniatura, título, veículo,
 *  data e link. "usar" manda "Usa a N" para o agente, que lembra a lista. */
export function Resultados({ m, aoEscolher, miniatura }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-2" data-resultados>
      {m.consulta && <p className="mb-1.5 px-1 text-[11px] text-zinc-500">pesquisa: {m.consulta}</p>}
      <ol className="space-y-1.5">
        {(m.itens || []).map((it) => {
          const img = it.miniatura_url || (it.miniatura && miniatura ? miniatura(it.miniatura) : null);
          return (
            <li key={it.n} className="flex gap-2 rounded-md border border-zinc-800 bg-zinc-950/60 p-1.5">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-emerald-800 text-[11px] font-semibold text-white">{it.n}</span>
              {img
                ? <img src={img} alt="" className="h-14 w-20 shrink-0 rounded object-cover" />
                : <div className="grid h-14 w-20 shrink-0 place-items-center rounded bg-zinc-800 text-[11px] text-zinc-500">sem imagem</div>}
              <div className="min-w-0 flex-1">
                <p className="line-clamp-2 text-[12px] leading-snug text-zinc-100">{it.titulo}</p>
                <p className="mt-0.5 text-[11px] text-zinc-400">
                  {it.veiculo}{it.data ? ` · ${it.data}` : ""}
                  {" · "}<a href={it.url} target="_blank" rel="noreferrer" className="text-emerald-300 underline">abrir</a>
                </p>
                {it.resumo && <p className="mt-0.5 line-clamp-2 text-[11px] text-zinc-500">{it.resumo}</p>}
              </div>
              {aoEscolher && (
                <button onClick={() => aoEscolher(it.n)} title={`pedir ao editor: usa a ${it.n}`}
                  className="self-center rounded-md border border-emerald-800 px-2 py-1 text-[11px] text-emerald-200 hover:bg-emerald-900/50">
                  usar
                </button>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function Mensagem({ m, aoEscolher, url, pid, api, aoContinuar }) {
  if (m.papel === "eu") {
    return (
      <div className="ml-6 rounded-lg rounded-br-sm bg-emerald-900/40 px-3 py-2 text-[12px] leading-relaxed text-emerald-100">
        {m.texto}
        {m.anexos?.length > 0 && <p className="mt-1 text-[11px] text-emerald-300/80">imagens enviadas: {m.anexos.join(", ")}</p>}
      </div>
    );
  }
  if (m.papel === "resultados") {
    return <Resultados m={m} aoEscolher={aoEscolher} miniatura={(n) => api.agenteMiniatura(pid, n)} />;
  }
  if (m.papel === "quadro" && m.arquivo) {
    return (
      <figure className="ml-6 w-fit rounded-lg border border-zinc-800 bg-zinc-900/60 p-1" data-quadro>
        <a href={url(m.arquivo)} target="_blank" rel="noreferrer">
          <img src={url(m.arquivo)} alt={m.texto} className="max-h-56 rounded" />
        </a>
        <figcaption className="px-1 pt-0.5 text-[11px] text-zinc-500">{m.texto}</figcaption>
      </figure>
    );
  }
  if (m.papel === "previa" && m.arquivo) {
    return (
      <figure className="ml-6 w-fit rounded-lg border border-zinc-800 bg-zinc-900/60 p-1" data-previa>
        <video src={url(m.arquivo)} controls muted playsInline className="max-h-64 rounded" />
        <figcaption className="px-1 pt-0.5 text-[11px] text-zinc-500">{m.texto}</figcaption>
      </figure>
    );
  }
  if (m.papel === "versao") {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-emerald-800 bg-emerald-950/40 px-2.5 py-1.5" data-versao-chat={m.versao}>
        <Ic.Ok className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
        <p className="flex-1 text-[12px] text-emerald-100">{m.texto}</p>
      </div>
    );
  }
  if (m.papel === "asset") {
    const img = m.arquivo && /\.(png|jpe?g|webp)$/i.test(m.arquivo);
    return (
      <div className="flex items-center gap-2 px-1 text-[11px] text-zinc-400">
        {img && <img src={url(m.arquivo)} alt="" className="h-10 w-10 rounded object-cover" />}
        <span>{m.texto}</span>
      </div>
    );
  }
  if (m.papel === "etapa") {
    return (
      <p className={`flex items-center gap-1.5 px-1 text-[11px] ${m.destaque ? "text-zinc-300" : "text-zinc-500"}`}>
        <span className={`h-1 w-1 rounded-full ${m.destaque ? "bg-emerald-500" : "bg-zinc-600"}`} />{m.texto}
      </p>
    );
  }
  if (m.papel === "bloqueado") {
    return (
      <p className="rounded-lg border border-zinc-700 bg-zinc-900/70 px-3 py-1.5 text-[11px] text-zinc-400" data-bloqueado>
        segurança: {m.texto}
      </p>
    );
  }
  if (m.papel === "erro") {
    return (
      <div className="rounded-lg border border-red-900/60 bg-red-950/40 px-3 py-2">
        <p className="text-[12px] leading-relaxed text-red-300">{m.texto}</p>
        {m.acao && <p className="mt-1 text-[11px] text-red-400/80">{m.acao}</p>}
        {/* queda que nao e rede nem chave: retoma do ultimo passo pronto */}
        {m.continuar && aoContinuar && (
          <button type="button" onClick={aoContinuar} data-acao="continuar"
            className="mt-2 rounded-md bg-emerald-500 px-3 py-1 text-[12px] font-medium text-zinc-950 transition hover:bg-emerald-400">
            Continuar
          </button>
        )}
      </div>
    );
  }
  if (m.papel === "aviso") {
    return <p className="rounded-lg border border-amber-900/60 bg-amber-950/30 px-3 py-2 text-[12px] text-amber-300">{m.texto}</p>;
  }
  return (
    <div className="text-[12px] leading-relaxed text-zinc-300" data-mensagem-ia>
      <TextoIA texto={m.texto || ""} />
      {m.aberta && <span className="ml-0.5 animate-pulse text-emerald-400">▍</span>}
    </div>
  );
}

/** Negrito, links e listas do texto do agente (markdown.js), sem HTML cru. */
function TextoIA({ texto }) {
  const ls = linhas(texto);
  return ls.map((l, i) => {
    const pedacos = fatiar(l.v).map((p, k) => {
      if (p.t === "negrito") return <strong key={k} className="text-zinc-100">{p.v}</strong>;
      if (p.t === "link") {
        return <a key={k} href={p.url} target="_blank" rel="noreferrer" className="break-all text-emerald-300 underline">{p.v}</a>;
      }
      return <span key={k}>{p.v}</span>;
    });
    return l.item
      ? <p key={i} className="flex gap-1.5 pl-1"><span className="text-zinc-600">•</span><span>{pedacos}</span></p>
      : <p key={i} className={l.v.trim() ? "" : "h-2"}>{pedacos}</p>;
  });
}
