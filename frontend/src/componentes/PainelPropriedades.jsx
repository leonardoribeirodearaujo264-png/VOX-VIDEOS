import { EASES, ROTULOS, ROTULOS_EASE, TIPOS, normalizar } from "../animacao.js";

/**
 * Painel de propriedades da camada selecionada: X, Y, largura, rotação e
 * opacidade em números; entrada e saída (tipo, duração, suavização);
 * flutuação; travar. Aparece sobre o preview quando algo está selecionado.
 *
 * `camada` é a visão normalizada que o App monta: { tipo, rotulo, x, y, w,
 * rot, opacidade, entrada, saida, flutuar, travado, podeRedimensionar,
 * podeGirar, temAnimacao }. `aoMudar(patch)` recebe campos normalizados e o
 * App traduz para o campo real de cada tipo (tamanho/escala/etc).
 */
export default function PainelPropriedades({ camada, aoMudar, aoFechar, aoApagar, aoDuplicar }) {
  if (!camada) return null;
  const an = normalizar(camada, camada.tipoAnim || "icone");
  const num = (v, casas = 3) => (v == null ? "" : Number(v).toFixed(casas));
  const campo = (rotulo, valor, aoSetar, { passo = 0.01, min, max, casas = 3, largura = "w-[72px]" } = {}) => (
    <label className="flex items-center gap-1 text-[10px] text-zinc-500">
      {rotulo}
      <input type="number" step={passo} min={min} max={max} value={num(valor, casas)}
        onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) aoSetar(v); }}
        disabled={camada.travado}
        className={`${largura} rounded border border-zinc-700 bg-zinc-950 px-1 py-0.5 text-right text-[11px] text-zinc-200 disabled:opacity-50`} />
    </label>
  );
  const sel = (valor, opcoes, aoSetar, rotulos) => (
    <select value={valor} onChange={(e) => aoSetar(e.target.value)} disabled={camada.travado}
      className="rounded border border-zinc-700 bg-zinc-950 px-1 py-0.5 text-[11px] text-zinc-200 disabled:opacity-50">
      {opcoes.map((o) => <option key={o} value={o}>{rotulos[o] || o}</option>)}
    </select>
  );
  return (
    <div className="absolute left-2 top-2 z-30 w-[300px] rounded-lg border border-zinc-700 bg-zinc-900/95 p-2 shadow-2xl"
      data-painel="propriedades">
      <div className="mb-1.5 flex items-center gap-2">
        <span className="text-[11px] font-semibold text-zinc-200">{camada.rotulo}</span>
        <span className="flex-1" />
        <button onClick={() => aoMudar({ travado: !camada.travado })}
          title={camada.travado ? "Destravar: a IA e o layout voltam a poder mover" : "Travar: ninguém move (nem a IA)"}
          className={`rounded px-1.5 py-0.5 text-[10px] ${camada.travado ? "bg-amber-500 text-zinc-950" : "border border-zinc-700 text-zinc-400 hover:text-zinc-200"}`}>
          {camada.travado ? "travado" : "travar"}
        </button>
        {aoDuplicar && (
          <button onClick={aoDuplicar} title="Duplicar" className="rounded border border-zinc-700 px-1.5 py-0.5 text-[10px] text-zinc-400 hover:text-zinc-200">duplicar</button>
        )}
        {aoApagar && (
          <button onClick={aoApagar} title="Apagar (Delete)" className="rounded border border-red-900 px-1.5 py-0.5 text-[10px] text-red-300 hover:bg-red-950">apagar</button>
        )}
        <button onClick={aoFechar} className="text-zinc-500 hover:text-zinc-200">×</button>
      </div>
      <div className="flex flex-wrap gap-x-2 gap-y-1">
        {campo("X", camada.x, (v) => aoMudar({ x: v }), { min: 0, max: 1 })}
        {campo("Y", camada.y, (v) => aoMudar({ y: v }), { min: 0, max: 1 })}
        {camada.podeRedimensionar && campo("larg", camada.w, (v) => aoMudar({ w: v }), { min: 0.02, max: 1 })}
        {camada.podeGirar && campo("rot°", camada.rot ?? 0, (v) => aoMudar({ rot: v }), { passo: 1, min: -180, max: 180, casas: 0, largura: "w-[56px]" })}
        {camada.temOpacidade && campo("opac", camada.opacidade ?? 1, (v) => aoMudar({ opacidade: v }), { passo: 0.05, min: 0, max: 1, casas: 2, largura: "w-[56px]" })}
        {camada.temProfundidade && (
          <label className="flex items-center gap-1 text-[10px] text-zinc-500" title="Atrás: a pessoa passa na frente da camada (título atrás da cabeça). A exportação recorta a pessoa.">
            prof.
            {sel(camada.profundidade || "frente", ["frente", "atras", "fundo"],
              (v) => aoMudar({ profundidade: v }),
              { frente: "Frente", atras: "Atrás da pessoa", fundo: "Fundo" })}
          </label>
        )}
      </div>
      {camada.temAnimacao && (
        <div className="mt-1.5 space-y-1 border-t border-zinc-800 pt-1.5">
          {[["entrada", "Entrada"], ["saida", "Saída"]].map(([k, r]) => (
            <div key={k} className="flex items-center gap-1 text-[10px] text-zinc-500">
              <span className="w-10">{r}</span>
              {sel(an[k].tipo, TIPOS, (v) => aoMudar({ [k]: { ...an[k], tipo: v } }), ROTULOS)}
              <input type="number" step={0.05} min={0} max={3} value={an[k].dur}
                onChange={(e) => aoMudar({ [k]: { ...an[k], dur: Math.max(0, Math.min(3, parseFloat(e.target.value) || 0)) } })}
                disabled={camada.travado} title="duração (s)"
                className="w-[52px] rounded border border-zinc-700 bg-zinc-950 px-1 py-0.5 text-right text-[11px] text-zinc-200" />
              {sel(an[k].ease, EASES, (v) => aoMudar({ [k]: { ...an[k], ease: v } }), ROTULOS_EASE)}
            </div>
          ))}
          <label className="flex items-center gap-1 text-[10px] text-zinc-500">
            <input type="checkbox" checked={!!an.flutuar} onChange={(e) => aoMudar({ flutuar: e.target.checked })}
              disabled={camada.travado} />
            flutuação leve enquanto está na tela
          </label>
        </div>
      )}
    </div>
  );
}
