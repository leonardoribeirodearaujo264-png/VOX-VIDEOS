# Skills do "Editar com IA": origem e licença

Toda skill que viaja no instalador tem de estar nesta tabela com uma licença
que permita redistribuição em produto comercial. O empacotador
(`empacotar.py`, `conferir_skills`) FALHA o pacote quando uma skill não tem
`license:` no cabeçalho do SKILL.md ou um arquivo LICENSE com uma licença
desta lista: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, CC0-1.0,
CC-BY-4.0, Unlicense.

| skill        | origem           | licença | observação                              |
|--------------|------------------|---------|-----------------------------------------|
| video-editor-pro | própria (do dono do VOX), adaptada ao kit `vox` | MIT | o editor profissional, modo automático |
| guia-edicao-vox  | própria (VOX)    | MIT     | lista de conferência antes de entregar  |

## Avaliadas e fora desta versão

| skill | origem | licença | por que ficou fora |
|---|---|---|---|
| helpers do video-use | github.com/browser-use/video-use | MIT | o kit `vox` faz o mesmo papel (montagem, legenda no tempo da saída) com o motor do VOX |
| talking-head-recut, embedded-captions, motion-graphics, general-video, hyperframes* | heygen-com/hyperframes (+ vtake-skills) | Apache-2.0 (+ MIT) | dependem do CLI do HyperFrames (npx), que o VOX não traz |
| media-use, faceless-explainer, music-to-video, product-launch-video, slideshow | heygen-com/hyperframes | Apache-2.0 | exigem login na HeyGen ou não servem para pessoa falando |
| remotion-best-practices, remotion-captions, remotion-create, remotion-render | remotion-dev/skills | sem LICENSE (todos os direitos reservados) | não pode ser redistribuída |
| gsap-core | GreenSock | MIT | não se aplica (o motion do VOX é Remotion) |

## Para acrescentar uma skill do GitHub

1. Confira a licença do repositório (arquivo LICENSE na raiz). Sem LICENSE,
   o padrão legal é "todos os direitos reservados": NÃO inclua.
2. Copie a pasta para `_agente/.claude/skills/<nome>/`, com o LICENSE junto.
3. Ponha `license: <SPDX>` no cabeçalho do SKILL.md e a linha nesta tabela.
4. CC-BY-SA, GPL e AGPL são compatíveis com uso, mas NÃO com este
   empacotamento (obrigariam a abrir o código ou herdar a licença): fique de
   fora e avise o dono do produto.
