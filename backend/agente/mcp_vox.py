"""O VOX como servidor MCP, em processo, para o agente.

Cada ferramenta do catalogo de `ferramentas.py` que roda no backend vira
uma ferramenta MCP com o MESMO nome e o MESMO esquema. O agente a chama
como `mcp__vox__<nome>`; nos executamos pelo mesmo `ferramentas.executar`
que o chat Rapido usa -- com a mesma pilha de desfazer por rodada, o mesmo
`gravar()`, as mesmas validacoes. E um unico caminho para editar.

Cada chamada, alem de responder ao modelo, EMITE um evento `acao` para a
tela (patch, areas, projeto, rotulo), pela fila que `sessao.py` escoa no
SSE. E assim que a timeline e o preview mudam na hora.

Ferramentas que so o agente tem:
  baixar_imagem        internet -> midia/ do projeto, com manifesto
  inserir_imagem       uma imagem de midia/ entra na tela num trecho
  cartao_manchete      PNG de manchete (titulo + fonte) e entra na tela
  listar_elementos_3d  o catalogo dos .webm com alfa
  inserir_elemento_3d  um 3D num trecho, com texto na face
  mostrar_resultados   resultados de pesquisa como cards numerados no chat
  print_manchete       print do bloco do titulo de uma pagina (chrome do Remotion)

Depois de cada ferramenta que muda o que aparece na tela, um quadro do
instante mexido e emitido para o chat (agente/miniaturas.py).
"""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, Callable

from claude_agent_sdk import create_sdk_mcp_server, tool

import ferramentas
import remotion
import chat as chat_rapido
from agente import baixar as _baixar, miniaturas as _miniaturas, pesquisa as _pesquisa
from agente import print_pagina as _print, tres_d

NOME_SERVIDOR = "vox"
EXCLUIDAS = {"gerar_tres_versoes", "escolher_versao", "exportar"}


def _texto(s: str, erro: bool = False) -> dict:
    d = {"content": [{"type": "text", "text": s}]}
    if erro:
        d["is_error"] = True
    return d


def _esquema(f: dict) -> dict:
    args = f.get("args") or {"type": "object", "properties": {}}
    return {"type": "object", "properties": args.get("properties", {}),
            **({"required": args["required"]} if args.get("required") else {})}


def montar(ctx: dict, pasta: Path, emitir: Callable[[dict], None], ffmpeg: str):
    """Devolve (config do servidor, lista de nomes mcp__vox__*)."""
    ferramentas_mcp = []

    def executar_e_emitir(nome: str, args: dict) -> dict:
        try:
            resumo, patch = ferramentas.executar(nome, args or {}, ctx)
        except ferramentas.ErroFerramenta as e:
            emitir({"tipo": "aviso", "texto": "%s: %s" % (chat_rapido.rotulo_de(nome, args), e)})
            return _texto("ERRO: %s" % e, erro=True)
        emitir({"tipo": "acao", "ferramenta": nome, "args": args or {},
                "resumo": resumo if nome in ferramentas.MUTAM else "",
                "rotulo": chat_rapido.rotulo_de(nome, args),
                "patch": patch or {}, "areas": chat_rapido.areas_do_patch(patch),
                "projeto": ctx["projeto"](), "tarefa": ctx.pop("tarefa_iniciada", None)})
        _miniaturas.gerar(ctx, pasta, nome, args or {}, patch or {}, ctx.get("tempo_cursor", 0.0), emitir)
        return _texto(resumo)

    def fazer(f: dict):
        nome = f["nome"]

        async def handler(args: dict[str, Any]) -> dict[str, Any]:
            emitir({"tipo": "etapa", "rotulo": chat_rapido.rotulo_de(nome, args),
                    "ferramenta": nome})
            return await asyncio.to_thread(executar_e_emitir, nome, args)

        handler.__name__ = "vox_" + nome
        return tool(nome, f["desc"], _esquema(f))(handler)

    for f in ferramentas.catalogo():
        if f.get("onde") != "backend" or f["nome"] in EXCLUIDAS:
            continue
        ferramentas_mcp.append(fazer(f))

    # ------------------------------------------------- so do agente ----
    @tool("baixar_imagem",
          "Baixa UMA imagem da internet para a pasta de midia deste projeto e a "
          "registra no manifesto (fonte, URL, licenca, data). So http/https, so "
          "imagem de verdade, ate 15 MB. Prefira imagens de licenca livre "
          "(Wikimedia Commons, Unsplash, Pexels, dominio publico) e diga a "
          "licenca em `licenca`. Devolve o nome do arquivo para usar em "
          "inserir_imagem.",
          {"type": "object", "properties": {
              "url": {"type": "string"},
              "nome": {"type": "string", "description": "nome curto, ex.: 'tribunal'"},
              "fonte": {"type": "string", "description": "site ou autor"},
              "licenca": {"type": "string", "description": "ex.: CC BY-SA 4.0, dominio publico, uso editorial"}},
           "required": ["url", "nome"]})
    async def baixar_imagem(args):
        emitir({"tipo": "etapa", "rotulo": "baixando imagem: %s" % args.get("nome", "")})
        try:
            e = await asyncio.to_thread(_baixar.baixar_para_projeto, pasta, args["url"],
                                        args.get("nome", ""), args.get("fonte", ""),
                                        args.get("licenca", ""))
        except _baixar.DownloadRecusado as ex:
            emitir({"tipo": "aviso", "texto": "download recusado: %s" % ex})
            return _texto("ERRO: %s" % ex, erro=True)
        emitir({"tipo": "acao", "ferramenta": "baixar_imagem", "args": args,
                "resumo": "imagem %s (%dx%d) baixada de %s" % (e["arquivo"], e["largura"],
                                                                e["altura"], e["fonte"]),
                "rotulo": "imagem baixada", "patch": {}, "areas": [], "projeto": None})
        return _texto(json.dumps({"arquivo": e["arquivo"], "largura": e["largura"],
                                  "altura": e["altura"], "fonte": e["fonte"],
                                  "licenca": e["licenca"]}, ensure_ascii=False))

    def _anotado(fn):
        """Mesma pilha de desfazer das ferramentas do catalogo: o estado de
        antes e o de depois entram marcados com a rodada, e `desfazer`
        volta tudo junto."""
        def envolto(*a, **k):
            ferramentas._anotar(ctx, ctx["projeto"](), inicio=True)
            r = fn(*a, **k)
            ferramentas._anotar(ctx, ctx["projeto"]())
            return r
        return envolto

    @_anotado
    def _inserir_cena_imagem(arquivo: str, t0: float, t1: float, escala: float,
                             pos_x: float, pos_y: float, rotulo: str, forcar: bool = False) -> dict:
        p = ctx["projeto"]()
        if not (pasta / "midia" / arquivo).exists():
            raise ferramentas.ErroFerramenta("o arquivo %s nao esta em midia/ do projeto" % arquivo)
        dur = float((p.get("video") or {}).get("duracao") or 0)
        if t1 <= t0:
            raise ferramentas.ErroFerramenta("t1 tem de ser maior que t0")
        if dur and t0 >= dur:
            raise ferramentas.ErroFerramenta("t0 (%.1fs) passa do fim do video (%.1fs)" % (t0, dur))
        # E um ELEMENTO (sobreposto a pessoa), nao uma cena: cena "cobrir" e
        # B-roll e tapa a tela inteira -- a primeira exportacao real saiu com a
        # manchete esticada sobre fundo preto. Como elemento, o PNG entra por
        # cima do video com `escala` da largura, e some com fade como os icones.
        # layout inteligente: a posicao pedida e preferencia; rosto e legenda
        # mandam. Altura estimada pelo arquivo (manchete 1000x360; outras
        # imagens pela propria proporcao).
        try:
            from PIL import Image
            with Image.open(pasta / "midia" / arquivo) as im:
                prop = im.height / max(1, im.width)
        except Exception:
            prop = 0.36
        larg_t, alt_t = {"16:9": (1920, 1080), "1:1": (1080, 1080)}.get(p.get("formato") or "9:16", (1080, 1920))
        w_f = max(0.05, min(1.0, escala)); h_f = w_f * prop * (larg_t / alt_t)
        arr = ferramentas.posicionar(ctx, p, t0, t1, w_f, h_f, preferido=(pos_x, pos_y), forcar=forcar)
        anim_pad = (p.get("animacao_padrao") or {}).get("imagem") or {}
        nova = {"id": "im" + uuid.uuid4().hex[:6], "tipo": "imagem", "arquivo": arquivo,
                "t0": round(t0, 3), "t1": round(min(t1, dur or t1), 3),
                "escala": round(w_f * arr["escala"], 4), "x": arr["x"], "y": arr["y"],
                "entrada": anim_pad.get("entrada") or {"tipo": "deslizar_cima", "dur": 0.45, "ease": "suave"},
                "saida": anim_pad.get("saida") or {"tipo": "deslizar_cima", "dur": 0.35, "ease": "suave"}, "opacidade": 1.0,
                **({"divisao": arr["divisao"]} if arr.get("divisao") else {})}
        patch = {"elementos": list(p.get("elementos") or []) + [nova]}
        if arr.get("patch_divisoes") is not None:
            patch["divisoes"] = arr["patch_divisoes"]
        ctx["aplicar"](patch)
        return {"patch": patch, "resumo": "%s %s de %.1fs a %.1fs em (%.2f, %.2f)%s" % (
            rotulo, arquivo, t0, t1, arr["x"], arr["y"], (" -- " + arr["nota"]) if arr["nota"] else "")}

    @tool("inserir_imagem",
          "Poe uma imagem de midia/ (baixada por baixar_imagem) na tela, por cima "
          "do video, entre t0 e t1 (segundos da transcricao). escala 1.0 = largura "
          "toda; pos_x/pos_y em fracao da tela (0.5 = centro).",
          {"type": "object", "properties": {
              "arquivo": {"type": "string"}, "t0": {"type": "number"}, "t1": {"type": "number"},
              "escala": {"type": "number"}, "pos_x": {"type": "number"}, "pos_y": {"type": "number"},
              "forcar_posicao": {"type": "boolean"}},
           "required": ["arquivo", "t0", "t1"]})
    async def inserir_imagem(args):
        emitir({"tipo": "etapa", "rotulo": "colocando imagem na tela"})
        try:
            r = await asyncio.to_thread(
                _inserir_cena_imagem, args["arquivo"], float(args["t0"]), float(args["t1"]),
                float(args.get("escala", 0.8)), float(args.get("pos_x", 0.5)),
                float(args.get("pos_y", 0.3)), "imagem", bool(args.get("forcar_posicao")))
        except ferramentas.ErroFerramenta as e:
            return _texto("ERRO: %s" % e, erro=True)
        emitir({"tipo": "acao", "ferramenta": "inserir_imagem", "args": args, "resumo": r["resumo"],
                "rotulo": "colocando imagem na tela", "patch": r["patch"], "areas": ["elementos"],
                "projeto": ctx["projeto"]()})
        _miniaturas.gerar(ctx, pasta, "inserir_imagem", args, r["patch"], ctx.get("tempo_cursor", 0.0), emitir)
        return _texto(r["resumo"])

    @tool("cartao_manchete",
          "Gera um cartao de MANCHETE de uma noticia REAL (titulo grande, veiculo "
          "e data visiveis, dominio da fonte) e o poe na tela entre t0 e t1. A URL "
          "e aberta e o titulo e procurado na pagina ANTES de entrar: manchete "
          "que a pagina nao contem e recusada -- nunca invente; se nao achar "
          "noticia confiavel, avise a pessoa em vez de inserir. Fica registrado "
          "no manifesto do projeto (url, veiculo, data). titulo ate 90 caracteres; "
          "data AAAA-MM-DD.",
          {"type": "object", "properties": {
              "titulo": {"type": "string"}, "veiculo": {"type": "string", "description": "ex.: G1, Folha, CNN Brasil"},
              "data": {"type": "string", "description": "data da noticia, AAAA-MM-DD"},
              "url": {"type": "string", "description": "endereco da noticia (obrigatorio)"},
              "t0": {"type": "number"}, "t1": {"type": "number"},
              "pos_y": {"type": "number", "description": "preferencia de centro vertical (fracao). "
                        "O layout inteligente confere rosto/legenda e move se precisar."},
              "forcar_posicao": {"type": "boolean"},
              "variante": {"type": "string", "enum": ["manchete", "print", "urgente", "lateral", "tela_cheia"],
                           "description": "estilo do cartao premium (padrao: o do modelo aplicado ou manchete)"},
              "imagem": {"type": "string", "description": "variante print: arquivo de midia/ (baixar_imagem) com o print da noticia"},
              "profundidade": {"type": "string", "enum": ["frente", "atras", "fundo"]},
              "fonte": {"type": "string", "description": "(antigo) o mesmo que veiculo"}},
           "required": ["titulo", "url", "t0", "t1"]})
    async def cartao_manchete(args):
        import noticia
        emitir({"tipo": "etapa", "rotulo": "conferindo a noticia na fonte"})
        veiculo = str(args.get("veiculo") or args.get("fonte") or "").strip()
        if not veiculo:
            return _texto("ERRO: informe o veiculo da noticia (G1, Folha, CNN Brasil...)", erro=True)
        try:
            data = noticia.validar_data(args.get("data"))
            conf = await asyncio.to_thread(noticia.conferir, str(args.get("url") or ""), args["titulo"])
        except noticia.NoticiaNaoConfere as e:
            emitir({"tipo": "aviso", "texto": "manchete recusada: %s" % e})
            return _texto("ERRO: %s" % e, erro=True)
        emitir({"tipo": "etapa", "rotulo": "montando o cartao da manchete"})
        areas = ["elementos"]
        try:
            if remotion.disponivel():
                # Etapa 4: o cartao e o CardNoticia premium do Remotion (vidro,
                # titulo >= 48 px, variante do modelo); o PNG so entra sem Remotion
                r = await asyncio.to_thread(_cartao_premium, args, veiculo, data, conf)
                areas = ["motion"]
            else:
                tema = (ctx["projeto"]() or {}).get("tema") or {}
                nome = await asyncio.to_thread(noticia.desenhar_cartao, pasta, args["titulo"], veiculo, data,
                                               str(args.get("url") or ""), tema)
                r = await asyncio.to_thread(
                    _inserir_cena_imagem, nome, float(args["t0"]), float(args["t1"]), 0.92,
                    0.5, float(args.get("pos_y", 0.18)), "manchete", bool(args.get("forcar_posicao")))
            r["resumo"] += " (fonte conferida: %s, %d%% do titulo na pagina)" % (conf["dominio"], int(conf["fracao"] * 100))
        except (ferramentas.ErroFerramenta, ValueError) as e:
            return _texto("ERRO: %s" % e, erro=True)
        emitir({"tipo": "acao", "ferramenta": "cartao_manchete", "args": args, "resumo": r["resumo"],
                "rotulo": "manchete na tela", "patch": r["patch"], "areas": areas,
                "projeto": ctx["projeto"]()})
        _miniaturas.gerar(ctx, pasta, "cartao_manchete", args, r["patch"], ctx.get("tempo_cursor", 0.0), emitir)
        return _texto(r["resumo"])

    @_anotado
    def _cartao_premium(args: dict, veiculo: str, data: str, conf: dict) -> dict:
        import noticia
        p = ctx["projeto"]()
        dur = float((p.get("video") or {}).get("duracao") or 0)
        pedido = {"tipo": "card_noticia", "t0": float(args["t0"]), "t1": float(args["t1"]),
                  "titulo": str(args["titulo"]).strip(), "veiculo": veiculo, "data": data,
                  "dominio": conf.get("dominio") or "", "forcar_posicao": bool(args.get("forcar_posicao"))}
        if isinstance(args.get("pos_y"), (int, float)):
            pedido["x"], pedido["y"] = 0.5, float(args["pos_y"])
        for k in ("variante", "imagem", "profundidade"):
            if args.get(k):
                pedido[k] = args[k]
        resumo, patch = ferramentas._adicionar_motion(pedido, p, dur, ctx)
        noticia.registrar(pasta, {"tipo": "manchete", "titulo": pedido["titulo"], "veiculo": veiculo,
                                  "data": data, "url": str(args.get("url") or ""),
                                  "dominio": conf.get("dominio") or ""})
        return {"patch": patch, "resumo": "cartao da noticia (%s): %s" % (
            (patch.get("motion") or [{}])[-1].get("props", {}).get("variante", "manchete"), resumo)}

    @tool("listar_elementos_3d", "Os elementos 3D disponiveis (com face para texto).",
          {"type": "object", "properties": {}})
    async def listar_elementos_3d(args):
        return _texto(json.dumps(tres_d.catalogo(), ensure_ascii=False))

    @tool("inserir_elemento_3d",
          "Poe um elemento 3D (ver listar_elementos_3d) na tela entre t0 e t1, com "
          "um texto curto na face (ex.: a data '15/03'). Duracao minima ~2,8s. "
          "x/y em fracao da tela; escala em fracao da largura (0.42 padrao).",
          {"type": "object", "properties": {
              "id": {"type": "string", "description": "ex.: calendario-dourado"},
              "t0": {"type": "number"}, "t1": {"type": "number"},
              "texto": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"},
              "escala": {"type": "number"}, "forcar_posicao": {"type": "boolean"}},
           "required": ["id", "t0", "t1"]})
    async def inserir_elemento_3d(args):
        emitir({"tipo": "etapa", "rotulo": "inserindo %s 3D" % args.get("id", "elemento")})
        try:
            r = await asyncio.to_thread(_inserir_3d, args)
        except (ValueError, ferramentas.ErroFerramenta, RuntimeError) as e:
            return _texto("ERRO: %s" % e, erro=True)
        emitir({"tipo": "acao", "ferramenta": "inserir_elemento_3d", "args": args,
                "resumo": r["resumo"], "rotulo": "elemento 3D na tela", "patch": r["patch"],
                "areas": ["elementos"], "projeto": ctx["projeto"]()})
        _miniaturas.gerar(ctx, pasta, "inserir_elemento_3d", args, r["patch"], ctx.get("tempo_cursor", 0.0), emitir)
        return _texto(r["resumo"])

    @tool("mostrar_resultados",
          "Mostra na tela, como cards numerados (miniatura, titulo, veiculo, data, link), os "
          "resultados de uma pesquisa que voce fez com WebSearch/WebFetch, para a pessoa "
          "escolher ('usa a segunda') ou voce escolher por ela. Chame SEMPRE que pesquisar "
          "noticias, imagens ou informacoes a pedido da pessoa, antes de inserir qualquer "
          "coisa: ate 8 itens, cada um com titulo e url reais (nunca invente). A resposta "
          "repete a lista numerada para voce lembrar os numeros.",
          {"type": "object", "properties": {
              "consulta": {"type": "string", "description": "o que foi pesquisado"},
              "itens": {"type": "array", "items": {"type": "object", "properties": {
                  "titulo": {"type": "string"}, "url": {"type": "string"},
                  "veiculo": {"type": "string"}, "data": {"type": "string", "description": "AAAA-MM-DD se souber"},
                  "resumo": {"type": "string", "description": "uma linha"}},
                  "required": ["titulo", "url"]}}},
           "required": ["consulta", "itens"]})
    async def mostrar_resultados(args):
        emitir({"tipo": "etapa", "rotulo": "montando os resultados da pesquisa"})
        try:
            r = await asyncio.to_thread(_pesquisa.montar, pasta, str(args.get("consulta") or ""),
                                        args.get("itens") or [])
        except ValueError as e:
            return _texto("ERRO: %s" % e, erro=True)
        pid = ctx.get("pid") or ""
        for it in r["itens"]:
            it["miniatura_url"] = ("/api/projetos/%s/agente/miniatura/%s" % (pid, it["miniatura"])
                                   if it.get("miniatura") and pid else None)
        emitir({"tipo": "resultados", "consulta": r["consulta"], "itens": r["itens"]})
        return _texto(_pesquisa.texto_para_o_modelo(r))

    @tool("print_manchete",
          "Tira um PRINT do bloco do titulo (manchete + subtitulo) de uma pagina de noticia, "
          "com o navegador embutido, e grava em midia/ do projeto com a fonte no manifesto. "
          "Devolve o nome do arquivo e o titulo lido na pagina. Para por o print na tela "
          "com moldura, use em seguida cartao_manchete (ou adicionar_motion card_noticia) "
          "com variante 'print' e `imagem` = o arquivo devolvido. So http/https, nunca "
          "endereco interno; pagina sem titulo (h1) e recusada.",
          {"type": "object", "properties": {
              "url": {"type": "string"},
              "largura": {"type": "integer", "description": "largura da janela, 800-1600 (padrao 1200)"}},
           "required": ["url"]})
    async def print_manchete(args):
        emitir({"tipo": "etapa", "rotulo": "tirando o print da manchete"})
        try:
            e = await asyncio.to_thread(_print.capturar, pasta, str(args.get("url") or ""),
                                        int(args.get("largura") or 1200))
        except (_print.PrintRecusado, _baixar.DownloadRecusado) as ex:
            emitir({"tipo": "aviso", "texto": "print recusado: %s" % ex})
            return _texto("ERRO: %s" % ex, erro=True)
        emitir({"tipo": "acao", "ferramenta": "print_manchete", "args": args,
                "resumo": "print de %s (%dx%d): %s" % (e["dominio"], e["largura"], e["altura"], e["arquivo"]),
                "rotulo": "print da manchete", "patch": {}, "areas": [], "projeto": None,
                "imagem": "/api/projetos/%s/arquivo/midia/%s" % (ctx.get("pid") or "", e["arquivo"])})
        return _texto(json.dumps({"arquivo": e["arquivo"], "titulo": e["titulo"], "dominio": e["dominio"],
                                  "largura": e["largura"], "altura": e["altura"]}, ensure_ascii=False))

    @_anotado
    def _inserir_3d(args: dict) -> dict:
        p = ctx["projeto"]()
        dur = float((p.get("video") or {}).get("duracao") or 0)
        el = tres_d.normalizar({**args, "texto": tres_d.validar_texto(args.get("texto", ""))}, dur)
        larg_t, alt_t = {"16:9": (1920, 1080), "1:1": (1080, 1080)}.get(p.get("formato") or "9:16", (1080, 1920))
        pref = (float(args["x"]), float(args["y"])) if all(isinstance(args.get(k), (int, float)) for k in ("x", "y")) else None
        arr = ferramentas.posicionar(ctx, p, el["t0"], el["t1"], el["escala"], el["escala"] * larg_t / alt_t,
                                     preferido=pref, forcar=bool(args.get("forcar_posicao")))
        el.update(x=arr["x"], y=arr["y"], escala=round(el["escala"] * arr["escala"], 4))
        if arr.get("divisao"):
            el["divisao"] = arr["divisao"]
        el["_nota"] = arr["nota"]
        el["id"] = "e3d" + uuid.uuid4().hex[:6]
        d = tres_d.ler(el["elemento"])
        poster = tres_d.poster(d, el["texto"], pasta / "midia" / ("3d_%s.png" % el["id"]), ffmpeg)
        el["poster"] = poster.name
        patch = {"elementos3d": list(p.get("elementos3d") or []) + [el]}
        if arr.get("patch_divisoes") is not None:
            patch["divisoes"] = arr["patch_divisoes"]
        ctx["aplicar"](patch)
        nota = el.pop("_nota", "")
        return {"patch": patch, "resumo": "%s de %.1fs a %.1fs%s em (%.2f, %.2f)%s" % (
            el["elemento"], el["t0"], el["t1"], (" com o texto '%s'" % el["texto"]) if el["texto"] else "",
            el["x"], el["y"], (" -- " + nota) if nota else "")}

    ferramentas_mcp += [baixar_imagem, inserir_imagem, cartao_manchete,
                        listar_elementos_3d, inserir_elemento_3d, mostrar_resultados, print_manchete]
    servidor = create_sdk_mcp_server(name=NOME_SERVIDOR, version="1.0.0", tools=ferramentas_mcp)
    nomes = ["mcp__%s__%s" % (NOME_SERVIDOR, getattr(t, "name", None) or t.__name__)
             for t in ferramentas_mcp]
    return servidor, nomes


def _desenhar_manchete(pasta: Path, titulo: str, fonte: str, url: str) -> str:
    """PNG 1000x360 com fundo escuro translucido, titulo e a fonte."""
    from PIL import Image, ImageDraw, ImageFont
    titulo = (titulo or "").strip()
    if not titulo or len(titulo) > 90:
        raise ValueError("titulo da manchete: de 1 a 90 caracteres")
    fonte = (fonte or "").strip()[:40] or "fonte nao informada"
    import caminhos
    f_t = ImageFont.truetype(str(caminhos.FONTES / "Montserrat-ExtraBold.ttf"), 52)
    f_f = ImageFont.truetype(str(caminhos.FONTES / "Inter.ttf"), 30)
    W, H = 1000, 360
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, W, H), radius=28, fill=(12, 12, 16, 222))
    d.rectangle((0, 0, 14, H), fill=(255, 214, 10, 255))
    # quebra do titulo em ate 3 linhas
    palavras, linhas, atual = titulo.split(), [], ""
    for w in palavras:
        teste = (atual + " " + w).strip()
        if d.textlength(teste, font=f_t) > W - 80 and atual:
            linhas.append(atual); atual = w
        else:
            atual = teste
    if atual:
        linhas.append(atual)
    linhas = linhas[:3]
    y = 34
    for l in linhas:
        d.text((44, y), l, font=f_t, fill=(255, 255, 255, 255)); y += 64
    d.text((44, H - 60), "Fonte: " + fonte, font=f_f, fill=(255, 214, 10, 255))
    (pasta / "midia").mkdir(parents=True, exist_ok=True)
    nome = "manchete_%s.png" % uuid.uuid4().hex[:6]
    im.save(pasta / "midia" / nome)
    manifesto = pasta / "midia" / "assets.json"
    try:
        lista = json.loads(manifesto.read_text(encoding="utf-8")) if manifesto.exists() else []
    except ValueError:
        lista = []
    lista.append({"arquivo": nome, "tipo": "manchete", "titulo": titulo, "fonte": fonte,
                  "url": url, "gerado_em": __import__("datetime").datetime.now().isoformat(timespec="seconds")})
    manifesto.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    return nome
