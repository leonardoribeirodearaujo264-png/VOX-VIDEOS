// Props comuns a todas as composições do VOX e os helpers de acabamento
// (vidro, sombra, mola, entrada 3D, quebra de linhas) que a biblioteca
// premium compartilha.
//
// Toda composição é TRANSPARENTE (sem fundo): o VOX compõe o WebM com alfa
// por cima do vídeo, no tempo da timeline. Por isso nada aqui sabe de corte,
// de legenda ou de pessoa: recebe só o quadro (largura x altura), a duração
// em segundos e o que desenhar.
import type {CSSProperties} from 'react';
import {z} from 'zod';
import {Easing, interpolate, spring} from 'remotion';

export const propsComuns = {
  largura: z.number().int().min(16).default(1080),
  altura: z.number().int().min(16).default(1920),
  segundos: z.number().min(0.3).max(60).default(3),
  fps: z.number().int().min(1).max(60).default(30),
  // posição do CENTRO, em fração da tela (igual aos elementos do VOX)
  x: z.number().min(0).max(1).default(0.5),
  y: z.number().min(0).max(1).default(0.3),
  cor: z.string().default('FFFFFF'),
  corDestaque: z.string().default('FFD400'),
  fonte: z.string().default('Montserrat ExtraBold'),
  // escala relativa à largura do quadro (1 = tamanho base para 1080)
  escala: z.number().min(0.2).max(3).default(1),
  // rotação em graus (horário) em torno de (x, y) -- a mesma régua da caixa
  // de transformação do VOX
  rot: z.number().min(-180).max(180).default(0),
  // duração da entrada e da saída, em segundos, dentro do próprio clipe
  duracaoEntrada: z.number().min(0.05).max(3).default(0.45),
  duracaoSaida: z.number().min(0.05).max(3).default(0.3),
};

export const hex = (c: string) => '#' + (c || 'FFFFFF').replace('#', '');

/** `#RRGGBB` → [r, g, b]; aceita 3 ou 6 dígitos, com ou sem `#`. */
export const rgb = (c: string): [number, number, number] => {
  let h = (c || 'FFFFFF').replace('#', '').trim();
  if (h.length === 3) h = h.split('').map((d) => d + d).join('');
  const n = parseInt(h.slice(0, 6).padEnd(6, '0'), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

/** Cor com alfa, para fundos de vidro e brilhos. */
export const rgba = (c: string, a: number) => {
  const [r, g, b] = rgb(c);
  return `rgba(${r},${g},${b},${Math.max(0, Math.min(1, a))})`;
};

/** Mistura `c` com branco (t > 0) ou com preto (t < 0). */
export const tom = (c: string, t: number) => {
  const [r, g, b] = rgb(c);
  const alvo = t > 0 ? 255 : 0;
  const k = Math.min(1, Math.abs(t));
  const m = (v: number) => Math.round(v + (alvo - v) * k);
  return '#' + [m(r), m(g), m(b)].map((v) => v.toString(16).padStart(2, '0')).join('');
};

/** Mistura linear entre duas cores (t = 0 → a, t = 1 → b). */
export const misturar = (a: string, b: string, t: number) => {
  const A = rgb(a), B = rgb(b);
  const k = Math.max(0, Math.min(1, t));
  return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * k).toString(16).padStart(2, '0')).join('');
};

/** Preto ou branco, o que contrasta mais com `c` (texto sobre pílula). */
export const contraste = (c: string) => {
  const [r, g, b] = rgb(c);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.6 ? '#101014' : '#FFFFFF';
};

/** 0→1 na entrada, 1 no meio, 1→0 na saída, clampado. Regras do skill de
 *  timing: interpolate com faixa explícita em quadros, extrapolate clamp. */
export const envelope = (
  frame: number,
  fps: number,
  total: number,
  entrada = 0.4,
  saida = 0.3,
) => {
  const e = Math.max(1, Math.round(entrada * fps));
  const s = Math.max(1, Math.round(saida * fps));
  const abre = interpolate(frame, [0, e], [0, 1], {
    easing: Easing.bezier(0.16, 1, 0.3, 1),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fecha = interpolate(frame, [total - s, total], [1, 0], {
    easing: Easing.bezier(0.7, 0, 0.84, 0),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return Math.min(abre, fecha);
};

/** Progresso da entrada (0→1, suavizado) a partir do quadro `inicio`. */
export const abrindo = (frame: number, fps: number, dur: number, inicio = 0) =>
  interpolate(frame, [inicio, inicio + Math.max(1, Math.round(dur * fps))], [0, 1], {
    easing: Easing.bezier(0.16, 1, 0.3, 1),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/** Progresso da saída (0 = ainda inteiro, 1 = foi embora), nos últimos
 *  `dur` segundos do clipe. */
export const fechando = (frame: number, fps: number, total: number, dur: number) =>
  interpolate(frame, [total - Math.max(1, Math.round(dur * fps)), total], [0, 1], {
    easing: Easing.bezier(0.7, 0, 0.84, 0),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/** Mola sem rebote para o "pop" (Easing.spring é a recomendação oficial). */
export const mola = (frame: number, fps: number, dur = 0.5, de = 0.6, ate = 1) =>
  interpolate(frame, [0, Math.max(1, Math.round(dur * fps))], [de, ate], {
    easing: Easing.spring({damping: 14}),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/** Mola física do Remotion (`spring`), com rebote leve: de `de` até `ate`,
 *  começando no quadro `inicio`. `rebote` 0 = sem passar do alvo. */
export const molaReal = (
  frame: number,
  fps: number,
  opts: {de?: number; ate?: number; inicio?: number; rebote?: number; dur?: number} = {},
) => {
  const {de = 0, ate = 1, inicio = 0, rebote = 0.25, dur = 0.6} = opts;
  const v = spring({
    frame: Math.max(0, frame - inicio),
    fps,
    config: {damping: 200 * (1 - rebote) + 8, stiffness: 180, mass: 0.9},
    durationInFrames: Math.max(2, Math.round(dur * fps)),
  });
  return de + (ate - de) * v;
};

/** Vidro fosco: fundo translúcido escuro (ou na cor pedida), borda clara de
 *  1 px, brilho suave no topo e sombra macia. `tinta` é a cor do fundo. */
export const vidro = (
  raio: number,
  tinta = '0C0C10',
  opacidade = 0.62,
  borda = 1,
): CSSProperties => ({
  background: `linear-gradient(180deg, ${rgba('FFFFFF', 0.09)} 0%, ${rgba('FFFFFF', 0)} 38%), ${rgba(tinta, opacidade)}`,
  border: `${borda}px solid ${rgba('FFFFFF', 0.22)}`,
  borderRadius: raio,
  boxShadow: sombra(raio),
  backdropFilter: 'blur(22px) saturate(1.2)',
  WebkitBackdropFilter: 'blur(22px) saturate(1.2)',
});

/** Sombra em duas camadas (contato + ambiente): o "assentado" do motion
 *  design, sem mancha dura. `tam` dá a escala (use o raio ou a fonte). */
export const sombra = (tam: number, cor = '000000') =>
  `0 ${tam * 0.12}px ${tam * 0.35}px ${rgba(cor, 0.28)}, 0 ${tam * 0.5}px ${tam * 1.4}px ${rgba(cor, 0.38)}`;

/** Sombra de texto suave, proporcional ao corpo da fonte. */
export const sombraTexto = (fonte: number) =>
  `0 ${fonte * 0.03}px ${fonte * 0.08}px rgba(0,0,0,.45), 0 ${fonte * 0.1}px ${fonte * 0.3}px rgba(0,0,0,.4)`;

/** Entrada com leve inclinação 3D (rotateX/rotateY ~8° → 0, opacidade,
 *  deslize) e saída inversa. Devolve o estilo para pôr no elemento; o pai
 *  precisa de `perspective`. */
export const entrada3D = (
  frame: number,
  fps: number,
  total: number,
  entrada: number,
  saida: number,
  deslize = 40,
  graus = 8,
): CSSProperties => {
  const a = molaReal(frame, fps, {dur: Math.max(0.2, entrada * 1.4), rebote: 0.12});
  const f = fechando(frame, fps, total, saida);
  const t = Math.min(a, 1) * (1 - f);
  const rx = graus * (1 - a) - graus * 0.7 * f;
  const ry = -graus * (1 - a) + graus * 0.5 * f;
  return {
    opacity: Math.max(0, Math.min(1, a * 1.6)) * (1 - f),
    transform: `translateY(${deslize * (1 - a) + deslize * 0.5 * f}px) rotateX(${rx}deg) rotateY(${ry}deg) scale(${0.94 + 0.06 * t})`,
    transformStyle: 'preserve-3d',
  };
};

/** Divide o texto nas marcações `*palavra*`: cada parte diz se é destaque. */
export const partesDestaque = (texto: string): {t: string; d: boolean}[] => {
  const partes: {t: string; d: boolean}[] = [];
  const re = /\*([^*]+)\*/g;
  let i = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(texto)) !== null) {
    if (m.index > i) partes.push({t: texto.slice(i, m.index), d: false});
    partes.push({t: m[1], d: true});
    i = m.index + m[0].length;
  }
  if (i < texto.length) partes.push({t: texto.slice(i), d: false});
  return partes.length ? partes : [{t: texto, d: false}];
};

/** Largura média de um caractere em "em" por família (medida nas fontes do
 *  `public/fontes`, a olho em cima de uma frase comum). Serve para quebrar
 *  linhas e ajustar o corpo sem medir no DOM (o render é determinístico). */
export const LARGURA_EM: Record<string, number> = {
  'Montserrat ExtraBold': 0.6,
  Inter: 0.55,
  Anton: 0.42,
  'Bebas Neue': 0.4,
  'Poppins Bold': 0.62,
  'Poppins Black': 0.64,
  'Instrument Serif': 0.42,
};

/** Quebra `texto` em linhas que caibam em `larguraPx` com o corpo `fonte`
 *  (estimativa pela largura média). Respeita `\n` explícito. */
export const quebrarLinhas = (
  texto: string,
  larguraPx: number,
  fontePx: number,
  familia: string,
  maiusculas = false,
): string[] => {
  const em = (LARGURA_EM[familia] ?? 0.6) * (maiusculas ? 1.12 : 1);
  const max = Math.max(1, Math.floor(larguraPx / (fontePx * em)));
  const linhas: string[] = [];
  for (const par of texto.replace(/\r/g, '').split('\n')) {
    let atual = '';
    for (const pal of par.split(/\s+/).filter(Boolean)) {
      const tent = atual ? atual + ' ' + pal : pal;
      if (tent.replace(/\*/g, '').length <= max || !atual) atual = tent;
      else { linhas.push(atual); atual = pal; }
    }
    linhas.push(atual);
  }
  return linhas;
};

/** Maior corpo entre `maxPx` e `minPx` com que o texto cabe em `maxLinhas`
 *  dentro de `larguraPx`. Nunca devolve menos que `minPx`: aí o chamador
 *  corta (clamp) em vez de encolher mais. */
export const ajustarCorpo = (
  texto: string,
  larguraPx: number,
  maxPx: number,
  minPx: number,
  maxLinhas: number,
  familia: string,
  maiusculas = false,
): {fonte: number; linhas: string[]} => {
  let fonte = maxPx;
  let linhas = quebrarLinhas(texto, larguraPx, fonte, familia, maiusculas);
  while (linhas.length > maxLinhas && fonte > minPx) {
    fonte = Math.max(minPx, fonte - Math.max(1, maxPx * 0.04));
    linhas = quebrarLinhas(texto, larguraPx, fonte, familia, maiusculas);
  }
  return {fonte, linhas: linhas.slice(0, maxLinhas)};
};

/** Tremor de mão determinístico (soma de senos): -1..1, por quadro e semente. */
export const tremor = (t: number, semente = 0) =>
  (Math.sin(t * 7.3 + semente) * 0.5 + Math.sin(t * 13.1 + semente * 1.7) * 0.3 + Math.sin(t * 29.7 + semente * 0.3) * 0.2);
