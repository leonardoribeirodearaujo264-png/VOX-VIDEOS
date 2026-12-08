// Fontes das legendas de pacote (remotion-captions-themes, remotion-captioneer,
// remotion-captions-kit) e das variacoes: TODAS de public/fontes (copias de
// _fontes/ do VOX, Google Fonts OFL), nada da internet no render.
import {loadFont} from '@remotion/fonts';
import {staticFile} from 'remotion';

type Face = {family: string; arquivo: string; style?: string; weight?: string};

export const FACES: Face[] = [
  {family: 'Inter', arquivo: 'Inter.ttf', weight: '100 900'},
  {family: 'Inter Tight', arquivo: 'InterTight.ttf', weight: '100 900'},
  {family: 'Inter Tight', arquivo: 'InterTight-Italic.ttf', style: 'italic', weight: '100 900'},
  {family: 'Playfair Display', arquivo: 'PlayfairDisplay.ttf', weight: '400 900'},
  {family: 'Playfair Display', arquivo: 'PlayfairDisplay-Italic.ttf', style: 'italic', weight: '400 900'},
  {family: 'Anton', arquivo: 'Anton.ttf', weight: '400'},
  {family: 'Bricolage Grotesque', arquivo: 'BricolageGrotesque.ttf', weight: '200 800'},
  {family: 'Instrument Serif', arquivo: 'InstrumentSerif.ttf', weight: '400'},
  {family: 'Instrument Serif', arquivo: 'InstrumentSerif-Italic.ttf', style: 'italic', weight: '400'},
  {family: 'Montserrat', arquivo: 'Montserrat.ttf', weight: '100 900'},
  {family: 'Dancing Script', arquivo: 'DancingScript.ttf', weight: '400 700'},
  {family: 'Outfit', arquivo: 'Outfit.ttf', weight: '100 900'},
  {family: 'Poppins', arquivo: 'Poppins-Bold.ttf', weight: '700'},
  {family: 'Poppins', arquivo: 'Poppins-ExtraBold.ttf', weight: '800'},
  {family: 'Poppins', arquivo: 'Poppins-Black.ttf', weight: '900'},
  {family: 'Rajdhani', arquivo: 'Rajdhani-Bold.ttf', weight: '700'},
  {family: 'JetBrains Mono', arquivo: 'JetBrainsMono.ttf', weight: '100 800'},
  {family: 'Bebas Neue', arquivo: 'BebasNeue.ttf', weight: '400'},
];

// Os temas do remotion-captions-themes fixam a familia no codigo (e MEDEM o
// texto com ela para o layout). Para a variacao de fonte, a fonte escolhida
// e registrada com os nomes que os temas pedem: o proprio tema mede e
// desenha com ela, sem recriar o componente.
export const NOMES_DOS_TEMAS = [
  'Helvetica Neue', 'Helvetica', 'Montserrat', 'Dancing Script', 'Outfit', 'Poppins',
  'Rajdhani', 'Komika Axis', 'Impact', 'Arial', 'Arial Black',
];

const carregar = (f: Face, family = f.family) =>
  loadFont({family, url: staticFile('fontes/' + f.arquivo), style: f.style, weight: f.weight});

/** `fonte` = familia da variacao; `apelidar` = registrar com os nomes dos temas. */
export const carregarFontes = (fonte?: string, apelidar = false) => {
  if (fonte && apelidar) {
    const da = FACES.filter((f) => f.family === fonte);
    return Promise.all(NOMES_DOS_TEMAS.flatMap((nome) => da.map((f) => carregar(f, nome))));
  }
  return Promise.all(FACES.map((f) => carregar(f)));
};
