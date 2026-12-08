# Jurídico Premium

Sobriedade: títulos em máscara só nas frases-chave, balança e martelo 2,5D caindo devagar, lower third com nome e OAB, destaque dourado fino, wipe nos cortes, zoom lento.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #D4AF37; fonte: Montserrat ExtraBold
- @ (marca): texto, #FFFFFF, opacidade 0.65

## Legenda
- estilo `08-juridico-premium` com ajustes {"cor_destaque": "D4AF37"}
- no edicao.json: `"legenda": {"estilo": "08-juridico-premium", "ajustes": {"cor_destaque": "D4AF37"}}`

## Ritmo
- cortes: silencios a partir de 0.8 s; zoom lento 1.04x no video inteiro (`zoom.lento`)
- um elemento grafico a cada ~9 s, no maximo 1 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Montserrat ExtraBold", "estilo": "mascara", "entrada": "digitar"}
- `juridico`: {"entrada": "queda"}
- `lower_third`: {"corCaixa": "15120C"}
- `destaque`: {"forma": "sublinhado", "espessura": 0.8, "tremor": 0.4}
- `transicao`: {"direcao": "direita", "efeito": "wipe"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #15120C, 40% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Sobriedade: no máximo 1 'juridico' (balança, martelo, código) em queda a cada 8-10 s, nunca dois ao mesmo tempo; títulos 'mascara' (linha a linha) só nas frases-chave; 'lower_third' com nome e cargo/OAB no começo quando a pessoa se apresentar; destaque 'sublinhado' dourado fino na palavra decisiva de cada bloco; transição 'wipe' só em mudança de assunto; zoom lento no vídeo inteiro, sem zoom em trecho; cortes só nos silêncios longos (≥ 0,8 s). Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/juridico-premium.json. Referencia de estilo: adapte ao video._
