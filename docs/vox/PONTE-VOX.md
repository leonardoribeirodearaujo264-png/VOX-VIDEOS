# Ponte Vox: como os agentes mostram cada edição no preview

Os agentes nunca editam `project.json` à mão. Toda mudança passa pelas ferramentas do Vox,
e cada passo termina com um **sync** que atualiza o Vox aberto no navegador do Claude.

## As ferramentas

O servidor MCP `vox` (registrado em `.mcp.json`, arquivo `tools/vox/mcp.mjs`) oferece:

| Ferramenta | O que faz |
|---|---|
| `new_project` | cria `projects/<nome>/project.json` (formato 9:16 por padrão) |
| `status` | resumo do projeto: clipes, cortes, música, B-roll, zooms, legendas, créditos, uploads pendentes |
| `add_clip` | vídeo ou foto no vídeo principal |
| `trim_clip` | apara (in/out), volume, enquadramento |
| `cut_silences` | tira trechos em segundos **do arquivo** (o que a análise e o auto-editor dão) |
| `cut_range` | tira um trecho em segundos **do vídeo final** |
| `set_transition` | transição de entrada de um clipe (fade, slide, zoom, wipe) |
| `move_clip`, `remove_clip` | ordem e remoção de clipes |
| `add_music`, `set_music` | música com licença registrada; volume em dB relativo à voz (padrão -18 dB) |
| `add_broll` | B-roll por cima da fala, sem som |
| `add_zoom` | zoom punch-in |
| `add_text` | gancho, CTA, títulos |
| `add_3d`, `search_3d` | modelo .glb (gira em 3D) ou elemento da biblioteca 3D do Vox |
| `add_captions`, `set_captions` | legendas palavra por palavra (presets hormozi, mrbeast, clean, karaoke, box) |
| `remove`, `set_format` | remoções e formato |
| `prepare_uploads`, `set_asset` | prepara arquivos para o upload e registra o id que o Vox devolveu |
| `pull` | traz de volta o que a pessoa mudou à mão no Vox |
| `request_export` | o Vox destaca o botão Exportar para a pessoa baixar o MP4 |
| `sync` | gera o documento que vai para o Vox |

Sem o servidor MCP carregado (por exemplo, numa sessão que começou antes do `.mcp.json`),
as mesmas ferramentas funcionam pela linha de comando:

```bash
node tools/vox/vox.mjs list
node tools/vox/vox.mjs add_zoom '{"project":"cliente-x","start":2.3,"end":3.4,"scale":1.25}'
```

## O ciclo de cada passo

1. **Antes de editar**, se o Vox pode ter sido mexido à mão: `db_get` do documento
   `projects/<pid>` (slug do Vox, `as_file: true`) e `pull` com esse arquivo. Guarde a `version`.
2. **Edite** com as ferramentas acima.
3. **Arquivos novos** (vídeo, música, B-roll, .glb): `prepare_uploads`, depois `upload_asset`
   (conector claude-artifacts, slug do Vox) com cada `enviar` usando `nome_no_upload` como nome,
   depois `set_asset` com o `opaque_id` devolvido. O Vox só guarda mp4, webm, jpg, png, webp,
   gif e glb, até 32 MB: por isso música vira .mp4 só com áudio.
4. **Sync**: rode `sync` e escreva o resultado com `db_write`:
   `{ slug, ops: [{ op: "set", path, data, ifVersion }] }` (ou `op: "merge"` só com os campos
   que mudaram, mais `rev`, `by` e `updated`, para economizar). `ifVersion` é a versão da última
   leitura ou escrita desse documento; omita só na primeira escrita do projeto. Se vier conflito,
   faça `db_get`, `pull`, refaça a edição e escreva de novo.
5. **Conte na conversa** o que mudou, em uma ou duas frases, para a pessoa olhar o preview.

O slug do Vox Studio fica em `project.json` (`artifact`) e vem de `VOX_ARTIFACT`
(padrão: `07ff3f4e-24bc-4901-b402-0d5d2dcebaf1`). Na primeira vez, a pessoa abre o projeto
pela tela inicial do Vox (botão Projetos). Depois disso, cada sync aparece ao vivo.

## Exportar

O MP4 é gerado no navegador, pelo botão **Exportar** do Vox (o navegador exige o clique da
pessoa para baixar). Quando a pessoa disser que quer exportar, rode `request_export` e `sync`:
o Vox avisa e destaca o botão.
