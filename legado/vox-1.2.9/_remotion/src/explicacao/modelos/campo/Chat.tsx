import React from 'react';
import {abrindo, contraste, molaReal, rgba, tom} from '../../../comum';
import type {BatidaDe, ModeloProps} from '../../tipos';
import {Avatar, BotaoEnviar, Colapso, TextoDigitado, clamp01, cores, cursorVisivel, digitados, duracaoDigitando} from './base';

/** Chat moderno (genérico): digita no campo de baixo, envia (o balão sobe para a conversa), aparecem os três pontos
 *  de "digitando…" do interlocutor e a resposta entra com a digitação revelada. */
export const Chat: React.FC<ModeloProps<BatidaDe<'campo_digitando'>>> = ({b, lt, dur, fps, W, H, u, tema}) => {
  const c = cores(tema);
  const f = lt * fps;
  const n = Array.from(b.texto).length;
  const rn = Array.from(b.resposta).length;
  const temResposta = rn > 0;

  // linha do tempo (segundos locais). O que vem depois do envio é reservado antes de dar tempo à digitação.
  const respDig = Math.min(Math.max(rn / 22, 0.7), 2.2);
  const cauda = 0.75 + (temResposta ? 0.55 + 0.95 + 0.25 + respDig + 0.45 : 0.9);
  const ini = 0.6;
  const fimDig = ini + duracaoDigitando(n, dur, dur - cauda - ini);
  const pronto = fimDig + 0.1;
  const aperta = pronto + 0.4;
  const envia = aperta + 0.14;
  const pontos = envia + 0.55;
  const resp = pontos + 0.95;
  const respIni = resp + 0.08;
  const respFim = respIni + respDig;

  const entra = molaReal(f, fps, {dur: 0.6, rebote: 0.15});
  const digProg = clamp01((lt - ini) / Math.max(0.1, fimDig - ini));
  const assenta = abrindo(f, fps, 0.5, Math.round(aperta * fps));
  const escala = (0.94 + 0.06 * Math.min(1, entra)) * (1 + 0.025 * digProg * (1 - assenta));
  const foco = abrindo(f, fps, 0.3, Math.round(ini * fps)) * (1 - abrindo(f, fps, 0.25, Math.round(envia * fps)));
  const enviado = lt >= envia;
  const nDig = enviado ? 0 : digitados(b.texto, lt, ini, fimDig);
  const digitando = lt >= ini && lt < fimDig + 0.3;
  const nResp = digitados(b.resposta, lt, respIni, respFim);

  const pUser = molaReal(f, fps, {inicio: Math.round(envia * fps), dur: 0.6, rebote: 0.18});
  const pDots = temResposta ? molaReal(f, fps, {inicio: Math.round(pontos * fps), dur: 0.45, rebote: 0.12}) * (1 - abrindo(f, fps, 0.28, Math.round(resp * fps))) : 0;
  const pResp = temResposta ? molaReal(f, fps, {inicio: Math.round(resp * fps), dur: 0.6, rebote: 0.15}) : 0;
  const recibo = abrindo(f, fps, 0.4, Math.round((envia + 0.55) * fps));

  const larg = Math.min(W * 0.86, 118 * u);
  const alto = H * 0.92;
  const outra = '#7f7bff';
  const corUser = tema.destaque;
  const textoUser = contraste(tema.destaque);
  const fonte = u * 4.3;

  return (
    <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
                 fontFamily: tema.fonteCorpo, opacity: Math.min(1, entra * 1.6)}}>
      <div style={{width: larg, height: alto, borderRadius: u * 5.5, boxSizing: 'border-box', display: 'flex', flexDirection: 'column',
                   background: c.cartao, border: `1px solid ${tema.borda}`, boxShadow: c.sombraCartao, overflow: 'hidden',
                   transform: `translateY(${(1 - Math.min(1, entra)) * u * 5}px) scale(${escala})`}}>
        {/* cabeçalho */}
        <div style={{display: 'flex', alignItems: 'center', gap: u * 2.2, padding: `${u * 2.6}px ${u * 3.4}px`, flexShrink: 0,
                     borderBottom: `1px solid ${rgba(tema.texto, 0.07)}`}}>
          <div style={{position: 'relative'}}>
            <Avatar size={u * 7.6} cor={outra} claro={tema.claro} />
            <div style={{position: 'absolute', right: -u * 0.2, bottom: -u * 0.1, width: u * 2.3, height: u * 2.3, borderRadius: u * 2.3,
                         background: '#2fd48f', border: `${u * 0.5}px solid ${tema.claro ? '#ffffff' : '#1b2138'}`, boxSizing: 'border-box'}} />
          </div>
          <div>
            <div style={{fontWeight: 700, fontSize: u * 4, color: tema.texto, lineHeight: 1.15}}>Assistente</div>
            <div style={{fontWeight: 500, fontSize: u * 3, color: temResposta && lt >= pontos && lt < resp ? tema.destaque : c.placeholder, lineHeight: 1.3}}>
              {temResposta && lt >= pontos && lt < resp ? 'digitando…' : 'online'}
            </div>
          </div>
        </div>

        {/* conversa: as linhas novas abrem espaço por baixo e empurram as antigas para cima */}
        <div style={{flex: 1, minHeight: 0, position: 'relative', overflow: 'hidden', display: 'flex', flexDirection: 'column',
                     justifyContent: 'flex-end', padding: `${u * 2.4}px ${u * 3.2}px 0`}}>
          <div style={{position: 'absolute', top: u * 2, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
            <span style={{fontWeight: 600, fontSize: u * 2.8, color: c.placeholder, background: c.campo, borderRadius: u * 3, padding: `${u * 0.7}px ${u * 2.2}px`}}>Hoje</span>
          </div>

          <Colapso p={pUser}>
            <div style={{display: 'flex', flexDirection: 'column', alignItems: 'flex-end', paddingBottom: u * 3.4,
                         opacity: clamp01(pUser * 1.5), transform: `translateY(${(1 - Math.min(1, pUser)) * u * 4}px)`}}>
              <div style={{maxWidth: '78%', fontWeight: 500, fontSize: fonte, lineHeight: 1.28, color: textoUser,
                           padding: `${u * 2.3}px ${u * 3.4}px`, overflowWrap: 'anywhere',
                           borderRadius: `${u * 4.4}px ${u * 4.4}px ${u * 1.2}px ${u * 4.4}px`,
                           background: `linear-gradient(160deg, ${tom(corUser, 0.12)} 0%, ${corUser} 100%)`,
                           boxShadow: `0 ${u * 0.5}px ${u * 1.8}px ${rgba(corUser, tema.claro ? 0.30 : 0.22)}`}}>
                {b.texto}
              </div>
              {!temResposta ? (
                <div style={{fontWeight: 600, fontSize: u * 2.7, color: c.placeholder, marginTop: u * 0.8, opacity: recibo}}>Entregue ✓✓</div>
              ) : null}
            </div>
          </Colapso>

          <Colapso p={pDots}>
            <div style={{display: 'flex', alignItems: 'flex-end', gap: u * 1.8, paddingBottom: u * 3.4, opacity: clamp01(pDots * 1.5),
                         transform: `translateY(${(1 - Math.min(1, pDots)) * u * 3}px)`}}>
              <Avatar size={u * 6.2} cor={outra} claro={tema.claro} />
              <div style={{display: 'flex', gap: u * 1.2, alignItems: 'center', background: c.campo, height: u * 7.4, padding: `0 ${u * 3.2}px`,
                           borderRadius: `${u * 4.4}px ${u * 4.4}px ${u * 4.4}px ${u * 1.2}px`}}>
                {[0, 1, 2].map((i) => {
                  const s = Math.max(0, Math.sin(lt * 9 - i * 0.95));
                  return <div key={i} style={{width: u * 1.7, height: u * 1.7, borderRadius: u * 2, background: rgba(tema.texto, 0.35 + 0.4 * s),
                                              transform: `translateY(${-s * u * 1.1}px)`}} />;
                })}
              </div>
            </div>
          </Colapso>

          <Colapso p={pResp}>
            <div style={{display: 'flex', alignItems: 'flex-end', gap: u * 1.8, paddingBottom: u * 3.4, opacity: clamp01(pResp * 1.5),
                         transform: `translateY(${(1 - Math.min(1, pResp)) * u * 3}px)`}}>
              <Avatar size={u * 6.2} cor={outra} claro={tema.claro} />
              <div style={{maxWidth: '78%', fontWeight: 500, fontSize: fonte, lineHeight: 1.28, padding: `${u * 2.3}px ${u * 3.4}px`,
                           background: c.campo, borderRadius: `${u * 4.4}px ${u * 4.4}px ${u * 4.4}px ${u * 1.2}px`}}>
                <TextoDigitado texto={b.resposta} n={nResp} cursor={lt >= respIni && lt < respFim + 0.25} cor={tema.texto} destaque={tema.destaque} u={u} />
              </div>
            </div>
          </Colapso>
        </div>

        {/* campo de mensagem */}
        <div style={{padding: `${u * 2.2}px ${u * 3}px ${u * 3}px`, flexShrink: 0}}>
          <div style={{position: 'relative', background: c.campo, borderRadius: u * 5.4, minHeight: u * 12, boxSizing: 'border-box',
                       display: 'flex', alignItems: 'center', padding: `${u * 1.7}px ${u * 13}px ${u * 1.7}px ${u * 3.6}px`,
                       border: `${Math.max(1.5, u * 0.22)}px solid ${foco > 0.01 ? rgba(tema.destaque, 0.6 * foco) : rgba(tema.texto, 0.07)}`,
                       boxShadow: foco > 0.01 ? `0 0 0 ${u * 0.9 * foco}px ${rgba(tema.destaque, 0.15 * foco)}` : 'none'}}>
            <div style={{fontWeight: 500, fontSize: u * 4.1, lineHeight: 1.28, position: 'relative', width: '100%'}}>
              {nDig === 0 ? (
                <span style={{position: 'absolute', left: u * 1.1, top: '50%', transform: 'translateY(-50%)', color: c.placeholder, whiteSpace: 'nowrap'}}>{b.placeholder}</span>
              ) : null}
              <TextoDigitado texto={b.texto} n={nDig} cursor={!enviado && lt >= ini * 0.6 && cursorVisivel(lt, digitando)} cor={tema.texto} destaque={tema.destaque} u={u} />
            </div>
            <div style={{position: 'absolute', right: u * 1.2, top: '50%', marginTop: -u * 4.6}}>
              <BotaoEnviar size={u * 9.2} tema={tema} lt={lt} fps={fps} pronto={pronto} aperta={aperta} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
