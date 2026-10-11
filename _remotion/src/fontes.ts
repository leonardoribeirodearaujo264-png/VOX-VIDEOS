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

export const carregarFontes = () =>
  Promise.all(
    Object.entries(FONTES).map(([family, arquivo]) =>
      loadFont({family, url: staticFile('fontes/' + arquivo)}),
    ),
  );

export const familia = (nome?: string) =>
  nome && FONTES[nome] ? nome : 'Montserrat ExtraBold';
