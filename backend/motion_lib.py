"""Catalogo declarativo da biblioteca de motion (Remotion) do VOX.

Cada tipo aqui aponta para UMA composicao registrada em `_remotion/src/Root.tsx`
e diz, para o resto do programa:

  composicao  id da composicao no Remotion
  descricao   o que a ferramenta do chat mostra ao modelo
  tam         (largura, altura) em fracao do quadro, para o layout
              (`posicionar`) e para a caixa do preview
  y_padrao    onde o tipo costuma viver quando ninguem pede posicao
  args        JSON Schema das entradas da ferramenta `adicionar_motion`
  props       callable(args, p) -> props completas para o Remotion

`props(args, p)` e quem aplica os padroes do projeto -- `p["tema"]` (cor,
cor_destaque, fonte) e `p["motion_padrao"][tipo]` (fonte, entrada, estilo,
corCaixa...) -- e quem valida e limita: textos ate N caracteres, numeros
em faixa, enums fechados. Qualquer coisa fora disso levanta `ValueError`
com mensagem em portugues, que a ferramenta devolve ao modelo.

Ordem de precedencia de um campo: o que a pessoa/modelo pediu em `args`
> `motion_padrao[tipo]` do modelo de edicao aplicado > `tema` > padrao
do catalogo. Posicao (x, y) e quadro (largura, altura, fps) tambem saem
daqui, mas o integrador (`ferramentas._adicionar_motion`) sobrescreve x,y
com o que o layout decidir.

O teste `testes/test_motion_lib.py` le o `Root.tsx` e confere que toda
composicao apontada aqui existe la (e vice-versa, tirando o `Card`
antigo, mantido so por compatibilidade com projetos ja gravados).
"""

from __future__ import annotations

import base64
import mimetypes
import re
from pathlib import Path

FORMATOS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
FONTES = ("Montserrat ExtraBold", "Inter", "Anton", "Bebas Neue", "Poppins Bold", "Poppins Black",
          "Instrument Serif")
IMAGEM_MAX_BYTES = 4 * 1024 * 1024
_HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")


# ---------------------------------------------------------------- apoio ----
def _hex(v, padrao: str | None = None) -> str | None:
    if isinstance(v, str) and _HEX.match(v.strip()):
        return v.strip().lstrip("#").upper()
    return padrao


def _texto(args: dict, chave: str, maximo: int, *, obrigatorio=False, tipo="", padrao="",
           manter_espacos=False) -> str:
    v = args.get(chave)
    if v is None:
        v = padrao
    if not isinstance(v, (str, int, float)):
        raise ValueError("%s: `%s` precisa ser texto" % (tipo, chave))
    s = str(v).strip("\r\n\t") if manter_espacos else str(v).strip()
    if obrigatorio and not s:
        raise ValueError("%s precisa de `%s`" % (tipo, chave))
    if len(s) > maximo:
        raise ValueError("%s: `%s` tem %d caracteres; o maximo e %d. Encurte o texto."
                         % (tipo, chave, len(s), maximo))
    return s


def _numero(args: dict, chave: str, minimo: float, maximo: float, padrao: float | None, *, tipo="") -> float | None:
    v = args.get(chave)
    if v is None or v == "":
        return padrao
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ValueError("%s: `%s` precisa ser numero" % (tipo, chave))
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: `%s` precisa ser numero (veio %r)" % (tipo, chave, v))
    if not (minimo <= f <= maximo):
        raise ValueError("%s: `%s` = %s fora da faixa %s a %s" % (tipo, chave, f, minimo, maximo))
    return f


def _opcao(args: dict, pad: dict, chave: str, opcoes: tuple, padrao: str, *, tipo="") -> str:
    v = args.get(chave)
    if v in (None, ""):
        v = pad.get(chave, padrao)
    if v not in opcoes:
        raise ValueError("%s: `%s` = %r nao existe; use %s" % (tipo, chave, v, ", ".join(opcoes)))
    return v


def _bool(args: dict, pad: dict, chave: str, padrao: bool) -> bool:
    v = args.get(chave)
    if v is None:
        v = pad.get(chave, padrao)
    return bool(v)


def _pad(tipo: str, p: dict) -> dict:
    mp = (p or {}).get("motion_padrao") or {}
    d = mp.get(tipo) or {}
    return d if isinstance(d, dict) else {}


def imagem_data_url(caminho: Path | str) -> str:
    """Le um PNG/JPG/WebP do projeto e devolve a data URL que a prop
    `imagem` do CardNoticia espera. Limite de 4 MB: acima disso o pedido
    de render fica pesado e o Chrome demora."""
    arq = Path(caminho)
    if not arq.is_file():
        raise ValueError("imagem nao encontrada: %s" % arq.name)
    mime = mimetypes.guess_type(arq.name)[0] or ""
    if mime not in ("image/png", "image/jpeg", "image/webp"):
        raise ValueError("imagem precisa ser PNG, JPG ou WebP (veio %s)" % (arq.suffix or "sem extensao"))
    dados = arq.read_bytes()
    if len(dados) > IMAGEM_MAX_BYTES:
        raise ValueError("imagem com %.1f MB; o maximo e %d MB. Reduza antes."
                         % (len(dados) / 1048576, IMAGEM_MAX_BYTES // 1048576))
    return "data:%s;base64,%s" % (mime, base64.b64encode(dados).decode("ascii"))


def _base(tipo: str, args: dict, p: dict) -> dict:
    """Props comuns: quadro, duracao, cores e fonte do tema, escala, entrada
    e saida. x,y vem do pedido ou do y_padrao do tipo (o layout decide depois)."""
    p = p or {}
    pad = _pad(tipo, p)
    tema = p.get("tema") or {}
    larg, alt = FORMATOS.get(p.get("formato") or "9:16", FORMATOS["9:16"])
    fps = int(float((p.get("video") or {}).get("fps") or 30) or 30)
    fps = min(60, max(24, fps))
    t0 = _numero(args, "t0", 0, 1e6, None, tipo=tipo)
    t1 = _numero(args, "t1", 0, 1e6, None, tipo=tipo)
    if t0 is not None and t1 is not None:
        segundos = round(t1 - t0, 3)
    else:
        segundos = _numero(args, "segundos", 0.3, 60, 3.0, tipo=tipo)
    minimo, maximo = (0.4, 0.7) if tipo == "transicao" else (1.0, 30.0)
    if not (minimo <= segundos <= maximo):
        raise ValueError("%s: duracao de %.2f s fora da faixa (%.1f a %.1f s)" % (tipo, segundos, minimo, maximo))
    fonte = args.get("fonte") or pad.get("fonte") or tema.get("fonte") or "Montserrat ExtraBold"
    if fonte not in FONTES:
        raise ValueError("%s: fonte %r nao existe; use %s" % (tipo, fonte, ", ".join(FONTES)))
    props = {
        "largura": larg, "altura": alt, "segundos": segundos, "fps": fps,
        "x": _numero(args, "x", 0, 1, 0.5, tipo=tipo),
        "y": _numero(args, "y", 0, 1, TIPOS[tipo]["y_padrao"], tipo=tipo),
        # pedido > motion_padrao[tipo] > tema > padrao (um cartao creme com
        # texto escuro num modelo de legenda branca precisa disto)
        "cor": _hex(args.get("cor"), _hex(pad.get("cor"), _hex(tema.get("cor"), "FFFFFF"))),
        "corDestaque": _hex(args.get("cor_destaque"), _hex(pad.get("corDestaque"), _hex(tema.get("cor_destaque"), "FFD400"))),
        "fonte": fonte,
        "escala": _numero(args, "escala", 0.3, 2.5, float(pad.get("escala") or 1.0), tipo=tipo),
        "rot": 0.0,
        "duracaoEntrada": _numero(args, "duracao_entrada", 0.05, 3, float(pad.get("duracaoEntrada") or 0.45), tipo=tipo),
        "duracaoSaida": _numero(args, "duracao_saida", 0.05, 3, float(pad.get("duracaoSaida") or 0.3), tipo=tipo),
    }
    # entrada e saida nao podem somar mais que o clipe
    if props["duracaoEntrada"] + props["duracaoSaida"] > segundos:
        props["duracaoEntrada"] = round(segundos * 0.4, 3)
        props["duracaoSaida"] = round(segundos * 0.3, 3)
    # cores de caixa e outros escalares do modelo entram como estao
    for k, v in pad.items():
        if k in ("fonte", "entrada", "escala", "duracaoEntrada", "duracaoSaida"):
            continue
        if isinstance(v, (str, int, float, bool)) and k not in props:
            props[k] = v
    cc = _hex(args.get("cor_caixa"))
    if cc:
        props["corCaixa"] = cc
    return props


# -------------------------------------------------------------- por tipo ----
def _titulo(args: dict, p: dict) -> dict:
    pad = _pad("titulo", p)
    props = _base("titulo", args, p)
    texto = _texto(args, "texto", 80, obrigatorio=True, tipo="titulo")
    if texto.count("*") % 2:
        raise ValueError("titulo: marque a palavra-chave com um asterisco de cada lado, ex.: *preso*")
    # um marcador por PALAVRA: `*peça à justiça*` vira `*peça* *à* *justiça*`.
    # A composicao quebra as linhas antes de ler os asteriscos, e um marcador
    # que atravessava a quebra saia como texto (rodada real de 12/10/2026).
    texto = re.sub(r"\*([^*]+)\*", lambda m: " ".join("*%s*" % w for w in m.group(1).split()), texto)
    props.update(
        texto=texto,
        subtexto=_texto(args, "subtexto", 60, tipo="titulo"),
        kicker=_texto(args, "kicker", 24, tipo="titulo", padrao=pad.get("kicker") or ""),
        estilo=_opcao(args, pad, "estilo", ("destaque", "mascara", "palavra", "serif"), "destaque", tipo="titulo"),
        entrada=_opcao(args, pad, "entrada", ("pop", "subir", "digitar"), "pop", tipo="titulo"),
        marcador=_opcao(args, pad, "marcador", ("pilula", "sublinhado"), "sublinhado", tipo="titulo"),
        maiusculas=_bool(args, pad, "maiusculas", False),
        caixa=_bool(args, pad, "caixa", False),
    )
    return props


def _card_noticia(args: dict, p: dict) -> dict:
    pad = _pad("card_noticia", p)
    props = _base("card_noticia", args, p)
    variante = _opcao(args, pad, "variante", ("manchete", "print", "urgente", "lateral", "tela_cheia"),
                      "manchete", tipo="card_noticia")
    imagem = str(args.get("imagem") or "").strip()
    if imagem and not imagem.startswith("data:image/"):
        imagem = imagem_data_url(imagem)        # caminho de arquivo do projeto
    if imagem and len(imagem) > IMAGEM_MAX_BYTES * 1.4:
        raise ValueError("card_noticia: a imagem passa de %d MB" % (IMAGEM_MAX_BYTES // 1048576))
    props.update(
        titulo=_texto(args, "titulo", 160, obrigatorio=True, tipo="card_noticia"),
        veiculo=_texto(args, "veiculo", 30, tipo="card_noticia"),
        data=_texto(args, "data", 24, tipo="card_noticia"),
        dominio=_texto(args, "dominio", 40, tipo="card_noticia"),
        variante=variante,
        imagem=imagem,
        lado=_opcao(args, pad, "lado", ("esquerda", "direita"), "direita", tipo="card_noticia"),
        largura_frac=_numero(args, "largura_frac", 0.3, 1, 0.9 if variante != "lateral" else 0.46, tipo="card_noticia"),
    )
    if variante == "lateral" and args.get("x") is None:
        props["x"] = 0.75 if props["lado"] == "direita" else 0.25
    if variante == "tela_cheia":
        props["x"], props["y"] = 0.5, 0.5
    return props


def _lower_third(args: dict, p: dict) -> dict:
    pad = _pad("lower_third", p)
    props = _base("lower_third", args, p)
    nome = args.get("nome") if args.get("nome") not in (None, "") else args.get("texto")
    props.update(
        nome=_texto({"nome": nome}, "nome", 40, obrigatorio=True, tipo="lower_third"),
        cargo=_texto({"cargo": args.get("cargo") if args.get("cargo") not in (None, "") else args.get("subtexto")},
                     "cargo", 50, tipo="lower_third"),
        lado=_opcao(args, pad, "lado", ("esquerda", "direita"), "esquerda", tipo="lower_third"),
    )
    if args.get("x") is None:
        props["x"] = 0.5
    return props


def _contador(args: dict, p: dict) -> dict:
    pad = _pad("contador", p)
    props = _base("contador", args, p)
    if args.get("ate") is None:
        raise ValueError("contador precisa de `ate` (e opcionalmente `de`) numericos")
    de = _numero(args, "de", -1e9, 1e9, 0.0, tipo="contador")
    ate = _numero(args, "ate", -1e9, 1e9, None, tipo="contador")
    decimais = _numero(args, "decimais", 0, 2, None, tipo="contador")
    if decimais is None:
        decimais = 0 if float(ate).is_integer() and float(de).is_integer() else 1
    props.update(
        de=de, ate=ate, decimais=int(decimais),
        # os espacos das pontas FICAM: "3 mil" + " presos" (strip tirava o
        # espaco e saia "1.941presos", visto nas folhas de 11/10/2026)
        prefixo=_texto(args, "prefixo", 12, tipo="contador", manter_espacos=True),
        sufixo=_texto(args, "sufixo", 24, tipo="contador", manter_espacos=True),
        legenda=_texto(args, "legenda", 60, tipo="contador"),
        duracaoContagem=_numero(args, "duracao_contagem", 0.3, 10,
                                min(float(pad.get("duracaoContagem") or 1.6), props["segundos"] * 0.7), tipo="contador"),
        caixa=_bool(args, pad, "caixa", False),
    )
    return props


def _checklist(args: dict, p: dict) -> dict:
    props = _base("checklist", args, p)
    itens = []
    for it in (args.get("itens") or []):
        if isinstance(it, str):
            it = {"texto": it}
        if not isinstance(it, dict) or not str(it.get("texto") or "").strip():
            continue
        t = _numero(it, "t", 0, 1e4, None, tipo="checklist")   # acima do clipe: encurta abaixo
        itens.append({"texto": _texto(it, "texto", 40, tipo="checklist"), "t": t})
    if not itens:
        raise ValueError("checklist precisa de `itens`: [{texto, t}], t em segundos desde o inicio")
    if len(itens) > 8:
        raise ValueError("checklist com %d itens; o maximo e 8" % len(itens))
    # sem `t`, distribui ao longo do clipe (depois da entrada)
    seg = props["segundos"]
    for i, it in enumerate(itens):
        if it["t"] is None:
            it["t"] = round(props["duracaoEntrada"] + 0.2 + i * max(0.35, (seg - props["duracaoEntrada"] - 1.0) / len(itens)), 2)
        it["t"] = round(min(it["t"], max(0.0, seg - props["duracaoSaida"] - 0.3)), 2)
    props.update(itens=itens, titulo=_texto(args, "titulo", 30, tipo="checklist"),
                 largura_frac=_numero(args, "largura_frac", 0.2, 1, 0.8, tipo="checklist"))
    return props


def _painel(tipo: str, args: dict, p: dict) -> dict:
    """Base dos paineis explicativos (grafico, comparacao, linha do tempo): o card ocupa
    `largura_frac` x `altura_frac` do quadro e cabe na faixa da tela dividida (`vox divisao`)."""
    props = _base(tipo, args, p)
    props.update(titulo=_texto(args, "titulo", 30, tipo=tipo),
                 largura_frac=_numero(args, "largura_frac", 0.3, 1, 0.9, tipo=tipo),
                 altura_frac=_numero(args, "altura_frac", 0.12, 0.6, 0.3, tipo=tipo))
    return props


def _grafico(args: dict, p: dict) -> dict:
    props = _painel("grafico", args, p)
    pontos = []
    for it in (args.get("pontos") or []):
        if not isinstance(it, dict) or it.get("valor") is None:
            continue
        pontos.append({"rotulo": _texto(it, "rotulo", 16, tipo="grafico"),
                       "valor": _numero(it, "valor", -1e12, 1e12, None, tipo="grafico")})
    if not (2 <= len(pontos) <= 8):
        raise ValueError("grafico precisa de 2 a 8 `pontos`: [{rotulo, valor}] com os valores que a pessoa DISSE (%d recebidos)" % len(pontos))
    decimais = _numero(args, "decimais", 0, 2, None, tipo="grafico")
    if decimais is None:
        decimais = 0 if all(float(x["valor"]).is_integer() for x in pontos) else 1
    props.update(pontos=pontos, decimais=int(decimais),
                 formato=_opcao(args, _pad("grafico", p), "formato", ("linha", "barras"), "linha", tipo="grafico"),
                 prefixo=_texto(args, "prefixo", 8, tipo="grafico", manter_espacos=True),
                 sufixo=_texto(args, "sufixo", 12, tipo="grafico", manter_espacos=True))
    return props


def _comparacao(args: dict, p: dict) -> dict:
    props = _painel("comparacao", args, p)
    lados = {}
    for k in ("a", "b"):
        nome = _texto(args, k + "_titulo", 22, obrigatorio=True, tipo="comparacao")
        itens = [_texto({"i": t}, "i", 38, tipo="comparacao") for t in (args.get(k + "_itens") or []) if str(t).strip()]
        if len(itens) > 4:
            raise ValueError("comparacao: `%s_itens` tem %d linhas; o maximo e 4" % (k, len(itens)))
        lados[k + "_titulo"], lados[k + "_itens"] = nome, itens
    props.update(lados)
    return props


def _linha_tempo(args: dict, p: dict) -> dict:
    props = _painel("linha_tempo", args, p)
    marcos = []
    for it in (args.get("marcos") or []):
        if isinstance(it, str):
            it = {"rotulo": it}
        if not isinstance(it, dict) or not str(it.get("rotulo") or "").strip():
            continue
        marcos.append({"rotulo": _texto(it, "rotulo", 16, tipo="linha_tempo"), "texto": _texto(it, "texto", 40, tipo="linha_tempo")})
    if not (2 <= len(marcos) <= 5):
        raise ValueError("linha_tempo precisa de 2 a 5 `marcos`: [{rotulo, texto}] (%d recebidos)" % len(marcos))
    props["marcos"] = marcos
    return props


def _explicacao(args: dict, p: dict) -> dict:
    """Painel explicativo de varias batidas (`explicacao_lib`). As batidas chegam com `t` em segundos relativos ao
    painel (o kit troca os indices de palavra por segundos com `explicacao_lib.resolver`)."""
    import explicacao_lib as E
    props = _base("explicacao", args, p)
    # a duracao do painel e a da SAIDA (a janela com os cortes tirados), nao `t1 - t0` da fonte: o `resolver` manda `segundos`
    if args.get("segundos") is not None:
        seg = _numero(args, "segundos", 1.0, 30.0, None, tipo="explicacao")
        props["segundos"] = round(seg, 3)
        props["duracaoEntrada"] = min(props["duracaoEntrada"], round(seg * 0.4, 3))
        props["duracaoSaida"] = min(props["duracaoSaida"], round(seg * 0.3, 3))
    altura_frac = _numero(args, "altura_frac", 0.12, 0.6, 0.4, tipo="explicacao")
    lugar = args.get("lugar") or "faixa"
    fundo = args.get("fundo") or "escuro"
    if lugar not in E.LUGARES:
        raise ValueError("explicacao: `lugar` = %r nao existe; use %s" % (lugar, ", ".join(E.LUGARES)))
    if fundo not in E.FUNDOS:
        raise ValueError("explicacao: `fundo` = %r nao existe; use %s" % (fundo, ", ".join(E.FUNDOS)))
    if args.get("y") is None:
        props["y"] = round(altura_frac / 2, 4)               # a faixa de cima da tela dividida
    acabamento = args.get("acabamento") or "completo"
    if acabamento not in ("completo", "leve"):
        raise ValueError("explicacao: `acabamento` = %r nao existe; use completo ou leve" % acabamento)
    props.update(lugar=lugar, fundo=fundo, acabamento=acabamento, altura_frac=altura_frac,
                 largura_frac=_numero(args, "largura_frac", 0.3, 1, 1.0 if lugar == "faixa" else 0.9, tipo="explicacao"),
                 batidas=E.validar_batidas(args.get("batidas"), props["segundos"]))
    return props


def _destaque(args: dict, p: dict) -> dict:
    pad = _pad("destaque", p)
    props = _base("destaque", args, p)
    props.update(
        forma=_opcao(args, pad, "forma", ("pilula", "sublinhado", "circulo", "seta", "risco"), "sublinhado", tipo="destaque"),
        largura_frac=_numero(args, "largura", 0.02, 1, 0.3, tipo="destaque"),
        altura_frac=_numero(args, "altura", 0.01, 1, 0.07, tipo="destaque"),
        espessura=_numero(args, "espessura", 0.3, 3, float(pad.get("espessura") or 1.0), tipo="destaque"),
        tremor=_numero(args, "tremor", 0, 3, float(pad.get("tremor") if pad.get("tremor") is not None else 1.0), tipo="destaque"),
    )
    return props


def _juridico(args: dict, p: dict) -> dict:
    pad = _pad("juridico", p)
    props = _base("juridico", args, p)
    props.update(
        item=_opcao(args, pad, "item", ("balanca", "martelo", "documento", "codigo", "calendario"), "balanca", tipo="juridico"),
        texto=_texto(args, "texto", 8, tipo="juridico"),
        entrada=_opcao(args, pad, "entrada", ("pop", "queda"), "queda", tipo="juridico"),
    )
    return props


def _transicao(args: dict, p: dict) -> dict:
    pad = _pad("transicao", p)
    props = _base("transicao", args, p)
    # O sub-tipo chama-se `efeito`: `tipo` ja e o tipo do motion ("transicao")
    # na ferramenta adicionar_motion -- com o mesmo nome o modelo nunca
    # conseguia pedir um flash (visto na rodada real de 11/10/2026). `tipo`
    # com um valor do enum continua aceito (projetos/testes antigos).
    efeitos = ("wipe", "flash", "zoom_blur", "slide")
    a2 = dict(args)
    if a2.get("efeito") is None and a2.get("tipo") in efeitos:
        a2["efeito"] = a2["tipo"]
    pad2 = dict(pad)
    if pad2.get("efeito") is None and pad2.get("tipo") in efeitos:
        pad2["efeito"] = pad2["tipo"]
    props.update(
        tipo=_opcao(a2, pad2, "efeito", efeitos, "wipe", tipo="transicao"),
        direcao=_opcao(args, pad, "direcao", ("direita", "esquerda", "baixo", "cima"), "direita", tipo="transicao"),
        x=0.5, y=0.5, escala=1.0,
    )
    cf = _hex(args.get("cor_fundo"))
    if cf:
        props["corFundo"] = cf
    return props


# --------------------------------------------------------------- catalogo ----
_COMUNS_ARGS = {
    "t0": {"type": "number", "description": "inicio em segundos"},
    "t1": {"type": "number", "description": "fim em segundos"},
    "x": {"type": "number", "minimum": 0, "maximum": 1, "description": "centro horizontal (fracao); omita para o layout decidir"},
    "y": {"type": "number", "minimum": 0, "maximum": 1, "description": "centro vertical (fracao); omita para o layout decidir"},
    "escala": {"type": "number", "minimum": 0.3, "maximum": 2.5},
    "cor": {"type": "string", "description": "hex RRGGBB; padrao: tema"},
    "cor_destaque": {"type": "string", "description": "hex RRGGBB; padrao: tema"},
    "fonte": {"type": "string", "enum": list(FONTES)},
    "duracao_entrada": {"type": "number", "minimum": 0.05, "maximum": 3},
    "duracao_saida": {"type": "number", "minimum": 0.05, "maximum": 3},
}


def _args(proprios: dict, obrigatorios: list[str]) -> dict:
    return {"type": "object", "properties": {**proprios, **_COMUNS_ARGS}, "required": ["t0", "t1"] + obrigatorios}


TIPOS: dict[str, dict] = {
    "titulo": {
        "composicao": "Titulo",
        "descricao": ("Titulo animado premium (ate 3 linhas, 90% da largura). estilo: destaque (marque a palavra-chave "
                      "com *asteriscos*: sai na cor de destaque com pilula/sublinhado animado), mascara (revela linha a "
                      "linha), palavra (palavra por palavra com mola), serif (editorial, serif italica, kicker em caixa alta)."),
        "tam": (0.9, 0.18), "y_padrao": 0.3,
        "args": _args({
            "texto": {"type": "string", "maxLength": 80, "description": "ate 80 caracteres; *palavra* = destaque"},
            "subtexto": {"type": "string", "maxLength": 60},
            "kicker": {"type": "string", "maxLength": 24, "description": "rotulo pequeno em caixa alta acima"},
            "estilo": {"type": "string", "enum": ["destaque", "mascara", "palavra", "serif"]},
            "marcador": {"type": "string", "enum": ["pilula", "sublinhado"], "description": "so no estilo destaque"},
            "entrada": {"type": "string", "enum": ["pop", "subir", "digitar"], "description": "so no estilo destaque"},
            "maiusculas": {"type": "boolean"},
            "caixa": {"type": "boolean", "description": "caixa escura atras do texto"},
        }, ["texto"]),
        "props": _titulo,
    },
    "card_noticia": {
        "composicao": "CardNoticia",
        "descricao": ("Cartao de noticia premium em vidro fosco, titulo legivel no celular (nunca abaixo de 48 px). "
                      "variante: manchete (terco de cima), print (area de imagem: `imagem` = arquivo do projeto), "
                      "urgente (faixa vermelha URGENTE), lateral (estreito, ancorado num lado), tela_cheia (B-roll)."),
        "tam": (0.9, 0.26), "y_padrao": 0.3,
        "args": _args({
            "titulo": {"type": "string", "maxLength": 160},
            "veiculo": {"type": "string", "maxLength": 30, "description": "ex.: G1, Folha, STF"},
            "data": {"type": "string", "maxLength": 24},
            "dominio": {"type": "string", "maxLength": 40, "description": "ex.: g1.globo.com"},
            "variante": {"type": "string", "enum": ["manchete", "print", "urgente", "lateral", "tela_cheia"]},
            "imagem": {"type": "string", "description": "variante print: nome do arquivo de imagem do projeto"},
            "lado": {"type": "string", "enum": ["esquerda", "direita"], "description": "variante lateral"},
            "largura_frac": {"type": "number", "minimum": 0.3, "maximum": 1},
        }, ["titulo"]),
        "props": _card_noticia,
    },
    "lower_third": {
        "composicao": "LowerThird",
        "descricao": "Lower third em vidro com barra de acento: nome e cargo, deslizando de um lado. Vive embaixo (y 0,86).",
        "tam": (0.6, 0.12), "y_padrao": 0.86,
        "args": _args({
            "nome": {"type": "string", "maxLength": 40},
            "cargo": {"type": "string", "maxLength": 50},
            "lado": {"type": "string", "enum": ["esquerda", "direita"]},
        }, ["nome"]),
        "props": _lower_third,
    },
    "contador": {
        "composicao": "Contador",
        "descricao": "Numero grande que sobe de `de` ate `ate` com brilho na cor de destaque e legenda curta (ex.: 3000 + ' processos').",
        "tam": (0.7, 0.2), "y_padrao": 0.3,
        "args": _args({
            "de": {"type": "number"}, "ate": {"type": "number"},
            "prefixo": {"type": "string", "maxLength": 12}, "sufixo": {"type": "string", "maxLength": 24},
            "legenda": {"type": "string", "maxLength": 60},
            "decimais": {"type": "integer", "minimum": 0, "maximum": 2},
            "duracao_contagem": {"type": "number", "minimum": 0.3, "maximum": 10},
            "caixa": {"type": "boolean", "description": "caixa de vidro atras do numero"},
        }, ["ate"]),
        "props": _contador,
    },
    "checklist": {
        "composicao": "Checklist",
        "descricao": "Checklist em vidro: ate 8 itens que entram em cascata e acendem com check no instante `t` de cada um.",
        "tam": (0.8, 0.32), "y_padrao": 0.5,
        "args": _args({
            "titulo": {"type": "string", "maxLength": 30},
            "itens": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {
                "texto": {"type": "string", "maxLength": 40},
                "t": {"type": "number", "minimum": 0, "description": "segundos desde o inicio do motion; omita para distribuir"}},
                "required": ["texto"]}},
            "largura_frac": {"type": "number", "minimum": 0.2, "maximum": 1},
        }, ["itens"]),
        "props": _checklist,
    },
    "grafico": {
        "composicao": "Grafico",
        "descricao": ("Grafico animado em painel de vidro, no padrao dos videos de referencia: `formato` linha (a curva se desenha) "
                      "ou barras (crescem em cascata), ultimo ponto em destaque. Use SO valores que a pessoa disse na fala "
                      "(`vox analisar` traz em `valores`); nunca calcule nem invente. Cabe na faixa da tela dividida: "
                      "largura_frac x altura_frac do quadro (veja `altura_maxima_do_card` do `vox divisao`)."),
        "tam": (0.9, 0.3), "y_padrao": 0.2,
        "args": _args({
            "titulo": {"type": "string", "maxLength": 30},
            "formato": {"type": "string", "enum": ["linha", "barras"]},
            "pontos": {"type": "array", "minItems": 2, "maxItems": 8, "items": {"type": "object", "properties": {
                "rotulo": {"type": "string", "maxLength": 16}, "valor": {"type": "number"}}, "required": ["rotulo", "valor"]}},
            "prefixo": {"type": "string", "maxLength": 8}, "sufixo": {"type": "string", "maxLength": 12},
            "decimais": {"type": "integer", "minimum": 0, "maximum": 2},
            "largura_frac": {"type": "number", "minimum": 0.3, "maximum": 1},
            "altura_frac": {"type": "number", "minimum": 0.12, "maximum": 0.6},
        }, ["pontos"]),
        "props": _grafico,
    },
    "comparacao": {
        "composicao": "Comparacao",
        "descricao": ("Dois lados lado a lado com pilula VS (antes/depois, A contra B): o lado B em cor de destaque, ate 4 linhas curtas "
                      "por lado. Use so o que a pessoa disse. Cabe na faixa da tela dividida (largura_frac x altura_frac do quadro)."),
        "tam": (0.92, 0.3), "y_padrao": 0.2,
        "args": _args({
            "titulo": {"type": "string", "maxLength": 30},
            "a_titulo": {"type": "string", "maxLength": 22}, "b_titulo": {"type": "string", "maxLength": 22},
            "a_itens": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 38}},
            "b_itens": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 38}},
            "largura_frac": {"type": "number", "minimum": 0.3, "maximum": 1},
            "altura_frac": {"type": "number", "minimum": 0.12, "maximum": 0.6},
        }, ["a_titulo", "b_titulo"]),
        "props": _comparacao,
    },
    "linha_tempo": {
        "composicao": "LinhaTempo",
        "descricao": ("Linha do tempo horizontal para prazos e etapas: de 2 a 5 marcos (rotulo grande como '30 dias' e texto curto) "
                      "que aparecem em ordem, o ultimo aceso. Use so prazos e etapas que a pessoa disse. Cabe na faixa da tela dividida."),
        "tam": (0.92, 0.3), "y_padrao": 0.2,
        "args": _args({
            "titulo": {"type": "string", "maxLength": 30},
            "marcos": {"type": "array", "minItems": 2, "maxItems": 5, "items": {"type": "object", "properties": {
                "rotulo": {"type": "string", "maxLength": 16}, "texto": {"type": "string", "maxLength": 40}}, "required": ["rotulo"]}},
            "largura_frac": {"type": "number", "minimum": 0.3, "maximum": 1},
            "altura_frac": {"type": "number", "minimum": 0.12, "maximum": 0.6},
        }, ["marcos"]),
        "props": _linha_tempo,
    },
    "explicacao": {
        "composicao": "Explicacao",
        "descricao": ("Painel explicativo de VARIAS batidas, no padrao dos videos de referencia (cenario com luz, vinheta e grao; "
                      "os elementos entram nas palavras certas). Use `vox explicacao` (ele troca indices de palavra por segundos e "
                      "confere que tudo o que aparece escrito foi DITO). Modelos: titulo_painel, icones (marcas/ferramentas em "
                      "grade ou orbita), app_passos (janela de app generica com cursor que clica e campo que digita), numero "
                      "(odometro ou cronometro), campo_digitando (comentario ou chat). `lugar` faixa cobre a faixa da tela "
                      "dividida; `fundo` claro, escuro, noite ou cor."),
        "tam": (1.0, 0.4), "y_padrao": 0.2,
        "args": _args({
            "lugar": {"type": "string", "enum": ["faixa", "cartao"]},
            "fundo": {"type": "string", "enum": ["claro", "escuro", "noite", "cor"]},
            "largura_frac": {"type": "number", "minimum": 0.3, "maximum": 1},
            "altura_frac": {"type": "number", "minimum": 0.12, "maximum": 0.6,
                            "description": "a `altura` da divisao (0,35 a 0,50)"},
            "batidas": {"type": "array", "minItems": 1, "maxItems": 12, "items": {"type": "object", "properties": {
                "modelo": {"type": "string", "enum": ["titulo_painel", "icones", "app_passos", "numero", "campo_digitando"]},
                "t": {"type": "number", "minimum": 0, "description": "segundos desde o inicio do painel"}},
                "required": ["modelo"]}},
        }, ["batidas"]),
        "props": _explicacao,
    },
    "destaque": {
        "composicao": "Destaque",
        "descricao": ("Traco desenhado a mao na cor de destaque, que se desenha: forma pilula, sublinhado, circulo, seta ou risco. "
                      "x,y = centro da regiao; largura/altura em fracao do quadro (cobre uma palavra da legenda ou parte de um card)."),
        "tam": (0.3, 0.07), "y_padrao": 0.6,
        "args": _args({
            "forma": {"type": "string", "enum": ["pilula", "sublinhado", "circulo", "seta", "risco"]},
            "largura": {"type": "number", "minimum": 0.02, "maximum": 1, "description": "fracao do quadro"},
            "altura": {"type": "number", "minimum": 0.01, "maximum": 1, "description": "fracao do quadro"},
            "espessura": {"type": "number", "minimum": 0.3, "maximum": 3},
            "tremor": {"type": "number", "minimum": 0, "maximum": 3, "description": "0 = traco reto"},
        }, []),
        "props": _destaque,
    },
    "juridico": {
        "composicao": "Juridico",
        "descricao": ("Objeto juridico em 2,5D com volume, luz e sombra (substitui icone chapado): item balanca, martelo, "
                      "documento, codigo (livro) ou calendario (`texto` curto na face, ex.: 15/03)."),
        "tam": (0.35, 0.2), "y_padrao": 0.35,
        "args": _args({
            "item": {"type": "string", "enum": ["balanca", "martelo", "documento", "codigo", "calendario"]},
            "texto": {"type": "string", "maxLength": 8, "description": "calendario: a data; codigo: a sigla (CPC)"},
            "entrada": {"type": "string", "enum": ["pop", "queda"]},
        }, ["item"]),
        "props": _juridico,
    },
    "transicao": {
        "composicao": "Transicao",
        "descricao": ("Sobreposicao curta (0,4 a 0,7 s) para esconder um corte: tipo wipe (barra na cor de destaque), flash "
                      "(clarao branco), zoom_blur (vinheta que fecha e abre) ou slide (painel). Cobre o quadro inteiro."),
        "tam": (1.0, 1.0), "y_padrao": 0.5,
        "args": _args({
            "efeito": {"type": "string", "enum": ["wipe", "flash", "zoom_blur", "slide"],
                       "description": "qual transicao (padrao: a do modelo, senao wipe)"},
            "direcao": {"type": "string", "enum": ["direita", "esquerda", "baixo", "cima"]},
            "cor_fundo": {"type": "string", "description": "hex RRGGBB (slide e zoom_blur)"},
        }, []),
        "props": _transicao,
    },
}

# tipos antigos que projetos gravados ainda podem ter (nao aparecem na ferramenta)
COMPATIBILIDADE = {"card": "Card"}
# composicoes do VOX que nao sao motion da biblioteca (nao aparecem na
# ferramenta nem no catalogo): a camada das legendas premium
# (backend/legenda_premium.py), renderizada pelo mesmo remotion.renderizar
INTERNAS = {"legendas_premium": "LegendasPremium", "legenda_pacote": "LegendaPacote"}


def composicao(tipo: str) -> str:
    if tipo in TIPOS:
        return TIPOS[tipo]["composicao"]
    if tipo in COMPATIBILIDADE:
        return COMPATIBILIDADE[tipo]
    if tipo in INTERNAS:
        return INTERNAS[tipo]
    raise ValueError("tipo de motion '%s' nao existe; use %s" % (tipo, ", ".join(TIPOS)))


def tam(tipo: str) -> tuple[float, float]:
    """(largura, altura) em fracao do quadro, para o layout e o preview."""
    if tipo in TIPOS:
        return tuple(TIPOS[tipo]["tam"])
    if tipo == "card":
        return (0.86, 0.22)
    raise ValueError("tipo de motion '%s' nao existe; use %s" % (tipo, ", ".join(TIPOS)))


def validar(tipo: str, args: dict, p: dict) -> dict:
    """Props completas e validadas para `remotion.renderizar`. Levanta
    ValueError em portugues quando algo nao serve."""
    if tipo not in TIPOS:
        raise ValueError("tipo de motion '%s' nao existe; use %s" % (tipo, ", ".join(TIPOS)))
    if not isinstance(args, dict):
        raise ValueError("%s: os argumentos precisam ser um objeto" % tipo)
    return TIPOS[tipo]["props"](args, p or {})


def para_api() -> list[dict]:
    """Para `/api/motion/tipos` e a tela: nome, descricao, tamanho e y padrao."""
    return [{"tipo": t, "composicao": d["composicao"], "descricao": d["descricao"],
             "tam": list(d["tam"]), "y_padrao": d["y_padrao"],
             "args": d["args"]} for t, d in TIPOS.items()]


def ferramentas() -> list[dict]:
    """Uma ferramenta de chat por tipo nao e necessario: `adicionar_motion`
    recebe `tipo` + os args do tipo. Isto devolve o schema combinado."""
    return [{"tipo": t, "descricao": d["descricao"], "args": d["args"]} for t, d in TIPOS.items()]
