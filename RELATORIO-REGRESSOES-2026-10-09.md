# VOX Videos — regressões de 09/10/2026: relatório de integração

Estado: **tudo integrado na `main` (`3446e4b`)**, nada publicado, nada enviado.
Instalador e release continuam parados, como você mandou.

Suíte na árvore final: **Python 415 · vitest 148 · Playwright 6/6 · smoke ponta a ponta PASSOU.**
Passada manual feita num vídeo novo (65 s, fala sintetizada em português com pausas),
em base isolada (`VOX_DIR_BASE`), sem tocar em `D:\VOX Videos\Projetos`.

---

## Os 5 sintomas que você relatou

| # | Sintoma | Causa raiz | Onde | Prova |
|---|---|---|---|---|
| 1 | Legenda travada em "Oi pessoal" | Duas causas: o proxy ficou na pasta antiga depois do `aab5347` (preview sem vídeo) **e** o `Preview.jsx` não acompanhava `video.currentTime` | eu (`derivados()`), C | Playwright mede a legenda em 12 pontos: `Oi pessoal tudo bem → hoje eu vou mostrar → uma coisa muito importante` |
| 2 | Chat IA não executa, não edita, não pergunta | `gravar_historico` estourava em toda chamada (bug meu em `72db6fb`); bloco `thinking` vazio ia ao disco e a API recusava o pedido seguinte; `sanear()` cortava o `tool_use` da pausa do navegador | eu, B | 7 pedidos ao vivo, todos com efeito no `project.json`; pergunta quando é ambíguo ("tira o trecho onde eu gaguejo" → 3 candidatos com tempos) |
| 3 | Edição automática não funciona | A rota **media** os blocos e não **aplicava**: timeline dizia 23,2 s e o MP4 saía com 15,7 s | E | "Fazer tudo" no vídeo novo: 12 cortes, contador 0:47 (de 1:04), 96 palavras, CC com blocos |
| 4 | Elementos não entram no vídeo | `grafo.py` posicionava em tempo da **fonte** num filtro que roda em tempo da **saída**: tudo depois de ~15,7 s numa timeline de 23,2 s não existia no arquivo; descartes silenciosos | E | 5 itens medidos no MP4 com desvio ≤ 0,2 s; elemento inválido agora **falha o export com mensagem** |
| 5 | Apagar não apaga | Rota apagava só a pasta; cache ficava; `ignore_errors` mentia | eu | 14 caches órfãos achados; rota apaga os dois e devolve 409 se falhar |

## Achados além dos 5 (corrigidos)

- **Legenda na régua errada no export** (achado do E): o ASS era gerado em tempo da fonte e queimado no vídeo já cortado — atrasava a cada corte e os últimos ~4 s ficavam sem texto. Um mecanismo só (`tempo.remapear_palavras` + `ass_do_projeto(blocos=…)`), prévias incluídas. Medido pelo E: **35/35 palavras** batendo com o áudio ouvido no MP4 final.
- **Vídeo de 30 min** (D): a IA truncava em 1500 palavras — **53 % do vídeo nunca era analisado**, em silêncio; transcrição numa tacada (barra parada em 20 % por minutos, sem cancelar). Agora blocos de 3 min com retomada, cancelamento, barra viva; IA em trechos de 7 min. Medido: cancelado a 31 % para em 17 s; retomada 105 s vs 256 s do zero.
- **"Deixa a legenda maior"** não tinha como: a ferramenta do chat não expunha `tamanho`. Exposto.
- **"Desfaz o último" desfazia uma ferramenta, não o pedido** (4 zooms → tirava 1). Três causas em cadeia na pilha de desfazer do backend (sem rodada; `update` não removia chave acrescentada; `None` ≠ ausente) e uma quarta descoberta ao vivo (regravação pela tela quebrava a detecção por igualdade). Semântica final: volta o **último pedido do chat**; edições do mouse em campos não tocados ficam. Provado ao vivo: `auto, elementos, formato` voltaram exatamente.
- **Gerador de chaves** não rodava com o Python empacotado (`._pth`); o smoke do CI depende dele.
- Chat mostrava o JSON cru do `ler_timeline` para a pessoa.
- Fixture do e2e (`proxy-teste.mp4`) escondida pelo `.gitignore` de `*.mp4`; `aplicarDoChat` declarado duas vezes pelo merge B+C (vitest não compila o `App.jsx`, só o build pegou).

## Por agente — Causa / Alteração / Validação

**A — chat que obedece o prompt.** Ferramentas respondiam "feito" sem mexer; zoom por trecho em tempo da fonte. Cada ferramenta devolve o patch aplicado; `expressao_zoom` converte para tempo da saída. 42 testes + os 7 prompts ao vivo.

**B — edição ao vivo.** Backend só emitia o nome cru da ferramenta; não existia cancelar; cada ferramenta era um Ctrl+Z; `disabled` no textarea jogava o foco no `body` (Espaço/`s`/Backspace iam para a timeline). Eventos `rodada/etapa/acao/cancelado`, rótulos em português, patch sem recarregar o preview, botão Parar, uma rodada = um desfazer, `readOnly`. 22 testes Python + 25 JS; medido no navegador: `src` do `<video>` idêntico do começo ao fim, foco sempre no textarea.

**C — tela preta.** Atalhos globais disparavam com o foco num campo de texto; Ctrl+Z até o fundo da pilha restaurava um estado sem proxy; legenda não acompanhava o tempo. `digitando()`, `doServidor()` no histórico, `aplicarDoChat` (projeto inteiro substitui, patch funde). Suíte Playwright com 6 cenários.

**D — 30 minutos.** Cinco defeitos (truncamento, transcrição numa tacada, `rglob` pegando bloco parcial, silêncio síncrono sem cache, proxy escrito no lugar). 30 testes; tabela antes/depois em 5 min; 30 min extrapolado (nenhuma versão completou nesta máquina dentro do tempo; logs em `D:\VOX-worktrees\D-longo\_tmp`).

**E — automática e elementos.** Descrito acima. 24 testes; `smoke.py` corrigido (gravava o elemento com esquema errado e dizia ok).

## Checklist manual de 5 minutos (para você)

1. Abrir o app, importar um vídeo curto → o proxy aparece; tocar → a legenda **anda**.
2. **Fazer tudo** → timeline com clipes separados e buracos, contador **menor** que a duração original, trilha CC com blocos.
3. Chat: *"edita esse vídeo no automático"* → linha de status viva, ações em português, preview **não recarrega**; depois *"desfaz o último"* → volta tudo daquele pedido.
4. Digitar um parágrafo no chat **sem mandar** → preview continua, vídeo não anda.
5. Aba Elementos: pôr um ícone **no último terço** do vídeo → aparece no preview; **Exportar** → aparece no MP4 no tempo certo e a legenda bate com a fala **até o fim**.
6. Apagar um projeto → pasta e cache somem.
7. Vídeo de 10+ min: a barra anda a cada ~3 min; **Cancelar** para; reabrir **retoma**.

## Pendências (decisão sua)

- **Segurança:** revogar o token do GitHub que veio na sua mensagem; criar o secret `VOX_SEGREDO_LICENCA`; autorizar o `git push`.
- **Frontend ainda não usa o que o D entregou** (`api.js` é meu): `/proxy/tarefa`, `/silencios/tarefa`, `POST /api/tarefas/{id}/cancelar`, `transcricao_pendente` ("retomar de 50 %"), estado `cancelado` em `tarefas.py`. Hoje o backend cancela; a tela ainda não tem o botão para proxy/silêncio/transcrição.
- `ia/editar` continua síncrono; num vídeo longo são 5 chamadas — deveria virar tarefa.
- Janela de 700 ms em `_ctx_chat` (apontada pelo B): corte feito no navegador pode ser regravado atrasado se o modelo chamar outra ferramenta logo em seguida; a tela fica certa, o disco se corrige no salvamento seguinte.
- `gravar_historico` ainda tem `except OSError: pass` (engole erro de disco).
- Custo de IA no vídeo longo: `cache_control` no bloco de sistema em `ia.py` cortaria ~10 % das chamadas repetidas.
- Lint: 10 avisos pré-existentes no `App.jsx` (os mesmos de antes).
- Limpeza: worktrees em `D:\VOX-worktrees` (A–E) podem ser removidos; `D-longo\_tmp` tem 3 GB (vídeo de 30 min + logs das medições).
- Instalador, README (repo agora privado) e VM limpa: parados até você liberar.
