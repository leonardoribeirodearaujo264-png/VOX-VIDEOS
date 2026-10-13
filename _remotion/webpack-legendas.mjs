// componentes e presets do remotion-captioneer SEM a entrada principal
// (ela traz a transcricao para Node: fs, child_process). Ver
// src/legendas_pacotes/LegendaPacote.tsx.
import path from 'node:path';
import {fileURLToPath} from 'node:url';

// O CLI do Remotion (ex.: `remotion browser ensure`, que o VOX roda ao
// instalar) compila o remotion.config.ts em CommonJS, e ai `import.meta` fica
// vazio: o caminho saia indefinido (esteira 1.2.3 #21). Sem ele, a pasta do
// projeto (cwd do bundle.mjs e do CLI).
const aqui = typeof import.meta !== 'undefined' && import.meta.url
  ? path.dirname(fileURLToPath(import.meta.url))
  : process.cwd();
const dist = path.join(aqui, 'node_modules', 'remotion-captioneer', 'dist');

export const aliasesLegendas = (config) => ({
  ...config,
  resolve: {
    ...config.resolve,
    alias: {
      ...(config.resolve?.alias || {}),
      'captioneer-componentes': path.join(dist, 'components', 'index.js'),
      'captioneer-presets': path.join(dist, 'presets', 'index.js'),
    },
  },
});
