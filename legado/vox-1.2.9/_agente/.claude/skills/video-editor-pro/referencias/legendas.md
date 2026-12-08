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

## Estilos premium (27-brilho-laranja, 28-impacto-roxo, 29-editorial-espalhado)

Uma palavra de DESTAQUE grande (gradiente e brilho) com uma linha pequena em
cima e outra embaixo; a palavra entra com desfoque, o brilho acende depois.
Não são ASS: o `vox montar` desenha uma camada pelo Remotion (mais uns
segundos por versão). `max_palavras` e os ajustes de cor/tamanho NÃO valem
para eles; o que vale é o plano de cada bloco:

```json
"legenda": {"estilo": "27-brilho-laranja", "planos": [
  {"estilo": "brilho-laranja", "de": 0, "ate": 7, "destaque": 3},
  {"estilo": "impacto-roxo", "de": 8, "ate": 11, "destaque": 10},
  {"estilo": "editorial-espalhado", "de": 12, "ate": 19, "destaque": 16,
   "posicao": {"x": 0.5, "y": 0.66}}
]}
```

- `de`/`ate`/`destaque` = números das palavras em `vox transcricao --indices`
  (a transcrição da entrada; as `correcoes` não mudam a numeração).
- Bloco de 3 a 9 palavras seguidas, numa frase só. Palavras antes do
  destaque viram a linha de cima, as depois a de baixo.
- Destaque = a palavra-chave do bloco (conceito, número, nome) — nunca "de",
  "que", "o". Pode alternar os três estilos entre blocos.
- `posicao` (opcional, fração do quadro, padrão x 0,5 y 0,62): tire de cima
  do rosto (`vox rosto`) e dos cards.
- Sem `planos`, o VOX monta os blocos sozinho (até 8 palavras, quebra em
  pausa e fim de frase, destaque = palavra de conteúdo mais longa).
- Confira na prévia: destaque legível, nada sobre o rosto, blocos sem
  atropelar a fala.

## Safe zones (vertical)

- topo ~10% e base ~20%: interface da plataforma — nada essencial;
- rosto entre ~15% e ~65% da altura;
- legenda abaixo do queixo e acima da faixa de baixo (y_pct 70–80 na maioria).

## Legibilidade

- 2 a 4 palavras por bloco no vertical; texto que se lê no celular.
- Destaque só no que importa (número, prazo, nome, conceito): se tudo está
  destacado, nada está.

## Correção do texto (erros de transcrição)

O Whisper erra palavras em português — junta ou separa sílabas, erra termos
jurídicos — e a legenda queima o erro. Caso real: a fala "saída temporária"
virou as palavras "saí" "da" "temporárias", e a legenda saiu "SAÍ DA
TEMPORÁRIAS". Antes de queimar a legenda:

1. Leia a transcrição do trecho que vai ao ar (`vox transcricao --palavras`).
2. Rode `vox corrigir`: lista os erros frequentes que ele encontrou, com o
   tempo e o motivo. É sugestão; confira cada uma pelo contexto (singular
   ou plural, por exemplo).
3. Ponha os erros óbvios no edicao.json:

```json
"correcoes": [
  {"de": "saí da temporárias", "para": "saída temporária"},
  {"de": "semi -aberto", "para": "semiaberto"}
]
```

Como o kit aplica:
- procura a sequência de palavras inteiras, sem ligar para maiúscula,
  acento ou pontuação (nunca troca pedaço de palavra); troca todas as vezes;
- divide o tempo do trecho original entre as palavras novas (o começo e o
  fim ficam iguais, a legenda continua sincronizada);
- mantém a pontuação do fim ("temporárias," → "temporária,") e o destaque;
- anota cada correção: aplicada (quantas vezes, onde), **não encontrada**
  (copie o texto exato da transcrição) ou **recusada**.

**Nunca se corrige** número, data, artigo de lei, prazo, valor nem nome de
que você não tem certeza. O kit recusa toda correção em que os números do
`de` e do `para` não são iguais ("artigo 51" → "artigo 52", "sete" → "7").
Nesses casos mantenha o original e avise a pessoa no resumo, com o tempo
(ex.: "aos 19,4 s você cita o artigo 51 do CDC; confirme").

## Copiar de uma referência

Print de legenda mandado pela pessoa, fonte que não está no VOX (`vox fonte`) e
comparação lado a lado (`vox comparar`): ver `referencias/copiar-estilo.md`.
