import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {
  abrindo, ajustarCorpo, contraste, fechando, hex, misturar, mola, molaReal, partesDestaque,
  propsComuns, rgba, sombraTexto,
} from './comum';
import {familia} from './fontes';

export const tituloSchema = z.object({
  ...propsComuns,
  texto: z.string().default('TÍTULO'),
  subtexto: z.string().default(''),
  // compatibilidade: a animação antiga do estilo `destaque`
  entrada: z.enum(['pop', 'subir', 'digitar']).default('pop'),
  caixa: z.boolean().default(false),
  corCaixa: z.string().default('000000'),
  // estilo premium
  estilo: z.enum(['destaque', 'mascara', 'palavra', 'serif']).default('destaque'),
  // no estilo `destaque`: o que fica atrás da palavra marcada com *asteriscos*
  marcador: z.enum(['pilula', 'sublinhado']).default('sublinhado'),
  maiusculas: z.boolean().default(false),
  kicker: z.string().default(''),
});

export type TituloProps = z.infer<typeof tituloSchema>;

/** Título premium em quatro estilos:
 *  - `destaque`: a palavra marcada com `*asteriscos*` sai em corDestaque com
 *    pílula ou sublinhado que se desenha atrás dela;
 *  - `mascara`: revelação por máscara, linha a linha, de baixo para cima;
 *  - `palavra`: palavra por palavra com mola;
 *  - `serif`: editorial (Instrument Serif itálica), caixa alta opcional,
 *    kicker pequeno em caixa alta espaçada acima.
 *  Até 3 linhas, largura máxima 90 % do quadro, corpo auto-ajustado. */
export const Titulo: React.FC<TituloProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, texto, subtexto, entrada, caixa, corCaixa,
  estilo, marcador, maiusculas, kicker, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const fam = estilo === 'serif' ? 'Instrument Serif' : familia(fonte);
  const k = largura / 1080;
  const maxPx = k * (estilo === 'serif' ? 112 : 96) * escala;
  const minPx = k * 48 * escala;
  const {fonte: corpo, linhas} = ajustarCorpo(texto, largura * 0.9 - (caixa ? k * 60 : 0), maxPx,
                                              minPx, 3, fam, maiusculas);
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const entra = abrindo(frame, fps, duracaoEntrada);
  const corTexto = hex(cor);
  const tt = maiusculas ? ('uppercase' as const) : ('none' as const);

  // ---------------------------------------------------------- partes ----
  const linhaDestaque = (l: string, i: number) => {
    const partes = partesDestaque(l);
    const inicio = Math.round((duracaoEntrada * 0.6 + i * 0.08) * fps);
    const p = abrindo(frame, fps, 0.4, inicio);
    return (
      <div key={i} style={{whiteSpace: 'nowrap'}}>
        {partes.map((pt, j) => pt.d ? (
          <span key={j} style={{position: 'relative', display: 'inline-block', padding: `0 ${corpo * 0.08}px`,
                                margin: `0 -${corpo * 0.04}px`}}>
            <span style={{
              position: 'absolute', zIndex: 0,
              left: 0, right: 0,
              top: marcador === 'pilula' ? corpo * 0.02 : '58%',
              bottom: marcador === 'pilula' ? -corpo * 0.02 : corpo * 0.02,
              borderRadius: marcador === 'pilula' ? corpo * 0.22 : corpo * 0.06,
              backgroundColor: marcador === 'pilula' ? hex(corDestaque) : rgba(corDestaque, 0.32),
              transform: `scaleX(${p})`, transformOrigin: 'left center',
              boxShadow: marcador === 'pilula' ? `0 ${corpo * 0.08}px ${corpo * 0.3}px ${rgba(corDestaque, 0.35)}` : 'none',
            }} />
            <span style={{position: 'relative', zIndex: 1,
                          color: marcador === 'pilula' ? misturar(hex(corDestaque), contraste(corDestaque), p * 1.3) : hex(corDestaque),
                          textShadow: marcador === 'pilula' ? 'none' : undefined}}>
              {pt.t}
            </span>
          </span>
        ) : <span key={j}>{pt.t}</span>)}
      </div>
    );
  };

  const kickerEl = kicker ? (
    <div style={{fontFamily: 'Inter', fontWeight: 600, fontSize: Math.max(minPx * 0.5, corpo * 0.3),
                 letterSpacing: corpo * 0.09, textTransform: 'uppercase', color: hex(corDestaque),
                 marginBottom: corpo * 0.28, opacity: entra * (1 - sai), display: 'flex',
                 alignItems: 'center', justifyContent: 'center', gap: corpo * 0.25,
                 transform: `translateY(${(1 - entra) * corpo * 0.2}px)`}}>
      <span style={{width: corpo * 0.5, height: Math.max(1.5, corpo * 0.025), background: rgba(corDestaque, 0.8),
                    transform: `scaleX(${entra})`, transformOrigin: 'right'}} />
      <span>{kicker}</span>
      <span style={{width: corpo * 0.5, height: Math.max(1.5, corpo * 0.025), background: rgba(corDestaque, 0.8),
                    transform: `scaleX(${entra})`, transformOrigin: 'left'}} />
    </div>
  ) : null;

  const subEl = subtexto ? (
    <div style={{fontSize: Math.max(minPx * 0.6, corpo * 0.42), color: estilo === 'serif' ? corTexto : hex(corDestaque),
                 marginTop: corpo * 0.16, fontFamily: 'Inter', fontWeight: 600,
                 opacity: abrindo(frame, fps, 0.3, Math.round(duracaoEntrada * fps)) * (1 - sai),
                 letterSpacing: estilo === 'serif' ? corpo * 0.04 : 0,
                 textTransform: estilo === 'serif' ? 'uppercase' : 'none'}}>
      {subtexto}
    </div>
  ) : null;

  // --------------------------------------------------------- estilos ----
  let miolo: React.ReactNode;
  let estiloBloco: React.CSSProperties = {};
  if (estilo === 'mascara') {
    miolo = linhas.map((l, i) => {
      const atraso = Math.round(i * 0.09 * fps);
      const a = molaReal(frame, fps, {inicio: atraso, dur: duracaoEntrada * 1.6, rebote: 0.05});
      const desloc = (1 - a) * 110 + sai * 110;
      return (
        <div key={i} style={{overflow: 'hidden', padding: `0 ${corpo * 0.1}px`, margin: `0 -${corpo * 0.1}px`,
                             lineHeight: 1.08}}>
          <div style={{transform: `translateY(${desloc}%)`, whiteSpace: 'nowrap'}}>
            {partesDestaque(l).map((pt, j) => (
              <span key={j} style={{color: pt.d ? hex(corDestaque) : undefined}}>{pt.t}</span>
            ))}
          </div>
        </div>
      );
    });
  } else if (estilo === 'palavra') {
    let n = 0;
    miolo = linhas.map((l, i) => (
      <div key={i} style={{whiteSpace: 'nowrap', lineHeight: 1.08}}>
        {l.split(' ').map((pal, j, arr) => {
          const idx = n++;
          const inicio = Math.round(idx * 0.11 * fps);
          const a = molaReal(frame, fps, {inicio, dur: 0.55, rebote: 0.3});
          const d = /^\*.*\*$/.test(pal);
          return (
            <span key={j} style={{display: 'inline-block', marginRight: j < arr.length - 1 ? corpo * 0.25 : 0,
                                  transform: `scale(${0.4 + 0.6 * a}) translateY(${(1 - a) * corpo * 0.25}px)`,
                                  opacity: Math.min(1, a * 1.8) * (1 - sai),
                                  color: d ? hex(corDestaque) : undefined}}>
              {pal.replace(/\*/g, '')}
            </span>
          );
        })}
      </div>
    ));
  } else if (estilo === 'serif') {
    const a = molaReal(frame, fps, {dur: duracaoEntrada * 1.5, rebote: 0.05});
    miolo = linhas.map((l, i) => (
      <div key={i} style={{whiteSpace: 'nowrap', lineHeight: 1.1, fontStyle: 'italic',
                           letterSpacing: maiusculas ? corpo * 0.02 : 0}}>
        {partesDestaque(l).map((pt, j) => (
          <span key={j} style={{color: pt.d ? hex(corDestaque) : undefined}}>{pt.t}</span>
        ))}
      </div>
    ));
    estiloBloco = {
      opacity: Math.min(1, a * 1.4) * (1 - sai),
      transform: `translateY(${(1 - a) * corpo * 0.35 + sai * corpo * 0.2}px)`,
      filter: `blur(${(1 - a) * 6 + sai * 4}px)`,
    };
  } else {
    // destaque (com a animação antiga `entrada` por compatibilidade)
    const pop = entrada === 'pop' ? mola(frame, fps, duracaoEntrada + 0.1) : 1;
    const subir = entrada === 'subir' ? (1 - entra) * corpo * 0.8 : 0;
    const total = texto.replace(/\*/g, '').length;
    const nDig = entrada === 'digitar'
      ? Math.min(total, Math.floor(abrindo(frame, fps, Math.max(0.5, duracaoEntrada * 2.2)) * total)) : total;
    let visto = 0;
    const digitadas = linhas.map((l) => {
      const limpo = l.replace(/\*/g, '');
      const pode = Math.max(0, Math.min(limpo.length, nDig - visto));
      visto += limpo.length;
      return pode >= limpo.length ? l : limpo.slice(0, pode);
    });
    miolo = (entrada === 'digitar' ? digitadas : linhas).map(linhaDestaque);
    estiloBloco = {
      transform: `translateY(${subir + sai * corpo * 0.3}px) scale(${pop * (1 - sai * 0.08)})`,
      opacity: entra * (1 - sai),
    };
  }

  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`, translate: '-50% -50%',
                   maxWidth: largura * 0.9, textAlign: 'center',
                   padding: caixa ? `${corpo * 0.22}px ${corpo * 0.4}px` : 0,
                   borderRadius: caixa ? corpo * 0.24 : 0,
                   backgroundColor: caixa ? rgba(corCaixa, 0.86) : 'transparent',
                   boxShadow: caixa ? `0 ${corpo * 0.15}px ${corpo * 0.6}px rgba(0,0,0,.4)` : 'none',
                   opacity: caixa ? entra * (1 - sai) : 1}}>
        {kickerEl}
        <div style={{fontFamily: fam, color: corTexto, fontSize: corpo, lineHeight: 1.06,
                     textTransform: tt, textShadow: caixa ? 'none' : sombraTexto(corpo),
                     letterSpacing: estilo === 'serif' ? 0 : -corpo * 0.012, ...estiloBloco}}>
          {miolo}
        </div>
        {subEl}
      </div>
    </AbsoluteFill>
  );
};
