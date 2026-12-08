// Entrada e saída animadas — gêmeo de motor/animacao.py. O preview calcula
// o estado numérico por instante com estas funções e o aplica em CSS; o
// render reproduz o mesmo estado em expressões do ffmpeg. Os dois são
// comparados em casos/animacao.json.

export const TIPOS = ["aparecer", "deslizar_cima", "deslizar_baixo", "deslizar_esq", "deslizar_dir",
  "crescer", "encolher", "desfocar", "revelar", "nenhuma"];
export const EASES = ["linear", "suave", "elastica", "rebote"];
export const DESLOC = 0.12;
export const ESCALA_CRESCER = 0.55;
export const ESCALA_ENCOLHER = 1.35;
export const DESFOQUE_PX = 24;
export const FLUTUA_AMPL = 0.006;
export const FLUTUA_PERIODO = 2.6;

export const ROTULOS = {
  aparecer: "Aparecer suave", deslizar_cima: "Deslizar de cima", deslizar_baixo: "Deslizar de baixo",
  deslizar_esq: "Deslizar da esquerda", deslizar_dir: "Deslizar da direita", crescer: "Crescer (pop)",
  encolher: "Encolher", desfocar: "Desfoque para nítido", revelar: "Revelar (máscara)", nenhuma: "Nenhuma",
};
export const ROTULOS_EASE = { linear: "Linear", suave: "Suave", elastica: "Elástica", rebote: "Com rebote" };

export const PADRAO = {
  icone: { entrada: { tipo: "crescer", dur: 0.35, ease: "rebote" }, saida: { tipo: "encolher", dur: 0.25, ease: "suave" } },
  imagem: { entrada: { tipo: "deslizar_cima", dur: 0.45, ease: "suave" }, saida: { tipo: "deslizar_cima", dur: 0.35, ease: "suave" } },
  manchete: { entrada: { tipo: "deslizar_cima", dur: 0.45, ease: "suave" }, saida: { tipo: "deslizar_cima", dur: 0.35, ease: "suave" } },
  "3d": { entrada: { tipo: "aparecer", dur: 0.3, ease: "suave" }, saida: { tipo: "aparecer", dur: 0.3, ease: "suave" } },
  motion: { entrada: { tipo: "nenhuma", dur: 0, ease: "linear" }, saida: { tipo: "nenhuma", dur: 0, ease: "linear" } },
  marca: { entrada: { tipo: "aparecer", dur: 0.4, ease: "suave" }, saida: { tipo: "aparecer", dur: 0.4, ease: "suave" } },
};
const LEGADO = { pop: "crescer", fade: "aparecer", subir: "deslizar_baixo", nenhuma: "nenhuma" };

export function ease(nome, p) {
  p = Math.max(0, Math.min(1, Number(p)));
  if (nome === "linear") return p;
  if (nome === "elastica") {
    if (p === 0 || p === 1) return p;
    return Math.pow(2, -10 * p) * Math.sin((p * 10 - 0.75) * (2 * Math.PI / 3)) + 1;
  }
  if (nome === "rebote") {
    const n1 = 7.5625, d1 = 2.75;
    if (p < 1 / d1) return n1 * p * p;
    if (p < 2 / d1) { p -= 1.5 / d1; return n1 * p * p + 0.75; }
    if (p < 2.5 / d1) { p -= 2.25 / d1; return n1 * p * p + 0.9375; }
    p -= 2.625 / d1; return n1 * p * p + 0.984375;
  }
  return 1 - Math.pow(1 - p, 3);
}

export function normalizar(camada, tipoCamada = "icone") {
  const pad = PADRAO[tipoCamada] || PADRAO.icone;
  let ent = camada.entrada, sai = camada.saida;
  const durLegado = Number(camada.transicao || 0) || null;
  if (typeof ent === "string" || ent == null) {
    const tipo = ent != null ? (LEGADO[ent] || pad.entrada.tipo) : pad.entrada.tipo;
    ent = { tipo, dur: durLegado || pad.entrada.dur, ease: pad.entrada.ease };
    if (ent.tipo === "nenhuma") ent.dur = 0;
  }
  if (typeof sai === "string" || sai == null) {
    const tipo = sai != null ? (LEGADO[sai] || pad.saida.tipo) : pad.saida.tipo;
    sai = { tipo, dur: durLegado || pad.saida.dur, ease: pad.saida.ease };
    if (sai.tipo === "nenhuma") sai.dur = 0;
  }
  const ok = (a) => ({
    tipo: TIPOS.includes(a.tipo) ? a.tipo : "aparecer",
    dur: Math.max(0, Math.min(3, Number(a.dur || 0))),
    ease: EASES.includes(a.ease) ? a.ease : "suave",
  });
  return { entrada: ok(ent), saida: ok(sai), flutuar: !!camada.flutuar };
}

const r5 = (v) => Math.round(v * 100000) / 100000;

function parcial(tipo, q) {
  const s = { opacidade: 1, dx: 0, dy: 0, escala: 1, desfoque: 0, revelado: 1 };
  if (tipo === "aparecer") s.opacidade = q;
  else if (tipo === "deslizar_cima") { s.dy = -DESLOC * (1 - q); s.opacidade = Math.min(1, q * 1.6); }
  else if (tipo === "deslizar_baixo") { s.dy = DESLOC * (1 - q); s.opacidade = Math.min(1, q * 1.6); }
  else if (tipo === "deslizar_esq") { s.dx = -DESLOC * (1 - q); s.opacidade = Math.min(1, q * 1.6); }
  else if (tipo === "deslizar_dir") { s.dx = DESLOC * (1 - q); s.opacidade = Math.min(1, q * 1.6); }
  else if (tipo === "crescer") { s.escala = ESCALA_CRESCER + (1 - ESCALA_CRESCER) * q; s.opacidade = Math.min(1, q * 2); }
  else if (tipo === "encolher") { s.escala = ESCALA_ENCOLHER - (ESCALA_ENCOLHER - 1) * q; s.opacidade = Math.min(1, q * 2); }
  else if (tipo === "desfocar") { s.desfoque = DESFOQUE_PX * (1 - q); s.opacidade = Math.min(1, q * 1.5); }
  else if (tipo === "revelar") s.revelado = q;
  for (const k of Object.keys(s)) s[k] = r5(s[k]);
  return s;
}

/** Estado no instante t (0 = início da camada). */
export function estado(anim, t, durTotal) {
  const { entrada: ent, saida: sai } = anim;
  if (t < 0 || t > durTotal) return { ...parcial("aparecer", 0), visivel: false };
  const de = Math.min(ent.dur, durTotal / 2), ds = Math.min(sai.dur, durTotal / 2);
  let s;
  if (de > 0 && t < de && ent.tipo !== "nenhuma") s = parcial(ent.tipo, ease(ent.ease, t / de));
  else if (ds > 0 && t > durTotal - ds && sai.tipo !== "nenhuma") s = parcial(sai.tipo, ease(sai.ease, (durTotal - t) / ds));
  else s = parcial("aparecer", 1);
  if (anim.flutuar) s.dy = r5(s.dy + FLUTUA_AMPL * Math.sin(2 * Math.PI * t / FLUTUA_PERIODO));
  return { ...s, visivel: true };
}

/** Estilo CSS a aplicar POR CIMA da posição base (left/top em %, translate(-50%,-50%)).
 *  `larguraPx`/`alturaPx` = tamanho do palco, para converter dx/dy. */
export function estiloCss(st, larguraPx, alturaPx, rot = 0) {
  if (!st.visivel) return { display: "none" };
  const dx = st.dx * larguraPx, dy = st.dy * alturaPx;
  const css = {
    opacity: st.opacidade,
    transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) rotate(${rot}deg) scale(${st.escala})`,
  };
  if (st.desfoque > 0) css.filter = `blur(${(st.desfoque * larguraPx / 1080).toFixed(2)}px)`;
  if (st.revelado < 1) css.clipPath = `inset(0 ${((1 - st.revelado) * 100).toFixed(2)}% 0 0)`;
  return css;
}
