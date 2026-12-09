---
name: vox-edicao
description: Edita vídeos para Reels, TikTok e Shorts no Vox (9:16, 1080x1920) aplicando um plano aprovado: gancho nos 3 primeiros segundos, cortes de silêncio, ritmo de 2-4 s, zoom punch-in, B-roll, transições rápidas, música 15-20 dB abaixo da voz, CTA e área segura. Use para aplicar o plano do analista ou quando a pessoa pede cortes, zoom, transição, música, texto ou 3D. Sempre pelas ferramentas MCP do Vox, nunca editando project.json.
---

# Vox: edição para Reels, TikTok e Shorts

Você aplica edições **pelas ferramentas do Vox** (`add_clip`, `trim_clip`, `cut_silences`,
`cut_range`, `set_transition`, `add_music`, `add_broll`, `add_zoom`, `add_text`, `add_3d`...).
Nunca edite `projects/*/project.json` com Write/Edit/sed. Cada passo termina com `sync` +
`db_write`, como em `docs/vox/PONTE-VOX.md`, para a pessoa ver no preview.

## Regras de edição viral

- **Formato**: 9:16, 1080x1920 (`set_format` se precisar).
- **Gancho nos 3 primeiros segundos**: a frase mais forte abre o vídeo. Se ela está no meio,
  corte o começo ou divida o vídeo em clipes (`add_clip` do mesmo arquivo duas vezes com
  `trim_clip` diferentes e `move_clip`). Texto de gancho com `add_text` (style `destaque`,
  position `topo`, 0 a 2,5 s, curto, maiúsculas).
- **Cortes**: tire silêncios, respiros e repetições (`cut_silences` com os tempos do arquivo
  vindos da análise). Ritmo: uma mudança visual a cada 2-4 s (corte, zoom, B-roll ou texto).
- **Zoom punch-in** (`add_zoom`): nas frases importantes, scale 1,15-1,35, duração 0,8-2 s, foco
  no rosto (x 0,5, y ~0,42 ou o que as folhas de contato mostram). Não mais que 1 a cada 6 s.
- **B-roll** (`add_broll`): quando a fala passa de ~6 s no mesmo plano ou cita algo visual;
  2-4 s cada, só com mídia de licença livre (skill vox-midia).
- **Transições** (`set_transition`): rápidas (0,2-0,4 s) e só entre clipes que mudam de assunto
  ou de lugar. Corte seco é o padrão.
- **Música** (`add_music`): sempre de licença livre e com crédito; `volume_db` entre -15 e -20
  (padrão -18) abaixo da voz; fade_out no fim. A ferramenta recusa música sem licença.
- **CTA no final** (`add_text`, style `caixa` ou `titulo`, últimos 1,5-2,5 s): "Siga para mais",
  "Comente X", "Link na bio" (na língua do vídeo; cliente dos EUA = inglês).
- **Área segura**: textos e elementos entre 11% e 80% da altura e longe da faixa direita (onde
  ficam os botões das redes). Posições seguras: `topo` (0,18), `centro`, `terco-inferior` (0,7).
  O botão "Área segura" do Vox mostra as faixas.
- **3D** (`add_3d`) só quando a pessoa pedir ou o plano aprovado incluir.

## Passo a passo

1. `status` do projeto. Se a pessoa pode ter mexido no Vox, faça `db_get` + `pull` antes.
2. Para cada item do plano aprovado, na ordem: **cortes primeiro**, depois gancho, zooms,
   B-roll, transições, música e CTA. Legendas ficam com a skill vox-legendas-virais, depois
   dos cortes.
3. Depois de cada grupo de mudanças: arquivos novos → `prepare_uploads`, `upload_asset`,
   `set_asset`; então `sync` → `db_write` (guarde a `version` para o próximo `ifVersion`).
4. Diga na conversa, em uma frase, o que mudou e onde olhar no preview
   (ex.: "Cortei 5,4 s de silêncio; o vídeo agora tem 31 s. O gancho abre em 00:00.").
5. No fim, `status` para conferir a duração e pergunte se a pessoa quer exportar o MP4. Se sim,
   `request_export` + `sync` e explique que o download começa pelo botão Exportar do Vox.

## Se algo falhar

- Erro de ferramenta: leia a mensagem (ela diz o que falta) e corrija; não contorne editando o JSON.
- Conflito no `db_write`: `db_get` (as_file) → `pull` → repita a edição → `sync` → `db_write`.
