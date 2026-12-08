# Cartão Bege

Referência 2: cartões e prints creme com texto escuro a cada 2 s, cada um ganha uma pílula laranja, contadores creme grandes, legenda em caixa preta acumulando.

## Paleta e tipografia
- texto: #1A1516; destaque: #F5A623; fonte: Poppins Bold
- @ (marca): pilula, #FFFFFF, opacidade 0.85

## Legenda
- estilo `14-cartao-bege`
- no edicao.json: `"legenda": {"estilo": "14-cartao-bege", "ajustes": {}}`

## Ritmo
- cortes: silencios a partir de 0.4 s
- um elemento grafico a cada ~2 s, no maximo 2 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Poppins Bold", "estilo": "destaque", "marcador": "pilula", "caixa": true, "corCaixa": "EDE8DF", "cor": "1A1516"}
- `card_noticia`: {"variante": "print", "corCaixa": "EDE8DF", "cor": "1A1516"}
- `contador`: {"caixa": true, "corCaixa": "EDE8DF", "cor": "1A1516", "corDestaque": "E8792B"}
- `destaque`: {"forma": "pilula", "espessura": 1.3, "tremor": 0.8}
- `transicao`: {"direcao": "baixo", "efeito": "wipe"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #EDE8DF, 42% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Cartões e prints creme ('card_noticia' variante print com a imagem baixada, ou manchete quando não houver print) no terço de cima, algo novo a cada 1,6-2 s; cada cartão ganha um destaque 'pilula' laranja 1-2 s depois de entrar; 'contador' creme grande para números; títulos em caixa creme com texto escuro; legenda em caixa preta logo acima da faixa segura; transição 'wipe' de cima para baixo; a pessoa quase nunca fica sozinha na tela. Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/ref2-cartao-bege.json. Referencia de estilo: adapte ao video._
