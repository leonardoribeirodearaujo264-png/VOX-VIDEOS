import { useEffect, useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, Linha, Selecao } from "../ui.jsx";

/** O que o botão "Exportar" gera: a versão escolhida na barra de versões
 *  (vira o vídeo dela) ou, sem versão tocando, o editor -- que no modo à mão
 *  é a edição à mão. Função pura para o teste não precisar montar o App. */
export function escolherExportacao({ versaoIA, modoMao } = {}) {
  if (versaoIA) return { tipo: "versao", versao: versaoIA };
  return { tipo: "normal", modoMao: !!modoMao };
}

/** A linha "Exportado: …" do vídeo pronto. */
export function rotuloExportado(resultado, projeto) {
  if (resultado?.versao) return `Exportado: ${resultado.versao}`;
  if (projeto?.modo_mao) return "Exportado: edição à mão";
  return `Exportado: ${projeto?.nome || "projeto"}`;
}

/** O endereço do vídeo exportado: a versão tem o próprio final.mp4. */
export function urlExportado(resultado, projeto, selo = 0) {
  if (resultado?.versao) {
    return `/api/projetos/${projeto.id}/agente/arquivo/versoes/${encodeURIComponent(resultado.versao)}/final.mp4?t=${selo}`;
  }
  return `/api/projetos/${projeto.id}/midia/render?t=${selo}`;
}

export function ModalExportar({ projeto, capacidades, versao, aoFechar, aoExportar }) {
  const [qualidade, setQualidade] = useState(projeto?.render?.qualidade || "alta");
  const [fps, setFps] = useState(String(projeto?.render?.fps || ""));
  const [hardware, setHardware] = useState(projeto?.render?.hardware || "auto");

  const dim = { "9:16": "1080 × 1920", "16:9": "1920 × 1080", "1:1": "1080 × 1080" };
  const opcHw = [{ v: "auto", r: `Automático (${capacidades?.nome || "CPU"})` },
  { v: "libx264", r: "CPU (libx264)" },
  ...(capacidades?.hardware || []).map((h) => ({ v: h.encoder, r: h.nome }))];

  return (
    <Fundo aoFechar={aoFechar}>
      <h2 className="mb-4 shrink-0 text-[13px] font-semibold tracking-wide text-zinc-100">
        EXPORTAR VÍDEO
      </h2>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* a versão escolhida na barra é o que sai: a pessoa vê antes de gerar */}
        <p className="mb-3 text-[12px] text-zinc-400" data-exportar-o-que>
          {versao ? `Vai exportar a ${versao}` : projeto?.modo_mao ? "Vai exportar a edição à mão" : "Vai exportar o editor"}
        </p>
        <div className="space-y-3">
          <Linha rotulo="Resolução">
            <span className="font-mono text-[11px] text-zinc-300">
              {dim[projeto?.formato] || "1080 × 1920"}
            </span>
          </Linha>
          <Linha rotulo="FPS">
            <Selecao valor={fps} aoMudar={setFps} opcoes={[
              { v: "", r: `Original (${projeto?.video?.fps || 30})` },
              { v: "24", r: "24" }, { v: "30", r: "30" }, { v: "60", r: "60" },
            ]} />
          </Linha>
          <Linha rotulo="Qualidade">
            <Selecao valor={qualidade} aoMudar={setQualidade} opcoes={[
              { v: "alta", r: "Alta (CRF 18)" },
              { v: "media", r: "Média (CRF 21)" },
              { v: "rapida", r: "Rápida (CRF 24)" },
            ]} />
          </Linha>
          <Linha rotulo="Codec">
            <span className="font-mono text-[11px] text-zinc-300">H.264 / AAC</span>
          </Linha>
          <Linha rotulo="Hardware">
            <Selecao valor={hardware} aoMudar={setHardware} opcoes={opcHw} />
          </Linha>
        </div>

        {capacidades?.aviso && (
          <p className="mt-3 rounded-md border border-amber-500/25 bg-amber-500/5 p-2.5
            text-[11px] leading-relaxed text-amber-200/80">{capacidades.aviso}</p>
        )}
      </div>

      <div className="sticky bottom-0 mt-5 flex shrink-0 justify-end gap-2 bg-zinc-900">
        <Botao variante="fantasma" onClick={aoFechar}>Cancelar</Botao>
        <Botao variante="forte" icone={Ic.Exportar}
          onClick={() => aoExportar({
            qualidade, hardware, fps: fps ? parseInt(fps, 10) : null,
          })}>FINALIZAR E GERAR VÍDEO</Botao>
      </div>
    </Fundo>
  );
}

export function ModalProgresso({ tarefa, projeto, aoFechar, aoAbrirPasta, aoNova }) {
  // o anti-cache e fixado quando o render termina: calculado no corpo do
  // render, mudaria a cada repintura e o <video> recarregaria sem parar
  const [selo, setSelo] = useState(0);
  useEffect(() => {
    if (tarefa?.estado === "ok") setSelo(Date.now());
  }, [tarefa?.estado]);
  const pronto = tarefa?.estado === "ok";
  const erro = tarefa?.estado === "erro";
  const pct = Math.round((tarefa?.progresso || 0) * 100);

  return (
    <Fundo aoFechar={pronto || erro ? aoFechar : null}>
      <h2 className="mb-4 shrink-0 text-[13px] font-semibold tracking-wide text-zinc-100">
        {erro ? "NÃO FOI POSSÍVEL GERAR" : pronto ? "VÍDEO PRONTO" : "PREPARANDO SEU VÍDEO"}
      </h2>

      {/* o meio rola se precisar; o rodapé com os botões fica sempre à vista */}
      <div className="min-h-0 flex-1 overflow-y-auto" data-corpo-exportar>
        {/* pronto, as etapas (todas ok) só tomariam o lugar do vídeo */}
        {!pronto && (
          <ul className="space-y-1.5">
            {(tarefa?.etapas || []).map((e, i) => (
              <li key={i} className="flex items-center gap-2 text-[11px]">
                <span className={`grid h-4 w-4 shrink-0 place-items-center rounded-full
                  ${e.estado === "ok" ? "bg-emerald-500 text-zinc-950"
                    : e.estado === "rodando" ? "bg-emerald-400/20 text-emerald-400"
                      : e.estado === "erro" ? "bg-red-500 text-white"
                        : "bg-zinc-800 text-zinc-600"}`}>
                  {e.estado === "ok" ? <Ic.Ok t={10} />
                    : e.estado === "erro" ? <Ic.Erro t={10} />
                      : e.estado === "rodando" ? <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
                        : <span className="h-1 w-1 rounded-full bg-zinc-600" />}
                </span>
                <span className={e.estado === "pendente" ? "text-zinc-600" : "text-zinc-300"}>
                  {e.nome}
                </span>
              </li>
            ))}
          </ul>
        )}

        {!pronto && !erro && (
          <div className="mt-4">
            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-800">
              <div className="h-full rounded-full bg-emerald-400 transition-all duration-300"
                style={{ width: `${pct}%` }} />
            </div>
            <p className="mt-1.5 flex justify-between font-mono text-[11px] text-zinc-500">
              <span>{tarefa?.mensagem}</span><span>{pct}%</span>
            </p>
          </div>
        )}

        {erro && (
          <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap rounded-md
            border border-red-500/30 bg-red-500/5 p-2.5 text-[11px] leading-relaxed
            text-red-300">{tarefa.erro}</pre>
        )}

        {pronto && (
          <>
            <p className="mb-2 text-[12px] font-medium text-emerald-300" data-exportado>
              {rotuloExportado(tarefa.resultado, projeto)}
            </p>
            {/* a altura do vídeo é o que sobra da janela (90vh menos título,
                linhas e rodapé): vertical 9:16 cabe em 1366×768 sem empurrar
                os botões para fora */}
            <div className="flex min-h-0 justify-center overflow-hidden rounded-lg border border-zinc-800 bg-black">
              <video controls data-video-exportado
                className="block max-h-[calc(90vh-240px)] min-h-0 w-full bg-black object-contain"
                src={urlExportado(tarefa.resultado, projeto, selo)} />
            </div>
            <p className="mt-2 font-mono text-[11px] text-zinc-500">
              {tarefa.resultado?.largura}×{tarefa.resultado?.altura} ·{" "}
              {tarefa.resultado?.duracao}s · {tarefa.resultado?.tamanho_mb} MB ·{" "}
              {tarefa.resultado?.encoder}
            </p>
            {!!tarefa.resultado?.avisos?.length && (
              <div className="mt-2 rounded-lg border border-amber-900/60 bg-amber-950/30 p-2 text-left">
                <p className="text-[11px] font-semibold text-amber-300">
                  O vídeo saiu sem {tarefa.resultado.avisos.length} efeito(s) de motion graphics:
                </p>
                {tarefa.resultado.avisos.map((a, k) => (
                  <p key={k} className="text-[11px] text-amber-200/90">• {a}</p>
                ))}
              </div>
            )}
          </>
        )}
      </div>

      {pronto && (
        <div className="sticky bottom-0 mt-4 flex shrink-0 justify-end gap-2 bg-zinc-900" data-rodape-exportar>
          <Botao variante="fantasma" icone={Ic.Pasta} onClick={aoAbrirPasta}>
            Abrir pasta
          </Botao>
          <Botao variante="normal" onClick={aoNova}>Nova versão</Botao>
          <Botao variante="forte" onClick={aoFechar}>Concluir</Botao>
        </div>
      )}

      {erro && (
        <div className="sticky bottom-0 mt-4 flex shrink-0 justify-end bg-zinc-900" data-rodape-exportar>
          <Botao variante="normal" onClick={aoFechar}>Fechar</Botao>
        </div>
      )}
    </Fundo>
  );
}

function Fundo({ children, aoFechar }) {
  // max-h-[90vh] + coluna: o painel nunca passa da janela; quem encolhe é o
  // miolo (min-h-0 + overflow), não o rodapé
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-6"
      onMouseDown={(e) => { if (e.target === e.currentTarget) aoFechar?.(); }}>
      <div className="flex max-h-[90vh] w-full max-w-md flex-col overflow-hidden rounded-xl border border-zinc-700
        bg-zinc-900 p-5 shadow-2xl" data-painel-exportar>
        {children}
      </div>
    </div>
  );
}
