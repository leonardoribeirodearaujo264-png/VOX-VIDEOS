import { useEffect, useRef, useState } from "react";
import * as Ic from "./icones.jsx";

export function Botao({ children, variante = "normal", icone: Ico, dica, ...r }) {
  const estilos = {
    normal: "bg-zinc-800 hover:bg-zinc-700 text-zinc-100 border-zinc-700",
    fantasma: "bg-transparent hover:bg-zinc-800 text-zinc-300 border-transparent",
    forte: "bg-emerald-500 hover:bg-emerald-400 text-zinc-950 border-emerald-400 font-semibold",
    perigo: "bg-red-500/15 hover:bg-red-500/25 text-red-300 border-red-500/40",
  };
  return (
    <button title={dica} {...r}
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5
        text-[12px] transition disabled:opacity-40 disabled:cursor-not-allowed
        ${estilos[variante]} ${r.className || ""}`}>
      {Ico && <Ico t={14} />}{children}
    </button>
  );
}

export function IconeBotao({ icone: Ico, dica, ativo, ...r }) {
  return (
    <button title={dica} aria-label={dica} {...r}
      className={`grid h-8 w-8 place-items-center rounded-md border transition
        disabled:opacity-30 disabled:cursor-not-allowed
        ${ativo ? "border-emerald-400/60 bg-emerald-500/15 text-emerald-300"
                : "border-zinc-700 bg-zinc-800/70 text-zinc-300 hover:bg-zinc-700"}
        ${r.className || ""}`}>
      <Ico t={15} />
    </button>
  );
}

export function Secao({ titulo, children, acao }) {
  return (
    <div className="border-b border-zinc-800 px-3 py-3">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-[.14em] text-zinc-500">
          {titulo}
        </h3>
        {acao}
      </div>
      <div className="space-y-2.5">{children}</div>
    </div>
  );
}

export function Linha({ rotulo, children, dica }) {
  return (
    <label title={dica} className="flex items-center justify-between gap-3">
      <span className="shrink-0 text-[11px] text-zinc-400">{rotulo}</span>
      <div className="flex min-w-0 flex-1 justify-end">{children}</div>
    </label>
  );
}

export function Slider({ valor, aoMudar, min, max, passo = 1, sufixo = "" }) {
  return (
    <div className="flex w-full items-center gap-2">
      <input type="range" min={min} max={max} step={passo} value={valor}
        onChange={(e) => aoMudar(parseFloat(e.target.value))}
        className="vox-slider h-1 flex-1 cursor-pointer appearance-none rounded bg-zinc-700" />
      <span className="w-12 shrink-0 text-right font-mono text-[11px] text-zinc-300">
        {Number.isInteger(valor) ? valor : valor.toFixed(2)}{sufixo}
      </span>
    </div>
  );
}

export function Numero({ valor, aoMudar, min, max, passo = 1, sufixo = "" }) {
  return (
    <div className="flex items-center gap-1">
      <input type="number" value={valor} min={min} max={max} step={passo}
        onChange={(e) => aoMudar(parseFloat(e.target.value))}
        className="w-16 rounded border border-zinc-700 bg-zinc-900 px-1.5 py-1
          text-right font-mono text-[11px] text-zinc-100 outline-none
          focus:border-emerald-500" />
      {sufixo && <span className="text-[11px] text-zinc-500">{sufixo}</span>}
    </div>
  );
}

export function Selecao({ valor, aoMudar, opcoes }) {
  return (
    <select value={valor} onChange={(e) => aoMudar(e.target.value)}
      className="max-w-[170px] rounded border border-zinc-700 bg-zinc-900 px-2 py-1
        text-[11px] text-zinc-100 outline-none focus:border-emerald-500">
      {opcoes.map((o) => (
        <option key={o.v} value={o.v}>{o.r}</option>
      ))}
    </select>
  );
}

export function Interruptor({ ligado, aoMudar }) {
  return (
    <button role="switch" aria-checked={ligado} onClick={() => aoMudar(!ligado)}
      className={`relative h-[18px] w-8 shrink-0 rounded-full transition
        ${ligado ? "bg-emerald-500" : "bg-zinc-700"}`}>
      <span className={`absolute top-[2px] h-[14px] w-[14px] rounded-full bg-white
        transition-all ${ligado ? "left-[16px]" : "left-[2px]"}`} />
    </button>
  );
}

const PALETA = [
  ["Branco", "FFFFFF"], ["Preto", "000000"], ["Vermelho", "FF2B2B"],
  ["Amarelo", "FFD400"], ["Verde", "2BE86B"], ["Azul", "2B8BFF"],
  ["Laranja", "FF6B2B"], ["Dourado", "C9A227"],
];

export function SeletorCor({ valor, aoMudar }) {
  const [aberto, setAberto] = useState(false);
  const caixa = useRef(null);
  useEffect(() => {
    if (!aberto) return;
    const fora = (e) => { if (!caixa.current?.contains(e.target)) setAberto(false); };
    document.addEventListener("mousedown", fora);
    return () => document.removeEventListener("mousedown", fora);
  }, [aberto]);

  const hex = String(valor || "FFFFFF").replace("#", "").toUpperCase();
  return (
    <div className="relative" ref={caixa}>
      <button onClick={() => setAberto((v) => !v)}
        className="flex items-center gap-1.5 rounded border border-zinc-700
          bg-zinc-900 px-1.5 py-1 hover:border-zinc-600">
        <span className="h-4 w-4 rounded-sm border border-white/25"
          style={{ background: "#" + hex }} />
        <span className="font-mono text-[11px] text-zinc-400">{hex}</span>
        <Ic.Baixo t={11} />
      </button>
      {aberto && (
        <div className="absolute right-0 z-50 mt-1 w-[184px] rounded-lg border
          border-zinc-700 bg-zinc-900 p-2 shadow-2xl">
          <div className="grid grid-cols-4 gap-1.5">
            {PALETA.map(([nome, c]) => (
              <button key={c} title={nome} onClick={() => { aoMudar(c); setAberto(false); }}
                className={`h-7 rounded border transition hover:scale-105
                  ${hex === c ? "border-emerald-400" : "border-white/15"}`}
                style={{ background: "#" + c }} />
            ))}
          </div>
          <div className="mt-2 flex items-center gap-1.5 border-t border-zinc-800 pt-2">
            <input type="color" value={"#" + hex}
              onChange={(e) => aoMudar(e.target.value.replace("#", "").toUpperCase())}
              className="h-7 w-9 cursor-pointer rounded border border-zinc-700 bg-zinc-900" />
            <input value={hex} maxLength={6}
              onChange={(e) => {
                const v = e.target.value.replace(/[^0-9a-fA-F]/g, "").toUpperCase();
                if (v.length === 6) aoMudar(v);
              }}
              className="w-full rounded border border-zinc-700 bg-zinc-950 px-1.5 py-1
                font-mono text-[11px] text-zinc-200 outline-none focus:border-emerald-500" />
          </div>
          <p className="mt-1 text-[11px] text-zinc-600">Personalizada</p>
        </div>
      )}
    </div>
  );
}

export function Abas({ abas, atual, aoMudar }) {
  return (
    <div className="flex shrink-0 overflow-x-auto border-b border-zinc-800 bg-zinc-900/60">
      {abas.map((a) => (
        <button key={a.id} onClick={() => aoMudar(a.id)}
          className={`flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2
            text-[11px] transition
            ${atual === a.id
              ? "border-emerald-400 text-emerald-300"
              : "border-transparent text-zinc-500 hover:text-zinc-300"}`}>
          {a.icone && <a.icone t={13} />}{a.nome}
        </button>
      ))}
    </div>
  );
}

export function Vazio({ children }) {
  return (
    <div className="grid h-full place-items-center p-6 text-center text-[11px]
      leading-relaxed text-zinc-600">{children}</div>
  );
}

export function tempo(s, comFrames = false, fps = 30) {
  if (!isFinite(s) || s < 0) s = 0;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const seg = Math.floor(s % 60);
  const f = Math.floor((s % 1) * fps);
  const p = (n, k = 2) => String(n).padStart(k, "0");
  return comFrames
    ? `${p(h)}:${p(m)}:${p(seg)}:${p(f)}`
    : `${p(m)}:${p(seg)}`;
}


/** Estados de carregando / vazio / erro, iguais em toda tela.
 *  `tipo`: "carregando" (barra opcional com `fracao` 0..1), "vazio" (titulo +
 *  frase + acao opcional) ou "erro" (motivo + acao). */
export function Estado({ tipo = "vazio", titulo, children, acao, aoAcao, fracao, className = "" }) {
  const cor = tipo === "erro" ? "border-red-900/60 bg-red-950/30 text-red-200"
    : tipo === "carregando" ? "border-zinc-800 bg-zinc-900/60 text-zinc-300"
      : "border-dashed border-zinc-700 bg-transparent text-zinc-400";
  return (
    <div className={`rounded-r2 border p-3 text-[11px] leading-relaxed ${cor} ${className}`} data-estado={tipo}>
      {titulo && <p className="mb-0.5 text-[12px] font-semibold text-zinc-100">{titulo}</p>}
      {children && <div>{children}</div>}
      {tipo === "carregando" && (
        <div className="mt-2 h-1 overflow-hidden rounded-full bg-zinc-800">
          <div className={`h-full bg-emerald-400 ${fracao == null ? "w-1/3 animate-pulse" : "transition-all"}`}
            style={fracao != null ? { width: `${Math.round(fracao * 100)}%` } : undefined} />
        </div>
      )}
      {acao && (
        <button onClick={aoAcao} className="mt-2 rounded-r1 border border-zinc-700 px-2 py-1 text-[11px] text-zinc-200 hover:border-emerald-500 hover:text-emerald-300">
          {acao}
        </button>
      )}
    </div>
  );
}
