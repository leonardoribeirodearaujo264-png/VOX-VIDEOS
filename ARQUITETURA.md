# VOX Videos — arquitetura

Decidida depois da auditoria desta máquina, não por preferência abstrata.

## O que a auditoria encontrou

| | |
|---|---|
| CPU | Intel i5-3470 (2012), 4 núcleos / 4 threads, **sem AVX2** |
| RAM | 15,9 GB |
| GPU | Intel HD Graphics 2500 |
| **Encoder por hardware** | **nenhum funciona** — `h264_qsv`, `h264_nvenc` e `h264_amf` todos falham ao gerar arquivo. A Ivy Bridge não expõe sessão MFX utilizável aqui. **Encode é por CPU (libx264).** |
| Disco C: | 6,4 GB livres — **apertado, o projeto não pode morar aqui** |
| Disco D: | 209 GB livres — **é onde o app vive** |
| Node / npm | v24.14.0 / 11.9.0 |
| Python | 3.12.10, com venv já montado |
| FFmpeg | 9.0.1 full build |

## Decisões

### Backend: FastAPI sobre o motor local

As dependências estão em `requirements.txt`, com versões travadas. Instaladas e
testadas: faster-whisper (transcrição palavra a palavra), OpenCV (prévia de
legenda), Pillow, numpy, onnxruntime + rembg (recorte da pessoa), svglib +
reportlab (SVG dos elementos). O app **expõe** esse pipeline em vez de
reimplementá-lo.

Nada fora da pasta de instalação é lido. `motor/caminhos.py` deriva todo
caminho da raiz do produto, ou procura no sistema (FFmpeg, fontes). É o que
permite empacotar: sem isso o app só rodava na máquina de quem o escreveu.
O `.bat` acha o Python nesta ordem — `_python/`, `.venv/`, `python-ref.txt`
(uma linha, local, fora do Git), variável `VOX_PYTHON`.

> **Revisão de 2026-10-11.** A cliente decidiu incluir o Remotion **só para
> motion graphics** (títulos animados, lower thirds, contadores, cards),
> ciente da licença e do custo por render. Legenda, corte, zoom, elementos e
> o render final continuam em FFmpeg + libass: o Remotion gera clipes WebM
> com alfa que entram como mais uma camada. Detalhes em `backend/remotion.py`
> e `_remotion/LICENCAS.md`. O texto abaixo é a decisão original e continua
> valendo para tudo que não é motion graphics.

### Legendas: ASS/libass — **não Remotion**

Remotion era a preferência declarada. Não é a escolha certa nesta máquina:

1. **O pipeline já existe e está testado.** 12 presets de legenda, rastreio de
   rosto, marca d'água, QC. Migrar para Remotion é reescrever e re-testar o que
   já funciona.
2. **Velocidade.** Medido aqui: HyperFrames (mesma abordagem de render por
   Chromium headless) levou 30s para 10s de composição em branco. O caminho
   libass renderizou um vídeo completo de 35s — com correção de cor, zoom
   dinâmico, 3 overlays e legenda animada — em 62s.
3. **Licença.** O próprio repositório do Remotion sinaliza necessidade de
   licença comercial para empresas. Isto é trabalho pago para cliente.
4. **Fidelidade do preview.** Este é o ponto decisivo — ver abaixo.

### Preview: duas camadas, com papéis distintos

| Camada | Para quê | Fidelidade |
|---|---|---|
| **HTML/CSS sobre `<video>`** | arrastar, redimensionar, alinhar — resposta instantânea | aproximada |
| **Frame real via libass** | botão "preview fiel" | **idêntica ao render**, pixel a pixel |

A camada fiel funciona assim: o frame vira um vídeo de 1 quadro, o mesmo ASS é
queimado pelo mesmo libass do render final, volta um PNG. Leva ~0,3s.

Isso é o oposto de ter um renderizador para o preview e outro para a entrega —
que é como se produz a divergência entre "o que eu escolhi" e "o que saiu".

### Frontend: React + Vite + Tailwind

Vite por ser leve (o dev server sobe em segundos nesta CPU). Sem Next.js: não
há SSR nem rotas de servidor a justificar o peso.

### Preview sem travar

Ao importar, o backend gera um **proxy** em 540×960 / CRF 30. O player usa o
proxy; o render final usa o original. Numa CPU de 2012 isso é a diferença entre
preview fluido e preview travado.

## Estrutura

```
<pasta da instalação>\
  backend\            API: app.py, motor.py, grafo.py, matte.py, versoes.py...
  motor\              ferramentas absorvidas, chamadas por linha de comando:
                      caption_styles, caption_preview, watermark, elemento,
                      transcribe_local — e caminhos.py, o ÚNICO arquivo do
                      projeto que pode conter caminho absoluto
  frontend\           React + Vite + Tailwind
  presets\legendas\   27 presets de legenda (JSON)
  _fontes\            fontes próprias (OFL), viajam com o produto
  _elementos\icones\  SVG do Lucide (ISC); cache\ guarda os PNG recoloridos
  _modelos\           pesos baixados sob demanda (u2netp, 4,6 MB)
  _ffmpeg\bin\        opcional — FFmpeg entregue pelo instalador
  _python\            opcional — Python embutido, entregue pelo instalador
  requirements.txt
  projects\
    <id>\
      source\         vídeo original — NUNCA alterado
      proxy\          versão leve para o preview
      captions\       transcrição + ASS gerado
      thumbnails\     frames e previews de estilo
      renders\        saídas
      project.json    toda a configuração (edição não destrutiva)
  START-VOX-VIDEOS.bat
  STOP-VOX-VIDEOS.bat
```

## Portas

- backend: `http://localhost:8000`
- frontend: `http://localhost:3000`

O frontend fala com o backend por `/api`. Em produção local o backend serve o
build do frontend, e aí só a porta 3000 importa.

## Ordem de construção

Cada etapa é testada antes da seguinte. Uma função só é dada como pronta depois
de rodar de verdade, não depois de escrita.

1. ✅ auditoria e arquitetura
2. estrutura + backend subindo + frontend subindo + .bat
3. importar vídeo, proxy, player, safe area
4. transcrição palavra a palavra
5. galeria de estilos sobre frame real
6. preview interativo + editor de texto
7. render final + progresso
8. enquadramento, timeline, cortes automáticos, marca d'água, presets

---

# Reformulação para editor profissional

Esta parte documenta a segunda fase: a interface deixou de ser um painel de
três colunas e virou um editor, e o backend ganhou o motor que faz o vídeo
sair sozinho.

## A regra que organiza tudo: um renderizador só

O preview precisa reagir no instante do clique — esperar o servidor queimar
um frame a cada mudança de cor seria inutilizável. Mas dois renderizadores
diferentes (um para a tela, outro para o arquivo) é a receita para o usuário
escolher uma coisa e receber outra.

A solução tem três camadas, e nenhuma delas é "mais ou menos parecida":

1. **`bin/caption_styles.py`** gera o ASS. É o único lugar que decide
   agrupamento em blocos, palavra ativa, cores e animação.
2. **`frontend/src/legenda.js`** é o espelho em JS das MESMAS decisões, em
   1080×1920, convertidas para pixels por um fator de escala único. Não
   interpreta o estilo: reproduz o algoritmo.
3. **Os cards da galeria** usam o frame real do vídeo, extraído pelo
   `caption_preview.py`, que queima o ASS pelo próprio libass.

E o render final usa o filtro `ass=` — o mesmo que o preview — e não
`subtitles=`. O caminho até o libass é idêntico nos dois.

Quando `caption_styles.py` mudar, `legenda.js` muda junto. É o preço de ter
preview instantâneo e fidelidade ao mesmo tempo.

## Decisões que mereciam estar escritas

### Encoder: detecção por teste real, não pela lista do FFmpeg

`ffmpeg -encoders` lista `h264_nvenc`, `h264_qsv` e `h264_amf` em qualquer
build completo — a lista é do build, não da máquina. `motor.capacidades()`
codifica um frame de verdade com cada um e só aceita o que funciona. Nesta
máquina: nenhum. A interface diz isso em vez de prometer GPU.

### `etapas` é derivado do disco

O resumo de etapas no `project.json` é conveniência de interface. Se ele
divergir do que existe em disco — arquivo gerado por fora, pasta limpa na
mão — quem vale é o arquivo. `conferir_etapas()` reconcilia a cada leitura.

### Uma tarefa pesada por projeto

Duas exportações do mesmo projeto escrevem no mesmo `renders/final.mp4`. A
segunda corrompia o arquivo que a primeira estava fechando e o usuário
recebia um MP4 sem moov atom. `exigir_livre()` recusa com 409.

### `stderr` do render vai para arquivo, nunca para um pipe

O progresso vem do `stdout` (`-progress pipe:1`). Deixando o `stderr` num
pipe que ninguém esvazia, o buffer enchia com os avisos do libass (um por
diálogo) e o FFmpeg **travava no fim do render**, sem erro nenhum. Fica em
`renders/ffmpeg.log`.

### Histórico fora do updater do `setState`

Registrar no histórico é efeito colateral. Dentro do updater do `setProjeto`
ele rodava duas vezes (o React chama updaters duas vezes em
desenvolvimento), cada edição entrava em dobro na pilha e um Ctrl+Z voltava
meio passo. O projeto corrente vive num ref.

### Deslocamento horizontal da legenda

O ASS centraliza entre `MarginL` e `MarginR`; desbalancear as duas desloca o
texto. É linear até a margem lateral do preset — além disso a margem oposta
zera e o texto para de andar. Por isso o slider é limitado a ±`margem_lateral_pct`.

## O que NÃO está aqui, e por quê

- **Remotion** continua fora. A decisão da primeira fase não mudou: não há
  Remotion instalado neste projeto e o renderizador é FFmpeg + libass.
- **Reenquadramento automático por rosto**, **detecção de melhores momentos**
  e **destaque automático de palavras importantes**: o rastreio de rosto
  existe (`face_track.py`) e é usado para conferir se a legenda cobre o
  rosto, mas transformá-lo em reenquadramento confiável exige mais do que
  está pronto. Preferi não colocar botão que não funciona.
- **Altura de linha** na tipografia: o formato ASS não tem controle de
  entrelinha. Seria um controle que mexe no preview e não no arquivo final.
- **Aceleração por GPU**: detectada de verdade, indisponível nesta máquina.

## Fluxo completo, sem terminal

```
importar → (proxy automático) → EDITAR AUTOMATICAMENTE
   → analisa silêncios → transcreve → monta blocos → aplica estilo → cards
→ revisar: escolher estilo, ajustar cor/posição, editar transcrição, cortar
→ EXPORTAR → salva, valida, transcreve se faltar, sincroniza legenda,
   trata áudio, renderiza (com progresso), confere o arquivo → MP4
```

## Atalhos

| | |
|---|---|
| Espaço | reproduzir / pausar |
| ← → | frame anterior / próximo |
| S | dividir no playhead |
| Delete | excluir trecho selecionado |
| Ctrl+S | salvar |
| Ctrl+Z / Ctrl+Shift+Z | desfazer / refazer |

## Onde abrir

- `http://localhost:8000` — build de produção, servido pelo próprio backend.
- `http://localhost:3000` — dev server do Vite, com recarga a quente.

---

# Recorte, fundo e cena atrás da pessoa

## Dois modelos de recorte, de propósito

| | preview | exportação |
|---|---|---|
| modelo | MediaPipe Selfie Segmentation | RobustVideoMatting (ONNX) |
| onde roda | navegador, WebGL | servidor, onnxruntime |
| velocidade | ~30 fps | ~0,03 s/quadro (≈2 min para 35 s) |
| borda no cabelo | aceitável | melhor |

Não é inconsistência: é a única forma de ter preview em tempo real **e**
borda boa no arquivo. O que precisa bater entre os dois — posição, escala,
tempo das cenas, ganho do color match — vem do mesmo cálculo, escrito duas
vezes de propósito em `composicao.js` e `composicao.py`. **Quando mexer numa,
mexa na outra.**

O MediaPipe roda no navegador, não em Python: por isso a falta de AVX2 nesta
CPU não impede nada. O RVM usa `onnxruntime`, que funciona sem AVX2.

Modelos e WASM são servidos pelo próprio app (`/modelos`, `/mediapipe`).
Nada sai da máquina.

## Ordem da composição

```
fundo (cor | imagem | vídeo | desfoque do próprio ambiente)
  → cena do trecho, com fade de entrada e saída
    → sombra: o próprio alfa, borrado e deslocado
      → pessoa recortada, com color match
        → legenda
          → marca d'água
            → setparams
```

Legenda e marca ficam sempre por último: são elementos de tela, não fazem
parte do mundo atrás da pessoa.

## Armadilhas que custaram tempo

**`color` e `-loop 1` são infinitos.** A composição usa um canvas `color` e
mídias em loop. Sem `shortest=1` no overlay final da pessoa, o render nunca
termina — o fim de quem manda é a pessoa, que é finita.

**`overlay` em vez de `pad`+`crop`** para posicionar o cenário: o overlay
aceita deslocamento negativo e recorta sozinho. Com `pad`+`crop` seria preciso
calcular bordas à mão e `pos_x` negativo quebrava.

**O canvas do preview depende de `requestAnimationFrame`**, que o navegador
suspende quando a janela está atrás de outra. Por isso o `<video>` continua
visível até o canvas pintar o primeiro quadro: sem isso o usuário veria um
retângulo preto enquanto o modelo carrega.

**Uma cena criada com o playhead no fim do vídeo** nascia com fim antes do
início. O início recua para caber a duração mínima.

## Desempenho real nesta máquina

Vídeo de 35 s, 1080×1920, com recorte + fundo desfocado + uma cena:
recorte ~1 min, render ~4 min. Sem fundo nem cena o recorte nem roda.

---

# Desempenho da interface

Quatro coisas pesavam, em ordem de impacto:

**Os cards da galeria carregavam o PNG de 1080×1920.** Quatorze cópias na
tela davam ~111 MB de bitmap decodificado. Numa HD Graphics 2500 isso
engasgava a interface inteira. Agora o endpoint `/api/projetos/{id}/cartao`
devolve um JPEG de 220 px (~11 KB) — e, quando o frame caprichado ainda não
existe, tira um quadro do proxy na hora, para o card já mostrar o vídeo real
em vez de um retângulo cinza com texto de exemplo.

**O atalho abria a porta 3000**, o servidor de desenvolvimento do Vite: código
sem minificar, mapas de fonte e um processo Node a mais disputando a CPU.
O `START-VOX-VIDEOS.bat` agora abre a **8000**, o build otimizado servido pelo
próprio backend. A 3000 continua para desenvolvimento (`npm run dev`).

**O preview segmentava a cada `requestAnimationFrame`** — até 60 vezes por
segundo num vídeo de 30 fps, e mesmo com o vídeo parado. Agora só re-segmenta
quando `currentTime` muda.

**Cada quadro alocava um canvas novo** para o cache de máscaras (240 entradas
de 256×256 ≈ 63 MB, mais a coleta de lixo a 30/s). Tocando, o cache nunca
acertava, porque todo quadro é novo. Trocado por guardar apenas o último
quadro — que é exatamente o caso que importa: vídeo parado enquanto o usuário
mexe nos controles.

**O color match fazia dois `getImageData` por quadro**, forçando leitura da
GPU. Agora no máximo duas vezes por segundo; a luz média de uma cena não muda
em 500 ms.

Nada disso mexe na qualidade do vídeo: o render continua lendo o arquivo
original em 1080×1920, com o mesmo encoder e o mesmo CRF. As reduções são
todas na interface.

## Clareza

A barra de etapas abaixo do cabeçalho mostra o estado (Pré-visualização →
Transcrição → Estilo → Vídeo final) e oferece **um** botão de próximo passo,
mais um "Fazer tudo". Antes, abrir um projeto deixava o usuário diante de
cinco abas sem indicação de por onde começar: a galeria mostrava cards vazios
e a timeline dizia "transcreva para ver os blocos".

A caixa de seleção da legenda só aparece quando há legenda. Antes desenhava um
retângulo vazio rotulado LEGENDA sobre o rosto, e parecia defeito.

---

# Biblioteca de estilos de legenda

27 presets, todos no mesmo formato declarativo de antes — nenhum componente
fixo. Campos novos: `destaque_fonte`, `destaque_italico`,
`destaque_tamanho_pct` e `giro_graus`.

## Fontes sem instalar no Windows

As famílias do Google ficam em `_fontes/` e servem **as duas pontas**: o
navegador recebe por `/api/fonte/<família>`, o libass recebe pelo
`fontsdir` do filtro `ass`. O caminho vai **relativo** (`../../../_fontes`),
porque o ffmpeg roda com `cwd` na pasta das legendas e um caminho absoluto
traria o `D:` — e o dois-pontos separa opções de filtro, a mesma armadilha que
já partiu o caminho do `.ass` ao meio.

## Animações novas no motor ASS

| tag | como sai |
|---|---|
| `mola` | 0.8 → alvo → 1, duas `\t` encadeadas (overshoot do Hormozi) |
| `giro` | bounce + `\frz` por palavra |
| `gigante` | `\fscx130` → 100 |
| `blur` | `\blur6` → `\blur0` |
| `subir` | `\move` de 8px com `\fad`, ancorado no centro-base da linha |
| `lento` | `\fad(200,200)` |
| `glow` | contorno na cor do destaque, borrado e pulsando |
| `alternada` | cor por paridade do índice |
| `escada` | uma palavra por linha com `\h` de recuo crescente |
| `maquina` | um diálogo por caractere, cursor `_` piscando a 2 Hz |

**O ângulo do `giro` vem do índice da palavra, nunca de `random()`.** Cada
palavra ativa reemite o bloco inteiro; um ângulo sorteado a cada diálogo faria
o texto tremer.

## O que o libass NÃO faz

- **Gradiente animado**: o formato ASS não tem gradiente. Só com um
  renderizador em navegador.
- **Emoji colorido**: testado — sai monocromático. O libass não lê as tabelas
  CBDT/COLR. Emoji colorido exigiria compor PNGs por palavra.
- **Caixa deslizando entre palavras**: a caixa por palavra existe (contorno
  grosso na cor da caixa), mas deslizar suave de uma para outra precisaria de
  `\move` num layer de desenho, com a largura do texto calculada à mão.

## Espelho no preview

`legenda.js` reproduz cada animação nova em CSS, incluindo a mesma fórmula de
ângulo do `giro`. Verificado no navegador: com o preset EDITORIAL, o bloco sai
em Inter Tight e a palavra ativa em Instrument Serif itálico
`rgb(200,115,90)` — o `#C8735A` do preset, igual ao que o ASS escreve.

---

# O proxy não é uma concessão de qualidade

Ele existe por dois motivos concretos: **o navegador não decodifica HEVC**
(que é o que o iPhone grava) e arquivos 4K travam nesta CPU. O arquivo que
você envia fica **intacto** em `source/`, e é dele que a exportação lê.

O proxy antigo era fixo em 540×960 com CRF 30 — **373 kbps, um dezoito avos
do bitrate da origem**. Dava para editar, mas o player parecia ter estragado o
vídeo, e a reclamação era legítima: era isso que estava na tela o tempo todo.

Agora o proxy **acompanha a resolução da origem até 1080 de largura**; só
acima disso reduz, que é o caso para o qual ele foi inventado. CRF 20.

Medido no vídeo de 35 s, 1080×1920 HEVC a 6,87 Mbps:

| | SSIM vs. original | tamanho | tempo |
|---|---|---|---|
| proxy antigo 540p CRF 30 | 0,9402 | 1,0 MB | 9 s |
| **proxy novo 1080p CRF 20** | **0,9830** | 33 MB | 36 s |

Com busca exata no mesmo quadro, o novo é indistinguível do original a olho:
lábios, textura de pele e fios de cabelo soltos preservados. O antigo borra
os três.

O seletor **Prévia: alta / leve** fica na barra do player, ao lado do vídeo —
não numa aba de configuração — porque é ali que o usuário associa o controle
ao que está vendo. "Leve" volta a 640 px e CRF 28, para vídeos longos ou
máquinas lentas.

Projetos antigos continuam com o proxy que já tinham; trocar o seletor
regenera.

## Nome de arquivo do iPhone

O upload chegava com `'Vi' + U+0301 + 'deo saidinha .mov'` — acento
decomposto (NFD) e espaço antes da extensão. Normalizado para NFC e com as
pontas aparadas na entrada, senão é um caminho que aparece na listagem mas não
abre no FFmpeg.

---

# Três edições, e por que elas não viram três MP4

O editor monta **três edições completas e opostas** do mesmo material —
Impacto, Editorial e Social — variando estilo de legenda, ritmo, zoom,
tratamento de áudio e marca. Clicar numa aplica na hora e o preview mostra.

Elas **não renderizam três arquivos**. Renderizar é a parte cara (minutos por
vídeo nesta máquina) e duas dos três seriam jogadas fora. Cada versão é só um
conjunto de ajustes no `project.json`; só a escolhida vira MP4.

As três são opostas de propósito: três variações do mesmo visual não ajudam
ninguém a decidir. Impacto corta silêncios e usa zoom contínuo; Editorial não
corta nada e deixa o plano parado; Social fica no meio, com legenda gorda.

Aplicar uma versão muda a **edição**, nunca o material: cortes, fundo e cenas
ficam como estão.

# O travamento: medido, não adivinhado

| hipótese | medição | veredito |
|---|---|---|
| JavaScript bloqueando | 0 tarefas longas em 6 s | não era |
| DOM grande demais | 608 nós | não era |
| Seek rebaixando o arquivo | HTTP 206, range funciona | não era |
| Decodificação do vídeo | 29 fps, 0 quadros perdidos | não era |
| **CPU saturada** | **100%, OneDrive com 1082 s de CPU** | **era** |

O proxy em 1080p que eu tinha acabado de adotar piorava: 5× o custo de
decodificação do antigo. Medido neste vídeo:

| largura | CRF | SSIM | MB/35s | decodificação |
|---|---|---|---|---|
| 480 | 26 | 0,956 | 1,4 | 1,0× |
| **720** | **22** | **0,968** | **6,9** | **2,3×** |
| 1080 | 20 | 0,984 | 35,5 | 5,1× |

De 720 para 1080 o custo **dobra** para ganhar 0,016 de SSIM que ninguém
enxerga num preview de ~400 px. Padrão passou a ser 720; "alta" continua
disponível para quem quiser inspecionar em 100%.

**A URL do proxy leva a assinatura do arquivo** (`?v=720x1280-7.6`). Sem isso,
regenerar não trocava nada na tela: a URL era a mesma e o navegador servia a
versão antiga do cache.

---

# Elementos gráficos

63 ícones do [Lucide](https://github.com/lucide-icons/lucide) (ISC, uso
comercial liberado), em 6 categorias: Identidade, Texto de impacto,
Explicativos, Ilustrativos, Engajamento e Composição.

**Guardados como SVG, não PNG.** São desenhos de traço: a cor e a espessura
não estão fixadas no arquivo, então dá para recolorir e redimensionar sem
perder qualidade.

**O preview e o render usam o MESMO PNG.** `/api/elemento.png` rasteriza sob
demanda e guarda em cache; o `<img>` do preview e o `-i` do FFmpeg apontam
para o mesmo arquivo. Não é um desenho parecido feito em CSS.

**A busca é em português.** Cada ícone tem palavras do que a pessoa pensa
("prazo", "justiça", "fogo", "seta"), não o nome em inglês do arquivo.

## Três armadilhas na rasterização e na composição

**O `renderPM` não entrega alfa confiável.** Pedir `transparent` ainda deixava
um retângulo branco atrás do desenho — no vídeo virava um adesivo. A saída:
desenhar o traço em **branco sobre preto** e usar a luminância como canal
alfa. Ícone de traço é monocromático, então a luminância descreve exatamente
onde há tinta; depois é só pintar da cor pedida. A borda sai suavizada de
graça.

**PNG sem `-loop 1` entrega UM quadro, em t=0.** Depois do deslocamento no
tempo não sobrava nada para o `overlay` mostrar e o elemento simplesmente não
aparecia.

**Com `-loop 1` a entrada vira infinita** e o render não terminava — 28 MB de
um clipe de 4 s antes de ser morto. `shortest=1` no overlay resolve: quem
define o fim é o vídeo.

## Ordem na composição

Os elementos entram **acima do vídeo e abaixo da legenda**. A legenda é o
texto principal; um ícone por cima dela atrapalharia a leitura.

## Sobre o catálogo

O pedido original citava uma skill `elementos-graficos-video` com catálogo e
regras de posicionamento prontos. **Ela não existe nesta máquina** — nem nas
138 skills locais, nem no catálogo da conta. As categorias aqui são uma
proposta minha, montada a partir dos ícones disponíveis, e estão documentadas
como tal em `backend/elementos.py`.

---

# Mover e apagar direto no preview

Tudo que aparece sobre o vídeo — legenda, marca d'água e elementos gráficos —
é arrastável no preview e some com a tecla **Delete** ou com o botão de
lixeira que segue a seleção.

**A marca d'água passou a ter posição livre.** Antes ela só pulava entre os
quatro cantos, porque `watermark.py` desenhava o chip já posicionado num
canvas de 1080×1920. Agora aceita `--x --y` (o CENTRO do chip, em fração da
tela — a mesma convenção dos elementos, para o arraste funcionar igual nos
dois). Mesmo no modo livre o chip é mantido dentro da área útil: fora dela o
Reels cobre com a própria interface.

**Apagar virou uma operação só.** Antes a tecla Delete servia apenas para
cortes da timeline, e remover um elemento ou a marca exigia caçar a lista no
painel lateral. `excluirSelecionado` decide pelo tipo do que está
selecionado: elemento sai da lista, marca e legenda são desligadas, corte usa
o caminho que já existia.

Verificado no navegador: a marca arrastada gravou `x=0.92 y=0.80` (travada no
limite da área útil), o elemento arrastado gravou a nova posição, e Delete
removeu os dois — `marca.ativa=false` e só o segundo elemento restando.

---

# Corte manual: por que parecia quebrado

Nenhuma função estava com defeito. O problema era o playhead ficar em
**00:00:00:00** e a interface não dizer nada sobre isso:

- **Dividir** aparecia habilitado e não fazia nada — não existe corte no
  instante zero.
- **Excluir** e **Ripple** ficavam apagados, porque exigem um trecho
  selecionado.
- **Fim aqui** criaria um trecho de duração zero.

E mover o playhead exigia acertar a régua de 24 px no topo: clicar na trilha
apenas selecionava.

O que mudou:

- **Clicar em qualquer ponto da timeline move o playhead**, inclusive sobre
  as trilhas. Os blocos continuam selecionando, mas já não engolem o clique.
- **Dividir fica desabilitado** quando não há onde cortar, com a explicação na
  dica em vez do silêncio.
- **Início aqui / Fim aqui** se desabilitam quando criariam um trecho vazio.
- O tempo do playhead (`corte em 15.59s`) fica à vista na barra.

# Editar escrevendo

Uma caixa de texto na aba Efeitos lê o pedido e devolve os ajustes.

**É um interpretador por REGRAS, não um modelo de linguagem.** Procura
palavras e números conhecidos e mapeia para campos do projeto: estilo, cor,
tamanho, posição, caixa alta, silêncio (com o limite em segundos), zoom,
ruído, voz, fundo e marca.

A escolha é deliberada: um modelo de verdade exigiria API externa, com chave
e custo por chamada, e a regra deste projeto é não ativar serviço pago sem
autorização. Este roda local e de graça.

**Mostra o que entendeu antes de aplicar.** E quando não reconhece nada, diz
isso com todas as letras em vez de fingir — "deixa mais emocionante" devolve
a lista vazia e explica a limitação. Pedido aberto, ordem temporal ("põe fogo
quando ela falar de prazo") e negação complexa estão fora do alcance.

---

# A timeline deixou de ser uma faixa fixa

Ela tinha **190 px fixos**. Num notebook as trilhas ficavam espremidas e a de
legenda encostava na borda da janela — dava para ver, mas não para trabalhar.

- **Altura ajustável:** arraste a barra entre o preview e a timeline. Duplo
  clique alterna entre compacto e alto. A altura fica no `localStorage`, não
  no projeto: é preferência de quem edita, vale para todos os vídeos da mesma
  máquina.
- **Trilhas mais altas:** 58/38/34/34 no lugar de 44/30/26.
- **Trilha EL nova:** elementos gráficos e cenas estavam no projeto mas não
  apareciam na timeline — não dava para ver quando cada um entra sem abrir o
  painel.

# O botão "+"

Junta num lugar só o que dava para acrescentar ao vídeo mas estava espalhado:
era preciso saber de antemão que "cena" morava na aba Fundo e "ícone" em
Elementos. O menu pergunta o que o **usuário** quer, não como o código está
organizado:

| opção | o que faz |
|---|---|
| Vídeo ou imagem na tela | cobre o vídeo no trecho (B-roll) |
| Cena atrás da pessoa | entra no fundo, pessoa recortada na frente |
| Elemento gráfico | abre o catálogo de ícones |
| Legendas | transcreve, ou avisa que já está feito |
| Outro vídeo | importa como projeto separado |

## B-roll não paga o preço do recorte

A cena ganhou um campo `modo`. Com `"atras"` ela entra antes da pessoa no
grafo e **exige o alfa** — que leva minutos nesta máquina. Com `"cobrir"` ela
tapa a tela inteira, depois da pessoa, e **nenhuma segmentação é necessária**.

Verificado: um projeto só com B-roll devolve `compondo: False` e o render sai
em segundos, com a cena entrando e saindo no tempo certo.


## Camadas, layout inteligente e animação (2026-10-11)

Tudo o que fica por cima do vídeo (ícone, imagem/manchete, 3D, motion do
Remotion, @) é uma **camada** com a mesma régua: centro `x,y` em fração da
tela (0 a 1), tamanho (`tamanho` px a 1080 para ícones, `escala` fração da
largura para o resto), `rot` em graus (horário), `opacidade`, `travado`,
`entrada`/`saida` `{tipo, dur, ease}` e `flutuar`. Formato antigo
(`entrada: "pop"` + `transicao`) continua lido por `animacao.normalizar`.

Três gêmeos JS/Python, cada um com casos compartilhados em `casos/`:

| Gêmeo | Faz | Casos |
|---|---|---|
| `motor/rosto.py` (só Python) | trilha de rosto: YuNet (OpenCV Zoo, MIT, `_modelos/rosto/`), 5 amostras/s a 320 px, interpolação e buracos ≤ 1 s, cache em `analise/rosto.json` | — |
| `motor/arranjo.py` / `frontend/src/arranjo.js` | onde uma camada nova cabe: rosto (união no intervalo), legenda (caixa do preset), áreas seguras, outras camadas; ordem acima → lado → terço de cima → laterais; encolhe até 55%; `sem_espaco` | `casos/arranjo.json` |
| `motor/animacao.py` / `frontend/src/animacao.js` | estado por instante (opacidade, deslize, escala, desfoque, revelado) e, no Python, as expressões do ffmpeg | `casos/animacao.json` (gerado pelo Python) |

No render (`grafo.py`): `format=rgba → rotate → alfa por quadro → scale
eval=frame → setpts → overlay(x,y com deslize)`. O alfa por quadro
(`grafo.cadeia_alfa`) é `split → alphaextract → geq=lum → alphamerge`: a
curva roda num plano só. A primeira versão era um `geq` em r, g, b e a, e
na marca — PNG do tamanho da tela — isso custava 80% do render (medido no
vídeo de 35 s: 6 s de saída em 151 s; com a cadeia nova, 28 s; sem nenhuma
animação, 21 s). Por isso a marca também é **recortada ao chip**
(`grafo.caixa_opaca`, bbox do alfa + 2 px) antes de qualquer filtro por
quadro, e o overlay compensa o recorte. A cadeia de alfa tem de vir ANTES do
`scale` por quadro: o ffmpeg 8 corrompe memória se o geq receber quadros de
tamanho variável. Desfoque é "reduz e amplia" por quadro (gblur não anima);
revelar é máscara por coluna no geq. O @ é PNG do tamanho da tela
(`watermark.py`, com `--rot`), animado como camada e com `trechos` opcionais.

Toda alça que a caixa mostra é honrada pelo render (regra: preview = MP4):

| Camada | mover | redimensionar | girar | entrada/saída | como chega ao render |
|---|---|---|---|---|---|
| ícone / imagem | x,y | tamanho / escala | rot | sim | PNG + rotate + alfa por quadro |
| 3D | x,y | escala | rot | sim | cada um dos 3 clipes: `drawtext` (texto da face, no clipe), `rotate`, alfa por quadro com `origem` (a curva continua de um clipe para o outro), scale por quadro |
| motion (Remotion) | x,y (deslocamento do WebM) | escala | rot | sim | **re-render na fila**: `POST /api/projetos/{pid}/motion/{mid}/render` grava `props_pendentes` e enfileira; o WebM antigo fica até o novo terminar; o preview aplica a diferença (escala/rot/x,y em relação a `props`) em CSS em torno de `props.x,y`, a mesma conta do `rotate()` em torno de `(x,y)` no `Root.tsx`. A exportação espera a fila (até 5 min) |
| legenda | y_pct / desloc_x_pct | tamanho (altura) e margem_lateral_pct (largura) | — | — | ASS (`caption_styles.py`); `legenda.caixaLegenda`/`presetDaCaixa` são a ida e volta |
| @ | x,y | tamanho | rot | sim | `watermark.py` (com `--instagram` para o glifo) |

O site do Remotion compilado na máquina do usuário guarda a **assinatura**
(SHA-256 de `_remotion/src` + config) em `site/.vox-assinatura`; a fila
recompila (`remotion.garantir_site`, ~5 s) antes de renderizar quando as
composições mudaram — senão uma prop nova (`rot`) seria descartada pelo zod
e o render sairia diferente do preview.

**Revisão do project.json.** `gravar()` sobe `revisao` (`versao` já era o nome da edição das três versões) a cada gravação que
muda o conteúdo editável (não sobe por `etapas`/`atualizado_em`). A tela
manda a versão que conhece no PATCH; mais antiga que a do disco = 409 e a
tela avisa e recarrega. Ao recarregar/fechar a página com gravação pendente
(dentro dos 700 ms), o PATCH vai por `fetch keepalive`. No PATCH, os campos
do motion que são da fila (`estado`, `arquivo`, `props`, `props_pendentes`,
`arquivo_novo`, `erro`, `render_s`) vêm sempre do disco: a tela nunca os
muda de propósito e um estado velho não pode desfazer um render.

Setas do teclado: `CaixaTransformacao` ouve `keydown` na fase de **captura**.
O atalho do App (setas = andar um quadro) ouve na bolha e, ao mudar o tempo,
re-renderiza o preview — a re-renderização tirava o ouvinte da caixa antes
de ele receber a tecla (medido com log: a tecla chegava à janela e sumia).
Com uma camada selecionada o App não anda o quadro.

Na tela: `CaixaTransformacao.jsx` (mover, alças, girar, ímã, setas) envolve
cada camada; `PainelPropriedades.jsx` edita os números, entrada/saída e a
trava. Mover à mão (arrastar ou setas) grava `travado: true`: o layout e o
agente não movem mais; destravar é pelo painel.


## Controle total por conversa, autoconferência e notícia conferida (2026-10-11, Etapa 2)

**Camadas por ferramenta** (`backend/camadas.py`, servido pelo catálogo de
`ferramentas.py` ao chat Rápido e, por MCP, ao Editar com IA): toda camada
tem um id (`marca`, `legenda`, ids de `elementos`, `elementos3d`, `motion`)
e as ferramentas `listar_camadas` (inventário + o que está na tela num
instante + rosto + conflitos), `trilha_rosto`, `ajustar_camada` (posição por
nome ou x/y, largura/tamanho, rotação, cor por nome ou hex, estilo, fonte,
entrada/saída, t0/t1, trechos do @, texto do 3D/motion, instagram, ativa,
travado), `apagar_camada`, `duplicar_camada`, `limpar_camadas`. Regras que o
código impõe: mover passa por `ferramentas.posicionar` (layout inteligente)
e trava a camada; camada travada só se move com `travado=false` ou
`forcar_posicao`; a legenda não gira; motion que muda escala, rotação, texto
ou cor é re-enfileirado (`ferramentas.reenfileirar_motion`, a mesma função
da rota da tela). Nomes de posição: `camadas.POSICOES`; nomes de cor:
`camadas.CORES`.

**Autoconferência visual**: `app.quadro_composto(pid, t)` compõe UM quadro
no instante t (tempo da fonte) com o grafo real — legenda ASS, @, ícones,
imagens, 3D, motion — no tamanho de saída do projeto (como o export), reduzido a 540 px só no
fim, em JPEG (~80 kB; PNG passava de 1 MB e estourava o buffer do SDK),
a partir do proxy, sem fundo/cenas, usando um bloco `[t-0.3, t+0.3]` e
`-ss` na saída. O arquivo fica em
`<projeto>/_agente/quadros/` (a cerca deixa o agente ler; a pasta guarda os
40 mais recentes). A ferramenta `conferir_quadro` devolve o caminho + o
relatório geométrico (`camadas.relatorio_quadro`: cobertura do rosto,
cruzamentos, fora da tela, densidade). No chat Rápido a imagem vai dentro do
`tool_result` (`chat.conteudo_resultado`); no agente, ele lê o PNG com
`Read`. Rota de apoio: `GET /api/projetos/{pid}/quadro?t=` (JPEG).

**Notícia com fonte** (`backend/noticia.py`): `cartao_manchete` exige
`url`, `veiculo` e aceita `data`; `noticia.conferir` abre a página (http(s),
2,5 MB, 12 s) e exige que ≥ 50% das palavras do título (> 3 letras) estejam
no texto dela, senão recusa com a explicação. O cartão mostra título,
VEÍCULO · data e o domínio; o manifesto `midia/assets.json` guarda url,
veículo, data e `conferida_em`. Cores do cartão vêm do `tema` do projeto.

**Modelos** (`backend/modelos.py`): JSON com legenda (estilo + ajustes), @
(estilo e cores, nunca o arroba), `tema` (cor, cor_destaque, fonte), fundo,
zoom e animações padrão; `aplicar` nunca toca em cortes, transcrição ou
textos, e recolore ícones para o tema; `salvar` extrai do projeto atual.
Os do VOX: `presets/modelos/*.json` (vão no instalador); os da pessoa:
`<base>/Config/modelos/`. O projeto guarda `tema`, `animacao_padrao` e
`modelo`; `adicionar_elemento`/`inserir_imagem` nascem com esses padrões.

**Os 10 comandos com a API real**: `testes/comandos_reais.py` (não é
coletado pelo pytest; gasta dinheiro) copia o "Vídeo saidinha" para
`_tmp/base_comandos`, roda cada comando pela mesma rodada da tela e grava
project.json antes/depois, quadros compostos antes/depois e o custo em
`_tmp/base_comandos/relatorio/relatorio.md`.


## Modelos de edição, referências e os recursos novos da legenda (2026-10-11, Etapa 3)

**Modelos** (`backend/modelos.py`, JSON em `presets/modelos/` e
`<base>/Config/modelos/`): além de legenda/@/tema/fundo/zoom/animações, um
modelo traz `regras` (texto que o agente lê em `ler_timeline` como
`regras_modelo`), `cadencia` (`elementos_a_cada_s`, `max_simultaneos`),
`motion_padrao` (fonte/entrada/corCaixa… por tipo de motion; vira padrão de
`adicionar_motion` junto com as cores do `tema`), `abertura` (faixa gerada
por `noticia.desenhar_faixa`, elemento de imagem com `origem: "abertura"`,
trocada a cada aplicação e removida por modelo sem abertura), `referencia`
e `miniatura` (fundo, palavras e título da galeria). Nove modelos: os 5 da
spec (Jurídico Premium, Notícia Urgente, Reels Dinâmico, Minimalista,
Explicativo) e os 4 das referências (`ref1-estudio-roxo`, `ref2-cartao-bege`,
`ref3-serif-editorial`, `ref4-painel-terracota`), cada um com um preset de
legenda próprio (`presets/legendas/13..16`). Rotas: `GET /api/modelos`,
`POST /api/projetos/{pid}/modelos/aplicar` (devolve o projeto gravado; a
tela adota inteiro, sem PATCH de volta), `POST /api/modelos`,
`DELETE /api/modelos/{id}`. Galeria: `GaleriaModelos.jsx` (aba Modelos),
miniatura animada desenhada pelo mesmo motor da legenda do preview, com a
palavra ativa andando num intervalo global.

**Legenda, quatro recursos das referências** (`caption_styles.py` ↔
`legenda.js`, `estiloPalavra` recebe `futura`): `acumular` (a palavra
ainda não falada não entra no diálogo: o bloco cresce palavra a palavra),
`fantasma` (em vez de sumir fica com `\alpha&HA6&`, 35% visível),
`destaque_negrito` (destaque por PESO: fonte base regular e `\b1` na ativa e
na palavra-chave; o libass engrossa a Inter variável, o navegador usa o peso
700 da mesma fonte) e `caixa_destaque` (com `caixa_bloco`, a palavra ativa
ganha `\3c` na cor de destaque com texto escuro: a pílula). Medido em
11/10/2026: o libass desenha a caixa opaca (BorderStyle 3) por LINHA e por
TRECHO de cor — não existe caixa por palavra com vão entre as palavras; a
"caixa preta justa por palavra" da ref2 é a caixa de bloco com 1–3 palavras.
`Instrument Serif Italic` entrou no mapa de fontes (o CSS a serve como
`font-style: italic` da família).

**Zoom no preview, tremor e preto e branco** (`motor.filtro_zoompan`,
`filtro_pb`, `expressoes_tremor` ↔ `frontend/src/zoom.js`): o preview passou
a aplicar o zoom (global e por trecho) no `<video>` com a mesma conta do
zoompan, no tempo da saída; `zoom_em_trecho` aceita `tremor: true` (senos
41/29 rad/s, amplitude 1,2% do quadro, em `x`/`y` do zoompan e em
`translate` no preview); `trecho_preto_e_branco` grava `auto.pb_trechos` e
vira `hue=s=0:enable=…` na pessoa (legenda, @ e elementos continuam em cor)
e `filter: grayscale(1)` no preview. Os dois pipelines (export e caminho
simples) usam as mesmas funções.

**Checklist** (`_remotion/src/Checklist.tsx`): itens já na tela, apagados,
acendendo com check na cor de destaque no instante `t` de cada um;
`adicionar_motion` tipo `checklist` com `itens=[{texto,t}]`.

**Layout, decisão da cliente**: `ajustar_camada` com `posicao:
acima_da_cabeca` que não cabe tenta o lado do rosto com a largura que couber
(≥ 55% da pedida) antes de aceitar a redução, e o prompt proíbe forçar para
dentro das faixas seguras.

**Lado a lado**: `testes/modelos_lado_a_lado.py` aplica cada modelo numa
cópia do Saidinha (ícone + manchete de exemplo na cor do tema), compõe dois
quadros e monta uma folha com o quadro da referência; saída em
`_relatorios/modelos-<data>/`.

## Remotion obrigatório, biblioteca premium, profundidade e cenário (2026-10-11, Etapa 4)

A cliente olhou as folhas lado a lado da Etapa 3 e nomeou o problema:
ícones chapados, cartão de notícia pequeno e ilegível, @ colado na legenda,
modelos todos parecidos. A Etapa 4 responde com quatro frentes, feitas por
três agentes em worktrees próprios (`etapa4-a/b/c`) e integradas aqui.

### Remotion obrigatório (Agente A)

A edição automática, as três versões e os modelos **exigem** o Remotion.
`remotion.bloqueio()` devolve `None` quando pronto ou a frase que explica o
que falta e o que fazer (não instalado / instalando / incompleto);
`remotion.estado()` traz `obrigatorio: true` e `bloqueio`. `ferramentas.
executar` recusa `editar_automaticamente`, `gerar_tres_versoes` e
`aplicar_modelo` com `ErroFerramenta(bloqueio)`; as rotas `/auto`, `/previas`
e `/modelos/aplicar` respondem **409** com a mesma frase
(`app._exigir_remotion`). O resto do editor funciona sem ele. Na primeira
abertura sem Remotion (`configIA.remotion.pronto === false` e sem aceite),
`PrimeiraAbertura.jsx` mostra os termos (licença da Remotion AG, o que é
baixado, tamanho), com **Instalar agora** (só com o aceite), **Instalar
depois**, progresso por etapas, Cancelar e, em falha, motivo + **Tentar de
novo**; `BloqueioRemotion.jsx` aparece em Edição automática e na galeria de
modelos com "Instalar agora". Teste: `testes/conftest.py` libera o bloqueio
por padrão (a bateria roda sem Remotion instalado); `test_remotion.py` e os
testes do bloqueio o religam explicitamente.

**Instalação menor, medida**: `@remotion/bundler` e `@remotion/cli` viraram
`devDependencies`; `remotion.podar()` roda `npm prune --omit=dev` e apaga
`node_modules/.cache` depois de compilar. Base limpa real (2026-10-11):
**816 MB → 454 MB** (node 97 + node_modules 325, dos quais Chrome 281 + site
28), instalação completa em **125 s** nesta máquina. Achado medido: apagar
os `.map` quebra o render (o renderer abre `site/bundle.js.map`); ficam.
Custo: a primeira recompilação após uma atualização do VOX reinstala o
bundler do cache do npm (~2 min, em segundo plano na fila) em vez de ~5 s.

**Ícones chapados fora do automático**: `ia_edicao` não recebe mais o
catálogo de ícones nem devolve `elementos` (`VERSAO_PROMPT = 3`); os modelos
não recolorem ícones; a aba virou "Ícones simples" (só inserção manual).

### Biblioteca premium de motion, catálogo e cache (Agente B)

Composições em `_remotion/src/` (todas transparentes, `duracaoEntrada`/
`duracaoSaida` em segundos, cores e fonte das props, `rot` no `Root.tsx`):
`Titulo` em 4 estilos (`destaque` com `*palavra*` em corDestaque e
pílula/sublinhado que se desenha; `mascara` linha a linha; `palavra` com
mola; `serif` editorial com kicker); `CardNoticia` em vidro com título
**nunca abaixo de 48 px @1080** (auto-ajuste até 4 linhas, depois corta) e
variantes `manchete`, `print` (imagem em data URL), `urgente`, `lateral`,
`tela_cheia`, entrada 3D; `LowerThird`, `Contador` e `Checklist` com vidro;
`Destaque` (traços à mão: pílula, sublinhado, círculo, seta, risco, por
stroke-dashoffset com tremor); `Juridico` (balança, martelo, documento,
código, calendário em 2,5D); `Transicao` (wipe, flash, zoom_blur, slide;
0,4–0,7 s). Helpers em `comum.ts` (`vidro`, `sombra`, `molaReal`,
`entrada3D`, `partesDestaque`, `ajustarCorpo` com quebra determinística por
largura média de cada fonte).

**Catálogo** (`backend/motion_lib.py`): `TIPOS[tipo] = {composicao,
descricao, tam, y_padrao, args, props}`. `props(args, p)` aplica pedido >
`p["motion_padrao"][tipo]` > `p["tema"]` > padrão (inclusive `cor` e
`corDestaque`: um cartão creme com texto escuro num modelo de legenda branca
precisa disto), valida e limita com `ValueError` em português. A ferramenta
`adicionar_motion` é **gerada** do catálogo (`ferramentas.
_schema_adicionar_motion`: enum dos tipos, união dos args, descrição por
tipo) e `_adicionar_motion` é genérico: `motion_lib.validar` + layout
(`posicionar`; `ignorar_rosto` quando a camada vai atrás da pessoa) +
`remotion.novo_nome(tipo, props)` determinístico. `remotion.TIPOS` deriva do
catálogo (+ `card` antigo só para projetos gravados). `GET /api/motion/tipos`
entrega `para_api()`; `TAM_MOTION` do preview tem os mesmos tamanhos.
`cartao_manchete` (agente) usa `card_noticia` na variante do modelo quando o
Remotion está pronto e cai no PNG só sem ele; registra no manifesto do mesmo
jeito. `testes/test_motion_lib.py` lê o `Root.tsx` e garante catálogo ↔
composições.

**Cache de render** (`remotion.chave_cache`): SHA-256 do JSON canônico das
props + composição + assinatura do código; WebM em `<base>/Cache/motion/`
(LRU, 600 MB). `renderizar` consulta antes de abrir o Node e devolve
`cache: True` sem contar render na licença. Medido: 7–20 s por render real
a 540×960; acerto de cache é cópia de arquivo.

### Profundidade das camadas e troca de cenário (Agente C)

Toda camada visual (ícone, imagem, 3D, motion) aceita `profundidade` ∈
`frente` (padrão) | `atras` (a pessoa passa na frente) | `fundo` (atrás da
pessoa e antes do cenário); legenda e @ ficam sempre na frente
(`camadas.ajustar` recusa com motivo). `backend/profundidade.py`:
`separar(q)`, `camadas_atras(q)`, `precisa_recorte(q)` (fundo trocado, cena
`atras` ou qualquer camada atrás/fundo) e `compor_camadas(...)`, que desenha
cada tipo com a MESMA cadeia que `grafo.montar` sempre usou (agora os três
laços da frente também passam por ela; cada camada mantém o seu rótulo
`[comel0]`, `[commo0]`, `[com3d0]` e a frente termina em `[comf]`). Ordem no
grafo: fundo/cenário → camadas `fundo` → cenas → camadas `atras` → sombra de
contato → pessoa recortada → B-roll → camadas `frente` → legenda → @. Sem
alfa (modelo ausente), nada some: as camadas de trás entram na frente.

**Recorte estável** (`matte.py`): mediana móvel centrada sobre os
quadros-chave (`suavizar` 3), máscara interpolada entre chaves (passo 3 sem
degrau), feather gaussiano pela mesma fórmula do preview, cache por sidecar
`_alfa.json` (chave = impressão do arquivo + parâmetros + versão). Medido no
Saidinha (35 s, 1080×1920, CPU): primeira geração **277 s** (0,78 s por
inferência), segunda chamada **0,006 s**; tremor médio **−45 %**, pico
**−72 %**. `matte.alfa_de_quadro` gera o alfa de **um** quadro (~1 s) para
`app.quadro_composto`: a autoconferência do agente mostra a pessoa na frente
do título que ele mandou para trás, com o fundo/cenário real; `grafo.montar`
aceita o PNG do alfa em loop no lugar do `_alfa.mp4`.

**Cenário** (`backend/cenarios.py`, `_cenarios/`): biblioteca de 10 fundos
(8 fotos **CC0** do Wikimedia Commons com licença conferida pela API antes
do download + 2 procedurais), `LICENCAS.md` com tabela; `listar()` só oferece
o que tem licença aceita E arquivo. `aplicar(p, id_ou_arquivo, desfoque,
sombra, color_match, escala, pos, encaixe)` grava `fundo.modo = "cenario"`;
`filtros_cenario` e `filtros_sombra` (os parâmetros da sombra vêm de
`composicao.parametros_sombra`, 1:1 com o Palco — o preview usava blur 26 px
e o render sigma 11,8; agora os dois usam 11,8). Rotas `GET /api/cenarios`,
`/api/cenarios/{id}/miniatura`, `/api/cenarios/{id}/arquivo`. Ferramenta de
chat `trocar_cenario` (biblioteca ou arquivo próprio; `remover`). Modo
**Cenário** na aba Fundo (grade de miniaturas, crédito/licença, enviar
imagem/vídeo, desfoque). Preview: `Palco.jsx` desenha fundo/cenário →
camadas `fundo` → cena → camadas `atras` → sombra → pessoa; `Preview.jsx`
passa `camadasAtras` (`profundidade.js: prepararCamadasAtras`) e, para
camadas atrás, mantém só a caixa de transformação (o desenho vem do canvas).
`PainelPropriedades` ganhou o seletor Frente / Atrás da pessoa / Fundo.

### Modelos refeitos e o agente

Os 9 modelos (`presets/modelos/`) têm `motion_padrao` só com tipos do
catálogo e identidade própria (fonte + estilo de título + variante do cartão
+ forma do destaque + transição, sem par repetido — `test_os_nove_modelos_
tem_identidades_distintas`), regras que citam a biblioteca e terminam em
"Nunca ícones simples", `recolorir: false`. A abertura do Notícia Urgente é
um motion premium (`abertura: {tipo: "motion", motion: {...}}`): quem o
enfileira é `ferramentas.executar("aplicar_modelo")`, com `origem:
"abertura"` e travado; aplicar outro modelo o remove. Prompts (chat Rápido e
agente): bloco PROFUNDIDADE e a descrição da biblioteca; `_adicionar_motion`
passa `ignorar_rosto` ao layout quando a camada vai atrás.

**Queda de conexão depois das ferramentas**: o evento `erro` do chat Rápido
traz `feitas` (rótulos das ações já aplicadas), `acoes` e `projeto`; o painel
diz "N ações já tinham sido aplicadas e continuam valendo: … Não repita o
pedido; Ctrl+Z desfaz" e adota o projeto final.

**Scripts de aceitação**: `testes/instalar_remotion_base.py` (instalação
limpa numa base de teste, medida), `testes/comandos_reais.py --lista etapa4`
(6 comandos da aceitação pelo Editar com IA, esperando a fila de render
antes dos quadros) e `testes/modelos_lado_a_lado.py` (cada modelo com os
elementos premium que declara, fila esperada, folha com a referência).

### Nada em cima do rosto: acima da cabeça → tela dividida → cobrir (2026-10-12)

As folhas da Etapa 4 mostraram cartões, títulos e checklists sobre o rosto
(a regra antiga: "sem espaço → reduz → terço de cima", depois "→ atrás").
As referências nunca fazem isso: quando entra informação, **movem a pessoa**
(tela dividida, ref2/ref3), ou cobrem tudo (ref1), ou põem só uma palavra
gigante atrás (ref4). A decisão da cliente virou regra do layout.

**Ordem** (`motor/arranjo.py` ↔ `frontend/src/arranjo.js`, casos gerados
pelo Python em `casos/arranjo.json`): (1) acima da cabeça, inteiro, sem
tocar a caixa do rosto — a **união da trilha no trecho inteiro** da camada
com 4 % de margem (`rosto.uniao`), não o primeiro quadro; elementos
pequenos (≤ 0,36 × 0,22) também podem ir ao lado do rosto (ref1); (2)
**tela dividida**; (3) **cobrir**, só com `cobrir: true`. `PASSOS_ESCALA`
parou em 0,8: reduzir abaixo disso não é solução, é erro de layout. Não
existe mais `sem_espaco`, `terco_cima` nem `meio_lateral`, e "atrás" nunca
é saída do layout.

**Tela dividida** é um estado da composição (`motor/divisao.py` ↔
`frontend/src/divisao.js`, casos em `casos/divisao.json`), guardado em
`project.divisoes: [{id, t0, t1, altura, cor, oy, y_pct_legenda, cenario?}]`
no tempo da fonte. A faixa de cima tem `altura` = altura do elemento + 2 ×
0,05, presa a [0,35, 0,50] (1,0 = cobrir); o elemento fica centrado nela
(`centro_elemento`). A pessoa é **cortada** (escala 1, sem deformar) numa
janela de altura `1 − altura` que começa em `oy`, escolhido para o rosto
ficar inteiro e centrado (`enquadramento`), e desenhada a partir de
`y = altura`. A legenda vai para a divisa (`y_pct_legenda`: logo abaixo da
faixa e acima da testa reenquadrada). O @ some nesses trechos (a posição
dele é do quadro cheio e cairia no rosto; as referências não têm @).
`ferramentas.posicionar` cria ou alarga a divisão (`criar_ou_juntar`: duas
nunca se sobrepõem — a pessoa só tem um enquadramento por vez), grava
`oy`/`y_pct_legenda` com a trilha do trecho e devolve `divisao`/`patch_
divisoes`; quem insere põe `divisao: id` na camada; `executar` poda divisões
órfãs (camada apagada). Cada modelo declara `tela_dividida: {cor, altura,
usa_cenario}` (vai para `project.tela_dividida` ao aplicar).

**Render** (`backend/dividir.py`, chamado por `grafo.montar`): `[pessoa_src]
split` → por divisão, `color` (ou cenário em `-loop 1`) na faixa de cima +
`crop=W:hb:0:oy` da pessoa em `overlay=0:altura·H`, com `enable` na janela
de saída; com fundo trocado o **alfa** recebe o mesmo corte (`filtros_pessoa`
com `cor_faixa="black"`) e a faixa vai sobre o fundo (`filtros_faixa`). A
legenda: `motor.ass_do_projeto` passa `--divisoes` (janelas de saída +
`y_pct`) ao `caption_styles`, que põe `\pos` (ou reescreve o `\move` do
`subir`) nos Dialogue desses trechos. A troca de enquadramento é um **corte
seco** em render e preview (as referências cortam — "saltos de
enquadramento" medidos; um fundido da pessoa reenquadrada exigiria dois
vídeos no preview); a animação é a do elemento. `fundir=True` existe em
`dividir` para quem quiser o fade da faixa.

**Preview**: `Preview.jsx` lê `divisaoEm(projeto.divisoes, t)`, desenha a
faixa (div com a cor) e aplica ao `<video>` `clip-path` + `translateY`
(`divisao.estiloPessoa`) — somado ao transform do zoom; a legenda ao vivo e
a caixa dela usam `y_pct_legenda`; o `@` não é desenhado. Com recorte ligado
o `Palco.jsx` faz o mesmo no canvas (faixa no fundo, pessoa recortada
desenhada por `drawImage` da janela).

**Atrás da pessoa, só a palavra gigante** (`ferramentas.pode_ir_atras`):
`profundidade: atras` é aceita apenas para um `titulo` de UMA palavra, sem
subtexto/kicker, com escala ≥ 2,4 (≈ 230 px em 1920; a composição prende a
largura em 90 % do quadro) **e legível**: pelo menos 60 % da caixa da palavra
fora da união do rosto no trecho (`_fracao_visivel_atras`; medido em
12/10: a 45 % sobrava "U…E" de URGENTE). Se não couber nem atrás (outra
camada no trecho) ou a cabeça cobrir demais, a palavra vai para a faixa de
cima como as outras. Qualquer outra camada pedindo atrás é recusada com
motivo e segue a ordem do layout; `ajustar_camada` idem; o `fundo` deixou de
existir como valor. O cartão `print` conta 0,42 de altura e o `lateral` passa
pelo layout (antes era forçado e caía no rosto); na faixa de cima o elemento
encolhe até 80 % para caber.

**Aceitação visual**: `camadas.relatorio_quadro` confere cada camada contra
a união do rosto no trecho dela (não só o quadro), levada para o quadro de
saída na tela dividida (`rosto_na_tela`); `conferir_quadro` **reprova**
(erro com o caminho da imagem) qualquer informação que cruze o rosto —
título de uma palavra atrás e legenda são exceções. Sem aprovação o agente
não dá o trecho como pronto (prompt).

**Cache da fila** (`app._sincronizar_motion_do_disco`): um acerto de cache
termina em milissegundos e a fila grava `ok` no disco, mas o contexto do
chat guardava o projeto em memória com `fila`; a inserção seguinte
reescrevia o disco e o motion nunca ficava pronto (visto nas folhas de
11/10). Três peças: o `aplicar` do contexto puxa do disco os campos da fila
(`MOTION_DO_SERVIDOR`) quando lá o render já terminou para a mesma tarefa;
leitura + gravação ficam sob `_TRAVA_MOTION` (um `RLock`: a rota de re-render já a segura e chama o contexto; a mesma da fila — sem isso a
fila escrevia entre as duas e o `ok` se perdia de novo, medido em 12/10 com
`ajustar_camada` + inserção seguidas); e `projeto()` relê esses campos
quando algo em memória ainda está pendente (o agente lia `fila` para sempre
e achava que o render tinha travado). Teste: `test_acerto_de_cache_nao_e_
perdido_por_um_contexto_de_chat_com_estado_velho` (falha no código antigo).

### Empacotador e os `.pth` (2026-10-12)

`empacotar.py` cortava todo `.pth` de `site-packages` (um `.pth` órfão de
pacote removido imprime erro em toda execução). Mas o `pywin32.pth` é parte
do pywin32 — é ele que põe `win32/`, `win32/lib/` e `pythonwin/` no
`sys.path` — e o `mcp` do Claude Agent SDK importa `pywintypes` ao carregar:
sem o `.pth`, o backend não subia **dentro do pacote** (a esteira v1.2.0
parou em "Montar o pacote"; o `conferir.py` de dentro do pacote pegou). Regra
nova: sai só o `.pth` de pacote cortado (`distutils-precedence.pth` do
setuptools e os de `SEM_USO`); o resto fica. Teste em `test_instalacao.py`.
Lição: o dev tem o `.pth`, o pacote não — toda dependência nova precisa ser
provada pelo `empacotar.py --completo --sem-build --licenca-exemplo` local
(3 min), que roda a conferência dentro do pacote.

## Qualidade e agente conversacional (2026-10-12, Partes 1 e 2)

### O preview travava: o relógio buscava para trás

`Preview.jsx` guardava `tempoAtual` em estado React e, a cada render,
mandava o `<video>` para lá quando a diferença passava de 0,25 s. Tocando com
cenário ligado (canvas + recorte por quadro), o estado chega atrasado e o
vídeo era mandado DE VOLTA ao tempo velho a cada render: medido, 11 saltos
para trás em 6 s. `frontend/src/relogio.js` anota os últimos tempos que o
próprio vídeo reportou; um `tempoAtual` que está nessa lista veio do vídeo e
nunca vira busca. Depois: 3 buscas em 6 s, as 2 dos cortes reais.

`Palco.jsx` ganhou três proteções: `fundoPalco` memorizado (um objeto novo
por render reiniciava o laço de desenho), `try/catch` em volta do compositor
(uma exceção deixava o canvas parado no fundo, sem a pessoa, e o laço
estourando por quadro), e `segmentacao.decidirRecorte`: a GPU que "carrega"
mas devolve máscara vazia nos primeiros 30 quadros cai para CPU; vazia
também na CPU, o canvas limpa, o `<video>` cru volta e a frase explica. O
zoom (global, por trecho e alternado) agora é aplicado no canvas também, com
a mesma conta do `zoompan` (pessoa e máscara juntas), senão o preview com
cenário não batia com o MP4.

### Cortes invisíveis (`motor/emendas.py` ↔ `frontend/src/emendas.js`)

Casos compartilhados em `casos/emendas.json` (gerados por
`python motor/emendas.py`). Três regras, em tempo da fonte: (1) nunca dentro
de uma palavra, com folga depois da última mantida e antes da próxima; (2)
respiro dentro da frase fica: só pausa maior que o limiar da classe sai
(`fim_frase` depois de ponto, `pausa_frase`, maior, no meio); (3) remoção
com fala dentro é deliberada e só tem as bordas ajustadas. Um pedaço mudo
menor que 0,5 s entre duas remoções some. A remoção só ENCOLHE, nunca
cresce. `INTENSIDADES`: leve (1,2 s / 0,25 / 1,5), normal (0,8 / 0,15 / 1,0,
padrão), agressiva (0,45 / 0,08 / 0,5); `auto.corte_intensidade`.

Quem passa por ela: a rota `/auto` (depois da transcrição, só os cortes que a
rodada criou), `cortar_silencios` (com `intensidade`), o plano da edição
automática (`ia_edicao._emendas_limpas`) e o `manter_trechos` do navegador
(`PainelChat.executarLocal`, com as palavras que o App passa). Zoom
alternado: `auto.zoom_alternado` (padrão ligado, 1,07) soma `(k-1)` nos
blocos ímpares em tempo de saída (`motor.blocos_alternados` ↔
`zoom.blocosAlternados`), seco, com `gte/lt` para o quadro da emenda
pertencer a um bloco só. O seletor de intensidade e o zoom alternado estão
nos painéis Áudio e Edição automática.

### Configuração em menos de 1 s

`remotion.estado()` somava a pasta do Remotion (12 mil arquivos, 1,6 s) a
cada `/api/config`. `tamanho_mb_em_cache()` mede numa thread, guarda por 10
min e `invalidar_tamanho()` corre depois de instalar/podar; o startup aquece.
Medido: 1,8–2,4 s → 25 ms.

### A janela preta "claude"

O SDK abre a CLI com `anyio.open_process` sem `creationflags`; sob
`pythonw.exe` cada filho ganha um console. `backend/agente/sem_janela.py`
embrulha `anyio.open_process` com `CREATE_NO_WINDOW` no import de `sessao`.
O teste spawna um Python de verdade e pergunta `GetConsoleWindow()`.

### Exportação com tela dividida não terminava

`dividir.py` gerava a faixa de cima com `color=` sem duração: fonte infinita,
vídeo de saída infinito, `-shortest` inoperante (37 min para 35 s em
12/10/2026). Agora `color=…:d=<duração+1>` e o overlay da faixa leva
`shortest=1`. Regra: toda fonte sintética do filtergraph tem de ter duração
ou o overlay que a consome tem de ter `shortest=1`.

### Card não é cenário

`cenarios.nao_serve_de_cenario` consulta o manifesto: manchete, card, print
e motion são recusados em `trocar_cenario` com a ferramenta certa na frase.

### Agente conversacional

- Conversa sem editar: o prompt (`_agente/PROMPT.md`, `prompt.SISTEMA_CHAT`)
  separa pergunta de pedido, pergunta só quando ambíguo de verdade, e diz que
  tudo em qualquer camada é `ajustar_camada` (o @ inclusive).
- `mostrar_resultados` (`agente/pesquisa.py`): o agente pesquisa com
  `WebSearch` e manda os itens; o backend valida (título + url http/https),
  numera, baixa a capa (`og:image`, mesmas travas de `baixar.py`) para
  `<projeto>/agente/miniaturas/` e emite `resultados`; a tela mostra cards
  com botão "usar" ("Usa a N"). Sem capa não é erro.
- `print_manchete` (`agente/print_pagina.py` + `_agente/print_pagina.mjs`):
  chrome-headless-shell do Remotion via CDP pelo WebSocket nativo do Node
  24; esconde cookies/paywall/anúncios, recorta o bloco do `h1` (+
  subtítulo) e grava `midia/print_<hash>.png` com manifesto (tipo print).
  Depois `cartao_manchete`/`adicionar_motion` com `variante: print` e
  `imagem`. Só http/https, nunca rede interna, tempo limite, PNG conferido.
- Quadro depois de cada mudança visual (`agente/miniaturas.py`): numa
  thread, espera o motion da camada, compõe `app.quadro_composto` no meio
  da camada mexida, grava `<projeto>/agente/quadros/` e emite `quadro`.
  Rotas `/api/projetos/{pid}/agente/{miniatura,quadro}/{nome}` só servem
  nomes simples.
- Imagem arrastada/colada no chat: `POST /midia?alvo=agente` grava em
  midia/ + manifesto sem mexer no projeto; vai como `anexos` no pedido e o
  prompt a nomeia.
- Histórico guarda `resultados` e `quadro`; a sessão do SDK é retomada ao
  reabrir o projeto, então "por que você colocou aí?" tem resposta.

### Teste de uso real

`frontend/e2e-real/uso-real.spec.js` (config `playwright.real.config.js`)
roda contra o app de verdade (base `_tmp/base_qualidade`, API real): importa,
Fazer tudo, toca o preview inteiro medindo buscas e quadros escuros, as 7
conversas, reabre o projeto, 3 modelos, Configuração (< 1 s), entra/sai do
Editar com IA, exporta e baixa o MP4. Prints e log em
`_relatorios/uso-real-<data>/`. `testes/relatorio_cortes.py` lista cada
emenda com as palavras em volta e monta a folha antes/depois.

## Redesenho do editor (2026-10-12, Parte 3)

Tela estática aprovada pela cliente antes de implementar
(`_relatorios/redesenho-2026-10-12/proposta.html`).

- **Tokens** em `frontend/src/tokens.css` (cor, raio, espaço, tamanho de
  letra); `tailwind.config.js` mapeia `zinc`/`emerald` para a paleta, então
  o código existente já usa os tokens. Uma cor de destaque (`--acento`),
  nada abaixo de 11 px (varredura: `text-[9px]`/`text-[10px]` viraram
  `text-[11px]`), raios 6/10/14, espaços 4/8/12/16/24.
- **Barra de cima** (`App.Cabecalho`): logo, nome do projeto editável
  (`PATCH /api/projetos/{pid}/nome`), estado de salvamento, desfazer/refazer,
  Editar com IA (abre a gaveta), um único Exportar, engrenagem. A barra de
  etapas (`BarraEtapas`, com "Fazer tudo") mora na biblioteca Mídia.
- **Trilho da esquerda** (`componentes/Trilho.jsx`, `BIBLIOTECAS`): Mídia,
  Motion, Cards, Texto, Legendas, Áudio, Fundo, Modelos; embaixo IA e
  Projetos. A biblioteca aberta é um painel de 300 px; Esc fecha. Motion,
  Cards e Texto vêm de `BibliotecaMotion.jsx` (catálogo de
  `/api/motion/tipos`): clique coloca no instante atual, arrastar
  (`application/x-vox-item`) solta no preview (instante atual) ou na
  timeline (instante do ponto). Tudo entra por
  `POST /api/projetos/{pid}/ferramenta/adicionar_motion`, a MESMA
  `ferramentas.executar` do chat e do agente (layout inteligente, validação
  e desfazer iguais).
- **Propriedades** (`PainelPropriedades.jsx`, coluna da direita): largura,
  grade de 9 posições + X/Y, rotação, opacidade, profundidade, cor/fundo/
  destaque/fonte/estilo quando a camada tem (`camadaSel.cores`), início/fim,
  entrada/saída, travar, duplicar, apagar. Sem seleção: formato de saída e
  atalhos.
- **Gaveta da IA** (`GavetaIA.jsx`): 420 px à direita do vídeo, abas Editar
  com IA e Rápido; o preview continua visível. "Pesquisar notícia" na
  biblioteca Cards abre a gaveta com o pedido pré-escrito.
- **Timeline**: miniaturas do vídeo no clipe (`GET /api/projetos/{pid}/tira`,
  um JPEG por segundo em tile, gerado ao fim do proxy e sob demanda), onda do
  áudio (`/onda`, picos de 50 ms do mesmo envelope dos silêncios), botões por
  trilha (`projeto.trilhas`: V1 travada, A1 muda, EL oculta/travada, CC
  oculta; valem no preview E na exportação), dicas com atalho (S, Delete, R,
  I, O, +/−), "+" entre segmentos abre a biblioteca Motion no instante da
  emenda.
- **Início** (`TelaInicio.jsx`): cards com miniatura, duração, data, modelo,
  exportado; zona de novo projeto; estados carregando/vazio/erro
  (`ui.Estado`, usado também nas bibliotecas).
- **Esc** fecha, nesta ordem: modal, seleção, gaveta, biblioteca. Toda tela
  tem voltar/fechar.
- **Atualização automática**: `atualizacao.ultima()` usa `releases/latest`
  (que a API do GitHub já restringe a releases publicados, sem pre-release e
  sem rascunho) e ainda confere `prerelease`/`draft` explicitamente.

## Editar com IA: agente independente na pasta do projeto (2026-10-12)

O agente deixou de usar as ferramentas do app (servidor MCP, modelos
prontos, layout automático, tela dividida). Ele edita como um editor no
computador, sozinho, em `<projeto>/_agente/trabalho/`:

```
entrada/      video.<ext> (link físico), transcricao.json, projeto.json
assets/       imagens, prints, motions + fontes.json (URL, veículo, data, licença)
scripts/      edicao.json, notas.md, scripts .py do agente
previas/      quadros, folhas de quadros, prévias em 540 px
versoes/vN/   final.mp4, sem_legenda.mp4, legenda.ass/.srt, palavras.json, edicao.json, capa.jpg
eventos.jsonl o passo a passo que a tela lê ao vivo
.claude/skills  cópia das skills (só leitura), refeita a cada rodada
```

- **Kit `vox`** (`_agente/kit/vox.py`, `vox.cmd`): transcrição, silêncios,
  cortes entre palavras (`motor/emendas`), quadros, rosto, estilos, guias de
  estilo (`_agente/estilos/*.md`, gerados de `presets/modelos` por
  `gerar_estilos.py`), motion do Remotion do usuário, cenários, download e
  print seguros, cards de resultados, `montar` (mesmo renderizador da
  exportação: `grafo` + `motor.filtro_audio`, legenda queimada por último),
  `voltar` (versão nova igual a uma anterior, sem render) e `qc`.
- **Reaproveitamento**: o `montar` grava a chave da imagem (`_chave.txt`);
  versão nova que só muda a legenda liga o `sem_legenda.mp4` da anterior e
  só queima o ASS. Medido: render completo 186 s → só legenda 24 s (35 s de
  vídeo, i5-3470, preset veryfast).
- **Sessão** (`backend/agente/sessao.py`): Claude Agent SDK com a chave do
  cliente, `cwd` na pasta, PowerShell + Read/Write/Edit/Glob/Grep +
  WebSearch/WebFetch + Skill + ajudante `pesquisador`; sem Bash (com Git Bash
  instalado viriam curl/rm do MSYS). Ambiente MÍNIMO trocado no
  `sem_janela` por ContextVar (o SDK herda o `os.environ` inteiro): PATH só
  com kit, Python embutido, FFmpeg e o PowerShell; TEMP dentro da pasta;
  casa falsa na base. Vigia: lê `eventos.jsonl` → SSE, teto de tempo
  (20 min + 6× a duração, máx. 2 h) e de disco (6 GB). Parar e fim da rodada
  rodam `taskkill /T /F` em cada processo aberto (árvore inteira).
- **Cerca** (`backend/agente/guarda.py`): hook PreToolUse. Caminho fora da
  pasta negado (arquivo, padrão de busca, texto de comando, conteúdo de
  script gravado e de script executado); `.claude/` só leitura; programas
  proibidos por nome (instalar, registro, desligar, credenciais, outro
  shell, abrir programa, mexer em processo, rede direta); URL em comando só
  no `vox`; WebFetch só http/https sem endereço interno; ferramenta fora da
  lista negada; erro na análise = negar. A análise é de texto: contra
  ofuscação deliberada valem o ambiente mínimo, o PATH e o Parar.
- **Tela**: a gaveta tem só o "Editar com IA" (o chat Rápido saiu, com
  `chat.py`, `mcp_vox.py` e `miniaturas.py`). Quadros, prévias e versões
  entram no chat; com uma versão escolhida o centro toca o `final.mp4`
  (`/agente/arquivo/...`, com Range) e a timeline desenha trechos, emendas,
  camadas e legenda do `edicao.json` (`VersaoIA.jsx`). "Ajustar à mão" cria
  um projeto novo: `sem_legenda.mp4` como fonte, `palavras.json` como
  transcrição, legenda com estilo e ajustes da versão, sem cortar,
  normalizar nem dar zoom de novo.

### O que a aceitação de 12/10/2026 mudou

- **A rodada não depende da tela.** Um distribuidor por rodada grava o
  histórico e repassa os eventos a quantos ouvintes houver; fechar a gaveta,
  recarregar ou cair a conexão só tira o ouvinte. Ao reabrir, a tela chama
  `GET /agente/ao-vivo` e recebe o que já aconteceu e o resto ao vivo.
- **Parar mata tudo.** Cada processo aberto pelo agente entra num Job Object
  com "matar ao fechar"; o fim da rodada e o Parar encerram o Job (pega até o
  neto órfão, que o `taskkill /T` não acha) e ainda rodam o `taskkill /T`.
- **Nada em segundo plano.** A cerca recusa `run_in_background` e o comando
  pode durar até 1 h (`BASH_MAX_TIMEOUT_MS`): o render com recorte da pessoa
  leva ~5–15 min e, em segundo plano, sobrevivia ao fim da rodada.
- **Custo por rodada.** O SDK devolve o custo acumulado da conversa
  retomada; a sessão guarda o acumulado e mostra/registra só a diferença. O
  teto do SDK já é por rodada.
- **Retomada com aviso pendente** gera um resultado de 0 turnos antes do
  pedido; a sessão lê de novo (até 2 min). Erro da API dentro da resposta e
  rodada sem turnos viram aviso na tela.
- **Corte grande** (menos de 25 % do vídeo) só com `corte_grande` explicando
  o motivo (ex.: escolher 1 de 9 gravações).
- **Inicialização da CLI**: `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT` = 300 s (com a
  CPU ocupada por transcrição, passou de 60 s).
