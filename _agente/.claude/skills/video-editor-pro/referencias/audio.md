# Áudio

A voz é prioridade. No edicao.json:

```json
"audio": {"normalizar": true, "reduzir_ruido": false, "melhorar_voz": true}
```

- `normalizar`: loudness para redes (≈ -16 LUFS). Quase sempre ligado.
- `reduzir_ruido`: só se houver ruído de fundo audível (ar-condicionado,
  rua); demais deixa a voz "aquática".
- `melhorar_voz`: equalização e compressão leves para fala.

Emendas: o montador faz fade curto em cada corte (sem estalo). Música só se a
pessoa fornecer ou pedir com fonte de licença clara — não baixe música.

Para medir: `ffmpeg -i entrada/video.mp4 -af ebur128 -f null -` mostra o
loudness; `vox silencios` mostra as pausas.
