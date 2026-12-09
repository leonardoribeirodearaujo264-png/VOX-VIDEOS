---
name: vox-analise
description: Analisa um vídeo bruto ANTES de editar e entrega um plano de edição numerado com timestamps (gancho, cortes, zooms, B-roll, música, preset de legenda). Use quando a pessoa manda um vídeo e pede para editar, "edita pra viralizar", "o que dá pra fazer com esse vídeo", ou antes de qualquer edição grande. Mostra o plano na conversa e só aplica depois da aprovação.
---

# Vox: análise do vídeo bruto

Você olha o vídeo e ouve a fala antes de mexer em qualquer coisa. A saída é um **plano**,
nunca uma edição. Nada vai para o Vox até a pessoa aprovar.

## Passo a passo

1. **Coloque o vídeo no projeto.** Copie o arquivo para `projects/<nome>/assets/`.
   Se o projeto não existe: ferramenta `new_project` (formato 9:16).
2. **Rode a análise** (FFmpeg, PySceneDetect, auto-editor e whisper.cpp de uma vez):
   ```bash
   node tools/vox/analyze.mjs projects/<nome>/assets/<video> --project <nome> --every 1.5
   ```
   - `--every 1` para vídeos curtos (até 30 s) ou com muita ação; `--every 2` para vídeos longos.
   - `--lang en` ou `--lang pt` se a detecção automática errar o idioma.
   - Primeira vez numa máquina: rode `npm run setup` antes.
3. **Leia** `projects/<nome>/analysis/<video>/analysis.md`: a fala com tempos, os silêncios
   (auto-editor) e as trocas de cena (PySceneDetect).
4. **Olhe as imagens.** Abra cada `sheets/sheet_NN.jpg` (8 quadros, tempo escrito no canto)
   e os quadros em `scenes/`. Veja: quem fala e onde está o rosto (para o foco do zoom), o que
   aparece na tela, quadros parados ou feios, texto na tela, momentos de emoção.
5. **Monte o plano** cruzando imagem e fala (formato abaixo). Pense como editor de Reels/TikTok:
   - **Gancho**: a frase mais forte do vídeo inteiro, mesmo que esteja no meio. Se não for a
     primeira, proponha começar por ela (cortar o que vem antes ou mover o trecho) e um texto de
     gancho na tela nos 3 primeiros segundos.
   - **Cortes**: todos os silêncios do auto-editor acima de ~0,3 s, respiros, "éé", repetições,
     frases que recomeçam. Diga quanto tempo o vídeo perde.
   - **Zoom punch-in**: 1 a cada 6-10 s, nas frases de impacto (números, promessas, viradas).
   - **B-roll**: onde a fala fica longa (mais de ~6 s no mesmo plano) ou cita algo visual; diga
     o que buscar (em inglês, para o Pexels/Pixabay).
   - **Música**: clima e busca sugerida, sempre de licença livre, 15-20 dB abaixo da voz.
   - **Legenda**: preset sugerido (hormozi, mrbeast, clean, karaoke, box) e por quê.
   - **CTA** no final.
6. **Mostre o plano na conversa e PARE.** Pergunte se pode aplicar ou o que mudar. Não chame
   ferramentas de edição antes do "pode".

## Formato do plano

```
PLANO DE EDIÇÃO: <vídeo> (<duração> → ~<duração final>)
Idioma: <en/pt> · Formato: 9:16 1080x1920

1. GANCHO [00:12.4–00:15.0] "<frase>" → abrir com ela; texto na tela: "<gancho curto>"
2. CORTES (−X,X s): [00:00.0–00:01.6] silêncio inicial · [00:05.8–00:08.1] pausa · ...
3. ZOOM [00:02.3–00:03.4] 1,25× no rosto: "<frase>"
4. B-ROLL [00:18.0–00:21.0] "<o que buscar>" cobrindo "<fala>"
5. MÚSICA: <clima>, busca "<termos>", −18 dB
6. LEGENDA: preset <nome>, porque <motivo>; emojis em: <palavras>
7. CTA [final] "<texto>"

Posso aplicar? Ou quer mudar algum item?
```

## Regras

- Tempos do plano sempre em segundos **do arquivo original** (o que `cut_silences` recebe).
- Não invente: tudo que você afirma sobre a imagem tem de estar nas folhas de contato.
- Se o vídeo não tem fala (só música ou cenas), diga isso e baseie o plano nas cenas.
- Se a análise falhar por falta de ferramenta, rode `npm run setup` e tente de novo; não siga
  sem a transcrição.
