---
name: guia-edicao-vox
description: Guia de edição profissional do VOX Videos — a lista de conferência que toda versão precisa passar antes de ser entregue (rosto livre, cortes invisíveis, legenda legível, card legível no celular, gancho nos 3 primeiros segundos, notícia com fonte real). Use em toda edição e antes de cada entrega.
license: MIT
---

# Guia de edição profissional do VOX

Toda versão passa por estes itens, **conferidos nos quadros** (folha de
quadros aberta com Read) e não só na conta. Escolha os instantes da folha
onde há elemento, emenda e legenda (o edicao.json da versão tem os tempos de
saída de cada camada em `saida_t0`/`saida_t1`).

## 1. Nada sobre o rosto nem sobre a legenda
- `vox rosto --de T0 --ate T1` dá a caixa do rosto no trecho; card, título,
  imagem e @ ficam fora dela, com folga.
- Nada encosta na legenda; nada some atrás dela.
- Se não cabe: diminua, mude de lado, use variante lateral, ou tela cheia
  curta. Nunca "só um pouquinho" em cima da testa.

## 2. Cortes invisíveis, entre palavras
- Sempre `vox cortes` antes de montar: emenda numa pausa real, com folga.
- Sem palavra cortada, sem estalo, sem respiração cortada pela metade.
- Pulo de enquadramento visível na emenda? `zoom.alternado` disfarça.
- Pausa curta antes de frase importante é retórica: fica.

## 3. Legenda legível
- Estilo coerente com o vídeo; 2 a 4 palavras por bloco no vertical.
- Contraste: texto claro com contorno/sombra ou caixa; nunca branco sobre
  parede branca sem contorno.
- Altura: abaixo do queixo, acima dos 20% de baixo.
- Texto certo: nada de erro de transcrição na tela ("SAÍ DA TEMPORÁRIAS").
  Rode `vox corrigir`, ponha os erros óbvios em `correcoes` no edicao.json
  e leia as notas da montagem. Número, data, artigo e nome incerto não se
  corrigem: avise a pessoa.

## 4. Cards legíveis no celular
- Título do card com letra ≥ 48 px num quadro de 1080 (o `card_noticia` já
  garante a escala 1); não reduza o card abaixo de ~0,6 de escala.
- No máximo ~12 palavras no título visível; ≥ 3 s na tela.

## 5. Gancho nos 3 primeiros segundos
- A primeira frase precisa dizer por que assistir.
- **Cumprimento vazio na abertura sai, sempre** — também no automático:
  "oi, pessoal", "olá, gente", "e aí, pessoal", "tudo bem?", "bom dia a
  todos", junto com a pausa depois, quando a frase seguinte se sustenta
  sozinha. Confira no quadro de 0 s e na transcrição da versão: a primeira
  palavra falada já é conteúdo ("hoje, 7 de outubro de 2026, …"), não
  "oi, pessoal". Corte entre palavras, sem mudar o sentido. No jurídico
  vale igual (não é cold open; cold open é mover afirmação de lugar).
- Algo acontece visualmente no começo (título curto, zoom, card).

## 6. Notícia sempre com fonte real
- Conferida na página (WebFetch). Veículo e data visíveis no card.
- Título copiado da página; nunca reescrito com outro sentido.
- `assets/fontes.json` registra URL, veículo, data, licença.

## 7. Arquivo
- `vox qc` sem problemas (duração esperada, sem trechos pretos).
- Duração bate com o plano; áudio normalizado.

Item que falhou: corrija e gere outra versão. Depois de 3 tentativas, entregue
a melhor e diga o que ficou de fora.
