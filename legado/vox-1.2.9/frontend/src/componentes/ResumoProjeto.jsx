import { formatarDuracao, formatarSegundos } from "../resumoProjeto.js";

/** Resumo do projeto, no painel da direita quando nada esta selecionado: o que
 *  ja existe (duracao final, cortes, legenda, camadas, exportacao) e o que falta.
 *  Tudo vem de `resumirProjeto` (fatos do proprio projeto, nada inventado).
 *  `bloqueado`: ha outra tarefa rodando (o backend recusaria a transcricao). */
export default function ResumoProjeto({ resumo, aoTranscrever, transcrevendo, bloqueado }) {
  if (!resumo) return null;
  const { duracaoFinal, duracaoFonte, removido, trechos, legenda, camadas, exportacao, pendencias, serie } = resumo;

  const camadasTxt = [
    camadas.elementos && `${camadas.elementos} elemento${camadas.elementos === 1 ? "" : "s"}`,
    camadas.motion && `${camadas.motion} motion`,
    camadas.tresD && `${camadas.tresD} em 3D`,
    camadas.cenas && `${camadas.cenas} cena${camadas.cenas === 1 ? "" : "s"}`,
    camadas.marca && "marca d'água",
  ].filter(Boolean).join(" · ");

  return (
    <section aria-labelledby="resumo-titulo" data-resumo-projeto className="rounded-r2 border border-zinc-800 bg-zinc-900/40 p-3">
      <h3 id="resumo-titulo" className="mb-2 text-[11px] font-semibold uppercase tracking-[.14em] text-zinc-500">
        Resumo do projeto
      </h3>
      <dl className="space-y-2 text-[11px]">
        <Linha rotulo="Duração final" dado="duracao">
          <span className="text-[15px] font-semibold text-zinc-100">{formatarDuracao(duracaoFinal)}</span>
          <span className="block text-zinc-500">
            {removido > 0.05
              ? `de ${formatarDuracao(duracaoFonte)} · ${formatarSegundos(removido)} s removidos · ${trechos} trecho${trechos === 1 ? "" : "s"} mantido${trechos === 1 ? "" : "s"}`
              : "sem cortes"}
          </span>
        </Linha>
        {serie && (
          <Linha rotulo="Série" dado="serie">
            <span className="text-zinc-200" title="Duração de cada parte no arquivo final">
              {serie.partes.map((p) => `P${p.n} ${formatarDuracao(p.saida)}`).join(" · ")}
            </span>
          </Linha>
        )}
        <Linha rotulo="Legenda" dado="legenda">
          {legenda.palavras > 0 ? (
            <span className="text-zinc-200">
              {legenda.ativa ? (legenda.estilo || "sem estilo") : "desligada"}
              <span className="text-zinc-500"> · {legenda.palavras} palavra{legenda.palavras === 1 ? "" : "s"}</span>
            </span>
          ) : <span className="text-zinc-500">{legenda.semFala ? "transcrito, sem fala detectada" : "sem transcrição"}</span>}
        </Linha>
        <Linha rotulo="Camadas" dado="camadas">
          <span className={camadasTxt ? "text-zinc-200" : "text-zinc-500"}>{camadasTxt || "nenhuma"}</span>
        </Linha>
        <Linha rotulo="Exportação" dado="exportacao">
          {/* `etapas.render` so diz que final.mp4 existe: nao sabe se o projeto
              mudou depois. Por isso nada de verde "tudo certo": e o ultimo arquivo. */}
          <span className="text-zinc-300" title={exportacao.feito ? "Se você mudou o projeto depois, exporte de novo." : undefined}>
            {exportacao.feito ? `último arquivo exportado${exportacao.em ? " em " + quando(exportacao.em) : ""}` : "ainda não exportado"}
          </span>
        </Linha>
      </dl>

      {pendencias.length > 0 && (
        <ul className="mt-3 space-y-2" aria-label="Pendências">
          {pendencias.map((p) => (
            <li key={p.id} data-pendencia={p.id} className="rounded-r1 border border-amber-900/60 bg-amber-950/30 p-2 text-[11px] text-amber-200">
              {p.texto}
              {p.acao === "transcrever" && aoTranscrever && (
                <button type="button" onClick={aoTranscrever} disabled={transcrevendo || bloqueado}
                  title={bloqueado && !transcrevendo ? "Espere a tarefa em andamento terminar." : undefined}
                  className="mt-1.5 block rounded-r1 border border-amber-700/70 px-2 py-1 font-semibold text-amber-100 transition hover:bg-amber-900/40 disabled:opacity-50">
                  {transcrevendo ? "Transcrevendo…" : "Transcrever agora"}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Linha({ rotulo, dado, children }) {
  return (
    <div className="grid grid-cols-[88px_1fr] gap-2" data-resumo={dado}>
      <dt className="text-zinc-500">{rotulo}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  );
}

/** "21 de out., 14:05". `ultimo_render.em` e gravado sem fuso pelo backend, na
 *  mesma maquina do navegador: lido como horario local, que e o certo aqui. */
function quando(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}
