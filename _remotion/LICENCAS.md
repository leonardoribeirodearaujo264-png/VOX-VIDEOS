# Motion graphics (Remotion): o que é nosso, o que é do usuário

Conferido em 2026-10-11 nas fontes oficiais. **O VOX Videos não distribui o
Remotion.** O instalador leva só o código do VOX nesta pasta; o resto é
baixado pelo usuário, no computador dele, depois de ler e aceitar o aviso de
licença em Configuração → Motion graphics (`backend/remotion.py`).

## Viaja no instalador (código do VOX)

| Arquivo | O quê |
|---|---|
| `src/` | as 9 composições da biblioteca de motion (Título, Lower third, Contador, Card, Checklist, CardNoticia, Destaque, Juridico, Transicao), escritas por nós seguindo os skills oficiais `remotion-markup` como referência; nenhum código do Remotion copiado. Todo desenho (vidro, ícones jurídicos em 2,5D, traços à mão, placeholder de imagem, ícone de link) é SVG/CSS feito aqui: **nenhum asset externo** |
| `public/fontes/` | as mesmas fontes do editor (SIL OFL / Apache, ver THIRD_PARTY_LICENSES.md) |
| `package.json` + `package-lock.json` | versões fixadas; o `npm ci` do usuário confere o sha512 de cada pacote contra o lock |
| `bundle.mjs`, `render.cjs`, `remotion.config.ts`, `tsconfig.json` | compilação e render, rodados na máquina do usuário |

## Baixado pelo usuário ao ativar (nada disto está no instalador)

| Peça | Origem | Licença | Verificação |
|---|---|---|---|
| Node.js v24.14.0 (portátil) | nodejs.org | MIT | SHA-256 fixada em `remotion.py` (`NODE_SHA256`), zip descartado se não bater |
| `remotion`, `@remotion/renderer`, `@remotion/cli`, `@remotion/bundler`, `@remotion/fonts` 4.0.534 | registro npm | **Remotion License** (gratuita até 3 pessoas; acima, Automators: US$ 0,01/render, mín. US$ 100/mês) | sha512 do `package-lock.json` (npm ci) |
| `@remotion/licensing` | registro npm | MIT | idem |
| React, webpack e dependências | registro npm | MIT e similares | idem |
| `remotion-captions-themes` 1.0.8 (Vinayak Shukla), `remotion-captioneer` 1.1.0 (Shuvo Roy), `remotion-captions-kit` 0.2.0 (Brayden Blackwell), `@remotion/captions` 4.0.534 | registro npm | **MIT** (cópias em `public/licencas/`; o `package.json` do themes não declara licença, o arquivo LICENSE do pacote é MIT) | sha512 do lock; `overrides` no `package.json` forçam uma cópia só de React 19 e Remotion 4.0.534 (o captioneer fixava 4.0.438/React 18). Conferido em 13/10/2026: themes e kit sem rede nem execução; do captioneer só `dist/components` e `dist/presets` entram no bundle (alias em `webpack-legendas.mjs`), a transcrição/CLI dele não |
| Chrome Headless Shell 157 | baixado pelo próprio Remotion (`remotion browser ensure`) | BSD-3-Clause (Chromium) | o Remotion fixa a versão; o VOX confere que o executável existe |

Tamanho medido: download ≈ 220 MB, instalado 816 MB em `<base>/Remotion`.
"Desativar e remover" apaga a pasta inteira.

## Licença do usuário

A chave do plano pago (quando a empresa dele precisa) é dele, fica no cofre do
Windows e vai no `licenseKey` de cada render, que o próprio `renderMedia`
reporta ao remotion.pro. Sem chave, `free-license`. O VOX não tem chave
própria e não paga licença da Remotion.

## O que não é redistribuído

- Skills oficiais do Remotion (`remotion-dev/skills`): usados como
  referência para escrever as composições; não têm licença própria e não
  viajam.
- Templates oficiais: não existe template de animação de texto; nada copiado.
