import { useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { Estado } from "../ui.jsx";

/** Tela de inicio: os projetos em cards (miniatura, nome, duracao, data,
 *  modelo, exportado) e a entrada de um video novo. Aparece sem projeto
 *  aberto; o trilho do editor tem "Projetos" para voltar aqui. */
export default function TelaInicio({ lista, carregando, erro, aoAbrir, aoImportar, aoApagar, importando,
  urlCapa, aoTentarDeNovo }) {
  const entrada = useRef(null);
  const [sobre, setSobre] = useState(false);
  const ordenada = [...(lista || [])].sort((a, b) => ((a.atualizado_em || a.criado_em) < (b.atualizado_em || b.criado_em) ? 1 : -1));

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-6" data-tela="inicio">
      <div className="mb-4 flex items-center gap-3">
        <h1 className="text-[20px] font-bold text-zinc-100">Seus projetos</h1>
        <span className="text-[11px] text-zinc-500">{lista?.length ? `${lista.length} projeto${lista.length === 1 ? "" : "s"}` : ""}</span>
      </div>

      {erro && (
        <Estado tipo="erro" titulo="Não consegui listar os projetos" acao="Tentar de novo" aoAcao={aoTentarDeNovo} className="mb-4">
          {erro}
        </Estado>
      )}

      <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
        <div onDragOver={(e) => { e.preventDefault(); setSobre(true); }}
          onDragLeave={() => setSobre(false)}
          onDrop={(e) => { e.preventDefault(); setSobre(false); aoImportar(e.dataTransfer.files?.[0]); }}
          onClick={() => !importando && entrada.current?.click()}
          className={`flex min-h-[220px] cursor-pointer flex-col items-center justify-center gap-2 rounded-r2 border border-dashed p-4 text-center transition
            ${sobre ? "border-emerald-400 bg-emerald-500/10" : "border-zinc-700 bg-zinc-900/40 hover:border-zinc-500"}`}
          data-novo-projeto>
          <span className="grid h-10 w-10 place-items-center rounded-full bg-emerald-500/15 text-emerald-300"><Ic.Mais t={20} /></span>
          <p className="text-[13px] font-semibold text-zinc-100">{importando ? "importando…" : "Novo projeto"}</p>
          <p className="text-[11px] text-zinc-500">Arraste um vídeo ou clique para escolher<br />MP4, MOV, MKV</p>
          <input ref={entrada} type="file" accept="video/*" className="hidden"
            onChange={(e) => { aoImportar(e.target.files?.[0]); e.target.value = ""; }} />
        </div>

        {carregando && !lista?.length && (
          <Estado tipo="carregando" titulo="Lendo os projetos…" />
        )}

        {ordenada.map((p) => (
          <article key={p.id} data-projeto={p.id} className="group relative overflow-hidden rounded-r2 border border-zinc-800 bg-zinc-900 transition hover:border-zinc-600">
            <button onClick={() => aoAbrir(p.id)} className="block w-full text-left" title={`abrir ${p.nome}`}>
              <div className="relative h-[150px] bg-zinc-950">
                {urlCapa?.(p) && (
                  <img src={urlCapa(p)} alt="" className="h-full w-full object-cover opacity-90"
                    onError={(e) => { e.currentTarget.style.display = "none"; }} />
                )}
                <span className="absolute bottom-2 right-2 rounded bg-black/60 px-1.5 py-0.5 font-mono text-[11px] text-zinc-100">
                  {formatar(p.video?.duracao)}
                </span>
                {p.etapas?.render && (
                  <span className="absolute left-2 top-2 rounded-full border border-emerald-700 bg-emerald-950/80 px-2 py-0.5 text-[11px] text-emerald-300">exportado</span>
                )}
              </div>
              <div className="p-3">
                <p className="truncate text-[13px] font-semibold text-zinc-100">{p.nome}</p>
                <p className="mt-0.5 truncate text-[11px] text-zinc-500">
                  {quando(p.atualizado_em || p.criado_em)}{p.modelo ? ` · ${p.modelo}` : ""}{p.video?.largura ? ` · ${p.video.largura}×${p.video.altura}` : ""}
                </p>
              </div>
            </button>
            <button title="apagar projeto"
              onClick={(e) => { e.stopPropagation(); aoApagar(p); }}
              className="absolute right-2 top-2 hidden rounded-r1 border border-zinc-700 bg-zinc-950/80 p-1.5 text-zinc-400 hover:border-red-700 hover:text-red-300 group-hover:block">
              <Ic.Lixeira t={13} />
            </button>
          </article>
        ))}
      </div>

      {!carregando && !erro && !lista?.length && (
        <Estado tipo="vazio" titulo="Nenhum projeto ainda" className="mt-4 max-w-md">
          Arraste um vídeo para o quadro acima. O VOX gera a cópia de edição, transcreve e deixa tudo pronto para editar.
        </Estado>
      )}
    </div>
  );
}

function formatar(s) {
  if (!Number.isFinite(s)) return "";
  const m = Math.floor(s / 60), seg = Math.floor(s % 60);
  return `${m}:${String(seg).padStart(2, "0")}`;
}

function quando(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const hoje = new Date();
  const mesmoDia = d.toDateString() === hoje.toDateString();
  if (mesmoDia) return "hoje " + d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
}
