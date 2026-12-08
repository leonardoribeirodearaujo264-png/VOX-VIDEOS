# Estúdio Roxo

Referência 1: título grande no topo desde o primeiro segundo (Bebas Neue, segunda parte em lilás com pílula), legenda acumulando com fantasma, card lateral de vidro roxo, um elemento por vez.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #9C8CF5; fonte: Poppins Bold
- @ (marca): texto, #FFFFFF, opacidade 0.6

## Legenda
- estilo `13-estudio-roxo`
- no edicao.json: `"legenda": {"estilo": "13-estudio-roxo", "ajustes": {}}`

## Ritmo
- cortes: silencios a partir de 0.4 s
- um elemento grafico a cada ~3 s, no maximo 1 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Bebas Neue", "estilo": "destaque", "marcador": "pilula", "maiusculas": true, "entrada": "subir"}
- `card_noticia`: {"variante": "lateral", "corCaixa": "1E1636"}
- `destaque`: {"forma": "pilula", "espessura": 1.1}
- `contador`: {"caixa": true, "corCaixa": "1E1636"}
- `transicao`: {"direcao": "direita", "efeito": "slide"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #1E1636, 40% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Título grande no topo já no primeiro segundo (Bebas Neue caixa alta, 1-2 linhas, a parte forte entre *asteriscos* sai em lilás com pílula), trocando a cada 2-5 s; quando houver espaço acima/ao lado da cabeça, o título vai com profundidade 'atras' (a pessoa passa na frente); legenda em caixa baixa acumulando com fantasma (já vem do estilo); prints e notícias em 'card_noticia' lateral; um elemento por vez, ao lado do rosto; destaque 'pilula' lilás numa palavra por frase-chave; transição 'slide' nos cortes secos; sem zoom. Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/ref1-estudio-roxo.json. Referencia de estilo: adapte ao video._
