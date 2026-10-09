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
  zoom por trecho   o zoom de hoje e global (liga para o video inteiro);
                    `grafo.py` nao aceita faixa de tempo.
  destaque manual   existe `destaque_chave`, automatico por palavra-chave,
                    nao marcacao de uma palavra especifica.

Deixar essas de fora e deliberado: ferramenta declarada e ferramenta que o
modelo CHAMA. Se ela nao fizer nada, a IA diz que editou e o video continua
igual -- o botao falso, so que pior, porque veio com uma frase convincente.
O prompt do chat manda ela dizer a verdade quando pedirem uma destas.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))

import elementos  # noqa: E402
import ia_edicao  # noqa: E402

LIMITE_ACOES = 40   # trava contra laco infinito num pedido so

# Espelho de app.py: FORMATOS. Repetido aqui para nao importar app.py de
# volta (ciclo); os valores precisam bater.
FORMATOS = {
    "9:16": {"larg": 1080, "alt": 1920, "nome": "Vertical"},
    "16:9": {"larg": 1920, "alt": 1080, "nome": "YouTube"},
    "1:1": {"larg": 1080, "alt": 1080, "nome": "Quadrado"},
}


class ErroFerramenta(RuntimeError):
    """Erro que volta PARA O MODELO corrigir, sem derrubar o editor."""


# ===========================================================================
# Definicoes. `args` e JSON Schema, como a API espera.
# ===========================================================================
def _catalogo() -> list[dict]:
    estilos = sorted(ia_edicao.estilos_validos())
    icones = sorted(elementos.disponiveis())
    return [
        # ------------------------------------------------------- leitura --
        {
            "nome": "ler_transcricao", "onde": "backend",
            "desc": "Le a transcricao do video com tempo por palavra. "
                    "Use antes de decidir cortes ou de colocar elementos.",
            "args": {"type": "object", "properties": {}},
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
                    "destaque e a altura.",
            "args": {"type": "object", "properties": {
                "estilo": {"type": "string", "enum": estilos},
                "cor_destaque": {"type": "string",
                                 "description": "hex RRGGBB, sem #"},
                "y_pct": {"type": "integer", "minimum": 0, "maximum": 100,
                          "description": "altura contada do TOPO; "
                                         "62 e alto, 82 e baixo"}},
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

        # ----------------------------------------------------- elementos --
        {
            "nome": "adicionar_elemento", "onde": "backend",
            "desc": "Poe um icone grafico na tela entre dois instantes. "
                    "x e y sao o centro, em fracao da tela; y=0 e o topo. "
                    "Evite o meio (rosto) e a parte de baixo (legenda).",
            "args": {"type": "object", "properties": {
                "icone": {"type": "string", "enum": icones},
                "t0": {"type": "number"}, "t1": {"type": "number"},
                "x": {"type": "number", "minimum": 0, "maximum": 1},
                "y": {"type": "number", "minimum": 0, "maximum": 1},
                "cor": {"type": "string", "description": "hex RRGGBB"},
                "tamanho": {"type": "integer", "minimum": 40, "maximum": 500}},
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
            "desc": "Liga ou desliga o zoom lento. ATENCAO: o zoom vale para "
                    "o VIDEO INTEIRO. Zoom em um trecho especifico ainda nao "
                    "existe neste editor.",
            "args": {"type": "object", "properties": {
                "ligado": {"type": "boolean"},
                "intensidade": {"type": "number",
                                "minimum": 1.0, "maximum": 1.3}},
                "required": ["ligado"]},
        },

        # --------------------------------------------------------- corte --
        {
            "nome": "cortar_silencios", "onde": "backend",
            "desc": "Liga a remocao automatica de silencios.",
            "args": {"type": "object", "properties": {
                "minimo_s": {"type": "number", "minimum": 0.2, "maximum": 3.0,
                             "description": "silencio a partir deste tamanho"},
                "limite_db": {"type": "integer",
                              "minimum": -60, "maximum": -10}}},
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

        # ---------------------------------------------------- tarefas ----
        {
            "nome": "editar_automaticamente", "onde": "backend",
            "desc": "Faz a edicao completa sozinha: le a transcricao e decide "
                    "cortes, estilo de legenda, elementos e audio de uma vez. "
                    "Use quando pedirem 'edita tudo' ou 'edita no automatico'.",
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


def catalogo() -> list[dict]:
    global CATALOGO
    if CATALOGO is None:
        CATALOGO = _catalogo()
    return CATALOGO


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


def executar(nome: str, args: dict, ctx: dict) -> tuple[str, dict]:
    """Roda uma ferramenta de backend.

    Devolve (resumo para a pessoa ler, patch aplicado ao projeto).
    Erro de parametro vira ErroFerramenta, que volta para o modelo corrigir
    -- nunca derruba o chat.
    """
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
        return (json.dumps([{"i": i, "t": w.get("text"),
                             "ini": round(float(w.get("start") or 0), 2),
                             "fim": round(float(w.get("end") or 0), 2)}
                            for i, w in enumerate(pal)], ensure_ascii=False),
                {})

    if nome == "ler_timeline":
        return (json.dumps({
            "duracao": dur,
            "formato": p.get("formato"),
            "cortes": p.get("cortes") or [],
            "legenda": p.get("legenda") or {},
            "elementos": [{"id": e.get("id"), "icone": e.get("icone"),
                           "t0": e.get("t0"), "t1": e.get("t1")}
                          for e in (p.get("elementos") or [])],
            "fundo": (p.get("fundo") or {}).get("modo"),
            "marca": p.get("marca") or {},
            "auto": p.get("auto") or {},
            "transcrito": bool(ctx["palavras"]()),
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
        patch = {"legenda": {"estilo": est, "ajustes": aj, "ativa": True}}
        ctx["aplicar"](patch)
        return ("legenda no estilo %s%s" % (est, ", cor #" + cor if cor else ""),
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
        novo = {**elementos.ELEMENTO_PADRAO,
                "id": "ia%d" % ((max(usados) + 1) if usados else 1),
                "icone": icone, "t0": round(t0, 2), "t1": round(t1, 2),
                "x": _faixa(args.get("x"), 0.05, 0.95, float, 0.78),
                "y": _faixa(args.get("y"), 0.05, 0.95, float, 0.22),
                "cor": _hex(args.get("cor"), "FFE600"),
                "tamanho": _faixa(args.get("tamanho"), 40, 500, int, 180)}
        patch = {"elementos": (p.get("elementos") or []) + [novo]}
        ctx["aplicar"](patch)
        return ("icone %s de %.1fs a %.1fs" % (icone, t0, t1), patch)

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

    # ------------------------------------------------------------ corte ---
    if nome == "cortar_silencios":
        a = {"remover_silencios": True}
        s = _faixa(args.get("minimo_s"), 0.2, 3.0)
        if s is not None:
            a["silencio_minimo"] = round(s, 2)
        db = _faixa(args.get("limite_db"), -60, -10, int)
        if db is not None:
            a["silencio_limiar"] = db
        patch = {"auto": a}
        ctx["aplicar"](patch)
        return ("remocao de silencios ligada", patch)

    # ---------------------------------------------------------- tarefas ---
    if nome == "editar_automaticamente":
        pal = ctx["palavras"]()
        r = ia_edicao.planejar(p, pal)
        patch = ia_edicao.plano_para_projeto(r["plano"], p)
        ctx["aplicar"](patch)
        return ((r.get("resumo") or "edicao automatica aplicada")
                + "\n" + "\n".join("- " + x for x in r["entendido"]), patch)

    if nome in ("gerar_tres_versoes", "escolher_versao", "exportar"):
        return ctx["tarefa"](nome, args), {}

    raise ErroFerramenta("ferramenta '%s' nao e executada no backend." % nome)
