// Render de UMA composição do VOX, chamado pelo backend/remotion.py.
//
//   node render.cjs <pedido.json>
//
// pedido.json: { composicao, props, saida, site, browserExecutable,
//                licenseKey (string | "free-license" | null), concurrency,
//                timeoutMs }
// Escreve em stdout UMA linha JSON no fim: {ok, saida, segundos, quadros,
// erro}. Progresso vai em linhas "progresso <0-1>" para a barra do VOX.
//
// Fatos que mandam aqui (docs oficiais do Remotion, verificados em
// 11/10/2026):
//  * vídeo transparente = codec vp8/vp9 + imageFormat png + pixelFormat
//    yuva420p (docs/transparent-videos);
//  * `licenseKey` em renderMedia (4.0.409+) manda o evento de uso para o
//    remotion.pro; a telemetria "nunca bloqueia nem falha um render";
//    "free-license" declara elegibilidade à licença gratuita;
//  * `serveUrl` pode ser a pasta pré-compilada: nenhum bundler em runtime.
'use strict';
const fs = require('node:fs');
const path = require('node:path');

async function main() {
  const arq = process.argv[2];
  if (!arq) throw new Error('uso: node render.cjs pedido.json');
  const pedido = JSON.parse(fs.readFileSync(arq, 'utf8'));
  const {renderMedia, selectComposition} = require('@remotion/renderer');
  const t0 = Date.now();
  const comum = {
    serveUrl: pedido.site,
    browserExecutable: pedido.browserExecutable || null,
    logLevel: 'error',
    timeoutInMilliseconds: pedido.timeoutMs || 60000,
    chromiumOptions: {gl: 'angle'},
  };
  const composition = await selectComposition({
    ...comum, id: pedido.composicao, inputProps: pedido.props,
  });
  await renderMedia({
    ...comum,
    composition,
    inputProps: pedido.props,
    codec: pedido.codec || 'vp9',
    imageFormat: 'png',
    pixelFormat: 'yuva420p',
    outputLocation: pedido.saida,
    concurrency: pedido.concurrency || null,
    licenseKey: pedido.licenseKey === undefined ? null : pedido.licenseKey,
    isProduction: true,
    muted: true,
    overwrite: true,
    onProgress: ({progress}) => { process.stdout.write('progresso ' + progress.toFixed(3) + '\n'); },
  });
  const st = fs.statSync(pedido.saida);
  process.stdout.write(JSON.stringify({
    ok: true, saida: pedido.saida, bytes: st.size,
    segundos: (Date.now() - t0) / 1000, quadros: composition.durationInFrames,
    largura: composition.width, altura: composition.height, fps: composition.fps,
  }) + '\n');
}

main().catch((e) => {
  process.stdout.write(JSON.stringify({ok: false, erro: String(e && e.message || e)}) + '\n');
  process.exit(2);
});
