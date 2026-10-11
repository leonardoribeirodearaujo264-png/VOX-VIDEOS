# Skills do "Editar com IA": origem e licença

Toda skill que viaja no instalador tem de estar nesta tabela com uma licença
que permita redistribuição em produto comercial. O empacotador
(`empacotar.py`, `conferir_skills`) FALHA o pacote quando uma skill não tem
`license:` no cabeçalho do SKILL.md ou um arquivo LICENSE com uma licença
desta lista: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, CC0-1.0,
CC-BY-4.0, Unlicense.

| skill        | origem           | licença | observação                              |
|--------------|------------------|---------|-----------------------------------------|
| edicao-vox   | própria (VOX)    | MIT     | boas práticas de edição curta           |

## Para acrescentar uma skill do GitHub

1. Confira a licença do repositório (arquivo LICENSE na raiz). Sem LICENSE,
   o padrão legal é "todos os direitos reservados": NÃO inclua.
2. Copie a pasta para `_agente/.claude/skills/<nome>/`, com o LICENSE junto.
3. Ponha `license: <SPDX>` no cabeçalho do SKILL.md e a linha nesta tabela.
4. CC-BY-SA, GPL e AGPL são compatíveis com uso, mas NÃO com este
   empacotamento (obrigariam a abrir o código ou herdar a licença): fique de
   fora e avise o dono do produto.
