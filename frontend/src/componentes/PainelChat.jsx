import { useCallback, useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import * as Cortes from "../cortes.js";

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
 */

const SUGESTOES = [
  "Edita esse vídeo no automático",
  "Remove os silêncios",
  "Deixa a legenda mais chamativa",
  "Coloca elementos gráficos onde fizer sentido",
  "Desfoca o fundo",
];

export default function PainelChat({
  projeto, api, tempoAtual, aoAplicarProjeto, aoDesfazer,
}) {
  const [msgs, setMsgs] = useState([]);
  const [texto, setTexto] = useState("");
  const [rodando, setRodando] = useState(false);
  const [uso, setUso] = useState(null);
  const fim = useRef(null);

  // O espelho do projeto é atualizado num efeito, NUNCA durante o render.
  // Escrever ref no corpo do componente já causou bug neste projeto antes
  // (os botões de desfazer congelaram): o React pode renderizar sem commitar,
  // e o ref fica adiantado em relação ao que está na tela.
  const projetoRef = useRef(projeto);
  useEffect(() => { projetoRef.current = projeto; }, [projeto]);

  useEffect(() => {
    if (!projeto?.id) return;
    api.chatHistorico(projeto.id)
      .then((d) => setMsgs(paraTela(d.mensagens || [])))
      .catch(() => { });
  }, [projeto?.id, api]);

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs]);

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
      const total = lista.reduce((s, [a, b]) => s + (b - a), 0);
      if (dur && total / dur < 0.25) {
        throw new Error(
          `recusei: sobrariam só ${Math.round(100 * total / dur)}% do vídeo`);
      }
      const cortes = lista.map(([a, b], i) => ({
        id: `ia${i}`, inicio: +a.toFixed(3), fim: +b.toFixed(3), ativo: true,
      }));
      aoAplicarProjeto({ cortes });
      return `${cortes.length} trecho(s) mantidos, ${total.toFixed(1)}s de ${dur.toFixed(1)}s`;
    }
    if (nome === "dividir_em") {
      const t = Number(args.tempo);
      if (!Number.isFinite(t) || t <= 0 || t >= dur) {
        throw new Error(`tempo ${args.tempo} fora do vídeo (0 a ${dur.toFixed(1)}s)`);
      }
      const cortes = Cortes.dividir(atuais, dur, t);
      aoAplicarProjeto({ cortes });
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
      aoAplicarProjeto({ cortes });
      return `trecho ${args.id} removido (${cortes.length} restantes)`;
    }
    throw new Error(`ferramenta '${nome}' não existe no navegador`);
  }, [aoAplicarProjeto]);

  /** Uma ida e volta. Devolve o próximo corpo quando o laço precisa seguir. */
  const umaRodada = useCallback(async (corpo) => {
    const r = await fetch(`/api/projetos/${projetoRef.current.id}/chat`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ...corpo, tempo: tempoAtual }),
    });
    if (!r.ok || !r.body) throw new Error("não consegui falar com o editor");

    const leitor = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    let pendente = null;

    while (true) {
      const { done, value } = await leitor.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const partes = buf.split("\n\n");
      buf = partes.pop() || "";
      for (const bruto of partes) {
        const linha = bruto.split("\n").find((l) => l.startsWith("data:"));
        if (!linha) continue;
        let ev;
        try { ev = JSON.parse(linha.slice(5)); } catch { continue; }

        if (ev.tipo === "texto") {
          setMsgs((m) => {
            const u = m[m.length - 1];
            if (u?.papel === "ia" && u.aberta) {
              return [...m.slice(0, -1), { ...u, texto: u.texto + ev.delta }];
            }
            return [...m, { papel: "ia", texto: ev.delta, aberta: true }];
          });
        } else if (ev.tipo === "acao") {
          setMsgs((m) => fecharAberta(m).concat({
            papel: "acao", ferramenta: ev.ferramenta, resumo: ev.resumo,
          }));
          if (ev.projeto) aoAplicarProjeto(ev.projeto, { completo: true });
        } else if (ev.tipo === "aguardando_navegador") {
          pendente = ev;
        } else if (ev.tipo === "aviso") {
          setMsgs((m) => fecharAberta(m).concat({ papel: "aviso", texto: ev.texto }));
        } else if (ev.tipo === "erro") {
          setMsgs((m) => fecharAberta(m).concat({
            papel: "erro", texto: ev.texto, acao: ev.acao,
          }));
        } else if (ev.tipo === "fim") {
          setMsgs((m) => fecharAberta(m));
          setUso(ev.uso);
          if (ev.projeto) aoAplicarProjeto(ev.projeto, { completo: true });
        }
      }
    }

    // o laço do backend parou esperando o navegador: executa aqui e devolve
    if (!pendente) return null;
    const resultados = [...(pendente.ja_resolvidos || [])];
    for (const pd of pendente.pedidos) {
      try {
        const saida = executarLocal(pd.ferramenta, pd.args || {});
        resultados.push({ id: pd.id, conteudo: saida, erro: false });
        setMsgs((m) => m.concat({
          papel: "acao", ferramenta: pd.ferramenta, resumo: saida,
        }));
      } catch (e) {
        // o erro volta PARA A IA corrigir, não vira mensagem de erro na tela
        resultados.push({ id: pd.id, conteudo: `ERRO: ${e.message}`, erro: true });
      }
    }
    return { resultados };
  }, [tempoAtual, executarLocal, aoAplicarProjeto]);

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
    try {
      await conversar({ texto: t });
    } catch (e) {
      setMsgs((m) => fecharAberta(m).concat({ papel: "erro", texto: e.message }));
    } finally {
      setRodando(false);
    }
  }, [texto, rodando, conversar]);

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
              no preview. Dá para desfazer tudo com Ctrl+Z.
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

        {msgs.map((m, i) => <Mensagem key={i} m={m} aoDesfazer={aoDesfazer} />)}
        {rodando && (
          <p className="px-1 text-[11px] text-zinc-500">
            <span className="inline-block animate-pulse">editando…</span>
          </p>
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
            disabled={rodando}
            className="min-h-0 flex-1 resize-none rounded-lg border border-zinc-700
              bg-zinc-950 px-3 py-2 text-[12px] text-zinc-200 outline-none
              placeholder:text-zinc-600 focus:border-emerald-700 disabled:opacity-50"
          />
          <button onClick={() => enviar()} disabled={rodando || !texto.trim()}
            className="shrink-0 self-end rounded-lg bg-emerald-700 px-3 py-2
              text-[12px] font-medium text-white hover:bg-emerald-600
              disabled:opacity-40">
            <Ic.Faisca className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ peças --
function Vazio({ children }) {
  return <p className="p-4 text-[12px] text-zinc-500">{children}</p>;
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
        out.push({ papel: "acao", ferramenta: b.name, resumo: "" });
      }
    }
  }
  return out;
}

function Mensagem({ m, aoDesfazer }) {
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
          <p className="font-mono text-[10px] text-zinc-500">{m.ferramenta}</p>
          {m.resumo && (
            <p className="text-[12px] leading-snug text-zinc-300">{m.resumo}</p>
          )}
        </div>
        <button onClick={aoDesfazer} title="desfazer esta ação (Ctrl+Z)"
          className="shrink-0 rounded p-1 text-zinc-600 hover:text-zinc-300">
          <Ic.Desfazer className="h-3.5 w-3.5" />
        </button>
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
