import { useEffect, useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, Linha, Selecao } from "../ui.jsx";
import * as T from "../tempo.js";
import { partesDaSerie, rotuloDaParte } from "../serie.js";
import { formatarDuracao } from "../resumoProjeto.js";
import { rotuloDoLote } from "../loteDePartes.js";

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
  if (resultado?.lote) return `Exportado: ${projeto?.nome || "projeto"}, ${resultado.lote.length} partes`;
  if (resultado?.parte) return `Exportado: ${projeto?.nome || "projeto"}, ${rotuloDaParte(resultado.parte, resultado.parte).toLowerCase()}`;
  if (projeto?.modo_mao) return "Exportado: edição à mão";
  return `Exportado: ${projeto?.nome || "projeto"}`;
}

/** O endereço do vídeo exportado: a versão tem o próprio final.mp4. */
export function urlExportado(resultado, projeto, selo = 0) {
  // versao exportada: o video bom e o render do projeto; o final.mp4 da versao
  // e a conferencia (copia leve) e e o que dava "imagens ruins" na tela e no Salvar como
  if (resultado?.versao && resultado?.exportado) return `/api/projetos/${projeto.id}/midia/render?t=${selo}`;
  if (resultado?.versao) {
    return `/api/projetos/${projeto.id}/agente/arquivo/versoes/${encodeURIComponent(resultado.versao)}/final.mp4?t=${selo}`;
  }
  if (resultado?.parte) return `/api/projetos/${projeto.id}/midia/render?parte=${resultado.parte}&t=${selo}`;
  return `/api/projetos/${projeto.id}/midia/render?t=${selo}`;
}

/** Opções de qualidade: o valor vai ao servidor, o rótulo é o que a pessoa lê. */
export const QUALIDADES = [
  { v: "maxima", r: "Máxima (CRF 18)" },
  { v: "alta", r: "Alta (CRF 20)" },
  { v: "media", r: "Média" },
  { v: "rapida", r: "Rápida" },
];

const AVISO_PADRAO = "Este computador vai usar o processador para gerar o vídeo. Pode levar alguns minutos.";

/** FPS. Vídeo acima de 30 fps (60, 120 do iPhone): o padrão é 30, o que o
 *  Reels mostra -- 120 fps custava 4x o tempo de exportação sem diferença no
 *  celular (13/10/2026); 60 continua como opção. Até 30: o original. */
export function opcoesFps(projeto) {
  const bruto = Number(projeto?.video?.fps) || 30;
  const orig = Math.round(bruto);
  if (bruto > 30.5) {
    return [
      { v: "30", r: "30 (recomendado para Reels)" },
      { v: "60", r: "60" },
      { v: "24", r: "24" },
    ];
  }
  return [
    { v: "", r: `Original (${orig})` },
    { v: "24", r: "24" },
    { v: "30", r: "30" },
  ];
}

/** Quanto tempo leva, antes de começar: duração de saída × segundos de
 *  trabalho por segundo de vídeo (6 no processador, se o servidor não disser). */
export function estimativaExportar(duracao, capacidades) {
  const porSeg = Number(capacidades?.tempo_por_segundo) || 6;
  const seg = Math.max(0, Number(duracao) || 0) * porSeg;
  if (seg < 60) return "menos de 1 min";
  return `cerca de ${Math.ceil(seg / 60)} min`;
}

/** O título do modal, antes e durante: "Exportando: v3". */
export function tituloExportando(versao, projeto) {
  if (versao) return `Exportando: ${versao}`;
  if (projeto?.modo_mao) return "Exportando: edição à mão";
  return `Exportando: ${projeto?.nome || "projeto"}`;
}

/** Nome sugerido ao salvar: <projeto>-<versão>.mp4, sem caracteres que o
 *  Windows recusa em nome de arquivo. */
export function nomeArquivoExportado(resultado, projeto) {
  const limpar = (t) => String(t || "").replace(/[\\/:*?"<>|]+/g, "").replace(/\s+/g, " ").trim();
  const base = limpar(projeto?.nome) || "video";
  if (resultado?.parte) return `${base}-parte-${resultado.parte}.mp4`;
  const versao = limpar(resultado?.versao) || (projeto?.modo_mao ? "edicao-a-mao" : "final");
  return `${base}-${versao}.mp4`;
}

/** "Salvar como...": com a janela de salvar do navegador, grava o MP4 onde a
 *  pessoa escolher; sem ela, cai no download comum. */
export async function salvarComo(url, nome, janela = globalThis.window) {
  if (typeof janela?.showSaveFilePicker === "function") {
    let alca;
    try {
      alca = await janela.showSaveFilePicker({
        suggestedName: nome,
        types: [{ description: "Vídeo MP4", accept: { "video/mp4": [".mp4"] } }],
      });
    } catch (e) {
      if (e?.name === "AbortError") return "cancelado";
      throw e;
    }
    const r = await fetch(url);
    if (!r.ok) throw new Error("não foi possível ler o vídeo");
    const blob = await r.blob();
    const escrita = await alca.createWritable();
    await escrita.write(blob);
    await escrita.close();
    return "salvo";
  }
  const a = janela.document.createElement("a");
  a.href = url; a.download = nome;
  janela.document.body.appendChild(a); a.click(); a.remove();
  return "baixado";
}

/** "Salvar como..." de verdade: o VOX abre a janela "Salvar como" do Windows
 *  e copia o vídeo para onde a pessoa escolher. Na janela do VOX o download
 *  do navegador não existe -- o botão antigo não fazia nada (13/10/2026). */
export async function salvarNoComputador(pid, versao, nome, buscar = globalThis.fetch, parte = null) {
  const r = await buscar(`/api/projetos/${pid}/salvar-como`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ versao: versao || null, nome, ...(parte ? { parte } : {}) }),
  });
  if (!r.ok) throw new Error("não foi possível salvar");
  const d = await r.json();
  return d.cancelado ? { cancelado: true } : { caminho: d.caminho };
}

export function ModalExportar({ projeto, capacidades, versao, duracaoVersao, aoFechar, aoExportar }) {
  const salva = projeto?.render?.qualidade;
  const [qualidade, setQualidade] = useState(QUALIDADES.some((q) => q.v === salva) ? salva : "alta");
  const opcFps = opcoesFps(projeto);
  const fpsSalvo = String(projeto?.render?.fps || "");
  const [fps, setFps] = useState(opcFps.some((o) => o.v === fpsSalvo) ? fpsSalvo : opcFps[0].v);

  // so o editor (nao uma versao da IA) exporta por partes
  const partes = versao ? [] : partesDaSerie({ serie: projeto?.serie, cortes: projeto?.cortes || [], dur: projeto?.video?.duracao || 0 });
  const temPartes = partes.length > 1;
  const [parte, setParte] = useState("");           // "" = o video inteiro

  const dim = { "9:16": "1080 × 1920", "16:9": "1920 × 1080", "1:1": "1080 × 1080" };
  const duracao = versao
    ? Number(duracaoVersao) || 0
    : temPartes && parte === "todas"
      ? partes.reduce((s, p) => s + (p.saida || 0), 0)
      : temPartes && parte
        ? partes[Number(parte) - 1]?.saida || 0
        : T.duracaoSaida(projeto?.cortes || [], projeto?.video?.duracao || 0) || projeto?.video?.duracao || 0;

  return (
    <Fundo aoFechar={aoFechar}>
      <h2 className="mb-4 shrink-0 text-[13px] font-semibold tracking-wide text-zinc-100" data-titulo-exportar>
        {tituloExportando(versao, projeto)}
      </h2>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* a versão escolhida na barra é o que sai: a pessoa vê antes de gerar */}
        <p className="mb-3 text-[12px] text-zinc-400" data-exportar-o-que>
          {versao ? `Vai exportar a ${versao}` : projeto?.modo_mao ? "Vai exportar a edição à mão" : "Vai exportar o editor"}
        </p>
        {temPartes && (
          <fieldset className="mb-3" data-exportar-partes>
            <legend className="mb-1 text-[11px] text-zinc-500">O que gerar</legend>
            <div role="radiogroup" className="flex flex-wrap gap-1.5">
              {[{ v: "", r: "Vídeo inteiro" }, { v: "todas", r: `Todas as partes (${partes.length} arquivos)` }, ...partes.map((p) => ({ v: String(p.n), r: `${rotuloDaParte(p.n, partes.length)} · ${formatarDuracao(p.saida)}` }))].map((o) => (
                <button key={o.v} type="button" role="radio" aria-checked={parte === o.v} onClick={() => setParte(o.v)}
                  className={`rounded-full border px-3 py-1 text-[11px] transition ${parte === o.v
                    ? "border-emerald-500 bg-emerald-500/15 text-emerald-200"
                    : "border-zinc-700 text-zinc-300 hover:bg-zinc-800"}`}>{o.r}</button>
              ))}
            </div>
            {parte === "todas" && (
              <p className="mt-1 text-[11px] text-zinc-500" data-exportar-todas>Gera um arquivo por parte ({partes.map((p) => `parte-${p.n}`).join(", ")}), um depois do outro. O vídeo inteiro não muda.</p>
            )}
            {parte && parte !== "todas" && (
              <p className="mt-1 text-[11px] text-zinc-500">Gera só esta parte, em um arquivo próprio (parte-{parte}). O vídeo inteiro não muda.</p>
            )}
          </fieldset>
        )}
        <div className="space-y-3">
          <Linha rotulo="Resolução">
            <span className="font-mono text-[11px] text-zinc-300">
              {dim[projeto?.formato] || "1080 × 1920"}
            </span>
          </Linha>
          <Linha rotulo="Quadros por segundo">
            <Selecao valor={fps} aoMudar={setFps} opcoes={opcFps} />
          </Linha>
          <Linha rotulo="Qualidade">
            <Selecao valor={qualidade} aoMudar={setQualidade} opcoes={QUALIDADES} />
          </Linha>
          <Linha rotulo="Tempo estimado">
            <span className="text-[11px] text-zinc-300" data-estimativa>
              {estimativaExportar(duracao, capacidades)}
            </span>
          </Linha>
        </div>

        <p className="mt-3 rounded-md border border-amber-500/25 bg-amber-500/5 p-2.5
          text-[11px] leading-relaxed text-amber-200/80" data-aviso-computador>
          {capacidades?.aviso_cliente || AVISO_PADRAO}
        </p>
      </div>

      <div className="sticky bottom-0 mt-5 flex shrink-0 justify-end gap-2 bg-zinc-900">
        <Botao variante="fantasma" onClick={aoFechar}>Cancelar</Botao>
        <Botao variante="forte" icone={Ic.Exportar}
          onClick={() => aoExportar({
            qualidade, hardware: projeto?.render?.hardware || "auto", fps: fps ? parseInt(fps, 10) : null,
            ...(temPartes && parte ? { parte: parte === "todas" ? "todas" : Number(parte) } : {}),
          })}>{temPartes && parte === "todas" ? "GERAR TODAS AS PARTES"
            : temPartes && parte ? `GERAR ${rotuloDaParte(Number(parte), Number(parte))}` : "FINALIZAR E GERAR VÍDEO"}</Botao>
      </div>
    </Fundo>
  );
}

function mmss(s) {
  const n = Math.max(0, Math.round(Number(s) || 0));
  return `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
}

/** Contador da exportação: tempo correndo, quanto do vídeo já saiu e quanto
 *  falta (pela velocidade medida no próprio render). `agora` em segundos.
 *  Antes a tela ficava parada em "renderizando" sem nada mudar (12/10/2026). */
export function textoContador(tarefa, agora) {
  if (!tarefa) return null;
  const inicio = tarefa.render_inicio
    || (tarefa.inicio ? new Date(tarefa.inicio).getTime() / 1000 : null);
  if (!inicio) return null;
  const partes = [`⏱ ${mmss(agora - inicio)}`];
  const total = Number(tarefa.render_total_s);
  if (tarefa.render_inicio && total > 0) {
    const feito = Number(tarefa.render_feito_s) || 0;
    partes.push(`${feito.toFixed(1).replace(".", ",")} s de ${total.toFixed(1).replace(".", ",")} s do vídeo`);
    if (tarefa.eta_s != null) {
      const eta = Number(tarefa.eta_s);
      partes.push(eta < 60 ? "falta menos de 1 min" : `faltam ~${Math.ceil(eta / 60)} min`);
    } else {
      partes.push("calculando quanto falta…");
    }
  }
  return partes.join(" · ");
}

export function ModalProgresso({ tarefa, projeto, versao, aoFechar, aoAbrirPasta, aoNova, aoCancelar }) {
  // o anti-cache e fixado quando o render termina: calculado no corpo do
  // render, mudaria a cada repintura e o <video> recarregaria sem parar
  const [selo, setSelo] = useState(0);
  useEffect(() => {
    if (tarefa?.estado === "ok") setSelo(Date.now());
  }, [tarefa?.estado]);
  const pronto = tarefa?.estado === "ok";
  const cancelada = tarefa?.estado === "cancelada";
  const erro = tarefa?.estado === "erro";
  const [cancelando, setCancelando] = useState(false);
  const pct = Math.round((tarefa?.progresso || 0) * 100);
  const [agora, setAgora] = useState(() => Date.now() / 1000);
  const rodando = tarefa?.estado === "rodando";
  useEffect(() => {
    if (!rodando) return undefined;
    const id = setInterval(() => setAgora(Date.now() / 1000), 1000);
    return () => clearInterval(id);
  }, [rodando]);
  const contador = rodando ? textoContador(tarefa, agora) : null;
  const [salvando, setSalvando] = useState(false);
  const [erroSalvar, setErroSalvar] = useState(null);
  const urlVideo = pronto ? urlExportado(tarefa.resultado, projeto, selo) : null;
  const nomeArquivo = pronto ? nomeArquivoExportado(tarefa.resultado, projeto) : "";
  const [salvoEm, setSalvoEm] = useState(null);
  const salvar = async () => {
    setSalvando(true); setErroSalvar(null); setSalvoEm(null);
    try {
      const r = await salvarNoComputador(projeto.id, tarefa?.resultado?.versao, nomeArquivo, undefined, tarefa?.resultado?.parte);
      if (r.caminho) setSalvoEm(r.caminho);
    } catch { setErroSalvar("Não foi possível salvar o vídeo. Tente de novo ou use \"Abrir pasta\"."); }
    finally { setSalvando(false); }
  };

  return (
    <Fundo aoFechar={pronto || erro || cancelada ? aoFechar : null}>
      <h2 className="mb-4 shrink-0 text-[13px] font-semibold tracking-wide text-zinc-100">
        {cancelada ? "EXPORTAÇÃO CANCELADA" : erro ? "NÃO FOI POSSÍVEL GERAR" : pronto ? "VÍDEO PRONTO" : "PREPARANDO SEU VÍDEO"}
      </h2>
      {!pronto && !erro && !cancelada && (
        <p className="-mt-2 mb-3 text-[12px] font-medium text-emerald-300" data-titulo-exportar>
          {tituloExportando(versao || tarefa?.resultado?.versao, projeto)}
          {tarefa?.lote ? ` · ${rotuloDoLote(tarefa.lote)}` : ""}
        </p>
      )}

      {/* o meio rola se precisar; o rodapé com os botões fica sempre à vista */}
      <div className="min-h-0 flex-1 overflow-y-auto" data-corpo-exportar>
        {/* pronto, as etapas (todas ok) só tomariam o lugar do vídeo */}
        {cancelada && (
          <div data-cancelada>
            <p className="text-[12px] text-zinc-300">{tarefa?.mensagem || "A exportação foi cancelada."}</p>
            <p className="mt-1 text-[11px] text-zinc-500">O arquivo que estava sendo gerado foi apagado.</p>
            {!!tarefa?.lote?.feitos?.length && (
              <div className="mt-3" data-lote-feitas>
                <p className="mb-1 text-[11px] text-emerald-300">Já estavam prontas (ficam na pasta de renders):</p>
                <ul className="space-y-1">
                  {tarefa.lote.feitos.map((f) => (
                    <li key={f.parte} className="truncate font-mono text-[11px] text-zinc-400" title={f.arquivo}>{f.arquivo}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
        {!pronto && !cancelada && (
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

        {!pronto && !erro && !cancelada && (
          <div className="mt-4">
            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-800">
              <div className="h-full rounded-full bg-emerald-400 transition-all duration-300"
                style={{ width: `${pct}%` }} />
            </div>
            <p className="mt-1.5 flex justify-between font-mono text-[11px] text-zinc-500">
              <span>{tarefa?.mensagem}</span><span>{pct}%</span>
            </p>
            {contador && (
              <p className="mt-1 font-mono text-[11px] text-emerald-300/90" data-contador-exportar>{contador}</p>
            )}
          </div>
        )}

        {erro && !!tarefa?.lote?.feitos?.length && (
          <p className="mt-3 text-[11px] text-emerald-300" data-lote-feitas>
            Já saíram: {tarefa.lote.feitos.map((f) => `parte ${f.parte}`).join(", ")} (ficam na pasta de renders).
          </p>
        )}
        {erro && (
          <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap rounded-md
            border border-red-500/30 bg-red-500/5 p-2.5 text-[11px] leading-relaxed
            text-red-300">{tarefa.erro}</pre>
        )}

        {pronto && tarefa.resultado?.lote && (
          <>
            <p className="mb-2 text-[12px] font-medium text-emerald-300" data-exportado>
              {rotuloExportado(tarefa.resultado, projeto)}
            </p>
            <ul className="space-y-2" data-lote-pronto>
              {tarefa.resultado.lote.map((r) => (
                <LinhaDoLote key={r.parte} resultado={r} projeto={projeto} />
              ))}
            </ul>
          </>
        )}
        {pronto && !tarefa.resultado?.lote && (
          <>
            <p className="mb-2 text-[12px] font-medium text-emerald-300" data-exportado>
              {rotuloExportado(tarefa.resultado, projeto)}
            </p>
            {tarefa.resultado?.reaproveitado && (
              <p className="-mt-1 mb-2 text-[11px] text-zinc-400" data-reaproveitado>
                Nada mudou desde a última exportação: o vídeo já estava pronto.
              </p>
            )}
            {/* a altura do vídeo é o que sobra da janela (90vh menos título,
                linhas e rodapé): vertical 9:16 cabe em 1366×768 sem empurrar
                os botões para fora */}
            <div className="flex min-h-0 justify-center overflow-hidden rounded-lg border border-zinc-800 bg-black">
              <video controls data-video-exportado
                className="block max-h-[calc(90vh-240px)] min-h-0 w-full bg-black object-contain"
                src={urlVideo} />
            </div>
            <p className="mt-2 font-mono text-[11px] text-zinc-500">
              {tarefa.resultado?.largura}×{tarefa.resultado?.altura} ·{" "}
              {tarefa.resultado?.duracao}s · {tarefa.resultado?.tamanho_mb} MB ·{" "}
              {tarefa.resultado?.encoder}
            </p>
            {tarefa.resultado?.copia_cliente && (
              <p className="mt-2 break-all text-[11px] text-emerald-300" data-copia-cliente>
                Salvo na sua Área de Trabalho: {tarefa.resultado.copia_cliente}
              </p>
            )}
            {salvoEm && (
              <p className="mt-2 break-all text-[11px] text-emerald-300" data-salvo-em>Salvo em {salvoEm}</p>
            )}
            {erroSalvar && (
              <p className="mt-2 text-[11px] text-red-300" data-erro-salvar>{erroSalvar}</p>
            )}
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
            {!!tarefa.resultado?.conferencia?.length && (
              <div className="mt-2 rounded-lg border border-amber-900/60 bg-amber-950/30 p-2 text-left" data-conferencia role="alert">
                <p className="text-[11px] font-semibold text-amber-300">
                  O arquivo saiu, mas a conferência achou {tarefa.resultado.conferencia.length === 1 ? "uma diferença" : `${tarefa.resultado.conferencia.length} diferenças`}:
                </p>
                {tarefa.resultado.conferencia.map((c, k) => (
                  <p key={k} className="text-[11px] text-amber-200/90">• {c}</p>
                ))}
                <p className="mt-1 text-[11px] text-amber-200/70">Assista o vídeo antes de enviar. Se o problema se repetir, exporte de novo.</p>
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
          {!tarefa.resultado?.lote && (
            <Botao variante="fantasma" onClick={salvar} disabled={salvando} data-salvar-como>
              {salvando ? "Escolha onde salvar…" : "Salvar como..."}
            </Botao>
          )}
          <Botao variante="normal" onClick={aoNova}>Nova versão</Botao>
          <Botao variante="forte" onClick={aoFechar}>Concluir</Botao>
        </div>
      )}

      {(erro || cancelada) && (
        <div className="sticky bottom-0 mt-4 flex shrink-0 justify-end gap-2 bg-zinc-900" data-rodape-exportar>
          {cancelada && !!tarefa?.lote?.feitos?.length && (
            <Botao variante="fantasma" icone={Ic.Pasta} onClick={aoAbrirPasta}>Abrir pasta</Botao>
          )}
          <Botao variante="normal" onClick={aoFechar}>Fechar</Botao>
        </div>
      )}

      {/* so enquanto roda: para a tarefa (e o lote, se houver) e apaga o arquivo pela metade */}
      {!pronto && !erro && !cancelada && aoCancelar && (
        <div className="sticky bottom-0 mt-4 flex shrink-0 justify-end bg-zinc-900" data-rodape-cancelar>
          <Botao variante="fantasma" disabled={cancelando}
            onClick={() => { setCancelando(true); aoCancelar(tarefa); }}>
            {cancelando ? "Cancelando…" : tarefa?.lote ? "Cancelar o lote" : "Cancelar"}
          </Botao>
        </div>
      )}
    </Fundo>
  );
}

/** Uma parte pronta na lista do lote: nome, duração e "Salvar como" do arquivo dela. */
function LinhaDoLote({ resultado, projeto }) {
  const [estado, setEstado] = useState({ salvando: false, caminho: null, erro: null });
  const salvar = async () => {
    setEstado({ salvando: true, caminho: null, erro: null });
    try {
      const r = await salvarNoComputador(projeto.id, null, nomeArquivoExportado(resultado, projeto), undefined, resultado.parte);
      setEstado({ salvando: false, caminho: r.caminho || null, erro: null });
    } catch {
      setEstado({ salvando: false, caminho: null, erro: "Não foi possível salvar. Tente de novo ou use \"Abrir pasta\"." });
    }
  };
  return (
    <li className="rounded-lg border border-zinc-800 bg-zinc-950/40 p-2" data-parte-pronta={resultado.parte}>
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-[12px] text-zinc-200" title={resultado.arquivo}>{resultado.arquivo}</span>
        <span className="shrink-0 font-mono text-[11px] text-zinc-500">{resultado.duracao}s · {resultado.tamanho_mb} MB</span>
        <Botao variante="fantasma" onClick={salvar} disabled={estado.salvando}>{estado.salvando ? "Escolha onde salvar…" : "Salvar como..."}</Botao>
      </div>
      {estado.caminho && <p className="mt-1 break-all text-[11px] text-emerald-300">Salvo em {estado.caminho}</p>}
      {estado.erro && <p className="mt-1 text-[11px] text-red-300">{estado.erro}</p>}
      {!!resultado.avisos?.length && resultado.avisos.map((a, k) => <p key={k} className="mt-1 text-[11px] text-amber-200/90">• {a}</p>)}
    </li>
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
