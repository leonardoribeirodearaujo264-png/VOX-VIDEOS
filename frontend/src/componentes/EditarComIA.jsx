import { useCallback, useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { fatiarSSE, fundirPatch, linhaDeStatus } from "../aovivo.js";
import { fatiar, linhas } from "../markdown.js";

/**
 * Editar com IA — o agente de edição (powered by Claude).
 *
 * Diferente do chat Rápido, aqui quem decide é um agente que pesquisa na
 * internet, baixa imagem, usa skills e ajudantes, e pode PERGUNTAR antes de
 * seguir. O contrato com o App é o mesmo do PainelChat: cada ação chega por
 * SSE com o patch, entra na tela sem recarregar e marcada `semHistorico`; no
 * desfecho a rodada inteira vira UM passo de desfazer.
 *
 * Eventos próprios desta tela:
 *  - `pergunta`: o agente parou e quer uma resposta. Mostramos as opções e
 *    devolvemos por POST /responder; o stream continua aberto.
 *  - `cancelado` com `projeto`: no agente, parar é VOLTAR. O backend restaura
 *    o project.json de antes e manda o projeto restaurado; aplicamos inteiro
 *    e NÃO registramos na pilha, porque o estado é o mesmo de antes.
 */

const SUGESTOES = [
  "Edita esse vídeo no automático",
  "Pesquisa uma notícia sobre o assunto e coloca a manchete quando eu falar dele",
  "Coloca o calendário 3D quando eu falar a data",
  "Deixa a legenda amarela e corta os silêncios",
];

const PACIENCIA_CANCELAR_MS = 25000;

export default function EditarComIA({
  projeto, api, tempoAtual, aoAplicarProjeto, aoDesfazer, aoTarefa, aoConfigurar,
}) {
  const [estado, setEstado] = useState(null);     // /api/agente/estado
  const [msgs, setMsgs] = useState([]);
  const [texto, setTexto] = useState("");
  const [rodando, setRodando] = useState(false);
  const [parando, setParando] = useState(false);
  const [status, setStatus] = useState(null);
  const [uso, setUso] = useState(null);
  const [estimativa, setEstimativa] = useState(null);
  const [teto, setTeto] = useState(2);
  const [pergunta, setPergunta] = useState(null);
  const fim = useRef(null);
  const projetoRef = useRef(projeto);
  useEffect(() => { projetoRef.current = projeto; }, [projeto]);
  const rodada = useRef(null);

  useEffect(() => {
    api.agenteEstado().then((e) => { setEstado(e); if (e?.teto_usd) setTeto(e.teto_usd); })
      .catch((e) => setEstado({ pronto: false, motivo: "não consegui falar com o editor: " + e.message }));
  }, [api]);

  useEffect(() => {
    if (!projeto?.id) return;
    api.agenteHistorico(projeto.id)
      .then((d) => setMsgs(paraTela(d.mensagens || [])))
      .catch(() => { });
  }, [projeto?.id, api]);

  // estimativa de custo enquanto a pessoa digita (com atraso para não
  // bater no backend a cada tecla)
  useEffect(() => {
    if (!projeto?.id) return;
    const t = setTimeout(() => {
      api.agenteEstimativa(projeto.id, texto).then(setEstimativa).catch(() => { });
    }, 400);
    return () => clearTimeout(t);
  }, [projeto?.id, texto, api]);

  useEffect(() => () => {
    const r = rodada.current;
    if (r) { clearTimeout(r.relogio); r.corte.abort(); }
  }, [projeto?.id]);

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, status, pergunta]);

  const novaRodada = useCallback(() => {
    rodada.current = {
      id: null, corte: new AbortController(), mudou: false, acumulado: {},
      projetoFinal: null, cancelada: false, restaurada: false, fechada: false, relogio: null,
    };
    return rodada.current;
  }, []);

  const aplicarAoVivo = useCallback((x, { completo = false } = {}) => {
    const r = rodada.current;
    if (!r) return;
    r.mudou = true;
    if (completo) r.projetoFinal = x;
    else r.acumulado = fundirPatch(r.acumulado, x);
    aoAplicarProjeto(x, { rodada: r.id, semHistorico: true, completo });
  }, [aoAplicarProjeto]);

  const fecharRodada = useCallback(() => {
    const r = rodada.current;
    if (!r || !r.mudou || r.fechada) return;
    r.fechada = true;
    if (r.restaurada) return;            // voltou ao estado de antes: nada a registrar
    const completo = !!r.projetoFinal;
    const x = completo ? r.projetoFinal : r.acumulado;
    if (x && Object.keys(x).length) {
      aoAplicarProjeto(x, { rodada: r.id, semHistorico: false, fimDaRodada: true, completo });
    }
  }, [aoAplicarProjeto]);

  const lerStream = useCallback(async (corpo) => {
    const r = rodada.current;
    const resp = await fetch(`/api/projetos/${projetoRef.current.id}/agente`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ...corpo, tempo: tempoAtual, teto_usd: teto }),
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
        if (ev.tipo === "rodada") {
          r.id = ev.id;
        } else if (ev.tipo === "texto") {
          setStatus(null);
          setMsgs((m) => {
            const u = m[m.length - 1];
            if (u?.papel === "ia" && u.aberta) {
              return [...m.slice(0, -1), { ...u, texto: u.texto + ev.delta }];
            }
            return [...m, { papel: "ia", texto: ev.delta, aberta: true }];
          });
        } else if (ev.tipo === "etapa" || ev.tipo === "pensando") {
          setStatus({ rotulo: ev.rotulo });
          if (ev.tipo === "etapa") {
            setMsgs((m) => fecharAberta(m).concat({ papel: "etapa", texto: ev.rotulo }));
          }
        } else if (ev.tipo === "acao") {
          setMsgs((m) => fecharAberta(m).concat({
            papel: "acao", ferramenta: ev.ferramenta, resumo: ev.resumo,
            rotulo: ev.rotulo, areas: ev.areas || [], imagem: ev.imagem || null,
          }));
          if (ev.patch && Object.keys(ev.patch).length) {
            aplicarAoVivo(ev.patch);
            if (ev.projeto) r.projetoFinal = ev.projeto;
          } else if (ev.projeto) {
            aplicarAoVivo(ev.projeto, { completo: true });
          }
          if (ev.tarefa) aoTarefa?.(ev.tarefa, ev.ferramenta);
        } else if (ev.tipo === "resultados") {
          // cards numerados da pesquisa: a pessoa escolhe pelo numero ou pelo botao
          setMsgs((m) => fecharAberta(m).concat({
            papel: "resultados", consulta: ev.consulta, itens: ev.itens || [],
          }));
        } else if (ev.tipo === "quadro") {
          // um quadro do video depois de cada mudanca visual
          setMsgs((m) => fecharAberta(m).concat({
            papel: "quadro", url: ev.url, t: ev.t, ferramenta: ev.ferramenta,
          }));
        } else if (ev.tipo === "pergunta") {
          setStatus(null);
          setPergunta({ perguntas: ev.perguntas || [], respostas: {} });
        } else if (ev.tipo === "aviso") {
          setMsgs((m) => fecharAberta(m).concat({ papel: "aviso", texto: ev.texto }));
        } else if (ev.tipo === "erro") {
          setMsgs((m) => fecharAberta(m).concat({ papel: "erro", texto: ev.texto, acao: ev.acao }));
        } else if (ev.tipo === "cancelado") {
          r.cancelada = true;
          terminou = true;
          setPergunta(null);
          setStatus(null);
          if (ev.projeto) {
            r.restaurada = true;
            aplicarAoVivo(ev.projeto, { completo: true });
          }
          setMsgs((m) => fecharAberta(m).concat({
            papel: "aviso",
            texto: ev.desfeitas
              ? `Parei a seu pedido e voltei o vídeo como estava (${ev.desfeitas} ação(ões) desfeitas).`
              : "Parei a seu pedido. Nada foi mudado.",
          }));
        } else if (ev.tipo === "fim") {
          terminou = true;
          setStatus(null);
          setPergunta(null);
          setMsgs((m) => fecharAberta(m));
          if (ev.uso) setUso(ev.uso);
          if (ev.projeto && !r.cancelada) aplicarAoVivo(ev.projeto, { completo: true });
        }
      }
    }
    // O stream fechou sem `fim` nem `cancelado`: a conexão caiu. O backend
    // interrompe a rodada quando perde o ouvinte, então nada mais vai
    // acontecer — e a pessoa precisa saber disso, não ver um painel mudo.
    if (!terminou && !r.cancelada) {
      setPergunta(null);
      setMsgs((m) => fecharAberta(m).concat({
        papel: "erro",
        texto: "A conexão com o editor caiu antes do fim da rodada. O que já foi feito ficou na timeline; Ctrl+Z desfaz.",
        acao: "Confira se o VOX continua aberto e peça de novo.",
      }));
    }
  }, [tempoAtual, teto, aplicarAoVivo, aoTarefa]);

  // imagens arrastadas para o chat: sobem para midia/ na hora (alvo
  // "agente": nao mexem no projeto) e seguem no proximo pedido como anexos
  const [anexos, setAnexos] = useState([]);
  const [arrastando, setArrastando] = useState(false);
  const receberArquivos = useCallback(async (lista) => {
    const pid = projetoRef.current?.id;
    if (!pid) return;
    for (const f of Array.from(lista || [])) {
      if (!f.type.startsWith("image/")) {
        setMsgs((m) => m.concat({ papel: "aviso", texto: `${f.name} não é imagem: só imagens entram pelo chat.` }));
        continue;
      }
      try {
        const r = await api.enviarMidia(pid, "agente", f);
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
    setStatus({ rotulo: "chamando o agente" });
    const r = novaRodada();
    try {
      await lerStream({ texto: t, anexos: anexosDoPedido });
    } catch (e) {
      if (e.name !== "AbortError") {
        setMsgs((m) => fecharAberta(m).concat({ papel: "erro", texto: e.message }));
      }
    } finally {
      clearTimeout(r.relogio);
      fecharRodada();
      setStatus(null);
      setParando(false);
      setRodando(false);
      setPergunta(null);
    }
  }, [texto, rodando, estado, novaRodada, lerStream, fecharRodada, anexos]);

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
      setMsgs((m) => m.concat({
        papel: "eu", texto: Object.values(respostas).join(" · "),
      }));
      setPergunta(null);
      setStatus({ rotulo: "continuando" });
    } catch (e) {
      setMsgs((m) => m.concat({ papel: "erro", texto: "não consegui responder: " + e.message }));
    }
  }, [api]);

  if (!projeto) {
    return <Vazio>Abra um projeto para editar com IA.</Vazio>;
  }

  return (
    <div className={`relative flex h-full min-h-0 flex-col ${arrastando ? "ring-2 ring-inset ring-violet-500" : ""}`}
      onDragOver={(e) => { if (e.dataTransfer?.types?.includes("Files")) { e.preventDefault(); setArrastando(true); } }}
      onDragLeave={() => setArrastando(false)}
      onDrop={(e) => { e.preventDefault(); setArrastando(false); receberArquivos(e.dataTransfer.files); }}>
      {arrastando && (
        <div className="pointer-events-none absolute inset-0 z-10 grid place-items-center bg-violet-950/70">
          <p className="rounded-lg border border-violet-500 bg-zinc-950/90 px-4 py-2 text-[12px] text-violet-100">
            solte a imagem aqui: ela entra no projeto e vai junto com o seu pedido
          </p>
        </div>
      )}
      <header className="flex items-center gap-2 border-b border-zinc-800 px-3 py-2">
        <Ic.Faisca className="h-4 w-4 text-violet-300" />
        <div className="min-w-0 flex-1">
          <p className="text-[13px] font-semibold text-zinc-100">Editar com IA</p>
          <p className="text-[10px] text-zinc-500">powered by Claude</p>
        </div>
        {estado && (
          <span title={estado.pronto ? `modelo ${estado.modelo}` : estado.motivo}
            className={`rounded-full border px-2 py-0.5 text-[10px]
              ${estado.pronto
                ? "border-emerald-800 text-emerald-300"
                : "border-amber-800 text-amber-300"}`}>
            {estado.pronto ? "pronto" : "sem chave"}
          </span>
        )}
      </header>

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        {estado && !estado.pronto && (
          <div className="rounded-lg border border-amber-900/60 bg-amber-950/30 px-3 py-2">
            <p className="text-[12px] text-amber-200">{estado.motivo}</p>
            {estado.codigo === "sem_chave" && (
              <button onClick={aoConfigurar}
                className="mt-1.5 rounded-md border border-amber-700 px-2 py-1 text-[11px]
                  text-amber-200 hover:bg-amber-900/40">
                abrir a Configuração
              </button>
            )}
          </div>
        )}

        {!msgs.length && (
          <>
            <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
              Diga o que quer no vídeo. O agente lê a transcrição, pesquisa na
              internet se precisar, baixa imagens, usa os elementos 3D e aplica
              tudo — você vê cada passo aqui e na timeline. Parar no meio volta o
              vídeo como estava.
            </p>
            <div className="space-y-1.5">
              {SUGESTOES.map((s) => (
                <button key={s} onClick={() => enviar(s)}
                  className="block w-full rounded-lg border border-zinc-800 bg-zinc-900/60
                    px-3 py-2 text-left text-[12px] text-zinc-300
                    hover:border-violet-800 hover:bg-zinc-800/60">
                  {s}
                </button>
              ))}
            </div>
          </>
        )}

        {msgs.map((m, i) => <Mensagem key={i} m={m} aoEscolher={(n) => enviar(`Usa a ${n}`)} />)}

        {pergunta && <Pergunta p={pergunta} aoResponder={responder} />}

        {rodando && !pergunta && <Status st={status} parando={parando} />}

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

      <div className="shrink-0 border-t border-zinc-800 p-2">
        <div className="mb-1.5 flex items-center gap-2 px-1 text-[10px] text-zinc-500">
          {estimativa && (
            <span title={estimativa.aviso}>
              estimativa: US$ {estimativa.minimo_usd.toFixed(2)}–{estimativa.maximo_usd.toFixed(2)}
              {" "}(≈ R$ {estimativa.minimo_brl.toFixed(2)}–{estimativa.maximo_brl.toFixed(2)})
            </span>
          )}
          <span className="flex-1" />
          <label className="flex items-center gap-1">
            teto US$
            <input type="number" min="0.5" max="50" step="0.5" value={teto}
              onChange={(e) => setTeto(Number(e.target.value) || 2)}
              className="w-14 rounded border border-zinc-700 bg-zinc-950 px-1 py-0.5
                text-right text-[10px] text-zinc-300" />
          </label>
          {uso && (
            <span title={`${uso.turnos} turnos · ${uso.segundos}s`}>
              última: US$ {(uso.custo_usd ?? 0).toFixed(3)} · {uso.acoes} ação(ões)
            </span>
          )}
        </div>
        {anexos.length > 0 && (
          <div className="mb-1.5 flex flex-wrap items-center gap-1.5 px-1">
            {anexos.map((a) => (
              <span key={a} className="flex items-center gap-1 rounded-md border border-violet-800 bg-violet-950/40 px-2 py-0.5 text-[10px] text-violet-200">
                <img src={`/api/projetos/${projeto.id}/arquivo/midia/${encodeURIComponent(a)}`} alt=""
                  className="h-5 w-5 rounded object-cover" />
                {a}
                <button onClick={() => setAnexos((x) => x.filter((y) => y !== a))} title="tirar do pedido"
                  className="text-violet-400 hover:text-white">×</button>
              </span>
            ))}
            <span className="text-[10px] text-zinc-500">vai junto com o próximo pedido</span>
          </div>
        )}
        <div className="flex gap-2">
          <label title="enviar uma imagem para o projeto (ou arraste para o chat)"
            className="grid shrink-0 cursor-pointer place-items-center self-end rounded-lg border border-zinc-700 px-2 py-2 text-[11px] text-zinc-400 hover:border-violet-700 hover:text-violet-200">
            <input type="file" accept="image/*" multiple className="hidden"
              onChange={(e) => { receberArquivos(e.target.files); e.target.value = ""; }} />
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="8.5" cy="10" r="1.6" />
              <path d="M21 16l-5.5-5.5L8 18" />
            </svg>
          </label>
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onPaste={(e) => {
              const fs = Array.from(e.clipboardData?.files || []).filter((f) => f.type.startsWith("image/"));
              if (fs.length) { e.preventDefault(); receberArquivos(fs); }
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); enviar(); }
            }}
            rows={2}
            placeholder="o que você quer que o agente faça no vídeo?"
            readOnly={rodando}
            className={`min-h-0 flex-1 resize-none rounded-lg border border-zinc-700
              bg-zinc-950 px-3 py-2 text-[12px] text-zinc-200 outline-none
              placeholder:text-zinc-600 focus:border-violet-700
              ${rodando ? "opacity-50" : ""}`}
          />
          {rodando ? (
            <button onClick={parar} disabled={parando}
              title="Para o agente e volta o vídeo como estava antes do pedido."
              className="shrink-0 self-end rounded-lg border border-red-800
                bg-red-950/60 px-3 py-2 text-[11px] font-medium text-red-200
                hover:bg-red-900/60 disabled:opacity-50">
              {parando ? "parando…" : "Parar"}
            </button>
          ) : (
            <button onClick={() => enviar()} disabled={!texto.trim()}
              className="shrink-0 self-end rounded-lg bg-violet-700 px-3 py-2
                text-[12px] font-medium text-white hover:bg-violet-600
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

function Status({ st, parando }) {
  return (
    <div className="flex items-center gap-2 px-1 py-0.5">
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full
        ${parando ? "bg-red-400" : "animate-pulse bg-violet-400"}`} />
      <p className="text-[11px] text-zinc-400">
        {parando ? "parando e voltando o vídeo…" : (linhaDeStatus(st) || "trabalhando…")}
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
    <div className="rounded-lg border border-violet-900/60 bg-violet-950/30 p-3">
      {p.perguntas.map((q) => (
        <div key={q.question} className="mb-3 last:mb-2">
          {q.header && <p className="text-[10px] uppercase tracking-wide text-violet-300">{q.header}</p>}
          <p className="mb-1.5 text-[12px] text-zinc-100">{q.question}</p>
          <div className="flex flex-wrap gap-1.5">
            {(q.options || []).map((o) => (
              <button key={o.label} title={o.description}
                onClick={() => setResp((r) => ({ ...r, [q.question]: o.label }))}
                className={`rounded-md border px-2 py-1 text-[11px]
                  ${resp[q.question] === o.label
                    ? "border-violet-400 bg-violet-700/50 text-white"
                    : "border-zinc-700 text-zinc-300 hover:border-violet-700"}`}>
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
            className="mt-1.5 w-full rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1
              text-[11px] text-zinc-200 outline-none focus:border-violet-700" />
        </div>
      ))}
      <button disabled={!completa}
        onClick={() => aoResponder(Object.fromEntries(
          p.perguntas.map((q) => [q.question, (resp[q.question] ?? livre[q.question] ?? "").trim()])))}
        className="rounded-md bg-violet-700 px-3 py-1 text-[11px] font-medium text-white
          hover:bg-violet-600 disabled:opacity-40">
        responder
      </button>
    </div>
  );
}

function fecharAberta(m) {
  const u = m[m.length - 1];
  return u?.aberta ? [...m.slice(0, -1), { ...u, aberta: false }] : m;
}

/** O histórico do disco (sessao.historico) já vem no formato da tela. */
function paraTela(itens) {
  return itens
    .filter((x) => x.papel && x.papel !== "fim")
    .map((x) => x.papel === "pergunta"
      ? { papel: "etapa", texto: "perguntei: " + (x.perguntas || []).map((q) => q.question).join(" / ") }
      : x);
}

/** Os resultados de uma pesquisa, numerados: miniatura, título, veículo,
 *  data e link. "usar" manda "Usa a N" para o agente, que lembra a lista. */
export function Resultados({ m, aoEscolher }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-2" data-resultados>
      {m.consulta && <p className="mb-1.5 px-1 text-[10px] text-zinc-500">pesquisa: {m.consulta}</p>}
      <ol className="space-y-1.5">
        {(m.itens || []).map((it) => (
          <li key={it.n} className="flex gap-2 rounded-md border border-zinc-800 bg-zinc-950/60 p-1.5">
            <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-violet-800 text-[11px] font-semibold text-white">{it.n}</span>
            {it.miniatura_url
              ? <img src={it.miniatura_url} alt="" className="h-14 w-20 shrink-0 rounded object-cover" />
              : <div className="grid h-14 w-20 shrink-0 place-items-center rounded bg-zinc-800 text-[9px] text-zinc-500">sem imagem</div>}
            <div className="min-w-0 flex-1">
              <p className="line-clamp-2 text-[12px] leading-snug text-zinc-100">{it.titulo}</p>
              <p className="mt-0.5 text-[10px] text-zinc-400">
                {it.veiculo}{it.data ? ` · ${it.data}` : ""}
                {" · "}<a href={it.url} target="_blank" rel="noreferrer" className="text-violet-300 underline">abrir</a>
              </p>
              {it.resumo && <p className="mt-0.5 line-clamp-2 text-[10px] text-zinc-500">{it.resumo}</p>}
            </div>
            {aoEscolher && (
              <button onClick={() => aoEscolher(it.n)} title={`pedir ao agente: usa a ${it.n}`}
                className="self-center rounded-md border border-violet-800 px-2 py-1 text-[10px] text-violet-200 hover:bg-violet-900/50">
                usar
              </button>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

function Mensagem({ m, aoEscolher }) {
  if (m.papel === "eu") {
    return (
      <div className="ml-6 rounded-lg rounded-br-sm bg-violet-900/40 px-3 py-2
        text-[12px] leading-relaxed text-violet-100">
        {m.texto}
        {m.anexos?.length > 0 && (
          <p className="mt-1 text-[10px] text-violet-300/80">imagens enviadas: {m.anexos.join(", ")}</p>
        )}
      </div>
    );
  }
  if (m.papel === "resultados") return <Resultados m={m} aoEscolher={aoEscolher} />;
  if (m.papel === "quadro") {
    return (
      <figure className="ml-6 w-fit rounded-lg border border-zinc-800 bg-zinc-900/60 p-1" data-quadro>
        <img src={m.url} alt={`quadro em ${m.t}s`} className="max-h-48 rounded" />
        <figcaption className="px-1 pt-0.5 text-[10px] text-zinc-500">como ficou em {Number(m.t).toFixed(1)}s</figcaption>
      </figure>
    );
  }
  if (m.papel === "etapa") {
    return (
      <p className="flex items-center gap-1.5 px-1 text-[11px] text-zinc-500">
        <span className="h-1 w-1 rounded-full bg-zinc-600" />{m.texto}
      </p>
    );
  }
  if (m.papel === "acao") {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-zinc-800
        bg-zinc-900/70 px-2.5 py-1.5">
        <Ic.Ok className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
        <div className="min-w-0 flex-1">
          <p className="text-[12px] leading-snug text-zinc-200">{m.rotulo || m.ferramenta}</p>
          {m.resumo && <p className="text-[11px] leading-snug text-zinc-400">{m.resumo}</p>}
          {m.imagem && <img src={m.imagem} alt="" className="mt-1 max-h-40 rounded border border-zinc-800" />}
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
    <div className="text-[12px] leading-relaxed text-zinc-300" data-mensagem-ia>
      <TextoIA texto={m.texto} />
      {m.aberta && <span className="ml-0.5 animate-pulse text-violet-400">▍</span>}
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
        return <a key={k} href={p.url} target="_blank" rel="noreferrer"
          className="break-all text-violet-300 underline">{p.v}</a>;
      }
      return <span key={k}>{p.v}</span>;
    });
    return l.item
      ? <p key={i} className="flex gap-1.5 pl-1"><span className="text-zinc-600">•</span><span>{pedacos}</span></p>
      : <p key={i} className={l.v.trim() ? "" : "h-2"}>{pedacos}</p>;
  });
}
