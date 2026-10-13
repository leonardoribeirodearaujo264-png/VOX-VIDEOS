// As mesmas fontes do editor (_fontes/), carregadas do public/ do bundle.
// Regra do skill oficial `remotion-markup/local-fonts.md`: loadFont() de
// @remotion/fonts com staticFile(); o nome da família é o que vai no CSS.
import {loadFont} from '@remotion/fonts';
import {staticFile} from 'remotion';

export const FONTES: Record<string, string> = {
  'Montserrat ExtraBold': 'Montserrat-ExtraBold.ttf',
  Inter: 'Inter.ttf',
  Anton: 'Anton.ttf',
  'Bebas Neue': 'BebasNeue.ttf',
  'Poppins Bold': 'Poppins-Bold.ttf',
  'Poppins Black': 'Poppins-Black.ttf',
  'Instrument Serif': 'InstrumentSerif-Italic.ttf',
};

// Faces das legendas premium (src/legendas): fontes VARIAVEIS, uma face por
// estilo (normal/italico) cobrindo a faixa de pesos -- o CSS de estilos.ts
// pede "Playfair Display" 800 italico e "Inter Tight" 400/500 (normal e
// italico) e 700 italico. Mesmos arquivos de _fontes/, sem internet.
export const FACES_PREMIUM = [
  {family: 'Playfair Display', arquivo: 'PlayfairDisplay-Italic.ttf', style: 'italic', weight: '400 900'},
  {family: 'Inter Tight', arquivo: 'InterTight.ttf', style: 'normal', weight: '100 900'},
  {family: 'Inter Tight', arquivo: 'InterTight-Italic.ttf', style: 'italic', weight: '100 900'},
];

export const carregarFontes = () =>
  Promise.all([
    ...Object.entries(FONTES).map(([family, arquivo]) =>
      loadFont({family, url: staticFile('fontes/' + arquivo)}),
    ),
    ...FACES_PREMIUM.map((f) =>
      loadFont({family: f.family, url: staticFile('fontes/' + f.arquivo), style: f.style, weight: f.weight}),
    ),
  ]);

export const familia = (nome?: string) =>
  nome && FONTES[nome] ? nome : 'Montserrat ExtraBold';
