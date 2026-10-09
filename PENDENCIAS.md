# Pendências

O que foi encontrado, medido e **não** implementado. Cada item traz o que já
se sabe, para quem pegar não precisar redescobrir.

Última atualização: 08/10/2026, 20h.

---

## Áudio

### Projetos já transcritos continuam com a legenda 182 ms adiantada

**Medido:** a trilha de áudio do `.mov` de celular começa em `start_time =
0,181678 s`, enquanto o vídeo começa em 0. O `transcribe_local` extraía com
`-map 0:a` puro, então o instante 0 do WAV era o instante 0,18 do vídeo e
**toda a transcrição herdava o deslocamento**. Correlação cruzada em três
pontos deu `-181,7 ms` com confiança 1,00.

**Corrigido** para transcrições novas (`adelay` na extração). **Não corrigido**
para projetos já transcritos: os tempos em `captions/transcript.json` seguem
na linha do tempo antiga.

Opções, em ordem de preferência:

1. Migração única: somar `audio_inicio` a todos os `start`/`end` do
   `transcript.json` e marcar o arquivo com `versao: 2`, para não somar duas
   vezes. Precisa do `audio_inicio`, que o export já descobre e grava.
2. Retranscrever (perde correções manuais de texto).
3. Deixar como está e avisar na interface.

Os 7 projetos em disco estão nesse estado. O backup de 08/10 está em
`_backup/projetos-20261008-150402/`.

### Áudio fica 30 ms atrás no render final (dentro da tolerância)

**Medido no render de validação:** +29,9 ms nos três trechos, constante
(0,90 quadro a 30 fps). O critério era menos de 1 quadro, então passa — mas
não é zero.

A cadeia isolada (corte por amostra + `adelay`) dá **−0,0 ms**. Os 30 ms
aparecem só com `loudnorm` e `alimiter` na cadeia: os dois têm lookahead e
atrasam a trilha. É latência de filtro, não erro de corte.

Para zerar: medir a latência de cada um (`ffprobe` no antes/depois de um
impulso) e compensar com `adelay` negativo — ou seja, descontando do atraso
da origem. Vale medir antes de mexer: o número pode mudar conforme os
parâmetros do loudnorm.

### Fade de 10 ms não tem teste de ouvido nem de forma de onda

O envelope é conferido pela expressão (ganho 0 na emenda, 1 longe, 0,5 na
metade). Ninguém mediu a forma de onda do MP4 para confirmar que o estalo
sumiu de fato. Um teste honesto: extrair ±50 ms em volta de cada emenda e
medir a descontinuidade de amostra para amostra, antes e depois.

---

## Formato e composição

### `livre` não tem controle de posição

Os três modos existem (`contain`, `cover`, `livre`) e o `livre` respeita a
escala, mas não há como arrastar a mídia na tela — só os sliders de posição do
fundo. Faltam alças de transformação no preview, que é parte do P1.

### Projetos antigos ficam em `cover` para sempre

`modo_de()` devolve `cover` para item sem o campo, de propósito: abrir um
projeto antigo não pode reposicionar nada. Mas não há nada na interface
dizendo "este item está em cover porque é antigo". Quem quiser `contain`
precisa clicar.

---

## Timeline

### `ripple` e `definirInicio/Fim` ainda não passam pelo mapa de tempo

`cortes.js` tem `dividir`, `excluir`, `ripple`, `definirInicio` e
`definirFim`. As duas primeiras foram exercitadas pelo chat; as outras três
não têm teste e não foram revistas depois do mapa de tempo. Podem produzir
cortes fora da grade de quadros — o `gravar()` alinha na hora de salvar, mas
a interface mostra o valor cru até o salvamento voltar.

### Sem miniatura de vídeo nem forma de onda

As trilhas V1 e A1 são retângulos lisos. Gerar no backend em segundo plano e
cachear, como o P1 previa.

---

## Instalação e entrega

### ~~O download do FFmpeg nunca foi exercitado~~ — FECHADO em 08/10

Rodado de verdade em 08/10/2026, numa pasta isolada, com a etapa 3 copiada
do `INSTALAR.bat` sem alterar uma linha: baixou os 220.298.274 bytes,
extraiu 568 MB e copiou `ffmpeg.exe` e `ffprobe.exe` para `_ffmpeg\bin\`.
Os dois binários executam (`ffmpeg version 8.0-full_build`). Saída 0 em 9 s.

**Achado no caminho:** o `tar` do Windows **sempre** recusa esse zip —
`tar: This does not look like a tar archive`. Não é o bug da letra de
unidade (o caminho já é relativo): o bsdtar desta versão não reconhece o
formato. Quem atende é sempre o PowerShell. A mensagem foi trocada de
"(tar falhou, tentando pelo PowerShell...)" para "usando o descompactador do
Windows...", porque para o cliente aquilo é o caminho normal e não um erro.

### Windows Sandbox não existe aqui

Windows 10 **Home**; o recurso é do Pro/Enterprise. Decidido usar VirtualBox
com imagem de avaliação como máquina de teste fixa antes de cada versão —
**ainda não montada**, e o passo a passo ainda não foi escrito.

### Segredo da licença — mecanismo pronto em 08/10, falta você definir o valor

O segredo **tem de viajar dentro do pacote**: a conferência é HMAC, então a
instalação do cliente precisa do mesmo valor que o gerador de chaves. Definir
só a variável de ambiente nesta máquina produziria chaves que não validam na
máquina do cliente — era essa a armadilha.

Agora: o repositório guarda o valor de exemplo, e o `empacotar.py` injeta o
real a partir de `VOX_SEGREDO_LICENCA` na hora de montar o ZIP. Sem a
variável definida **o empacotamento para**, e a conferência final recusa um
pacote que ainda contenha o valor de exemplo. `emitir()` também se recusa a
assinar com ele.

**Falta:** você definir `VOX_SEGREDO_LICENCA` (o empacotador imprime o
comando). Guarde o valor: trocar depois invalida toda chave já vendida.

O alcance continua limitado por natureza: o código vai legível no pacote,
então quem comprar pode ler o segredo. O que a troca resolve é alguém emitir
chave **sem nunca ter comprado**, usando o valor publicado no código.

### Sem assinatura de código

O Windows mostra SmartScreen em `.bat` e `.exe` baixados. O PDF explica ao
cliente o que clicar. Resolver de verdade custa um certificado.

### IExpress não dispara o comando

Tentativa de gerar um `.exe` único com o `iexpress.exe` do Windows: ele
empacota os arquivos certos (conferido extraindo com `/T:`), mas nunca executa
o `AppLaunched`. Um teste mínimo (`cmd /c copy`) funciona; chamar um `.bat`
não. Abandonado em favor do instalador `.bat`. Se voltar ao assunto, o caminho
provável é um instalador de verdade (Inno Setup, NSIS) e não o IExpress.

---

## Chat com IA

### ~~Nunca falou com o modelo~~ — PARCIALMENTE FECHADO em 08/10

`/api/config` reporta `chamadas: 3`, 2.253 tokens de entrada e 786 de saída:
o chat conversou com o modelo de verdade. O caminho ida-e-volta existe.

Continua aberto: a **sequência de sete pedidos** combinada não foi rodada, e
não há registro do que aquelas 3 chamadas pediram nem se o resultado foi o
esperado. Três chamadas provam que o cano não está entupido, não que a água
sai limpa.

### Três ferramentas pedidas não existem

Deliberadamente fora do catálogo, para a IA não fingir que executou:
iluminação (exige GPU NVIDIA), música de fundo e kit da marca.

Ordem combinada para implementar: kit da marca → música → iluminação (só com
aviso de GPU).

**Feitas em 09/10/2026, as duas primeiras da fila:**

* **zoom por trecho** — `zoom_em_trecho` grava `auto.zoom_trechos`, e
  `motor.expressao_zoom` vira uma expressão de `zoompan` por faixa de tempo,
  usada pelos dois pipelines (simples e composição). Os tempos entram em tempo
  da FONTE e passam por `tempo.fonte_para_saida`, senão a ênfase cairia no
  lugar errado em qualquer projeto com corte.
* **destaque manual de palavra** — `destacar_palavra` grava `destaque: true`
  na palavra do `transcript.json`, e `caption_styles.reforco_destaque` honra
  essa marca ao lado da lista automática, com peso maior (12 contra 4). O
  gêmeo em JS (`legenda.js`) tem um teste que lê os pesos do próprio Python,
  para preview e render não divergirem.

Falta nos dois: o **preview do navegador não mostra zoom** — nem o global, que
já era assim antes, nem o por trecho. A ênfase na legenda, essa sim, aparece
no preview.

---

## Motion graphics

Aprovado o caminho: base 3D pré-renderizada no Blender (Cycles, via `bpy`),
entregue como **WebM/VP9 com alfa**; texto, data e números entram por cima
pela composição que já existe, sincronizados ao tempo do WebM. Remotion ficou
de fora por licença (a gratuita só cobre empresas com até três funcionários, e
proíbe derivado para venda).

**Medido e registrado:** o decodificador nativo de VP9 do FFmpeg **descarta o
alfa**. É obrigatório `-c:v libvpx-vp9` na ENTRADA. Sem isso o elemento vira
caixa opaca. ProRes 4444 também preserva, mas o arquivo fica 94× maior.

Primeira entrega combinada: só o calendário 3D, 1080×1080, entrada de 2 s,
loop parado e saída, com a data entrando por composição — e prova de que
preview e export saem iguais.

---

## Testes

### Nenhum teste de ponta a ponta de exportação

Os 161 testes em Python e 121 em JavaScript cobrem funções puras, rotas e
paridade entre os gêmeos. A exportação é validada **à mão**, com medição de
quadros e correlação de áudio. Um render de 3 s gerado por `ffmpeg -f lavfi
testsrc`, comparado quadro a quadro por SSIM, fecharia isso sem depender de um
vídeo de cliente.

### Caminho do 503 só foi lido, não executado em instalação real

O teste usa monkeypatch e cobre o mapeamento. Renomear a pasta do `rlPyCairo`
numa instalação de verdade confirmaria o resto, mas quebra a instalação
durante o teste.

---

## Máquina de desenvolvimento

### O disco C: está cheio, e isso quebra renders

Medido em 08/10/2026: **0,1 GB livres no C:**, com o arquivo de paginação
preso lá (8.459 MB alocados). A memória virtual livre ficou em 2.708 MB de
24.737, e o Windows não consegue crescer o paginador num disco cheio.

Explica, com a mesma causa: o `MemoryError` e o `RUNTIME_EXCEPTION` do ONNX
na geração do matte, e o `OpenImageDenoise error: out of memory` no Blender
com 3,4 GB de RAM livre.

O contorno foi mover tudo para o D: (206 GB livres), inclusive `TEMP`/`TMP`.
A correção de verdade é liberar o C: ou pôr um arquivo de paginação no D: —
mudança de configuração do sistema, que cabe a você fazer.

Os maiores ocupantes do C: são `AppData` (41,7 GB) e `Configurações Locais`
(36,1 GB).

### O repositório não tem nenhum commit

`git status` acusa 214 arquivos sem rastreamento e a branch `master` sem
nenhum commit. Não existe histórico: qualquer alteração é irreversível, e não
há como comparar versões nem voltar atrás. Antes de continuar mexendo num app
que vai para cliente, vale um primeiro commit.

Os backups de hoje estão em `_backup/app-20261008-195111/`.

### Sem OpenGL nem Vulkan utilizáveis

`No OpenGL vendor detected` em modo sem janela, e Vulkan 1.2 não inicializa.
Por isso o Eevee do Blender não roda aqui (estoura em
`EXCEPTION_ACCESS_VIOLATION`) e o motion graphics usa Cycles em CPU.

No navegador o WebGL **existe** (ANGLE/D3D11 sobre a Intel HD), mas o
delegado de GPU do MediaPipe falhou no Chrome do usuário e funcionou no
navegador embutido — provavelmente aceleração por hardware desligada naquele
Chrome.

Corrigido em 08/10: `segmentacao.js` tenta GPU e, falhando, cai para o
delegado de CPU, que faz o mesmo recorte mais devagar. Medido num teste
isolado: GPU forçada a falhar, CPU carregou em 337 ms. A interface avisa que
está no modo lento, e o erro que sobra virou uma frase em vez de 600
caracteres de pilha do MediaPipe.

**Não medido:** quantos quadros por segundo o recorte em CPU sustenta no
preview de verdade. 337 ms é o tempo de CARREGAR o modelo, não de segmentar
quadro a quadro. Se ficar lento demais para ser útil, o caminho é reduzir a
resolução da segmentação antes de desistir do recurso.
