import React, {useLayoutEffect, useRef, useState} from 'react';
import {abrindo, contraste, misturar, molaReal, rgba, tom} from '../../../comum';
import type {Tema} from '../../tipos';

// Peças compartilhadas do modelo `campo_digitando`: tudo é função pura do tempo local `lt` (nada de timers).

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/** Ritmo humano da digitação: cada caractere pesa um pouco diferente e depois de espaço/pontuação há uma pausa.
 *  Devolve quantos caracteres já foram digitados em `lt` (digitação de `ini` a `fim`). Determinístico. */
export const digitados = (texto: string, lt: number, ini: number, fim: number): number => {
  const chars = Array.from(texto);
  const n = chars.length;
  if (n === 0 || lt <= ini) return 0;
  if (lt >= fim) return n;
  const pesos = chars.map((c, i) => {
    const r = Math.abs(Math.sin(i * 12.9898 + 4.1) * 43758.5453) % 1;
    return 0.7 + 0.8 * r + (c === ' ' ? 0.7 : /[,.!?;:]/.test(c) ? 1.4 : 0);
  });
  const total = pesos.reduce((a, b) => a + b, 0);
  const alvo = ((lt - ini) / (fim - ini)) * total;
  let acc = 0;
  for (let i = 0; i < n; i++) {
    acc += pesos[i];
    if (acc > alvo) return i;
  }
  return n;
};

/** Duração da digitação: ~6 caracteres por segundo, no mínimo 1,2 s ou 30 % da batida (texto curto não vira um
 *  "plof"), sem passar de `teto`. */
export const duracaoDigitando = (n: number, dur: number, teto: number) =>
  Math.min(Math.max(n / 6, 1.2, 0.3 * dur), Math.max(0.6, teto));

/** Piscar do cursor: sólido enquanto digita, pisca depois. */
export const cursorVisivel = (lt: number, digitando: boolean) => digitando || Math.floor(lt / 0.5) % 2 === 0;

/** Cores de superfície derivadas do tema (campo cinza-claro no claro, vidro branco a 8 % no escuro). */
export const cores = (tema: Tema) => ({
  campo: tema.claro ? '#f1f2f6' : 'rgba(255,255,255,0.085)',
  placeholder: rgba(tema.texto, 0.42),
  cartao: tema.claro ? '#ffffff' : tema.superficie,
  sombraCartao: tema.claro
    ? '0 2px 6px rgba(30,34,60,.06), 0 18px 40px rgba(30,34,60,.12), 0 40px 90px rgba(30,34,60,.10)'
    : '0 2px 6px rgba(0,0,0,.25), 0 22px 50px rgba(0,0,0,.40), 0 50px 110px rgba(0,0,0,.35)',
  inativo: tema.claro ? '#d5d8e2' : '#363c54',
  coracao: '#ff4d6d',
});

/** Altura animada de 0 até a altura real do conteúdo (medida no DOM): a linha nova "abre espaço" e o resto da
 *  conversa se acomoda em volta, sem precisar saber o tamanho do texto de antemão. */
export const Colapso: React.FC<{p: number; children: React.ReactNode}> = ({p, children}) => {
  const ref = useRef<HTMLDivElement>(null);
  const [h, setH] = useState<number | null>(null);
  useLayoutEffect(() => {
    const v = ref.current ? ref.current.offsetHeight : null;
    if (v !== null && v !== h) setH(v);
  });
  if (p <= 0.001) return null;
  const k = clamp01(p);
  return (
    <div style={{height: h === null ? undefined : h * k, overflow: 'hidden', flexShrink: 0}}>
      <div ref={ref}>{children}</div>
    </div>
  );
};

/** Avatar genérico: círculo em gradiente com silhueta (nada de foto, nada de marca). */
export const Avatar: React.FC<{size: number; cor: string; claro: boolean}> = ({size, cor, claro}) => (
  <div style={{width: size, height: size, borderRadius: size, flexShrink: 0, position: 'relative', overflow: 'hidden',
               background: `linear-gradient(145deg, ${tom(cor, 0.28)} 0%, ${cor} 55%, ${tom(cor, -0.32)} 100%)`,
               boxShadow: `0 ${size * 0.05}px ${size * 0.16}px ${rgba(cor, claro ? 0.38 : 0.28)}, inset 0 0 0 ${Math.max(1, size * 0.03)}px ${rgba('#ffffff', 0.35)}`}}>
    <svg width={size} height={size} viewBox="0 0 40 40" style={{position: 'absolute', inset: 0}}>
      <circle cx="20" cy="15.5" r="6.4" fill={rgba('#ffffff', 0.92)} />
      <path d="M6.5 40c0-8.2 6-13 13.5-13s13.5 4.8 13.5 13z" fill={rgba('#ffffff', 0.92)} />
    </svg>
  </div>
);

/** Texto que vai sendo digitado. O texto inteiro fica no fluxo (o resto invisível), então as quebras de linha e
 *  a altura do campo são as finais desde o primeiro quadro; o cursor é uma barra fina logo depois do último
 *  caractere digitado. */
export const TextoDigitado: React.FC<{
  texto: string; n: number; cursor: boolean; cor: string; destaque: string; u: number;
}> = ({texto, n, cursor, cor, destaque, u}) => {
  const chars = Array.from(texto);
  const dito = chars.slice(0, n).join('');
  const resto = chars.slice(n).join('');
  return (
    <span style={{color: cor, overflowWrap: 'anywhere'}}>
      {dito}
      <span style={{display: 'inline-block', width: 0, position: 'relative', height: '1em', verticalAlign: 'text-bottom'}}>
        <span style={{position: 'absolute', left: u * 0.15, top: '-0.04em', width: Math.max(2, u * 0.5), height: '1.12em',
                      borderRadius: u, background: destaque, opacity: cursor ? 1 : 0,
                      boxShadow: cursor ? `0 0 ${u * 1.2}px ${rgba(destaque, 0.55)}` : 'none'}} />
      </span>
      <span style={{opacity: 0}}>{resto}</span>
    </span>
  );
};

/** Botão de enviar: cinza apagado, ganha a cor de destaque ao terminar de digitar, pulsa chamando o toque e, quando
 *  é pressionado, encolhe e solta uma onda (ripple) a partir do centro. */
export const BotaoEnviar: React.FC<{
  size: number; tema: Tema; lt: number; fps: number; pronto: number; aperta: number;
}> = ({size, tema, lt, fps, pronto, aperta}) => {
  const c = cores(tema);
  const f = lt * fps;
  const ativo = abrindo(f, fps, 0.28, Math.round(pronto * fps)) * (1 - abrindo(f, fps, 0.3, Math.round((aperta + 0.2) * fps)));
  const ap = lt - aperta;
  const aperto = ap < 0 ? 0 : ap < 0.09 ? ap / 0.09 : Math.max(0, 1 - (ap - 0.09) / 0.2);
  const salto = lt < pronto ? 0 : molaReal(f, fps, {inicio: Math.round(pronto * fps), dur: 0.5, rebote: 0.5}) * (1 - abrindo(f, fps, 0.2, Math.round(aperta * fps)));
  const escala = 1 + 0.1 * salto - 0.14 * aperto;
  const ripple = ap < 0 ? 0 : clamp01(ap / 0.55);
  const anel = lt > pronto + 0.25 && lt < aperta ? ((lt - pronto - 0.25) % 0.8) / 0.8 : -1;
  const fundo = misturar(c.inativo, tema.destaque, ativo);
  const icone = misturar(tema.claro ? '#ffffff' : '#8a91ab', contraste(tema.destaque), ativo);
  return (
    <div style={{position: 'relative', width: size, height: size, flexShrink: 0, transform: `scale(${escala})`}}>
      {anel >= 0 ? (
        <div style={{position: 'absolute', inset: 0, borderRadius: size, border: `${Math.max(2, size * 0.05)}px solid ${rgba(tema.destaque, 0.6 * (1 - anel))}`,
                     transform: `scale(${1 + anel * 0.55})`}} />
      ) : null}
      <div style={{position: 'absolute', inset: 0, borderRadius: size, overflow: 'hidden',
                   background: `linear-gradient(160deg, ${tom(fundo, ativo * 0.14)} 0%, ${fundo} 100%)`,
                   boxShadow: ativo > 0.02 ? `0 ${size * 0.12}px ${size * 0.4}px ${rgba(tema.destaque, 0.5 * ativo)}` : 'none'}}>
        {ripple > 0 && ripple < 1 ? (
          <div style={{position: 'absolute', left: '50%', top: '50%', width: size * 2.2, height: size * 2.2, borderRadius: size * 2.2,
                       marginLeft: -size * 1.1, marginTop: -size * 1.1, background: rgba('#ffffff', 0.5 * (1 - ripple)),
                       transform: `scale(${0.1 + 0.9 * ripple})`}} />
        ) : null}
        <svg width={size} height={size} viewBox="0 0 24 24" style={{position: 'absolute', inset: 0, transform: `translateY(${-size * 0.04 * ativo}px)`}}>
          <path d="M12 18.2V6M6.4 11.6 12 6l5.6 5.6" fill="none" stroke={icone} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
    </div>
  );
};

/** Coração que "estoura" ao curtir: contorno, depois preenchido com um pulo e partículas em anel. */
export const Coracao: React.FC<{size: number; p: number; tema: Tema; pulo: number}> = ({size, p, tema, pulo}) => {
  const c = cores(tema);
  const cheio = p > 0.02;
  const escala = cheio ? 1 + 0.38 * Math.sin(Math.min(1, pulo) * Math.PI) : 1;
  const q = clamp01(pulo);
  return (
    <div style={{position: 'relative', width: size, height: size, flexShrink: 0}}>
      {cheio && q < 1 ? Array.from({length: 6}, (_, i) => {
        const a = (i / 6) * Math.PI * 2 - Math.PI / 2;
        const r = size * (0.55 + 0.6 * q);
        return <div key={i} style={{position: 'absolute', left: '50%', top: '50%', width: size * 0.13, height: size * 0.13, borderRadius: size,
                                    marginLeft: -size * 0.065 + Math.cos(a) * r, marginTop: -size * 0.065 + Math.sin(a) * r,
                                    background: c.coracao, opacity: (1 - q) * 0.9, transform: `scale(${1 - q * 0.5})`}} />;
      }) : null}
      <svg width={size} height={size} viewBox="0 0 24 24" style={{position: 'absolute', inset: 0, transform: `scale(${escala})`,
                                                              filter: cheio ? `drop-shadow(0 ${size * 0.08}px ${size * 0.2}px ${rgba(c.coracao, 0.5)})` : 'none'}}>
        <path d="M12 20.6s-7.6-4.7-9.4-9.6C1.5 7.7 3.6 4.6 6.8 4.6c2 0 3.6 1 5.2 3 1.6-2 3.2-3 5.2-3 3.2 0 5.3 3.1 4.2 6.4-1.8 4.9-9.4 9.6-9.4 9.6z"
              fill={cheio ? c.coracao : 'none'} stroke={cheio ? c.coracao : rgba(tema.texto, 0.45)} strokeWidth="1.8" strokeLinejoin="round" />
      </svg>
    </div>
  );
};
