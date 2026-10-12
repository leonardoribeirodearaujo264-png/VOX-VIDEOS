import { useEffect, useMemo, useRef, useState } from "react";
import * as Ic from "../icones.jsx";

/**
 * Uma versão entregue pelo agente do "Editar com IA".
 *
 * O agente não mexe no project.json: ele entrega versoes/vN/ com o final.mp4
 * e o edicao.json. Aqui o preview TOCA o final.mp4 (o que a pessoa vê é o
 * arquivo entregue, sem recomposição) e a linha do tempo desenha os cortes e
 * as camadas do edicao.json. "Ajustar à mão" põe o MESMO projeto em modo à
 * mão: o editor recebe as camadas da versão (cortes, motion, imagens, @,
 * legenda) e "Salvar versão à mão" grava vN com origem "mao" na mesma lista.
 * Versão à mão ainda sem render (sem final.mp4) não toca: clicar nela volta
 * ao modo à mão partindo dela.
 */

/** O texto do botão da versão: o rótulo do backend ("v4 à mão") ou o id. */
export function rotuloVersao(v) {
  return v?.rotulo || v?.versao || "";
}

export function BarraVersoes({ versoes, atual, base, aoEscolher, aoEditor, aoAjustar, ajustando, aoSalvarEstilo,
  nomeInicial = null }) {
  if (!versoes?.length) return null;
  const selecionada = atual || base;   // versão da IA tocando ou a versão à mão de onde o editor partiu
  return (
    <div className="flex shrink-0 items-center gap-1.5 border-b border-zinc-800 bg-zinc-900/80 px-3 py-1.5"
      data-barra-versoes>
      <span className="text-[11px] text-zinc-500">Versões</span>
      {versoes.map((v) => {
        const semRender = !!v.sem_render;
        const ativa = atual === v.versao || (!atual && base === v.versao);
        return (
          // versão sem render não tem final.mp4 para tocar: abre no modo à mão
          <button key={v.versao} onClick={() => (semRender ? aoAjustar(v.versao) : aoEscolher(v.versao))}
            aria-pressed={ativa} disabled={semRender && ajustando}
            title={[rotuloVersao(v), v.pedido, v.notas, semRender ? "ainda sem render: abre no modo à mão; exporte para gerar o vídeo" : ""]
              .filter(Boolean).join(" — ")}
            data-versao={v.versao} data-origem={v.origem || "ia"} {...(semRender ? { "data-sem-render": "" } : {})}
            className={`flex items-center gap-1 rounded-r1 px-2 py-0.5 text-[12px] transition
              ${atual === v.versao ? "bg-emerald-700 text-white"
                : ativa ? "bg-amber-900/60 text-amber-50 ring-1 ring-amber-600" : "text-zinc-300 hover:bg-zinc-800"}`}>
            {v.origem === "mao" && <Ic.Lapis t={11} />}
            {rotuloVersao(v)}
            {semRender && <span className="h-1.5 w-1.5 rounded-full border border-amber-400" aria-label="sem render" />}
          </button>
        );
      })}
      <span className="flex-1" />
      {selecionada && aoSalvarEstilo && (
        <SalvarEstilo versao={selecionada} aoSalvar={aoSalvarEstilo} nomeInicial={nomeInicial} />
      )}
      {atual && (
        <button onClick={() => aoAjustar(atual)} disabled={ajustando} data-ajustar-a-mao
          title="Abre esta versão no editor deste projeto: cortes, camadas, @ e legenda ficam editáveis"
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

/** "Salvar como meu estilo": abre um campo para o nome e guarda o visual da
 *  versão escolhida (nomeInicial != null já nasce com o campo aberto). */
export function SalvarEstilo({ versao, aoSalvar, nomeInicial = null }) {
  const [nome, setNome] = useState(nomeInicial);   // null = campo fechado
  if (nome === null) {
    return (
      <button onClick={() => setNome("")} data-salvar-estilo
        title={`Guarda o visual da ${versao} (legenda, @, cores, fontes, motion) para aplicar em outros vídeos`}
        className="flex items-center gap-1 rounded-r1 border border-zinc-700 px-2 py-0.5 text-[12px] text-zinc-200 hover:border-emerald-700">
        Salvar como meu estilo
      </button>
    );
  }
  const salvar = (e) => {
    e?.preventDefault?.();
    const n = nome.trim();
    if (!n) return;
    aoSalvar(versao, n);
    setNome(null);
  };
  return (
    <form className="flex items-center gap-1" data-form-estilo onSubmit={salvar}>
      <input autoFocus value={nome} onChange={(e) => setNome(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Escape") setNome(null); }}
        placeholder="nome do estilo" data-campo="nome-estilo" aria-label="nome do estilo"
        className="w-36 rounded-r1 border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-[12px] text-zinc-100 outline-none focus:border-emerald-500" />
      <button type="submit" disabled={!nome.trim()} data-confirmar-estilo
        className="rounded-r1 bg-emerald-700 px-2 py-0.5 text-[12px] text-white hover:bg-emerald-600 disabled:opacity-50">
        Salvar
      </button>
      <button type="button" onClick={() => setNome(null)}
        className="rounded-r1 px-1.5 py-0.5 text-[12px] text-zinc-400 hover:text-zinc-100">cancelar</button>
    </form>
  );
}

/** A versão mais nova que o player consegue tocar (vN de maior N com
 *  final.mp4). Versão à mão sem render não toca: fica de fora. */
export function versaoMaisNova(versoes) {
  const num = (v) => Number(String(v?.versao || "").replace(/\D/g, "")) || 0;
  const tocaveis = (versoes || []).filter((v) => v?.versao && !v.sem_render);
  if (!tocaveis.length) return null;
  return tocaveis.reduce((a, b) => (num(b) > num(a) ? b : a)).versao;
}

/** Sai do modo à mão no backend e diz o que a tela faz em seguida: o projeto
 *  (já preparado), a lista, o aviso (se salvou vN) e a versão a mostrar. */
export async function sairDoModoMao(api, pid) {
  const r = await api.sairModoMao(pid);
  const versoes = r?.versoes || [];
  return {
    projeto: r?.projeto,
    versoes,
    aviso: r?.salvou ? `Suas mudanças foram salvas como ${r.salvou} à mão` : null,
    mostrar: versaoMaisNova(versoes),
  };
}

/** Faixa do modo à mão: deixa claro de qual versão a pessoa partiu, oferece
 *  gravar o que está no editor como uma versão nova na lista e sair do modo. */
export function BarraModoMao({ modo, aoSalvar, salvando, aoSair, saindo }) {
  if (!modo) return null;
  return (
    <div className="flex shrink-0 items-center gap-2 border-b border-amber-800/60 bg-amber-950/60 px-3 py-1.5 text-[12px]"
      data-barra-modo-mao role="status">
      <Ic.Lapis t={12} />
      <span className="font-semibold text-amber-100">
        Modo à mão{modo.base ? ` — partindo da ${modo.base}` : ""}
      </span>
      <span className="hidden truncate text-amber-200/70 md:inline">
        salve para criar a versão; exportar renderiza o vídeo dela
      </span>
      <span className="flex-1" />
      <button onClick={aoSalvar} disabled={salvando} data-salvar-mao
        title="Grava o que está no editor como uma versão nova na lista (o vídeo sai ao exportar)"
        className="rounded-r1 bg-amber-600 px-2.5 py-0.5 font-medium text-white hover:bg-amber-500 disabled:opacity-50">
        {salvando ? "salvando…" : "Salvar versão à mão"}
      </button>
      {aoSair && (
        <button onClick={aoSair} disabled={saindo || salvando} data-sair-mao
          title="Volta para as versões; se houver mudanças, elas são salvas como uma versão à mão"
          className="rounded-r1 border border-amber-700 px-2.5 py-0.5 text-amber-100 hover:bg-amber-900/60 disabled:opacity-50">
          {saindo ? "saindo…" : "Sair do modo à mão"}
        </button>
      )}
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

/** O projeto que volta do modo-mao, pronto para o editor.
 *
 *  O backend converte o edicao.json para os campos do editor (contrato,
 *  seção 3). Aqui só entram padrões seguros para o que a tela precisa e a
 *  conversão pode não mandar: id estável, motion já renderizado ("ok", o
 *  WebM veio da versão), escala/rot/opacidade das imagens e a @ ativa com
 *  tamanho. Nada que já veio é trocado.
 */
export function prepararModoMao(p) {
  if (!p) return p;
  const num = (v, d) => (Number.isFinite(Number(v)) ? Number(v) : d);
  const motion = (p.motion || []).map((m, i) => ({
    ...m,
    id: m.id ?? `k${i}`,
    estado: m.estado ?? (m.arquivo ? "ok" : m.estado),
    t0: num(m.t0, 0), t1: num(m.t1, num(m.t0, 0) + 3),
  }));
  const elementos = (p.elementos || []).map((e, i) => ({
    ...e,
    id: e.id ?? `e${i}`,
    t0: num(e.t0, 0), t1: num(e.t1, num(e.t0, 0) + 3),
    escala: num(e.escala, 0.8), rot: num(e.rot, 0), opacidade: num(e.opacidade, 1),
  }));
  const marca = p.marca && (p.marca.arroba || p.marca.logo)
    ? { ativa: true, ...p.marca, tamanho: num(p.marca.tamanho, 34) }
    : p.marca;
  return { ...p, motion, elementos, ...(marca !== undefined ? { marca } : {}) };
}
