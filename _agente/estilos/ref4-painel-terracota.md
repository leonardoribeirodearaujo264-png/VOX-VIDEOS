# Painel Terracota

Referência 4: títulos tipográficos grandes (Poppins Black, palavra-chave em laranja), contadores, jurídicos 2,5D um a um, trecho em P&B, zoom com tremor, checklist que acende.

## Paleta e tipografia
- texto: #F4EBDD; destaque: #E8623A; fonte: Poppins Black
- @ (marca): texto, #F4EBDD, opacidade 0.6

## Legenda
- estilo `16-painel-terracota`
- no edicao.json: `"legenda": {"estilo": "16-painel-terracota", "ajustes": {}}`

## Ritmo
- cortes: silencios a partir de 0.5 s
- um elemento grafico a cada ~2.5 s, no maximo 2 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Poppins Black", "estilo": "destaque", "marcador": "sublinhado", "maiusculas": true, "entrada": "pop"}
- `contador`: {"caixa": false}
- `checklist`: {"corCaixa": "121212"}
- `card_noticia`: {"variante": "manchete", "corCaixa": "121212"}
- `juridico`: {"entrada": "pop"}
- `destaque`: {"forma": "circulo", "espessura": 1.0, "tremor": 1.0}
- `transicao`: {"efeito": "zoom_blur"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #121212, 40% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Títulos tipográficos grandes no topo (Poppins Black caixa alta, a palavra-chave entre *asteriscos* sai em laranja sublinhada); o título de abertura vai com profundidade 'atras' quando houver espaço acima da cabeça; 'contador' para números (capítulo 1→23, 92%→100%); 'juridico' entrando um a um no tempo da palavra; um trecho curto em preto e branco quando a fala é sobre 'antes'/'história'; zoom em trecho com tremor nas ênfases; 'checklist' que acende para listas; destaque 'circulo' em valores; transição 'zoom_blur' nos cortes. Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/ref4-painel-terracota.json. Referencia de estilo: adapte ao video._
