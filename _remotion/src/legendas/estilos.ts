import type {CSSProperties} from 'react';
import type {EstiloLegenda} from './tipos';

/**
 * Medidas em px numa base de 720px de largura. O componente escala para
 * qualquer resolução (1080x1920 multiplica tudo por 1.5).
 */
export type DefinicaoEstilo = {
  topo: CSSProperties;
  base: CSSProperties;
  destaque: CSSProperties;
  /** Gradiente aplicado ao texto do destaque. */
  gradiente: string;
  /** Cor do halo (camada borrada atrás do destaque). */
  corBrilho: string;
  /** Raio do halo em px base. */
  raioBrilho: number;
  /** Intensidade máxima do halo (0..1). */
  forcaBrilho: number;
  /** Sombra nítida do destaque, dá contorno sobre fundos claros. */
  sombraDestaque: string;
  /** Alinhamento da linha de cima em relação ao destaque. */
  alinharTopo: 'flex-start' | 'center' | 'flex-end';
  recuoTopo: number;
  /** Alinhamento da linha de baixo. 'espalhado' distribui as palavras na largura. */
  alinharBase: 'flex-start' | 'center' | 'flex-end' | 'espalhado';
  recuoBase: number;
  /** Sobreposição vertical (px base) entre destaque e linhas pequenas. */
  colarTopo: number;
  colarBase: number;
  /** Desnível vertical por palavra da linha de baixo (efeito escada). */
  escadaBase: number[];
  /** Palavras da linha de cima entram com um leve deslocamento próprio. */
  tremorTopo: boolean;
};

const sansPequena: CSSProperties = {
  fontFamily: '"Inter Tight", sans-serif',
  color: '#FFFFFF',
  lineHeight: 1,
  whiteSpace: 'nowrap',
  textShadow: '0 1px 3px rgba(0,0,0,0.45)',
};

export const ESTILOS: Record<EstiloLegenda, DefinicaoEstilo> = {
  // "O editor de / conteúdo / conteúdo sabe fazer os cortes,"
  'brilho-laranja': {
    topo: {...sansPequena, fontSize: 17, fontWeight: 500, letterSpacing: -0.6},
    base: {...sansPequena, fontSize: 15, fontWeight: 500, letterSpacing: -0.5},
    destaque: {
      fontFamily: '"Playfair Display", serif',
      fontWeight: 800,
      fontStyle: 'italic',
      fontSize: 68,
      letterSpacing: -1.5,
      lineHeight: 1,
    },
    gradiente:
      'linear-gradient(180deg, #FFE7A3 0%, #FFC04D 34%, #FF9420 62%, #EE6A0C 100%)',
    corBrilho: '#FF8C1A',
    raioBrilho: 11,
    forcaBrilho: 0.95,
    sombraDestaque: '0 2px 3px rgba(80,30,0,0.35)',
    alinharTopo: 'flex-start',
    recuoTopo: 26,
    alinharBase: 'flex-end',
    recuoBase: 6,
    colarTopo: -13,
    colarBase: -12,
    escadaBase: [0, 0, 0, 10, 10],
    tremorTopo: false,
  },

  // "I THINK THE / BIGGEST / CHALLENGE"
  'impacto-roxo': {
    topo: {
      ...sansPequena,
      fontSize: 16,
      fontWeight: 500,
      letterSpacing: -0.8,
      textTransform: 'uppercase',
    },
    base: {
      ...sansPequena,
      fontSize: 17,
      fontWeight: 500,
      fontStyle: 'italic',
      letterSpacing: -0.6,
      textTransform: 'uppercase',
    },
    destaque: {
      fontFamily: '"Inter Tight", sans-serif',
      fontWeight: 700,
      fontStyle: 'italic',
      fontSize: 56,
      letterSpacing: -2.2,
      lineHeight: 0.95,
      textTransform: 'uppercase',
    },
    gradiente:
      'linear-gradient(180deg, #FAF6FF 0%, #D9CCFF 32%, #A98DFA 66%, #8460EE 100%)',
    corBrilho: '#8C62FF',
    raioBrilho: 11,
    forcaBrilho: 0.85,
    sombraDestaque: '0 2px 2px rgba(40,10,90,0.35)',
    alinharTopo: 'flex-start',
    recuoTopo: 2,
    alinharBase: 'flex-end',
    recuoBase: 30,
    colarTopo: -4,
    colarBase: -9,
    escadaBase: [0],
    tremorTopo: false,
  },

  // "a gente não contrata / editores / de   vídeo   mas"
  'editorial-espalhado': {
    topo: {...sansPequena, fontSize: 18, fontWeight: 400, letterSpacing: -0.5},
    base: {
      ...sansPequena,
      fontSize: 17,
      fontWeight: 400,
      fontStyle: 'italic',
      letterSpacing: -0.4,
    },
    destaque: {
      fontFamily: '"Playfair Display", serif',
      fontWeight: 800,
      fontStyle: 'italic',
      fontSize: 60,
      letterSpacing: -1.5,
      lineHeight: 1,
    },
    gradiente:
      'linear-gradient(180deg, #FFD278 0%, #FFAE3A 38%, #F28A1A 66%, #D7620A 100%)',
    corBrilho: '#F5901E',
    raioBrilho: 8,
    forcaBrilho: 0.55,
    sombraDestaque: '0 3px 5px rgba(60,25,0,0.4)',
    alinharTopo: 'flex-start',
    recuoTopo: 6,
    alinharBase: 'espalhado',
    recuoBase: 4,
    colarTopo: -10,
    colarBase: -6,
    escadaBase: [0, 8, 10],
    tremorTopo: true,
  },
};
