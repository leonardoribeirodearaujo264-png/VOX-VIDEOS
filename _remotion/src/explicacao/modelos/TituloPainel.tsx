import React from 'react';
import {abrindo, ajustarCorpo, molaReal, partesDestaque, rgba} from '../../comum';
import type {BatidaDe, ModeloProps} from '../tipos';

/** Kicker pequeno espaçado + título grande no alto do painel. A palavra marcada com *asteriscos* acende na cor
 *  de destaque no instante em que é dita (`destaque_t`), com um traço que se desenha embaixo (ref01 "todas as *redes*"). */
export const TituloPainel: React.FC<ModeloProps<BatidaDe<'titulo_painel'>>> = ({b, lt, fps, W, H, u, tema}) => {
  const entra = molaReal(lt * fps, fps, {dur: 0.55, rebote: 0.12});
  // cabe no espaço do alto (H): tenta uma linha com corpo grande; senão duas linhas, com o corpo limitado pela altura
  const kickerPx = b.kicker ? Math.max(11, u * 3.6) * 1.9 : 0;
  const umaLinha = ajustarCorpo(b.texto, W * 0.9, u * 8.5, u * 5.6, 1, tema.fonteTitulo);
  const cabeEmUma = umaLinha.linhas.length === 1 && umaLinha.linhas[0].replace(/\*/g, '') === b.texto.replace(/\*/g, '');
  const duasLinhas = ajustarCorpo(b.texto, W * 0.9, Math.min(u * 8.5, (H * 0.86 - kickerPx) / 2.2), u * 4, 2, tema.fonteTitulo);
  const {fonte, linhas} = cabeEmUma ? umaLinha : duasLinhas;
  const acende = abrindo(lt * fps, fps, 0.35, Math.round((b.destaque_t ?? 0.45) * fps));
  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center',
                 justifyContent: 'center', textAlign: 'center', opacity: Math.min(1, entra * 1.6),
                 transform: `translateY(${(1 - Math.min(1, entra)) * -u * 5}px)`}}>
      {b.kicker ? (
        <div style={{fontFamily: tema.fonteCorpo, fontWeight: 700, fontSize: Math.max(11, u * 3.6), letterSpacing: u * 0.9,
                     textTransform: 'uppercase', color: tema.suave, marginBottom: u * 1.6}}>
          {b.kicker}
        </div>
      ) : null}
      {linhas.map((l, i) => (
        <div key={i} style={{fontFamily: tema.fonteTitulo, fontSize: fonte, lineHeight: 1.05, color: tema.texto,
                             whiteSpace: 'nowrap', textShadow: tema.claro ? 'none' : '0 2px 14px rgba(0,0,0,.45)'}}>
          {partesDestaque(l).map((p, j) => p.d ? (
            <span key={j} style={{position: 'relative', color: acende > 0.05 ? tema.destaque : tema.texto,
                                   textShadow: acende > 0.5 ? `0 0 ${u * 3}px ${rgba(tema.destaque, 0.45)}` : undefined}}>
              {p.t}
              <span style={{position: 'absolute', left: 0, right: 0, bottom: -fonte * 0.06, height: Math.max(3, fonte * 0.07),
                            borderRadius: fonte, background: tema.destaque, transformOrigin: 'left',
                            transform: `scaleX(${acende})`}} />
            </span>
          ) : <span key={j}>{p.t}</span>)}
        </div>
      ))}
    </div>
  );
};
