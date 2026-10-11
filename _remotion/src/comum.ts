// Props comuns a todas as composições do VOX.
//
// Toda composição é TRANSPARENTE (sem fundo): o VOX compõe o WebM com alfa
// por cima do vídeo, no tempo da timeline. Por isso nada aqui sabe de corte,
// de legenda ou de pessoa: recebe só o quadro (largura x altura), a duração
// em segundos e o que desenhar.
import {z} from 'zod';
import {Easing, interpolate} from 'remotion';

export const propsComuns = {
  largura: z.number().int().min(16).default(1080),
  altura: z.number().int().min(16).default(1920),
  segundos: z.number().min(0.5).max(60).default(3),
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
};

export const hex = (c: string) => '#' + (c || 'FFFFFF').replace('#', '');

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

/** Mola sem rebote para o "pop" (Easing.spring é a recomendação oficial). */
export const mola = (frame: number, fps: number, dur = 0.5, de = 0.6, ate = 1) =>
  interpolate(frame, [0, Math.max(1, Math.round(dur * fps))], [de, ate], {
    easing: Easing.spring({damping: 14}),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
