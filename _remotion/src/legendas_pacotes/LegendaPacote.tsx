// Legenda de pacote MIT como camada transparente do video inteiro (o VOX poe
// por cima do video, como as legendas premium). Os componentes sao os DOS
// PACOTES, usados direto:
//   remotion-captions-themes  -> <CaptionTheme theme="kinetic-01" ...>
//   remotion-captioneer       -> <AnimatedCaptions {...preset}> (23 presets)
//   remotion-captions-kit     -> <NeonGlow> / <EditorialEmphasis>
// Licencas MIT de cada pacote: node_modules/<pacote>/LICENSE (e LICENCAS.md).
import React, {useEffect, useState} from 'react';
import {AbsoluteFill, continueRender, delayRender} from 'remotion';
import {CaptionTheme} from 'remotion-captions-themes';
import {CaptionTrack, EditorialEmphasis, NeonGlow, captionsFromWords, useCaptionPages} from 'remotion-captions-kit';
// componentes e presets do captioneer sem a entrada principal (que traz a
// transcricao para Node): aliases no bundle.mjs / remotion.config.ts
// @ts-ignore -- alias de webpack
import {AnimatedCaptions} from 'captioneer-componentes';
// @ts-ignore -- alias de webpack
import {presets as presetsCaptioneer} from 'captioneer-presets';
import {carregarFontes} from './fontes';

export type Palavra = {texto: string; ms: number; fimMs: number};

export type PropsLegendaPacote = {
  pacote: 'themes' | 'captioneer' | 'kit';
  /** themes: id do tema; captioneer: nome do preset; kit: NeonGlow | EditorialEmphasis */
  estilo: string;
  palavras: Palavra[];
  fonte?: string;            // variacao: familia (Playfair Display, Anton...)
  cor?: string;              // variacao: cor base
  corDestaque?: string;      // variacao: cor da palavra ativa
  tamanho?: number;
  /** altura do centro da legenda (fracao do quadro). Os componentes nao
   *  mudam: so o conteiner que os leva para ca. Padrao 0,72 (faixa dos Reels). */
  y?: number;
  largura: number; altura: number; segundos: number; fps: number;
};

const Y_PADRAO = 0.72;

const MAX_LINHA = 4;
const PAUSA_MS = 450;

/** Palavras em linhas curtas (pausa, fim de frase ou 4 palavras). */
const emLinhas = (ps: Palavra[]) => {
  const linhas: Palavra[][] = [];
  let atual: Palavra[] = [];
  ps.forEach((p, i) => {
    const ant = ps[i - 1];
    if (atual.length && (atual.length >= MAX_LINHA || (ant && p.ms - ant.fimMs >= PAUSA_MS)
      || /[.!?]$/.test(ant?.texto || ''))) {
      linhas.push(atual); atual = [];
    }
    atual.push(p);
  });
  if (atual.length) linhas.push(atual);
  return linhas;
};

// Os temas centralizam no conteiner (alguns nem se posicionam: so devolvem o
// bloco de texto). Conteiner do tamanho da tela, deslocado para o centro cair em y.
const Themes: React.FC<PropsLegendaPacote> = (p) => (
  <AbsoluteFill style={{top: `${((p.y ?? Y_PADRAO) - 0.5) * 100}%`, justifyContent: 'center', alignItems: 'center'}}>
  <CaptionTheme
    theme={p.estilo}
    data={{lines: emLinhas(p.palavras).map((l) => ({
      words: l.map((w) => ({text: w.texto, start: w.ms / 1000, end: w.fimMs / 1000})),
    }))}}
    {...(p.cor ? {primaryColor: p.cor} : {})}
    {...(p.corDestaque ? {secondaryColor: p.corDestaque} : {})}
    {...(p.tamanho ? {fontSize: p.tamanho} : {})}
  />
  </AbsoluteFill>
);

const Captioneer: React.FC<PropsLegendaPacote> = (p) => {
  const todos = Object.values(presetsCaptioneer as Record<string, Record<string, unknown>>);
  const preset = todos.find((x) => x.name === p.estilo) || {};
  const {name: _n, description: _d, ...props} = preset as Record<string, unknown>;
  const linhas = emLinhas(p.palavras);
  const captions = {
    language: 'pt',
    durationMs: Math.round(p.segundos * 1000),
    segments: linhas.map((l) => ({
      text: l.map((w) => w.texto).join(' '), startMs: l[0].ms, endMs: l[l.length - 1].fimMs,
      words: l.map((w) => ({word: w.texto, startMs: w.ms, endMs: w.fimMs, confidence: 1})),
    })),
  };
  // o "bottom" do captioneer centraliza numa area de 0 a 90% (cai em ~45%):
  // o conteiner leva esse centro para y
  return (
    <AbsoluteFill style={{top: `${((p.y ?? Y_PADRAO) - 0.45) * 100}%`}}>
    <AnimatedCaptions captions={captions} {...props} position="bottom"
      {...(p.fonte ? {fontFamily: p.fonte} : {})}
      {...(p.cor ? {fontColor: p.cor} : {})}
      {...(p.corDestaque ? {highlightColor: p.corDestaque} : {})}
      {...(p.tamanho ? {fontSize: p.tamanho} : {})} />
    </AbsoluteFill>
  );
};

const Kit: React.FC<PropsLegendaPacote> = (p) => {
  const {captions} = captionsFromWords({
    words: p.palavras.map((w) => ({word: w.texto, start: w.ms, end: w.fimMs})),
    timeUnit: 'milliseconds',
  });
  const {pages} = useCaptionPages({captions, maxDurationMs: 1200});
  const theme = {
    // ajuste do proprio kit: distancia da borda de baixo
    position: 'bottom' as const, edgeOffset: Math.max(0.05, 1 - (p.y ?? Y_PADRAO) - 0.04),
    ...(p.fonte ? {fontFamily: `"${p.fonte}"`} : {}),
    ...(p.cor ? {textColor: p.cor} : {}),
    ...(p.corDestaque ? {activeColor: p.corDestaque} : {}),
    ...(p.tamanho ? {fontSize: p.tamanho} : {}),
  };
  const Preset = p.estilo === 'EditorialEmphasis' ? EditorialEmphasis : NeonGlow;
  return <CaptionTrack pages={pages}>{(page) => <Preset page={page} theme={theme} />}</CaptionTrack>;
};

export const LegendaPacote: React.FC<PropsLegendaPacote> = (p) => {
  const [handle] = useState(() => delayRender('fontes da legenda de pacote'));
  const [pronto, setPronto] = useState(false);
  useEffect(() => {
    carregarFontes(p.fonte, p.pacote === 'themes').then(() => {setPronto(true); continueRender(handle);});
  }, [handle, p.fonte, p.pacote]);
  if (!pronto) return null;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      {p.pacote === 'themes' ? <Themes {...p} /> : p.pacote === 'captioneer' ? <Captioneer {...p} /> : <Kit {...p} />}
    </AbsoluteFill>
  );
};
