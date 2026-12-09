# Vox Studio × FreeCut: decisão técnica

FreeCut (https://github.com/walterlow/freecut, MIT, © 2025 FreeCut) foi estudado como referência
principal para o redesign do Vox Studio. Commit analisado: `5ceeeb3` (29/10/2026).

## O que foi feito para estudar

- Clonado em diretório separado, lidos `README.md`, `DESIGN.md`, `PRODUCT.md`, `CLAUDE.md`, `LICENSE`
  e a estrutura (`src/features`, `src/runtime`, `src/infrastructure`, `headless/`).
- Executado em desenvolvimento (`npm ci`, `vp dev`) e navegado pelo navegador: landing, escolha de
  pasta de trabalho, criação de projeto 9:16, editor vazio, importação de 3 vídeos e 1 música,
  painéis de transições e menu de exportação. Capturas em `docs/vox/freecut-ref/` (fora do git,
  geradas no estudo).
- O seletor de pasta precisou ser simulado com OPFS para o teste automatizado; o arrastar da
  biblioteca para a timeline não foi reproduzido pelo Playwright (o FreeCut usa um arraste próprio).

## Evidências do ambiente do Claude (testado no visualizador de artifacts)

| Recurso | Resultado no Vox dentro do Claude | Peso para o FreeCut |
|---|---|---|
| Seletor de pasta (File System Access) | **Bloqueado**: "Cross origin sub frames aren't allowed to show a file picker" | O FreeCut exige uma pasta de trabalho para abrir projetos |
| Download de modelos (Hugging Face) | **Bloqueado** (CSP) | Transcrição Parakeet/Whisper, legendas por IA, cenas e voz do FreeCut não funcionam |
| WebGPU | Sem GPU no visualizador; depende do navegador | O FreeCut é WebGPU-first nos efeitos |
| SharedArrayBuffer / isolamento | **Indisponível** | Limita caminhos com múltiplas threads |
| WebCodecs, OPFS, Workers, AudioWorklet, WASM | Disponíveis | Usados pelo Vox |
| Bibliotecas do jsDelivr (ex.: mediabunny, webm-muxer) | Carregam | Reaproveitamento possível em tempo de execução |
| Publicação como artifact | Máx. 512 arquivos; o build do FreeCut tem milhares de arquivos de terceiros que não podem ser revisados linha a linha antes de publicar | Inviável publicar o FreeCut como está |

## Decisão: abordagem A

**Adaptar o desenho, a organização e as técnicas do FreeCut ao motor do Vox**, mantendo o Vox
como um único artifact que roda dentro do Claude, com a integração nativa (chat do Claude,
banco de projetos ao vivo, conectores) e os agentes.

A abordagem B (FreeCut como base) foi descartada para o Vox dentro do Claude pelas três barreiras
acima (pasta de trabalho, modelos de IA e publicação). Ela continua possível como um produto
separado hospedado na web (fork do FreeCut com a ponte de agentes do Vox via a API headless do
FreeCut), se um dia o Vox precisar rodar fora do Claude.

## O que veio do FreeCut (ideias e padrões, reimplementados no Vox)

Nenhum arquivo do FreeCut foi copiado; o código abaixo foi escrito para o Vox seguindo o que foi
estudado no FreeCut, com crédito:

- **Sistema visual** (`DESIGN.md`, `PRODUCT.md`): tema grafite em degraus de luminosidade, um único
  sinal de cor (no Vox, o azul), IBM Plex Sans/Mono, densidade limpa, sem decoração.
- **Organização do editor**: trilho de ícones + biblioteca à esquerda, monitor no centro,
  propriedades à direita, timeline com barra de ferramentas, painéis redimensionáveis e recolhíveis.
- **Timeline**: faixas com cabeçalho (silenciar, ocultar, bloquear), régua adaptável, miniaturas
  (filmstrip), formas de onda, encaixe magnético com linha-guia, marcadores, divisão na agulha,
  menus de contexto, seleção múltipla e agrupamento.
- **Propriedades**: transformação com keyframes por propriedade e curvas (linear, acelera,
  desacelera, suave, mola), cor, efeitos, máscara/recorte, velocidade.
- **Transições** com prévia animada (dissolver, fade pelo preto/branco, deslizar, empurrar, zoom,
  cortina, desfoque, flash, glitch), **efeitos** (tremor, glitch, flash, vinheta, granulação,
  faixas de cinema, desfoque, zoom lento, chroma key) e **filtros** com prévia no quadro atual.
- **Exportação** com escolha de contêiner (MP4/WebM/WAV), resolução (720p/1080p/4K), FPS,
  qualidade (bitrate), som e legendas gravadas, com barra de progresso real e cancelamento.
- **Projetos**: busca, lixeira com restauração, duplicar, renomear, exportar/importar projeto,
  miniaturas, salvamento automático.
- **Integração programática**: a API headless do FreeCut inspirou a ampliação das ferramentas do
  Claude (dividir, velocidade, filtros, efeitos, transformação/keyframes, marcadores, faixas,
  estilo de legenda, marca, exportar), que usam as mesmas operações da edição manual.

## Bibliotecas usadas em tempo de execução (jsDelivr)

lucide (ISC), mp4-muxer (MIT), webm-muxer (MIT), three.js (MIT), fontes Google (OFL).

## Limitações conhecidas (honestas)

- **Transcrição automática dentro do Vox**: o modelo não pode ser baixado dentro do Claude. A
  transcrição com tempo por palavra vem do agente de legendas (whisper.cpp) no Claude Code ou de
  um arquivo SRT/VTT; o Vox permite corrigir, editar o vídeo pela transcrição, remover pausas,
  traduzir com o Claude e exportar SRT/VTT.
- **Filtros de cor** usam `ctx.filter` do Canvas 2D: funcionam no Chrome/Edge/Firefox; no Safari
  a cor não é aplicada (o restante funciona).
- **LUTs (.cube)** e **curvas/rodas de cor** ainda não foram implementados.
- **Velocidade** altera o tom do áudio (sem correção de pitch).
- **AAC**: quando o navegador não codifica AAC, o MP4 sai com áudio Opus.
- **WebGPU** não é usado: o Vox desenha com Canvas 2D para funcionar em qualquer navegador.

## Checkpoint

Antes das mudanças estruturais: commit `423ebb5` na branch `vox-web` (tag local
`checkpoint-antes-redesign-freecut`).
