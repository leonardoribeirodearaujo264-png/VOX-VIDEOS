# Legendas no VOX

`vox estilos` lista os estilos (os mesmos do editor manual). O montador gera
o ASS no tempo da saída e queima por último; gera também `legenda.srt`.

## Ajustes (`legenda.ajustes` no edicao.json)

| campo | efeito |
|---|---|
| `y_pct` | altura do centro da legenda, contada do topo (62 alto, 74 médio, 82 baixo) |
| `tamanho` | px num quadro de 1080 de largura (estilos ficam entre 60 e 110) |
| `cor`, `cor_destaque` | hex RRGGBB sem # |
| `max_palavras` | palavras por bloco |
| `maiusculas` | true/false |
| `caixa`, `caixa_cor`, `caixa_opacidade` | faixa atrás do texto |

"Sobe a legenda": `y_pct` 8 pontos menor. "Aumenta a legenda": `tamanho`
×1,3. Sempre confira no quadro que não encostou no queixo nem no card.

## Safe zones (vertical)

- topo ~10% e base ~20%: interface da plataforma — nada essencial;
- rosto entre ~15% e ~65% da altura;
- legenda abaixo do queixo e acima da faixa de baixo (y_pct 70–80 na maioria).

## Legibilidade

- 2 a 4 palavras por bloco no vertical; texto que se lê no celular.
- Destaque só no que importa (número, prazo, nome, conceito): se tudo está
  destacado, nada está.
- O Whisper erra nomes, números e termos jurídicos. Leia a transcrição; se
  uma palavra está errada e você tem CERTEZA do certo pelo contexto, avise a
  pessoa no resumo (a correção da transcrição é feita por ela no editor).
