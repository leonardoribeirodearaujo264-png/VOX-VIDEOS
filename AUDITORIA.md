# Auditoria do VOX Videos — Fase 0 do Vox Web

Data: 08/12/2026 · Commit auditado: `667714c` (versão 1.2.9) · Branch de trabalho: `vox-web`

Esta auditoria não apagou nem alterou nada. Ela descreve o que existe hoje, o
que prende o Vox ao Windows, o que dá para reaproveitar e o que eu proponho
apagar. Nada é apagado antes da sua aprovação.

---

## 0. Resumo: o que muda em relação ao que o prompt imaginava

O prompt parte da ideia de que o Vox é um programa de Windows (WPF/WinForms,
.NET, DLLs). **Não é.** O Vox atual **já é um editor no navegador**:

- a interface é **React 19 + Vite + Tailwind**, aberta em `localhost:8000`;
- o servidor é **Python 3.12 + FastAPI**, com 112 rotas de API;
- o vídeo sai pelo **FFmpeg**, e a legenda é queimada pelo **libass** (formato ASS);
- a transcrição é local (**faster-whisper**);
- o recorte da pessoa usa **U2-Net** (rodando em **onnxruntime**);
- o projeto já é **um JSON só** (`projects/<id>/project.json`), com edição não destrutiva;
- já existe um **agente de IA** (Claude Agent SDK) com cerca de 45 ferramentas de edição.

O que prende ao Windows é a **instalação e a distribuição**: arquivos `.bat`,
Inno Setup, Python embutido para Windows, o atualizador `.exe` e o CI que só
roda no Windows. Também há meia dúzia de trechos com `sys.platform == "win32"`.
A maior parte do código Python e todo o frontend já são multiplataforma.

Por isso surgem **quatro decisões** que são suas. Estão no fim (seção 7), e
eu não sigo sem elas.

---

## 1. Stack atual

| Camada | Tecnologia | Tamanho |
|---|---|---|
| Servidor | Python 3.12, FastAPI 0.142, Uvicorn, Pydantic 2 | `backend/` ≈ 20 mil linhas (só `app.py` tem 4.286) |
| Motor de vídeo | FFmpeg (filter_complex montado em `backend/grafo.py`) + libass | `motor/` ≈ 5,5 mil linhas |
| Legendas | `motor/caption_styles.py` gera o ASS; `frontend/src/legenda.js` espelha o mesmo algoritmo para o preview | 33 presets em `presets/legendas/` |
| Transcrição | faster-whisper 1.2.1 (palavra a palavra) + PyAV 18.1 | `motor/transcribe_local.py` |
| Recorte de fundo | U2-Net-P em onnxruntime (`backend/matte.py`); no preview, MediaPipe no navegador | modelo de 4,6 MB |
| Gráficos | SVG do Lucide → PNG (svglib + reportlab + pycairo) | 63 ícones |
| Motion graphics | **Remotion 4** (13 composições em TSX) gerando WebM com alfa | `_remotion/` ≈ 4,5 mil linhas |
| 3D | Blender 4.5 (fora do app; gera `.webm` e `.json`) | `_motion/` |
| Frontend | React 19, Vite 8, Tailwind 3, **JavaScript (não TypeScript)**, Vitest, Playwright | `frontend/src` ≈ 13 mil linhas, 133 arquivos |
| IA | Anthropic API com a chave do próprio usuário; Claude Agent SDK 0.2.165 (traz o `claude.exe`, 244 MB) | `backend/ia*.py`, `backend/agente/`, `_agente/` |
| Credenciais | `keyring` (Gerenciador de Credenciais do Windows / Chaves do macOS) | `backend/cofre.py` |
| Licenciamento | chave offline com HMAC + ativação por e-mail via **Supabase** (Edge Function + assinatura Ed25519) | `backend/licenca*.py`, `backend/ativacao.py`, `supabase/` |
| Tempo real | **SSE** (Server-Sent Events) para progresso e agente; **não há WebSocket** | `app.py:3523`, `app.py:3533` |
| Testes | 76 arquivos pytest em `testes/` + cerca de 45 arquivos Vitest/Playwright no frontend | |
| CI | `.github/workflows/instalador.yml`, **só Windows**, monta o instalador | |

No total são cerca de **44 mil linhas** de código próprio (Python + JS),
sem contar testes e Remotion.

---

## 2. O que depende de Windows

### 2.1. Só funciona no Windows (precisa sair ou ser trocado)

| Arquivo | O que faz | Por que prende |
|---|---|---|
| `INSTALAR.bat`, `START-VOX-VIDEOS.bat`, `STOP-VOX-VIDEOS.bat`, `DESINSTALAR.bat` | instalar, abrir, fechar, remover | scripts `cmd.exe` |
| `instalador/vox.iss`, `instalador/smoke.py` | instalador Inno Setup e o teste dele | Inno Setup só existe no Windows |
| `gerar_instalador.py` | gera o `VOX-Videos-Instalador.bat` (usa `curl.exe` e PowerShell) | gera `.bat` |
| `empacotar.py` | monta o ZIP com `_python/python.exe` embutido e o `claude.exe` | pacote só de Windows |
| `motor/atualizacao.py` + rota em `backend/app.py:~2950` | baixa e roda o `setup.exe` da release | atualizador `.exe` |
| `_agente/kit/vox.cmd` | atalho da CLI do agente | `cmd` |
| `backend/agente/sessao.py:96-240` | monta o ambiente do agente com PowerShell, `cmd.exe`, `APPDATA` | caminhos e programas do Windows |
| `backend/agente/sem_janela.py` | esconde a janela preta do console | só faz sentido no Windows |
| `backend/pasta_cliente.py:23-40` | acha a Área de Trabalho por `SHGetKnownFolderPath` (ctypes/win32) | já tem um caminho alternativo para os outros sistemas |
| `backend/remotion.py:112,128` | procura `node.exe` e `chrome-headless-shell.exe` | nomes de `.exe` (e o Remotion sai de qualquer jeito) |
| `.github/workflows/instalador.yml` | CI | roda só em `windows-latest` e baixa Python/FFmpeg de Windows |
| `guia_cliente.py` | gera o guia do cliente em PDF | o texto fala de `.bat` e de `D:\` |

### 2.2. Têm "jeito de Windows", mas já funcionam nos outros sistemas

- `creationflags=caminhos.SEM_JANELA`, usado em cerca de 30 chamadas: vale **0** fora do Windows, então não atrapalha.
- `motor/caminhos.py`: já trata `win32`, `darwin` e Linux.
- `backend/cofre.py` (`keyring`): funciona no macOS (Chaves) e no Linux (Secret Service).

### 2.3. Não existe

Não há WPF, WinForms, .NET, DLLs próprias nem escrita no registro. Os únicos
caminhos `C:\` estão em comentários e testes.

---

## 3. O que dá para reaproveitar

O código Python **não roda** dentro de um servidor Node. Então "reaproveitar"
quer dizer uma de duas coisas: **portar a lógica para TypeScript**, usando o
Python como especificação já testada, ou **copiar o arquivo como está**
(presets, JSON, imagens, fontes, textos).

### 3.1. Lógica que vale ouro (portar para `packages/core` e `packages/render`)

| De | Para | O que é |
|---|---|---|
| `frontend/src/cortes.js`, `tempo.js`, `emendas.js`, `relogio.js`, `timelineZoom.js`, `audio_trechos.js` | `packages/core` | matemática de corte, mapa tempo da fonte ↔ tempo da saída, emendas invisíveis. **Já é JS e já tem testes**: vira TS quase direto |
| `motor/tempo.py`, `motor/emendas.py` (+ `casos/tempo.json`, `casos/emendas.json`) | `packages/core` (testes) | os mesmos algoritmos em Python; os `casos/*.json` são **casos de teste compartilhados** e entram no Vitest como estão |
| `motor/caption_styles.py` + `frontend/src/legenda.js` + `legendaPremium.js` | `packages/core/captions` | agrupar palavras em blocos, destacar a palavra ativa, karaokê, animação. Hoje a lógica existe em dobro; no Vox Web fica **uma só em TS**, que gera o ASS para o render **e** desenha no canvas do preview |
| `backend/grafo.py`, `backend/motor.py`, `backend/composicao.py`, `motor/animacao.py` | `packages/render` | montagem do `filter_complex` do FFmpeg: tonemap HDR→SDR do iPhone, ordem de composição, `setparams`, zoom com `zoompan`, fps, progresso por `-progress pipe:1`, `stderr` em arquivo. **Muita armadilha já resolvida**, documentada em `ARQUITETURA.md` |
| `motor/layout.py`, `motor/arranjo.py`, `motor/divisao.py`, `motor/bordas.py` (+ `frontend/src/layout.js`, `arranjo.js`, `divisao.js`) | `packages/core/layout` | reposicionar ao trocar o formato (9:16 ↔ 16:9 ↔ 1:1), áreas seguras, tela dividida, "nada em cima do rosto" |
| `motor/analise_fala.py` | `packages/core` / `packages/render` | detecção de silêncio e de pausas. É a base do `find_silences` e do `remove_silences` |
| `backend/ferramentas.py` (catálogo de ~45 ferramentas com JSON Schema) | `packages/mcp` | **ponto de partida direto das tools do MCP**: nomes, argumentos, limites e as validações (`_exigir_sobra`, `_faixa`, `_hex`) viram schemas Zod |
| `backend/tarefas.py` (uma tarefa pesada por projeto, erro 409) | `apps/server` | evita dois renders corrompendo o mesmo arquivo |
| `motor/conferir.py` | `packages/render` | confere o MP4 depois do render (duração, moov atom, áudio) |
| `backend/matte.py` | `packages/render` (opcional) | recorte da pessoa: dá para rodar em Node com `onnxruntime-node` e o mesmo modelo |
| `motor/rosto.py` | `packages/core` (opcional) | rastreio de rosto para não cobrir a cara com legenda ou elemento |

### 3.2. Arquivos que entram como estão

| O quê | Para onde |
|---|---|
| `presets/legendas/*.json` (33 estilos) | `templates/captions/` e o recurso `vox://presets/captions` |
| `presets/modelos/*.json` (9 modelos: notícia urgente, jurídico premium, reels dinâmico…) | `templates/` (base dos templates estilo Canva) |
| `_fontes/` (fontes OFL + licenças) | `assets/fonts/` |
| `_elementos/icones/` (Lucide, ISC) + `LICENCA-lucide.txt` | `assets/icons/` |
| `_cenarios/*.jpg` (CC0 conferido + procedurais) + `LICENCAS.md` | `assets/backgrounds/` |
| `_elementos/3d/*.json` e as saídas `.webm` do `_motion` | `assets/3d/` (o Blender fica fora) |
| `_agente/PROMPT-EDITOR.md`, `_agente/.claude/skills/video-editor-pro/` (+ `referencias/`), `guia-edicao-vox/`, `_agente/estilos/*.md` | **skill `vox-editing` do plugin do Claude Code** — são critérios editoriais prontos (cortes, legenda, jurídico, notícia, formatos) |
| `casos/*.json` | fixtures de teste |
| Testes de comportamento em `testes/` e `frontend/src/*.test.js` | guia do que os testes Vitest novos precisam cobrir |

### 3.3. Interface

O frontend atual é JS e está organizado em painéis (Estilos, Legendas, Fundo,
Elementos, Efeitos, Áudio, Chat IA), mas **não é uma timeline multitrilha**.
O `App.jsx` sozinho tem 1.910 linhas. Proponho **reescrever a UI em TS** com o
layout tipo CapCut do prompt e trazer os componentes bons como referência:
`Timeline.jsx`, `Trilho.jsx`, `Palco.jsx`, `CaixaTransformacao.jsx`,
`EditorLegenda.jsx`, `ModalExportar.jsx`, `Galeria.jsx` e os tokens de
`tokens.css` / `estudio.css`.

---

## 4. O que proponho apagar (no Vox Web, não na `main`)

> Nada disso foi apagado. Na branch `vox-web` estes arquivos só saem depois
> do seu "ok". A `main` continua intacta, com o Vox 1.2.9 funcionando como hoje.

| Grupo | Arquivos | Motivo |
|---|---|---|
| Instalação Windows | `*.bat`, `instalador/`, `gerar_instalador.py`, `empacotar.py`, `guia_cliente.py`, `_agente/kit/vox.cmd`, `.github/workflows/instalador.yml`, `motor/atualizacao.py` | substituídos por `npx vox-editor`, `.mcpb` e o plugin |
| Remotion | `_remotion/` inteiro, `backend/remotion.py`, `backend/motion_lib.py`, `frontend/src/componentes/BloqueioRemotion.jsx`, `BibliotecaMotion.jsx` | o prompt pede para tirar (licença). As 13 animações (título, lower third, contador, checklist, gráfico, card de notícia…) precisam ser **refeitas** em canvas + FFmpeg — ver decisão C |
| Licença comercial | `backend/licenca.py`, `licenca_online.py`, `ativacao.py`, `ativacao_chave_publica.txt`, `_ferramentas/gerar_chave_ativacao.py`, `supabase/`, `TERMOS.md`, `AtivarLicenca.jsx`, `AtivarVox.jsx`, `PainelAdmin.jsx` | não combinam com MIT — ver decisão B |
| Agente embutido (Agent SDK) | `backend/agente/` (sessão, guarda, sem_janela, versão à mão…), `backend/ia_edicao.py`, `EditarComIA.jsx` | no Vox Web quem edita é o **Claude do usuário pelo MCP**. Some o `claude.exe` de 244 MB e a necessidade de chave de API. As regras de segurança do `guarda.py` inspiram as regras do MCP |
| Chat IA com chave própria | `backend/ia.py`, `backend/prompt.py`, `backend/cofre.py`, `GerarChave.jsx` | idem. Pode virar um conector opcional depois, se você quiser manter o chat dentro do app |
| Blender | `_motion/` (scripts, `blender.sha256`) | ferramenta de produção dos assets, não do app. Ficam só as saídas |
| Restos | `frontend/src/_App_v1_backup.jsx.txt`, `frontend/src/assets/react.svg`, `vite.svg`, `hero.png`, `vox.pyw` | sobras de template e backup |
| Relatórios datados | `RELATORIO-*.md`, `PENDENCIAS.md`, `PLANO-AGENTE-INDEPENDENTE.md`, `CONTRATO-VERSAO-MAO.md` | vão para `docs/historico/`, sem apagar, se você preferir guardar |
| Backend Python | `backend/`, `motor/`, `requirements*.txt`, `testes/` | **depende da decisão A** |

---

## 5. Google Drive (você pediu agora)

Entra como **conector** em `packages/connectors/google-drive/`, desligado por
padrão, como o prompt pede:

- **Entrar com o Google** por OAuth com redirecionamento para `localhost`
  (o fluxo de app instalado do Google). O token fica no cofre do sistema e
  nunca no `project.json`.
- **Importar:** escolher uma pasta do Drive; o Vox lista os vídeos e baixa
  para `~/Vox/projetos/<nome>/media/`. Também pode importar um link de arquivo.
- **Exportar de volta:** depois do render, sobe o MP4 (e as versões por rede)
  para uma pasta escolhida, com barra de progresso e upload em partes para
  vídeos grandes.
- **No MCP:** as tools `drive_list`, `drive_import` e `drive_upload`, só com o
  conector ligado. Assim você pede ao Claude: *"pega o vídeo novo da pasta
  Clientes/Março, corta para Reels e salva de volta no Drive"*.
- **Escopo mínimo:** `drive.file` (o Vox só enxerga o que você escolher ou o
  que ele mesmo criou). Pedir `drive.readonly` só se você quiser listar pastas
  inteiras sem escolher arquivo por arquivo.

**O que isso exige de você:** um "ID de cliente OAuth" do Google Cloud (é
gratuito). Em projeto open source, cada pessoa que instala pode usar o próprio
ID, ou você publica um ID do Vox. Se o app usar escopos sensíveis, o Google
pede verificação para tirar o aviso de "app não verificado". Eu deixo o passo
a passo no `docs/`.

---

## 6. Riscos e pontos de atenção

1. **O repositório está público agora.** Procurei chaves no código atual
   (Anthropic, Supabase `service_role`, Google, GitHub, chaves privadas) e
   **não encontrei nenhuma**. O segredo da licença vem de variável de ambiente,
   não do código. O `.env.example` está vazio. Mas eu só baixei o último
   commit: **o histórico antigo não foi verificado**. Se algum commit antigo
   teve chave, ela continua visível. Recomendo trocar a chave do Supabase e o
   `VOX_SEGREDO_LICENCA` se algum dia passaram pelo Git, ou deixar o repo
   privado até conferirmos.
2. **Clientes pagantes.** O `TERMOS.md` vende licença por número de
   computadores, e há ativação pelo Supabase. Abrir como MIT significa que
   qualquer um usa de graça. Quem já pagou continua com o 1.2.9 na `main`.
3. **Qualidade do render.** O Vox tem muito ajuste fino medido numa máquina
   real (HDR do iPhone, fps 120→30, travamento do FFmpeg no `stderr`, proxy
   540p). Se a porta para Node for feita do zero, isso se perde. Por isso a
   proposta é portar **com os mesmos casos de teste** (`casos/*.json`).
4. **`ffmpeg-static` e libass.** As legendas dependem do filtro `ass=`. O build
   do `ffmpeg-static` para Linux e Windows inclui libass, mas preciso
   **confirmar no macOS** (arm64) antes de fechar a escolha. Plano B:
   baixar o build da evermeet/osxexperts no primeiro uso.
5. **Recorte de fundo** (U2-Net) e **3D/cenário** não estão no MVP do prompt.
   Proponho deixá-los para depois do MVP, com `onnxruntime-node`.

---

## 7. Decisões que preciso de você antes de seguir

**A. Reescrever o servidor Python em Node/TypeScript?**
O prompt pede Node + TS em tudo. Isso é **reescrever umas 25 mil linhas de
Python**. Elas já funcionam, mas o motivo da troca é legítimo: com o modelo da
timeline em TS, o navegador e o MCP usam exatamente as mesmas funções, e o
`npx vox-editor` instala sem Python.
- **A1 (minha recomendação):** seguir o prompt, com tudo em TS, portando aos
  poucos com os casos de teste do Python como referência. O Python fica na
  `main` até o Vox Web alcançá-lo.
- **A2:** manter o motor Python como serviço de render e escrever só o `core`,
  o MCP e o editor novo em TS. É mais rápido no começo, mas mantém duas
  linguagens e a instalação continua pedindo Python.

**B. Licença MIT x produto pago.**
Abrir como MIT tira a ativação, os termos e o Supabase. Você confirma que o
Vox Web é **gratuito e aberto**? Ou prefere outra licença (por exemplo
AGPL, ou "open core": editor aberto e templates premium pagos)?

**C. Animações do Remotion.**
São 13 animações (título, lower third, contador, checklist, comparação,
gráfico, linha do tempo, card de notícia, destaque, jurídico, transição,
explicação de app). Sem Remotion, elas precisam ser refeitas em canvas para o
preview e renderizadas quadro a quadro para o FFmpeg. Faço isso na etapa 6
(templates) ou antes?

**D. Google Drive no MVP ou na fase 2?**
O prompt põe o Drive na fase 2. Como você pediu agora, posso puxar para logo
depois do MCP (etapa 5). Para isso você vai precisar criar o ID de cliente
OAuth no Google Cloud (eu escrevo o passo a passo).

Com essas quatro respostas, eu sigo para a etapa 2: monorepo + `core` + testes.
