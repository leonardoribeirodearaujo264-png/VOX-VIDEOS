---
name: vox-agente
description: Edita um projeto do Vox Studio (artifact do Claude) de fora da página — baixa imagens e prints da internet, recorta, aplica estilos de Instagram/TikTok e coloca tudo no vídeo, que a pessoa vê mudar ao vivo. Use quando pedirem para editar um vídeo no Vox, colocar uma imagem da web no vídeo, ou mexer num projeto do Vox Studio.
---

# Editar um vídeo do Vox Studio como agente

O Vox Studio é um artifact do Claude. A página tem o próprio Claude no chat dela, mas **sem internet**. Você, agente com
ferramentas, edita o mesmo projeto pelo banco do artifact e pelos assets — e quem estiver com o Vox aberto vê cada
mudança na hora, com o item novo piscando em azul.

Ferramentas usadas (servidor `claude-artifacts`): `db_list`, `db_get`, `db_write`, `upload_asset`. Busca e download de
imagens: as suas ferramentas de web/arquivos.

## Jeito de trabalhar (igual ao chat do Vox)

1. **Converse antes de editar.** Se pedirem "edita meu vídeo", pergunte, uma ou duas coisas por vez: estilo
   (veja abaixo), legenda, cortes, título no começo, **se quer elementos** e **se quer imagens/prints**.
2. **Nunca coloque elementos ou imagens sem a pessoa pedir.**
3. **Aos poucos:** 1 a 3 mudanças por vez, diga o que mudou e pergunte se ficou bom.

## Passo a passo

1. Ache o projeto: `db_list` na coleção `projects` (o `name` e o `updated` dizem qual é). Leia com `db_get`
   (`projects/<id>`) e guarde o `version` do documento.
2. **Imagem da internet:** busque, baixe para um arquivo local (só imagens de uso livre, ou que a pessoa forneceu ou
   autorizou; prefira PNG/JPEG/WebP), e envie com `upload_asset` (`files: [{name: "foto.png", path: ...}]`). Use o
   `url` devolvido (formato `/_blob/<id>`).
3. **Recorte:** ou recorte o arquivo antes de enviar, ou use o campo `crop` do item (frações de 0 a 0,45 de cada lado).
4. Escreva com `db_write`, op `merge` em `projects/<id>`, com `ifVersion` = versão lida, mandando o array `items`
   **inteiro** (o antigo + o novo), `rev` = rev atual + 1 e `by: "claude"`. Sem aumentar o `rev`, a página aberta não
   aplica a mudança.
5. Leia de novo antes da próxima mudança (o `version` muda a cada gravação, inclusive as da pessoa).

## Itens

Tempos em segundos do vídeo final; `x`,`y` = centro (0 a 1); `w` = largura (fração da tela).

```json
{ "id": "img1", "type": "element", "kind": "image", "value": "/_blob/<assetId>", "assetId": "<assetId>",
  "x": 0.5, "y": 0.35, "w": 0.6, "start": 2, "end": 6, "anim": "pop", "loop": "none", "rot": 0, "opacity": 1,
  "crop": { "l": 0.1, "t": 0, "r": 0.1, "b": 0.05 } }
{ "id": "t1", "type": "text", "text": "3 erros que custam caro", "style": "titulo", "font": "Montserrat", "size": 96,
  "weight": 900, "color": "#ffffff", "stroke": "#0f172a", "bg": null, "upper": true,
  "x": 0.5, "y": 0.16, "w": 0.86, "start": 0, "end": 4, "anim": "pop", "rot": 0 }
{ "id": "e1", "type": "element", "kind": "3d", "value": 563, "x": 0.3, "y": 0.6, "w": 0.3,
  "start": 0, "end": 4, "anim": "pop", "loop": "float", "rot": 0, "opacity": 1 }
```

- `kind: "3d"`: `value` é o índice em `elements/index.json` do artifact (1.595 elementos 3D, nomes em português).
- Estilos de texto: `titulo`, `legenda`, `destaque`, `caixa`, `noticia`, `elegante`, `simples`.
- Animação de entrada (`anim`): `none`, `fade`, `pop`, `slide`, `zoom`, `typewriter`. Movimento (`loop`): `none`,
  `float`, `pulse`, `spin`, `wiggle`, `bounce`.
- Cortes: `cuts: [{ "id": "c1", "s": 4.0, "e": 7.0 }]` em segundos do vídeo **original**.

## Estilos de vídeo (`style` do projeto)

| id | Para | Como é |
|---|---|---|
| `reels-dinamico` | Instagram Reels / TikTok | gancho forte nos 3 s, legenda de 2–3 palavras com pop, cortes agressivos |
| `tiktok-hormozi` | TikTok / Shorts | legenda gigante no centro, palavra por palavra, caixa alta, cores fortes |
| `noticia-urgente` | Reels de notícia | título URGENTE, caixa alta com palavra forte em vermelho, ritmo acelerado |
| `juridico-premium` | advogados | sóbrio, títulos só nas frases-chave, nome e cargo no começo, detalhe dourado |
| `explicativo` | aulas, tutoriais | PASSO 1, 2, 3, listas item a item, números em destaque |
| `minimalista` | feed elegante | só legenda limpa, nada mais sem pedido |
| `podcast` | cortes de podcast | legenda grande embaixo, nome do convidado, título no topo |

Não cubra o rosto da pessoa: textos e imagens no topo ou embaixo.
