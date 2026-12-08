# Serif Editorial

Referência 3: ritmo muito rápido, frase-chave em serif itálica caixa alta com kicker, legenda pequena com peso, cartões creme, risco laranja na palavra negada, flash nos cortes.

## Paleta e tipografia
- texto: #FFFFFF; destaque: #E8623A; fonte: Inter
- @ (marca): texto, #FFFFFF, opacidade 0.6

## Legenda
- estilo `15-serif-editorial`
- no edicao.json: `"legenda": {"estilo": "15-serif-editorial", "ajustes": {}}`

## Ritmo
- cortes: silencios a partir de 0.3 s
- um elemento grafico a cada ~2 s, no maximo 2 ao mesmo tempo

## Motion (vox motion)
- `titulo`: {"fonte": "Instrument Serif", "estilo": "serif", "maiusculas": true, "entrada": "digitar"}
- `card_noticia`: {"variante": "manchete", "corCaixa": "F2EDE4", "cor": "1A1516"}
- `checklist`: {"corCaixa": "F2EDE4", "cor": "1A1516"}
- `destaque`: {"forma": "risco", "tremor": 1.5, "espessura": 1.2}
- `transicao`: {"efeito": "flash"}

## Quando o card nao cabe acima da cabeca
- o modelo usava tela dividida (faixa #F2EDE4, 45% da altura). No kit: reduza o card, use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no edicao.json e `vox divisao`: a pessoa fica embaixo).

## Regras do modelo
Ritmo muito rápido: algo novo a cada 1,2-2 s; a frase-chave de cada trecho vai em título 'serif' (Instrument Serif itálica, CAIXA ALTA, kicker curto quando fizer sentido) em y 0,85; legenda pequena com destaque por peso (já vem do estilo); destaque 'risco' laranja na palavra que a fala nega ou corrige; cartões creme ('card_noticia' manchete) para fontes; 'checklist' creme para listas; transição 'flash' nos cortes. Nunca ícones simples. Nada em cima do rosto: o que nao cabe acima da cabeca vai para a tela dividida; 'atras' so para uma palavra gigante.

_Guia gerado de presets/modelos/ref3-serif-editorial.json. Referencia de estilo: adapte ao video._
