# edicao.json — o "projeto" de uma versão

Você escreve; o `vox montar` executa com o mesmo renderizador da exportação
do VOX. **Todos os tempos são da FONTE** (os da transcrição), mesmo depois de
cortar: o montador traduz para o tempo da saída.

```json
{
  "pedido": "edita no automático, estilo jurídico premium, com notícia real",
  "manter":  [[0.00, 1.46], [2.18, 35.30]],
  "legenda": {"estilo": "08-juridico-premium",
              "ajustes": {"cor_destaque": "D4AF37", "y_pct": 74, "tamanho": 70}},
  "camadas": [
    {"tipo": "motion", "arquivo": "assets/card_noticia.webm", "t0": 5.8, "t1": 10.8,
     "rotulo": "card da notícia (ND Mais, 10/10/2026)"},
    {"tipo": "imagem", "arquivo": "assets/forum.jpg", "t0": 14.0, "t1": 17.0,
     "x": 0.5, "y": 0.2, "largura": 0.6,
     "entrada": {"tipo": "deslizar_cima", "dur": 0.4}, "saida": {"tipo": "aparecer", "dur": 0.3}}
  ],
  "fundo":   {"cenario": "escritorio-lounge", "desfoque": 4, "sombra": 0.4, "color_match": 0.45},
  "zoom":    {"alternado": true, "intensidade": 1.06,
              "lento": false, "lento_intensidade": 1.04,
              "trechos": [{"t0": 21.0, "t1": 23.5, "intensidade": 1.12}]},
  "audio":   {"normalizar": true, "reduzir_ruido": false, "melhorar_voz": true},
  "marca":   {"arroba": "@perfil", "pos": "sup-esq"},
  "corte_grande": null,
  "notas":   "por que cada decisão"
}
```

| campo | o que é |
|---|---|
| `pedido` | o pedido da pessoa (aparece no seletor de versões) |
| `manter` | trechos que ficam, em ordem; vazio = vídeo inteiro. Passe pelo `vox cortes` antes. Se sobrar menos de 25% o montador recusa, a não ser que `corte_grande` diga o motivo (ex.: "9 gravações da mesma fala; fica a melhor") |
| `legenda` | `null` = sem legenda. `estilo` de `vox estilos`; `ajustes` sobrepõe qualquer campo do estilo: `y_pct` (altura do centro, contada do topo: 62 alto, 82 baixo), `tamanho` (px num quadro de 1080), `cor`, `cor_destaque` (hex sem #), `max_palavras`, `maiusculas`, `caixa`, `caixa_cor` |
| `correcoes` | erros de transcrição a trocar NA LEGENDA: `[{"de": "saí da temporárias", "para": "saída temporária"}]`. Palavras inteiras, sem ligar para acento/maiúscula/pontuação; o tempo é mantido. Correção que mexe em número é recusada. Ver `legendas.md` |
| `camadas` | `motion` = WebM do `vox motion` (quadro inteiro, já posicionado pelas props x/y/escala dele); `imagem` = PNG/JPG em `assets/` com centro `x`,`y` e `largura` em fração da tela. `t0`/`t1` em tempo da fonte |
| `fundo` | `null` = fundo original. `cenario` (id do `vox cenarios`) ou `arquivo` (imagem em assets/). Recorta a pessoa (minutos sem GPU) |
| `zoom` | `alternado`: troca o enquadramento de leve a cada emenda (esconde o corte). `lento`: aproximação contínua no vídeo todo. `trechos`: punch-in numa frase |
| `audio` | normalizar loudness, reduzir ruído, melhorar voz |
| `marca` | o @ da pessoa (opcional): `pos` = `sup-esq`/`sup-dir`/`inf-esq`/`inf-dir`, ou `x`,`y` (centro, fração da tela). "@ no topo" = `"x": 0.5, "y": 0.10` |

Saída em `versoes/vN/`: `final.mp4`, `sem_legenda.mp4`, `legenda.ass`,
`legenda.srt`, `palavras.json` (tempo da saída), `capa.jpg` e o
`edicao.json` resolvido (com `saida_t0`/`saida_t1` de cada camada — use
estes para escolher os instantes da folha de quadros da versão).

Se só `legenda` mudou em relação a uma versão anterior, o montador
reaproveita o vídeo dela e só queima a legenda de novo.
