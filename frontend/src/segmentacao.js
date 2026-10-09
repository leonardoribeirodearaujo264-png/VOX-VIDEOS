// Recorte da pessoa no navegador, para o preview reagir em tempo real.
//
// MediaPipe Selfie Segmentation rodando em GPU (WebGL). Modelo e WASM sao
// servidos pelo proprio app, de /modelos e /mediapipe -- nada sai da maquina.
//
// A exportacao NAO usa este modelo: usa o RVM no servidor, que tem borda
// melhor no cabelo. O preview e a aproximacao rapida; o arquivo final e a
// versao boa. As duas compartilham a mesma matematica de composicao
// (composicao.js / composicao.py), entao posicao, escala e tempo batem.

let segmentador = null;
let carregando = null;
let delegado = null;

/** "GPU" ou "CPU", depois que o modelo carregou. Null antes disso. */
export function delegadoEmUso() {
  return delegado;
}

function criar(ImageSegmenter, fileset, qual) {
  return ImageSegmenter.createFromOptions(fileset, {
    baseOptions: {
      modelAssetPath: "/modelos/selfie_segmenter.tflite",
      delegate: qual,
    },
    runningMode: "VIDEO",
    outputCategoryMask: false,
    outputConfidenceMasks: true,
  });
}

export async function carregarSegmentador() {
  if (segmentador) return segmentador;
  if (carregando) return carregando;
  carregando = (async () => {
    const { FilesetResolver, ImageSegmenter } = await import("@mediapipe/tasks-vision");
    const fileset = await FilesetResolver.forVisionTasks("/mediapipe");
    try {
      segmentador = await criar(ImageSegmenter, fileset, "GPU");
      delegado = "GPU";
    } catch (e) {
      // Maquina sem WebGL utilizavel derruba o recorte inteiro com um
      // despejo de pilha do MediaPipe ("Service kGpuService, required by
      // node mediapipe_tasks_vision_image_segmenter..."). Visto em
      // 08/10/2026 num Windows 10 com Intel HD sem fornecedor de OpenGL --
      // a mesma maquina onde o Blender nao consegue contexto grafico.
      //
      // O delegado de CPU faz o MESMO recorte, so que mais devagar. Para o
      // preview isso e perfeitamente usavel, e a exportacao nem usa este
      // modelo (usa o RVM no servidor). Cair para CPU troca "o recurso nao
      // existe" por "o recurso e mais lento", que e um negocio muito melhor
      // para quem comprou.
      console.warn("recorte: GPU indisponivel, caindo para CPU.", e);
      segmentador = await criar(ImageSegmenter, fileset, "CPU");
      delegado = "CPU";
    }
    return segmentador;
  })();
  try {
    return await carregando;
  } finally {
    carregando = null;
  }
}

/** Vira a falha tecnica numa frase que o cliente entende.
 *
 *  O despejo de pilha do MediaPipe tem mais de 600 caracteres e cobria o
 *  video inteiro no preview. O detalhe continua existindo, no console, para
 *  quem for depurar. */
export function explicarFalha(e) {
  const t = String(e?.message || e || "");
  if (/kGpuService|webgl|gl_context|graphics|GPU/i.test(t)) {
    return "Esta máquina não conseguiu usar a placa de vídeo nem o modo " +
           "lento. Atualize o driver de vídeo ou use o recorte só na " +
           "exportação, que roda no servidor.";
  }
  if (/fetch|network|Failed to load|404/i.test(t)) {
    return "Não encontrei os arquivos do recorte. Rode o instalador de " +
           "novo para repor o que faltou.";
  }
  return "Não consegui ligar o recorte nesta máquina. O detalhe está no " +
         "console (F12).";
}

export function descartarSegmentador() {
  try { segmentador?.close(); } catch { /* ja fechado */ }
  segmentador = null;
}

/** Roda o modelo num quadro e devolve um canvas em tons de cinza: branco onde
 *  esta a pessoa. `borda` suaviza e `contencao` morde a borda para dentro --
 *  juntos tiram a franja clara que sobra no cabelo. */
export function segmentarQuadro(seg, video, tMs, destino, borda, contencao) {
  const r = seg.segmentForVideo(video, tMs);
  const conf = r.confidenceMasks?.[0];
  if (!conf) { r.close?.(); return null; }

  const w = conf.width, h = conf.height;
  const f = conf.getAsFloat32Array();
  const ctx = destino.getContext("2d", { willReadFrequently: true });
  if (destino.width !== w || destino.height !== h) {
    destino.width = w; destino.height = h;
  }
  const img = ctx.createImageData(w, h);
  const lim = Math.max(0.05, Math.min(0.95, contencao ?? 0.55));
  for (let i = 0; i < f.length; i++) {
    // remapeia em volta do limiar: aperta a transicao sem serrilhar
    let a = (f[i] - lim) / (1 - lim);
    a = a <= 0 ? 0 : a >= 1 ? 1 : a * a * (3 - 2 * a);
    const v = (a * 255) | 0;
    const j = i * 4;
    img.data[j] = v; img.data[j + 1] = v; img.data[j + 2] = v; img.data[j + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);

  if (borda > 0) {
    // o blur precisa de uma segunda passada: filter nao se aplica a putImageData
    ctx.filter = `blur(${Math.max(0.5, borda * (w / 1080) * 2).toFixed(2)}px)`;
    ctx.drawImage(destino, 0, 0);
    ctx.filter = "none";
  }
  r.close?.();
  return destino;
}
