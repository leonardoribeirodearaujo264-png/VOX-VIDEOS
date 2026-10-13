# Bibliotecas e licenças

Conferido em 07/10/2026. Toda biblioteca que entra no VOX Videos passa por
esta lista antes — o editor é entregue a clientes, então licença copyleft
forte está fora.

## Em uso

| Biblioteca | Licença | Onde roda | Para quê |
|---|---|---|---|
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | LGPL-2.1+ (build Gyan) | servidor | Toda a renderização, libx264, filtros, libass |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | servidor (CPU) | Transcrição com tempo por palavra |
| [MediaPipe Selfie Segmentation](https://github.com/google-ai-edge/mediapipe) | Apache-2.0 | **navegador** (WebGL) | Recorte da pessoa no preview, 30 fps |
| [rembg](https://github.com/danielgatis/rembg) | MIT | servidor (CPU) | Carrega o U2-Net para o recorte da exportação |
| U2-Net / U2NETP (pesos) | Apache-2.0 | servidor (CPU) | Alfa da pessoa no arquivo final |
| [Lucide](https://github.com/lucide-icons/lucide) | ISC | servidor | 63 ícones SVG usados como elemento gráfico |
| [svglib](https://github.com/deeplook/svglib) + reportlab + rlPyCairo | BSD / BSD / MIT | servidor | Rasteriza os SVGs do Lucide em PNG recolorido |
| [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU | servidor | Marca d'água, cards, elementos |
| [onnxruntime](https://github.com/microsoft/onnxruntime) | MIT | servidor | Executa o modelo de recorte |
| [OpenCV](https://github.com/opencv/opencv) | Apache-2.0 | servidor | Escolha do melhor frame, rastreio de rosto |
| Google Fonts (Anton, Bangers, Bebas Neue, Inter, Inter Tight, Instrument Serif, JetBrains Mono, Oswald, Playfair Display, Poppins) | SIL OFL 1.1 | ambos | Tipografia das legendas e da marca |
| Luckiest Guy | Apache-2.0 | ambos | Idem |
| React, Vite, Tailwind | MIT | navegador | Interface |
| FastAPI, uvicorn | MIT / BSD-3 | servidor | API local |

## Rejeitadas, e por quê

**[RobustVideoMatting](https://github.com/PeterL1n/RobustVideoMatting) —
GPL-3.0.** Estava integrado e **foi removido em 07/10/2026**. Era rápido
(0,03 s/quadro) e estável no tempo, mas a GPL-3.0 obrigaria a abrir o código
deste editor, inclusive se ele for oferecido online a clientes. Os pesos e o
alfa derivado dele foram apagados.

O custo da troca é real e grande **porque esta máquina não tem GPU**:

| modelo | licença | s/quadro | 35 s de vídeo |
|---|---|---|---|
| RVM (removido) | GPL-3.0 | 0,03 | ~1 min |
| **U2NETP (em uso)** | Apache-2.0 | 1,0 | ~14–21 min |
| ISNet general-use | MIT | 3,8 | ~66 min |
| BiRefNet | MIT | — | inviável sem GPU |

**[Remotion](https://github.com/remotion-dev/remotion) — licença própria.**
Gratuita só para pessoa física e empresas pequenas; acima disso é paga. Fora.

**[OpenMontage](https://github.com/calesthio/OpenMontage) — AGPL-3.0.** Pode
servir de inspiração para o fluxo de agentes, mas nenhum arquivo foi copiado
e nenhum será.

## Avaliadas, ainda não integradas

| Biblioteca | Licença | Precisa de GPU? | Situação |
|---|---|---|---|
| [WhisperX](https://github.com/m-bain/whisperX) | BSD-2 | não (lento na CPU) | O faster-whisper já dá tempo por palavra; o WhisperX melhora o alinhamento com wav2vec2. Vale medir |
| [auto-editor](https://github.com/WyattBlue/auto-editor) | domínio público | não | Corte de silêncio já existe via `silencedetect`; o auto-editor acrescenta detecção de movimento |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | BSD-3 | não | Barato e útil para B-roll e múltiplos takes |
| [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) | MIT / Apache-2.0 | não | Melhor que o `afftdn` atual; falta medir na CPU |
| [Demucs](https://github.com/adefossez/demucs) | MIT | recomendável | Separar voz de música |
| [BiRefNet](https://github.com/ZhengPeng7/BiRefNet) | MIT | **sim** | Substituiria o U2NETP com borda muito melhor |
| [SAM 2](https://github.com/facebookresearch/sam2) | Apache-2.0 | **sim** | Segmentar e seguir objeto |
| [IC-Light](https://github.com/lllyasviel/IC-Light) | Apache-2.0 | **sim** | Reiluminar a pessoa conforme o cenário |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) / [Revideo](https://github.com/redotvideo/revideo) | MIT | não (precisa de Chromium) | Títulos cinéticos, contadores, cards |
| [lottie-web](https://github.com/airbnb/lottie-web) | MIT | não (precisa de Chromium) | Animações Lottie |
| [Pexels](https://www.pexels.com/api/) / [Pixabay](https://pixabay.com/api/docs/) | API | não | B-roll por palavra-chave. Exige chave em `.env` |

## Onde cada coisa roda

**Navegador (tempo real):** interface, legenda ao vivo, recorte do preview
(MediaPipe), composição de fundo e cena em canvas.

**Servidor (exportação):** FFmpeg, faster-whisper, recorte final (U2-Net),
marca d'água, elementos gráficos, análise de áudio.

**Exigiriam GPU, que esta máquina não tem:** BiRefNet, SAM 2, IC-Light,
h264_nvenc. Os encoders de hardware aparecem na lista do FFmpeg mas nenhum
driver responde — testado codificando um quadro com cada um.
