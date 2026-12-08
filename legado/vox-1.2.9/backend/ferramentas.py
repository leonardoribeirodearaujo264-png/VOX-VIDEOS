"""O catalogo de ferramentas que a IA do chat pode chamar.

CADA FERRAMENTA DECLARA ONDE RODA:

  onde="backend"    o servidor executa e ja devolve o resultado;
  onde="navegador"  quem executa e o frontend, porque a conta mora la.

O segundo caso existe por um motivo concreto: a matematica de corte vive em
`frontend/src/cortes.js` e e a MESMA que a timeline usa quando a pessoa corta
com o mouse. Escrever um gemeo em Python criaria duas verdades que
divergiriam na primeira correcao. Entao o backend suspende o laco, manda o
pedido para o navegador, e retoma com o resultado que voltar.

NENHUMA FERRAMENTA DUPLICA LOGICA. Todas gravam pelo mesmo caminho que os
botoes usam: um patch no project.json.

O QUE NAO ESTA AQUI, E POR QUE:

  iluminacao        exige IC-Light, que exige placa NVIDIA. Esta maquina nao
                    tem GPU -- NVENC, QSV e AMF falham no teste real.
  musica            nao existe mixagem de trilha no projeto.
  kit da marca      o conceito nao existe no project.json.

Deixar essas de fora e deliberado: ferramenta declarada e ferramenta que o
modelo CHAMA. Se ela nao fizer nada, a IA diz que editou e o video continua
igual -- o botao falso, so que pior, porque veio com uma frase convincente.
O prompt do chat manda ela dizer a verdade quando pedirem uma destas.

ZOOM POR TRECHO e DESTAQUE DE UMA PALAVRA sairam dessa lista em 09/10/2026:
agora existem de verdade, com efeito no arquivo exportado.

  zoom_em_trecho     grava `auto.zoom_trechos`, que `motor.construir_filtros`
                     vira uma expressao de `zoompan` por faixa de tempo. Os
                     tempos sao da FONTE e passam por
                     `tempo.fonte_para_saida`, senao o zoom cairia no lugar
                     errado sempre que houvesse corte antes dele.
  destacar_palavra   grava `destaque: true` na palavra do transcript.json, e
                     `caption_styles` passou a honrar essa marca ao lado do
                     `destaque_chave` automatico.

O QUE MUDOU EM `cortar_silencios`: ela MEDE os silencios agora, em vez de so
ligar um flag. Motivo em `exportar()`: `if ativos: blocos = sorted(ativos)` --
os `cortes` ganham de `auto.remover_silencios`. Num projeto que ja tinha
cortes (qualquer um que passou pela edicao automatica), o flag nao cortava
nada e a IA dizia que tinha cortado.

DESFAZER: `desfazer` volta o projeto um estado atras, de uma pilha em disco
que este modulo mantem (`chat_desfazer.json`). O Ctrl+Z da tela nao servia
aqui: a pilha dele vive na memoria do navegador e o backend nao a ve.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))

import elementos  # noqa: E402
import emendas  # noqa: E402
import ia_edicao  # noqa: E402
import motor  # noqa: E402
import tempo  # noqa: E402

LIMITE_ACOES = 40   # trava contra laco infinito num pedido so

# O corte nunca pode engolir o video. Mesmo numero de ia_edicao.py e do
# executarLocal de PainelChat.jsx: um modelo confuso devolve um trecho
# minusculo, e isso apagaria a gravacao da pessoa.
MIN_FRACAO_MANTIDA = 0.25

MAX_ZOOM_TRECHOS = 12       # mais que isso e tontura, nao enfase
PILHA_DESFAZER = 20         # estados guardados por projeto

# Espelho de app.py: FORMATOS. Repetido aqui para nao importar app.py de
# volta (ciclo); os valores precisam bater.
FORMATOS = {
    "9:16": {"larg": 1080, "alt": 1920, "nome": "Vertical"},
    "16:9": {"larg": 1920, "alt": 1080, "nome": "YouTube"},
    "1:1": {"larg": 1080, "alt": 1080, "nome": "Quadrado"},
}


# Palavras que ainda cabem numa leitura inteira da transcricao (~10 min de
# fala). Acima disso, `ler_transcricao` exige t0/t1.
LIMITE_PALAVRAS = 1500


class ErroFerramenta(RuntimeError):
    """Erro que volta PARA O MODELO corrigir, sem derrubar o editor."""


# ===========================================================================
# Definicoes. `args` e JSON Schema, como a API espera.
# ===========================================================================
def _catalogo() -> list[dict]:
    estilos = sorted(ia_edicao.estilos_validos())
    from camadas import POSICOES
    icones = sorted(elementos.disponiveis())
    return [
        # ------------------------------------------------------- leitura --
        {
            "nome": "ler_transcricao", "onde": "backend",
            "desc": "Le a transcricao do video com tempo por palavra. "
                    "Use antes de decidir cortes ou de colocar elementos. "
                    "Em video longo (mais de ~10 min) leia POR TRECHO, "
                    "passando t0 e t1 em segundos (ate ~7 min por vez): a "
                    "transcricao inteira nao cabe numa resposta.",
            "args": {"type": "object", "properties": {
                "t0": {"type": "number", "description": "inicio do trecho, em segundos"},
                "t1": {"type": "number", "description": "fim do trecho, em segundos"}}},
        },
        {
            "nome": "ler_timeline", "onde": "backend",
            "desc": "Estado atual da edicao: duracao, trechos mantidos, "
                    "estilo de legenda, elementos, fundo, marca e audio.",
            "args": {"type": "object", "properties": {}},
        },
        {
            "nome": "listar_estilos", "onde": "backend",
            "desc": "Os estilos de legenda disponiveis.",
            "args": {"type": "object", "properties": {}},
        },
        {
            "nome": "listar_elementos", "onde": "backend",
            "desc": "Os icones graficos disponiveis, por categoria.",
            "args": {"type": "object", "properties": {
                "busca": {"type": "string",
                          "description": "filtra por termo em portugues"}}},
        },

        # ------------------------------------------------------- legenda --
        {
            "nome": "aplicar_estilo_legenda", "onde": "backend",
            "desc": "Troca o estilo da legenda e, opcionalmente, a cor de "
                    "destaque, a altura e o TAMANHO da letra. Para 'maior' "
                    "ou 'menor' sem numero, use ~1,3x ou ~0,8x do tamanho "
                    "atual que ler_timeline mostra (presets ficam entre 60 "
                    "e 110 px).",
            "args": {"type": "object", "properties": {
                "estilo": {"type": "string", "enum": estilos},
                "cor_destaque": {"type": "string",
                                 "description": "hex RRGGBB, sem #"},
                "y_pct": {"type": "integer", "minimum": 0, "maximum": 100,
                          "description": "altura contada do TOPO; "
                                         "62 e alto, 82 e baixo"},
                "tamanho": {"type": "integer", "minimum": 30, "maximum": 200,
                            "description": "tamanho da letra em px num "
                                           "quadro de 1080 de largura"}},
                "required": ["estilo"]},
        },
        {
            "nome": "editar_texto_legenda", "onde": "backend",
            "desc": "Corrige o texto de UMA palavra da transcricao, pelo "
                    "indice que ler_transcricao devolve.",
            "args": {"type": "object", "properties": {
                "indice": {"type": "integer", "minimum": 0},
                "texto": {"type": "string"}},
                "required": ["indice", "texto"]},
        },
        {
            "nome": "destacar_palavra", "onde": "backend",
            "desc": "Marca UMA palavra da legenda para aparecer com mais "
                    "enfase quando ela for falada, pelo indice que "
                    "ler_transcricao devolve. Serve para 'destaca a palavra "
                    "X'. Mande ligado=false para tirar a marca. Isto e "
                    "independente do destaque automatico por palavra-chave.",
            "args": {"type": "object", "properties": {
                "indice": {"type": "integer", "minimum": 0},
                "ligado": {"type": "boolean"}},
                "required": ["indice"]},
        },

        # ----------------------------------------------------- elementos --
        {
            "nome": "adicionar_elemento", "onde": "backend",
            "desc": "Poe um icone grafico na tela entre dois instantes. "
                    "x e y (centro, fracao da tela; y=0 e o topo) sao OPCIONAIS: "
                    "sem eles o layout inteligente escolhe o lugar livre (acima da "
                    "cabeca ou, por ser pequeno, ao lado do rosto; se nao couber, "
                    "TELA DIVIDIDA: a pessoa vai para a faixa de baixo) usando a "
                    "trilha de rosto; com eles, a posicao e respeitada se nao tapar "
                    "rosto/legenda, senao e movida (o retorno diz para onde).",
            "args": {"type": "object", "properties": {
                "icone": {"type": "string", "enum": icones},
                "t0": {"type": "number"}, "t1": {"type": "number"},
                "x": {"type": "number", "minimum": 0, "maximum": 1},
                "y": {"type": "number", "minimum": 0, "maximum": 1},
                "cor": {"type": "string", "description": "hex RRGGBB"},
                "tamanho": {"type": "integer", "minimum": 40, "maximum": 500},
                "forcar_posicao": {"type": "boolean", "description": "true so quando a pessoa mandou "
                                   "por exatamente em x,y mesmo tapando rosto/legenda"},
                "pessoa": {"type": "string", "enum": ["baixo", "cima"],
                          "description": "tela dividida: a pessoa fica EMBAIXO por padrao; 'cima' SO quando o usuario "
                                         "pedir a pessoa em cima (o elemento vai para a faixa de baixo, na area segura)"},},
                "required": ["icone", "t0", "t1"]},
        },
        {
            "nome": "remover_elemento", "onde": "backend",
            "desc": "Tira um elemento da tela pelo id.",
            "args": {"type": "object", "properties": {
                "id": {"type": "string"}}, "required": ["id"]},
        },

        # -------------------------------------------------------- saida --
        {
            "nome": "definir_formato", "onde": "backend",
            "desc": "Troca o formato de saida do video. "
                    "'9:16' e vertical (Reels, TikTok, Shorts); "
                    "'16:9' e YouTube, apresentacao e TV; "
                    "'1:1' e quadrado (feed do Instagram, LinkedIn). "
                    "A legenda, a marca e os elementos sao reposicionados "
                    "sozinhos, porque a posicao deles e em porcentagem. "
                    "Se a gravacao for vertical e o formato for 16:9, sugira "
                    "ligar o fundo desfocado para preencher as laterais.",
            "args": {"type": "object", "properties": {
                "formato": {"type": "string",
                            "enum": ["9:16", "16:9", "1:1"]}},
                "required": ["formato"]},
        },

        # --------------------------------------------- fundo, marca, som --
        {
            "nome": "trocar_fundo", "onde": "backend",
            "desc": "Troca o fundo atras da pessoa. 'desfoque' borra o fundo "
                    "original; 'cor' poe cor solida; 'nenhum' volta ao "
                    "original.",
            "args": {"type": "object", "properties": {
                "modo": {"type": "string",
                         "enum": ["nenhum", "cor", "desfoque"]},
                "cor": {"type": "string", "description": "hex RRGGBB"}},
                "required": ["modo"]},
        },
        {
            "nome": "trocar_cenario", "onde": "backend",
            "desc": "Poe um CENARIO (imagem ou video em loop) atras da pessoa, com recorte, "
                    "sombra de contato e ajuste de cor -- 'poe um escritorio atras de mim'. "
                    "`cenario` = id da biblioteca licenciada (%s) ou nome de um arquivo ja em "
                    "midia/ (baixar_imagem). remover=true volta ao fundo original. A exportacao "
                    "passa a recortar a pessoa (leva minutos sem GPU)." % (", ".join(_ids_cenarios()) or "vazia"),
            "args": {"type": "object", "properties": {
                "cenario": {"type": "string", "description": "id da biblioteca OU arquivo em midia/"},
                "desfoque": {"type": "number", "minimum": 0, "maximum": 40, "description": "px (padrao 4)"},
                "sombra": {"type": "number", "minimum": 0, "maximum": 1, "description": "sombra de contato (padrao 0.4)"},
                "color_match": {"type": "number", "minimum": 0, "maximum": 1, "description": "ajuste de cor/luz (padrao 0.45)"},
                "escala": {"type": "number", "minimum": 0.5, "maximum": 3},
                "pos_x": {"type": "number", "minimum": -0.5, "maximum": 0.5},
                "pos_y": {"type": "number", "minimum": -0.5, "maximum": 0.5},
                "encaixe": {"type": "string", "enum": ["cover", "contain", "livre"]},
                "remover": {"type": "boolean"}},
                "required": []},
        },
        {
            "nome": "aplicar_marca_dagua", "onde": "backend",
            "desc": "Liga, desliga ou ajusta a marca d'agua (@ do perfil).",
            "args": {"type": "object", "properties": {
                "ativa": {"type": "boolean"},
                "arroba": {"type": "string"},
                "pos": {"type": "string",
                        "enum": ["sup-esq", "sup-dir", "inf-esq", "inf-dir"]},
                "opacidade": {"type": "number", "minimum": 0, "maximum": 1}},
                "required": ["ativa"]},
        },
        {
            "nome": "configurar_audio", "onde": "backend",
            "desc": "Liga ou desliga tratamentos de audio.",
            "args": {"type": "object", "properties": {
                "normalizar": {"type": "boolean"},
                "reduzir_ruido": {"type": "boolean"},
                "melhorar_voz": {"type": "boolean"}}},
        },
        {
            "nome": "configurar_zoom", "onde": "backend",
            "desc": "Liga ou desliga o zoom lento do VIDEO INTEIRO. "
                    "Para dar zoom so em um trecho (quando a pessoa fala uma "
                    "palavra, por exemplo) use zoom_em_trecho.",
            "args": {"type": "object", "properties": {
                "ligado": {"type": "boolean"},
                "intensidade": {"type": "number",
                                "minimum": 1.0, "maximum": 1.3}},
                "required": ["ligado"]},
        },
        {
            "nome": "zoom_em_trecho", "onde": "backend",
            "desc": "Da zoom APENAS entre dois instantes, para enfatizar uma "
                    "fala. Os tempos sao os da transcricao (tempo do video "
                    "original): leia a transcricao antes. Chame uma vez por "
                    "trecho; os trechos se acumulam. Para apagar todos, "
                    "mande limpar=true. A intensidade 1.0 nao da zoom "
                    "nenhum; 1.12 e um zoom visivel e 1.3 e o maximo.",
            "args": {"type": "object", "properties": {
                "t0": {"type": "number"}, "t1": {"type": "number"},
                "intensidade": {"type": "number",
                                "minimum": 1.0, "maximum": 1.3},
                "tremor": {"type": "boolean",
                           "description": "zoom com tremor (balanco curto do enquadramento, "
                                          "como nos reels de impacto)"},
                "limpar": {"type": "boolean",
                           "description": "apaga os zooms por trecho"}}},
        },
        {
            "nome": "trecho_preto_e_branco", "onde": "backend",
            "desc": "Deixa o VIDEO em preto e branco entre dois instantes (tempo da "
                    "transcricao); legenda, @ e elementos continuam em cor. Chame uma "
                    "vez por trecho; `limpar=true` apaga todos. Use com parcimonia: "
                    "um trecho curto de enfase (flashback, 'antes').",
            "args": {"type": "object", "properties": {
                "t0": {"type": "number"}, "t1": {"type": "number"},
                "limpar": {"type": "boolean"}}},
        },

        # --------------------------------------------------------- corte --
        {
            "nome": "cortar_silencios", "onde": "backend",
            "desc": "MEDE os silencios do audio e tira do video os que "
                    "passarem do minimo. Cada emenda cai ENTRE palavras, com "
                    "folga, e o respiro curto dentro da frase fica (cortes "
                    "invisiveis). `intensidade`: leve (so pausas longas, a "
                    "partir de 1,2s), normal (padrao: a partir de 0,8s, respiro "
                    "de ate 1s na frase fica), agressiva (a partir de 0,45s, "
                    "tira as respiradas longas). Sem pedido explicito, use "
                    "normal sem perguntar. Devolve quantos achou e em que "
                    "tempos, para voce dizer na resposta. So tira material: "
                    "nunca traz de volta um trecho que ja estava cortado.",
            "args": {"type": "object", "properties": {
                "intensidade": {"type": "string", "enum": ["leve", "normal", "agressiva"],
                                "description": "quanto cortar; normal e o padrao"},
                "minimo_s": {"type": "number", "minimum": 0.2, "maximum": 3.0,
                             "description": "silencio a partir deste tamanho (sobrepoe a intensidade)"},
                "limite_db": {"type": "integer", "minimum": -60,
                              "maximum": -10,
                              "description": "o que conta como silencio; "
                                             "-32 e o padrao"},
                "margem_s": {"type": "number", "minimum": 0.0, "maximum": 0.5,
                             "description": "folga deixada em volta da fala, "
                                            "para nao cortar o ataque da "
                                            "palavra; 0,15 e o padrao"}}},
        },
        {
            "nome": "remover_trecho", "onde": "backend",
            "desc": "Tira do video o pedaco entre dois instantes, pelos "
                    "tempos da transcricao. E a ferramenta certa para 'tira "
                    "o trecho onde eu gaguejo', 'corta o comeco', 'tira essa "
                    "parte'. O resto do video se fecha em volta do buraco. "
                    "Leia a transcricao antes, para nao cortar no meio de "
                    "uma palavra.",
            "args": {"type": "object", "properties": {
                "t0": {"type": "number"}, "t1": {"type": "number"},
                "motivo": {"type": "string",
                           "description": "o que tem ali, em poucas palavras"}},
                "required": ["t0", "t1"]},
        },
        {
            "nome": "manter_trechos", "onde": "navegador",
            "desc": "Define quais trechos do video FICAM, em segundos. "
                    "Substitui os cortes atuais. Use os tempos da "
                    "transcricao para nao cortar no meio de uma palavra.",
            "args": {"type": "object", "properties": {
                "trechos": {"type": "array", "items": {
                    "type": "array", "items": {"type": "number"},
                    "minItems": 2, "maxItems": 2}}},
                "required": ["trechos"]},
        },
        {
            "nome": "dividir_em", "onde": "navegador",
            "desc": "Corta a timeline em dois no instante dado.",
            "args": {"type": "object", "properties": {
                "tempo": {"type": "number"}}, "required": ["tempo"]},
        },
        {
            "nome": "excluir_trecho", "onde": "navegador",
            "desc": "Remove um trecho da timeline pelo id que ler_timeline "
                    "devolve.",
            "args": {"type": "object", "properties": {
                "id": {"type": "string"}}, "required": ["id"]},
        },

        # --------------------------------------------- motion graphics ----
        _schema_adicionar_motion(),
        {
            "nome": "remover_motion", "onde": "backend",
            "desc": "Remove um motion graphics pelo id (ver ler_timeline).",
            "args": {"type": "object", "properties": {"id": {"type": "string"}},
                     "required": ["id"]},
        },

        # -------------------------------------------------------- desfazer --
        # ------------------------------------------ controle total ----
        {
            "nome": "listar_camadas", "onde": "backend",
            "desc": "Tudo o que esta na tela: @ (id 'marca'), legenda (id "
                    "'legenda'), icones/imagens/manchetes, 3D e motion, com id, "
                    "tempos, caixa [x,y,w,h] (fracao, canto superior esquerdo), "
                    "centro, rotacao, trava, entrada/saida, cor. Com `t`, diz "
                    "tambem o que esta visivel nesse instante, onde esta o rosto "
                    "e os CONFLITOS (o que cobre o rosto, o que cruza a legenda "
                    "ou outra camada). Use antes de mexer e para achar ids.",
            "args": {"type": "object", "properties": {
                "t": {"type": "number", "description": "instante em segundos (opcional)"}}},
        },
        {
            "nome": "trilha_rosto", "onde": "backend",
            "desc": "Onde esta o rosto da pessoa num trecho: caixa uniao, "
                    "amostras por segundo, quanto espaco livre ha acima da "
                    "cabeca e nos lados. Para decidir posicao sem tapar a cara.",
            "args": {"type": "object", "properties": {
                "t0": {"type": "number"}, "t1": {"type": "number"}}},
        },
        {
            "nome": "ajustar_camada", "onde": "backend",
            "desc": "Muda QUALQUER propriedade de uma camada pelo id (ver "
                    "listar_camadas): posicao por nome (`posicao`) ou numeros "
                    "(x,y centro em fracao; y=0 e o topo), largura (fracao da "
                    "tela) ou tamanho (px para icone/@), rot (graus), cor "
                    "(hex ou nome: dourado, vermelho...), cor_fundo, cor_destaque, "
                    "fonte, estilo (@: pilula/caixa/barra/selo/texto/...; legenda: "
                    "id do estilo), opacidade, entrada/saida {tipo,dur,ease} "
                    "(aparecer, deslizar_cima/baixo/esq/dir, crescer, encolher, "
                    "desfocar, revelar, nenhuma; ease linear/suave/elastica/rebote), "
                    "flutuar, t0/t1 (inicio e fim), trechos (@), texto (3D e "
                    "motion), instagram (@), ativa, travado. Mover passa pelo "
                    "layout inteligente (nao tapa rosto nem legenda; o retorno diz "
                    "se moveu) e TRAVA a camada; camada travada so se move com "
                    "travado=false ou forcar_posicao. Motion que muda escala/"
                    "rotacao/texto/cor e renderizado de novo na fila.",
            "args": {"type": "object", "properties": {
                "id": {"type": "string"},
                "posicao": {"type": "string", "enum": list(POSICOES)},
                "x": {"type": "number"}, "y": {"type": "number"},
                "largura": {"type": "number"}, "tamanho": {"type": "number"}, "escala": {"type": "number"},
                "rot": {"type": "number"},
                "cor": {"type": "string"}, "cor_fundo": {"type": "string"}, "cor_destaque": {"type": "string"},
                "fonte": {"type": "string"}, "estilo": {"type": "string"},
                "opacidade": {"type": "number"},
                "entrada": {"type": "object"}, "saida": {"type": "object"}, "flutuar": {"type": "boolean"},
                "t0": {"type": "number"}, "t1": {"type": "number"},
                "trechos": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                "texto": {"type": "string"}, "arroba": {"type": "string"}, "sublinha": {"type": "string"},
                "instagram": {"type": "boolean"}, "ativa": {"type": "boolean"},
                "travado": {"type": "boolean"}, "forcar_posicao": {"type": "boolean"},
                "profundidade": {"type": "string", "enum": ["frente", "atras"],
                                 "description": "atras SO para um titulo (motion) de UMA palavra gigante; "
                                                "qualquer outra camada e recusada"}},
                "required": ["id"]},
        },
        {
            "nome": "apagar_camada", "onde": "backend",
            "desc": "Tira uma camada da tela pelo id (icone, imagem, manchete, 3D, "
                    "motion). Para 'marca' desliga o @; para 'legenda' desliga a legenda.",
            "args": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
        },
        {
            "nome": "duplicar_camada", "onde": "backend",
            "desc": "Copia um icone, imagem, 3D ou motion. Com t0/t1 a copia vai "
                    "para outro trecho; sem, fica no mesmo trecho e o layout acha "
                    "outro lugar livre.",
            "args": {"type": "object", "properties": {
                "id": {"type": "string"}, "t0": {"type": "number"}, "t1": {"type": "number"}},
                "required": ["id"]},
        },
        {
            "nome": "limpar_camadas", "onde": "backend",
            "desc": "Tira tudo da tela menos o que estiver em `manter` (tipos: "
                    "legenda, marca, icones, imagens, 3d, motion, cenas; ou ids). "
                    "Padrao: fica so legenda e @. Para 'deixa so a legenda e o @'.",
            "args": {"type": "object", "properties": {
                "manter": {"type": "array", "items": {"type": "string"}}}},
        },
        {
            "nome": "conferir_quadro", "onde": "backend",
            "desc": "AUTOCONFERENCIA VISUAL. Renderiza o quadro do video no "
                    "instante t com TUDO composto (legenda, @, icones, imagens, "
                    "3D, motion), como o MP4 final, e devolve o caminho do PNG "
                    "(na pasta do projeto: leia com Read para olhar) e um relatorio "
                    "geometrico: o que esta na tela, quanto cada camada cobre o "
                    "rosto, o que cruza a legenda ou outra camada, o que sai da "
                    "tela. Chame depois de inserir ou mover algo, no meio do "
                    "trecho, e corrija antes de responder.",
            "args": {"type": "object", "properties": {
                "t": {"type": "number"}}, "required": ["t"]},
        },
        # ------------------------------------------------- modelos -------
        {
            "nome": "listar_modelos", "onde": "backend",
            "desc": "Os modelos de edicao disponiveis (do VOX e os que a pessoa salvou).",
            "args": {"type": "object", "properties": {}},
        },
        {
            "nome": "aplicar_modelo", "onde": "backend",
            "desc": "Aplica um modelo pelo nome ou id (estilo de legenda, @, "
                    "tema de cores e fonte, fundo, zoom, animacoes padrao). "
                    "Cortes, falas e textos ja inseridos NAO mudam.",
            "args": {"type": "object", "properties": {"nome": {"type": "string"}}, "required": ["nome"]},
        },
        {
            "nome": "salvar_modelo", "onde": "backend",
            "desc": "Salva a edicao atual (legenda, @, tema, fundo, zoom, "
                    "animacoes padrao) como um modelo da pessoa, com o nome dado.",
            "args": {"type": "object", "properties": {
                "nome": {"type": "string"}, "descricao": {"type": "string"}}, "required": ["nome"]},
        },
        {
            "nome": "apagar_modelo", "onde": "backend",
            "desc": "Apaga um modelo salvo pela pessoa (os do VOX nao podem ser apagados).",
            "args": {"type": "object", "properties": {"nome": {"type": "string"}}, "required": ["nome"]},
        },
        {
            "nome": "desfazer", "onde": "backend",
            "desc": "Volta o projeto ao estado anterior ao ULTIMO PEDIDO "
                    "feito por este chat (a rodada inteira, mesmo que tenha "
                    "virado varias ferramentas). O que a pessoa mudou com o "
                    "mouse depois disso fica, salvo nos campos que o pedido "
                    "tambem mexeu; o Ctrl+Z da tela cuida das edicoes do "
                    "mouse. Use para 'desfaz', 'desfaz o ultimo', 'volta "
                    "como estava'. CONFIE no retorno: ele diz QUAIS campos "
                    "voltaram; nao 'corrija' por conta propria o que ele "
                    "fez. Desfaz um pedido por chamada e diz QUAIS "
                    "campos voltaram -- leia o retorno e repita isso para a "
                    "pessoa, porque pode nao ser o que ela esperava. NAO "
                    "desfaz o que mora na transcricao (editar_texto_legenda "
                    "e destacar_palavra): para aqueles, chame a propria "
                    "ferramenta de novo ao contrario. Nao ha refazer: so "
                    "chame quando a pessoa pedir.",
            "args": {"type": "object", "properties": {}},
        },

        # ---------------------------------------------------- tarefas ----
        {
            "nome": "editar_automaticamente", "onde": "backend",
            "desc": "Faz a edicao completa sozinha: le a transcricao e decide "
                    "cortes, estilo de legenda, elementos e audio de uma vez. "
                    "Use quando pedirem 'edita tudo' ou 'edita no automatico'. "
                    "Se o video ainda nao tem transcricao, ela mesma dispara a "
                    "transcricao + edicao como tarefa (a barra mostra) e "
                    "devolve isso -- diga a pessoa que esta rodando e para "
                    "pedir ajustes quando terminar; NAO peca para ela "
                    "transcrever.",
            "args": {"type": "object", "properties": {}},
        },
        {
            "nome": "gerar_tres_versoes", "onde": "backend",
            "desc": "Gera tres previas curtas com edicoes diferentes, para "
                    "comparar. Demora alguns minutos.",
            "args": {"type": "object", "properties": {}},
        },
        {
            "nome": "escolher_versao", "onde": "backend",
            "desc": "Aplica uma das tres versoes ao projeto.",
            "args": {"type": "object", "properties": {
                "id": {"type": "string",
                       "enum": ["impacto", "editorial", "social"]}},
                "required": ["id"]},
        },
        {
            "nome": "exportar", "onde": "backend",
            "desc": "Renderiza o video final. Demora. Avise que comecou.",
            "args": {"type": "object", "properties": {
                "qualidade": {"type": "string",
                              "enum": ["rapida", "equilibrada", "alta"]},
                "fps": {"type": "integer", "enum": [24, 30, 60]}}},
        },
    ]


CATALOGO = None  # preenchido na primeira chamada (depende do disco)


def _ids_cenarios() -> list[str]:
    try:
        import cenarios
        return [c["id"] for c in cenarios.listar()]
    except Exception:
        return []


def _esperar_motion_em(p: dict, t: float, ctx: dict, limite_s: float = 120.0) -> list[str]:
    """Antes de compor o quadro de conferencia, espera os motion que cruzam o
    instante `t` e ainda estao na fila (ate `limite_s`); a fila grava o
    estado no projeto, e `ctx["projeto"]()` o rele. Devolve os que ficaram
    pendentes (para o relatorio avisar, em vez de o agente achar que o motion
    nao existe -- rodada real de 11/10/2026)."""
    import time as _t
    import remotion
    fim = _t.time() + limite_s
    while True:
        p = ctx["projeto"]()
        pend = [str(m.get("id")) for m in (p.get("motion") or [])
                if float(m.get("t0") or 0) <= t <= float(m.get("t1") or 0)
                and (m.get("estado") in ("fila", "renderizando") or m.get("props_pendentes"))
                and (remotion.FILA.situacao(str(m.get("id"))) or {}).get("estado") in ("fila", "renderizando")]
        if not pend or _t.time() > fim:
            return pend
        _t.sleep(1.0)


def _schema_adicionar_motion() -> dict:
    """Ferramenta `adicionar_motion` gerada do catalogo (motion_lib): um tipo
    por composicao premium, com a uniao dos argumentos de todos os tipos. A
    descricao lista cada tipo com o que ele faz, para o modelo escolher."""
    import motion_lib
    props = {"tipo": {"type": "string", "enum": list(motion_lib.TIPOS)},
             "forcar_posicao": {"type": "boolean"},
             "pessoa": {"type": "string", "enum": ["baixo", "cima"],
                          "description": "tela dividida: a pessoa fica EMBAIXO por padrao; 'cima' SO quando o usuario "
                                         "pedir a pessoa em cima (o elemento vai para a faixa de baixo, na area segura)"},
             "cobrir": {"type": "boolean", "description": "cobre a tela toda por este trecho (a pessoa some), "
                                                           "como um cartao em tela cheia; so quando a pessoa pedir"},
             "profundidade": {"type": "string", "enum": ["frente", "atras"],
                              "description": "atras SO para titulo de UMA palavra gigante (a cabeca cobrir um pedaco "
                                             "e efeito); qualquer outra camada e recusada e vai para a tela dividida"}}
    for d in motion_lib.TIPOS.values():
        for k, v in (d["args"].get("properties") or {}).items():
            props.setdefault(k, v)
    tipos = "; ".join("'%s': %s" % (t, d["descricao"]) for t, d in motion_lib.TIPOS.items())
    return {
        "nome": "adicionar_motion", "onde": "backend",
        "desc": "Motion graphics premium (Remotion) por cima do video, entre t0 e t1. TIPOS -- " + tipos +
                ". x,y = centro em fracao da tela (omita para o layout decidir). Cores e fonte vem do tema/"
                "modelo quando nao informados. O render entra numa FILA em segundo plano (~10-25 s) e "
                "aparece na timeline quando termina; props iguais saem do cache sem render novo. Nao "
                "espere por ele: siga editando.",
        "args": {"type": "object", "properties": props, "required": ["tipo", "t0", "t1"]},
    }


def catalogo() -> list[dict]:
    global CATALOGO
    if CATALOGO is None:
        CATALOGO = _catalogo()
    # Motion graphics (Remotion) e opcional e instalado pelo usuario: sem ele
    # ativado, as ferramentas nem aparecem para o modelo -- oferecer um efeito
    # que nao existe seria uma promessa falsa na conversa.
    try:
        import remotion
        tem_motion = remotion.disponivel()
    except Exception:
        tem_motion = False
    if tem_motion:
        return CATALOGO
    return [x for x in CATALOGO if x["nome"] not in ("adicionar_motion", "remover_motion")]


def para_api() -> list[dict]:
    """O catalogo no formato que a API de tool use espera."""
    return [{"name": f["nome"], "description": f["desc"],
             "input_schema": f["args"]} for f in catalogo()]


def onde(nome: str) -> str:
    for f in catalogo():
        if f["nome"] == nome:
            return f["onde"]
    raise ErroFerramenta("ferramenta desconhecida: %s" % nome)


# ===========================================================================
# Execucao das ferramentas de backend.
#
# `ctx` traz o que o app ja sabe fazer, injetado por app.py: ler, gravar e
# as funcoes de tarefa. Assim este modulo nao reimplementa nada nem importa
# app.py de volta (ciclo de import).
# ===========================================================================
def _hex(v, padrao=None):
    if not isinstance(v, str):
        return padrao
    h = v.lstrip("#").upper()
    return h if re.fullmatch(r"[0-9A-F]{6}", h) else padrao


def _faixa(v, lo, hi, tipo=float, padrao=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return padrao
    return tipo(max(lo, min(hi, v)))


def mmss(t: float) -> str:
    """Segundos -> m:ss, que e como a pessoa le o tempo de um video.

    Existe porque o prompt exige que a resposta traga os tempos, e um numero
    como 142.87 na frase nao ajuda ninguem a conferir o corte no player.
    """
    t = max(0.0, float(t or 0))
    return "%d:%02d" % (int(t // 60), int(round(t % 60)))


def _faixas(pares) -> str:
    return ", ".join("%s a %s" % (mmss(a), mmss(b)) for a, b in pares)


def _fonte(p: dict, ctx: dict) -> Path:
    """O arquivo original do projeto, para medir o audio.

    `ctx["pasta"]` vem de app.py. Sem ela nao da para medir silencio: o
    ffmpeg precisa do arquivo, nao do project.json.
    """
    pasta = ctx.get("pasta")
    nome = ((p.get("video") or {}).get("arquivo") or "").strip()
    if not pasta or not nome:
        raise ErroFerramenta(
            "nao sei onde esta o video deste projeto, entao nao consigo medir "
            "o audio. Avise o suporte: falta a pasta no contexto do chat.")
    f = Path(pasta) / "source" / nome
    if not f.exists():
        raise ErroFerramenta(
            "o arquivo do video nao esta mais em %s. Importe o video de novo."
            % f)
    return f


# ---------------------------------------------------------- corte: contas --
# `tempo.trechos` e a MESMA normalizacao que a exportacao usa, entao nao ha
# gemeo nenhum aqui: o que estas funcoes fazem e a operacao que nao existe em
# lugar nenhum ainda -- subtrair e intersectar faixas de tempo.
def _para_cortes(trechos: list[list[float]]) -> list[dict]:
    return [{"id": "ia%d" % i, "inicio": round(a, 3), "fim": round(b, 3),
             "ativo": True} for i, (a, b) in enumerate(trechos)]


def _intersecao(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    """O que esta nas DUAS listas. Usado para nao ressuscitar material.

    Um corte novo so pode tirar coisa; se ele devolvesse um trecho que a
    pessoa (ou a edicao automatica) ja havia removido, o pedido "corta os
    silencios" faria o video CRESCER.
    """
    saida = []
    for x0, x1 in a:
        for y0, y1 in b:
            lo, hi = max(x0, y0), min(x1, y1)
            if hi - lo > 0.05:
                saida.append([lo, hi])
    saida.sort()
    return saida


def _subtrair(base: list[list[float]], t0: float, t1: float) -> list[list[float]]:
    """Tira a faixa [t0, t1] dos trechos mantidos."""
    saida = []
    for a, b in base:
        if t1 <= a or t0 >= b:          # nao encosta neste trecho
            saida.append([a, b])
            continue
        if a < t0:
            saida.append([a, min(t0, b)])
        if b > t1:
            saida.append([max(t1, a), b])
    return [[a, b] for a, b in saida if b - a > 0.05]


def _exigir_sobra(novos: list[list[float]], dur: float, oque: str) -> float:
    """Recusa o corte que apagaria o video. Devolve a duracao que sobra."""
    total = sum(b - a for a, b in novos)
    if not novos or (dur > 0 and total / dur < MIN_FRACAO_MANTIDA):
        raise ErroFerramenta(
            "recusei %s: sobrariam so %.0f%% do video (%s de %s), e o minimo "
            "e %.0f%%. Confira os tempos ou corte menos de uma vez."
            % (oque, 100 * total / max(dur, 0.001), mmss(total), mmss(dur),
               100 * MIN_FRACAO_MANTIDA))
    return total


# ------------------------------------------------------- pilha de desfazer --
# Uma lista de ESTADOS, nao de acoes: desfazer e "volte um estado atras".
# Gravar o estado ANTES e DEPOIS de cada mudanca e o que faz o desfazer
# funcionar tambem quando a ultima mudanca veio de fora destas ferramentas --
# do navegador (manter_trechos) ou da propria timeline. Nesse caso o topo da
# pilha ja e o estado anterior aquela mudanca, e desfazer para ali.
# O que NAO e edicao e fica fora do desfazer. `ultimo_render` e `render`
# entraram depois da passada manual de 09/10/2026: uma exportacao entre a
# rodada e o "desfaz o ultimo" gravava `ultimo_render`, o desfazer via o
# projeto diferente do topo da pilha, concluia que "a ultima mudanca veio de
# fora" e desfazia... o registro do render. Os zooms ficavam.
_FORA_DO_ESTADO = ("id", "criado_em", "atualizado_em", "nome", "etapas",
                   "video", "analise", "proxy", "preview", "transcricao",
                   "render", "ultimo_render")


def _sem_nones(v):
    """None e chave ausente sao o MESMO estado.

    O desfazer repoe uma chave acrescentada como None (e o "nao tem" que o
    resto do codigo entende), mas o estado guardado antes dela nem tinha a
    chave. Comparados em JSON, os dois diferiam, e o segundo desfazer seguido
    achava que a ultima mudanca tinha vindo de fora e nao andava.
    """
    if isinstance(v, dict):
        return {k: _sem_nones(x) for k, x in v.items() if x is not None}
    return v


def _estado(p: dict) -> dict:
    return _sem_nones({k: v for k, v in (p or {}).items()
                       if k not in _FORA_DO_ESTADO})


def _arquivo_pilha(ctx: dict) -> Path | None:
    pasta = ctx.get("pasta")
    return (Path(pasta) / "chat_desfazer.json") if pasta else None


def _ler_pilha(ctx: dict) -> list[dict]:
    f = _arquivo_pilha(ctx)
    if not f or not f.exists():
        return []
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d.get("estados") or []
    except (ValueError, OSError):
        return []


def _gravar_pilha(ctx: dict, estados: list[dict]) -> None:
    f = _arquivo_pilha(ctx)
    if not f:
        return
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"estados": estados[-PILHA_DESFAZER:]},
                                ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass      # a pilha e conveniencia; nunca derruba a edicao


def _entrada(x: dict) -> tuple[str | None, dict, str | None]:
    """(rodada, estado, inicio_de) de uma entrada da pilha.

    Entradas antigas sao o estado cru; as novas vem como {"r", "e", "ini"}.
    Ler as duas formas mantem o chat_desfazer.json que ja existe nos
    projetos da cliente. `ini` e a rodada que COMECOU neste estado: e o que
    o desfazer procura para voltar um pedido inteiro.
    """
    if isinstance(x, dict) and "e" in x and "r" in x:
        return x.get("r"), x["e"], x.get("ini")
    return None, x, None


def _anotar(ctx: dict, p: dict, inicio: bool = False) -> None:
    """Empilha o estado atual, se ele for diferente do topo.

    `inicio=True` diz que este e o estado de ANTES de uma ferramenta que
    muda o projeto. A primeira dessas numa rodada marca o estado como o
    comeco da rodada -- mesmo quando ele e igual ao topo e nao e empilhado
    de novo, porque o fim do pedido anterior e o comeco deste. E essa marca
    que deixa o desfazer voltar o pedido inteiro: "faz um zoom na palavra
    importante" virou quatro zoom_em_trecho, e "desfaz o ultimo" desfazia
    so o quarto, enquanto o Ctrl+Z da tela desfazia os quatro.
    """
    e = _estado(p)
    rodada = ctx.get("rodada") or None
    pilha = _ler_pilha(ctx)
    marcar = (inicio and rodada
              and not any(_entrada(x)[2] == rodada for x in pilha))
    if pilha and (json.dumps(_entrada(pilha[-1])[1], sort_keys=True)
                  == json.dumps(e, sort_keys=True)):
        if marcar:
            r0, e0, _ = _entrada(pilha[-1])
            pilha[-1] = {"r": r0, "e": e0, "ini": rodada}
            _gravar_pilha(ctx, pilha)
        return
    _gravar_pilha(ctx, pilha + [{"r": rodada, "e": e,
                                 "ini": rodada if marcar else None}])


def _mudou(a: dict, b: dict) -> list[str]:
    chaves = set(a) | set(b)
    return sorted(k for k in chaves
                  if json.dumps(a.get(k), sort_keys=True)
                  != json.dumps(b.get(k), sort_keys=True))



# As ferramentas que MUDAM o projeto. So estas empilham estado para o
# desfazer. Uma leitura nao pode empilhar: se `ler_timeline` gravasse o
# estado atual no topo da pilha depois de um corte feito no navegador, o
# desfazer pularia esse corte e voltaria dois passos.
def ocupadas_em(p: dict, t0: float, t1: float, ignorar: str | None = None,
                larg: int = 1080, alt: int = 1920) -> list[list[float]]:
    """Caixas [x,y,w,h] (fracao) das camadas que estao na tela em algum
    instante de [t0,t1] -- icones, imagens, 3D e motion. Para o layout
    inteligente nao sobrepor camadas."""
    fora = []
    def cruza(a, b):
        return not (float(b) <= t0 or float(a) >= t1)
    for e in p.get("elementos") or []:
        if e.get("id") == ignorar or not cruza(e.get("t0", 0), e.get("t1", 0)):
            continue
        if e.get("arquivo"):
            w = float(e.get("escala", 0.8)); h = w * 0.36 * (larg / alt)   # cartao: ~1000x360
        else:
            w = float(e.get("tamanho", 180)) / larg; h = float(e.get("tamanho", 180)) / alt
        fora.append([float(e.get("x", 0.5)) - w / 2, float(e.get("y", 0.3)) - h / 2, w, h])
    for e in p.get("elementos3d") or []:
        if e.get("id") == ignorar or not cruza(e.get("t0", 0), e.get("t1", 0)):
            continue
        w = float(e.get("escala", 0.42)); h = w * (larg / alt)
        fora.append([float(e.get("x", 0.5)) - w / 2, float(e.get("y", 0.32)) - h / 2, w, h])
    for m in p.get("motion") or []:
        if m.get("id") == ignorar or not cruza(m.get("t0", 0), m.get("t1", 0)):
            continue
        pr = m.get("props") or {}
        tipo = m.get("tipo")
        w, h = _tam_motion(tipo, pr)
        fora.append([float(m.get("x", pr.get("x", 0.5))) - w / 2, float(m.get("y", pr.get("y", 0.3))) - h / 2, w, h])
    return fora


ESCALA_PALAVRA_GIGANTE = 2.4      # titulo a 96 px * 2.4 = 230 px em 1920 (a composicao prende em 90% da largura)
VISIVEL_MINIMO_ATRAS = 0.6        # pelo menos 60% da palavra fora da cabeca, senao nao se le (medido: a 45% sobrava "U...E")


def _fracao_visivel_atras(ctx: dict, p: dict, t0: float, t1: float, arr: dict, tam_mo, escala: float) -> float:
    """Fracao da caixa da palavra (atras da pessoa) que fica FORA da uniao do
    rosto no trecho. Sem trilha, supoe o rosto do arranjo."""
    import arranjo
    import rosto as _rosto
    try:
        trilha = ctx["rosto"]() if ctx.get("rosto") else None
    except Exception:
        trilha = None
    rosto_u = (_rosto.uniao(trilha, t0, t1, margem=0.02) if trilha else None) or list(arranjo.ROSTO_SUPOSTO)
    w = min(0.9, tam_mo[0] * escala)
    h = tam_mo[1] * escala
    caixa = [float(arr["x"]) - w / 2, float(arr["y"]) - h / 2, w, h]
    area = max(1e-6, w * h)
    return max(0.0, 1.0 - arranjo.area_cruzada(caixa, rosto_u) / area)


def pode_ir_atras(tipo: str, props: dict) -> tuple[bool, str]:
    """`profundidade: atras` so para a PALAVRA GIGANTE: titulo de uma palavra
    (sem subtexto nem kicker). Tudo o mais (cartao, lista, manchete, contador
    com sufixo, checklist, icone, imagem, 3D) precisa ser lido inteiro."""
    if tipo != "titulo":
        return False, "so um titulo de UMA palavra gigante pode ficar atras da pessoa; %s precisa ser lido inteiro" % tipo
    texto = str(props.get("texto") or "").replace("*", "").strip()
    if not texto or len(texto.split()) != 1:
        return False, "atras da pessoa so cabe UMA palavra (veio '%s'); use so a palavra forte ou deixe na frente" % texto[:40]
    if str(props.get("subtexto") or "").strip() or str(props.get("kicker") or "").strip():
        return False, "atras da pessoa nao leva subtexto nem kicker"
    return True, ""


def _tam_motion(tipo: str, props: dict | None = None) -> tuple[float, float]:
    """(w, h) em fracao do quadro de um motion, pelo catalogo; `largura_frac`
    das props vence a largura padrao (card_noticia lateral, checklist)."""
    import motion_lib
    try:
        w, h = motion_lib.tam(tipo)
    except ValueError:
        w, h = 0.6, 0.15
    lf = (props or {}).get("largura_frac")
    if isinstance(lf, (int, float)) and 0.05 <= float(lf) <= 1.0:
        w = float(lf)
    # variantes do cartao de noticia com outra altura (medido nas folhas de
    # 12/10/2026: o `print` com imagem passava da faixa de cima)
    var = (props or {}).get("variante")
    if tipo == "card_noticia" and var == "print":
        h = 0.42
    elif tipo == "card_noticia" and var == "lateral":
        h = 0.5
    elif tipo == "card_noticia" and var == "tela_cheia":
        w, h = 1.0, 1.0
    return w, h


def posicionar(ctx: dict, p: dict, t0: float, t1: float, w: float, h: float,
               preferido=None, forcar: bool = False, ignorar: str | None = None,
               ignorar_rosto: bool = False, cobrir: bool = False, pessoa: str | None = None) -> dict:
    """Layout inteligente para uma camada nova de w x h (fracao), entre t0 e
    t1: rosto (trilha, se houver), legenda, areas seguras e as outras
    camadas. Devolve o dict de arranjo.encaixar + `nota` em portugues para
    a resposta do modelo.

    `pessoa`: "cima" so quando a pessoa PEDIU (tela dividida com a pessoa em cima e o elemento
    embaixo, na area segura); o padrao e a pessoa embaixo. Se o trecho ja tem uma divisao com a
    pessoa em cima, a camada nova vai para a faixa de baixo dela, sem precisar repetir o pedido."""
    import arranjo
    import divisao as _dv0
    import rosto as _rosto
    if pessoa not in (None, "baixo", "cima"):
        raise ErroFerramenta("pessoa: use \"baixo\" (padrao) ou \"cima\"; recebi %r" % (pessoa,))
    larg, alt = {"16:9": (1920, 1080), "1:1": (1080, 1080)}.get(p.get("formato") or "9:16", (1080, 1920))
    trilha = None
    try:
        trilha = ctx["rosto"]() if ctx.get("rosto") else None
    except Exception:
        trilha = None
    # margem de 4%: a uniao de 3-5 s de rosto que se mexe ja e generosa; com
    # 8% nao sobrava "acima da cabeca" em 9:16 e tudo ia para o lado
    caixa_rosto = _rosto.uniao(trilha, t0, t1, margem=0.04) if trilha else None
    if ignorar_rosto:
        # camada ATRAS da pessoa: pode cruzar o rosto (a pessoa fica por cima);
        # legenda, areas seguras e outras camadas continuam valendo
        caixa_rosto = None
    preset = None
    try:
        preset = ctx["preset_legenda"]() if ctx.get("preset_legenda") else None
    except Exception:
        preset = None
    legenda = arranjo.caixa_legenda(preset, (larg, alt)) if (p.get("legenda") or {}).get("ativa", True) else None
    pessoa_ef = "cima" if (pessoa == "cima" or _dv0.pessoa_em(p.get("divisoes"), t0, t1) == "cima") else None
    r = arranjo.encaixar(w, h, tela=(larg, alt), rosto=caixa_rosto, legenda=legenda,
                         ocupadas=ocupadas_em(p, t0, t1, ignorar, larg, alt),
                         preferido=preferido, forcar=forcar, sem_rosto=ignorar_rosto, cobrir=cobrir,
                         pessoa=pessoa_ef)
    notas = []
    if ignorar_rosto:
        notas.append("camada atras da pessoa: pode cruzar o rosto, a pessoa fica por cima")
    if r.get("rosto_suposto") and not ignorar_rosto:
        notas.append("sem trilha de rosto: supus a pessoa no meio")
    if preferido and r["regiao"] != "preferido" and r["modo"] in ("livre", "reduzido"):
        notas.append("a posicao pedida tapava o rosto/legenda; movi para %s" % r["regiao"])
    if r["modo"] == "reduzido":
        notas.append("reduzido a %d%% para nao tapar o rosto nem a legenda" % int(r["escala"] * 100))
    elif r["modo"] in ("tela_dividida", "cobrir"):
        # A composicao muda de estado (motor/divisao.py): a pessoa vai para a
        # faixa de baixo e o elemento para a de cima. A divisao e gravada no
        # projeto AQUI, e o chamador poe `divisao: id` na camada.
        import divisao as _dv
        td = {**{"cor": _dv.COR_PADRAO, "altura": 0.4, "usa_cenario": False}, **(p.get("tela_dividida") or {})}
        cen = None
        if td.get("usa_cenario") and (p.get("fundo") or {}).get("modo") == "cenario":
            cen = (p.get("fundo") or {}).get("cenario_id")
        try:
            divs, d = _dv.criar_ou_juntar(p.get("divisoes"), t0, t1, r["altura"], cor=td.get("cor"), cenario=cen,
                                          pessoa=pessoa)
        except ValueError as e:
            raise ErroFerramenta(str(e))
        pes = d.get("pessoa")
        enq = _dv.enquadramento(d["altura"], caixa_rosto if trilha else None, pes)
        d["oy"] = enq["oy"]
        d["y_pct_legenda"] = _dv.y_pct_legenda(d["altura"], caixa_rosto if trilha else None, enq, pes)
        if r["modo"] == "tela_dividida":
            r["x"], r["y"] = _dv.centro_elemento(d["altura"], pes)
            if _dv.eh_cima(pes):
                # a faixa de baixo foi pedida/herdada: o resultado diz isso (e o card respeita a area segura)
                r["pessoa"] = "cima"
                if abs(d["y_pct_legenda"] - _dv.LEGENDA_SOB_O_CARD * 100.0) < 1e-6:
                    notas.append("o rosto ocupa o espaco acima da divisa: a legenda fica ABAIXO do card, na area que a "
                                 "interface do app cobre")
            # Na faixa de cima nao ha rosto (a pessoa foi para a de baixo):
            # o lado pedido vale, preso as margens. Antes o card voltava
            # sempre ao centro e "joga para a direita" virava forcar a
            # posicao -- a divisao caia e o card ia para cima do rosto
            # (teste de uso real, 12/10/2026).
            if preferido and preferido[0] is not None:
                meia = min(0.5, float(w) / 2.0)
                lo, hi = arranjo.MARGEM_LATERAL + meia, 1.0 - arranjo.MARGEM_LATERAL - meia
                if hi > lo:
                    r["x"] = round(max(lo, min(hi, float(preferido[0]))), 4)
        p["divisoes"] = divs
        ctx["aplicar"]({"divisoes": divs})
        r["divisao"] = d["id"]
        r["patch_divisoes"] = divs
        notas.append(("TELA DIVIDIDA de %.1f a %.1f s com a PESSOA EM CIMA (faixa do elemento embaixo, %d%%, "
                      "dentro da area segura; a legenda fica entre o rosto e a divisa)"
                      % (float(d["t0"]), float(d["t1"]), int(round(d["altura"] * 100))))
                     if (r["modo"] == "tela_dividida" and _dv.eh_cima(pes)) else
                     "nao cabia inteiro acima da cabeca: TELA DIVIDIDA de %.1f a %.1f s (faixa de cima %d%%, "
                     "a pessoa vai para a faixa de baixo e a legenda para a divisa)"
                     % (float(d["t0"]), float(d["t1"]), int(round(d["altura"] * 100)))
                     if r["modo"] == "tela_dividida" else
                     "COBRE a tela de %.1f a %.1f s (a pessoa some)" % (float(d["t0"]), float(d["t1"])))
    r["nota"] = "; ".join(notas)
    return r


def _adicionar_motion(args: dict, p: dict, dur: float, ctx: dict) -> tuple[str, dict]:
    """Renderiza o motion com o Remotion e grava o item em `motion`.

    O render acontece AQUI, sincrono, porque o item so existe se o arquivo
    existe: um motion sem WebM e um efeito que a pessoa ve na timeline e
    nao sai no video. Se o Remotion falhar, a ferramenta devolve o erro em
    portugues e NADA e gravado -- o modelo escolhe outro caminho.
    """
    import cofre
    import motion_lib
    import remotion
    tipo = str(args.get("tipo") or "")
    if tipo not in motion_lib.TIPOS:
        raise ErroFerramenta("tipo de motion '%s' nao existe; use %s" % (tipo, ", ".join(motion_lib.TIPOS)))
    t0 = _faixa(args.get("t0"), 0, dur or 1e6)
    t1 = _faixa(args.get("t1"), 0, dur or 1e6)
    minimo = 0.4 if tipo == "transicao" else 1.0
    if t0 is None or t1 is None or t1 - t0 < minimo:
        raise ErroFerramenta("tempos invalidos: t0=%r t1=%r. O %s precisa durar pelo menos %.1f s e caber "
                             "nos %.1fs do video." % (t0, t1, tipo, minimo, dur))
    if t1 - t0 > 30:
        raise ErroFerramenta("motion de %.0f s e longo demais (maximo 30 s): divida em dois." % (t1 - t0))
    pedido = dict(args, t0=t0, t1=t1)
    img = str(pedido.get("imagem") or "")
    if img and not img.startswith("data:") and not Path(img).is_absolute():
        pedido["imagem"] = str(ctx["pasta"] / "midia" / img)       # arquivo do projeto -> motion_lib converte
    try:
        props = motion_lib.validar(tipo, pedido, p)                  # tema + motion_padrao + limites
    except ValueError as e:
        raise ErroFerramenta(str(e))
    tam_mo = _tam_motion(tipo, props)
    y_padrao = motion_lib.TIPOS[tipo]["y_padrao"]
    pref = (args.get("x"), args.get("y"))
    pref = (float(pref[0]), float(pref[1])) if all(isinstance(v, (int, float)) for v in pref) else None
    # so o lower third (vive embaixo por definicao), a transicao e o cartao em
    # tela cheia pulam o layout; o cartao `lateral` passa por ele como os
    # outros (nas folhas de 12/10/2026 ele caia em cima do rosto)
    fixo = tipo in ("lower_third", "transicao") or props.get("variante") == "tela_cheia"
    if pref is None and (fixo or props.get("variante") == "lateral"):
        pref = (props["x"], props["y"]) if tipo != "lower_third" else (0.5, y_padrao)
    # "atras da pessoa" so para a palavra gigante (decisao da cliente,
    # 2026-10-11): texto de UMA palavra, maior que a cabeca -- a cabeca
    # cobrir um pedaco e efeito e continua legivel. Qualquer outra camada
    # pedindo atras e recusada com motivo e segue o layout normal (acima da
    # cabeca -> tela dividida).
    atras = args.get("profundidade") in ("atras", "fundo")
    recusa_atras = ""
    if atras:
        ok_atras, motivo = pode_ir_atras(tipo, props)
        if ok_atras:
            props["escala"] = max(float(props.get("escala") or 1.0), ESCALA_PALAVRA_GIGANTE)
        else:
            atras = False
            args = {k: v for k, v in args.items() if k != "profundidade"}
            recusa_atras = "profundidade atras recusada: %s; " % motivo
    arr = ({"x": 0.5, "y": 0.5, "escala": 1.0, "nota": ""} if tipo == "transicao" else
           posicionar(ctx, p, t0, t1, tam_mo[0], tam_mo[1] * float(props.get("escala") or 1.0), preferido=pref,
                      forcar=bool(args.get("forcar_posicao")) or fixo, ignorar_rosto=atras,
                      cobrir=bool(args.get("cobrir")) or props.get("variante") == "tela_cheia",
                      pessoa=args.get("pessoa")))
    if atras and arr.get("modo") in ("tela_dividida", "cobrir"):
        # nao sobrou lugar nem atras (outra camada no trecho): a palavra vai
        # para a faixa de cima como as outras -- la nao ha pessoa para ficar atras
        atras = False
        args = {k: v for k, v in args.items() if k != "profundidade"}
    if atras:
        # a palavra gigante so fica atras se continuar LEGIVEL: a cabeca pode
        # cobrir um pedaco, nao a palavra inteira (enquadramento fechado)
        visivel = _fracao_visivel_atras(ctx, p, t0, t1, arr, tam_mo, float(props.get("escala") or 1.0))
        if visivel < VISIVEL_MINIMO_ATRAS:
            atras = False
            args = {k: v for k, v in args.items() if k != "profundidade"}
            recusa_atras = ("profundidade atras recusada: a cabeca cobriria %d%% da palavra neste enquadramento; "
                            % int(round(100 * (1 - visivel)))) + recusa_atras
            arr = posicionar(ctx, p, t0, t1, tam_mo[0], tam_mo[1] * float(props.get("escala") or 1.0), preferido=pref,
                             forcar=bool(args.get("forcar_posicao")) or fixo,
                             cobrir=bool(args.get("cobrir")) or props.get("variante") == "tela_cheia",
                             pessoa=args.get("pessoa"))
    if recusa_atras:
        arr["nota"] = recusa_atras + (arr.get("nota") or "")
    if arr.get("modo") == "tela_dividida" and arr.get("altura"):
        # o elemento tem de caber na faixa de cima (altura maxima 50%): o
        # cartao `print` com imagem passava dela nas folhas de 12/10/2026.
        # Encolhe ate 80% (abaixo disso e erro de layout, nao solucao).
        import divisao as _dv2
        em_cima = _dv2.eh_cima(arr.get("pessoa"))
        # pessoa em cima: o card vive na faixa de baixo e TERMINA na area segura (a interface do app cobre os 20% finais)
        cabe = (_dv2.caixa_elemento(arr["altura"], "cima")[3] if em_cima
                else float(arr["altura"]) - 2 * _dv2.FOLGA_ELEMENTO)
        alt_el = tam_mo[1] * float(props.get("escala") or 1.0)
        if em_cima and alt_el * 0.8 > cabe + 1e-9:
            raise ErroFerramenta(
                "este %s (%.0f%% da altura) nao cabe na faixa de baixo com a pessoa em cima: a area segura deixa so %.0f%%. "
                "Use um elemento menor (ex.: variante lateral, contador, icone) ou deixe a pessoa embaixo."
                % (tipo, alt_el * 100, cabe * 100))
        if alt_el > cabe:
            esc = max(0.8, round(float(props.get("escala") or 1.0) * cabe / alt_el, 3))
            props["escala"] = esc
            arr["nota"] = (arr.get("nota") or "") + "; escala %.2f (era %.2f) para caber na faixa de cima" % (
                esc, float(props.get("escala") or 1.0) if esc == float(props.get("escala") or 1.0) else alt_el / tam_mo[1])
    props["x"], props["y"] = arr["x"], arr["y"]
    if not remotion.disponivel():
        raise ErroFerramenta("%s Use adicionar_elemento ou cartao_manchete no lugar."
                             % remotion.estado()["motivo"])
    pasta = ctx["pasta"]
    nome_arq = remotion.novo_nome(tipo, props)                       # deterministico: mesmas props, mesmo nome
    usados = [int(m.group(1)) for e in (p.get("motion") or [])
              if (m := re.match(r"mo(\d+)$", str(e.get("id") or "")))]
    novo = {"id": "mo%d" % ((max(usados) + 1) if usados else 1), "tipo": tipo,
            "t0": round(t0, 2), "t1": round(t1, 2), "arquivo": nome_arq, "estado": "fila",
            "props": props, "x": arr["x"], "y": arr["y"], "erro": None,
            **({"profundidade": "atras"} if atras else {}),
            **({"divisao": arr["divisao"]} if arr.get("divisao") else {})}
    patch = {"motion": (p.get("motion") or []) + [novo]}
    if arr.get("patch_divisoes") is not None:
        patch["divisoes"] = arr["patch_divisoes"]
    ctx["aplicar"](patch)
    # a fila grava `ok`/`falhou` no project.json quando terminar (app.py)
    pid = str(p.get("id") or pasta.name)
    sit = remotion.FILA.enfileirar(pid, novo["id"], tipo, props, pasta / "midia" / nome_arq,
                                   cofre.chave_remotion())
    return ("motion %s de %.1fs a %.1fs em (%.2f, %.2f)%s; entrou na fila de render (posicao %d) e "
            "aparece na timeline quando terminar" % (tipo, t0, t1, arr["x"], arr["y"],
                                                    (" -- " + arr["nota"]) if arr["nota"] else "",
                                                    sit.get("posicao", 1)), patch)


MUTAM = frozenset((
    "aplicar_estilo_legenda", "editar_texto_legenda", "destacar_palavra",
    "adicionar_elemento", "remover_elemento", "definir_formato",
    "adicionar_motion", "remover_motion",
    "trocar_fundo", "trocar_cenario", "aplicar_marca_dagua", "configurar_audio",
    "configurar_zoom", "zoom_em_trecho", "trecho_preto_e_branco", "cortar_silencios",
    "remover_trecho", "editar_automaticamente", "escolher_versao",
    "ajustar_camada", "apagar_camada", "duplicar_camada", "limpar_camadas",
    "aplicar_modelo",
))


def reenfileirar_motion(ctx: dict, p: dict, mid: str, props: dict) -> dict:
    """Re-render de um motion com props novas, na fila: grava `props_pendentes`
    e `arquivo_novo` no item (o WebM antigo fica valendo ate o novo terminar;
    app._motion_terminou troca os dois). Usado pela rota da tela e por
    ajustar_camada. Devolve o item como ficou."""
    import cofre
    import remotion
    pasta = ctx["pasta"]
    m = next((x for x in (p.get("motion") or []) if str(x.get("id")) == str(mid)), None)
    if m is None:
        raise ErroFerramenta("motion %s nao existe" % mid)
    if not remotion.disponivel():
        raise ErroFerramenta(remotion.estado()["motivo"])
    novo = remotion.novo_nome(m.get("tipo") or "titulo")
    itens = []
    for x in p.get("motion") or []:
        if str(x.get("id")) == str(mid):
            x = {**x, "estado": "fila", "erro": None, "props_pendentes": props, "arquivo_novo": novo}
            m = x
        itens.append(x)
    ctx["aplicar"]({"motion": itens})
    try:
        licenca = cofre.chave_remotion()
    except Exception:
        licenca = None
    pid = str(p.get("id") or Path(pasta).name)
    remotion.FILA.enfileirar(pid, mid, m.get("tipo") or "titulo", props, Path(pasta) / "midia" / novo, licenca)
    return m


def executar(nome: str, args: dict, ctx: dict) -> tuple[str, dict]:
    """Roda uma ferramenta de backend, guardando o estado para o desfazer.

    Devolve (resumo para a pessoa ler, patch aplicado ao projeto).
    Erro de parametro vira ErroFerramenta, que volta para o modelo corrigir
    -- nunca derruba o chat.
    """
    if nome not in MUTAM:
        return _executar(nome, args, ctx)
    _anotar(ctx, ctx["projeto"](), inicio=True)
    r = _executar(nome, args, ctx)
    # divisao sem camada (camada apagada/limpa): some junto
    import divisao as _dv
    novas = _dv.podar(ctx["projeto"]())
    if novas is not None:
        ctx["aplicar"]({"divisoes": novas})
        resumo, patch = r
        r = (resumo, {**patch, "divisoes": novas})
    _anotar(ctx, ctx["projeto"]())
    return r


def _executar(nome: str, args: dict, ctx: dict) -> tuple[str, dict]:
    p = ctx["projeto"]()
    dur = float((p.get("video") or {}).get("duracao") or 0)
    args = args or {}

    # ----------------------------------------------------------- leitura --
    if nome == "ler_transcricao":
        pal = ctx["palavras"]()
        if not pal:
            raise ErroFerramenta(
                "Este video ainda nao foi transcrito. Peca a transcricao "
                "antes de decidir cortes.")
        # Trecho: num video de 30 min a transcricao tem ~4 000 palavras e
        # ~200 kB em JSON -- nao cabe no resultado de uma ferramenta, e o
        # modelo recebia um corte truncado sem aviso (medido em 10/10/2026
        # com o agente: os ajudantes "nao conseguiram abrir"). Sem t0/t1 a
        # leitura inteira vale ate LIMITE_PALAVRAS; acima disso, pede o
        # trecho em vez de devolver algo que nao chega inteiro.
        t0 = args.get("t0"); t1 = args.get("t1")
        if t0 is not None or t1 is not None:
            try:
                a = float(t0 if t0 is not None else 0)
                b = float(t1 if t1 is not None else dur or 1e9)
            except (TypeError, ValueError):
                raise ErroFerramenta("t0 e t1 tem de ser numeros, em segundos")
            if b <= a:
                raise ErroFerramenta("t1 tem de ser maior que t0")
            sel = [(i, w) for i, w in enumerate(pal)
                   if float(w.get("end") or 0) > a and float(w.get("start") or 0) < b]
        else:
            if len(pal) > LIMITE_PALAVRAS:
                raise ErroFerramenta(
                    "a transcricao tem %d palavras (%.0f min): leia por trecho, "
                    "passando t0 e t1 em segundos, ate ~7 min por chamada."
                    % (len(pal), dur / 60.0))
            sel = list(enumerate(pal))
        return (json.dumps([
            {"i": i, "t": w.get("text"),
             "ini": round(float(w.get("start") or 0), 2),
             "fim": round(float(w.get("end") or 0), 2),
             # so aparece quando esta ligado: linha a mais em 100% das
             # palavras seria token gasto para dizer "false"
             **({"destacada": True} if w.get("destaque") else {})}
            for i, w in sel], ensure_ascii=False), {})

    if nome == "ler_timeline":
        return (json.dumps({
            "duracao": dur,
            "formato": p.get("formato"),
            "cortes": p.get("cortes") or [],
            "legenda": p.get("legenda") or {},
            "elementos": [{"id": e.get("id"), "icone": e.get("icone"),
                           "t0": e.get("t0"), "t1": e.get("t1")}
                          for e in (p.get("elementos") or [])],
            "motion": [{"id": m.get("id"), "tipo": m.get("tipo"), "t0": m.get("t0"),
                        "t1": m.get("t1"), "estado": m.get("estado")}
                       for m in (p.get("motion") or [])],
            "fundo": (p.get("fundo") or {}).get("modo"),
            "marca": p.get("marca") or {},
            "auto": p.get("auto") or {},
            "transcrito": bool(ctx["palavras"]()),
            "modelo": p.get("modelo"),
            "regras_modelo": p.get("regras_modelo") or "",
            "divisoes": p.get("divisoes") or [],
            "cadencia": p.get("cadencia") or {},
        }, ensure_ascii=False), {})

    if nome == "listar_estilos":
        return json.dumps(sorted(ia_edicao.estilos_validos())), {}

    if nome == "listar_elementos":
        busca = (args.get("busca") or "").strip().lower()
        cat = elementos.catalogo()
        if busca:
            achados = [i["id"] for c in cat for i in c["itens"]
                       if busca in i["busca"] or busca in i["id"]]
            return json.dumps(achados, ensure_ascii=False), {}
        return json.dumps([{"categoria": c["nome"],
                            "itens": [i["id"] for i in c["itens"]]}
                           for c in cat], ensure_ascii=False), {}

    # ----------------------------------------------------------- legenda --
    if nome == "aplicar_estilo_legenda":
        est = args.get("estilo")
        if est not in ia_edicao.estilos_validos():
            raise ErroFerramenta(
                "estilo '%s' nao existe. Use listar_estilos." % est)
        aj = {}
        cor = _hex(args.get("cor_destaque"))
        if cor:
            aj["cor_destaque"] = cor
        y = _faixa(args.get("y_pct"), 0, 100, int)
        if y is not None:
            aj["y_pct"] = y
        # "deixa a legenda maior" caia aqui sem ter como: a ferramenta so
        # expunha estilo, cor e altura, e a IA respondia que o editor nao
        # tinha ajuste de tamanho -- tinha, o preview e o caption_styles ja
        # honram `tamanho` nos ajustes. Visto na passada manual de 09/10.
        tam = _faixa(args.get("tamanho"), 30, 200, int)
        if tam is not None:
            aj["tamanho"] = tam
        patch = {"legenda": {"estilo": est, "ajustes": aj, "ativa": True}}
        ctx["aplicar"](patch)
        return ("legenda no estilo %s%s%s"
                % (est, ", cor #" + cor if cor else "",
                   ", %d px" % tam if tam is not None else ""),
                patch)

    if nome == "editar_texto_legenda":
        pal = ctx["palavras"]()
        i = args.get("indice")
        if not isinstance(i, int) or not (0 <= i < len(pal)):
            raise ErroFerramenta(
                "indice %r fora da transcricao (0 a %d)." % (i, len(pal) - 1))
        texto = (args.get("texto") or "").strip()
        if not texto:
            raise ErroFerramenta("texto vazio.")
        antes = pal[i].get("text")
        ctx["gravar_palavra"](i, texto)
        return ("texto da legenda: '%s' virou '%s'" % (antes, texto), {})

    if nome == "destacar_palavra":
        pal = ctx["palavras"]()
        if not pal:
            raise ErroFerramenta(
                "Este video ainda nao foi transcrito, entao nao ha palavra "
                "para destacar.")
        i = args.get("indice")
        if not isinstance(i, int) or not (0 <= i < len(pal)):
            raise ErroFerramenta(
                "indice %r fora da transcricao (0 a %d). Use ler_transcricao."
                % (i, len(pal) - 1))
        ligado = args.get("ligado")
        ligado = True if ligado is None else bool(ligado)
        ctx["marcar_palavra"](i, ligado)
        w = pal[i]
        return ("'%s' em %s %s destaque"
                % ((w.get("text") or "").strip(),
                   mmss(float(w.get("start") or 0)),
                   "com" if ligado else "sem"), {})

    # --------------------------------------------------------- elementos --
    if nome == "adicionar_elemento":
        icone = args.get("icone")
        if icone not in elementos.disponiveis():
            raise ErroFerramenta(
                "icone '%s' nao existe. Use listar_elementos." % icone)
        t0 = _faixa(args.get("t0"), 0, dur or 1e6)
        t1 = _faixa(args.get("t1"), 0, dur or 1e6)
        if t0 is None or t1 is None or t1 - t0 < 0.3:
            raise ErroFerramenta(
                "tempos invalidos: t0=%r t1=%r. O elemento precisa durar pelo "
                "menos 0,3s e caber nos %.1fs do video." % (t0, t1, dur))
        # O id nao pode sair de len(lista): depois de remover um elemento, o
        # proximo add reusaria um numero que ainda esta em uso, e remover por
        # id apagaria o errado. Pega o maior ja usado e soma 1.
        usados = [int(m.group(1)) for e in (p.get("elementos") or [])
                  if (m := re.match(r"ia(\d+)$", str(e.get("id") or "")))]
        tam = _faixa(args.get("tamanho"), 40, 500, int, 180)
        larg_t = {"16:9": 1920, "1:1": 1080}.get(p.get("formato") or "9:16", 1080)
        alt_t = {"16:9": 1080, "1:1": 1080}.get(p.get("formato") or "9:16", 1920)
        pref = (args.get("x"), args.get("y"))
        pref = (float(pref[0]), float(pref[1])) if all(isinstance(v, (int, float)) for v in pref) else None
        arr = posicionar(ctx, p, t0, t1, tam / larg_t, tam / alt_t, preferido=pref,
                         forcar=bool(args.get("forcar_posicao")), pessoa=args.get("pessoa"))
        if arr.get("pessoa") == "cima" and arr.get("modo") == "tela_dividida":
            import divisao as _dv3
            cabe_el = _dv3.caixa_elemento(arr["altura"], "cima")[3]
            if (tam / alt_t) * arr["escala"] > cabe_el + 1e-9:
                raise ErroFerramenta("este icone (%.0f%% da altura) nao cabe na faixa de baixo com a pessoa em cima: a area "
                                     "segura deixa so %.0f%%. Use um tamanho menor ou deixe a pessoa embaixo."
                                     % (tam / alt_t * arr["escala"] * 100, cabe_el * 100))
        tema = p.get("tema") or {}
        anim_pad = (p.get("animacao_padrao") or {}).get("icone") or {}
        novo = {**elementos.ELEMENTO_PADRAO,
                "id": "ia%d" % ((max(usados) + 1) if usados else 1),
                "icone": icone, "t0": round(t0, 2), "t1": round(t1, 2),
                "x": arr["x"], "y": arr["y"],
                "cor": _hex(args.get("cor"), tema.get("cor_destaque") or "FFE600"),
                "tamanho": int(round(tam * arr["escala"])),
                **({k: anim_pad[k] for k in ("entrada", "saida") if anim_pad.get(k)}),
                **({"divisao": arr["divisao"]} if arr.get("divisao") else {})}
        patch = {"elementos": (p.get("elementos") or []) + [novo]}
        if arr.get("patch_divisoes") is not None:
            patch["divisoes"] = arr["patch_divisoes"]
        ctx["aplicar"](patch)
        return ("icone %s de %.1fs a %.1fs em (%.2f, %.2f)%s" % (
            icone, t0, t1, arr["x"], arr["y"], (" -- " + arr["nota"]) if arr["nota"] else ""), patch)

    if nome == "adicionar_motion":
        return _adicionar_motion(args, p, dur, ctx)

    if nome == "remover_motion":
        mid = args.get("id")
        atuais = p.get("motion") or []
        if not any(m.get("id") == mid for m in atuais):
            raise ErroFerramenta("nao ha motion com id '%s'. Os que existem: %s"
                                 % (mid, ", ".join(str(m.get("id")) for m in atuais) or "nenhum"))
        patch = {"motion": [m for m in atuais if m.get("id") != mid]}
        ctx["aplicar"](patch)
        return ("motion %s removido" % mid, patch)

    if nome == "remover_elemento":
        eid = args.get("id")
        atuais = p.get("elementos") or []
        if not any(e.get("id") == eid for e in atuais):
            raise ErroFerramenta(
                "nao ha elemento com id '%s'. Use ler_timeline." % eid)
        patch = {"elementos": [e for e in atuais if e.get("id") != eid]}
        ctx["aplicar"](patch)
        return ("elemento %s removido" % eid, patch)

    # ----------------------------------------------------------- saida --
    if nome == "definir_formato":
        f = args.get("formato")
        if f not in FORMATOS:
            raise ErroFerramenta(
                "formato '%s' nao existe. Use 9:16, 16:9 ou 1:1." % f)
        patch = {"formato": f}
        ctx["aplicar"](patch)
        d = FORMATOS[f]
        aviso = ""
        v = p.get("video") or {}
        # Vertical gravado indo para YouTube: sem fundo, as laterais ficam
        # pretas. Dizer isso agora poupa um render inteiro.
        if (f == "16:9" and v.get("altura", 0) > v.get("largura", 0)
                and (p.get("fundo") or {}).get("modo") in (None, "nenhum")):
            aviso = (" ATENCAO: a gravacao e vertical. Em 16:9 vao sobrar "
                     "laterais vazias -- sugira ligar o fundo desfocado.")
        return ("formato %s (%s, %dx%d)%s"
                % (f, d["nome"], d["larg"], d["alt"], aviso), patch)

    # ------------------------------------------------- fundo, marca, som --
    if nome == "trocar_fundo":
        modo = args.get("modo")
        if modo not in ("nenhum", "cor", "desfoque"):
            raise ErroFerramenta("modo '%s' invalido." % modo)
        f = {"modo": modo}
        cor = _hex(args.get("cor"))
        if cor:
            f["cor"] = cor
        patch = {"fundo": f}
        ctx["aplicar"](patch)
        return ("fundo: %s" % modo, patch)

    if nome == "trocar_cenario":
        import cenarios
        if args.get("remover"):
            patch = cenarios.remover(p)
            ctx["aplicar"](patch)
            return ("cenario removido: fundo original de volta", patch)
        cid = str(args.get("cenario") or "").strip()
        if not cid:
            raise ErroFerramenta("diga qual cenario: um id da biblioteca (%s) ou um arquivo de midia/"
                                 % ", ".join(_ids_cenarios()))
        try:
            patch = cenarios.aplicar(p, cid, desfoque=args.get("desfoque"), sombra=args.get("sombra"),
                                     color_match=args.get("color_match"), escala=args.get("escala"),
                                     pos_x=args.get("pos_x"), pos_y=args.get("pos_y"),
                                     encaixe=args.get("encaixe"), pasta_projeto=ctx["pasta"])
        except ValueError as e:
            raise ErroFerramenta(str(e))
        ctx["aplicar"](patch)
        f = patch.get("fundo") or {}
        return ("cenario %s atras da pessoa (desfoque %s px, sombra %s, ajuste de cor %s); a exportacao vai "
                "recortar a pessoa" % (f.get("cenario_id") or f.get("arquivo"), f.get("desfoque"),
                                      f.get("sombra"), f.get("color_match")), patch)

    if nome == "aplicar_marca_dagua":
        m = {"ativa": bool(args.get("ativa"))}
        if isinstance(args.get("arroba"), str) and args["arroba"].strip():
            a = args["arroba"].strip()
            m["arroba"] = a if a.startswith("@") else "@" + a
        if args.get("pos") in ("sup-esq", "sup-dir", "inf-esq", "inf-dir"):
            m["pos"] = args["pos"]
        o = _faixa(args.get("opacidade"), 0, 1)
        if o is not None:
            m["opacidade"] = round(o, 2)
        patch = {"marca": m}
        ctx["aplicar"](patch)
        return ("marca d'agua %s" % ("ligada" if m["ativa"] else "desligada"),
                patch)

    if nome == "configurar_audio":
        a = {k: bool(args[k]) for k in
             ("normalizar", "reduzir_ruido", "melhorar_voz")
             if isinstance(args.get(k), bool)}
        if not a:
            raise ErroFerramenta("nenhum ajuste de audio informado.")
        patch = {"auto": a}
        ctx["aplicar"](patch)
        return ("audio: " + ", ".join("%s %s" % (k, "sim" if v else "nao")
                                      for k, v in a.items()), patch)

    if nome == "configurar_zoom":
        a = {"zoom_dinamico": bool(args.get("ligado"))}
        z = _faixa(args.get("intensidade"), 1.0, 1.3)
        if z is not None:
            a["zoom_intensidade"] = round(z, 3)
        patch = {"auto": a}
        ctx["aplicar"](patch)
        return ("zoom %s (vale para o video inteiro)"
                % ("ligado" if a["zoom_dinamico"] else "desligado"), patch)

    if nome == "zoom_em_trecho":
        atuais = [t for t in ((p.get("auto") or {}).get("zoom_trechos") or [])
                  if isinstance(t, dict)]
        if args.get("limpar"):
            if not atuais:
                raise ErroFerramenta("nao ha zoom por trecho para apagar.")
            patch = {"auto": {"zoom_trechos": []}}
            ctx["aplicar"](patch)
            return ("%d zoom(s) por trecho apagados" % len(atuais), patch)

        t0 = _faixa(args.get("t0"), 0, dur or 1e6)
        t1 = _faixa(args.get("t1"), 0, dur or 1e6)
        if t0 is None or t1 is None or t1 - t0 < 0.3:
            raise ErroFerramenta(
                "tempos invalidos: t0=%r t1=%r. O zoom precisa durar pelo "
                "menos 0,3s e caber nos %.1fs do video."
                % (args.get("t0"), args.get("t1"), dur))
        if len(atuais) >= MAX_ZOOM_TRECHOS:
            raise ErroFerramenta(
                "ja ha %d zooms por trecho, que e o maximo. Apague com "
                "limpar=true antes de pedir outro." % MAX_ZOOM_TRECHOS)
        k = _faixa(args.get("intensidade"), 1.0, 1.3, float, 1.12)
        novo = {"t0": round(t0, 2), "t1": round(t1, 2),
                "intensidade": round(k, 3)}
        if args.get("tremor"):
            novo["tremor"] = True
        # Sobreposicao viraria duas expressoes disputando o mesmo instante no
        # zoompan, e a primeira ganharia calada. Recusar e mais honesto.
        for z in atuais:
            if (float(z.get("t1", 0)) > novo["t0"]
                    and float(z.get("t0", 0)) < novo["t1"]):
                raise ErroFerramenta(
                    "ja existe zoom de %s a %s, que encosta neste pedido. "
                    "Apague com limpar=true ou escolha outro trecho."
                    % (mmss(z.get("t0")), mmss(z.get("t1"))))
        lista = sorted(atuais + [novo], key=lambda z: float(z.get("t0", 0)))
        patch = {"auto": {"zoom_trechos": lista}}
        ctx["aplicar"](patch)
        return ("zoom de %.0f%%%s de %s a %s"
                % ((k - 1) * 100, " com tremor" if novo.get("tremor") else "", mmss(t0), mmss(t1)), patch)

    if nome == "trecho_preto_e_branco":
        atuais = [t for t in ((p.get("auto") or {}).get("pb_trechos") or [])
                  if isinstance(t, (list, tuple)) and len(t) == 2]
        if args.get("limpar"):
            patch = {"auto": {"pb_trechos": []}}
            ctx["aplicar"](patch)
            return ("%d trecho(s) em preto e branco apagados" % len(atuais), patch)
        t0 = _faixa(args.get("t0"), 0, dur or 1e6)
        t1 = _faixa(args.get("t1"), 0, dur or 1e6)
        if t0 is None or t1 is None or t1 - t0 < 0.3:
            raise ErroFerramenta("tempos invalidos: t0=%r t1=%r (minimo 0,3 s, dentro dos %.1fs do video)"
                                 % (args.get("t0"), args.get("t1"), dur))
        lista = sorted([[float(a), float(b)] for a, b in atuais] + [[round(t0, 2), round(t1, 2)]])
        patch = {"auto": {"pb_trechos": lista}}
        ctx["aplicar"](patch)
        return ("preto e branco de %s a %s" % (mmss(t0), mmss(t1)), patch)

    # ------------------------------------------------------------ corte ---
    if nome == "cortar_silencios":
        # POR QUE ISTO MEDE EM VEZ DE SO LIGAR UM FLAG:
        #
        # `exportar()` decide os blocos assim:
        #     if q["auto"]["remover_silencios"]: blocos = <silencios>
        #     if ativos:                         blocos = sorted(ativos)
        # Os `cortes` ganham. Entao, num projeto que ja tem cortes -- e
        # qualquer um que passou pela edicao automatica tem --, ligar o flag
        # nao mudava um quadro do arquivo final. Medido em 09/10/2026: a IA
        # respondeu "configurei para cortar qualquer pausa a partir de 0,5s"
        # num projeto com 5 cortes gravados, e o render saiu identico.
        #
        # Medindo aqui, o corte entra em `cortes`: aparece na timeline, vale
        # na exportacao e da os numeros que a resposta precisa dizer.
        a = dict(p.get("auto") or {})
        pedida = args.get("intensidade") in emendas.INTENSIDADES
        inten = args["intensidade"] if pedida else (a.get("corte_intensidade") or emendas.PADRAO)
        k = emendas.parametros(inten)
        if pedida:
            # a intensidade pedida manda nos numeros; os sliders do projeto
            # seguem o que foi pedido no chat
            a["silencio_minimo"], a["silencio_margem"] = k["silencio_minimo"], k["silencio_margem"]
        s = _faixa(args.get("minimo_s"), 0.2, 3.0, float,
                   float(a.get("silencio_minimo") or k["silencio_minimo"]))
        db = _faixa(args.get("limite_db"), -60, -10, int,
                    int(a.get("silencio_limiar") or -32))
        margem = _faixa(args.get("margem_s"), 0.0, 0.5, float,
                        float(a.get("silencio_margem") or k["silencio_margem"]))

        src = _fonte(p, ctx)
        palavras = ctx["palavras"]() if ctx.get("palavras") else []
        # audio + pausas da transcricao: gravacao com ruido de fundo nao tem
        # "silencio" para o detector, mas a fala para do mesmo jeito
        achados = emendas.silencios_com_transcricao(motor.silencios(src, db, s), palavras, s)
        if not achados:
            raise ErroFerramenta(
                "nao achei pausa nenhuma a partir de %.2fs neste video, nem no "
                "audio (limite %d dB) nem na transcricao. Para pegar as pausas "
                "curtas, use intensidade agressiva." % (s, db))

        antes = tempo.trechos(p.get("cortes"), dur)
        fica = _intersecao(antes, motor.manter(dur, achados, margem))
        # cortes invisiveis: emenda entre palavras, com folga; respiro fica
        fica = emendas.ajustar(fica, palavras, dur, margem, k["pausa_frase"], s)
        total_antes = sum(b - x for x, b in antes)
        total = _exigir_sobra(fica, dur, "a remocao de silencios")
        cortado = total_antes - total
        if cortado <= 0.05:
            raise ErroFerramenta(
                "os %d silencios que achei sao respiros dentro da frase ou ja "
                "estao fora do video: nao sobrou nada para cortar. Para tirar "
                "as respiradas tambem, use intensidade agressiva." % len(achados))

        a.update({"remover_silencios": True, "silencio_minimo": round(s, 2),
                  "silencio_limiar": db, "silencio_margem": round(margem, 2),
                  "corte_intensidade": inten})
        patch = {"auto": a, "cortes": _para_cortes(fica)}
        ctx["aplicar"](patch)
        return ("cortei %d silencio%s a partir de %.2fs (%s); o video foi de "
                "%s para %s, em %d trecho%s"
                % (len(achados), "s" if len(achados) != 1 else "", s,
                   _faixas(achados[:8]), mmss(total_antes), mmss(total),
                   len(fica), "s" if len(fica) != 1 else ""), patch)

    if nome == "remover_trecho":
        t0 = _faixa(args.get("t0"), 0, dur or 1e6)
        t1 = _faixa(args.get("t1"), 0, dur or 1e6)
        if t0 is None or t1 is None or t1 - t0 < 0.05:
            raise ErroFerramenta(
                "tempos invalidos: t0=%r t1=%r. O trecho a remover precisa "
                "ter pelo menos 0,05s e caber nos %.1fs do video."
                % (args.get("t0"), args.get("t1"), dur))
        antes = tempo.trechos(p.get("cortes"), dur)
        novos = _subtrair(antes, t0, t1)
        total_antes = sum(b - x for x, b in antes)
        if abs(sum(b - x for x, b in novos) - total_antes) < 0.05:
            raise ErroFerramenta(
                "o trecho de %s a %s ja esta fora do video: nao ha o que "
                "remover ali." % (mmss(t0), mmss(t1)))
        total = _exigir_sobra(novos, dur, "remover de %s a %s"
                              % (mmss(t0), mmss(t1)))
        patch = {"cortes": _para_cortes(novos)}
        ctx["aplicar"](patch)
        motivo = (args.get("motivo") or "").strip()
        return ("tirei de %s a %s (%.1fs%s); o video foi de %s para %s"
                % (mmss(t0), mmss(t1), total_antes - total,
                   ", " + motivo[:60] if motivo else "",
                   mmss(total_antes), mmss(total)), patch)

    # --------------------------------------------------------- desfazer ---
    # ------------------------------------------------- controle total --
    if nome in ("listar_camadas", "trilha_rosto", "ajustar_camada", "apagar_camada",
                "duplicar_camada", "limpar_camadas", "conferir_quadro"):
        import camadas
        try:
            if nome == "listar_camadas":
                t = args.get("t")
                return (json.dumps(camadas.listar(p, ctx, float(t) if t is not None else None),
                                   ensure_ascii=False), {})
            if nome == "trilha_rosto":
                return (json.dumps(camadas.trilha_rosto(p, ctx, args.get("t0"), args.get("t1")),
                                   ensure_ascii=False), {})
            if nome == "ajustar_camada":
                resumo, patch = camadas.ajustar(p, ctx, args, posicionar)
                pend = ctx.pop("_motion_reenfileirar", None)
                ctx["aplicar"](patch)
                if pend:
                    mid, props = pend
                    try:
                        reenfileirar_motion(ctx, ctx["projeto"](), mid, props)
                    except ErroFerramenta as e:
                        resumo += " (re-render nao enfileirado: %s)" % e
                    patch = {"motion": ctx["projeto"]().get("motion")}
                return (resumo, patch)
            if nome == "apagar_camada":
                resumo, patch = camadas.apagar(p, args.get("id"))
                ctx["aplicar"](patch)
                return (resumo, patch)
            if nome == "duplicar_camada":
                resumo, patch = camadas.duplicar(p, ctx, args.get("id"), args.get("t0"), args.get("t1"), posicionar)
                ctx["aplicar"](patch)
                return (resumo, patch)
            if nome == "limpar_camadas":
                resumo, patch = camadas.limpar(p, args.get("manter"))
                if patch:
                    ctx["aplicar"](patch)
                return (resumo, patch)
            if nome == "conferir_quadro":
                t = _faixa(args.get("t"), 0, dur or 1e6)
                if t is None:
                    raise ErroFerramenta("t invalido (0 a %.1f s)" % dur)
                pendentes = _esperar_motion_em(p, float(t), ctx)
                p = ctx["projeto"]()
                rel = camadas.relatorio_quadro(p, ctx, float(t))
                if pendentes:
                    rel["aviso"] = ("estes motion ainda estavam renderizando e NAO aparecem no quadro: %s; "
                                    "confira de novo daqui a pouco" % ", ".join(pendentes))
                reprovado = [c for c in rel.get("conflitos") or [] if c.get("tipo") == "cobre_rosto"]
                if reprovado and ctx.get("quadro"):
                    png = ctx["quadro"](float(t))
                    ctx["anexo_imagem"] = str(png)
                    raise ErroFerramenta(
                        "REPROVADO: informacao sobre o rosto -- %s. Imagem: %s. Mova a camada (acima da cabeca ou "
                        "tela dividida), encurte o trecho ou troque o instante; nao de o quadro como pronto."
                        % ("; ".join(c["texto"] for c in reprovado), png))
                if not ctx.get("quadro"):
                    raise ErroFerramenta("conferir_quadro nao esta disponivel neste contexto")
                png = ctx["quadro"](float(t))
                rel["png"] = str(png)
                rel["como_olhar"] = "leia a imagem com Read e confira: rosto tapado? texto legivel? algo cortado?"
                ctx["anexo_imagem"] = str(png)
                return (json.dumps(rel, ensure_ascii=False), {})
        except camadas.ErroCamada as e:
            raise ErroFerramenta(str(e))

    if nome == "aplicar_modelo":
        import remotion
        bloq = getattr(remotion, "bloqueio", lambda: None)()
        if bloq:
            raise ErroFerramenta(bloq)

    if nome in ("listar_modelos", "aplicar_modelo", "salvar_modelo", "apagar_modelo"):
        import modelos
        try:
            if nome == "listar_modelos":
                return (json.dumps(modelos.listar(), ensure_ascii=False), {})
            if nome == "aplicar_modelo":
                md = modelos.achar(str(args.get("nome") or ""))
                resumo, patch = modelos.aplicar(p, md, Path(ctx["pasta"]) if ctx.get("pasta") else None)
                p = ctx["aplicar"](patch) or ctx["projeto"]()
                ab = md.get("abertura") or {}
                if ab.get("tipo") == "motion" and isinstance(ab.get("motion"), dict):
                    # abertura premium (ex.: URGENTE): um motion da biblioteca
                    # nos primeiros segundos, travado, com origem "abertura"
                    import remotion
                    dur = float((p.get("video") or {}).get("duracao") or 0)
                    # a abertura passa pelo layout como tudo (nada em cima do
                    # rosto); a palavra gigante (URGENTE) pode ir atras da pessoa
                    pedido = {**ab["motion"], "t0": float(ab.get("t0") or 0.0),
                              "t1": min(float(ab.get("t1") or 2.5), dur or 2.5),
                              "x": 0.5, "y": float(ab.get("y") or 0.13)}
                    if remotion.disponivel():
                        try:
                            r_mo, patch_mo = _adicionar_motion(pedido, p, dur, ctx)
                            itens = [({**m, "origem": "abertura", "travado": True} if m is patch_mo["motion"][-1] else m)
                                     for m in patch_mo["motion"]]
                            ctx["aplicar"]({"motion": itens})
                            patch = {**patch, "motion": itens}
                            resumo += " Abertura: " + r_mo
                        except ErroFerramenta as e:
                            resumo += " (abertura nao entrou: %s)" % e
                    else:
                        resumo += " (abertura '%s' nao entrou: %s)" % (
                            ab["motion"].get("texto") or ab["motion"].get("tipo"), remotion.estado()["motivo"])
                return (resumo, patch)
            if nome == "salvar_modelo":
                d = modelos.salvar(p, str(args.get("nome") or ""), str(args.get("descricao") or ""))
                return ("modelo '%s' salvo (id %s); aplica-se com aplicar_modelo" % (d["nome"], d["id"]), {})
            if nome == "apagar_modelo":
                md = modelos.achar(str(args.get("nome") or ""))
                if md.get("origem") != "meu":
                    raise ErroFerramenta("'%s' e um modelo do VOX e nao pode ser apagado" % md["nome"])
                modelos.remover(md["id"])
                return ("modelo '%s' apagado" % md["nome"], {})
        except modelos.ErroModelo as e:
            raise ErroFerramenta(str(e))

    if nome == "desfazer":
        pilha = _ler_pilha(ctx)
        agora = _estado(p)
        if not pilha:
            raise ErroFerramenta(
                "nao tenho estado anterior guardado deste projeto: a pilha de "
                "desfazer comeca na primeira edicao feita por aqui. O Ctrl+Z "
                "da tela desfaz o que foi feito com o mouse.")

        # O alvo e o estado em que COMECOU o ultimo pedido registrado (marca
        # `ini`), que nao seja o pedido atual. Nao se compara o projeto com
        # o topo da pilha para adivinhar se "a ultima mudanca veio de fora":
        # a tela regrava o projeto depois da rodada e o JSON deixa de bater
        # byte a byte -- foi assim que o desfazer, ao vivo, devolveu o topo
        # e nao desfez nada. O que a pessoa mudou com o mouse em campos que
        # o pedido NAO tocou fica; nos campos que o pedido tocou, o desfazer
        # manda. O Ctrl+Z da tela cuida das edicoes do mouse.
        r_atual = ctx.get("rodada") or None
        j = None
        for k in range(len(pilha) - 1, -1, -1):
            marca = _entrada(pilha[k])[2]
            if marca and marca != r_atual:
                j = k
                break
        if j is not None:
            comeco = _entrada(pilha[j])[1]
            fim_rodada = _entrada(pilha[-1])[1]
            tocadas = _mudou(comeco, fim_rodada)
            if not tocadas:
                # a rodada marcada nao mudou nada: ela nao conta
                _gravar_pilha(ctx, pilha[:j])
                raise ErroFerramenta(
                    "o ultimo pedido nao mudou o projeto: nao ha o que "
                    "desfazer dele. Peca de novo se quiser voltar mais.")
            alvo = dict(agora)
            for k in tocadas:
                if k in comeco:
                    alvo[k] = comeco[k]
                else:
                    alvo.pop(k, None)
            # A rodada desfeita some da pilha, e o estado em que ela comecou
            # deixa de ser "comeco de rodada": ele e o fim da anterior. Sem
            # apagar a marca, o proximo desfazer acharia esta rodada de novo,
            # ja vazia, e diria que nao ha o que desfazer.
            r0, e0, _ = _entrada(pilha[j])
            _gravar_pilha(ctx, pilha[:j] + [{"r": r0, "e": e0, "ini": None}])
        else:
            # pilha antiga, sem marcas: um passo por vez, como sempre fez
            r_topo, e_topo, _ = _entrada(pilha[-1])
            igual = json.dumps(e_topo, sort_keys=True) == json.dumps(
                agora, sort_keys=True)
            if igual:
                if len(pilha) < 2:
                    raise ErroFerramenta(
                        "ja estou no estado mais antigo que guardei: nao ha "
                        "mais nada para desfazer.")
                alvo = _entrada(pilha[-2])[1]
                _gravar_pilha(ctx, pilha[:-1])
            else:
                alvo = e_topo
        mudou = _mudou(agora, alvo)
        if not mudou:
            raise ErroFerramenta("o estado anterior e igual ao de agora: "
                                 "nao ha diferenca para desfazer.")
        # `aplicar` FUNDE objetos aninhados (update). Voltar a um estado em
        # que `auto` nao tinha `zoom_trechos` nao removia a chave: o desfazer
        # nunca conseguia tirar algo que uma rodada ACRESCENTOU dentro de um
        # objeto. Chave que existe agora e nao existia antes vai como None,
        # que e o "nao tem" que o resto do codigo ja entende.
        patch = {}
        for k in mudou:
            de, para = agora.get(k), alvo.get(k)
            if isinstance(de, dict) and isinstance(para, dict):
                patch[k] = {**para, **{kk: None for kk in de if kk not in para}}
            else:
                patch[k] = para
        ctx["aplicar"](patch)
        depois = ctx["projeto"]()
        volta = ""
        if "cortes" in mudou:
            volta = ", o video voltou a %s" % mmss(tempo.duracao_saida(
                depois.get("cortes"), dur))
        return ("desfeito: %s voltou ao que era antes%s"
                % (", ".join(mudou), volta), dict(alvo))

    # ---------------------------------------------------------- tarefas ---
    if nome in ("editar_automaticamente", "gerar_tres_versoes", "aplicar_modelo"):
        import remotion
        bloq = getattr(remotion, "bloqueio", lambda: None)()
        if bloq:
            raise ErroFerramenta(bloq)

    if nome == "editar_automaticamente":
        pal = ctx["palavras"]()
        if not pal:
            # Sem transcricao a IA nao tem o que ler. Antes isto virava
            # "rode a transcricao antes" na tela -- contra a definicao do
            # produto: a pessoa solta o video bruto e a IA assiste. Visto na
            # instalacao da cliente em 10/10/2026.
            return (ctx["tarefa"]("fazer_tudo", {}), {})
        r = ia_edicao.planejar(p, pal)
        patch = ia_edicao.plano_para_projeto(r["plano"], p)
        nota = ""
        if p.get("modelo") and "legenda" in patch:
            # Com um modelo aplicado, a identidade (legenda, cores) e do
            # modelo: o plano da IA so entra com cortes, zoom e audio. Visto
            # na rodada real de 11/10/2026: o automatico trocava a legenda
            # do Noticia Urgente por outra e o agente tinha de desfazer.
            patch.pop("legenda", None)
            nota = "\n- legenda e cores mantidas do modelo %s" % p["modelo"]
        ctx["aplicar"](patch)
        return ((r.get("resumo") or "edicao automatica aplicada")
                + "\n" + "\n".join("- " + x for x in r["entendido"]) + nota, patch)

    if nome in ("gerar_tres_versoes", "escolher_versao", "exportar"):
        return ctx["tarefa"](nome, args), {}

    raise ErroFerramenta("ferramenta '%s' nao e executada no backend." % nome)
