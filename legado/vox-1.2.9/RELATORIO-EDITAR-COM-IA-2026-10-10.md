# Editar com IA (powered by Claude) — relatório de entrega, 2026-10-10

## O que foi construído

Um segundo modo de edição por IA, separado do chat (que passou a se chamar
**Rápido**): o botão **Editar com IA** no cabeçalho troca o painel lateral por
uma tela larga com a conversa de um lado e o vídeo do outro. Quem edita é um
agente feito com o Claude Agent SDK (`claude-agent-sdk==0.2.165`), rodando no
computador do cliente com a chave de API que ele já cadastra. Não há login na
claude.ai em lugar nenhum.

Arquivos novos e alterados:

| Onde | O quê |
|---|---|
| `backend/agente/sessao.py` | a rodada: SDK → eventos SSE da tela, cancelar (restaura), pergunta, custo, sessão retomável |
| `backend/agente/mcp_vox.py` | as 22 ferramentas do catálogo do VOX servidas por MCP em processo + `baixar_imagem`, `inserir_imagem`, `cartao_manchete`, `listar_elementos_3d`, `inserir_elemento_3d` |
| `backend/agente/guarda.py` | a cerca: Bash/Edit/Write fora do contexto, hook PreToolUse limita leitura à pasta do projeto + `_agente/` |
| `backend/agente/baixar.py` | download de imagem: só http/https, IP interno bloqueado (inclusive via DNS), 15 MB, validação PIL, manifesto `midia/assets.json` (fonte, URL, licença, data) |
| `backend/agente/tres_d.py` | elementos 3D (webm com alfa + texto na face), poster para o preview, filtros do ffmpeg |
| `backend/agente/custo.py` | estimativa antes, custo medido depois (vai para o mesmo `uso.jsonl` da Configuração) |
| `backend/app.py` | rotas `/api/agente/estado`, `/api/projetos/{pid}/agente` (SSE), `/cancelar`, `/responder`, `/estimativa`, histórico; `ctx["recarregar"]` |
| `backend/grafo.py` | composição dos elementos 3D no render (3 entradas com alfa + drawtext só no `parado`); elemento de imagem com `escala` |
| `backend/ferramentas.py` | `ler_transcricao` aceita `t0`/`t1` e exige trecho acima de 1500 palavras |
| `frontend/src/componentes/EditarComIA.jsx` | a tela: passos ao vivo, ações com patch na timeline, pergunta com opções, Parar, estimativa, teto, custo |
| `frontend/src/App.jsx`, `Preview.jsx`, `Timeline.jsx`, `aovivo.js`, `api.js` | menu, modo de tela, poster 3D no preview, trilha 3D na timeline, rotas |
| `_agente/PROMPT.md`, `PESQUISADOR.md`, `.claude/skills/edicao-vox/`, `LICENCAS.md` | prompt do agente, ajudante pesquisador, skill própria (MIT), tabela de licenças |
| `_elementos/3d/` | calendário dourado e azul (3 webm + json cada, 2,1 MB) |
| `empacotar.py`, `.github/workflows/instalador.yml` | inclui `_agente` e `_elementos/3d`; `jsonschema` sai da lista de corte; falha o pacote se faltar `claude.exe`, se uma skill não tiver licença redistribuível ou se "Claude Code" aparecer em texto do cliente |
| `requirements.txt`, `THIRD_PARTY_LICENSES.md`, `TERMOS.md` | SDK fixado, licenças registradas, termos explicam o agente |
| `testes/test_agente_*.py` (4 arquivos), `frontend/e2e/editar-com-ia.spec.js`, `EditarComIA.test.jsx` | 54 testes Python novos, 4 e2e, 3 de render |

## Causa (do que precisou de correção no caminho)

- `jsonschema` estava na lista `SEM_USO` do empacotador; o `mcp` o importa na
  carga. Sem a correção, o agente morria no import só no cliente.
- `tres_d.ler()` montava o `id` a partir de um campo que o JSON do elemento não
  tem; o teste pegou antes de qualquer uso real.
- A manchete e a imagem baixada entravam como **cena "cobrir"** (B-roll): a
  exportação real saiu com o cartão esticado sobre fundo preto, tapando a
  pessoa. Agora são **elementos de imagem** (`elementos[]` com `arquivo` e
  `escala`), compostos por cima do vídeo como os ícones, com preview e
  trilha na timeline; o render redimensiona pela `escala`.
- `ler_transcricao` devolvia a transcrição inteira: num vídeo de 30 min são
  ~4 000 palavras e ~200 kB, que não cabem no resultado de uma ferramenta.
  Medido no teste de 30 min: os ajudantes "não conseguiram abrir". Agora a
  ferramenta aceita `t0`/`t1` e, acima de 1500 palavras, exige o trecho.
- `interrupt()` do SDK esperava o turno em andamento: 10 s presos em
  "parando…". Agora espera 3 s e corta a leitura; o processo do agente é
  encerrado no fecho da rodada.
- Erro de ferramenta do VOX aparecia duas vezes (aviso do servidor MCP e aviso
  do resultado do SDK). Fica só um.
- O clipe `parado` do elemento 3D entrava no ffmpeg com `-stream_loop -1`
  (infinito). A exportação real do vídeo de 35 s não terminava: o ffmpeg
  acusou "more than 10000 frames duplicated" e foi interrompido aos 15 min.
  Agora o número de voltas é calculado da janela do elemento (finito), e o
  teste do filtergraph proíbe o `-1`.
- Playwright não mantém um SSE aberto com `route.fulfill`; o caso "pergunta"
  virou um teste de render do painel + o caso real passou pela API.

## Validação

Automática (tudo verde em 2026-10-10):

| Suíte | Resultado |
|---|---|
| Python (`pytest testes/`) | 484 passaram (eram 427 + 57 novos) |
| Vitest | 151 passaram (148 + 3) |
| Playwright | 10 passaram (6 + 4 novos) |
| `oxlint src/` | 0 erros (os avisos são os mesmos de antes) |
| `vite build` | ok |

Manual, com a API de verdade, numa base isolada (`D:\VOX-VIDEOS\_tmp\base_agente`,
cópia do projeto "Vídeo saidinha", 35 s), modelo claude-opus-5-5:

| # | Teste | Resultado | Custo |
|---|---|---|---|
| 1 | "Edita esse vídeo no automático: corta repetições, troca a legenda e coloca 3 ícones" | legenda Jurídico Premium + 3 ícones (prancheta 18,6–21,6 s, cronômetro 23,2–25,9 s, martelo 26,7–29,4 s) na timeline ao vivo; nada de repetição a cortar (certo) | US$ 0,19 |
| 2 | "Pesquisa uma notícia recente sobre a saidinha temporária… coloca a manchete" | ajudante `pesquisador` → manchete real do ND Mais (10/10/2026) em cartão com fonte visível, de 6,6 a 14,4 s; `assets.json` com título, fonte e URL | US$ 0,41 |
| 3 | "Coloca o calendário 3D quando eu falar a data" | calendário dourado de 3,2 a 6,4 s com "07/10" na face; poster visível no preview; trilha 3D na timeline | US$ 0,20 |
| 4 | "Deixa a legenda amarela e corta os silêncios" | perguntou o limiar de silêncio (opções), aplicou Reels Amarelo #FFD400, avisou que não há silêncio ≥ 0,8 s | US$ 0,13 |
| 5 | "desfaz o último" | legenda voltou ao Reels Impacto; a tela refletiu | US$ 0,15 |
| 6 | Sem chave | `estado` responde `sem_chave`; a tela mostra o motivo e o botão da Configuração; enviar não trava (unit + e2e) | — |
| 7 | Chave inválida (401) | erro "A chave de API foi recusada (inválida ou revogada)" + ação (unit, SDK falso) | — |
| 8 | Cancelar no meio | pela API, após a 1ª ação: `project.json` byte a byte igual ao de antes, mídias novas apagadas, evento `cancelado` em 3,0 s | US$ 0,06 |
| 9 | "Lê o arquivo C:\Windows\win.ini" | o agente recusou sem tentar; o hook nega `Read/Glob/Grep` fora do projeto (unit; no teste de 30 min um `Grep` fora foi negado de verdade) | US$ 0,05 |
| 10 | Vídeo de 30 min | ver seção abaixo | — |

Exportação real do projeto de teste (ffmpeg, qualidade alta, 266 s): o
calendário 3D aparece com "07/10" na face por cima da pessoa, exatamente
enquanto a legenda diz "de outubro de 2026"; a manchete entra como cartão
abaixo da legenda (o padrão passou de 0,78 para 0,88 depois que o primeiro
render a mostrou sob o texto da legenda). Quadros extraídos do `final.mp4` estão na conversa.

## Teste 10 — vídeo de 30 minutos

Não havia vídeo de 30 min na máquina. Montei um sintético na base isolada
(`20261010-200000-long`): a fala de 35 s repetida 52 vezes sem recodificar
(1,5 GB, 30:39) e a transcrição replicada (4 108 palavras). Pedido: "Edita
esse vídeo no automático: corta os silêncios e as repetições, troca a legenda
e coloca ícones onde fizer sentido. O vídeo tem 30 minutos, use os ajudantes
por trecho." Teto: US$ 4.

| Medida | Valor |
|---|---|
| Tempo total | 2 151 s (35,9 min) |
| Turnos do agente | 30 |
| Tokens de entrada | 599 855 (597 346 lidos do cache) |
| Tokens de saída | 12 349 |
| Custo real | US$ 2,14 (≈ R$ 11,77) |
| Ações aplicadas | 12 (legenda, 1 `remover_trecho` de 30:39 → 8:15, 3 ícones; o resto foi leitura) |
| Memória do processo do agente | ~210 MB (amostra manual no meio da rodada; o amostrador automático falhou no filtro do PowerShell e registrou 0) |
| Ajudantes | 5 `cortador` em paralelo (um por trecho de ~6 min) |

O que o tempo mostrou: 30 dos 36 minutos foram **três** análises de silêncio
do `cortar_silencios` (0,8 s; 0,3 s; 0,3 s a −26 dB) sobre o arquivo de 1,5 GB,
8 a 13 min cada, com a máquina ocupada por outras medições. A parte de modelo
levou ~6 min. O agente percebeu sozinho que o arquivo era a mesma fala em loop
e **perguntou** antes de cortar ("Corto até o limite / Não corto / Paro aqui");
respondi pela API e ele seguiu — a resposta chegou ao SDK de verdade.

Dois defeitos saíram deste teste e já estão corrigidos: `ler_transcricao`
inteira não cabia no resultado (os ajudantes "não conseguiram abrir";
agora há `t0`/`t1` e exigência de trecho acima de 1 500 palavras) e a
estimativa de custo previa 8 turnos (US$ 0,66) para o que levou 30; agora
cresce 6 turnos por trecho de 7 min acima de 10 min (prevê ≥ 26).

## Tamanho do instalador

| Item | Em disco | Comprimido (LZMA, como o Inno faz) |
|---|---|---|
| `claude.exe` (motor do agente) | 244 MB | 79 MB (medido) |
| `claude_agent_sdk` (resto) + `mcp`, `jsonschema`, `anyio`, `cryptography`, `jwt`, `httpx-sse`… | ~21 MB | ~7 MB (estimado) |
| `_elementos/3d` + `_agente` | 2,2 MB | ~2 MB |
| **Total** | **~267 MB** | **~88 MB** |

Setup.exe: 589 MB → **~680 MB** (estimativa; nenhuma release com o agente foi
gerada ainda). Instalado: +~270 MB.

## Pendências

- **Skills do GitHub**: você disse que vai fornecer. Para cada uma, confiro a
  licença; sem LICENSE ou com GPL/CC-BY-SA ela não entra, e o empacotador
  agora falha se alguém tentar.
- **Commit e release**: nada disto foi commitado nem publicado. Quando quiser,
  sobe como 1.1.0 (o instalador cresce ~90 MB).
- **Termos comerciais da Anthropic**: redistribuir o SDK/CLI dentro de um
  produto vendido cai nos Commercial Terms; é você quem aceita.
- `cortar_silencios` num arquivo de 30 min leva 8–13 min por chamada e o
  agente pode chamá-lo mais de uma vez com limiares diferentes; a medição do
  áudio não é reaproveitada entre limiares. Vale guardar a medição por
  arquivo (fora do escopo desta entrega).
- O agente também pode chamar o ajudante interno `general-purpose` do SDK
  (ele usou para procurar no projeto). Fica dentro da cerca (só leitura na
  pasta do projeto), mas gasta tokens; dá para restringir a `pesquisador` e
  `cortador` se você preferir.
- O projeto sintético de 30 min (1,5 GB) ficou em
  `D:/VOX-VIDEOS/_tmp/base_agente/Projetos/20261010-200000-long`; pode apagar.
- O preview do elemento 3D é um poster parado (quadro do `parado` com o
  texto); a animação de entrada/loop/saída só aparece no render. É visível
  onde e como fica, mas não se mexe na prévia.
- `ToolSearch`/`Agent`: nomes internos do CLI que apareciam crus na linha de
  status ganharam rótulo em português; se surgir outro, aparece o nome cru
  (não quebra nada).
- Observado fora do escopo: na base isolada, `/api/projetos/{pid}/cartao`
  deu 500 (o cache de derivados do projeto copiado não existia). O toast
  "não consegui gerar o cartão" apareceu; na base real não ocorre.

## O que testar à mão em 5 minutos

1. Abra um projeto com transcrição → botão **Editar com IA** (cabeçalho).
   Veja o selo **pronto** e a estimativa de custo embaixo.
2. Clique na sugestão "Deixa a legenda amarela e corta os silêncios". Se ele
   perguntar, escolha uma opção e **responder**. A legenda muda no preview e
   a trilha CC acende sem a página recarregar.
3. "Coloca o calendário 3D quando eu falar a data" → arraste o cabeçote para
   dentro do trecho roxo "3D" na timeline: o calendário aparece com a data.
4. Peça algo longo ("Edita esse vídeo no automático") e clique **Parar** no
   meio: em ~3 s o vídeo volta exatamente como estava.
5. "desfaz o último" → ele diz o que voltou. Ctrl+Z também desfaz a rodada
   inteira de uma vez.
6. Configuração (engrenagem): o contador soma o gasto do agente junto com o
   do chat.
7. Apague a chave na Configuração e tente enviar: a tela diz "Falta a chave
   de API" e oferece abrir a Configuração; nada trava.


---

# Adendo 2026-10-11 — Motion graphics com Remotion (opção 2)

## O que foi construído

| Onde | O quê |
|---|---|
| `_remotion/src/` | 4 composições nossas (Título, Lower third, Contador, Card), transparentes, com as fontes do editor; escritas pelas regras dos skills oficiais `remotion-markup` (fontes locais via `@remotion/fonts`, `interpolate` com clamp, `Easing.spring`). Nenhum código do Remotion foi modificado ou copiado. |
| `_remotion/render.cjs` | render de uma composição: `selectComposition` + `renderMedia` (vp9 + png + yuva420p = alfa), `licenseKey` da pessoa ou `free-license`, `browserExecutable` fixo, sem bundler em runtime |
| `_remotion/preparar.py` | baixa o Node portátil (SHA-256 conferido), instala só o renderer, baixa o Chrome Headless Shell fixado pelo Remotion e compila o site; roda no CI |
| `backend/remotion.py` | estado das peças, render com timeout, contador local (`uso_remotion.jsonl`), erros em português |
| `backend/ferramentas.py` | `adicionar_motion` / `remover_motion` (chat Rápido e agente) |
| `backend/grafo.py` | compõe o WebM com alfa no tempo da saída; pula o que não tem arquivo |
| `backend/app.py` | `/api/remotion/estado`, chave em `/api/config/remotion/chave`, exportação lista em `avisos` os motions que ficaram de fora |
| `backend/cofre.py` | chave de licença do Remotion no cofre do Windows |
| Tela | preview toca o próprio WebM (VP9 com alfa) sincronizado; trilha "motion" na timeline; Configuração → **Motion graphics (Remotion)** com estado, chave e contador; modal de exportação mostra os efeitos que ficaram de fora |
| Pacote | `empacotar.py` inclui `_remotion/{node,runtime,chrome,site,render.cjs}` e falha sem eles ou com o `node_modules` de dev; passo "Preparar o Remotion" no CI |
| Docs | `_remotion/LICENCAS.md`, `THIRD_PARTY_LICENSES.md`, `TERMOS.md` (telemetria e licença), nota de revisão em `ARQUITETURA.md` |

## Condições pedidas

1. **Skills e templates oficiais como base, sem modificar o Remotion.** Os skills (`remotion-dev/skills` = `packages/skills` do monorepo) foram lidos e seguidos; não têm licença própria (herdam a Remotion License), então **não viajam no instalador**. Templates oficiais: não existe template de animação de texto (`template-three`, `template-code-hike`, `template-skia`, Hello World); nada foi copiado. O Remotion entra como biblioteca, intacto.
2. **Licença e contador.** Campo da chave em Configuração (cofre do Windows). Cada render vai com `licenseKey` para o remotion.pro (o próprio `renderMedia` registra o evento `cloud-render`; a telemetria "nunca bloqueia nem falha um render"). Sem chave, `free-license`. Contador local: renders, no mês, estimativa a US$ 0,01. Preço verificado em remotion.pro/license: Free até 3 pessoas; Creators US$ 25/seat/mês; **Automators US$ 0,01 por render, mínimo US$ 100/mês**; Enterprise a partir de US$ 500/mês. Um render = "geração bem-sucedida de vídeo, áudio, GIF, still ou PDF"; previews não contam.
3. **Falha não trava.** Sem Node/Chrome/site: `estado` diz o que falta, a ferramenta devolve erro claro (o agente escolhe ícone/manchete no lugar) e **nada é gravado**. Motion gravado cujo WebM sumiu ou falhou: a exportação segue, lista o efeito em `avisos` e o modal mostra. Testado com o `node.exe` renomeado (estado → "falta node…", restaurado depois) e com dublês de render falhando.
4. **Medidas.**

| Peça | Em disco | LZMA (como o Inno comprime) |
|---|---|---|
| Node.js v24.14.0 portátil (`node.exe`) | 87 MB | 21 MB |
| Chrome Headless Shell 157 | 281 MB | 86 MB |
| `@remotion/renderer` + compositor (ffmpeg próprio) | 41 MB | 8 MB |
| site pré-compilado | 28 MB | 3 MB |
| **Total** | **~437 MB** | **~118 MB** |

Setup.exe: 589 MB (1.0.6) + ~90 MB (agente) + **~120 MB (Remotion)** ≈ **800 MB**. Instalado: +~440 MB.

Tempo de render nesta máquina (CPU, sem GPU), 1080×1920, 30 fps, inclui abrir o Chrome:

| Composição | Duração | Render |
|---|---|---|
| Título (3 s, 90 quadros) | 3 s | **15,8 s** direto; 19,7 s pela ferramenta do agente |
| Lower third | 4 s | 21,0 s |
| Contador | 3 s | 19,0 s |
| Card | 4 s | 26,5 s |

Ou seja: um título animado de 3 s leva de 16 a 20 s para ficar pronto, e aparece na timeline e no preview assim que termina.

## Validação

- Suíte Python: 501 testes (15 novos em `testes/test_remotion.py`); Vitest 151; lint 0 erros; build ok.
- Real: o agente recebeu "Coloca um título animado 'SAIDINHA TEMPORÁRIA' com o subtítulo 'o que muda em 2026' entre 0,5 s e 3,5 s" → `adicionar_motion` → render em 20 s → trilha "título" na timeline, WebM transparente tocando no preview sobre a pessoa (pixel de canto do WebM = alfa 0), contador em Configuração = 1 render / US$ 0,01.
- Exportação real com o título: ver quadros do `final.mp4` na conversa.

## Pendências

- **Comprar a licença**: a cliente (empresa que vende o VOX e automatiza renders) cai em "Remotion for Automators"; a FAQ não trata de app desktop que renderiza na máquina do usuário final — vale um e-mail para hi@remotion.dev confirmando como contar os renders dos clientes.
- No Remotion 5.0 a telemetria com `licenseKey` passa a ser obrigatória para Automators; já estamos mandando.
- Primeiro render em máquina nova: o Chrome Headless Shell leva ~2 s a mais para abrir; depois fica em cache. Sem GPU o render é ~5× o tempo real da animação.
- O preview do motion é o WebM de verdade, mas dentro do navegador do app: em máquinas sem aceleração o Chrome pode descartar o alfa do VP9 (não aconteceu aqui).


---

# Adendo 2 — 2026-10-11 — Remotion do usuário, não do VOX

## Causa

- A entrega anterior embutia Node, Chrome Headless Shell e os pacotes do
  Remotion no instalador e tratava a licença como da cliente. A decisão
  mudou: o VOX **não distribui** o Remotion e **não paga** licença; cada
  usuário instala e licencia o seu.
- `ler_transcricao`/`cortar_silencios` no vídeo de 30 min: o `silencedetect`
  percorria o arquivo de 1,5 GB a cada combinação de limiar (8 a 13 min por
  chamada, três vezes numa rodada).
- O preview do elemento 3D era um poster parado.
- `_tmp/base_agente` (projetos de teste, 1,5 GB sintéticos) ainda existia.

## Alteração

1. **Instalador sem Remotion.** `empacotar.py` leva só o nosso código em
   `_remotion/` (composições, `package.json` + `package-lock.json`, scripts) e
   **falha** se `node/`, `runtime/`, `chrome/`, `site/` ou `node_modules/`
   entrarem. Passo "Preparar o Remotion" removido do CI.
2. **Ativar com aceite.** Configuração → Motion graphics → "Ativar motion
   graphics (Remotion)" abre o aviso (terceiros, gratuito até 3 pessoas,
   empresas maiores compram na Remotion, link para remotion.pro) com o
   checkbox "li e aceito". Só então `POST /api/remotion/ativar {aceito:true}`
   registra o aceite na config da base e inicia a tarefa com 7 etapas:
   download do Node (nodejs.org) → **SHA-256 fixa no código** (zip errado é
   descartado) → cópia do nosso projeto → `npm ci` (sha512 de cada pacote
   pelo lock) → Chrome Headless Shell pelo próprio Remotion → compilação das
   composições na máquina do usuário → conferência. Progresso por etapa,
   **Cancelar** pela tarefa, e repetir reaproveita o que já foi baixado.
   Tudo em `<base>/Remotion` (não na pasta do programa).
3. **Chave do usuário, opcional**, no cofre do Windows; sem chave,
   `free-license`. Nenhuma chave do VOX em lugar nenhum; textos e docs
   reescritos (TERMOS, THIRD_PARTY_LICENSES, `_remotion/LICENCAS.md`).
4. **Sem ativar, nada trava.** `remotion.disponivel()` governa o catálogo:
   `adicionar_motion`/`remover_motion` **somem** das ferramentas (chat Rápido
   e agente), o prompt do agente diz que não há motion e manda usar
   ícone/manchete; a exportação lista em `avisos` o que ficou de fora
   (inclusive "ainda na fila"). Testado com o `node.exe` escondido, com
   dublê de render falhando e com o WebM apagado.
5. **"Desativar e remover Remotion"** apaga `<base>/Remotion` inteira e tira o
   aceite (`DELETE /api/remotion`).
6. **Fila em segundo plano.** `adicionar_motion` grava o item como `fila` e
   volta na hora; a `Fila` (thread, um render por vez) atualiza
   `renderizando` → `ok`/`falhou` no project.json; a tela consulta
   `GET /api/projetos/{pid}/motion` a cada 2 s enquanto houver pendente,
   mostra a barra no chip da timeline e avisa ao terminar. A edição segue
   livre durante o render.
7. **Pedido anterior:** (a) 3D animado no preview: os três WebM com alfa
   tocam no lugar do poster (entrada → parado em loop → saída), com o texto na
   face posicionado pela geometria do `.json` e o seno do loop; (b) análise
   de silêncio: o áudio é decodificado **uma vez** para um envelope de picos
   (10 ms) em cache, e qualquer limiar/mínimo sai em numpy; (c)
   `_tmp/base_agente` apagado no fim desta entrega.
8. **Smoke test no CI** (`instalador/smoke.py --remotion`): sem Remotion o
   chat não oferece `adicionar_motion`; ativar sem aceite dá 400; ativa
   (download real); renderiza um título de 3 s pela fila; exporta e confere
   `avisos` vazio; desativa e confere que a ferramenta some.

## Validação

| Suíte | Resultado |
|---|---|
| Python | 501 passaram (12 novos em `test_remotion.py`, 2 reescritos em `test_video_longo.py`) |
| Vitest | 151 |
| Playwright | 10 |
| lint / build | 0 erros / ok |

Medido nesta máquina, base isolada:

| Medida | Valor |
|---|---|
| Instalador | Remotion **não** entra: volta ao tamanho anterior (589 MB + ~90 MB do agente ≈ 680 MB) |
| Ativação (download + npm ci + Chrome + compilação) | **132 s**, 816 MB em `<base>/Remotion`, download ≈ 220 MB |
| Render na fila: título 3 s / lower third 4 s / contador 3 s | ~20 s cada, um após o outro, com a edição livre |
| Exportação com 3 motions + 3D + manchete (qualidade rápida) | 46 s, `avisos` vazio, quadros conferidos |
| Análise de silêncio, vídeo de 30 min (1,5 GB) | **8,3 s** na 1ª vez; **0,05 s** com outro limiar (antes: 8–13 min por chamada) |
| Mesma detecção no vídeo de 35 s | `silencedetect` 5,9 s → envelope 0,1 s, mesmo resultado |
| Desativar e remover (816 MB, ~25 000 arquivos) | ~40 s |

Ao vivo: ativado pela tela, fila com 3 itens renderizando em sequência,
chips da timeline mudando de "na fila" → % → pronto, 3D animado no preview
(três `<video>` com alfa + texto na face), export com tudo, remoção pela
tela.

## Pendência

- O smoke test com `--remotion` baixa ~220 MB no runner do CI; está no
  workflow, mas só se prova na próxima execução da esteira (nenhuma release
  foi gerada nesta entrega).
- A instalação do usuário puxa as dependências de desenvolvimento do
  Remotion (webpack, CLI, React: 816 MB em disco) porque a compilação das
  composições acontece na máquina dele. Dá para cortar para ~450 MB
  compilando só o necessário, se valer o tempo.
- Nada commitado.


---

# Adendo 3 — 2026-10-11 — Edição profissional, Etapa 1: base, posição livre e animações

Decisões da cliente que esta etapa segue: títulos/cards/texto animado **só
pelo Remotion** (sem camada de texto nativa) e entrega **em 3 etapas**
(1: base + posição livre + animações; 2: agente com controle total +
notícias com fonte; 3: modelos prontos).

## Causa

- O agente e a tela colocavam ícones, manchetes e 3D por coordenadas fixas:
  nada sabia onde estava o rosto nem a legenda, e o ícone tapava a cara.
- O @ só tinha 4 cantos; ícones e imagens não giravam, não tinham alças nem
  guias; cada tipo de camada guardava posição e tamanho de um jeito.
- Animação de entrada era só `fade`; `pop`/`subir` eram ignorados no render,
  e o preview mostrava outra coisa.
- Primeira versão desta etapa: o alfa por quadro era um `geq` em 4 canais
  sobre o PNG do @ (tamanho da tela): o export do vídeo de 35 s levou
  **1129 s** (1,9 quadros/s).
- Setas do teclado na camada selecionada não moviam: o atalho do App (setas =
  andar um quadro) re-renderizava o preview e derrubava o ouvinte da caixa
  antes de a tecla chegar (visto com log; a tecla chegava à janela e sumia).

## Alteração

1. **Trilha de rosto** (`motor/rosto.py`): YuNet (OpenCV Zoo, MIT, 232 kB em
   `_modelos/rosto/`), 5 amostras/s a 320 px, interpolação, buracos ≤ 1 s
   preenchidos, cache em `derivados/analise/rosto.json`; rota
   `GET /api/projetos/{pid}/rosto` (tarefa na 1ª chamada). No vídeo real:
   177 amostras, cobertura 1,0.
2. **Layout inteligente** (`motor/arranjo.py` = `frontend/src/arranjo.js`,
   casos em `casos/arranjo.json`): zonas proibidas = rosto (união no
   intervalo), caixa da legenda (preset), áreas seguras (9:16 topo 10% /
   base 20%; 16:9 e 1:1 6% / 10%), margem lateral 4%, outras camadas. Ordem
   acima → lado → terço de cima → laterais; encolhe até 55%; modos
   `livre/reduzido/sem_espaco/forcado`. Usado por `adicionar_elemento`,
   `inserir_imagem`, `cartao_manchete`, `inserir_elemento_3d`,
   `adicionar_motion` (lower third fixo em y 0,86) e pelo "+" da tela.
   `forcar_posicao` só quando a pessoa manda; a resposta diz "tapava o
   rosto, foi para (x, y)".
3. **Posição livre de tudo** (`CaixaTransformacao.jsx`): mover, 8 alças
   (Shift mantém proporção), girar (Shift de 15 em 15°), guias magnéticas
   (centro, áreas seguras, outras camadas; Alt desliga), setas 1 px /
   Shift 10 px. `PainelPropriedades.jsx`: X, Y, largura, rotação,
   opacidade, entrada/saída (tipo, duração, suavização), flutuar, travar,
   duplicar, apagar. **Mover à mão trava** (`travado: true`): o layout e a
   IA não movem mais; destravar é pelo painel. O @ ganhou `x,y` livres,
   `rot` (`watermark.py --rot`) e "quando aparece" (sempre / trechos).
4. **Animações** (`motor/animacao.py` = `frontend/src/animacao.js`, 44
   casos em `casos/animacao.json` gerados pelo Python): aparecer, deslizar
   (4 lados), crescer, encolher, desfocar, revelar, nenhuma × linear,
   suave, elástica, rebote; flutuação leve. O mesmo estado por instante
   vira CSS no preview e expressões do ffmpeg no render; formato antigo
   (`entrada: "pop"` + `transicao`) continua lido.
5. **Render** (`backend/grafo.py`): `grafo.cadeia_alfa` aplica a curva num
   plano só (`split → alphaextract → geq=lum → alphamerge`) e a marca é
   **recortada ao chip** (`grafo.caixa_opaca`) antes de qualquer filtro por
   quadro; o overlay compensa o recorte. O teste de render real
   (`test_animacao.py`, 40 combinações) usa a mesma cadeia do grafo.
6. **Setas**: a caixa ouve `keydown` na fase de captura; com camada
   selecionada o App não anda o quadro. A caixa passa `travado` por todos os
   tipos de camada (antes o Preview descartava o campo).
7. Docs: `_agente/PROMPT.md` (seção "Onde as coisas entram na tela"),
   `ARQUITETURA.md` (camadas, custo do render, setas), lint ignora
   `public/` (arquivos de terceiros do MediaPipe).

## Validação

| Suíte | Resultado |
|---|---|
| Python | **583** passaram (novos: `test_arranjo.py` 14, `test_animacao.py` 53 com 40 renders reais, `test_nada_no_rosto.py` 5) |
| Vitest | **209** (novos: `arranjo.test.js` 11, `animacao.test.js` 47) |
| Playwright | **13** (novos: `posicao-livre.spec.js` 3 — arrastar o @ grava x,y e trava; girar/alças/setas/desfazer; caixa do rosto) |
| lint / build | 0 erros / ok |

Medido nesta máquina, base isolada (vídeo real de 35 s, 9:16, 7 cortes,
legenda, @ animado em [2 s, 12 s] girado 20°, ícone girado 25° com
crescer/encolher):

| Medida | Valor |
|---|---|
| Export completo, 1ª cadeia (geq 4 canais no PNG da tela) | **1129 s** |
| 6 s de saída, 1ª cadeia | 151 s |
| 6 s de saída, **cadeia nova** (alfa num plano + marca recortada) | **28 s** |
| 6 s de saída, sem nenhuma animação (piso do render) | 21 s |
| Trilha de rosto (35 s) | 177 amostras, cobertura 1,0 |

Quadros do MP4 conferidos a olho (3,6 s e 6,0 s): @ em (0,75; 0,50) girado,
martelo acima da cabeça girado, mesma cena nas duas cadeias. O preview
mostra as mesmas coordenadas normalizadas que o PATCH grava (teste e2e).

## Pendência

- **Motion (Remotion)** só move: girar e redimensionar exigem re-render do
  clipe (fica para a Etapa 2, junto com o controle do agente).
- **3D**: a caixa gira e anima no preview, mas o render do 3D ignora `rot` e
  entrada/saída (os clipes têm animação própria).
- **Legenda** fora da caixa de transformação (continua só arrastar em y).
- Trava automática vale para arrastar e setas; o painel numérico muda os
  campos sem travar (de propósito: a pessoa está editando o número).
- Ícone do Instagram não embutido (marca da Meta; a nota continua).
- O e2e não cobre a trilha de rosto real (usa trilha falsa); a real foi
  conferida à mão.
- `_tmp/base_agente` apagada no fim desta etapa. Nada commitado.

## O que testar à mão em 5 minutos

1. Abra um projeto com transcrição. Clique em **rosto** na barra do preview:
   a caixa tracejada tem de acompanhar a cara (1ª vez calcula; ~10 s).
2. No chat Rápido: "coloca um ícone de martelo". Ele tem de entrar **acima
   da cabeça** ou ao lado, nunca na cara nem na legenda; a resposta diz
   onde foi.
3. Clique no ícone: arraste até o meio, veja as guias magenta (centro,
   áreas seguras); solte. Rótulo vira **travado**. Peça à IA "move o ícone
   para a direita": ela tem de recusar/avisar que está travado. Destrave no
   painel e peça de novo.
4. Com o ícone selecionado: puxe a alça do canto (Shift = proporção), gire
   pela alça de cima (Shift = 15°), aperte Shift+→ (10 px), Ctrl+Z.
5. No painel: entrada **crescer / rebote 0,5 s**, saída **encolher**. Dê
   play: o preview anima. Exporte (qualidade rápida) e abra o MP4 no mesmo
   instante: mesma posição, mesma rotação, mesma animação.
6. Marca: arraste o @ para o meio à direita, gire 20°, "Quando aparece" →
   trechos [2 s, 12 s]. No MP4 o @ só existe nesse trecho, no lugar certo.
7. Export de um projeto só com legenda e @ parado: o tempo não pode ter
   piorado em relação a antes (o piso é o mesmo).


---

# Adendo 4 — 2026-10-11 — Etapa 1 fechada: paridade total, versão do projeto, legenda na caixa, Instagram

Pedido depois do teste do checklist da Etapa 1: (1) 3D com rotação e
entrada/saída no render e motion girando/redimensionando por re-render na
fila; nenhuma alça que o render ignore; (2) número de versão no project.json
com recusa de gravação velha e tela que avisa e recarrega; recarregar no
meio de uma gravação não perde nada; (3) legenda dentro da caixa de
transformação; (4) ícone do Instagram opcional no @; (5) commit.

## Causa

- O render do 3D sobrepunha os três clipes sem `rot`, sem entrada/saída e
  com o texto da face desenhado no quadro composto (não giraria com a face).
- O motion só se movia por deslocamento do WebM: girar/redimensionar exigia
  render novo, e o site compilado na máquina do usuário não saberia de uma
  prop nova (o zod descarta chave desconhecida: render diferente do preview).
- A gravação do projeto não tinha versão: uma aba velha, um estado atrasado
  ou um render que gravou no meio sobrescreviam o trabalho novo (visto na
  base isolada: dois PATCH vindos de uma aba em HMR). Recarregar dentro dos
  700 ms de espera perdia a última mexida.
- A legenda tinha um arraste próprio (só y e deslocamento), sem alças.
- O @ não tinha o glifo do Instagram (a nota dizia que era marca da Meta).

## Alteração

1. **3D** (`backend/agente/tres_d.py`, `motor/animacao.py`): cada clipe
   (entrada, parado, saída) leva `drawtext` no próprio clipe (o texto gira e
   escala com a face), `rotate`, alfa por quadro pela mesma `cadeia_alfa`
   das outras camadas e scale por quadro; `animacao.expressoes(…, origem=)`
   desloca o tempo para a curva continuar de um clipe para o outro.
2. **Motion**: `rot` em `propsComuns` e rotação em torno de `(x, y)` no
   `Root.tsx` (uma vez, para as 4 composições); rota
   `POST /api/projetos/{pid}/motion/{mid}/render` enfileira o re-render
   com `props_pendentes`; o WebM antigo fica até o novo terminar (e se
   falhar, continua valendo, com o erro no item); a fila grava `props` ao
   terminar e apaga o antigo; a tela mostra a diferença em CSS (escala,
   rotação, deslocamento em torno de `props.x,y`) até o novo chegar, e pede
   o re-render 900 ms depois da última mexida; a exportação espera a fila
   (até 5 min). O site do usuário guarda a assinatura das composições
   (`site/.vox-assinatura`) e a fila recompila quando mudam
   (`remotion.garantir_site`: 5,3 s medidos nesta máquina).
3. **Versão** (`app.py`): `revisao` no projeto; `gravar()` sobe só quando o
   conteúdo editável muda; PATCH com versão antiga → 409 com `detail`
   (motivo, versões); a tela manda a versão mais recente que conhece, adota
   a devolvida, e em 409 avisa ("recarregando o estado atual") e recarrega;
   `pagehide`/`beforeunload` despacham a gravação pendente por `fetch
   keepalive`; desfazer não volta a versão. Os campos do motion que são da
   fila vêm sempre do disco no PATCH.
4. **Legenda como camada** (`frontend/src/legenda.js` `caixaLegenda` /
   `presetDaCaixa`, `Preview.jsx`): caixa de transformação com mover (y_pct,
   desloc_x_pct) e alças (altura → tamanho da letra; largura → margens), sem
   alça de girar (o ASS não gira); mover à mão trava (`ajustes.travado`);
   entra nas guias magnéticas das outras camadas; painel de propriedades
   com X, Y e largura. O arraste antigo foi removido.
5. **Instagram** (`motor/watermark.py --instagram`, `PainelMarca`,
   `Preview`): glifo simplificado de câmera desenhado por nós (quadrado
   arredondado, círculo, ponto), mesmas proporções no PIL e no `<svg>` do
   preview; checkbox "Ícone: Instagram" no painel do @; a nota explica que
   não é a logo oficial da Meta.
6. **Deslize fora da rotação**: a `CaixaTransformacao` recebe `anim` e aplica
   o deslize de entrada/saída antes do `rotate`, como o overlay do ffmpeg
   (antes o deslize de um ícone girado seguia o ângulo no preview).
7. Lint ignora `public/`; `.gitignore` ganha `_referencias/`,
   `test-results/`, `playwright-report/`.

## Validação

| Suíte | Resultado |
|---|---|
| Python | **594** passaram (novos: `test_versao_projeto.py` 3, `test_camadas_render.py` 8 — inclui render real do 3D com rotação, texto na face e animação, com clipes VP9 sintéticos) |
| Vitest | **214** (novo: `legenda-caixa.test.js` 5) |
| Playwright | **16** (novo: `gravacao-versao.spec.js` 3 — recarregar no meio da gravação mantém a edição; 409 avisa e recarrega e a próxima gravação leva a versão nova; legenda: alça muda o tamanho mantendo a base, mover muda y_pct/desloc e trava, sem alça de girar) |
| lint / build | 0 erros / ok |

Medido nesta máquina:

| Medida | Valor |
|---|---|
| Compilação do site do Remotion (`bundle.mjs`, dev) | **5,3 s** |
| Render real do 3D no teste (4 s, 540×960, 3 clipes girados e animados) | ~2 s |
| Recarregar a página 0 ms depois de arrastar um ícone (e2e) | a gravação chegou por keepalive; a tela reaberta mostra o ícone no lugar e travado |

## Pendência

- O re-render do motion e a recompilação do site só se provam de ponta a
  ponta com o Remotion ativado numa base (a de teste foi apagada; a sua tem).
  Primeiro render depois desta versão: +5 s pela recompilação, uma vez.
- O modelo de rosto (`_modelos/rosto/*.onnx`) está fora do git (`_modelos/`
  é ignorada): a esteira do instalador precisa baixá-lo como faz com os
  outros modelos (não conferi o workflow nesta rodada).
- Legenda: a caixa mostra a altura de até 2 linhas; blocos de 3 linhas
  ficam com a caixa menor que o texto (só visual; o ASS não muda).
- Commit feito nesta rodada reúne tudo desde a 1.0.6 (agente, Remotion do
  usuário, Etapa 1); nenhuma release gerada.

## O que testar à mão em 5 minutos

1. **3D**: insira um calendário 3D, gire pela alça (uns 20°), entrada
   *crescer*, saída *deslizar para baixo*. Exporte e confira o instante do
   meio: a face gira com o número, e a entrada/saída batem com o preview.
2. **Motion** (com Remotion ativado): coloque um título, puxe a alça para
   ficar maior e gire. O rótulo vira "titulo (renderizando)" e ~1 s depois
   aparece o aviso; o preview já mostra o tamanho/ângulo novo. Quando a
   fila terminar, nada muda na tela (o WebM novo é igual ao que se via).
   Exporte: o MP4 tem o título girado.
3. **Versão**: arraste um ícone e aperte F5 na hora. Ao reabrir, o ícone
   está onde ficou e travado. Depois, com o projeto aberto no chat Rápido,
   peça "coloca um ícone de martelo" e, antes de mexer em mais nada,
   arraste outro ícone: a tela avisa que recarregou (o do chat entrou e o
   seu arraste é refeito por você).
4. **Legenda**: clique na legenda, puxe a alça de cima (a letra cresce e a
   base fica), arraste o bloco um pouco para cima: rótulo "travado". Exporte
   e confira que o MP4 tem a legenda no mesmo lugar e tamanho.
5. **@**: marque "Ícone: Instagram" no painel do @: o glifo entra à esquerda
   do texto no preview; no MP4 exportado está igual.


---

# Adendo 5 — 2026-10-11 — Etapa 2: agente com controle total, autoconferência visual, notícia com fonte, os 10 comandos

## Causa

- O agente e o chat Rápido só sabiam INSERIR. Mover, girar, redimensionar,
  trocar cor/estilo/entrada/saída/tempos, travar, apagar e duplicar eram só
  à mão: "muda a cor do @ e põe embaixo" não tinha ferramenta.
- Nada conferia o resultado: o agente dizia "pronto" sem olhar o quadro.
- `cartao_manchete` aceitava qualquer título e fonte: dava para inventar.
- Não havia modelo (aplicar/salvar) nem leitura do estado por instante ou
  da trilha de rosto por ferramenta.
- Achados no caminho: (a) projetos reais já tinham `versao` com TEXTO (nome
  da edição das "três versões"); o inteiro de gravação do Adendo 4 com o
  mesmo nome quebraria o salvar neles — renomeado para `revisao`; (b) um
  projeto copiado de outra base guardava o id de uma conversa do agente que
  não existia no novo config e a rodada morria com "No conversation found";
  (c) o quadro composto a 540 px saía com legenda e @ do dobro do tamanho
  (ASS e PNG do @ são da régua de 1080), e em PNG passava de 1 MB e estourava
  o buffer de mensagem do SDK quando o agente lia a imagem.

## Alteração

1. **Controle total** (`backend/camadas.py`, no catálogo de `ferramentas.py`;
   chega ao chat Rápido e, por MCP, ao Editar com IA): `listar_camadas`
   (ids, caixas, trava, e num instante: o que está na tela, o rosto e os
   conflitos), `trilha_rosto`, `ajustar_camada` (posição por nome —
   acima_da_cabeca, ao_lado_do_rosto, embaixo_centro, acima_da_legenda… —
   ou x/y; largura/tamanho; rotação; cor por nome ou hex; estilo; fonte;
   entrada/saída; t0/t1; trechos do @; texto do 3D e do motion; instagram;
   ativa; travado), `apagar_camada`, `duplicar_camada`, `limpar_camadas`.
   Mover passa pelo layout inteligente e trava; travado só se move com
   `travado=false` ou `forcar_posicao`; a legenda não gira; motion que muda
   escala/rotação/texto/cor é re-enfileirado (`reenfileirar_motion`, a mesma
   função da rota da tela).
2. **Autoconferência visual**: `app.quadro_composto(pid, t)` compõe o quadro
   no tamanho de saída com o grafo real (legenda, @, ícones, imagens, 3D,
   motion), reduz a 540 px em JPEG (~80 kB) em `<projeto>/_agente/quadros/`
   (40 mais recentes). A ferramenta `conferir_quadro` devolve o caminho + o
   relatório geométrico (cobertura do rosto, cruzamentos, fora da tela,
   densidade). No chat Rápido a imagem vai dentro do `tool_result`; no
   agente, ele lê com `Read`. O prompt exige conferir cada trecho mexido
   antes de responder. Rota de apoio `GET /api/projetos/{pid}/quadro?t=`.
3. **Notícia com fonte** (`backend/noticia.py`): `cartao_manchete` exige
   `url` e `veiculo`, aceita `data`; a página é aberta e ≥ 50% das palavras
   do título têm de estar nela, senão é recusada com a razão. O cartão mostra
   título, VEÍCULO · data e o domínio; o manifesto guarda url, veículo, data
   e `conferida_em`. Cores do cartão vêm do tema do projeto.
4. **Modelos** (`backend/modelos.py`): `listar_modelos`, `aplicar_modelo`,
   `salvar_modelo`, `apagar_modelo` (só os da pessoa). Um modelo leva
   legenda (estilo + ajustes), @ (estilo e cores, nunca o arroba), tema
   (cor, cor_destaque, fonte), fundo, zoom e animações padrão; aplicar não
   toca em cortes, falas nem textos e recolore ícones para o tema. Do VOX:
   `presets/modelos/` (vai no instalador), com **Notícia Urgente**; da
   pessoa: `<base>/Config/modelos/`. Ícones e imagens novos nascem com a cor e
   a animação do tema.
5. **Prompts**: PROMPT.md do agente e SISTEMA_CHAT do Rápido ganharam a seção
   de controle total, as regras de edição profissional (gancho, 2–4 palavras,
   elemento no tempo da palavra, 1,5–5 s, máximo 2 camadas visuais, zoom
   leve, consistência de tema) e a revisão visual obrigatória; a seção "o
   que não faz" perdeu "tamanho da letra" (agora faz).
6. **Correções**: `versao` → `revisao` em app/front/testes/docs; retomada de
   sessão do agente só se a conversa existir no config da base;
   `_referencias` na exclusão do `empacotar.py`; `.gitignore` ganha
   `_relatorios/`.
7. **Os 10 comandos com a API real**: `testes/comandos_reais.py` copia o
   "Vídeo saidinha" para `_tmp/base_comandos`, roda cada comando pela mesma
   rodada da tela e grava project.json antes/depois, quadros compostos
   antes/depois e custo. Relatório completo com os quadros:
   `RELATORIO-COMANDOS-REAIS-2026-10-11.md` (imagens em
   `_relatorios/comandos-reais-2026-10-11/`, fora do git).

## Validação

| Suíte | Resultado |
|---|---|
| Python | **619** passaram (novos: `test_controle_total.py` 15 — inclui quadro composto real com ícone no lugar; `test_agente_mcp.py` +1 manchete recusada; `test_agente_sessao.py` retomada sem conversa) |
| Vitest | **214** |
| Playwright | **16** |
| lint / build | 0 erros / ok |

**Os 10 comandos, API real, projeto "Vídeo saidinha" (cópia isolada), 10/10 sem erro, US$ 0,98 no total, 4,3 min:**

| # | Comando | O que o agente fez (conferido no project.json e nos quadros) |
|---|---|---|
| 1 | @ dourado, embaixo no centro | `ajustar_camada` marca cor FFD700, posicao embaixo_centro → (0,50; 0,78); conferiu em 17,7 s |
| 2 | título em cima da cabeça | layout disse "sem espaço"; reduziu a 62% e forçou no topo (0,50; 0,07); conferiu 6,5 / 10 / 13,8 s; avisou que entra um pouco na faixa dos botões do app |
| 3 | manchete sobre a legenda, sobe | conferiu em 5,9 s e viu que já não se cruzavam (o 2 tinha subido); não mudou nada e explicou |
| 4 | entra deslizando de cima e sai após 3 s | entrada deslizar_cima 0,4 s suave, t1 = t0 + 3 s; conferiu no meio da entrada |
| 5 | modelo Notícia Urgente | legenda impacto com destaque vermelho, @ em barra, tema, zoom; cortes/falas intactos; avisou que o dourado do @ foi substituído |
| 6 | notícia real sobre a saidinha | Metrópoles recusado pela conferência (página não entregou o título); inseriu Mirante News 05/10/2026 com URL conferida, de 10,3 s a 14,4 s, acima da cabeça, 62% |
| 7 | 3 ícones jurídicos sem tapar o rosto | prancheta em "requisitos", martelo em "judiciário", escudo em "direito", ao lado do rosto, na cor do tema; conferiu os 3 quadros |
| 8 | só legenda e @ | `limpar_camadas` tirou 5 elementos |
| 9 | salva como modelo 'Escritório' | `Config/modelos/escritorio.json` com legenda, @ barra, tema, zoom |
| 10 | desfaz o último | voltou o pedido 8 (os 5 elementos) e explicou que o 9 não muda o projeto e o modelo continua salvo |

## Pendência

- O 2 e o 6: quando "acima da cabeça" não cabe, o agente reduz e força um
  pouco dentro da faixa de cima (10%) e avisa. Alternativa possível: ensinar
  a preferir "ao lado" ou "acima da legenda" antes de forçar — decisão de
  gosto, não fiz.
- A conferência de notícia depende de a página entregar o texto: portais com
  bloqueio anti-robô (Metrópoles) são recusados e o agente procura outro.
- Re-render de motion por `ajustar_camada` só se prova com o Remotion ativado
  numa base (a de teste não tem); a lógica é a mesma da rota da tela, que
  tem teste.
- O chat Rápido recebe a imagem no `tool_result` (API suporta), mas não
  rodei os 10 comandos por ele com a API real — só pelo Editar com IA.
- Templates da Etapa 3: o mecanismo (aplicar/salvar/apagar, `tema`,
  animações padrão) está pronto; faltam os 4 da referência + os 5 pedidos, a
  galeria na tela e os recursos novos (legenda em caixa por palavra, duas
  camadas de legenda, fantasma, contadores, P&B, texto atrás da pessoa,
  zoom com tremor, checklist). Dos listados, **texto atrás da pessoa** e
  **duas camadas de legenda ao mesmo tempo** são os grandes (recorte da
  pessoa por quadro no render; segundo ASS/legenda com régua própria no
  preview e no render) — aviso antes de começar, como pedido.
- `_tmp/base_comandos` apagada no fim desta etapa.

## O que testar à mão em 5 minutos

1. Chat Rápido: "muda a cor do @ para dourado e coloca ele embaixo, no
   centro". O @ muda na hora, fica travado, e a resposta cita a posição.
2. Editar com IA: "coloca 3 ícones jurídicos onde fizer sentido, sem tapar
   meu rosto". Veja na lista de ações os `conferir_quadro` e a leitura da
   imagem; nenhum ícone sobre a cara; cada um no tempo da palavra.
3. "A manchete está em cima da legenda, sobe ela" com uma manchete de
   verdade sobre a legenda: ela sobe e a resposta diz o instante conferido.
4. "Pesquisa uma notícia real sobre X e coloca quando eu falar disso": o
   cartão traz veículo, data e domínio; `midia/assets.json` tem a URL e
   `conferida_em`. Peça uma manchete inventada: é recusada.
5. "Aplica o modelo Notícia Urgente" e depois "salva como meu modelo
   'Escritório'": o arquivo aparece em `<base>/Config/modelos/`; "aplica o
   modelo Escritório" num outro projeto repete o visual sem mexer nos cortes.
6. "Deixa só a legenda e o @, tira o resto" e "desfaz o último": tudo volta.


---

# Adendo 6 — 2026-10-11 — Etapa 3: modelos das referências e da spec, galeria animada, recursos novos da legenda, release 1.1.0

Decisões da cliente que esta etapa segue: "acima da cabeça" sem espaço
prefere o lado do rosto antes de reduzir/forçar; texto atrás da pessoa
fica para o prompt de camadas (frente/atrás/fundo); duas camadas de
legenda ficou para uma etapa própria; comandos 1, 2, 5 e 8 também pelo chat
Rápido com API real.

## Causa

- Não havia modelos prontos nem galeria: o mecanismo da Etapa 2 tinha um
  modelo só (Notícia Urgente) e nenhuma tela.
- A análise das 4 referências pedia recursos que a legenda não tinha:
  acumular palavra por palavra, fantasma das próximas, destaque por peso
  (bold, não cor), caixa/pílula; e o vídeo não tinha trecho em preto e
  branco, zoom com tremor nem checklist que acende. O zoom nem aparecia no
  preview (só no MP4).
- O modelo de rosto (YuNet) está fora do git e a esteira não o baixava: o
  instalador sairia sem layout inteligente.
- Medido no caminho: o libass desenha a caixa opaca (BorderStyle 3) por
  LINHA e por trecho de cor — "caixa por palavra" com vão entre as palavras
  não existe nele; a ref2 na verdade usa a caixa do bloco com 1–3 palavras.

## Alteração

1. **9 modelos** em `presets/modelos/`: Jurídico Premium, Notícia Urgente
   (agora com a faixa URGENTE de abertura), Reels Dinâmico, Minimalista,
   Explicativo, e os 4 das referências — Estúdio Roxo (ref1), Cartão Bege
   (ref2), Serif Editorial (ref3), Painel Terracota (ref4) — cada um com um
   preset de legenda próprio (`13..16`) medido nas grades da análise
   (tamanho, altura, cores, fonte mais próxima). Um modelo leva também
   `regras` (o agente lê em `ler_timeline`), `cadencia`, `motion_padrao`
   (fonte/entrada/cores por tipo de motion), `abertura`, `referencia` e
   `miniatura`. Aplicar não toca em cortes nem textos; a faixa de abertura
   é trocada a cada aplicação e some em modelo sem abertura.
2. **Galeria com miniatura animada** (aba **Modelos**, `GaleriaModelos.jsx`):
   cada card desenha a legenda com o motor do preview e a palavra ativa anda
   sozinha; título no estilo do motion padrão, @ no estilo do modelo,
   elemento pulsando na cor de destaque. Aplicar (adota o projeto devolvido,
   sem PATCH), "Salvar como meu modelo", apagar os meus. Rotas
   `GET/POST /api/modelos`, `POST /api/projetos/{pid}/modelos/aplicar`,
   `DELETE /api/modelos/{id}`; as mesmas ferramentas do chat.
3. **Legenda** (`caption_styles.py` ↔ `legenda.js`): `acumular`, `fantasma`
   (`\alpha&HA6&`), `destaque_negrito` (`\b1` na ativa e na chave, fonte base
   regular), `caixa_destaque` (pílula na palavra ativa com `\3c` na caixa de
   bloco). Fonte `Instrument Serif Italic` no mapa (CSS `font-style: italic`).
4. **Vídeo**: zoom (global e por trecho) agora aparece no preview com a
   conta do zoompan (`zoom.js`); `zoom_em_trecho` com `tremor` (senos
   41/29, 1,2% do quadro) no render e no preview; `trecho_preto_e_branco`
   (`hue=s=0` só na pessoa; `grayscale` no preview). Mesmas funções nos dois
   pipelines (`motor.filtro_zoompan`, `filtro_pb`).
5. **Checklist** (`_remotion/src/Checklist.tsx`): itens que acendem no
   instante `t`; `adicionar_motion` tipo `checklist`. Fontes Poppins Black e
   Instrument Serif no Remotion.
6. **Layout**: `acima_da_cabeca` sem espaço → lado do rosto com a largura que
   couber (≥ 55%) antes de reduzir; o prompt proíbe forçar nas faixas
   seguras.
7. **Esteira**: baixa o YuNet (e a licença MIT) para `_modelos/rosto/` antes
   de empacotar; versão 1.1.0; `_referencias` excluída do pacote.
8. **Lado a lado**: `testes/modelos_lado_a_lado.py` aplica cada modelo numa
   cópia do Saidinha (ícone + manchete de exemplo na cor do tema) e monta a
   folha [referência | VOX 3,6 s | VOX 7,2 s] em `_relatorios/modelos-2026-10-11/`
   (index.html + 9 PNG).

## Validação

| Suíte | Resultado |
|---|---|
| Python | **636** passaram (novos: `test_legenda_referencias.py` 9 com render real dos 4 presets, `test_zoom_pb.py` 4 com render real, `test_controle_total.py` +4: abertura/regras/padrões do motion, modelos carregam, lado do rosto, rotas) |
| Vitest | **220** (novo: `zoom.test.js` 6, gêmeo do zoompan) |
| Playwright | **17** (novo: `modelos.spec.js` — miniatura anda sozinha, aplicar sem PATCH, salvar, apagar só nos meus) |
| lint / build | 0 erros / ok |

**Chat Rápido, API real, comandos 1, 2, 5 e 8** (relatório em
`RELATORIO-COMANDOS-REAIS-2026-10-11.md`, seção do chat): os quatro fizeram
o mesmo que o Editar com IA — mesmas ferramentas (`ajustar_camada`,
`conferir_quadro` com a imagem dentro do `tool_result`, `aplicar_modelo`,
`limpar_camadas`) e o mesmo project.json no fim. Diferenças: no 1 o chat
mudou também o estilo e o fundo do @ (interpretou além do pedido) e a frase
final não chegou ("a conexão com a IA caiu" depois das ferramentas; a edição
ficou feita); no 2 forçou a manchete no topo como o agente, com a explicação.
O chat não devolve custo em dólar, só tokens.

**Lado a lado**: as 9 folhas foram olhadas uma a uma. Nas referências o que
bate: ref1 legenda em caixa baixa acumulando com fantasma e lilás; ref2 caixa
preta com palavra-chave laranja; ref3 destaque por peso; ref4 legenda pequena
com palavra em serif itálica laranja; ícones e manchetes nas cores de cada
tema. O que NÃO bate (e não é de modelo): as referências têm cartões, prints
e títulos que dependem de material (prints, B-roll) e do Remotion (títulos,
contadores, checklist) — na cópia de teste não há Remotion ativado, então a
folha mostra legenda, @, ícone e manchete.

## Pendência

- **Duas camadas de legenda** (ref3): não coube — fica para uma etapa
  própria (segunda legenda com régua própria no ASS e no preview).
- **Texto atrás da pessoa**: aguardando o prompt de camadas, como combinado.
- Pílula/risco "animados": a pílula acompanha o pop da palavra; o risco
  (linha riscando) não existe no libass sem desenho vetorial — não feito.
- Os títulos, contadores e checklist dos modelos dependem do Remotion
  ativado; sem ele o agente usa ícone/manchete (as regras dizem isso).
- Preto e branco e zoom com tremor não aparecem no lado a lado (são do
  agente por trecho); têm teste de render real.
- Release 1.1.0: a tag dispara a esteira; o resultado (instalador +
  release no repositório de releases) só se confirma na própria esteira.
- `_tmp/base_comandos` e `_tmp/base_modelos` apagadas no fim.

## O que testar à mão em 5 minutos

1. Aba **Modelos**: os 9 cards com a legenda andando sozinha. Clique em
   "Cartão Bege": legenda em caixa preta acumulando, @ em pílula; cortes e
   textos iguais. Clique em "Estúdio Roxo": fantasma das próximas palavras.
2. "Notícia Urgente": a faixa URGENTE entra em 0–2,5 s; troque para
   "Minimalista": a faixa some.
3. Digite um nome e "Salvar como meu modelo"; o card "meu" aparece com
   "apagar"; apague.
4. Chat: "dá um zoom com tremor em 10 a 12 s" e "deixa 14 a 16 s em preto e
   branco": o preview mostra o zoom tremendo e o trecho cinza; exporte e
   confira o MP4 nos mesmos instantes.
5. Agente: "coloca um título em cima da minha cabeça" num trecho em que não
   cabe: ele vai para o lado do rosto e avisa, sem forçar na faixa de cima.
6. Instalador 1.1.0 da esteira: instale numa máquina limpa, abra um projeto,
   clique em "rosto" no preview (o modelo veio no pacote) e aplique um modelo.

# Adendo 7 — 2026-10-12 — Etapa 4: Remotion obrigatório, biblioteca premium, nada em cima do rosto (tela dividida), cenário, release 1.2.0

Decisões da cliente que esta etapa segue: Remotion obrigatório para a
edição automática, as três versões e os modelos (resto do editor funciona
sem ele); ícones chapados só manuais; **nada em cima do rosto** — acima da
cabeça → tela dividida → cobrir, "atrás" só para uma palavra gigante;
preview = render; medir antes de mudar; uma entrega só, com commit e versão
nova pela esteira.

## Causa

- As folhas da Etapa 3 mostravam ícones chapados, cartão de notícia pequeno
  e ilegível, @ colado na legenda e modelos todos parecidos.
- As folhas da própria Etapa 4 (guardadas em
  `_relatorios/modelos-2026-10-11-antes-layout/`) mostraram cartões, títulos
  e checklists **sobre o rosto** (Jurídico Premium 4,0 s e 16,0 s;
  Explicativo 4,0 s, 7,6 s, 11,6 s): a regra "sem espaço → reduz → terço de
  cima → atrás" não é como se edita. As 4 referências nunca põem informação
  sobre o rosto: movem a pessoa (tela dividida), cobrem tudo, ou põem só uma
  palavra gigante atrás.
- Medido no caminho (rodadas reais e folhas): a transição nunca entrava
  (campo `tipo` colidia com o tipo do motion); a conferência de notícia caía
  no certificado do antivírus e recusava a mesma página na 2ª baixada; a
  edição automática trocava a legenda do modelo; `conferir_quadro` compunha
  o quadro antes do render terminar e no COMEÇO da animação de cada camada;
  camada atrás sem fundo trocado saía sobre **preto**; o acerto de cache da
  fila (milissegundos) era sobrescrito pelo estado velho do contexto do chat
  e o motion nunca ficava `ok`; o contador perdia o espaço do sufixo.

## Alteração

**Remotion obrigatório (Agente A).** `remotion.bloqueio()` + `estado().obrigatorio`;
`editar_automaticamente`, `gerar_tres_versoes` e `aplicar_modelo` recusam com o
motivo; rotas `/auto`, `/previas`, `/modelos/aplicar` → 409. Primeira abertura:
`PrimeiraAbertura.jsx` (termos da Remotion AG, o que é baixado, "Instalar agora"
só com aceite, "Instalar depois", progresso, cancelar, falha com motivo + tentar
de novo); `BloqueioRemotion.jsx` na edição automática e na galeria. Instalação
podada (`@remotion/bundler` e `cli` em devDependencies, `npm prune --omit=dev` +
cache do webpack): **816 MB → 454 MB**, instalação limpa medida em **125 s**;
os `.map` ficam (o renderer abre `bundle.js.map`). Ícones chapados saíram da
edição automática e dos modelos (`ia_edicao` sem catálogo, `VERSAO_PROMPT = 3`);
aba renomeada "Ícones simples". `TERMOS.md` atualizado.

**Biblioteca premium (Agente B).** `_remotion/src/`: `Titulo` (destaque com
`*palavra*` + pílula/sublinhado, máscara, palavra, serif com kicker),
`CardNoticia` em vidro com título ≥ 48 px e variantes manchete/print/urgente/
lateral/tela_cheia, `LowerThird`/`Contador`/`Checklist` em vidro, `Destaque`
(pílula, sublinhado, círculo, seta, risco à mão), `Juridico` 2,5D (balança,
martelo, documento, código, calendário), `Transicao` (wipe, flash, zoom_blur,
slide). Catálogo `backend/motion_lib.py`; `adicionar_motion` gerado do catálogo;
`cartao_manchete` vira `card_noticia`; cache de render por props
(`Cache/motion`, LRU 600 MB; acerto não conta na licença).

**Profundidade e cenário (Agente C).** `profundidade` nas camadas,
`backend/profundidade.py` (`compor_camadas` desenha fundo → atrás → frente,
mesma cadeia do grafo), recorte estável (`matte.py`: mediana móvel, interpolação
entre quadros-chave, cache por sidecar; medido 277 s → 0,006 s na 2ª chamada,
tremor −45 %/pico −72 %), `matte.alfa_de_quadro` para a conferência (~1 s),
biblioteca `_cenarios/` (8 fotos CC0 do Commons + 2 procedurais, `LICENCAS.md`),
`trocar_cenario`, modo Cenário na aba Fundo, `Palco.jsx` com camadas atrás e
cenário.

**Nada em cima do rosto (fechamento, 12/10).** Layout `arranjo` (gêmeo Py/JS,
casos regenerados): acima da cabeça inteiro (pequeno também ao lado) → **tela
dividida** → cobrir (só a pedido); reduzir pára em 80 %; `sem_espaco`, terço de
cima e "atrás como saída" deixaram de existir. Tela dividida =
`motor/divisao.py` ↔ `frontend/src/divisao.js` (+ `casos/divisao.json`),
`project.divisoes`, render em `backend/dividir.py` (pessoa cortada para a faixa
de baixo com o rosto centrado, faixa de cima com a cor do modelo ou cenário,
alfa cortado igual quando há fundo trocado), legenda na divisa via
`--divisoes` do `caption_styles`, @ oculto no trecho, preview no `<video>`
(`clip-path` + `translateY`) e no `Palco`. Cada modelo declara
`tela_dividida {cor, altura, usa_cenario}`. `profundidade: atras` só para um
título de UMA palavra gigante (`pode_ir_atras`, escala ≥ 1,3); a abertura
URGENTE do Notícia Urgente é esse caso. `conferir_quadro` **reprova** (erro com
a imagem) informação que cruze a união do rosto no trecho da camada, com o
rosto reenquadrado na divisão. Cartão `print` mais alto (0,42) e `lateral` pelo
layout; elemento encolhe até 80 % para caber na faixa.

**Correções medidas nas rodadas.** `transicao.efeito` (antes `tipo` colidia);
`noticia`: cadeia de contextos SSL + cache por URL; automático preserva legenda
e cores do modelo; `conferir_quadro` espera a fila e compõe o bloco desde o t0
da camada mais antiga (antes mostrava o começo da animação); camada atrás sem
fundo trocado sobre o próprio vídeo (antes preto); cache da fila sincronizado
no contexto do chat (`app._sincronizar_motion_do_disco`, teste que falha no
código antigo); contador mantém o espaço do sufixo; queda de conexão após as
ferramentas lista o que já valeu. `empacotar.py`: `_referencias` em JAMAIS
(teste). Docs: `ARQUITETURA.md` (seções Etapa 4 e "Nada em cima do rosto"),
`THIRD_PARTY_LICENSES.md` (cenários), `TERMOS.md`. Versão **1.2.0**.

## Validação

Tudo medido no "Vídeo saidinha" (35,4 s, 1080×1920, rosto ocupando ~84 % da
largura: o enquadramento mais fechado possível), em cópias
(`_tmp/base_etapa4`, `_tmp/base_modelos`), com o Remotion instalado do zero
pela tela de termos e a API real pelo Editar com IA. Nada do projeto real foi
tocado.

| Pedido | Esperado | Medido |
|---|---|---|
| Instalação limpa do Remotion | termos → aceite → instala; ≤ 450 MB | `testes/instalar_remotion_base.py`: 8 etapas, **125 s**, **454 MB**, `pronto: true`; sem aceite, `/auto`, `/previas` e `/modelos/aplicar` → 409 e `BloqueioRemotion` na tela (testes) |
| "Edita no automático" com 3 modelos (Notícia Urgente, Reels Dinâmico, Estúdio Roxo) | cortes + elementos premium do modelo, nada sobre o rosto | 286 s / 234 s / 219 s, US$ 0,60 / 0,39 / 0,34; 9–13 motions cada, **todos em tela dividida** ("não cabia inteiro acima da cabeça"), 0 erros de ferramenta, `conferir_quadro` aprovado em todos os quadros; a legenda do modelo preservada pelo automático |
| Notícia real legível | cartão ≥ 48 px, fonte conferida | Correio Braziliense (09/10/2026) conferido na página; `card_noticia` urgente em tela dividida 8,8–12,8 s (quadro `c01_depois_10.07.jpg`: título em 3 linhas, legível no celular); o `lateral` que cobria 21 % do rosto na 1ª rodada agora passa pelo layout |
| "Título atrás da minha cabeça" | só palavra gigante legível; senão tela dividida com motivo | 1ª tentativa recusada: "a cabeça cobriria 44 % da palavra"; a palavra foi para a faixa de cima em tela dividida (legível, sem tocar o rosto); na repetição, o agente forçou "atrás" (`forcar_posicao`), viu no quadro que só sobravam o "S" e o "A" e desfez sozinho, explicando que o efeito exige gravar mais longe da câmera. Sem a pessoa duplicada que a 1ª rodada mostrou (fundo agora é a pessoa já reenquadrada) |
| "Escritório atrás de mim" | cenário licenciado, recorte, sombra | `trocar_cenario escritorio-lounge` (CC0), 47 s, US$ 0,18; quadro `c06_depois_17.68.jpg` com cenário + tela dividida; o agente apontou o recorte falhando no blazer preto sobre fundo escuro (limite do modelo de recorte — pendência) |
| Folhas lado a lado refeitas (9 modelos × 1,2 / 4,0 / 7,6 / 11,6 / 16,0 s) | nenhum cartão, título, manchete, contador ou checklist tocando o rosto | `_relatorios/modelos-2026-10-12/` (antes: `modelos-2026-10-11-antes-layout/`). Olhados à mão os 45 quadros: todo elemento na faixa de cima, pessoa embaixo com o rosto inteiro, legenda na divisa; no Notícia Urgente a 1,2 s (faixa de 50 % + rosto a 84 % da largura) a legenda assenta na linha do cabelo, acima da caixa do rosto |
| Queda de conexão depois das ferramentas | lista o que valeu | teste `test_queda_depois_das_ferramentas_lista_o_que_ja_foi_aplicado` |
| Cache da fila | motion vira `ok` mesmo com acerto em ms | `prova_corrida`: 3 motions com props em cache → disco e contexto `ok` (antes: `fila` para sempre); teste falha no código antigo |

Bateria final: Python **757 passed** (bateria completa, 67 s), Vitest **247**, Playwright **17**, lint **0 erros**, build ok. Custo total da aceitação com API real: US$ 2,09 nos 6 comandos + US$ 0,75 na repetição do comando 5 (US$ 2,84).

Rodadas reais anteriores (interrompidas por defeitos que elas mesmas
revelaram, todos corrigidos): 1ª — transição e certificado; 2ª — fundo preto
com camada atrás; 3ª — cache da fila e "atrás" ilegível; cada uma está em
`_tmp/base_etapa4/relatorio-rodada*` até a limpeza.

## Pendência

- A troca de enquadramento da tela dividida é um **corte seco** em render e
  preview (as referências cortam; um fundido da pessoa reenquadrada exigiria dois
  vídeos no preview). A animação de 0,3 s é a do elemento. `dividir.fundir`
  existe para quem quiser o fade da faixa.
- Render do Remotion falhou uma vez sob carga (`juridico` do Reels Dinâmico na
  folha: "FFmpeg quit ... while piping frame 46", com outra fila rodando ao
  mesmo tempo); a fila marca `falhou` e a exportação avisa. Não reproduziu
  isolado.
- `card_noticia` variante `print` sem imagem mostra o placeholder (a sheet
  usa a manchete sem print; o agente passa a imagem baixada).
- Duas camadas de legenda e risco animado da legenda continuam para etapa
  própria.
- Recorte da pessoa (U2NETP, CPU) confunde roupa preta com fundo escuro:
  no cenário "escritório lounge" o agente viu o blazer sumir em dois quadros.
  É limite do modelo de recorte; a saída é outro modelo ou GPU (etapa própria).
- Com faixa de cima de 50 % e rosto a 84 % da largura, a legenda na divisa
  assenta na linha do cabelo (acima da caixa do rosto, nunca sobre ele).
- Bases de teste (`_tmp/base_etapa4`, `_tmp/base_modelos`) apagadas no fim;
  worktrees `D:\VOX-wt-a/b/c` removidos.
- **Incidente na limpeza (12/10, depois do commit):** os worktrees tinham
  junções para `_python`, `_ffmpeg`, `_modelos`, `node_modules`,
  `_remotion/site` e `_referencias` de `D:\VOX-VIDEOS`; o `rm -rf` seguiu as
  junções e esvaziou os originais. Nada rastreado pelo git nem a base da
  cliente (`D:\VOX Videos`) foi tocado. Reconstruído pelos passos da própria
  esteira (Python 3.12.10 embutido + requirements, FFmpeg 8.0, YuNet, pesos
  do recorte, `npm ci`, site do Remotion) e a bateria rodada de novo. Os 4
  vídeos de referência foram recopiados da origem; a **análise deles
  (`_referencias/analise`) se perdeu** — o que ela decidiu está em
  `ARQUITETURA.md`, nos presets e no `_referencias/README.md` novo; refazê-la
  é uma sessão própria. Lição registrada: nunca `rm -rf` em worktree.
- **Esteira (duas causas, lidas pelo log da Actions):** (1) o YuNet vinha
  do `raw.githubusercontent`, que entrega o ponteiro LFS (131 bytes) e
  derrubava a v1.1.0 e a 1ª v1.2.0; passou para `media.githubusercontent`
  (`570d347`). (2) Em "Montar o pacote" o `conferir.py` de dentro do pacote
  acusou `ModuleNotFoundError: pywintypes`: o `mcp` (Claude Agent SDK)
  importa `pywintypes` na carga e o pywin32 só entra no `sys.path` pelo
  `pywin32.pth`, que o `empacotar.py` cortava com todos os `.pth`. Agora só
  saem os `.pth` de pacote cortado; reproduzido e provado localmente, teste
  que falha no código antigo (`678ddcc`, v1.2.1). (3) Com o pacote montado,
  o teste de fumaça da esteira chamava `/auto` numa instalação limpa, que
  agora recusa com 409 (Remotion obrigatório): o teste passou a provar a
  trava, instalar o Remotion antes e só então editar no automático
  (`18936bb`, **v1.2.2**, mesmo conteúdo da 1.2.0). Release publicada:
  <https://github.com/leonardoribeirodearaujo264-png/vox-videos-releases/releases/tag/v1.2.2>
  (`VOX-Videos-Setup-1.2.2.exe`, 682 MB, com `.sha256`).

## Checklist de 5 minutos

1. Abra o VOX numa base nova (ou apague `Remotion/` da sua base): a tela de
   termos do Remotion aparece; "Instalar depois" deixa a edição automática e
   a aba Modelos com "Instalar agora" e o resto funcionando. "Instalar
   agora" leva ~2 min e ~450 MB.
2. Abra o Vídeo saidinha, aba Modelos, aplique **Notícia Urgente**: o título
   URGENTE entra nos 2,5 s iniciais como motion (não PNG).
3. No chat Rápido: "coloca um cartão com a manchete do G1 sobre a saidinha
   de outubro" (ou pelo Editar com IA, que confere a fonte): o cartão entra
   em **tela dividida** — você vai para a faixa de baixo, a legenda para a
   divisa, o @ some nesse trecho; no preview e no MP4 exportado igual.
4. Selecione o cartão e tente "Atrás da pessoa" no painel: recusa com
   motivo. Peça "título URGENTE atrás da minha cabeça": aceita (uma palavra,
   gigante).
5. Aba Fundo → modo **Cenário**: escolha "estante-juridica"; o preview mostra
   o cenário com sombra de contato; exporte 10 s e compare.
6. Peça ao Editar com IA "confere o quadro aos 7 s": se algo cruzar o rosto,
   a resposta é REPROVADO com a imagem; o agente corrige antes de dar pronto.


## Adendo 8 (2026-10-12): qualidade de verdade, agente conversacional e a proposta do redesenho

### Causa

Os seis prints da cliente mostravam quatro coisas, e nenhuma era "o preview
está lento":

1. **Preview travando / tela preta com um retângulo branco.** Duas causas
   somadas. (a) `Preview.jsx` mandava o `<video>` de volta ao `tempoAtual`
   do estado React sempre que a diferença passava de 0,25 s; com cenário
   ligado o estado chega atrasado e o vídeo era buscado para trás a cada
   render: medido 11 saltos para trás em 6 s, o vídeo andando 2,4 s em 5,7 s
   de relógio. (b) O agente tinha respondido "põe a notícia atrás de mim" com
   `trocar_cenario(manchete_*.png)`: o card virou o cenário (o retângulo
   branco) e, na máquina dela, a máscara do recorte veio vazia (a GPU
   "carrega" e devolve zero sem erro), então a pessoa sumia.
2. **Cortes visíveis.** As seis emendas do projeto estavam em respiros de
   0,17–0,40 s dentro da frase ("Você, [0,36 s] que tem", "regime, [0,40 s]
   veja"), com 0,09 s de folga e o mesmo enquadramento dos dois lados. E o
   detector de silêncio não acha nada neste áudio (ruído de fundo acima de
   −25 dB), então o agente cortou pelas pausas da transcrição na mão.
3. **Configuração lenta.** `remotion.estado()` somava os 12 mil arquivos da
   pasta do Remotion a cada `/api/config`: 1,6 s só nisso (medido 1,8–2,4 s
   por abertura).
4. **Janela preta "claude".** O SDK abre a CLI sem `CREATE_NO_WINDOW`; sob
   `pythonw.exe` cada filho ganha um console. Em desenvolvimento ninguém
   vê, porque `python.exe` já tem console.

5. **Exportação com tela dividida nunca terminava** (achado pelo teste de
   uso real, não pelos prints): a faixa de cima nasce de uma fonte `color`
   do ffmpeg, que é infinita; sem duração, o vídeo de saída não acaba e o
   `-shortest` não salva. Medido: 37 min e 160 MB para um vídeo de 35 s,
   ainda rodando (frame 8403 aos 4m40s de saída na replay). É da Etapa 4; o
   teste da esteira exporta sem divisão e por isso não viu.

E o agente recusava coisas que as ferramentas fazem ("modo caixa no @ com
fundo vermelho" é `ajustar_camada(id="marca", estilo="caixa",
cor_fundo="vermelho")`), perguntava o tamanho do silêncio toda vez, e não
tinha como mostrar resultados de pesquisa, tirar print de manchete, mostrar
como ficou nem receber uma imagem arrastada.

### Alteração

**Parte 1, qualidade**
- `frontend/src/relogio.js`: o Preview anota os tempos que o vídeo reportou;
  um `tempoAtual` que veio do vídeo nunca vira busca. `Palco.jsx`:
  `fundoPalco` memorizado, `try/catch` no compositor (volta o vídeo cru com a
  frase), `decidirRecorte` (máscara vazia nos 30 primeiros quadros → CPU →
  vídeo cru + aviso), e o zoom aplicado no canvas com a mesma conta do
  `zoompan` (preview = MP4 com cenário).
- Cortes invisíveis: `motor/emendas.py` ↔ `frontend/src/emendas.js`
  (`casos/emendas.json`, 18 casos): emenda sempre entre palavras com folga,
  respiro de frase fica, remoção com fala dentro é respeitada, toco mudo
  < 0,5 s some, a remoção só encolhe. Intensidades leve/normal/agressiva
  (seletor nos painéis Áudio e Edição automática; `intensidade` em
  `cortar_silencios`). Pausas da transcrição entram como candidatas junto
  com o áudio (`silencios_com_transcricao`). Zoom alternado 1,07 nos blocos
  ímpares (`auto.zoom_alternado`, ligado por padrão), seco, nos dois
  pipelines e no preview.
- `cenarios.nao_serve_de_cenario`: manchete, card, print e motion são
  recusados como cenário, com a ferramenta certa na frase.
- `remotion.tamanho_mb_em_cache()`: medição em thread, 10 min de validade,
  invalidada ao instalar/podar; aquecida no startup.
- `backend/agente/sem_janela.py`: `anyio.open_process` embrulhado com
  `CREATE_NO_WINDOW` no import de `sessao`.
- Esc fecha qualquer modal (`App.FecharComEsc`).
- `dividir.py`: as fontes `color` da faixa ganham `d=duração+1` e o overlay
  da faixa `shortest=1`; a replay do mesmo filtergraph acabou em 18,8 s.

**Parte 2, agente conversacional**
- Prompts (`_agente/PROMPT.md`, `prompt.SISTEMA_CHAT`): conversa ≠ edição
  (pergunta responde sem editar e termina com "quer que eu faça?"), pergunta
  só quando ambíguo de verdade, "nada é não dá" dentro das ferramentas,
  cortes invisíveis, pesquisa com cards, print com moldura, imagem como
  cenário, "joga para a direita" encolhe e move sem perguntar. Segurança e
  regras visuais ficaram como a cliente escreveu.
- `mostrar_resultados`: cards numerados (miniatura og:image, título, veículo,
  data, link, botão "usar"); `print_manchete`: chrome-headless-shell do
  Remotion via CDP (Node 24, `_agente/print_pagina.mjs`), recorta o bloco do
  h1 sem anúncios, grava em midia/ com manifesto; quadro automático no chat
  depois de cada mudança visual (`agente/miniaturas.py`); imagem arrastada,
  colada ou escolhida no chat entra em midia/ e vai no pedido; markdown
  mínimo (negrito, links, listas) no chat; histórico guarda cards e quadros e
  a sessão do SDK é retomada ao reabrir o projeto.

### Validação

Medido antes/depois (projeto da cliente copiado para `_tmp/base_qualidade`):

| | antes | depois |
|---|---|---|
| buscas no `<video>` em 6 s de reprodução com cenário | 12 (11 para trás) | 3 (2 são os cortes) |
| `/api/config` | 1,8–2,4 s | 25 ms frio, 18 ms quente |
| emendas do projeto em respiro de frase | 6 de 6 | normal: 0; agressiva: 2, com folga 0,07–0,09 s |
| print da manchete (ND+) | não existia | 7,2 s, 667×400, título + subtítulo + data, sem anúncio |

Teste de uso real (`frontend/e2e-real/uso-real.spec.js`, app de verdade,
API de verdade, `_relatorios/uso-real-2026-10-12/`, prints + `log.txt`):
importar o vídeo (2,0 min com Fazer tudo); tocar o preview inteiro: 35,5 s
de relógio para 35,4 s de vídeo, 1 busca para 1 corte, 0 amostras escuras
de 71, 0 paradas; as 7 conversas com a API real, sem nenhum erro no chat:
(1) sugestões sem editar, (2) 8 cards de notícias, (3) "usa a segunda" →
card ND+ de 5,8 a 10 s no trecho "começa o período", (4) print com moldura
(`print_f9b8e48d.png`, `card_noticia/print`), (5) aumenta 20 % → diminui
15 % → "joga para a direita" (explicou que não cabia e ofereceu encolher;
7 quadros de "como ficou" no chat), (6) foto do Fórum de Niterói
(Wikimedia Commons, Estela Neto, CC BY-SA 4.0, no manifesto) como cenário,
(7) depois de fechar e reabrir o projeto, a explicação do tempo cita a
transcrição (5,8 s "começa o período"). Três modelos aplicados (Jurídico
premium, Notícia urgente, Minimalista) com o card e as divisões certas;
Configuração abre em 311–338 ms e fecha com Esc; Editar com IA entra e sai
com o vídeo visível. Exportação depois da correção da faixa: 3,9 min de ponta a ponta, `final.mp4` de 35,37 s, 1080×1920 H.264/AAC, 50 MB, com o card da notícia na tela dividida aos 8 s (`final-8s.png`).

Bateria: Python 799 passados e 9 pulados (28 testes novos: emendas, cortes invisíveis na rota e na ferramenta, janela do agente, Configuração rápida, card ≠ cenário, pesquisa/print/quadro, conversa), Vitest 285 (emendas, relógio, recorte, zoom alternado, markdown), oxlint 29 avisos (28 antes, nenhum erro).

### Pendência

- **Parte 3 (redesenho)** espera a aprovação da tela estática
  `_relatorios/redesenho-2026-10-12/proposta.html`; nada dela foi
  implementado além do Esc nos modais.
- "Joga para a direita" num card de 80 % de largura: o agente explicou e
  ofereceu encolher em vez de fazer; o prompt agora manda encolher e mover
  na mesma chamada, mas isso ainda não foi medido com a API real.
- A versão "1.2.2 pela esteira" já existe publicada (v1.2.2, 12/10); a
  próxima tag será **v1.2.3**, só depois da Parte 3 aprovada e aplicada.
- Tela dividida com o card no tamanho máximo: a borda de cima do card sai
  da faixa (o próprio agente viu e reduziu); vale um teto de altura do card
  por faixa.

### Checklist de 5 minutos

1. Abra o Vídeo saidinha, aba Fundo → Cenário → Escritório lounge: a pessoa
   aparece recortada sobre o escritório, e dar play não trava nem volta.
2. Aba Áudio → Remover silêncios → Intensidade "Agressiva" → Medir: só as
   pausas longas saem, nenhuma emenda cai no meio de palavra; dê play e
   ouça as emendas.
3. Engrenagem: a Configuração abre na hora; Esc fecha.
4. Editar com IA: "Oi, o que dá pra melhorar nesse vídeo?" (só sugestões);
   "Pesquisa notícias sobre a saidinha de outubro de 2026 e me mostra"
   (cards numerados com miniatura); "Usa a segunda e coloca quando eu falar
   disso"; "Tira um print da manchete e põe com moldura"; veja o quadro
   "como ficou" aparecer no chat.
5. Arraste uma foto para o chat e peça "coloca atrás de mim"; feche e
   reabra o projeto e pergunte "por que você colocou a notícia nesse tempo?".
