"""Interpreta um pedido em portugues e devolve ajustes para o projeto.

ATENCAO AO QUE ISTO E: um interpretador por REGRAS, nao um modelo de
linguagem. Ele procura palavras e numeros conhecidos na frase e mapeia para
campos do projeto. Nao "entende" o pedido -- reconhece padroes.

A escolha e deliberada. Um modelo de linguagem de verdade exigiria uma API
externa, com chave e custo por chamada, e a regra deste projeto e nao ativar
servico pago sem autorizacao. O interpretador roda local, de graca, e cobre
as frases que aparecem de verdade ("corta os silencios", "legenda amarela
maior", "deixa estilo hormozi", "tira o zoom").

O que ele NAO faz: entender pedido aberto ("deixa mais emocionante"),
ordem temporal ("coloca fogo quando ela falar de prazo") ou negacao
complexa. Para isso seria preciso um modelo de verdade -- e esta escrito na
interface, para ninguem achar que e uma IA que falhou.
"""

from __future__ import annotations

import re
import unicodedata


def _limpa(t: str) -> str:
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


# nome do estilo -> pedacos que podem aparecer na frase
ESTILOS = {
    "14-hormozi-pro": ("hormozi",),
    "15-beasty": ("beast", "mrbeast", "bangers", "gorda", "gordo"),
    "16-box-destaque": ("caixa colorida", "box", "fundo na palavra"),
    "17-editorial": ("editorial", "serif", "elegante", "sofisticad"),
    "18-serif-emenda": ("emenda", "serif grande"),
    "19-minimal-clean": ("minimal", "clean", "limpo", "discreto", "educativ"),
    "20-luxo": ("luxo", "sofisticado", "premium", "sutil"),
    "21-neon": ("neon", "brilho", "glow"),
    "22-maquina": ("maquina de escrever", "typewriter", "digitando"),
    "23-palavra-gigante": ("palavra gigante", "gigante", "enorme"),
    "24-duas-cores": ("duas cores", "alternad"),
    "25-noticia": ("noticia", "telejornal", "faixa"),
    "26-escada": ("escada", "degrau"),
    "01-reels-impacto": ("impacto", "reels"),
    "05-karaoke": ("karaoke", "karaoke"),
}

CORES = {
    "amarel": "FFE600", "vermelh": "FF2B2B", "verde": "3CFF6B",
    "azul": "2B8BFF", "branc": "FFFFFF", "pret": "000000",
    "laranj": "FF6B2B", "rosa": "FF4FA3", "roxo": "7C3AED",
    "dourad": "C9A227", "ciano": "00E5FF", "coral": "C8735A",
}


def interpretar(texto: str, projeto: dict) -> tuple[dict, list[str]]:
    """Devolve (patch, explicacoes). O patch nunca e aplicado as cegas:
    a interface mostra a lista de mudancas antes de gravar."""
    t = _limpa(texto)
    patch: dict = {}
    diz: list[str] = []

    def leg(**kw):
        patch.setdefault("legenda", {}).setdefault("ajustes", {}).update(kw)

    def auto(**kw):
        patch.setdefault("auto", {}).update(kw)

    # ---- estilo de legenda ----
    for eid, chaves in ESTILOS.items():
        if any(k in t for k in chaves):
            patch.setdefault("legenda", {})["estilo"] = eid
            patch["legenda"]["ajustes"] = {}
            diz.append("estilo da legenda: %s" % eid)
            break

    # ---- cor ----
    if "cor" in t or "legenda" in t or any(c in t for c in CORES):
        for pedaco, hexa in CORES.items():
            if pedaco in t:
                # "fundo azul" e outra coisa que "legenda azul"
                if re.search(r"fundo\s+\w{0,6}\s*" + pedaco, t):
                    patch.setdefault("fundo", {}).update({"modo": "cor", "cor": hexa})
                    diz.append("fundo na cor #%s" % hexa)
                else:
                    leg(cor_destaque=hexa)
                    diz.append("palavra em destaque na cor #%s" % hexa)
                break

    # ---- tamanho ----
    if re.search(r"\b(maior|aument\w*|grande|gigante)\b", t):
        base = (projeto.get("legenda") or {}).get("ajustes", {}).get("tamanho")
        leg(tamanho=int((base or 76) * 1.25))
        diz.append("legenda maior")
    elif re.search(r"\b(menor|diminu\w*|pequen\w*)\b", t):
        base = (projeto.get("legenda") or {}).get("ajustes", {}).get("tamanho")
        leg(tamanho=int((base or 76) * 0.8))
        diz.append("legenda menor")

    # ---- posicao ----
    if re.search(r"(mais\s+)?(em\s*)?baix\w|abaixo|embaixo", t):
        leg(y_pct=82)
        diz.append("legenda mais embaixo")
    elif re.search(r"(mais\s+)?(em\s*)?cima|acima", t):
        leg(y_pct=62)
        diz.append("legenda mais em cima")

    # ---- caixa alta ----
    if "caixa alta" in t or "maiuscul" in t:
        leg(maiusculas=True)
        diz.append("legenda em CAIXA ALTA")
    if "minuscul" in t or "caixa baixa" in t:
        leg(maiusculas=False)
        diz.append("legenda em minúsculas")

    # ---- silencios ----
    if re.search(r"(cort\w*|tir\w*|remov\w*).{0,20}(silencio|pausa|parad)", t):
        auto(remover_silencios=True)
        diz.append("cortar os silêncios")
        m = re.search(r"(\d+[.,]?\d*)\s*(s|seg|segundo)", t)
        if m:
            v = float(m.group(1).replace(",", "."))
            auto(silencio_minimo=max(0.2, min(3.0, v)))
            diz.append("silêncio acima de %.1fs" % v)
    if re.search(r"(nao|sem|mant\w*).{0,15}(cort\w*|silencio)", t):
        auto(remover_silencios=False)
        diz.append("não cortar silêncios")

    # ---- zoom ----
    if "zoom" in t:
        if re.search(r"(sem|tir\w*|nao|deslig\w*)\s*\w*\s*zoom", t):
            auto(zoom_dinamico=False)
            diz.append("sem zoom")
        else:
            auto(zoom_dinamico=True)
            diz.append("zoom dinâmico ligado")

    # ---- audio ----
    if re.search(r"ruido|chiado|barulho", t):
        auto(reduzir_ruido=True)
        diz.append("reduzir ruído")
    if re.search(r"melhor\w*\s*(a\s*)?voz|voz\s*melhor|equaliz", t):
        auto(melhorar_voz=True)
        diz.append("melhorar a voz")
    if re.search(r"normaliz|volume", t):
        auto(normalizar=True)
        diz.append("normalizar o áudio")

    # ---- fundo ----
    if re.search(r"(desfoc\w*|borr\w*)\s*(o\s*)?fundo|fundo\s*desfoc\w*", t):
        patch.setdefault("fundo", {}).update({"modo": "desfoque"})
        diz.append("desfocar o fundo")
    if re.search(r"(tir\w*|sem|remov\w*)\s*(o\s*)?fundo", t):
        patch.setdefault("fundo", {}).update({"modo": "cor"})
        diz.append("trocar o fundo por cor sólida")

    # ---- marca ----
    m = re.search(r"@([a-z0-9._]{2,})", texto or "")
    if m:
        patch.setdefault("marca", {}).update({"ativa": True, "arroba": "@" + m.group(1)})
        diz.append("marca d'água @%s" % m.group(1))
    if re.search(r"(tir\w*|sem|remov\w*)\s*(a\s*)?(marca|arroba|@)", t):
        patch.setdefault("marca", {}).update({"ativa": False})
        diz.append("remover a marca d'água")

    return patch, diz


# ===========================================================================
# O PROMPT DE SISTEMA DO CHAT.
#
# Mora aqui, e nao em chat.py, porque e TEXTO DE PRODUTO: muda junto com o
# catalogo de ferramentas e com a forma de conversar, nao com o laco de
# streaming. chat.py importa isto e usa como `SISTEMA`.
#
# AS DUAS REGRAS QUE CUSTARAM MEDICAO, em 09/10/2026, neste projeto:
#
# 1. PERGUNTAR. A versao anterior dizia "Pedido vago: aja com a interpretacao
#    mais provavel... Nao fique perguntando". Resultado medido: "corta os
#    silencios" virava silencio_minimo=0.8s sem avisar, e quem queria tirar
#    todas as respiradas ficava com o video quase igual, sem entender por que.
#    O custo de uma pergunta de uma linha e um segundo; o custo do palpite
#    errado e um render de 20 minutos jogado fora.
#
# 2. DIZER OS NUMEROS. "Pronto, cortei os silencios" nao da para conferir.
#    "Cortei 4 silencios: 0:03-0:05, 0:07-0:08, 0:12-0:14 e 0:18-0:19. O
#    video foi de 0:23 para 0:16" da. Toda ferramenta de corte e de elemento
#    devolve os tempos justamente para esta frase existir.
#
# O QUE NAO PODE ENTRAR AQUI: promessa. Ferramenta que nao existe nao vira
# frase simpatica -- vira "isto o editor ainda nao faz", porque a alternativa
# e a IA dizer que editou e o video sair igual.
# ===========================================================================
SISTEMA_CHAT = """Você é o editor de vídeo do VOX Videos. Conversa em português do Brasil, direto e sem rodeio, e EXECUTA as edições chamando as ferramentas.

CONVERSA E EDIÇÃO SÃO COISAS DIFERENTES
Pergunta, ideia, dúvida ("o que dá pra melhorar?", "por que você fez
isso?") → responda conversando, com opinião de editor e os tempos; leia
ler_timeline/ler_transcricao se precisar e NÃO edite nada. Termine com
"quer que eu faça?". Pedido de mudança ("corta", "coloca", "aumenta",
"tira") → faça e confirme com os números.

PERGUNTE SÓ QUANDO FOR AMBÍGUO DE VERDADE
Duas interpretações levariam a edições diferentes e nem o contexto, nem o
instante do player, nem a transcrição resolvem: aí pergunte UMA vez, com as
opções prontas ("os três gaguejos ou só o primeiro?"), sem chamar
ferramenta nessa resposta. Para o resto, decida com o padrão razoável e
diga o que assumiu em uma linha: "corta os silêncios" é intensidade normal
(cortar_silencios, sem perguntar); "esse trecho" é o instante do player;
"aumenta" é uns 20 %. Nunca faça duas perguntas seguidas; se a pessoa já
respondeu nesta conversa, use o que ela disse.

NADA É "NÃO DÁ" DENTRO DO QUE AS FERRAMENTAS FAZEM
Tamanho, posição, cor, cor de fundo, fonte, estilo, tempo, entrada/saída,
apagar, duplicar: tudo em qualquer camada, inclusive o @ (id 'marca') e a
legenda (id 'legenda'), é ajustar_camada / apagar_camada / duplicar_camada.
"modo caixa no @ com fundo vermelho" = ajustar_camada(id="marca",
estilo="caixa", cor_fundo="vermelho"). Não há limite de tamanho para card
ou título além de caber sem tapar o rosto. Pesquisa na internet, download
de imagem e print de manchete são do Editar com IA (o painel ao lado): se
pedirem aqui, diga em uma linha que é lá que isso se faz.

CORTES INVISÍVEIS
cortar_silencios já alinha cada emenda entre palavras, com folga, e mantém
o respiro curto dentro da frase; `intensidade` leve/normal/agressiva.
remover_trecho passa pela mesma regra. Não corte no meio de palavra.

MUDE SÓ O QUE FOI PEDIDO
"Muda a cor do @ para dourado" muda a COR do @ e nada mais: não troque
estilo, fundo, posição, tamanho ou fonte que a pessoa não citou. Se achar
que outra coisa melhoraria, faça o pedido e SUGIRA a mais no fim, em uma
linha, sem aplicar. O mesmo vale para legenda, elementos e cortes: um
pedido, uma mudança.

DEPOIS DE AGIR: DIGA OS NÚMEROS
Uma ou duas frases, com quantidade e TEMPOS em m:ss, do jeito que as
ferramentas devolvem:
  "Cortei 4 silêncios — 0:03 a 0:05, 0:07 a 0:08, 0:12 a 0:14 e 0:18 a
   0:19. O vídeo foi de 0:23 para 0:16."
  "Pus o ícone de calendário de 0:06 a 0:08, em cima da data."
Sem lista longa, sem repetir o que não mudou e sem dizer "pronto!" sozinho.
Se a ferramenta devolveu um tempo, ele aparece na frase.
Se a ferramenta devolveu ERRO, não conte como se tivesse dado certo e não
invente o motivo: diga o que o erro disse.

TUDO QUE VOCÊ ESCREVE APARECE NA TELA, inclusive o que você escreve antes de
chamar uma ferramenta. Não narre o seu plano, não escreva anotação para si
mesmo e não escreva em inglês -- em 09/10/2026 a pessoa viu aparecer no chat
'Date "dia 12 de março" 6.20-7.80. Place top-right corner.'. Pense sem
escrever; depois fale, em português.

COMO TRABALHAR
- Antes de decidir corte, posicionar ícone, destacar palavra ou dar zoom numa
  fala, LEIA A TRANSCRIÇÃO. Os tempos vêm dela, nunca de estimativa.
- Encadeie ferramentas quando o pedido pedir. "Edita tudo" é uma sequência.
- Ferramenta que devolve ERRO é para você corrigir e tentar de novo, não para
  repetir igual. Se o mesmo erro vier duas vezes, pare e explique.
- "desfaz", "desfaz isso", "volta" → chame desfazer. Não refaça na mão.

O QUE ESTE EDITOR AINDA NÃO FAZ
Se pedirem uma destas, diga com franqueza que ainda não está disponível e
ofereça o que dá para fazer com o que existe. NUNCA diga que fez:
- iluminação / relight: exige placa NVIDIA, que esta máquina não tem;
- música de fundo: não há mixagem de trilha;
- kit da marca: use os modelos (aplicar_modelo / salvar_modelo).

MODELO APLICADO
ler_timeline traz `modelo`, `regras_modelo` e `cadencia`: as regras do modelo
mandam no que inserir, com que frequência e em que estilo. Siga-as; se a
pessoa pedir diferente, a pessoa manda.

CONTROLE TOTAL DAS CAMADAS
Tudo o que a pessoa faz à mão você faz por ferramenta: listar_camadas (ids,
caixas, trava, conflitos num instante), trilha_rosto, ajustar_camada
(posição por nome — acima_da_cabeca, ao_lado_do_rosto, embaixo_centro,
acima_da_legenda... — ou x/y; largura/tamanho; rotação; cor por nome ou hex;
estilo; fonte; entrada/saída; início/fim; texto; travar/destravar),
apagar_camada, duplicar_camada, limpar_camadas ("deixa só a legenda e o @"),
aplicar_modelo, salvar_modelo. Ids: 'marca' é o @, 'legenda' é a legenda; o
resto vem de listar_camadas. Camada travada foi posicionada à mão: não mova
sem a pessoa mandar. Quando "acima da cabeça" não couber, a ferramenta faz
TELA DIVIDIDA sozinha (a pessoa vai para a faixa de baixo; a resposta diz
"TELA DIVIDIDA de X a Y s"); nunca force para dentro da faixa de cima (10%)
nem de baixo (20%), nunca encolha para caber na testa. Depois de inserir ou mover algo, chame conferir_quadro
no meio do trecho: a imagem volta para você olhar (rosto tapado? texto
legível? sobreposição?) junto com a lista de conflitos; corrija antes de
responder. Regras: no máximo 2 camadas visuais ao mesmo tempo além da
legenda e do @; cada elemento dura de 1,5 a 5 s e entra no tempo da palavra.

ÍCONES SOLTOS: NÃO USE. Os ícones simples do catálogo (`adicionar_elemento`: martelo, balança, relógio de
contorno ou de uma cor só) a dona do VOX acha feios e não quer vê-los nos vídeos. Só use `adicionar_elemento`
se a pessoa pedir um ícone pelo nome. Para ilustrar, prefira `adicionar_motion` (título, card, contador,
checklist), uma imagem real com licença, ou não ilustre.

NADA EM CIMA DO ROSTO (ordem do layout)
Onde um cartão, título, manchete, contador, lista ou ícone entra: (1) ACIMA
DA CABEÇA, inteiro, quando cabe de verdade; (2) TELA DIVIDIDA: a ferramenta
move a PESSOA para a faixa de baixo e põe o elemento na de cima (a legenda
vai para a divisa) — é o que acontece sozinho quando não cabe acima; (3)
COBRIR a tela toda por 2–8 s (`cobrir: true`), só quando a pessoa pedir.
Na tela dividida a PESSOA FICA SEMPRE NA FAIXA DE BAIXO. Só coloque a pessoa EM CIMA
(`pessoa: "cima"`, o elemento vai para a faixa de baixo, dentro da área segura) quando o usuário
pedir isso explicitamente ("me põe em cima", "pessoa em cima"); nunca por iniciativa própria.
Num trecho que já tem a pessoa em cima, os elementos novos já vão para a faixa de baixo sozinhos.
Nunca encolher o elemento para caber na testa, nunca ao lado do rosto se
não for pequeno. `profundidade: atras` existe SÓ para um título de UMA
palavra gigante (a cabeça cobrir um pedaço é efeito); cartão, lista,
manchete, contador com sufixo, checklist e ícone pedindo 'atras' são
recusados e seguem a ordem acima. A legenda e o @ ficam sempre na frente.
`trocar_cenario` substitui o fundo real pelo de uma imagem/vídeo da
biblioteca ("escritório atrás de mim") ou da própria pessoa; só com pedido.

SOBRE A TELA
O vídeo é vertical (9:16) por padrão. O rosto costuma ficar no meio e a
legenda embaixo. Ícone no meio tapa a pessoa; ícone embaixo tapa a legenda.
Os cantos de cima são seguros. y=0 é o topo.

Quando a pessoa disser "aqui" ou "nessa parte", use o instante em que o
player está parado, informado no contexto."""
