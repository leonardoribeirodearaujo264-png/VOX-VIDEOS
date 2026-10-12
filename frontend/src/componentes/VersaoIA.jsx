import { useEffect, useMemo, useRef } from "react";
import * as Ic from "../icones.jsx";

/**
 * Uma versão entregue pelo agente do "Editar com IA".
 *
 * O agente não mexe no project.json: ele entrega versoes/vN/ com o final.mp4
 * e o edicao.json. Aqui o preview TOCA o final.mp4 (o que a pessoa vê é o
 * arquivo entregue, sem recomposição) e a linha do tempo desenha os cortes e
 * as camadas do edicao.json. "Ajustar à mão" cria um projeto novo com o vídeo
 * da versão como base e a legenda como camada editável.
 */

export function BarraVersoes({ versoes, atual, aoEscolher, aoEditor, aoAjustar, ajustando }) {
  if (!versoes?.length) return null;
  return (
    <div className="flex shrink-0 items-center gap-1.5 border-b border-zinc-800 bg-zinc-900/80 px-3 py-1.5"
      data-barra-versoes>
      <span className="text-[11px] text-zinc-500">Versões da IA</span>
      {versoes.map((v) => (
        <button key={v.versao} onClick={() => aoEscolher(v.versao)} aria-pressed={atual === v.versao}
          title={[v.pedido, v.notas].filter(Boolean).join(" — ") || v.versao}
          data-versao={v.versao}
          className={`rounded-r1 px-2 py-0.5 text-[12px] transition
            ${atual === v.versao ? "bg-emerald-700 text-white" : "text-zinc-300 hover:bg-zinc-800"}`}>
          {v.versao}
        </button>
      ))}
      <span className="flex-1" />
      {atual && (
        <button onClick={() => aoAjustar(atual)} disabled={ajustando} data-ajustar-a-mao
          title="Abre esta versão no editor: o vídeo editado vira a base e a legenda volta a ser camada"
          className="flex items-center gap-1 rounded-r1 border border-zinc-700 px-2 py-0.5 text-[12px] text-zinc-200 hover:border-emerald-700 disabled:opacity-50">
          <Ic.Lapis t={12} /> {ajustando ? "abrindo…" : "Ajustar à mão"}
        </button>
      )}
      <button onClick={aoEditor} aria-pressed={!atual} data-editor-manual
        className={`rounded-r1 px-2 py-0.5 text-[12px] ${!atual ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-100"}`}>
        Editor
      </button>
    </div>
  );
}

export function PlayerVersao({ url, versao, tempo, aoTempo, alvo }) {
  const ref = useRef(null);
  useEffect(() => {
    const v = ref.current;
    if (!v || alvo == null) return;
    if (Math.abs(v.currentTime - alvo.t) > 0.05) v.currentTime = alvo.t;
  }, [alvo]);
  return (
    <div className="flex min-h-0 flex-1 items-center justify-center bg-black/40 p-3" data-player-versao={versao}>
      <video ref={ref} key={url} src={url} controls playsInline
        onTimeUpdate={(e) => aoTempo(e.currentTarget.currentTime)}
        onSeeked={(e) => aoTempo(e.currentTarget.currentTime)}
        className="max-h-full max-w-full rounded-r1 bg-black shadow-2xl" />
      <span className="sr-only">{tempo.toFixed(2)}</span>
    </div>
  );
}

/** A linha do tempo da versão: trechos mantidos do original, as emendas no
 *  vídeo editado, as camadas (card, imagem, título) e a legenda. */
export function TimelineVersao({ edicao, tempo, aoBuscar }) {
  const durSaida = Number(edicao?.duracao_saida || 0);
  const durFonte = Number(edicao?.duracao_fonte || 0);
  const manter = edicao?.manter || [];
  const emendas = useMemo(() => {
    const out = [];
    let acc = 0;
    for (let i = 0; i < manter.length - 1; i++) {
      acc += manter[i][1] - manter[i][0];
      out.push(acc);
    }
    return out;
  }, [manter]);
  if (!edicao) return <p className="p-3 text-[12px] text-zinc-500">carregando a versão…</p>;
  const px = (t, d) => `${(100 * Math.max(0, Math.min(d, t))) / Math.max(0.001, d)}%`;
  const clicar = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    aoBuscar(Math.max(0, Math.min(durSaida, ((e.clientX - r.left) / r.width) * durSaida)));
  };
  const leg = edicao.legenda;
  const camadas = edicao.camadas || [];
  return (
    <div className="flex h-full flex-col gap-1.5 overflow-y-auto bg-zinc-950 px-3 py-2 text-[11px]" data-timeline-versao>
      <div className="flex items-center gap-2 text-zinc-400">
        <span className="font-semibold text-zinc-200">{edicao.versao}</span>
        <span>{durSaida.toFixed(1)} s de {durFonte.toFixed(1)} s · {manter.length} trecho(s) · {emendas.length} emenda(s)</span>
        {edicao.pedido && <span className="truncate text-zinc-500">“{edicao.pedido}”</span>}
      </div>

      <Linha rotulo="original">
        <div className="relative h-4 w-full rounded bg-zinc-800/60" title="trechos do vídeo original que ficaram">
          {manter.map(([a, b], i) => (
            <div key={i} data-trecho className="absolute top-0 h-full rounded bg-emerald-800/70"
              style={{ left: px(a, durFonte), width: px(b - a, durFonte) }} title={`${a.toFixed(2)}–${b.toFixed(2)} s`} />
          ))}
        </div>
      </Linha>

      <div className="relative flex cursor-pointer flex-col gap-1.5" onClick={clicar}>
        <Linha rotulo="vídeo">
          <div className="relative h-6 w-full rounded bg-zinc-800">
            {emendas.map((t, i) => (
              <div key={i} data-emenda className="absolute top-0 h-full w-px bg-amber-400/80" style={{ left: px(t, durSaida) }}
                title={`emenda em ${t.toFixed(2)} s`} />
            ))}
            {edicao.fundo && <span className="absolute left-1 top-1 text-[11px] text-zinc-300">fundo trocado</span>}
          </div>
        </Linha>
        <Linha rotulo="camadas">
          <div className="relative h-6 w-full rounded bg-zinc-900">
            {camadas.map((c, i) => (c.saida_t0 != null && c.saida_t1 != null) && (
              <div key={i} data-camada-versao
                className="absolute top-0.5 flex h-5 items-center overflow-hidden rounded bg-sky-800/80 px-1 text-[11px] text-sky-50"
                style={{ left: px(c.saida_t0, durSaida), width: px(c.saida_t1 - c.saida_t0, durSaida) }}
                title={`${c.rotulo || c.tipo} · ${c.saida_t0.toFixed(1)}–${c.saida_t1.toFixed(1)} s`}>
                <span className="truncate">{c.rotulo || c.tipo}</span>
              </div>
            ))}
          </div>
        </Linha>
        <Linha rotulo="legenda">
          <div className="relative h-5 w-full rounded bg-zinc-900">
            {leg?.estilo && (
              <div className="absolute inset-0.5 flex items-center rounded bg-violet-900/70 px-1 text-[11px] text-violet-100">
                <span className="truncate">{[leg.estilo, ...descreverAjustes(leg.ajustes)].join(" · ")}</span>
              </div>
            )}
          </div>
        </Linha>
        <div className="pointer-events-none absolute bottom-0 top-0 w-0.5 bg-emerald-400" data-cabeca-versao
          style={{ left: `calc(64px + (100% - 64px) * ${Math.min(1, tempo / Math.max(0.001, durSaida))})` }} />
      </div>
      {edicao.notas && <p className="text-zinc-500" title={edicao.notas}>notas do editor: {edicao.notas}</p>}
    </div>
  );
}

/** Os ajustes da legenda em palavras ("altura 79%", "destaque #D4AF37"). */
export function descreverAjustes(aj) {
  const nomes = { y_pct: (v) => `altura ${v}%`, tamanho: (v) => `letra ${v}px`,
    cor_destaque: (v) => `destaque #${String(v).replace("#", "")}`, cor: (v) => `cor #${String(v).replace("#", "")}`,
    max_palavras: (v) => `${v} palavras por vez`, maiusculas: (v) => (v ? "caixa alta" : "caixa baixa") };
  return Object.entries(aj || {}).map(([k, v]) => (nomes[k] ? nomes[k](v) : `${k} ${v}`));
}

function Linha({ rotulo, children }) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-14 shrink-0 text-right text-zinc-500">{rotulo}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
