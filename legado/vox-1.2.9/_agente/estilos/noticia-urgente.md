# Notícia Urgente

Manchetes reais em cartão de vidro URGENTE, título URGENTE nos 2,5 s iniciais, Anton em caixa alta com a palavra forte em vermelho, flash nos cortes, zoom nas palavras fortes.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #FF2B2B; fonte: Montserrat ExtraBold
- @ (marca): barra, #FFFFFF, opacidade 0.9

## Legenda
- estilo `01-reels-impacto` com ajustes {"cor_destaque": "FF2B2B", "y_pct": 74}
- no edicao.json: `"legenda": {"estilo": "01-reels-impacto", "ajustes": {"cor_destaque": "FF2B2B", "y_pct": 74}}`

## Ritmo
- cortes: silencios a partir de 0.5 s; zoom lento 1.06x no video inteiro (`zoom.lento`)
- um elemento grafico a cada ~3 s, no maximo 2 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Anton", "estilo": "destaque", "marcador": "sublinhado", "maiusculas": true, "entrada": "pop"}
- `card_noticia`: {"variante": "urgente", "corCaixa": "14141A"}
- `destaque`: {"forma": "sublinhado", "espessura": 1.2, "tremor": 0.8}
- `contador`: {"caixa": true, "corCaixa": "14141A"}
- `transicao`: {"efeito": "flash"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #14141A, 40% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Manchetes REAIS com fonte conferida (cartao_manchete, que vira card_noticia 'urgente') nas falas sobre o fato; título URGENTE nos primeiros 2,5 s (já entra com o modelo); títulos curtos em Anton caixa alta com a palavra forte entre *asteriscos*; destaque 'sublinhado' vermelho numa palavra da legenda em cada frase-chave; transição 'flash' nos cortes fortes; zoom em trecho (1.12) nas palavras fortes; ritmo acelerado: algo novo a cada 3-4 s; 'juridico' (martelo/balança) só quando a fala citar lei, juiz ou tribunal. Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/noticia-urgente.json. Referencia de estilo: adapte ao video._
