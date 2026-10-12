# Notícia real no vídeo

Pedido do tipo "com uma notícia real sobre X". A regra: **nada inventado**.

1. **Pesquise**: WebSearch com o assunto + mês/ano (ex.: "saidinha
   temporária presos outubro 2026"). Prefira veículos reconhecidos (G1,
   Folha, CNN Brasil, Agência Brasil, Estadão, UOL, sites de tribunais).
2. **Mostre as opções** — obrigatório quando a pessoa pediu para ver a
   pesquisa; recomendado quando ela puder querer escolher: grave
   `scripts/resultados.json` com até 6 itens reais
   `[{"titulo": "...", "url": "...", "veiculo": "...", "data": "..."}]` e rode
   `vox resultados scripts/resultados.json` — viram cards no chat. No modo
   automático, escolha a MAIS RECENTE que bate com o que é dito.
3. **Confira na página** com WebFetch: o título exato, o veículo e a data.
   Copie o título como está (pode encurtar com "…", nunca reescrever o sentido).
4. **Print** (opcional, dá credibilidade): `vox print URL` → `assets/print_*.png`
   + linha em `assets/fontes.json`. Olhe o print com Read: se veio com
   banner/cookie/menu por cima, não use o print; use o card com o título.
5. **Card**: `vox motion card_noticia` com `titulo`, `veiculo`, `data`
   (dd/mm/aaaa) e `dominio` — a fonte fica visível. Variante `print` com
   `imagem` = o print, quando o print estiver limpo.
6. **Quando**: começa no início da palavra em que a pessoa fala do assunto
   (`vox transcricao --palavras`), 1,5 a 5 s na tela.
7. **Data**: compare com a data de hoje (no fim do prompt). Notícia com mais
   de ~30 dias: diga no chat ("a mais recente que achei é de 02/08/2026").
8. **Registre** em `scripts/notas.md`: URL, veículo, data, por que essa.

Sem fonte confiável para o pedido: diga à pessoa e não insira nada.
