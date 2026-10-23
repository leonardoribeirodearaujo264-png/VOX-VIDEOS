# Minimalista

Só legenda e @. Nada mais entra a não ser que a pessoa peça; animações suaves, sem zoom.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #FFFFFF; fonte: Inter
- @ (marca): texto, #FFFFFF, opacidade 0.7

## Legenda
- estilo `07-minimal`
- no edicao.json: `"legenda": {"estilo": "07-minimal", "ajustes": {}}`

## Ritmo
- cortes: silencios a partir de 0.8 s
- um elemento grafico a cada ~999 s, no maximo 0 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Inter", "estilo": "palavra"}
- `transicao`: {"efeito": "wipe"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #111111, 36% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Só legenda e @: NÃO insira títulos, cartões, destaques, 'juridico', 3D nem ícones, a não ser que a pessoa peça explicitamente (aí use título 'palavra' em Inter, discreto). Animações suaves (aparecer). Sem zoom. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/minimalista.json. Referencia de estilo: adapte ao video._
