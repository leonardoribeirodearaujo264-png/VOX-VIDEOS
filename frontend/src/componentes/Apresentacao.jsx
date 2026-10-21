import { useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { fatiarSSE } from "../aovivo.js";
import { formatarDuracao } from "../resumoProjeto.js";
import {
  AVISO_PREVIA, ESPERA_RECONEXAO_MS, aoPerderConexao, aplicarEvento, deveReconectar, estadoInicial, tituloDaFase,
} from "../apresentacao.js";

const CHAVE_CLIENTE = "vox.apresentacao.cliente";
const lerCliente = () => { try { return localStorage.getItem(CHAVE_CLIENTE) || ""; } catch { return ""; } };
const gravarCliente = (n) => { try { localStorage.setItem(CHAVE_CLIENTE, n); } catch { /* navegador sem armazenamento */ } };

/** Acompanha a edição da IA em /agente/ao-vivo. Conexão própria, separada do
 *  painel "Editar com IA": fechar a apresentação não para a rodada. */
function useEdicaoAoVivo(pid, tentativa) {
  const [estado, setEstado] = useState(estadoInicial);
  const atual = useRef(estado);
  useEffect(() => {
    if (!pid) return undefined;
    const ctl = new AbortController();
    let timer = null;
    // conexão já cancelada (troca de projeto, StrictMode, fechar a tela) não escreve mais no estado
    const mudar = (fn) => { if (ctl.signal.aborted) return; atual.current = fn(atual.current); setEstado(atual.current); };
    const ouvir = async () => {
      try {
        const resp = await fetch(`/api/projetos/${pid}/agente/ao-vivo`, { signal: ctl.signal });
        if (!resp.ok || !resp.body) throw new Error("sem conexão");
        const leitor = resp.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { done, value } = await leitor.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          const fatia = fatiarSSE(buf);
          buf = fatia.resto;
          for (const ev of fatia.eventos) mudar((e) => aplicarEvento(e, ev));
        }
        mudar(aoPerderConexao);
      } catch {
        if (ctl.signal.aborted) return;
        mudar(aoPerderConexao);
      }
      if (!ctl.signal.aborted && deveReconectar(atual.current.fase)) timer = setTimeout(ouvir, ESPERA_RECONEXAO_MS);
    };
    mudar(() => estadoInicial());
    ouvir();
    return () => { ctl.abort(); clearTimeout(timer); };
  }, [pid, tentativa]);
  return estado;
}

/** Tela cheia para mostrar ao cliente a edição acontecendo. Só leitura: não
 *  tem nenhum botão que altere o projeto. `resumo` vem de `resumirProjeto`. */
export default function Apresentacao({ projeto, resumo, aoFechar }) {
  const [tentativa, setTentativa] = useState(0);
  const [cliente, setCliente] = useState(lerCliente);
  const estado = useEdicaoAoVivo(projeto?.id, tentativa);
  const fechar = useRef(null);
  useEffect(() => { fechar.current?.focus(); }, []);

  const final = estado.fase === "terminou" || estado.fase === "cancelado";
  const viva = estado.fase === "ao-vivo" || estado.fase === "conectando" || estado.fase === "caiu";

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="apresentacao-titulo" data-apresentacao={estado.fase}
      className="fixed inset-0 z-50 flex flex-col bg-zinc-950 text-zinc-100">
      <header className="flex shrink-0 items-center gap-3 border-b border-zinc-800 px-5 py-3">
        <span data-aviso-previa className="shrink-0 whitespace-nowrap rounded-full border border-amber-600/70 bg-amber-950/40 px-3 py-1 text-[12px] font-semibold text-amber-200">
          {AVISO_PREVIA}
        </span>
        <label className="ml-2 flex min-w-0 items-center gap-2 text-[12px] text-zinc-500">
          <span className="shrink-0">Cliente</span>
          <input value={cliente} maxLength={60} placeholder="nome (opcional)"
            onChange={(e) => { setCliente(e.target.value); gravarCliente(e.target.value); }}
            className="w-44 min-w-0 rounded-r1 border border-zinc-800 bg-zinc-900 px-2 py-1 text-zinc-200 placeholder:text-zinc-600 focus:border-emerald-600 focus:outline-none" />
        </label>
        <div className="flex-1" />
        <button ref={fechar} type="button" onClick={aoFechar} title="Voltar ao editor (Esc)" aria-label="Fechar a apresentação"
          className="flex items-center gap-1.5 rounded-r1 border border-zinc-700 px-3 py-1.5 text-[12px] font-medium text-zinc-200 hover:bg-zinc-800">
          <Ic.Fechar t={13} /> Voltar ao editor
        </button>
      </header>

      <main className="mx-auto flex min-h-0 w-full max-w-3xl flex-1 flex-col gap-6 overflow-y-auto px-6 py-8 [&>*:first-child]:mt-auto [&>*:last-child]:mb-auto">
        <div>
          {cliente.trim() && <p className="mb-1 text-[13px] text-zinc-500">Proposta para {cliente.trim()}</p>}
          <h2 id="apresentacao-titulo" aria-live="polite" className="flex items-center gap-3 text-3xl font-semibold leading-tight">
            {viva && <span aria-hidden className="h-3 w-3 shrink-0 animate-pulse rounded-full bg-emerald-400" />}
            {tituloDaFase(estado)}
          </h2>
          {estado.pedido && <p className="mt-2 text-[14px] text-zinc-400">Pedido: {estado.pedido}</p>}
          {estado.fase === "vazio" && (
            <p className="mt-2 text-[14px] text-zinc-500">Nenhuma edição está rodando agora. Quando ela começar, aparece aqui sozinha.</p>
          )}
          {estado.fase === "caiu" && (
            <p className="mt-2 text-[14px] text-zinc-500">A conexão com o editor caiu. Tentando de novo em instantes.</p>
          )}
        </div>

        {estado.passos.length > 0 && (
          <ol aria-label="Passos da edição" className="space-y-2">
            {estado.passos.map((p, i) => (
              <li key={`${i}-${p}`} data-passo
                className={`flex items-start gap-2 text-[15px] ${i === estado.passos.length - 1 ? "text-zinc-100" : "text-zinc-500"}`}>
                <Ic.Ok t={15} className="mt-0.5 shrink-0 text-emerald-400" />
                <span className="min-w-0 break-words">{p}</span>
              </li>
            ))}
          </ol>
        )}

        {resumo && (
          <dl data-apresentacao-resumo className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Cartao rotulo="Duração final" valor={formatarDuracao(resumo.duracaoFinal)}
              nota={resumo.removido > 0.05 ? `de ${formatarDuracao(resumo.duracaoFonte)} no original` : "sem cortes"} />
            {resumo.serie && (
              <Cartao rotulo="Partes" valor={String(resumo.serie.partes.length)}
                nota={resumo.serie.partes.map((p) => `P${p.n} ${formatarDuracao(p.saida)}`).join(" · ")} />
            )}
            <Cartao rotulo="Legenda" valor={resumo.legenda.palavras > 0 && resumo.legenda.ativa ? "Ligada" : "Desligada"}
              nota={resumo.legenda.palavras > 0 ? `${resumo.legenda.palavras} palavras` : "sem transcrição"} />
          </dl>
        )}

        {final && (
          <div>
            <button type="button" onClick={() => setTentativa((n) => n + 1)}
              className="rounded-r1 border border-zinc-700 px-3 py-1.5 text-[12px] text-zinc-300 hover:bg-zinc-800">
              Acompanhar uma nova edição
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

function Cartao({ rotulo, valor, nota }) {
  return (
    <div className="rounded-r2 border border-zinc-800 bg-zinc-900/60 p-4">
      <dt className="text-[11px] font-semibold uppercase tracking-[.14em] text-zinc-500">{rotulo}</dt>
      <dd className="mt-1 text-2xl font-semibold text-zinc-100">{valor}</dd>
      {nota && <dd className="mt-0.5 text-[12px] text-zinc-500">{nota}</dd>}
    </div>
  );
}
