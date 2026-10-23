import React from 'react';
import {abrindo, molaReal, rgba} from '../../../comum';
import type {BatidaDe, ModeloProps} from '../../tipos';
import {Avatar, BotaoEnviar, Colapso, Coracao, TextoDigitado, clamp01, cores, cursorVisivel, digitados, duracaoDigitando} from './base';

/** Campo de comentário de rede social (genérico): o texto é digitado com cursor, o botão de enviar acende, pulsa e
 *  é pressionado; o comentário "posta" subindo acima do campo, com "agora" e um coração que estoura. */
export const Comentario: React.FC<ModeloProps<BatidaDe<'campo_digitando'>>> = ({b, lt, dur, fps, W, u, tema}) => {
  const c = cores(tema);
  const f = lt * fps;
  const n = Array.from(b.texto).length;

  // linha do tempo (segundos locais): entra, digita ocupando a maior parte, acende, aperta, posta, curte
  const ini = 0.55;
  const fimDig = ini + duracaoDigitando(n, dur, 0.58 * dur - ini);
  const pronto = fimDig + 0.1;
  const aperta = pronto + Math.min(0.5, Math.max(0.3, (dur - pronto) * 0.2));
  const posta = aperta + 0.14;
  const curte = posta + 0.75;

  const entra = molaReal(f, fps, {dur: 0.6, rebote: 0.15});
  const digProg = clamp01((lt - ini) / Math.max(0.1, fimDig - ini));
  const assenta = abrindo(f, fps, 0.5, Math.round(aperta * fps));
  const escala = (0.94 + 0.06 * Math.min(1, entra)) * (1 + 0.03 * digProg * (1 - assenta));
  const foco = abrindo(f, fps, 0.3, Math.round(ini * fps)) * (1 - abrindo(f, fps, 0.25, Math.round(posta * fps)));
  const postado = lt >= posta;
  const nDig = postado ? 0 : digitados(b.texto, lt, ini, fimDig);
  const digitando = lt >= ini && lt < fimDig + 0.3;
  const slot = molaReal(f, fps, {inicio: Math.round(posta * fps), dur: 0.65, rebote: 0.12});
  const slotOp = abrindo(f, fps, 0.35, Math.round(posta * fps));
  const pulo = (lt - curte) / 0.55;
  const larg = Math.min(W * 0.88, 124 * u);
  const outra = '#7f7bff';

  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
                 fontFamily: tema.fonteCorpo, opacity: Math.min(1, entra * 1.6)}}>
      <div style={{width: larg, borderRadius: u * 5.5, padding: `${u * 3.4}px ${u * 3.4}px ${u * 3.4}px`, boxSizing: 'border-box',
                   background: c.cartao, border: `1px solid ${tema.borda}`, boxShadow: c.sombraCartao,
                   transform: `translateY(${(1 - Math.min(1, entra)) * u * 5}px) scale(${escala})`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: u * 1.6, marginBottom: u * 2.6}}>
          <div style={{fontWeight: 700, fontSize: u * 3.7, color: tema.texto, letterSpacing: -0.2}}>Comentários</div>
          <div style={{flex: 1, height: 1, background: rgba(tema.texto, 0.08)}} />
        </div>

        <Colapso p={slot}>
          <div style={{display: 'flex', gap: u * 2.2, paddingBottom: u * 3, opacity: slotOp, transform: `translateY(${(1 - Math.min(1, slot)) * u * 3}px)`}}>
            <Avatar size={u * 8.6} cor={tema.destaque} claro={tema.claro} />
            <div style={{flex: 1, minWidth: 0}}>
              <div style={{display: 'flex', alignItems: 'flex-start', gap: u * 2}}>
                <div style={{flex: '0 1 auto', minWidth: u * 22, background: c.campo, borderRadius: `${u * 1.4}px ${u * 4}px ${u * 4}px ${u * 4}px`,
                             padding: `${u * 2.2}px ${u * 3}px ${u * 2.5}px`}}>
                  <div style={{display: 'flex', alignItems: 'baseline', gap: u * 1.6}}>
                    <span style={{fontWeight: 700, fontSize: u * 3.7, color: tema.texto}}>Você</span>
                    <span style={{fontWeight: 500, fontSize: u * 3, color: c.placeholder}}>agora</span>
                  </div>
                  <div style={{fontWeight: 500, fontSize: u * 4.4, lineHeight: 1.28, color: tema.texto, marginTop: u * 0.8, overflowWrap: 'anywhere'}}>{b.texto}</div>
                </div>
                <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: u * 0.4, paddingTop: u * 1.6, flexShrink: 0}}>
                  <Coracao size={u * 5.4} p={lt >= curte ? 1 : 0} pulo={pulo} tema={tema} />
                  <span style={{fontWeight: 700, fontSize: u * 2.9, color: lt >= curte ? c.coracao : 'transparent'}}>1</span>
                </div>
              </div>
              <div style={{display: 'flex', gap: u * 3, marginTop: u * 1.2, paddingLeft: u * 1.4, fontWeight: 700, fontSize: u * 3.1, color: c.placeholder}}>
                <span>Curtir</span><span>Responder</span>
              </div>
            </div>
          </div>
        </Colapso>

        <div style={{display: 'flex', alignItems: 'center', gap: u * 2.2}}>
          <Avatar size={u * 9.4} cor={outra} claro={tema.claro} />
          <div style={{flex: 1, minWidth: 0, position: 'relative', background: c.campo, borderRadius: u * 5.2,
                       minHeight: u * 12.4, display: 'flex', alignItems: 'center', boxSizing: 'border-box',
                       padding: `${u * 1.8}px ${u * 13.4}px ${u * 1.8}px ${u * 3.4}px`,
                       border: `${Math.max(1.5, u * 0.22)}px solid ${foco > 0.01 ? rgba(tema.destaque, 0.6 * foco) : rgba(tema.texto, 0.07)}`,
                       boxShadow: foco > 0.01 ? `0 0 0 ${u * 0.9 * foco}px ${rgba(tema.destaque, 0.15 * foco)}` : 'none'}}>
            <div style={{fontWeight: 500, fontSize: u * 4.4, lineHeight: 1.28, position: 'relative', width: '100%'}}>
              {nDig === 0 ? (
                <span style={{position: 'absolute', left: u * 1.1, top: '50%', transform: 'translateY(-50%)', color: c.placeholder, whiteSpace: 'nowrap'}}>{b.placeholder}</span>
              ) : null}
              <TextoDigitado texto={b.texto} n={nDig} cursor={!postado && lt >= ini * 0.6 && cursorVisivel(lt, digitando)} cor={tema.texto} destaque={tema.destaque} u={u} />
            </div>
            <div style={{position: 'absolute', right: u * 1.4, top: '50%', marginTop: -u * 4.8}}>
              <BotaoEnviar size={u * 9.6} tema={tema} lt={lt} fps={fps} pronto={pronto} aperta={aperta} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
