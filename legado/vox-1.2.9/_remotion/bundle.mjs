// Pré-compila o site do Remotion (webpack) em DESENVOLVIMENTO.
//
// O que viaja no instalador é a pasta `site/` que sai daqui: HTML + JS
// estáticos. No computador do cliente NÃO há webpack, nem @remotion/cli,
// nem @remotion/bundler -- só o @remotion/renderer (runtime/), o Node
// portátil (node/) e o Chrome Headless Shell (chrome/).
//
//   node bundle.mjs
import {bundle} from '@remotion/bundler';
import {aliasesLegendas} from './webpack-legendas.mjs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const aqui = path.dirname(fileURLToPath(import.meta.url));
const saida = path.join(aqui, 'site');
const t0 = Date.now();
await bundle({
  entryPoint: path.join(aqui, 'src', 'index.ts'),
  outDir: saida,
  publicDir: path.join(aqui, 'public'),
  onProgress: (p) => { if (p % 25 === 0) console.log('bundle', p + '%'); },
  webpackOverride: (config) => aliasesLegendas(config),
});
console.log('site pronto em', saida, 'em', ((Date.now() - t0) / 1000).toFixed(1), 's');
