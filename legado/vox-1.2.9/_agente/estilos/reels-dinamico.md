# Reels Dinâmico

Gancho em Bebas Neue palavra por palavra nos 3 primeiros segundos, legenda pop de 2-3 palavras, zooms, elementos jurídicos 2,5D pulando no tempo da palavra, zoom-blur nos cortes.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #FFE600; fonte: Montserrat ExtraBold
- @ (marca): pilula, #FFFFFF, opacidade 0.85

## Legenda
- estilo `04-pop` com ajustes {"max_palavras": 3, "cor_destaque": "FFE600"}
- no edicao.json: `"legenda": {"estilo": "04-pop", "ajustes": {"max_palavras": 3, "cor_destaque": "FFE600"}}`

## Ritmo
- cortes: silencios a partir de 0.3 s; zoom lento 1.08x no video inteiro (`zoom.lento`)
- um elemento grafico a cada ~3 s, no maximo 2 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Bebas Neue", "estilo": "palavra", "maiusculas": true}
- `juridico`: {"entrada": "pop"}
- `destaque`: {"forma": "circulo", "tremor": 1.5, "espessura": 1.2}
- `contador`: {"caixa": false}
- `transicao`: {"efeito": "zoom_blur"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #0A0A0A, 38% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Gancho nos 3 primeiros segundos: título 'palavra' (Bebas Neue, palavra por palavra) com a frase forte; legenda de 2-3 palavras com pop; zoom em trecho (1.15) em cada frase de ênfase; um 'juridico' (balança, martelo, documento, código, calendário com a data) a cada 3-4 s no tempo da palavra, entrada pop; destaque 'circulo' em números e valores; transição 'zoom_blur' nos cortes; cortes agressivos (silêncios ≥ 0,3 s). Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/reels-dinamico.json. Referencia de estilo: adapte ao video._
