# Novo motor do "Editar com IA": agente independente na pasta do projeto

Plano de 12/10/2026, a partir do pedido "[VOX] Novo motor do Editar com IA".
A 1.2.3 está segurada; nada vai para cliente antes da aprovação.

## 0. Skills de edição que a cliente usa no Claude Code

| skill | para que serve | origem | licença | entra no VOX? |
|---|---|---|---|---|
| `video-editor-pro` | editor profissional: análise, transcrição, EDL, cortes em fronteira de palavra, legenda, motion, QC | feita nesta máquina (sua) | sua | **sim**, adaptada ao ambiente do VOX |
| helpers `video-agent/bin` (probe, audio_analyze, captions, caption_styles, reframe, qc, watermark…) | ferramentas que a `video-editor-pro` chama | feitos nesta máquina (seus) | seus | **sim**, a maioria já está no motor do VOX |
| `video-use` (helpers render, pack_transcripts, grade, timeline_view) | montagem por EDL, legenda na timeline de saída | github.com/browser-use/video-use | MIT | **sim**, com o aviso de licença |
| `talking-head-recut` | cards gráficos sobre vídeo de pessoa falando | HeyGen HyperFrames + vtake-skills | Apache-2.0 + MIT | licença permite; **fica fora nesta versão**: depende do CLI do HyperFrames (npx), que o VOX não traz |
| `embedded-captions`, `motion-graphics`, `general-video`, `hyperframes*` | legendas embutidas, motion graphics, composição HyperFrames | github.com/heygen-com/hyperframes | Apache-2.0 | idem: licença permite, mas dependem do CLI do HyperFrames |
| `media-use`, `faceless-explainer`, `music-to-video`, `product-launch-video`, `slideshow` | mídia do catálogo HeyGen, vídeos sem pessoa | heygen-com/hyperframes | Apache-2.0 | **não**: exigem login na HeyGen ou não servem para vídeo de pessoa falando |
| `remotion-best-practices`, `remotion-captions`, `remotion-create`, `remotion-render` | conhecimento de Remotion | github.com/remotion-dev/skills | **sem arquivo de licença** (todos os direitos reservados) | **não pode ser redistribuída**; o VOX escreve o próprio guia de Remotion |
| `gsap-core` | animação GSAP | GreenSock | MIT | não se aplica (o motion do VOX é Remotion) |

Motion no VOX continua pelo **Remotion que o próprio usuário instala** (já
existe, com aceite de licença). Se a cliente quiser o HyperFrames, é preciso
empacotar o CLI dele (Apache-2.0, Node) no instalador: decisão dela.

## 1. Arquitetura

```
<projeto>/_agente/trabalho/
  entrada/        video.<ext> (link físico ou cópia) + transcricao.json (palavras com tempo)
  assets/         imagens, prints, notícias + fontes.json
  scripts/        o que o agente escreve (Python, ffmpeg, composições Remotion)
  previas/        quadros JPG e prévias baixas
  versoes/vN/     final.mp4, sem_legenda.mp4, legenda.ass, legenda.srt, edicao.json
  eventos.jsonl   passo a passo, para a tela
```

- **Kit do VOX** (`_agente/kit/`, comando `vox`): os helpers que a
  `video-editor-pro` usa, com o motor do VOX por baixo: `probe`, `audio`,
  `transcrever`, `quadro`, `legenda`, `recorte`, `motion` (Remotion do
  usuário), `print`, `baixar`, `qc`, `evento`, `versao`. Mais os helpers do
  video-use.
- **Skills e guia** em `_agente/.claude/skills/`: `video-editor-pro`
  adaptada (automático sem esperar aprovação), guia de edição profissional do
  VOX, guia de Remotion próprio e os 9 modelos convertidos em **guias de
  estilo** em texto.
- **Sessão** (`backend/agente/sessao.py`): Claude Agent SDK com Bash, Read,
  Write, Edit, Glob, Grep, WebSearch, WebFetch, Skill e Task; `cwd` na pasta
  de trabalho; `PATH` só com os programas do VOX; sem as ferramentas MCP do
  app.
- **Segurança** (`backend/agente/guarda.py`): hook PreToolUse que analisa
  caminhos de Read/Write/Edit/Glob/Grep e o texto de cada comando Bash
  (caminho fora da pasta, apagar fora, instalar, registro, desligar,
  credenciais, rede só pelo `vox baixar`); limite de disco e de tempo por
  rodada; Parar mata a árvore inteira de processos; sem janela de console.
- **Tela**: o chat "Editar com IA" vira a conversa com esse agente; um painel
  ao vivo lê `eventos.jsonl` e `previas/`; o preview toca a versão; a
  timeline mostra cortes e camadas do `edicao.json`; seletor de versões;
  "Ajustar à mão" cria a edição manual a partir da versão (vídeo sem legenda
  como base, legenda como camada). O chat "Rápido" sai.

## 2. Riscos já conhecidos

- **Bash no Windows**: o Claude Code usa o Git Bash. Na máquina da cliente
  pode não existir; se o SDK não aceitar outro shell, o VOX precisa levar um
  bash portátil (MinGit, GPLv2, redistribuível).
- Custo e tempo: um agente que escreve scripts e olha quadros gasta mais que
  as ferramentas prontas. Será medido (35 s e 5 min).

## 3. Ordem

1. Pasta de trabalho, kit `vox`, guia e skills.
2. Sessão nova + guarda + limites + Parar.
3. Tela ao vivo, versões, Ajustar à mão, remover o Rápido.
4. Aceitação: o mesmo pedido no Claude Code e no VOX, lado a lado; ajustes
   pelo chat; manual; segurança; tempo e custo.
