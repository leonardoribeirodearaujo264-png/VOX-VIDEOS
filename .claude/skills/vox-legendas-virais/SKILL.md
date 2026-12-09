---
name: vox-legendas-virais
description: Legendas palavra por palavra no estilo viral (TikTok/Reels/Shorts) no Vox, com whisper.cpp e createTikTokStyleCaptions do @remotion/captions. 1 a 3 palavras por vez no terço inferior, palavra ativa com cor e escala por spring, 5 presets (Hormozi, MrBeast, Clean, Karaoke, Box), emojis opcionais e trilha editável. Use quando a pessoa pede legenda, legenda viral, "estilo Hormozi", troca de estilo de legenda ou correção de palavra.
---

# Vox: legendas virais

As legendas vêm da fala real: whisper.cpp dá o tempo de cada palavra, o
`createTikTokStyleCaptions` do `@remotion/captions` agrupa as palavras (como no template-tiktok
do Remotion) e o Vox divide em páginas de até 3 palavras. O Vox desenha a palavra que está sendo
falada com cor e escala animadas por spring.

## Presets

| preset | visual | quando usar |
|---|---|---|
| `hormozi` | Montserrat ExtraBold, MAIÚSCULAS, branco com a palavra ativa amarela, contorno preto | negócios, dicas, autoridade (padrão) |
| `mrbeast` | contorno bem grosso, pop forte, palavra ativa em cores que se alternam | entretenimento, desafios, energia alta |
| `clean` | branco minimalista, palavras ainda não ditas apagadas | marca pessoal, estética, lifestyle |
| `karaoke` | a palavra acende em amarelo e fica acesa, com brilho | música, storytelling, ritmo |
| `box` | caixa colorida atrás da palavra ativa | tutoriais, listas, conteúdo educativo |

Na aba **Textos** do Vox a pessoa vê os 5 estilos e troca com um clique.

## Passo a passo

1. **Depois dos cortes.** As legendas seguem os cortes do clipe: palavras dentro de trechos
   cortados somem sozinhas. Se cortar depois, o Vox também acompanha.
2. **Pergunte o estilo** se a pessoa não disse (mostre a tabela em uma linha por preset).
3. **Gere**: ferramenta `add_captions` com `preset`, `clip` (padrão 1), `max_words` (1 a 3;
   padrão 3; use 2 no `mrbeast` e no `box`), `language` (`auto`, `en` ou `pt`) e, se fizer
   sentido, `emoji_words` (`{"dinheiro": "💰", "money": "💰"}`): o emoji aparece acima da
   palavra quando ela é falada. Use emojis com moderação (3 a 6 por minuto) e só em
   palavras-chave.
   - A transcrição é guardada em `projects/<nome>/analysis/<video>/transcript.json`; se a
     análise já rodou, não transcreve de novo.
   - Sem o servidor MCP: `node tools/vox/vox.mjs add_captions '{"project":"<nome>","preset":"hormozi"}'`.
4. **Confira** com `status` (mostra as primeiras páginas) e leia o texto: nomes próprios,
   marcas e números costumam vir errados. Corrija com `set_captions` (`page_id` + `text`).
5. **Posição e tamanho**: `set_captions` com `y` (0,7 = terço inferior, padrão; suba para 0,62
   se houver texto embaixo) e `size` (0,5-1,8).
6. `sync` → `db_write` e diga na conversa: estilo, quantas legendas e que dá para corrigir
   qualquer palavra clicando na faixa amarela da linha do tempo (o texto fica em Ajustes).

## Regras

- 1 a 3 palavras por vez, centralizadas no terço inferior, dentro da área segura.
- Fonte grossa e contorno ou sombra forte (os presets já cuidam disso).
- Não traduza a fala: a legenda é na língua falada. Para outra língua, pergunte antes.
- Edição à mão: a pessoa clica numa legenda na timeline e corrige o texto no painel; Delete apaga.
