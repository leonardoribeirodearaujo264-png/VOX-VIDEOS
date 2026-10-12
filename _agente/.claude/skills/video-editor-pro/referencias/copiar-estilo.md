# Copiar o estilo de uma referência (print de legenda ou de elemento)

Quando a pessoa manda 1 ou mais prints ("deixa a legenda igual a essa"), as imagens chegam em `assets/`. Olhe cada uma com a ferramenta Read (você enxerga a imagem) e copie o **estilo**, nunca o conteúdo de terceiros.

## 1. Ler a referência (anote antes de mexer)

**Legenda**
- **Família da fonte**: a mais parecida no Google Fonts (ex.: Montserrat, Poppins, Anton, Bebas Neue, Archivo Black, Inter). Peso: 400 / 700 / 800 / 900.
- **Tamanho**: altura da letra em relação à LARGURA do quadro (ex.: maiúscula com ~7% da largura). Em 1080 px, `tamanho` 70–90 é o grosso dos Reels.
- **Cor** do texto, **cor de destaque** e a regra do destaque (palavra falada agora? palavra-chave?) → `cor`, `cor_destaque`, `destaque_chave`.
- **Contorno** (px) e **sombra** → `contorno_px`, `sombra_px`.
- **Caixa/tarja** atrás do texto → `caixa`, `caixa_cor`, `caixa_opacidade`.
- **Posição** vertical em % da altura → `y_pct`; alinhamento → `alinhamento`.
- **Palavras por tela** (1 = palavra por palavra) → `max_palavras`.
- **Caixa alta** → `maiusculas`; espaçamento → `espacamento`; entrada (pop/escala) → `animacao`.

**Elementos** (card, barra, faixa, selo do @): estilo do card, cores, raio dos cantos, posição, tamanho → props do motion (`vox motions` mostra os args) e `marca` (arroba, estilo, pos, cor, cor_fundo, fonte).

## 2. Montar

1. Fonte que não está no VOX: `vox fonte "Poppins" --pesos 700,800` (só Google Fonts; o `vox montar` já usa).
2. Parta do estilo mais próximo (`vox estilos`) e sobrescreva no `edicao.json`: `"legenda": {"estilo": "...", "ajustes": {"fonte": "Poppins ExtraBold", "tamanho": 84, "y_pct": 70, "max_palavras": 1, "cor": "FFFFFF", "cor_destaque": "FFD400", "contorno_px": 5, ...}}`. Qualquer chave do modelo pode ir em `ajustes`.
3. `vox montar edicao.json --previa`, depois `vox comparar assets/ref.png previas/previa_vN.mp4 T` (T = um instante com legenda na tela). Os dois lados saem na MESMA LARGURA, com marcas amarelas a cada 10% da altura. Olhe com Read e **meça, não estime**: a altura da letra maiúscula (ou a largura de uma palavra) da referência e a da sua versão, em pixels da folha. Diferença de mais de 15% → mude `tamanho` na mesma proporção (ex.: a sua tem metade → dobre). Posição: leia pelas marcas. Ajuste o que difere (fonte, tamanho, posição, cor) e repita até ficar próximo (até 3 prévias). Só então a versão final.
   - Print de tela de celular (com barra do app, botões, comentários): o vídeo ocupa a largura toda, então a proporção pela largura vale; ignore a interface do app.
   - Posição que bateria no rosto ou num card: mantenha o tamanho e o resto do estilo, mude só a altura, e diga na entrega.
4. Estilo salvo pela pessoa: `vox estilos-meus` e `vox estilo-meu NOME`; baixe as `fontes` que faltarem com `vox fonte` antes de aplicar.

## Regras

- **NUNCA copie logos, nomes de marca nem @ de terceiros.** Use o @ e a marca da própria pessoa (ou nenhum).
- Mudar só estilo é ajuste barato: o `vox montar` reaproveita o vídeo sem legenda quando só a legenda mudou. Não refaça cortes nem fundo por causa de estilo.
- Diga na entrega o que ficou diferente da referência e por quê (ex.: fonte original não é livre, usei a mais parecida do Google Fonts).
