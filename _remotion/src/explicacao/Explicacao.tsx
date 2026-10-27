import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {fechando, molaReal, propsComuns, sombra} from '../comum';
import {familia} from '../fontes';
import {Palco, temaDoFundo} from './Palco';
import {LUGAR_DO_MODELO, batidaSchema, type Batida, type ModeloProps} from './tipos';
import {AppPassos} from './modelos/AppPassos';
import {CampoDigitando} from './modelos/CampoDigitando';
import {Icones} from './modelos/Icones';
import {Numero} from './modelos/Numero';
import {TituloPainel} from './modelos/TituloPainel';

export const explicacaoSchema = z.object({
  ...propsComuns,
  y: z.number().min(0).max(1).default(0.2),
  // `faixa`: painel sem cantos que cobre a faixa da tela dividida (largura toda); `cartao`: cartão arredondado com sombra
  lugar: z.enum(['faixa', 'cartao']).default('faixa'),
  fundo: z.enum(['claro', 'escuro', 'noite', 'cor']).default('escuro'),
  // acabamento: 'completo' (grão e vinheta) ou 'leve' (sem o filtro de grão: renderiza bem mais rápido)
  acabamento: z.enum(['completo', 'leve']).default('completo'),
  largura_frac: z.number().min(0.3).max(1).default(1),
  altura_frac: z.number().min(0.12).max(0.6).default(0.4),
  batidas: z.array(batidaSchema).min(1).max(12).default([{modelo: 'titulo_painel', t: 0, texto: 'Título', kicker: ''}]),
});

export type ExplicacaoProps = z.infer<typeof explicacaoSchema>;

// um componente por modelo: o contrato e `ModeloProps<BatidaDe<modelo>>` (tipos.ts)
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const MODELOS: Record<Batida['modelo'], React.FC<ModeloProps<any>>> = {
  titulo_painel: TituloPainel, icones: Icones, app_passos: AppPassos, numero: Numero, campo_digitando: CampoDigitando,
};

/** Quando cada batida sai: no `ate` pedido, ou quando a próxima do MESMO lugar entra (o título do alto continua
 *  enquanto o centro muda), ou no fim do painel. */
export const janelasDasBatidas = (batidas: Batida[], segundos: number) =>
  batidas.map((b, i) => {
    const lugar = LUGAR_DO_MODELO[b.modelo];
    const prox = batidas.slice(i + 1).filter((o) => LUGAR_DO_MODELO[o.modelo] === lugar && o.t > b.t)
      .reduce<number | null>((m, o) => (m === null || o.t < m ? o.t : m), null);
    const fim = b.ate ?? (prox !== null ? prox + 0.18 : segundos);
    return {b, lugar, ini: b.t, fim: Math.min(segundos, Math.max(b.t + 0.3, fim))};
  });

/** Painel explicativo de várias batidas, no padrão das referências: um cenário com luz, vinheta e grão onde os
 *  elementos entram nas palavras certas (cada batida tem o seu `t`) e uma batida passa o bastão para a seguinte. */
export const Explicacao: React.FC<ExplicacaoProps> = ({
  largura, altura, x, y, corDestaque, fonte, escala, lugar, fundo, acabamento, largura_frac, altura_frac, batidas, segundos,
  duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const W = largura * largura_frac * (lugar === 'cartao' ? Math.min(1, escala) : 1);
  const H = altura * altura_frac * (lugar === 'cartao' ? Math.min(1, escala) : 1);
  const u = H / 100;
  const t = frame / fps;
  const tema = temaDoFundo(fundo, corDestaque, familia(fonte));
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const entra = molaReal(frame, fps, {dur: duracaoEntrada * 1.3, rebote: 0.06});
  const janelas = janelasDasBatidas(batidas, segundos);
  const temTitulo = janelas.some((j) => j.lugar === 'topo');
  const alturaTopo = temTitulo ? H * 0.30 : 0;
  const arredondar = lugar === 'cartao' ? H * 0.06 : 0;

  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`, translate: '-50% -50%', width: W, height: H,
                   opacity: Math.min(1, entra * 1.5) * (1 - sai),
                   transform: lugar === 'faixa' ? `translateY(${(1 - Math.min(1, entra)) * -H * 0.06}px)` : `scale(${0.95 + 0.05 * entra - sai * 0.04})`,
                   borderRadius: arredondar, boxShadow: lugar === 'cartao' ? sombra(H * 0.08) : 'none'}}>
        <Palco fundo={fundo} corDestaque={corDestaque} W={W} H={H} arredondar={arredondar} leve={acabamento === 'leve'}>
          {janelas.map((j, i) => {
            if (t < j.ini - 0.001 || t > j.fim + 0.001) return null;
            const Modelo = MODELOS[j.b.modelo];
            const topo = j.lugar === 'topo';
            const lt = Math.max(0, t - j.ini);
            // saída suave só quando outra batida assume o lugar
            const resto = j.fim - t;
            const opac = j.fim < segundos - 0.05 ? Math.max(0, Math.min(1, resto / 0.18)) : 1;
            return (
              <div key={i} style={{position: 'absolute', left: 0, right: 0, top: topo ? 0 : alturaTopo, height: topo ? alturaTopo : H - alturaTopo,
                                   opacity: opac}}>
                <Modelo b={j.b} lt={lt} dur={j.fim - j.ini} fps={fps} W={W} H={topo ? alturaTopo : H - alturaTopo} u={u} tema={tema} />
              </div>
            );
          })}
        </Palco>
      </div>
    </AbsoluteFill>
  );
};
