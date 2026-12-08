import { useMemo, useRef, useState } from "react";
import "../estudio.css";
import * as Ic from "../icones.jsx";
import EstadoClaro from "./inicio/EstadoClaro.jsx";
import { formatarDuracao, ordenarProjetos, quando } from "../estudio.js";
import Bastidores from "./inicio/Bastidores.jsx";
import FeedFila from "./inicio/FeedFila.jsx";
import UltimoVideo from "./inicio/UltimoVideo.jsx";
import useFila from "./inicio/useFila.js";

/** Tela de inicio "Estudio": o ultimo video em destaque, os projetos, o que o
 *  VOX esta fazendo agora (fila de encodes) e os bastidores. Aparece sem
 *  projeto aberto; o trilho do editor tem "Projetos" para voltar aqui. */
export default function TelaInicio({ lista, carregando, erro, aoAbrir, aoImportar, aoApagar, importando,
  urlCapa, aoTentarDeNovo, atualizacao }) {
  const ordenada = useMemo(() => ordenarProjetos(lista), [lista]);
  const nomeProjeto = (pid) => ordenada.find((p) => p.id === pid)?.nome || pid;

  return (
    <div className="tema-estudio min-h-0 flex-1 overflow-y-auto" data-tela="inicio">
      <div className="mx-auto grid max-w-[1180px] gap-6 p-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <main className="min-w-0 space-y-8">
          <header>
            <h1 className="e-titulo text-[30px] font-semibold leading-tight">Seu estúdio</h1>
            <p className="mt-1 text-[13px] text-[var(--e-mudo)]">
              {lista?.length ? `${lista.length} projeto${lista.length === 1 ? "" : "s"}` : "Solte um vídeo e o VOX prepara tudo para editar."}
            </p>
          </header>

          {erro && (
            <EstadoClaro tipo="erro" titulo="Não consegui listar os projetos" acao="Tentar de novo" aoAcao={aoTentarDeNovo}>
              {erro}
            </EstadoClaro>
          )}

          {ordenada[0] && <UltimoVideo key={ordenada[0].id} projeto={ordenada[0]} urlCapa={urlCapa} aoAbrir={aoAbrir} />}

          <section aria-labelledby="e-proj">
            <h2 id="e-proj" className="e-titulo mb-3 text-[20px] font-semibold">Seus projetos</h2>
            <ListaProjetos projetos={ordenada} carregando={carregando} erro={erro}
              {...{ aoAbrir, aoImportar, aoApagar, importando, urlCapa }} />
          </section>
        </main>

        <aside className="min-w-0 space-y-6 lg:sticky lg:top-6 lg:self-start" aria-label="Atividade e bastidores">
          <FeedFilaAoVivo nomeProjeto={nomeProjeto} />
          <Bastidores atualizacao={atualizacao} />
        </aside>
      </div>
    </div>
  );
}

/** A fila e consultada aqui dentro: cada resposta nova redesenha so este
 *  bloco, nao a tela inteira (cartoes, video e bastidores ficam parados). */
function FeedFilaAoVivo({ nomeProjeto }) {
  const { fila, erro, indisponivel } = useFila(true);
  return <FeedFila fila={fila} erro={erro} indisponivel={indisponivel} nomeProjeto={nomeProjeto} />;
}

function ListaProjetos({ projetos, carregando, erro, aoAbrir, aoImportar, aoApagar, importando, urlCapa }) {
  const entrada = useRef(null);
  const [sobre, setSobre] = useState(false);

  return (
    <>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] gap-4">
        <div onDragOver={(e) => { e.preventDefault(); setSobre(true); }}
          onDragLeave={() => setSobre(false)}
          onDrop={(e) => { e.preventDefault(); setSobre(false); aoImportar(e.dataTransfer.files?.[0]); }}
          className="flex">
          {/* botao de verdade: Tab foca, Enter e Espaco abrem o seletor de arquivo */}
          <button type="button" onClick={() => !importando && entrada.current?.click()} disabled={importando}
            className={`flex min-h-[200px] w-full cursor-pointer flex-col items-center justify-center gap-2 rounded-r3 border border-dashed p-4 text-center transition
              ${sobre ? "border-[var(--e-verde)] bg-[var(--e-verde-tinta)]" : "border-[var(--e-linha-forte)] bg-[var(--e-papel)] hover:bg-[var(--e-papel-2)]"}`}
            data-novo-projeto>
            <span className="grid h-10 w-10 place-items-center rounded-full bg-[var(--e-verde-tinta)] text-[var(--e-verde)]"><Ic.Mais t={20} /></span>
            <span className="text-[13px] font-semibold">{importando ? "importando…" : "Novo projeto"}</span>
            <span className="text-[11px] text-[var(--e-mudo)]">Arraste um vídeo ou clique para escolher<br />MP4, MOV, MKV</span>
          </button>
          <input ref={entrada} type="file" accept="video/*" className="sr-only" tabIndex={-1} aria-hidden="true"
            onChange={(e) => { aoImportar(e.target.files?.[0]); e.target.value = ""; }} />
        </div>

        {carregando && !projetos.length && <EstadoClaro tipo="carregando" titulo="Lendo os projetos…" />}

        {projetos.map((p) => (
          <article key={p.id} data-projeto={p.id}
            className="e-card e-sombra group relative overflow-hidden rounded-r3 border border-[var(--e-linha)] bg-[var(--e-papel)] transition hover:border-[var(--e-linha-forte)]">
            <button onClick={() => aoAbrir(p.id)} className="block w-full text-left" title={`abrir ${p.nome}`}>
              <div className="relative h-[150px] bg-[var(--e-papel-2)]">
                {urlCapa?.(p) && (
                  <img src={urlCapa(p)} alt="" className="h-full w-full object-cover"
                    onError={(e) => { e.currentTarget.style.display = "none"; }} />
                )}
                <span className="absolute bottom-2 right-2 rounded bg-black/65 px-1.5 py-0.5 font-mono text-[11px] text-white">
                  {formatarDuracao(p.video?.duracao)}
                </span>
                {p.etapas?.render && (
                  <span className="absolute left-2 top-2 rounded-full bg-[var(--e-verde-fundo)] px-2 py-0.5 text-[11px] text-white">exportado</span>
                )}
              </div>
              <div className="p-3">
                <p className="truncate text-[13px] font-semibold">{p.nome}</p>
                <p className="mt-0.5 truncate text-[11px] text-[var(--e-mudo)]">
                  {quando(p.atualizado_em || p.criado_em)}{p.modelo ? ` · ${p.modelo}` : ""}{p.video?.largura ? ` · ${p.video.largura}×${p.video.altura}` : ""}
                </p>
              </div>
            </button>
            <button title="apagar projeto" aria-label={`apagar ${p.nome}`}
              onClick={(e) => { e.stopPropagation(); aoApagar(p); }}
              className="absolute right-2 top-2 rounded-r1 border border-[var(--e-linha-forte)] bg-[var(--e-papel)] p-1.5 text-[var(--e-mudo)] opacity-0 transition hover:border-[var(--e-perigo)] hover:text-[var(--e-perigo)] focus-visible:opacity-100 group-focus-within:opacity-100 group-hover:opacity-100">
              <Ic.Lixeira t={13} />
            </button>
          </article>
        ))}
      </div>

      {!carregando && !erro && !projetos.length && (
        <EstadoClaro tipo="vazio" titulo="Nenhum projeto ainda" className="mt-4 max-w-md">
          Arraste um vídeo para o quadro acima. O VOX gera a cópia de edição, transcreve e deixa tudo pronto para editar.
        </EstadoClaro>
      )}
    </>
  );
}
