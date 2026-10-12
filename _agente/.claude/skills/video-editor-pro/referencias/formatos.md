# Formatos, reenquadramento e safe zones

## Alvos

| Nome | Resolução | Proporção | Onde |
|---|---|---|---|
| `reels` / `shorts` / `tiktok` | 1080×1920 | 9:16 | Reels, Shorts, TikTok |
| `youtube` | 1920×1080 | 16:9 | YouTube, site, LinkedIn |
| `feed` | 1080×1350 | 4:5 | feed do Instagram |
| `square` | 1080×1080 | 1:1 | feed, carrossel |
| `4k` | 3840×2160 | 16:9 | master de arquivo |

## Safe zones

### Vertical (Reels / Shorts / TikTok)

A interface da plataforma cobre aproximadamente:

- **topo ~12%** — barra de status, header, botão de voltar
- **base ~25–30%** — legenda do post, @usuário, áudio, botão de seguir
- **direita ~15%** — coluna de ações (curtir, comentar, compartilhar)

Nada essencial nessas faixas. As margens dos estilos de legenda vertical
(360–440 de 1080) já respeitam isso.

Deixe o rosto na faixa vertical entre ~15% e ~65% da altura.

### Horizontal (YouTube)

Sem UI sobreposta no player de desktop, mas:

- os controles aparecem nos ~10% de baixo durante o hover
- a barra de progresso ocupa os ~5% inferiores
- no mobile, título e canal cobrem o topo em tela cheia

Margem inferior de 90–130 (de 1080) resolve.

### Universal

Não coloque informação essencial colada em nenhuma borda. Uma margem de 5% em
cada lado é o mínimo em qualquer formato.

## Render final

O `vox montar` já entrega MP4 H.264 + AAC, `yuv420p`, `+faststart`, no
formato do projeto (9:16 → 1080×1920; 16:9 → 1920×1080; 1:1 → 1080×1080).
