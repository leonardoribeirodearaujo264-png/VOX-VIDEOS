# Explicativo

Passos numerados: título com kicker PASSO 1, 2, 3 em caixa, checklist que acende, contador em vidro, seta desenhada à mão nos termos técnicos, slide nos cortes.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #4FC3F7; fonte: Poppins Bold
- @ (marca): pilula, #FFFFFF, opacidade 0.85

## Legenda
- estilo `03-box` com ajustes {"cor_destaque": "4FC3F7"}
- no edicao.json: `"legenda": {"estilo": "03-box", "ajustes": {"cor_destaque": "4FC3F7"}}`

## Ritmo
- cortes: silencios a partir de 0.6 s; zoom lento 1.05x no video inteiro (`zoom.lento`)
- um elemento grafico a cada ~4 s, no maximo 2 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Poppins Bold", "estilo": "mascara", "kicker": "PASSO", "caixa": true, "corCaixa": "0B2A3A", "entrada": "subir"}
- `checklist`: {"corCaixa": "0B2A3A"}
- `contador`: {"caixa": true, "corCaixa": "0B2A3A"}
- `card_noticia`: {"variante": "manchete", "corCaixa": "0B2A3A"}
- `destaque`: {"forma": "seta", "espessura": 1.0}
- `transicao`: {"direcao": "esquerda", "efeito": "slide"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #0B2A3A, 42% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Passos numerados: no início de cada passo um título 'mascara' em caixa com kicker 'PASSO 1', 'PASSO 2'… (ou um 'checklist' que acende item a item quando a fala for lista); 'contador' em vidro para números e prazos; destaque 'seta' apontando o termo técnico na legenda; 'card_noticia' manchete quando citar uma fonte; transição 'slide' entre passos; 1 elemento novo a cada 4-5 s, nunca dois textos ao mesmo tempo. Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/explicativo.json. Referencia de estilo: adapte ao video._
