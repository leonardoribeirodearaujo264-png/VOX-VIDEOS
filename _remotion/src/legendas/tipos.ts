export type EstiloLegenda = 'brilho-laranja' | 'impacto-roxo' | 'editorial-espalhado';

export type Palavra = {
  texto: string;
  /** Momento (ms, relativo ao vídeo) em que a palavra entra. */
  ms: number;
};

export type BlocoLegenda = {
  estilo: EstiloLegenda;
  /** Linha pequena acima do destaque. */
  topo: Palavra[];
  /** Palavra grande com gradiente e brilho. */
  destaque: Palavra;
  /** Linha pequena abaixo do destaque. */
  base: Palavra[];
  /** Fim do bloco (ms). A saída com blur acontece nos últimos ms antes disso. */
  fimMs: number;
  /** Centro do bloco em fração do quadro (0..1). Padrão: centro, 62% da altura. */
  posicao?: {x: number; y: number};
};
