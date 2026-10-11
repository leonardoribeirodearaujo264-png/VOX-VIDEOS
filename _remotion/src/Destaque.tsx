import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, fechando, hex, propsComuns, rgba, tremor} from './comum';

export const destaqueSchema = z.object({
  ...propsComuns,
  forma: z.enum(['pilula', 'sublinhado', 'circulo', 'seta', 'risco']).default('sublinhado'),
  // tamanho da região a cobrir, em fração do quadro (x, y = centro)
  largura_frac: z.number().min(0.02).max(1).default(0.3),
  altura_frac: z.number().min(0.01).max(1).default(0.07),
  // espessura do traço (1 = 12 px em 1080), proporcional ao quadro
  espessura: z.number().min(0.3).max(3).default(1),
  // intensidade do tremor de mão (0 = reto)
  tremor: z.number().min(0).max(3).default(1),
});

export type DestaqueProps = z.infer<typeof destaqueSchema>;

type P = [number, number];

/** Pontos amostrados da forma, em px do quadro, com tremor de mão. */
const pontos = (forma: DestaqueProps['forma'], cx: number, cy: number, w: number, h: number,
                amp: number, n = 160): P[] => {
  const out: P[] = [];
  const j = (i: number, s: number) => tremor(i * 0.37, s) * amp;
  if (forma === 'sublinhado') {
    // de leve curvado, como caneta rápida: começa um pouco antes e acaba depois
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const xx = cx - w * 0.55 + w * 1.1 * t;
      const yy = cy + h * 0.5 + Math.sin(t * Math.PI) * h * 0.08 + j(i, 1);
      out.push([xx, yy]);
    }
  } else if (forma === 'risco') {
    // ida e meia volta, inclinado
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const ida = t < 0.62 ? t / 0.62 : 1 - (t - 0.62) / 0.38 * 0.55;
      const xx = cx - w * 0.55 + w * 1.1 * ida;
      const yy = cy + (ida - 0.5) * -h * 0.25 + (t >= 0.62 ? h * 0.18 : 0) + j(i, 2);
      out.push([xx, yy]);
    }
  } else if (forma === 'circulo') {
    // elipse à mão: 1,15 volta, raio oscilando, começa à esquerda
    const rx = w * 0.58, ry = h * 0.8;
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const a = Math.PI * 0.95 + t * Math.PI * 2.3;
      const r = 1 + 0.05 * Math.sin(t * 9) + (t > 0.85 ? (t - 0.85) * 0.45 : 0);
      out.push([cx + Math.cos(a) * rx * r + j(i, 3), cy + Math.sin(a) * ry * r + j(i, 4)]);
    }
  } else if (forma === 'pilula') {
    // contorno arredondado da região, começando à esquerda no meio
    const rr = Math.min(h * 0.8, w * 0.5);
    const L = cx - w * 0.6, R = cx + w * 0.6, T = cy - h * 0.8, B = cy + h * 0.8;
    const reta = (p0: P, p1: P, k: number) => {
      for (let i = 0; i < k; i++) {
        const t = i / k;
        out.push([p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t]);
      }
    };
    const arco = (ox: number, oy: number, a0: number, a1: number, k: number) => {
      for (let i = 0; i < k; i++) {
        const a = a0 + (a1 - a0) * (i / k);
        out.push([ox + Math.cos(a) * rr, oy + Math.sin(a) * rr]);
      }
    };
    const seg = Math.round(n / 8);
    arco(L + rr, cy, Math.PI, Math.PI * 1.5, seg);
    reta([L + rr, T], [R - rr, T], seg * 2);
    arco(R - rr, cy, -Math.PI * 0.5, 0, seg);
    reta([R, cy], [R, cy], 1);
    arco(R - rr, cy, 0, Math.PI * 0.5, seg);
    reta([R - rr, B], [L + rr, B], seg * 2);
    arco(L + rr, cy, Math.PI * 0.5, Math.PI * 1.08, seg);
    for (let i = 0; i < out.length; i++) {
      out[i] = [out[i][0] + j(i, 5), out[i][1] + j(i, 6)];
    }
    void T; void B;
  } else {
    // seta: curva do canto inferior esquerdo até o centro-direita, com a cabeça
    const x0 = cx - w * 0.5, y0 = cy + h * 0.5, x1 = cx + w * 0.4, y1 = cy - h * 0.3;
    const mx = cx - w * 0.1, my = cy + h * 0.9;
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const xx = (1 - t) * (1 - t) * x0 + 2 * (1 - t) * t * mx + t * t * x1;
      const yy = (1 - t) * (1 - t) * y0 + 2 * (1 - t) * t * my + t * t * y1;
      out.push([xx + j(i, 7), yy + j(i, 8)]);
    }
    // cabeça: volta pela aba de cima, retorna à ponta, aba de baixo
    const ang = Math.atan2(y1 - my, x1 - mx);
    const L2 = Math.max(h * 0.9, w * 0.12);
    const aba = (d: number): P => [x1 - Math.cos(ang + d) * L2, y1 - Math.sin(ang + d) * L2];
    const a1 = aba(0.5), a2 = aba(-0.5);
    for (let i = 0; i <= 12; i++) { const t = i / 12; out.push([x1 + (a1[0] - x1) * t, y1 + (a1[1] - y1) * t]); }
    for (let i = 0; i <= 12; i++) { const t = i / 12; out.push([a1[0] + (x1 - a1[0]) * t, a1[1] + (y1 - a1[1]) * t]); }
    for (let i = 0; i <= 12; i++) { const t = i / 12; out.push([x1 + (a2[0] - x1) * t, y1 + (a2[1] - y1) * t]); }
  }
  return out;
};

const comprimento = (ps: P[]) => {
  let L = 0;
  for (let i = 1; i < ps.length; i++) L += Math.hypot(ps[i][0] - ps[i - 1][0], ps[i][1] - ps[i - 1][1]);
  return L;
};

/** Destaque "desenhado à mão" na cor de destaque: pílula, sublinhado,
 *  círculo, seta ou risco. O traço se desenha (stroke-dashoffset) na
 *  entrada, com leve tremor de mão, e se apaga na saída (desfaz o traço
 *  pelo começo). Posicionado por x,y (centro) e largura/altura em fração
 *  do quadro, para cobrir uma palavra da legenda ou uma região de card. */
export const Destaque: React.FC<DestaqueProps> = ({
  largura, altura, x, y, corDestaque, escala, forma, largura_frac, altura_frac, espessura,
  tremor: forcaTremor, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const k = largura / 1080;
  const w = largura * largura_frac, h = altura * altura_frac;
  const cx = largura * x, cy = altura * y;
  const grosso = k * 12 * espessura * escala;
  const ps = pontos(forma, cx, cy, w, h, grosso * 0.16 * forcaTremor);
  const L = comprimento(ps);
  const entra = abrindo(frame, fps, duracaoEntrada);
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  // tremor "vivo" depois de desenhado: a mão não fica parada
  const vivo = forcaTremor * grosso * 0.08;
  const dx = tremor(frame / fps * 1.3, 11) * vivo, dy = tremor(frame / fps * 1.1, 12) * vivo;
  const d = 'M ' + ps.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' L ');
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <svg width={largura} height={altura} viewBox={`0 0 ${largura} ${altura}`}
           style={{position: 'absolute', left: 0, top: 0, overflow: 'visible',
                   filter: `drop-shadow(0 ${grosso * 0.3}px ${grosso * 0.6}px ${rgba('000000', 0.35)})`,
                   transform: `translate(${dx}px, ${dy}px)`}}>
        {/* traço de baixo: mais largo e translúcido, dá corpo de marcador */}
        <path d={d} fill="none" stroke={rgba(corDestaque, 0.35)} strokeWidth={grosso * 1.7}
              strokeLinecap="round" strokeLinejoin="round"
              strokeDasharray={L} strokeDashoffset={L * (1 - entra) - L * sai} />
        <path d={d} fill="none" stroke={hex(corDestaque)} strokeWidth={grosso}
              strokeLinecap="round" strokeLinejoin="round"
              strokeDasharray={L} strokeDashoffset={L * (1 - entra) - L * sai} />
      </svg>
    </AbsoluteFill>
  );
};
