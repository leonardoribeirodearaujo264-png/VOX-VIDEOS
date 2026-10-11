---
name: edicao-vox
description: Boas práticas de edição de vídeo curto no VOX Videos (cortes, legenda, zoom, elementos, ritmo). Use ao planejar uma edição completa ou quando a pessoa pedir "edita no automático".
license: MIT
---

# Edição de vídeo curto no VOX

## Ritmo e cortes
- Silêncios acima de 0,8 s saem (`cortar_silencios` já usa esse limiar).
- Repetições e falsos começos ("é, é," / "então, então") saem com
  `remover_trecho`, pelo tempo das palavras na transcrição.
- Nunca deixe menos de 25% do vídeo: o próprio VOX recusa, e com razão.
- Primeiro os cortes, depois o resto: elementos e zoom usam o tempo da
  transcrição, e o VOX já traduz para o tempo de saída.

## Legenda
- Um estilo por vídeo. Cor de destaque pedida pela pessoa vai em
  `aplicar_estilo_legenda` (`cor`), não num estilo diferente.
- Tamanho maior para 9:16 visto no celular; menor para 16:9.
- Palavras-chave do argumento (prazo, valor, data, nome) podem ganhar
  `destacar_palavra`, no máximo 3 a 5 por minuto.

## Zoom e elementos
- `zoom_em_trecho` em frases de ênfase; dura a frase, não a palavra.
- Um ícone por ideia, nunca dois ao mesmo tempo; 2 a 4 s cada
  (`adicionar_elemento`).
- Elemento 3D (calendário) quando a pessoa fala uma data: texto curto na
  face, 3 a 4 s.

## Motion graphics
- Título animado (`adicionar_motion` tipo `titulo`) só na abertura ou numa
  virada do argumento; 2,5 a 4 s; entrada `pop` para impacto, `subir` para
  elegância, `digitar` para frase curta.
- Lower third com nome e cargo nos primeiros 5 s em que a pessoa aparece.
- Contador quando há número que importa (valor, quantidade, prazo).
- Card para citação de lei ou de fonte, com o rodapé dizendo de onde veio.
- Cada motion é um render pago no plano do Remotion: no máximo 3 a 4 por
  vídeo curto.

## Notícias e imagens
- Manchete sempre com a fonte visível (`cartao_manchete`).
- Imagem só de licença livre, registrada com fonte e licença.

## Para "edita no automático"
1. `ler_timeline` e `ler_transcricao` (ou `editar_automaticamente` se não há
   transcrição: ela transcreve sozinha).
2. Cortes (silêncios + repetições).
3. Legenda com estilo e cor coerentes com o tema.
4. 2 a 4 elementos onde a fala pede.
5. Resumo de duas linhas para a pessoa, com o que ela pode ajustar.
