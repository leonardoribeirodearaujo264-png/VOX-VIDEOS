import React from 'react';

/** Marcas conhecidas do modelo `icones`: gradiente de marca aproximado + um glifo vetorial ESTILIZADO (desenhado
 *  aqui, sem copiar logotipo oficial pixel a pixel). Tudo em viewBox 100x100, glifo na faixa 22..78. Qualquer
 *  outra marca vira monograma sobre um gradiente derivado do nome (hash determinístico, nada aleatório). */

export interface MarcaDef {
  nome: string;
  /** gradiente linear de cima para baixo do fundo do ícone */
  topo: string;
  base: string;
  /** fundo radial opcional por cima do linear (Instagram) */
  radial?: {cx: number; cy: number; r: number; paradas: [number, string][]};
  glifo: () => React.ReactElement;
}

const B = '#ffffff';

const GLIFOS: Record<string, MarcaDef> = {
  instagram: {
    nome: 'Instagram', topo: '#c13584', base: '#833ab4',
    radial: {cx: 0.22, cy: 1.02, r: 1.08, paradas: [[0, '#fed576'], [0.22, '#fa8f21'], [0.5, '#d9317a'], [0.78, '#8a3ab9'], [1, '#4c5fd7']]},
    glifo: () => (
      <g>
        <rect x={25} y={25} width={50} height={50} rx={16} fill="none" stroke={B} strokeWidth={6.2} />
        <circle cx={50} cy={50} r={11.6} fill="none" stroke={B} strokeWidth={6.2} />
        <circle cx={65.2} cy={34.8} r={3.7} fill={B} />
      </g>
    ),
  },
  tiktok: {
    nome: 'TikTok', topo: '#2b2b31', base: '#050506',
    glifo: () => {
      const nota = 'M53 23 V60.5 a11.3 11.3 0 1 1 -11.3 -11.3 M53 23 c0.8 8.6 6.6 14 15.4 14.6';
      const tr = (c: string, dx: number, dy: number) => (
        <path d={nota} transform={`translate(${dx} ${dy})`} fill="none" stroke={c} strokeWidth={8} strokeLinecap="round" strokeLinejoin="round" />
      );
      return <g>{tr('#25f4ee', -2.6, -1.8)}{tr('#fe2c55', 2.6, 1.8)}{tr(B, 0, 0)}</g>;
    },
  },
  youtube: {
    nome: 'YouTube', topo: '#ff4b3e', base: '#d10a0a',
    glifo: () => (
      <g>
        <rect x={18} y={29} width={64} height={42} rx={13} fill={B} />
        <path d="M44 40.4 L44 59.6 L61 50 Z" fill="#e0120f" stroke="#e0120f" strokeWidth={4.4} strokeLinejoin="round" />
      </g>
    ),
  },
  linkedin: {
    nome: 'LinkedIn', topo: '#2f8fe0', base: '#0a5db0',
    glifo: () => (
      <g fill={B}>
        <circle cx={29.5} cy={30} r={6.6} />
        <rect x={23.5} y={41} width={12} height={34} rx={2.2} />
        <path d="M43.5 41 h11.4 v5.2 c2.2 -3.9 6.3 -6.2 11.5 -6.2 c10.2 0 13.6 6.6 13.6 16.2 V75 H67.8 V57.4 c0 -5 -1.9 -7.6 -6 -7.6 c-4.4 0 -6.4 3 -6.4 8 V75 H43.5 Z" />
      </g>
    ),
  },
  facebook: {
    nome: 'Facebook', topo: '#2ea0ff', base: '#0b5fe3',
    glifo: () => (
      <path fill={B} d="M54.4 80 V54 h9 l1.9 -11 H54.4 v-6.6 c0 -3.3 1.7 -5.3 5.6 -5.3 h5.7 V21.4 c-1.6 -.3 -5.1 -.7 -8.2 -.7 c-9.6 0 -15 5.5 -15 15.5 V43 H33 v11 h9.5 V80 Z" />
    ),
  },
  x: {
    nome: 'X', topo: '#34343a', base: '#000000',
    glifo: () => (
      <g stroke={B} strokeLinecap="round" fill="none">
        <path d="M27 24.5 L73 75.5" strokeWidth={9.4} />
        <path d="M72.5 24.5 L27.5 75.5" strokeWidth={5} />
      </g>
    ),
  },
  whatsapp: {
    nome: 'WhatsApp', topo: '#4fe274', base: '#0fa84a',
    glifo: () => (
      <g>
        <path d="M23.5 77 l4.6 -14.6 A27 27 0 1 1 37.6 72.4 Z" fill="none" stroke={B} strokeWidth={6} strokeLinejoin="round" />
        <path d="M40.5 37.5 c-1.8 1.6 -2.4 4.2 -1.2 7.4 c2.4 6 7.8 10.6 13.6 12.4 c2.8 .9 5 -.2 6.6 -2.4 l.4 -.6 c.4 -.7 .2 -1.3 -.4 -1.7 l-4.8 -2.7 c-.7 -.4 -1.4 -.3 -1.9 .4 l-1.6 1.9 c-3.2 -1.2 -6.6 -4.4 -8.2 -7.8 l1.6 -1.7 c.5 -.6 .6 -1.3 .2 -2 l-2.7 -4.7 c-.4 -.7 -1.3 -.8 -1.9 -.3 Z" fill={B} />
      </g>
    ),
  },
  telegram: {
    nome: 'Telegram', topo: '#37b6f2', base: '#1b8fd1',
    glifo: () => (
      <path fill={B} d="M21 47.6 L76.6 26 c2.6 -1 4.9 .7 4.1 4.1 L71.4 74.4 c-.7 3.2 -2.7 4 -5.4 2.5 L51.6 66.3 l-7 6.8 c-.8 .8 -1.5 1.4 -3.1 1.4 l1.1 -14.9 L69 34.6 c1.2 -1.1 -.3 -1.7 -1.8 -.7 L34.4 54.6 20.2 50.2 c-3.1 -1 -3.1 -2.2 .8 -2.6 Z" />
    ),
  },
  pinterest: {
    nome: 'Pinterest', topo: '#ef2f45', base: '#bd081c',
    glifo: () => (
      <g fill="none" stroke={B} strokeLinecap="round" strokeLinejoin="round" strokeWidth={6.2}>
        <path d="M45.6 52 L39.5 78" />
        <path d="M36.5 59 C27 50.5 32.4 28.6 51.6 27.4 C67.6 26.5 75.4 39.6 70.2 52.4 C66 62.6 54.4 64.6 49.6 57.6" />
      </g>
    ),
  },
  claude: {
    nome: 'Claude', topo: '#e9946f', base: '#c4623f',
    glifo: () => (
      <g stroke={B} strokeLinecap="round" strokeWidth={6.4}>
        {Array.from({length: 8}, (_, i) => {
          const a = (i * Math.PI) / 4 + Math.PI / 8, c = Math.cos(a), s = Math.sin(a), curto = i % 2 === 1;
          const r0 = 7, r1 = curto ? 25 : 31;
          return <line key={i} x1={50 + c * r0} y1={50 + s * r0} x2={50 + c * r1} y2={50 + s * r1} />;
        })}
      </g>
    ),
  },
  threads: {
    nome: 'Threads', topo: '#303036', base: '#050506',
    glifo: () => (
      <g fill="none" stroke={B} strokeLinecap="round" strokeLinejoin="round" strokeWidth={6.2}>
        <path d="M67.5 42 C64.4 28.6 38.6 26.6 33 47 C28.6 63 37.6 77.4 52.4 77 C66.4 76.6 71.6 63.4 65.4 55.4 C60.4 49 48 48.6 44.6 55.4 C41.4 61.6 49 67 55 63.6 C61.4 60 61.4 47 55.4 41.6" />
      </g>
    ),
  },
};

const ALIAS: Record<string, string> = {
  ig: 'instagram', insta: 'instagram', tt: 'tiktok', yt: 'youtube', li: 'linkedin', fb: 'facebook', face: 'facebook',
  twitter: 'x', xtwitter: 'x', zap: 'whatsapp', wpp: 'whatsapp', whats: 'whatsapp', zapzap: 'whatsapp', tg: 'telegram',
};

/** minúsculas, sem acento, sem espaço nem pontuação */
export const normalizar = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '');

export const marcaConhecida = (marca: string): MarcaDef | null => {
  const k = normalizar(marca);
  return GLIFOS[ALIAS[k] ?? k] ?? null;
};

/** hash FNV-1a de 32 bits: a mesma marca tem sempre a mesma cor */
const hash = (s: string) => {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h >>> 0;
};

const hsl = (h: number, s: number, l: number) => {
  const a = s * Math.min(l, 1 - l);
  const f = (n: number) => {
    const k = (n + h / 30) % 12;
    const c = l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1));
    return Math.round(c * 255).toString(16).padStart(2, '0');
  };
  return `#${f(0)}${f(8)}${f(4)}`;
};

/** Iniciais: duas palavras -> duas letras; uma palavra -> a primeira letra. */
export const monograma = (marca: string) => {
  const pal = marca.trim().split(/[\s\-_.]+/).filter(Boolean);
  if (!pal.length) return '?';
  const L = (p: string) => (p.match(/[A-Za-z0-9À-ɏ]/)?.[0] ?? p[0]).toUpperCase();
  return pal.length > 1 ? L(pal[0]) + L(pal[1]) : L(pal[0]);
};

/** Definição de uma marca qualquer: a conhecida ou um monograma com gradiente derivado do nome. */
export const definirMarca = (marca: string): MarcaDef => {
  const conhecida = marcaConhecida(marca);
  if (conhecida) return conhecida;
  let h = hash(normalizar(marca) || marca) % 360;
  if (h >= 35 && h < 115) h += 80;                       // amarelo-oliva fica sujo com glifo branco: empurra para verde-azulado
  const letras = monograma(marca);
  const corpo = letras.length > 1 ? 40 : 52;
  return {
    nome: marca.trim() || '?',
    topo: hsl(h, 0.72, 0.6), base: hsl((h + 28) % 360, 0.78, 0.4),
    glifo: () => (
      <text x={50} y={50} textAnchor="middle" dominantBaseline="central" fill="#fff" fontFamily="Inter" fontWeight={700}
            fontSize={corpo} letterSpacing={letras.length > 1 ? -1.5 : 0}>{letras}</text>
    ),
  };
};
