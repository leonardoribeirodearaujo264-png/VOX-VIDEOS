# Avisos de licença de terceiros

O VOX Videos usa software livre de outras pessoas. As licenças abaixo
**exigem** que estes avisos acompanhem o programa, e é por isso que este
arquivo é instalado junto com o editor.

Nada aqui é opcional nem decorativo: distribuir o produto sem estes avisos
viola as licenças que permitem usá-lo.

Última conferência: 08/10/2026.

---

## FFmpeg — tratado à parte, e o motivo importa

O FFmpeg faz toda a renderização. O build usado (Gyan, *full*) inclui
**libx264 e libx265, que são GPL**. Um binário GPL não pode simplesmente
viajar dentro de um produto fechado sem que o código correspondente seja
oferecido junto.

**Por isso o instalador BAIXA o FFmpeg do site oficial em vez de carregá-lo
dentro do pacote.** Quem recebe o binário o recebe de quem o publica, com a
licença e o código de origem no mesmo lugar:

- Builds: <https://www.gyan.dev/ffmpeg/builds/>
- Código-fonte: <https://github.com/FFmpeg/FFmpeg>
- Licença: <https://www.ffmpeg.org/legal.html>

O editor chama `ffmpeg.exe` como **programa separado**, por linha de comando.
Não há vínculo de código entre os dois.

> Se um dia alguém decidir embutir o FFmpeg no instalador, esta decisão tem de
> ser revista com orientação jurídica, e a opção segura passa a ser um build
> apenas LGPL (sem libx264/libx265), que muda o encoder e a qualidade. Não
> mude isso sem ler este parágrafo inteiro.

---

## Bibliotecas distribuídas com o editor

| Componente | Licença | Onde |
|---|---|---|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | transcrição |
| [CTranslate2](https://github.com/OpenNMT/CTranslate2) | MIT | motor do faster-whisper |
| [rembg](https://github.com/danielgatis/rembg) | MIT | recorte da pessoa |
| U2-Net / U2NETP (pesos) | Apache-2.0 | máscara do recorte |
| [onnxruntime](https://github.com/microsoft/onnxruntime) | MIT | executa o modelo |
| [MediaPipe Selfie Segmentation](https://github.com/google-ai-edge/mediapipe) | Apache-2.0 | recorte no preview |
| [OpenCV](https://github.com/opencv/opencv) | Apache-2.0 | prévia de legenda |
| [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU | marca d'água, elementos |
| [NumPy](https://github.com/numpy/numpy) | BSD-3-Clause | cálculo de imagem |
| [Lucide](https://github.com/lucide-icons/lucide) | ISC | 63 ícones gráficos |
| [svglib](https://github.com/deeplook/svglib) | BSD-3-Clause | SVG → PNG |
| [ReportLab](https://github.com/Distrans/reportlab) | BSD-3-Clause | rasterização |
| [lxml](https://github.com/lxml/lxml) | BSD-3-Clause | leitura de SVG |
| [FastAPI](https://github.com/fastapi/fastapi) | MIT | API local |
| [Starlette](https://github.com/encode/starlette) | BSD-3-Clause | base da API |
| [uvicorn](https://github.com/encode/uvicorn) | BSD-3-Clause | servidor local |
| [Pydantic](https://github.com/pydantic/pydantic) | MIT | validação |
| [httpx](https://github.com/encode/httpx) | BSD-3-Clause | chamadas à API de IA |
| [keyring](https://github.com/jaraco/keyring) | MIT | cofre de credenciais |
| [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) + motor embutido | Termos Comerciais da Anthropic | "Editar com IA" (agente); usa a chave de API do próprio cliente |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | MIT | ferramentas do editor servidas ao agente |
| Remotion 4.0.534, Node.js v24.14.0, Chrome Headless Shell 157 | Remotion License / MIT / BSD-3-Clause | **não vêm com o VOX**: baixados pelo próprio usuário ao ativar "Motion graphics" em Configuração, depois de aceitar a licença — ver `_remotion/LICENCAS.md` |
| [anyio](https://github.com/agronholm/anyio) | MIT | base assíncrona do agente |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | MIT | validação dos esquemas das ferramentas |
| [React](https://github.com/facebook/react) + [React DOM](https://github.com/facebook/react) | MIT | interface |
| [Vite](https://github.com/vitejs/vite) | MIT | construção da interface |
| [Tailwind CSS](https://github.com/tailwindlabs/tailwindcss) | MIT | estilos |
| [Python](https://github.com/python/cpython) | PSF-2.0 | interpretador embutido |

## Fontes

| Fonte | Licença |
|---|---|
| Anton, Bangers, Bebas Neue, Inter, Inter Tight, Instrument Serif, JetBrains Mono, Oswald, Playfair Display, Poppins, Montserrat, Bricolage Grotesque, Dancing Script, Outfit, Rajdhani (textos da licença de Playfair Display e Inter Tight em `_fontes/licencas/`) | [SIL Open Font License 1.1](https://openfontlicense.org/) |
| Luckiest Guy | Apache-2.0 |

A SIL OFL permite uso comercial e redistribuição junto com o programa. Proíbe
**vender as fontes isoladamente** e exige que mantenham seus nomes originais.
O editor cumpre as duas coisas.

---

## Cenários (troca de fundo)

As fotos de `_cenarios/` são **CC0** (domínio público, sem exigência de
crédito) do Wikimedia Commons, com a licença conferida pela API do Commons
antes do download, mais dois fundos gerados pelo próprio VOX. A tabela com
id, arquivo, título, autor, licença, origem e data está em
`_cenarios/LICENCAS.md`; `backend/cenarios.py` só oferece ao usuário o que
tem linha nessa tabela com licença aceita. CC BY ficou de fora de propósito:
exigiria crédito dentro do vídeo do cliente.

## O que foi deliberadamente NÃO usado

Isto não é curiosidade: é o registro de decisões que protegem quem vende este
editor.

**RobustVideoMatting — GPL-3.0.** Estava integrado e foi removido em
07/10/2026. Era 30× mais rápido que o substituto. A GPL-3.0 obrigaria a abrir
o código-fonte do editor inteiro para qualquer cliente que o recebesse. Em
troca, o recorte passou de ~1 min para ~15 min num vídeo de 35 s. O preço foi
pago de propósito.

**OpenMontage — AGPL-3.0.** Nenhum arquivo foi copiado. A AGPL é ainda mais
abrangente que a GPL.

---

## Textos completos das licenças

Os textos integrais de MIT, Apache-2.0, BSD, ISC, PSF e SIL OFL vêm dentro dos
pacotes instalados, em `_python/Lib/site-packages/<pacote>/`, e nas pastas de
`_fontes/`. Este arquivo é o índice; os textos originais são a fonte.

Para pedir qualquer código-fonte coberto por estas licenças, fale com quem lhe
forneceu o editor.


## Legendas de pacotes (Remotion, instalados pelo npm na máquina do usuário)

| Pacote | Versão | Licença | Autor |
|---|---|---|---|
| remotion-captions-themes | 1.0.8 | MIT | Vinayak Shukla |
| remotion-captioneer | 1.1.0 | MIT | Shuvo Roy |
| remotion-captions-kit | 0.2.0 | MIT | Brayden Blackwell |

Textos completos em `_remotion/public/licencas/`.
