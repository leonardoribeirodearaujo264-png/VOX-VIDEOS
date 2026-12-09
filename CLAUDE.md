# Vox

Editor de vídeo que roda dentro do Claude (Vox Studio, `apps/claude-studio`) com agentes que editam
por ferramentas e mostram cada mudança no preview ao vivo. A pessoa conversa só com você.

## Fluxo padrão: "edita pra viralizar"

Quando a pessoa mandar um vídeo e pedir para editar (ou "edita pra viralizar"):

1. **Analista** (agente `analista`, skill vox-analise): analisa o vídeo e devolve o plano
   numerado com timestamps. Mostre o plano na conversa.
2. **Espere a aprovação.** Não edite nada antes de a pessoa dizer que pode (ou o que mudar).
3. Aplique o plano aprovado **em sequência**, um agente por vez, passando a versão do documento
   do Vox de um para o outro:
   1. `editor` (vox-edicao): cortes, gancho, zooms, transições, CTA;
   2. `midia` (vox-midia): música e B-roll de licença livre;
   3. `legendas` (vox-legendas-virais): legendas no preset escolhido.
4. **A cada passo**, diga na conversa em uma ou duas frases o que mudou, para a pessoa ver no
   preview do Vox aberto no navegador.
5. **No final**, pergunte se exporta o MP4. Se sim: `request_export` + `sync` + `db_write`, e
   explique que o download começa no botão Exportar do Vox.

## Regras

- Edição só pelas ferramentas do Vox (servidor MCP `vox` em `.mcp.json`, ou
  `node tools/vox/vox.mjs`). Nunca edite `projects/*/project.json` à mão.
- Como mostrar no Vox (uploads, sync, db_write, versões): `docs/vox/PONTE-VOX.md`.
- Mídia só de licença livre; nada de música comercial nem vídeo de outros criadores.
- Primeira vez na máquina: `npm run setup` (FFmpeg, whisper.cpp medium, PySceneDetect,
  auto-editor, yt-dlp). Chaves no `.env` (veja `.env.example`).
- Fale com a pessoa em português; o vídeo pode ser em inglês (cliente dos EUA).
