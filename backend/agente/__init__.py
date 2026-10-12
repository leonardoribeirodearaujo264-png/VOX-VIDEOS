"""Editar com IA: o editor do VOX, feito com o Claude Agent SDK.

Desde 12/10/2026 o agente trabalha como um editor no terminal, sozinho, na
pasta de trabalho do projeto (`<projeto>/_agente/trabalho`): le a
transcricao, pesquisa, escreve o projeto da edicao e scripts, roda o kit
`vox` (FFmpeg, legenda, Remotion, recorte, print e download seguros), olha
os quadros que gerou e entrega versoes (versoes/vN/). Roda no computador do
cliente, com a chave de API dele, cercado: so a pasta de trabalho, ambiente
minimo, tempo e disco limitados, Parar mata a arvore de processos.

Modulos:
  sessao     a rodada: SDK <-> eventos SSE, vigia (eventos.jsonl, tempo,
             disco), perguntas, Parar, custo
  trabalho   a pasta de trabalho: preparar, eventos, versoes, tamanho
  guarda     a cerca (hook PreToolUse): caminhos, comandos, scripts, rede
  sem_janela o processo do agente sem console, com o ambiente da rodada
  baixar     download de imagem com as travas de rede
  pesquisa   resultados de pesquisa como cards (com capa)
  print_pagina  print do titulo de uma noticia (chrome headless do Remotion)
  tres_d     elementos 3D (webm com alfa + texto na face), edicao manual
  custo      estimativa antes, medido depois

O kit que o agente chama fica em `_agente/kit/` (vox.py, montar.py); as
skills e o guia, em `_agente/.claude/skills/`; o prompt, em
`_agente/PROMPT-EDITOR.md`.
"""
