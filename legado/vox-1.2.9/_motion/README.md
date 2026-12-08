# _motion — elementos gráficos 3D

Base 3D pré-renderizada para os elementos do VOX Videos. Nada aqui é lido
pelo app em tempo de execução e **nada daqui entra no instalador do cliente**:
o que o app consome são os `.webm` e os `.json` em `saida/`.

Esta pasta não toca em `motor/`, `frontend/`, `requirements.txt` nem no
empacotamento.

```
_motion/
  blender/      Blender 4.5.14 LTS portátil — só nesta máquina, nunca no pacote
  cenas/        os scripts bpy que constroem e animam cada elemento
  saida/        os .webm com alfa e os .json de posição da face  <- entrega
  provas/       imagens e vídeos de conferência
  _tmp/         sequências PNG intermediárias e o zip do Blender  <- descartável
  pipeline.py   render -> PNG -> WebM, e a conferência de alfa
  provas.py     monta as três provas
```

## Como rodar

```bash
python pipeline.py medir                 # só o JSON da face, segundos
python pipeline.py render                # 258 quadros, ~3,3 h nesta máquina
python pipeline.py webm                  # PNG -> WebM VP9 com alfa
python pipeline.py conferir              # o alfa sobreviveu?
python provas.py tudo
```

## O que o app recebe

Por variante, três `.webm` e um `.json`:

| arquivo | quadros | duração | observação |
|---|---|---|---|
| `calendario-<cor>-entrada.webm` | 45 | 1,50 s | entra girando e assenta |
| `calendario-<cor>-parado.webm` | 60 | 2,00 s | **loop perfeito** |
| `calendario-<cor>-saida.webm` | 24 | 0,80 s | gira de perfil e some |

O `.json` traz, para cada clipe, a posição da face do texto **quadro a
quadro**, em pixels, com origem no canto superior esquerdo:

```json
{"q": 1, "cx": 540.0, "cy": 673.31, "larg": 682.0, "alt": 432.21,
 "rot": 0.0, "encara": 0.9999, "visivel": true, "cantos": [[...]]}
```

No clipe **parado** há também um bloco `movimento`, porque ali a face só
translada num seno exato — dá para escrever a posição como expressão de
tempo e dispensar a tabela:

```
cy(t) = cy_centro + coef_px * sin(2*PI*t / periodo_s)
```

`coef_px` **ja carrega o sinal** e e negativo: o Y da imagem cresce
para baixo, entao a peca sobe quando o seno sobe. Usar
`amplitude_px` (sempre positiva) faz o texto andar para o lado
contrario da peca, com o dobro do erro. O coeficiente e deduzido da
tabela por minimos quadrados e conferido contra ela: se a expressao
nao reproduzir os quadros dentro de 0,01 px, o JSON nao e gravado.

`visivel: false` significa que a face virou de costas para a câmera (o fim do
clipe de saída) e não se deve escrever nada ali.

## Decisões que não estão no código

**Texto não entra no render.** Nenhum número, nenhuma data. O render entrega
uma face plana e o JSON diz onde ela está; quem escreve é a composição do app.

**O estado parado não gira.** Só sobe e desce. Dois graus de giro já fariam um
número desenhado por cima descolar da face, porque o app desenha texto plano.
A vida do loop vem de uma luz que varre o brilho, que não move geometria.

**Materiais opacos nesta versão.** Vidro de verdade em Eevee precisa de
refração em espaço de tela, que ordena mal quando superfícies transparentes se
cruzam e sujaria o canal alfa — justamente o que o app precisa limpo. O ar de
peça polida vem de verniz, brilho nas arestas e um halo de Fresnel na cor do
tema. Refração real fica para uma passada futura em Cycles, onde ela é física.

**A silhueta sai do ícone 2D do app** (`_elementos/icones/calendar.svg`):
corpo quadrado, cabeçalho no terço superior, dois postes em ±0,444 da
meia-largura. As abas do SVG são traços verticais (`M8 2v3`), então são postes
e não anéis de espiral — um anel visto de frente fica de perfil, vira arame e
some em tamanho pequeno.

**Cycles e não Eevee, por falta de opção.** Esta máquina não tem OpenGL nem
Vulkan 1.2 (`No OpenGL vendor detected`); Eevee precisa de contexto de GPU
mesmo sem janela e estoura em `EXCEPTION_ACCESS_VIOLATION` antes do primeiro
quadro. Cycles em CPU não depende de GPU.

**Mundo em gradiente, não painéis emissivos.** Metal não tem cor própria:
mostra o que está em volta. Com o mundo preto o dourado sai cáqui. Três
painéis emissivos resolviam e **dobravam** o tempo de render, porque painel é
geometria que o amostrador visita; o gradiente do mundo é amostrado direto.
Sobrou um painel só, o de cima, que é quem desenha a faixa de brilho do
dourado.

## Armadilha do VP9 com alfa

O decodificador **nativo** de VP9 do FFmpeg descarta o canal alfa. Toda
leitura de `.webm` daqui precisa de `-c:v libvpx-vp9` **antes** do `-i`:

```bash
ffmpeg -c:v libvpx-vp9 -i calendario-dourado-parado.webm ...
```

Sem isso o elemento vira caixa opaca. Na codificação, `-auto-alt-ref 0` é
obrigatório: o libvpx monta quadros de referência sem o plano alfa e o canal
pisca.

## Custo de render nesta máquina

4 núcleos, sem GPU utilizável, Cycles em CPU, 1080×1080:

| amostras | s/quadro | 258 quadros |
|---|---|---|
| 8 | ~40 | 2,9 h |
| 16 | **46** | **3,3 h** |
| 32 | 104 | 7,5 h |

16 amostras com OpenImageDenoise: diferença média de 0,54/255 contra 32
amostras. O que decide não é o RGB e sim o **alfa da borda** — a 8 amostras
ele diverge até 88 níveis, a 16 cai para 48. Borda de alfa instável tremula
quando sobreposta, então 8 foi descartado apesar de parecer igual a olho.

O tempo melhora bastante com o navegador fechado: o Blender divide 4 núcleos
com o Chrome durante o render.
