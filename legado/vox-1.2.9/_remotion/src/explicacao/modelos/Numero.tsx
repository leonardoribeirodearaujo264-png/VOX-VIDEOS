import React from 'react';
import {Easing, interpolate} from 'remotion';
import {abrindo, molaReal, rgba} from '../../comum';
import type {BatidaDe, ModeloProps} from '../tipos';

const fmt = (v: number, d: number) => v.toLocaleString('pt-BR', {minimumFractionDigits: d, maximumFractionDigits: d});

/** Número grande que conta (referência 4: "02 → 18 andares", "R$ 810.000"). Serifado, com unidade e rótulo.
 *  `cronometro`: anel radial que se enche enquanto o número sobe ("30 segundos"). Só mostra o valor recebido. */
export const Numero: React.FC<ModeloProps<BatidaDe<'numero'>>> = ({b, lt, fps, W, H, u, tema}) => {
  const entra = molaReal(lt * fps, fps, {dur: 0.6, rebote: 0.18});
  const prog = interpolate(lt, [0.15, 0.15 + b.duracao], [0, 1], {
    easing: Easing.bezier(0.22, 1, 0.36, 1), extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const valor = b.de + (b.valor - b.de) * prog;
  const chegou = lt >= 0.15 + b.duracao;
  const batida = chegou ? 1 + 0.05 * Math.exp(-(lt - 0.15 - b.duracao) / 0.12) : 1;
  const texto = `${b.prefixo}${fmt(valor, b.decimais)}`;
  const rotuloAcende = abrindo(lt * fps, fps, 0.4, Math.round((0.15 + b.duracao * 0.55) * fps));
  const grande = Math.min(H * 0.5, W * 0.2);

  if (b.variante === 'cronometro') {
    const R = Math.min(H * 0.38, W * 0.28);
    const C = 2 * Math.PI * R;
    return (
      <div style={{position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', opacity: Math.min(1, entra * 1.5),
                   transform: `scale(${0.9 + 0.1 * Math.min(1, entra)})`}}>
        <svg width={R * 2.6} height={R * 2.6} viewBox={`${-R * 1.3} ${-R * 1.3} ${R * 2.6} ${R * 2.6}`}
             style={{position: 'absolute', overflow: 'visible'}}>
          {Array.from({length: 60}, (_, i) => {
            const a = (i / 60) * Math.PI * 2 - Math.PI / 2;
            const longo = i % 5 === 0;
            return <line key={i} x1={Math.cos(a) * R * 1.08} y1={Math.sin(a) * R * 1.08}
                         x2={Math.cos(a) * R * (longo ? 1.2 : 1.14)} y2={Math.sin(a) * R * (longo ? 1.2 : 1.14)}
                         stroke={rgba(tema.texto, longo ? 0.5 : 0.22)} strokeWidth={longo ? 3 : 2} strokeLinecap="round" />;
          })}
          <circle r={R} fill="none" stroke={rgba(tema.texto, 0.12)} strokeWidth={u * 2.4} />
          <circle r={R} fill="none" stroke={tema.destaque} strokeWidth={u * 2.4} strokeLinecap="round"
                  strokeDasharray={C} strokeDashoffset={C * (1 - prog)} transform="rotate(-90)"
                  style={{filter: `drop-shadow(0 0 ${u * 2}px ${rgba(tema.destaque, 0.6)})`}} />
        </svg>
        <div style={{position: 'relative', textAlign: 'center', transform: `scale(${batida})`}}>
          <div style={{fontFamily: tema.fonteSerif, fontStyle: 'italic', fontWeight: 800, fontSize: R * 0.9, lineHeight: 1,
                       color: tema.texto, fontVariantNumeric: 'tabular-nums'}}>
            {texto}<span style={{fontSize: R * 0.34, marginLeft: R * 0.06, color: tema.destaque}}>{b.sufixo}</span>
          </div>
          {b.rotulo ? <div style={{fontFamily: tema.fonteCorpo, fontWeight: 700, fontSize: Math.max(11, u * 3.4), letterSpacing: u * 0.7,
                                   textTransform: 'uppercase', color: tema.suave, marginTop: u * 1.4, opacity: rotuloAcende}}>{b.rotulo}</div> : null}
        </div>
      </div>
    );
  }
  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center',
                 justifyContent: 'center', opacity: Math.min(1, entra * 1.5), transform: `scale(${(0.92 + 0.08 * Math.min(1, entra)) * batida})`}}>
      {b.kicker ? <div style={{fontFamily: tema.fonteCorpo, fontWeight: 700, fontSize: Math.max(11, u * 3.6), letterSpacing: u * 0.9,
                               textTransform: 'uppercase', color: tema.suave, marginBottom: u * 1.2}}>{b.kicker}</div> : null}
      <div style={{fontFamily: tema.fonteSerif, fontStyle: 'italic', fontWeight: 800, fontSize: grande, lineHeight: 1, whiteSpace: 'nowrap',
                   color: tema.texto, fontVariantNumeric: 'tabular-nums',
                   textShadow: tema.claro ? 'none' : `0 0 ${u * 5}px ${rgba(tema.destaque, 0.28)}`}}>
        {texto}
        {b.sufixo ? <span style={{fontFamily: tema.fonteCorpo, fontStyle: 'normal', fontWeight: 600, fontSize: grande * 0.3,
                                  color: tema.destaque, marginLeft: grande * 0.08}}>{b.sufixo}</span> : null}
      </div>
      <div style={{height: Math.max(3, u * 0.7), width: grande * 1.4 * Math.min(1, prog * 1.4), marginTop: u * 2,
                   borderRadius: u, background: `linear-gradient(90deg, transparent, ${tema.destaque}, transparent)`}} />
      {b.rotulo ? <div style={{fontFamily: tema.fonteCorpo, fontWeight: 600, fontSize: Math.max(13, u * 4.6), color: tema.suave,
                               marginTop: u * 2, opacity: rotuloAcende, transform: `translateY(${(1 - rotuloAcende) * u * 2}px)`}}>{b.rotulo}</div> : null}
    </div>
  );
};
