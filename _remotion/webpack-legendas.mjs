// componentes e presets do remotion-captioneer SEM a entrada principal
// (ela traz a transcricao para Node: fs, child_process). Ver
// src/legendas_pacotes/LegendaPacote.tsx.
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const aqui = path.dirname(fileURLToPath(import.meta.url));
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
