import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, fechando, hex, molaReal, propsComuns, rgba, tom, vidro} from './comum';
import {familia} from './fontes';

export const graficoSchema = z.object({
  ...propsComuns,
  y: z.number().min(0).max(1).default(0.2),
  titulo: z.string().default(''),
  // 'linha' desenha a curva; 'barras' faz as barras crescerem
  formato: z.enum(['linha', 'barras']).default('linha'),
  pontos: z.array(z.object({rotulo: z.string(), valor: z.number()})).min(2).max(8).default([
    {rotulo: 'antes', valor: 20}, {rotulo: 'depois', valor: 80},
  ]),
  prefixo: z.string().default(''),
  sufixo: z.string().default(''),
  decimais: z.number().int().min(0).max(2).default(0),
  corCaixa: z.string().default('0C0C10'),
  // tamanho do painel em fração do quadro (o card cabe na faixa da tela dividida)
  largura_frac: z.number().min(0.3).max(1).default(0.9),
  altura_frac: z.number().min(0.12).max(0.6).default(0.3),
});

export type GraficoProps = z.infer<typeof graficoSchema>;

const fmt = (v: number, d: number) => v.toLocaleString('pt-BR', {minimumFractionDigits: d, maximumFractionDigits: d});

/** Gráfico de linha ou barras no padrão da referência (painel explicativo):
 *  título em caixa alta, eixo discreto, a curva se desenha (ou as barras
 *  crescem em cascata) e o último ponto ganha destaque com brilho. Só
 *  mostra os valores que vieram nas props (nunca calcula nem inventa). */
export const Grafico: React.FC<GraficoProps> = ({
  largura, altura, x, y, cor, corDestaque, fonte, escala, titulo, formato, pontos, prefixo, sufixo, decimais,
  corCaixa, largura_frac, altura_frac, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const W = largura * largura_frac * Math.min(1, escala);
  const H = altura * altura_frac * Math.min(1, escala);
  const u = H / 100;                                   // 1 unidade = 1 % da altura do painel
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const entra = molaReal(frame, fps, {dur: duracaoEntrada * 1.3, rebote: 0.1});
  const seg = frame / fps;
  const inicio = duracaoEntrada * 0.6;
  const fim = Math.max(inicio + 0.6, durationInFrames / fps - duracaoSaida - 0.5);
  const prog = interpolate(seg, [inicio, fim], [0, 1], {
    easing: Easing.bezier(0.45, 0, 0.2, 1), extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  const padX = W * 0.07;
  const topo = titulo ? H * 0.27 : H * 0.14;
  const rodape = H * 0.2;
  const areaW = W - padX * 2;
  const areaH = H - topo - rodape;
  const n = pontos.length;
  const valores = pontos.map((p) => p.valor);
  const maxV = Math.max(...valores);
  const minV = formato === 'barras' ? Math.min(0, ...valores) : Math.min(...valores);
  const faixa = maxV - minV || 1;
  const folga = formato === 'linha' ? faixa * 0.18 : 0;
  const yDe = (v: number) => topo + areaH - ((v - minV + (formato === 'linha' ? folga : 0)) / (faixa + folga * 1.6)) * areaH;
  const xDe = (i: number) => padX + (formato === 'linha' ? (n === 1 ? areaW / 2 : (i / (n - 1)) * areaW * 0.92 + areaW * 0.04)
                                  : (i + 0.5) * (areaW / n));
  const caminho = pontos.map((p, i) => `${i ? 'L' : 'M'}${xDe(i).toFixed(1)} ${yDe(p.valor).toFixed(1)}`).join(' ');
  const area = `${caminho} L${xDe(n - 1).toFixed(1)} ${topo + areaH} L${xDe(0).toFixed(1)} ${topo + areaH} Z`;
  const rotuloPx = Math.max(11, u * 6.2);
  const valorPx = Math.max(12, u * 7.5);
  const ultimo = n - 1;
  const gradId = 'g' + Math.round(W + H);

  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`, translate: '-50% -50%',
                   width: W, height: H, opacity: Math.min(1, entra * 1.5) * (1 - sai),
                   transform: `scale(${0.94 + 0.06 * entra - sai * 0.05}) translateY(${(1 - entra) * u * 6}px)`,
                   ...vidro(H * 0.07, corCaixa, 0.66), overflow: 'hidden'}}>
        {titulo ? (
          <div style={{position: 'absolute', left: padX, top: H * 0.07, right: padX, display: 'flex', alignItems: 'center',
                       gap: u * 3, fontFamily: 'Inter', fontWeight: 700, fontSize: Math.max(12, u * 7),
                       letterSpacing: u * 0.9, textTransform: 'uppercase', color: hex(corDestaque), whiteSpace: 'nowrap'}}>
            <span>{titulo}</span>
            <span style={{flex: 1, height: 1, background: `linear-gradient(90deg, ${rgba(corDestaque, 0.6)}, transparent)`}} />
          </div>
        ) : null}
        <svg width={W} height={H} style={{position: 'absolute', inset: 0}}>
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={hex(corDestaque)} stopOpacity={0.42} />
              <stop offset="100%" stopColor={hex(corDestaque)} stopOpacity={0} />
            </linearGradient>
          </defs>
          {[0, 1, 2].map((k) => (
            <line key={k} x1={padX} x2={W - padX} y1={topo + (areaH * k) / 2} y2={topo + (areaH * k) / 2}
                  stroke={rgba(cor, 0.1)} strokeWidth={1} strokeDasharray="4 6" />
          ))}
          {formato === 'linha' ? (
            <>
              <path d={area} fill={`url(#${gradId})`} opacity={Math.max(0, prog - 0.25) * 1.2} />
              <path d={caminho} fill="none" stroke={hex(corDestaque)} strokeWidth={Math.max(3, u * 1.3)} strokeLinecap="round"
                    strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - prog}
                    style={{filter: `drop-shadow(0 0 ${u * 1.6}px ${rgba(corDestaque, 0.7)})`}} />
            </>
          ) : null}
          {pontos.map((p, i) => {
            const t = n === 1 ? 1 : i / (n - 1);
            const quando = formato === 'linha' ? t : (i / n) * 0.85;
            const sobe = molaReal(frame, fps, {inicio: Math.round((inicio + quando * (fim - inicio)) * fps), dur: 0.5, rebote: 0.2});
            const eUlt = i === ultimo;
            const cx = xDe(i);
            const cy = yDe(p.valor);
            if (formato === 'barras') {
              const bw = Math.min(areaW / n * 0.58, u * 22);
              const base = yDe(Math.max(0, minV));
              const topoBarra = base - (base - cy) * Math.min(1, sobe);
              return (
                <g key={i}>
                  <rect x={cx - bw / 2} y={topoBarra} width={bw} height={Math.max(0, base - topoBarra)} rx={bw * 0.18}
                        fill={eUlt ? hex(corDestaque) : tom(cor, -0.55)} opacity={eUlt ? 1 : 0.9}
                        style={eUlt ? {filter: `drop-shadow(0 0 ${u * 1.6}px ${rgba(corDestaque, 0.6)})`} : undefined} />
                  <text x={cx} y={topoBarra - u * 1.8} textAnchor="middle" fontFamily={familia(fonte)} fontSize={eUlt ? valorPx * 1.15 : valorPx}
                        fill={eUlt ? hex(corDestaque) : hex(cor)} opacity={Math.min(1, sobe * 1.4)}>
                    {prefixo}{fmt(p.valor, decimais)}{sufixo}
                  </text>
                </g>
              );
            }
            const aparece = Math.min(1, Math.max(0, (prog - t + 0.04) * 12));
            return (
              <g key={i} opacity={aparece}>
                {eUlt ? <circle cx={cx} cy={cy} r={u * 4.6 * (0.9 + 0.1 * sobe)} fill={rgba(corDestaque, 0.22)} /> : null}
                <circle cx={cx} cy={cy} r={(eUlt ? u * 2.4 : u * 1.7) * Math.min(1, sobe)} fill={eUlt ? hex(corDestaque) : hex(cor)}
                        stroke={hex(corDestaque)} strokeWidth={Math.max(2, u * 0.7)} />
                <text x={Math.min(Math.max(cx, padX + valorPx * 1.2), W - padX - valorPx * 1.2)} y={cy - u * (eUlt ? 5.6 : 4.4)} textAnchor="middle"
                      fontFamily={familia(fonte)} fontSize={eUlt ? valorPx * 1.15 : valorPx}
                      fill={eUlt ? hex(corDestaque) : hex(cor)}>
                  {prefixo}{fmt(p.valor, decimais)}{sufixo}
                </text>
              </g>
            );
          })}
          {pontos.map((p, i) => {
            const meio = p.rotulo.length * rotuloPx * 0.29;        // meia largura estimada do rotulo
            const rx = Math.min(Math.max(xDe(i), meio + W * 0.03), W - meio - W * 0.03);
            return (
            <text key={'r' + i} x={rx} y={H - rodape * 0.38} textAnchor="middle" fontFamily="Inter" fontWeight={600}
                  fontSize={rotuloPx} fill={rgba(cor, 0.78)} opacity={Math.min(1, abrindo(frame, fps, 0.4, Math.round(inicio * fps)) * 1.2)}>
              {p.rotulo}
            </text>
            );
          })}
        </svg>
      </div>
    </AbsoluteFill>
  );
};
