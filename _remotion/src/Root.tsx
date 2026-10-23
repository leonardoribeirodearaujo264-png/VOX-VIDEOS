import React, {useEffect, useState} from 'react';
import {AbsoluteFill, Composition, continueRender, delayRender} from 'remotion';
import {Titulo, tituloSchema} from './Titulo';
import {LowerThird, lowerThirdSchema} from './LowerThird';
import {Contador, contadorSchema} from './Contador';
import {Card, cardSchema} from './Card';
import {Checklist, checklistSchema} from './Checklist';
import {CardNoticia, cardNoticiaSchema} from './CardNoticia';
import {Destaque, destaqueSchema} from './Destaque';
import {Juridico, juridicoSchema} from './Juridico';
import {Transicao, transicaoSchema} from './Transicao';
import {Grafico, graficoSchema} from './Grafico';
import {Comparacao, comparacaoSchema} from './Comparacao';
import {LinhaTempo, linhaTempoSchema} from './LinhaTempo';
import {Explicacao, explicacaoSchema} from './explicacao/Explicacao';
import {carregarFontes} from './fontes';
import {LegendasPremium} from './legendas/LegendaPremium';
import type {BlocoLegenda} from './legendas/tipos';
import {LegendaPacote, type PropsLegendaPacote} from './legendas_pacotes/LegendaPacote';

// Quadro e duração vêm das props (calculateMetadata), para a MESMA
// composição servir a 9:16, 16:9 e 1:1 com a duração que o VOX pedir.
const metadados = ({props}: {props: {largura: number; altura: number; segundos: number; fps: number}}) => ({
  width: props.largura,
  height: props.altura,
  fps: props.fps,
  durationInFrames: Math.max(1, Math.round(props.segundos * props.fps)),
  // transparente por padrão: é assim que o VOX compõe por cima do vídeo
  defaultCodec: 'vp8' as const,
  defaultVideoImageFormat: 'png' as const,
  defaultPixelFormat: 'yuva420p' as const,
});

const ComFontes: React.FC<{children: React.ReactNode}> = ({children}) => {
  const [handle] = useState(() => delayRender('carregando fontes do VOX'));
  const [pronto, setPronto] = useState(false);
  useEffect(() => {
    carregarFontes().then(() => { setPronto(true); continueRender(handle); });
  }, [handle]);
  return pronto ? <>{children}</> : null;
};

// Rotação em torno do ponto (x, y) da composição: é o que a caixa de
// transformação do VOX faz no preview (gira em torno do centro da caixa,
// que é x,y). Fica aqui, fora de cada composição, para valer para todas.
const com = <P extends {rot?: number; x?: number; y?: number}>(C: React.FC<P>): React.FC<P> => (p) => (
  <ComFontes>
    <AbsoluteFill
      style={{
        transform: `rotate(${p.rot ?? 0}deg)`,
        transformOrigin: `${(p.x ?? 0.5) * 100}% ${(p.y ?? 0.3) * 100}%`,
      }}
    >
      <C {...p} />
    </AbsoluteFill>
  </ComFontes>
);

// A lista abaixo é a biblioteca de motion do VOX. O catálogo do backend
// (`backend/motion_lib.py`) aponta para estes ids; o teste
// `testes/test_motion_lib.py` confere que os dois batem.
export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Titulo" component={com(Titulo)} schema={tituloSchema}
      defaultProps={tituloSchema.parse({})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={90} />
    <Composition id="LowerThird" component={com(LowerThird)} schema={lowerThirdSchema}
      defaultProps={lowerThirdSchema.parse({y: 0.86, x: 0.5})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={120} />
    <Composition id="Contador" component={com(Contador)} schema={contadorSchema}
      defaultProps={contadorSchema.parse({})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={90} />
    <Composition id="Card" component={com(Card)} schema={cardSchema}
      defaultProps={cardSchema.parse({y: 0.5})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={120} />
    <Composition id="Checklist" component={com(Checklist)} schema={checklistSchema}
      defaultProps={checklistSchema.parse({y: 0.5})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={150} />
    <Composition id="CardNoticia" component={com(CardNoticia)} schema={cardNoticiaSchema}
      defaultProps={cardNoticiaSchema.parse({y: 0.3})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={120} />
    <Composition id="Destaque" component={com(Destaque)} schema={destaqueSchema}
      defaultProps={destaqueSchema.parse({y: 0.6})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={60} />
    <Composition id="Juridico" component={com(Juridico)} schema={juridicoSchema}
      defaultProps={juridicoSchema.parse({y: 0.35})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={90} />
    {/* Legendas premium (catalogo de legendas, presets 27-29): camada
        transparente do video INTEIRO, no relogio da saida, posta por cima de
        tudo no lugar do ASS. src/legendas/{tipos,estilos,LegendaPremium} sao
        copia 1:1 do projeto de referencia vox-legendas-premium (fonte da
        verdade); os blocos chegam prontos do backend (legenda_premium.py). */}
    <Composition id="LegendasPremium"
      component={(p: {blocos: BlocoLegenda[]}) => <ComFontes><LegendasPremium blocos={p.blocos} /></ComFontes>}
      defaultProps={{blocos: [] as BlocoLegenda[], largura: 1080, altura: 1920, segundos: 7, fps: 30}}
      calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={210} />
    {/* Legendas de pacotes MIT (themes, captioneer, kit): camada transparente */}
    <Composition id="LegendaPacote"
      component={(p: PropsLegendaPacote) => <LegendaPacote {...p} />}
      defaultProps={{pacote: 'themes', estilo: 'kinetic-01', palavras: [], largura: 1080, altura: 1920,
                     segundos: 5, fps: 30} as PropsLegendaPacote}
      calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={150} />
    <Composition id="Grafico" component={com(Grafico)} schema={graficoSchema}
      defaultProps={graficoSchema.parse({})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={150} />
    <Composition id="Comparacao" component={com(Comparacao)} schema={comparacaoSchema}
      defaultProps={comparacaoSchema.parse({})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={150} />
    <Composition id="LinhaTempo" component={com(LinhaTempo)} schema={linhaTempoSchema}
      defaultProps={linhaTempoSchema.parse({})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={150} />
    <Composition id="Explicacao" component={com(Explicacao)} schema={explicacaoSchema}
      defaultProps={explicacaoSchema.parse({})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={150} />
    <Composition id="Transicao" component={com(Transicao)} schema={transicaoSchema}
      defaultProps={transicaoSchema.parse({segundos: 0.5, y: 0.5})} calculateMetadata={metadados}
      width={1080} height={1920} fps={30} durationInFrames={15} />
  </>
);
