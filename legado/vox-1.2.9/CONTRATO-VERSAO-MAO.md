# Contrato: "versão à mão" (12/10/2026)

Os agentes A, B e C partem deste commit. Mudar algo aqui só avisando o coordenador.

## 1. Onde a versão à mão mora

- Mesma lista das versões da IA: `<projeto>/_agente/trabalho/versoes/vN/`.
- `edicao.json` da versão à mão = mesmo formato das versões da IA (ver
  `_agente/.claude/skills/video-editor-pro/referencias/edicao-json.md`) MAIS:
  - `"origem": "mao"` (as da IA não têm o campo ou têm `"ia"`);
  - `"base": "v3"` (a versão de onde a pessoa partiu);
  - `"pedido": "ajuste à mão"`, `"notas"`: resumo legível do que mudou
    (ex.: "@ movido para x=0,80 y=0,12; card da notícia apagado; áudio cortado 12,0–14,5 s");
  - `"criado_em"`, `"versao"`.
- Até exportar, a pasta tem só `edicao.json` (+ `capa.jpg` se der) e
  `"sem_render": true`. `trabalho.versoes()` lista a versão mesmo sem
  `final.mp4` quando `origem == "mao"` (campo `"sem_render"` na lista).
  Na exportação, `renders/final.mp4` do projeto é ligado/copiado para
  `versoes/vN/final.mp4` e `sem_render` vira `false`.
- Rótulo na tela: `"v4 à mão"` (campo `"rotulo"` na lista de versões).
- A conversa é a do projeto (mesma `historico_trabalho.json`); salvar uma
  versão à mão grava no histórico `{"papel": "versao", "versao": "v4",
  "texto": "versão v4 à mão salva: <notas>"}`.

## 2. Modo à mão = o próprio projeto, sem projeto novo

- `POST /api/projetos/{pid}/agente/modo-mao {"versao": "v3"}`: guarda o
  estado atual do editor em `<projeto>/agente/editor_antes_modo_mao.json`
  (só se ainda não existir; nada é apagado) e escreve no `project.json` os
  campos do editor convertidos da `edicao.json` da v3 (seção 3), mais
  `"modo_mao": {"base": "v3", "desde": "<iso>"}`.
- `POST /api/projetos/{pid}/agente/salvar-mao`: converte o `project.json`
  atual de volta (seção 3, sentido inverso) e cria `vN` com `origem: "mao"`.
  Devolve `{"versao": "v4", "rotulo": "v4 à mão", "versoes": [...]}`.
- Projetos "(à mão)" antigos (com `origem_agente`) continuam abrindo como
  estão. Nada é convertido nem apagado.
- O próximo pedido no chat parte da versão à mão mais nova (a sessão diz ao
  agente "a pessoa está na v4 à mão: parta de versoes/v4/edicao.json").

## 3. edicao.json ↔ campos do project.json (tempos SEMPRE da fonte)

| edicao.json | project.json (editor) | trilha |
|---|---|---|
| `manter: [[a,b],...]` | `cortes: [{id:"m0", inicio:a, fim:b, ativo:true}, ...]` | V1 (original com cortes, nada queimado) |
| `camadas[]` tipo `motion` (`arquivo` = `assets/x.webm`, `x.props.json` ao lado com `{tipo, props}`) | `motion: [{id, tipo, t0, t1, arquivo, estado:"ok", props, x, y, escala}]`; o WebM é ligado/copiado para `<projeto>/midia/<nome>` | EL |
| `camadas[]` tipo `imagem` (`arquivo`, `x`, `y`, `largura`, `rot`, `opacidade`, `entrada`, `saida`) | `elementos: [{id, arquivo (em midia/), t0, t1, x, y, escala:largura, rot, opacidade, entrada, saida}]` | EL |
| `marca: {arroba, pos, x, y, tamanho, cor, cor_fundo, estilo, opacidade, fonte}` | `marca: {ativa:true, ...mesmos campos}` | EL (item id `"marca"`) |
| `legenda: {estilo, ajustes}` | `legenda: {estilo, ajustes, ativa:true}` | CC |
| `zoom: {alternado, intensidade, lento, lento_intensidade, trechos}` | `auto.zoom_alternado`, `auto.zoom_alternado_intensidade`, `auto.zoom_dinamico`, `auto.zoom_intensidade`, `auto.zoom_trechos` | V1 |
| `audio: {normalizar, reduzir_ruido, melhorar_voz}` | `auto.normalizar`, `auto.reduzir_ruido`, `auto.melhorar_voz` | A1 |
| `audio.trechos` (seção 4) | `audio_trechos` + `trilhas.A1.desvinculada` | A1 |
| `fundo: {cenario|arquivo, ...}` | `fundo` (formato de `composicao.FUNDO_PADRAO`, `modo:"cenario"`) | V1 |
| `correcoes` | aplicadas à legenda (texto) — manter na conversão | CC |

- Cada camada ganha `id` estável (`"k0"`, `"k1"`… na ordem do edicao.json;
  a marca é `"marca"`). Apagar = sair da lista. O `id` volta para o
  edicao.json para o agente saber o que a pessoa mexeu.
- No modo à mão `auto.remover_silencios` = false (os cortes são os do `manter`).

## 4. Áudio (A1)

- `trilhas.A1.desvinculada: false` (padrão) → o áudio segue os cortes da V1, como hoje.
- `true` → o áudio é montado SÓ pelos `audio_trechos`:
  `[{id, t0, t1 (tempo da FONTE), em (início na SAÍDA, s), volume (0–2, padrão 1),
  fade_in (s), fade_out (s)}]`. Trechos não podem se sobrepor na saída;
  buraco = silêncio. Preview e exportação usam a MESMA regra.
- Ao desvincular, os `audio_trechos` nascem iguais aos cortes da V1
  (`em` = posição de cada trecho na saída), então nada muda até a pessoa mexer.
- No edicao.json: `audio.desvinculado` e `audio.trechos` com os mesmos campos.

## 5. Quem mexe em quê

- **A (backend):** `backend/agente/versao_mao.py` (novo: conversões da seção 3,
  modo-mao, salvar-mao), rotas em `backend/app.py` (só as novas e o hook da
  exportação), `backend/agente/trabalho.py` (lista com versões à mão),
  `backend/agente/sessao.py` (o agente parte da versão à mão), testes
  `testes/test_versao_mao.py`.
- **B (frontend camadas):** `frontend/src/componentes/VersaoIA.jsx`, `App.jsx`
  (botão "Ajustar à mão" chama modo-mao e abre o editor no MESMO projeto;
  botão "Salvar versão à mão"), `frontend/src/api.js` (só as chamadas novas),
  EL/preview/caixa de transformação só se precisar para itens que hoje não
  aparecem; testes Vitest dos arquivos mexidos.
- **C (áudio):** trilha A1 em `frontend/src/componentes/Timeline.jsx`
  (desvincular, cortar, apagar trecho, arrastar, volume, fades, botões com
  atalho e dica), preview do áudio em `Preview.jsx`, filtro de áudio na
  exportação em `backend/motor.py` (`filtro_audio`) + `testes/test_audio_trechos.py`.
