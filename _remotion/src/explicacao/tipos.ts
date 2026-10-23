// Contrato das "explicações" (painéis explicativos de várias batidas, no padrão das referências).
//
// O agente escreve um JSON pequeno; o backend (`explicacao_lib.py`) troca os índices de palavra (`em`) por
// segundos e confere que tudo o que vai escrito na tela foi DITO na fala. Aqui só chegam segundos (`t`, relativos
// ao início do painel, no relógio da SAÍDA) e textos já validados.
import {z} from 'zod';

const base = {
  // quando a batida entra, em segundos desde o início do painel
  t: z.number().min(0).default(0),
  // opcional: quando sai (padrão: quando a próxima batida do mesmo lugar entra, ou o fim do painel)
  ate: z.number().min(0).optional(),
};

export const tituloPainelSchema = z.object({
  modelo: z.literal('titulo_painel'),
  ...base,
  texto: z.string().max(60),                    // `*palavra*` = destaque que acende
  kicker: z.string().max(28).default(''),
  // instante em que a palavra em destaque é dita (acende nesse momento); sem ele acende logo depois da entrada
  destaque_t: z.number().min(0).optional(),
});

export const iconesSchema = z.object({
  modelo: z.literal('icones'),
  ...base,
  arranjo: z.enum(['orbita', 'grade']).default('grade'),
  centro: z.object({marca: z.string().max(24), rotulo: z.string().max(24).default('')}).optional(),
  itens: z.array(z.object({
    marca: z.string().max(24),                  // chave de uma lista fechada (ver explicacao_lib.MARCAS) ou texto livre
    rotulo: z.string().max(24).default(''),
    t: z.number().min(0),
  })).min(1).max(8),
});

export const appPassosSchema = z.object({
  modelo: z.literal('app_passos'),
  ...base,
  app: z.string().max(24),                      // nome dito, num visual GENÉRICO (nada de copiar a interface de terceiros)
  passos: z.array(z.object({
    acao: z.enum(['abrir', 'clicar', 'digitar', 'ligar']),
    rotulo: z.string().max(28).default(''),     // item de menu / botão / campo
    texto: z.string().max(60).default(''),      // o que é digitado
    t: z.number().min(0),
  })).min(1).max(8),
});

export const numeroSchema = z.object({
  modelo: z.literal('numero'),
  ...base,
  valor: z.number(),
  de: z.number().default(0),
  prefixo: z.string().max(8).default(''),
  sufixo: z.string().max(14).default(''),
  decimais: z.number().int().min(0).max(2).default(0),
  rotulo: z.string().max(40).default(''),
  kicker: z.string().max(28).default(''),
  variante: z.enum(['odometro', 'cronometro']).default('odometro'),
  duracao: z.number().min(0.3).max(6).default(1.6),
});

export const campoDigitandoSchema = z.object({
  modelo: z.literal('campo_digitando'),
  ...base,
  variante: z.enum(['comentario', 'chat']).default('comentario'),
  texto: z.string().max(60),
  placeholder: z.string().max(40).default(''),
  resposta: z.string().max(80).default(''),     // balão de resposta (variante chat)
});

export const batidaSchema = z.discriminatedUnion('modelo', [
  tituloPainelSchema, iconesSchema, appPassosSchema, numeroSchema, campoDigitandoSchema,
]);

export type Batida = z.infer<typeof batidaSchema>;
export type BatidaDe<M extends Batida['modelo']> = Extract<Batida, {modelo: M}>;

/** Onde a batida vive: o título fica no alto e continua enquanto o conteúdo muda no centro. */
export const LUGAR_DO_MODELO: Record<Batida['modelo'], 'topo' | 'centro'> = {
  titulo_painel: 'topo',
  icones: 'centro',
  app_passos: 'centro',
  numero: 'centro',
  campo_digitando: 'centro',
};

/** Paleta do painel (o Palco escolhe; os modelos só leem). */
export interface Tema {
  claro: boolean;
  texto: string;          // cor do texto principal (#rrggbb)
  suave: string;          // texto secundário
  destaque: string;       // cor de destaque (#rrggbb)
  superficie: string;     // cartões / janelas
  borda: string;
  fonteTitulo: string;    // família de títulos
  fonteSerif: string;     // família de números grandes
  fonteCorpo: string;     // família de UI
}

/** O que cada modelo recebe. `lt` = segundos desde a entrada da batida; `dur` = quanto ela fica na tela. */
export interface ModeloProps<B> {
  b: B;
  lt: number;
  dur: number;
  fps: number;
  W: number;              // largura do espaço do modelo, em px
  H: number;              // altura do espaço do modelo, em px
  u: number;              // 1 % da altura total do painel, em px (a escala da cena)
  tema: Tema;
}
