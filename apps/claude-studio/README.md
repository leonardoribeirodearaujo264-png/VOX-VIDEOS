# Vox Studio (dentro do Claude)

Editor de vídeo que roda como **artifact do Claude**: a prévia do vídeo fica no centro, e o Claude edita ao vivo pelo
chat ("coloca um título", "troca esse elemento por um troféu", "corta do 4 ao 7"). Tudo também se ajusta à mão.

- Um arquivo só: [`index.html`](index.html). Sem build.
- A IA usa a **assinatura do Claude de quem abre** (capability `sample`), sem chave de API.
- Projetos ficam no banco do artifact (`db`, coleção `projects`), vídeos e imagens em `assets` (até 32 MB por arquivo),
  e o vídeo final sai por `downloads`.
- Quem abre o mesmo projeto vê as edições ao vivo (`onSnapshot`).
- Ícones: [Lucide](https://lucide.dev) (ISC), carregados do jsDelivr.

## Formato do projeto (`projects/<id>`)

```json
{
  "v": 1, "name": "Novo vídeo", "format": "9:16", "bg": "#0b1020", "rev": 12, "by": "claude", "updated": 1733700000000,
  "media": { "name": "aula.mp4", "duration": 42.3, "w": 1080, "h": 1920, "assetId": "…" },
  "cuts": [{ "id": "c1", "s": 4.0, "e": 7.0 }],
  "items": [
    { "id": "t1", "type": "text", "text": "3 erros que custam caro", "style": "titulo", "font": "Montserrat", "size": 96,
      "weight": 900, "color": "#ffffff", "stroke": "#0f172a", "bg": null, "upper": true,
      "x": 0.5, "y": 0.16, "w": 0.86, "start": 0, "end": 4, "anim": "pop", "rot": 0 },
    { "id": "e1", "type": "element", "kind": "icon", "value": "trophy", "color": "#facc15",
      "x": 0.5, "y": 0.45, "w": 0.3, "start": 0, "end": 4, "anim": "pop", "rot": 0, "opacity": 1 }
  ]
}
```

- `cuts` são trechos removidos, em segundos do vídeo original; `start`/`end` dos itens são segundos do vídeo final.
- `x`/`y` são o centro do item (0 a 1); `w` é a largura como fração da tela.
- `kind` de elemento: `icon` (nome Lucide), `emoji`, `shape` (`retangulo`, `circulo`, `estrela`, `seta`, `balao`, `faixa`),
  `svg` (campo `svg`) ou `image` (`value` = `/_blob/<assetId>`).
- Quem grava de fora (por exemplo o Claude do chat, pelas ferramentas de banco) deve aumentar `rev` e pôr `by: "claude"`:
  a página aberta aplica a mudança na hora e destaca o que mudou.
