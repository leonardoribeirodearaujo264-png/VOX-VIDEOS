# VOX Videos

Editor de vídeo vertical e horizontal que roda **no seu computador**. Corta,
legenda, recorta o fundo e exporta sem mandar o seu vídeo para lugar nenhum.

---

## Instalar

1. Baixe o **instalador** (um arquivo pequeno, de poucos KB).
2. Dê **dois cliques** nele. Ele pergunta onde instalar — Enter usa a pasta
   padrão. Daí em diante é automático: baixa o editor, prepara tudo e mostra
   o progresso.
3. São de 5 a 15 minutos, dependendo da internet. Pode sair e voltar.
4. No fim, aparece o atalho **VOX Videos** na sua área de trabalho.

Não precisa descompactar nada, não precisa digitar comando, não precisa saber
programar.

> Quem preferir pode baixar o `.zip` completo, descompactar e rodar o
> `INSTALAR.bat` de dentro dele. Dá no mesmo.

### Se o Windows mostrar um aviso azul

Na primeira vez, o Windows costuma mostrar **"O Windows protegeu o computador"**.
Isso acontece com todo programa baixado da internet que não pagou por um
certificado de assinatura. Clique em **Mais informações** → **Executar assim
mesmo**.

### O que o instalador baixa

| O quê | De onde | Tamanho |
|---|---|---|
| Python | python.org (site oficial) | 11 MB |
| Bibliotecas de vídeo e IA | pypi.org (repositório oficial) | ~780 MB |
| FFmpeg | gyan.dev / GitHub (build oficial) | ~220 MB |
| Modelo de recorte | GitHub (rembg) | 4,6 MB |

Tudo fica **dentro da pasta do editor**. Nada é instalado no Windows, nada
mexe no registro. Para desinstalar, rode `DESINSTALAR.bat` ou simplesmente
apague a pasta.

---

## Usar

Clique no atalho. O editor abre no navegador, em `localhost:8000` — é o seu
próprio computador, não um site.

1. **Arraste o vídeo** para a tela.
2. Espere a transcrição (ela é automática e roda aqui mesmo).
3. **Aba "Chat IA"**: peça a edição em português. *"Edita esse vídeo no
   automático"*, *"deixa a legenda amarela"*, *"tira os silêncios"*.
4. **EXPORTAR**.

As abas ao lado (Estilos, Legendas, Fundo, Elementos, Efeitos, Áudio) fazem
tudo na mão, para quando você quiser ajustar você mesmo.

### Formatos

| Formato | Tamanho | Para onde |
|---|---|---|
| Vertical 9:16 | 1080×1920 | Reels, TikTok, Shorts |
| YouTube 16:9 | 1920×1080 | YouTube, apresentação, TV |
| Quadrado 1:1 | 1080×1080 | feed do Instagram, LinkedIn |

Trocar o formato reposiciona legenda, marca e elementos sozinho. Se a gravação
for vertical e você escolher 16:9, ligue o **fundo desfocado** para preencher
as laterais — o editor avisa quando isso acontece.

---

## A chave de IA

O chat e a edição automática usam inteligência artificial, cobrada por uso na
**sua própria conta**. Você precisa de uma chave de API.

1. Crie a chave em <https://console.anthropic.com>.
2. No editor, clique na **engrenagem** (canto superior direito).
3. Cole a chave e clique em **Salvar**.

O editor faz uma chamada mínima de teste antes de guardar, para você descobrir
na hora se a chave está certa — e não dez minutos depois, no meio de uma
edição.

**Onde a chave fica:** no Gerenciador de Credenciais do Windows, o mesmo cofre
onde o sistema guarda senhas. Nunca em arquivo de texto. Nunca enviada para
nenhum servidor nosso — não existe servidor nosso. As chamadas saem do seu
computador direto para o provedor.

**O editor funciona sem chave.** Você perde o chat e a edição automática;
corte, legenda, estilos, elementos, fundo, marca e exportação continuam todos
funcionando.

---

## Seus vídeos não saem daqui

Transcrição, recorte da pessoa, legenda e renderização rodam **no seu
computador**. Nenhum quadro do seu vídeo é enviado para a internet.

Quando você usa o chat, o que vai para a IA é: a **transcrição em texto**, a
duração, e o estado da edição (qual estilo, quais cortes). O arquivo de vídeo
nunca é enviado.

---

## Quando algo dá errado

| Sintoma | O que fazer |
|---|---|
| "Nenhum Python com as dependências" | Rode o `INSTALAR.bat` |
| "FFmpeg não encontrado" | Rode o `INSTALAR.bat` |
| A página abre dizendo "Falta construir a interface" | Rode o `INSTALAR.bat` |
| "A chave de API não foi aceita" | Confira se copiou inteira, sem espaços |
| "Você atingiu o limite de uso" | Limite da sua conta no provedor, não do editor |
| O editor não abre no navegador | Feche tudo e clique no atalho de novo |
| Exportação muito lenta | Normal sem placa de vídeo. O recorte do fundo é a parte cara — desligue o fundo se tiver pressa |

O relatório detalhado da instalação fica em `_instalacao/instalacao.log`.
O relatório da última renderização fica em `projects/<seu projeto>/renders/ffmpeg.log`.

---

## Requisitos

- Windows 10 ou 11, 64 bits
- ~2,5 GB livres em disco (o editor) + espaço para os seus vídeos
- 8 GB de memória recomendados
- Internet **só na instalação** e para usar a IA

Placa de vídeo NVIDIA não é obrigatória, mas acelera muito a exportação.

---

## Outros documentos

- [`TERMOS.md`](TERMOS.md) — condições de uso
- [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) — avisos de licença
- [`ARQUITETURA.md`](ARQUITETURA.md) — como foi construído, para quem dá suporte
- [`BIBLIOTECAS.md`](BIBLIOTECAS.md) — o que foi usado e o que foi recusado
