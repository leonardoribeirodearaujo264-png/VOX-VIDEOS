# Plano do Vox Web

Editor de vídeo no navegador, para Windows, macOS e Linux, em que **o Claude
(ou o Codex) edita o vídeo e você continua editando na mão**, no mesmo
projeto, vendo tudo ao vivo.

Base escolhida: **[OpenReel Video](https://github.com/Augani/openreel-video)**
(licença MIT). Ele já tem a timeline multitrilha, o preview, as legendas
karaokê, as animações de texto, a exportação até 4K e um servidor MCP no app
de desktop com cerca de 167 ferramentas de edição. O Vox entra com o que é
dele: português, estilos de legenda, modelos, regras de edição, elementos,
Google Drive, Codex e geração de elementos por IA.

O aviso de licença do OpenReel (MIT, "Augustus Otu and Contributors") fica
no repositório, como a licença exige.

---

## 1. Como a pessoa usa

1. Instala com **um comando** (`npx vox-editor`) ou baixa o app (Windows,
   macOS, Linux).
2. O editor abre no navegador.
3. Pede ao Claude ou ao Codex: *"corta os silêncios, coloca legenda amarela e
   um ícone de balança quando eu falar de justiça"*.
4. Vê as mudanças acontecerem na timeline, ao vivo.
5. Ajusta na mão: move, corta, troca a cor, coloca imagem, procura elemento.
6. Exporta em MP4 (9:16, 1:1, 4:5, 16:9) ou manda direto para o Google Drive.

---

## 2. Peças

```
vox/
├─ apps/
│  ├─ web/          editor no navegador (vem do OpenReel, traduzido e com a marca Vox)
│  ├─ server/       servidor local: serve o editor, MCP (stdio + HTTP), ponte ao vivo com a aba aberta, FFmpeg
│  └─ desktop/      app instalável (Electron, vem do OpenReel) — opcional
├─ packages/
│  ├─ core/         modelo do projeto + ações de edição (vem do OpenReel)
│  ├─ agent/        catálogo de ferramentas de edição (vem do OpenReel)
│  ├─ mcp/          servidor MCP do Vox, usado pelo Claude e pelo Codex
│  ├─ elements/     busca e geração de elementos (ver seção 4)
│  ├─ i18n/         + pt-BR
│  └─ connectors/   google-drive (desligado por padrão)
├─ vox-assets/      estilos de legenda, modelos, fontes, ícones e fundos do Vox 1.2.9
├─ skills/          skills para Claude e Codex (ver seção 5)
└─ docs/
```

**Ponte ao vivo.** No OpenReel, o MCP só existe dentro do app de desktop
(Electron). O Vox leva essa ponte para o servidor local: o Claude ou o Codex
chama o MCP, o servidor repassa a ação para a aba do editor aberta, e ela é
executada **pelas mesmas funções** que os botões usam. Com isso, o histórico
mostra quem fez cada edição ("Claude", "Codex" ou "você"), e cada uma tem o
seu botão de desfazer.

---

## 3. Claude e Codex

| | Claude (Desktop / Code / claude.ai) | Codex (CLI / app) |
|---|---|---|
| Conexão | MCP por stdio ou HTTP (`http://localhost:<porta>/mcp`) | MCP por stdio (`~/.codex/config.toml`) |
| Instalação | extensão `.mcpb` (um clique) e plugin do Claude Code | uma linha no `config.toml`, que o `npx vox-editor --setup-codex` escreve sozinho |
| Instruções | skills em `.claude/skills/` | as mesmas skills, apontadas pelo `AGENTS.md` |

Config manual do Claude:

```json
{ "mcpServers": { "vox": { "command": "npx", "args": ["-y", "vox-editor", "--mcp"] } } }
```

Config manual do Codex:

```toml
[mcp_servers.vox]
command = "npx"
args = ["-y", "vox-editor", "--mcp"]
```

---

## 4. Elementos: colocar, procurar e gerar

### 4.1. Colocar na mão
Arrastar imagem, PNG, SVG, GIF ou vídeo para o editor. Cada um vira uma
camada que dá para mover, redimensionar, girar, animar e mudar a opacidade.

### 4.2. Procurar elementos
Um painel **"Elementos"** com busca em português, que consulta só fontes de
licença livre e guarda a licença junto com cada elemento:

| Fonte | O que tem | Licença | Precisa de chave? |
|---|---|---|---|
| Ícones do Vox (Lucide) | 63 ícones já no Vox 1.2.9, recoloríveis | ISC | não |
| Iconify | ~200 mil ícones de ~150 coleções | a licença de cada coleção (o Vox filtra as livres) | não |
| Openverse | fotos e ilustrações | CC0 / CC BY (com crédito) | não |
| Wikimedia Commons | fotos, mapas, bandeiras, logos públicos | por arquivo | não |
| Pexels / Pixabay | fotos e vídeos (B-roll) | licença própria, livre para uso | sim, gratuita |

As mesmas buscas existem como ferramentas MCP (`search_elements`,
`add_element`). Assim, o Claude e o Codex procuram e colocam elementos
sozinhos: *"coloca um ícone de martelo de juiz quando eu falar 'sentença'"*.

### 4.3. Gerar elemento a partir de uma foto
Você manda a foto de um elemento (um logo, um produto, um desenho), e o Vox
oferece três caminhos:

1. **Recortar:** tira o fundo direto no computador (modelo U2-Net do Vox
   1.2.9, agora rodando no navegador) e vira PNG transparente.
2. **Vetorizar:** transforma em SVG, que pode ser recolorido e escalado sem
   perder qualidade.
3. **Recriar com IA:** o Claude ou o Codex olham a foto e **desenham o
   elemento em SVG**, já no estilo do vídeo (cores, traço), e também podem
   animá-lo. Para gerar **imagem realista** (foto, ilustração pintada), entra
   um conector opcional de geração de imagem com a chave do próprio usuário
   (por exemplo a API de imagens da OpenAI). O Claude não gera imagens em
   pixels, só desenhos em código (SVG).

---

## 5. Skills incluídas

| Skill | Para quê |
|---|---|
| `vox-editing` | o fluxo de edição: ler timeline → transcrever → cortar → legendar → conferir quadro → exportar. Vem do `video-editor-pro` do Vox 1.2.9 |
| `vox-elementos` | como procurar, escolher e posicionar elementos sem cobrir o rosto e sem ferir licença |
| `vox-gerar-elemento` | como transformar uma foto de referência em SVG limpo e animável |
| `vox-legendas` | os 33 estilos de legenda do Vox e quando usar cada um |
| `vox-estilos` | notícia urgente, jurídico premium, reels dinâmico, minimalista, explicativo… |
| `vox-redes` | versões para Reels, Shorts, TikTok, Feed e Stories |

As skills ficam em `skills/` e servem para os dois: o plugin do Claude Code as
carrega, e o `AGENTS.md` as aponta para o Codex.

---

## 6. Ordem de trabalho

1. **Base:** trazer o OpenReel para a branch `vox-web`, compilar, rodar os
   testes e abrir o editor (com print).
2. **Português e marca Vox:** `pt-BR` no i18n, nome, cores e tema escuro.
3. **Servidor local + ponte ao vivo + MCP fora do Electron** (stdio e HTTP),
   com o teste "Claude edita com o navegador aberto".
4. **Codex:** config, `AGENTS.md` e teste com o Codex CLI.
5. **Elementos:** painel de busca, ferramentas MCP, recorte, vetorização e
   geração em SVG.
6. **Conteúdo do Vox:** estilos de legenda, modelos, fontes, fundos e skills.
7. **Google Drive** (conector).
8. **Empacotamento:** `npx vox-editor`, `.mcpb`, plugin do Claude Code, app de
   desktop, README em português e inglês, e CI em Windows, macOS e Linux.

A cada etapa: o que ficou pronto, como testar e o que vem a seguir.
