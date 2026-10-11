"""Editar com IA: o agente de edicao do VOX, feito com o Claude Agent SDK.

O cliente conversa; o agente edita o video dele usando as ferramentas do
VOX (servidas por MCP em processo), pesquisa na internet, baixa imagens,
usa skills e elementos 3D -- tudo rodando no computador do cliente, com a
chave de API que ele mesmo cadastrou, e cercado: sem Bash, sem escrever
arquivo fora do projeto.

Modulos:
  sessao     a rodada: SDK <-> eventos SSE, cancelar, custo, perguntas
  mcp_vox    as ferramentas do VOX como servidor MCP
  guarda     permissoes, hooks e a cerca de caminhos
  baixar     download de imagem com as travas de rede
  tres_d     elementos 3D (webm com alfa + texto na face)
  custo      estimativa antes, medido depois
"""
