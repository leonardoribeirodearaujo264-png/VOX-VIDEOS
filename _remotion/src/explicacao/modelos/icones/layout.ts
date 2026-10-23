// Geometria do modelo `icones` (pura, sem React): onde cada ícone fica, qual o tamanho e a elipse da órbita.
// Tudo em px do espaço do modelo (W x H), centro de cada ícone em (x, y).

export interface Slot {x: number; y: number; /** 0 (longe, topo da órbita) .. 1 (perto, embaixo) */ prof: number}
export interface Disposicao {
  s: number;                                          // lado do ícone
  rotuloPx: number;                                   // corpo do rótulo
  slots: Slot[];
  hub?: {x: number; y: number; s: number};
  anel?: {cx: number; cy: number; rx: number; ry: number};
}

const colunas = (n: number) => (n <= 1 ? 1 : n <= 4 ? 2 : n <= 6 ? 3 : 4);
const rotulo = (s: number) => Math.max(28, s * 0.18);

export const dispGrade = (n: number, W: number, H: number): Disposicao => {
  const cols = colunas(n), rows = Math.ceil(n / cols);
  const sV = (H * 0.94) / (rows * 1.32 + (rows - 1) * 0.2);
  const sH = (W * 0.94) / ((cols - 1) * (cols <= 2 ? 2 : 1.6) + 1.2);
  const s = Math.min(sV, sH, H * 0.44, W * 0.28);
  const total = rows * 1.32 * s + (rows - 1) * 0.2 * s;
  const topo = (H - total) / 2;
  const slots: Slot[] = [];
  for (let i = 0; i < n; i++) {
    const r = Math.floor(i / cols), j = i % cols;
    const naLinha = Math.min(cols, n - r * cols);
    slots.push({x: W / 2 + (j - (naLinha - 1) / 2) * s * (cols <= 2 ? 2 : 1.6), y: topo + r * 1.52 * s + s / 2, prof: 0.5});
  }
  return {s, rotuloPx: rotulo(s), slots};
};

/** ângulos (graus) dos n itens na órbita. Sem hub, o primeiro fica no alto e os outros seguem no sentido horário
 *  (2 itens: esquerda e direita). Com hub, gira o conjunto até nenhum cair embaixo do hub (onde fica o rótulo dele). */
const angulos = (n: number, comHub: boolean) => {
  if (!comHub) {
    if (n === 1) return [0];
    if (n === 2) return [180, 0];
    return Array.from({length: n}, (_, i) => -90 + (360 * i) / n);
  }
  const base = (d: number) => Array.from({length: n}, (_, i) => -90 - 180 / n + d + (360 * i) / n);
  const dist = (a: number) => Math.abs((((a - 90) % 360) + 540) % 360 - 180);   // distância angular até "embaixo"
  if (n === 1) return [-20];
  for (let d = 0; d < 360; d += 5) {
    for (const sinal of [1, -1]) {
      const a = base(d * sinal);
      if (a.every((v) => dist(v) >= 34)) return a;
    }
  }
  return base(0);
};

interface Caixa {x0: number; x1: number; y0: number; y1: number}
const bate = (a: Caixa, b: Caixa) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

const montarOrbita = (n: number, W: number, H: number, comHub: boolean, s: number): Disposicao & {livre: boolean} => {
  const pad = H * 0.02;
  const acima = 0.62 * s, abaixo = 1.0 * s;               // quanto o ícone (e o rótulo) passam do ponto central
  const ry = Math.max(s * 0.6, (H - 2 * pad - acima - abaixo) / 2);
  const cy = pad + acima + ry;
  const rx = Math.min(W * 0.5 - 0.95 * s - 10, ry * 3.1);
  const cx = W / 2;
  const slots = angulos(n, comHub).map((g) => {
    const a = (g * Math.PI) / 180;
    return {x: cx + Math.cos(a) * rx, y: cy + Math.sin(a) * ry, prof: (Math.sin(a) + 1) / 2};
  });
  const rotuloPx = rotulo(s);
  const caixas: Caixa[] = slots.map((p) => ({x0: p.x - 0.68 * s, x1: p.x + 0.68 * s, y0: p.y - 0.6 * s, y1: p.y + 0.95 * s}));
  if (comHub) {
    const h = s * 1.5;
    caixas.push({x0: cx - 0.62 * h, x1: cx + 0.62 * h, y0: cy - 0.62 * h, y1: cy + 1.07 * h + 2 * rotuloPx});
  }
  const livre = caixas.every((c, i) => caixas.every((o, j) => j <= i || !bate(c, o)));
  return {s, rotuloPx, slots, hub: comHub ? {x: cx, y: cy, s: s * 1.5} : undefined, anel: {cx, cy, rx, ry}, livre};
};

/** Órbita: o maior ícone com que nenhum rótulo/ícone/hub encosta em outro (encolhe de 4 em 4 % até caber). */
export const dispOrbita = (n: number, W: number, H: number, comHub: boolean): Disposicao => {
  let s = Math.min(H * (comHub ? 0.22 : 0.27), W * 0.14);
  const minimo = s * 0.55;
  let d = montarOrbita(n, W, H, comHub, s);
  while (!d.livre && s > minimo) { s *= 0.96; d = montarOrbita(n, W, H, comHub, s); }
  const {livre: _livre, ...res} = d;
  return res;
};
