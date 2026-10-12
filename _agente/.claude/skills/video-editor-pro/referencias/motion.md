# Motion graphics no VOX

Motor: o **Remotion** que a própria pessoa instalou no VOX (quando não está
instalado, `vox motions` avisa — aí use imagem feita em Python/Pillow).

## Como gerar

1. `vox motions` — catálogo: `titulo`, `card_noticia`, `lower_third`,
   `contador`, `checklist`, `destaque`, `juridico`, `transicao`, com os campos.
2. Escreva as props num arquivo (no PowerShell, JSON na linha de comando
   perde as aspas):

```powershell
Set-Content -Encoding utf8 scripts/card.json '{"titulo": "Saidinha libera quase 3 mil presos no DF e no Maranhão", "veiculo": "ND Mais", "data": "10/10/2026", "dominio": "ndmais.com.br", "variante": "manchete", "x": 0.5, "y": 0.2, "escala": 0.85, "duracao": 5}'
vox motion card_noticia --props scripts/card.json -o assets/card_noticia.webm
```

3. No edicao.json: `{"tipo": "motion", "arquivo": "assets/card_noticia.webm", "t0": 5.8, "t1": 10.8}`
   com `t1 - t0` = `duracao` das props.

O WebM tem o **tamanho da tela inteira**, com alfa, e o elemento já está no
lugar: `x`, `y` = centro em fração da tela; `escala` = tamanho. Mover ou
aumentar = renderizar de novo com outras props (o Remotion guarda cache:
props iguais saem na hora).

## Onde pôr

- Rode `vox rosto --de T0 --ate T1` para o trecho do elemento: a caixa
  devolvida é onde NADA pode entrar.
- Vertical 9:16: a faixa acima da cabeça (y ≈ 0,12–0,30) é o lugar natural
  de card e título, se couber sem encostar na testa. Os 10% de cima e os 20%
  de baixo ficam livres (interface do Instagram/TikTok).
- A legenda vive perto de `y_pct` do estilo (≈ 0,70–0,80): não ponha nada ali.
- Não cabe acima da cabeça? Diminua (`escala`), use a variante `lateral`, ou
  ponha o card em tela cheia (`variante: "tela_cheia"`) por 2–3 s.
- **Sempre confira no quadro** (`vox quadros` + Read). A medida não substitui o olho.

## Duração e sincronia

- Card lido em 1×: mínimo ~3 s, típico 4–6 s; segure o quadro final ≥ 1 s.
- Comece o elemento ~0,3 s antes da palavra que ele ilustra (transcrição).
- Nunca dois elementos novos ao mesmo tempo. Um, pausa, o próximo.
- No máximo 3–4 motions num vídeo de 30–60 s.

## Feito por você (Python)

Para algo fora do catálogo (selo, moldura, texto especial), gere PNG com
transparência com Pillow (`python scripts/selo.py` → `assets/selo.png`) e
use como camada `imagem`. Fontes do VOX: `vox info` diz quais existem.
Easing sempre cúbico; máximo 2 cores de acento; ~40% de espaço vazio.

**Clareza > efeito.** Se a animação não deixa a informação mais clara, ela
compete com a informação.
