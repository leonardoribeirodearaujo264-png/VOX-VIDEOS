"""As ferramentas do VOX servidas ao agente por MCP: mesmo efeito, evento na tela.

    python -m pytest testes/test_agente_mcp.py -q

O que fica travado:
  * TODA ferramenta de backend do catalogo vira `mcp__vox__<nome>` (menos
    exportar/versoes, que sao tarefas da tela), com o mesmo esquema;
  * chamar uma delas pelo servidor MCP de verdade (nao pelo handler solto)
    muda o projeto E emite o evento `acao` com patch, areas e rotulo;
  * erro de ferramenta volta ao modelo como `is_error`, e vira `aviso` na tela;
  * `baixar_imagem` recusa IP interno sem tocar o disco;
  * `cartao_manchete` gera o PNG com a fonte, entra em `cenas` e no manifesto;
  * `inserir_elemento_3d` valida o id, o texto e entra em `elementos3d`;
  * as ferramentas proprias entram na pilha de desfazer da rodada.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import ferramentas  # noqa: E402
from agente import mcp_vox, tres_d  # noqa: E402
from mcp.types import CallToolRequestParams  # noqa: E402

DUR = 23.0


def projeto_base() -> dict:
    return {"id": "teste", "formato": "9:16",
            "video": {"arquivo": "t.mp4", "duracao": DUR, "fps": 30, "largura": 1080, "altura": 1920},
            "legenda": {"estilo": None, "ajustes": {}, "ativa": True},
            "auto": {"remover_silencios": True, "normalizar": True},
            "cortes": [], "elementos": [], "cenas": [], "marca": {"ativa": False},
            "fundo": {"modo": "nenhum"}}


def fazer_ctx(pasta: Path):
    estado = {"p": projeto_base()}

    def aplicar(patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(estado["p"].get(k), dict):
                estado["p"][k].update(v)
            else:
                estado["p"][k] = v
        (pasta / "project.json").write_text(json.dumps(estado["p"]), encoding="utf-8")
        return estado["p"]

    return {"projeto": lambda: estado["p"], "palavras": lambda: estado.get("palavras", []),
            "aplicar": aplicar, "pasta": pasta, "rodada": "r1", "tarefa": lambda n, a: "ok",
            "recarregar": lambda: estado["p"], "_estado": estado}


@pytest.fixture
def servidor(tmp_path):
    (tmp_path / "midia").mkdir()
    ctx = fazer_ctx(tmp_path)
    eventos = []
    cfg, nomes = mcp_vox.montar(ctx, tmp_path, eventos.append, "ffmpeg-inexistente")
    return cfg["instance"], nomes, ctx, eventos


def chamar(inst, nome, args):
    """Pelo servidor MCP de verdade (o handler de tools/call), nao pelo
    handler solto: e o mesmo caminho que o agente percorre."""
    h = inst._request_handlers["tools/call"].handler
    r = asyncio.run(h(None, CallToolRequestParams(name=nome, arguments=args)))
    return r.content[0].text, bool(r.is_error)


# ============================================================ catalogo ======
def test_todas_as_ferramentas_de_backend_estao_no_servidor(servidor):
    _, nomes, _, _ = servidor
    esperadas = {f["nome"] for f in ferramentas.catalogo()
                 if f["onde"] == "backend"} - mcp_vox.EXCLUIDAS
    curtos = {n.split("__", 2)[2] for n in nomes}
    assert esperadas <= curtos
    assert all(n.startswith("mcp__vox__") for n in nomes)
    # as do navegador NAO: o agente nao tem navegador
    assert "manter_trechos" not in curtos and "dividir_em" not in curtos
    # as proprias do agente
    assert {"baixar_imagem", "inserir_imagem", "cartao_manchete",
            "listar_elementos_3d", "inserir_elemento_3d"} <= curtos


# ============================================================== efeito ======
def test_ferramenta_do_catalogo_muda_o_projeto_e_emite_acao(servidor):
    inst, _, ctx, eventos = servidor
    texto, erro = chamar(inst, "configurar_audio", {"normalizar": False})
    assert not erro and "normalizar nao" in texto
    assert ctx["projeto"]()["auto"]["normalizar"] is False
    tipos = [e["tipo"] for e in eventos]
    assert tipos == ["etapa", "acao"]
    acao = eventos[1]
    assert acao["ferramenta"] == "configurar_audio"
    assert acao["patch"] == {"auto": {"normalizar": False}}
    assert acao["areas"] == ["audio"]
    assert acao["rotulo"] == "ajustando o áudio"
    assert acao["projeto"]["auto"]["normalizar"] is False


def test_erro_de_ferramenta_volta_ao_modelo_e_vira_aviso(servidor):
    inst, _, ctx, eventos = servidor
    texto, erro = chamar(inst, "configurar_audio", {})
    assert erro and texto.startswith("ERRO:")
    assert [e["tipo"] for e in eventos] == ["etapa", "aviso"]
    assert ctx["projeto"]()["auto"]["normalizar"] is True       # nada mudou


def test_ler_timeline_nao_emite_acao_como_mutacao(servidor):
    inst, _, _, eventos = servidor
    texto, erro = chamar(inst, "ler_timeline", {})
    assert not erro and json.loads(texto)["duracao"] == DUR
    acao = [e for e in eventos if e["tipo"] == "acao"][0]
    assert acao["resumo"] == ""        # leitura: sem resumo na conversa
    assert acao["patch"] == {}


# ============================================================ download ======
def test_baixar_imagem_recusa_ip_interno_sem_tocar_o_disco(servidor, tmp_path):
    inst, _, _, eventos = servidor
    texto, erro = chamar(inst, "baixar_imagem", {"url": "http://127.0.0.1/x.png", "nome": "x"})
    assert erro and "interna" in texto or "local" in texto
    assert not list((tmp_path / "midia").iterdir())
    assert eventos[-1]["tipo"] == "aviso"


def test_inserir_imagem_exige_arquivo_em_midia(servidor):
    inst, _, _, _ = servidor
    texto, erro = chamar(inst, "inserir_imagem", {"arquivo": "nao-existe.png", "t0": 1, "t1": 3})
    assert erro and "midia" in texto


# ============================================================ manchete ======
def test_cartao_manchete_gera_png_com_fonte_e_entra_em_cenas(servidor, tmp_path, monkeypatch):
    from PIL import Image
    import noticia
    inst, _, ctx, eventos = servidor
    # a pagina da noticia e aberta e o titulo procurado nela (dublê da rede)
    monkeypatch.setattr(noticia, "baixar_pagina", lambda url: (200, "<html><title>g1</title><body>"
                        "STF decide sobre saidinha temporária de presos nesta quarta</body></html>"))
    texto, erro = chamar(inst, "cartao_manchete", {
        "titulo": "STF decide sobre saidinha temporaria de presos",
        "fonte": "g1", "url": "https://g1.globo.com/x", "data": "2026-10-07", "t0": 2.0, "t1": 6.0})
    assert not erro, texto
    assert "fonte conferida: g1.globo.com" in texto
    import remotion
    if remotion.disponivel():
        # Etapa 4: com o Remotion instalado na base, o cartao e o CardNoticia
        # premium (motion), nao o PNG. O PNG so entra sem Remotion.
        ms = ctx["projeto"]()["motion"]
        assert len(ms) == 1 and ms[0]["tipo"] == "card_noticia"
        assert (ms[0]["t0"], ms[0]["t1"]) == (2.0, 6.0)
        acao = [e for e in eventos if e["tipo"] == "acao"][-1]
        assert acao["areas"] == ["motion"]
        return
    els = ctx["projeto"]()["elementos"]
    assert len(els) == 1 and els[0]["tipo"] == "imagem" and not els[0].get("icone")
    assert (els[0]["t0"], els[0]["t1"]) == (2.0, 6.0)
    # 0.88: abaixo da legenda. Com 0.78 o cartao saiu por baixo do texto da
    # legenda na primeira exportacao real.
    # posicao e tamanho vem do layout inteligente (rosto suposto no meio,
    # sem trilha neste teste): fora do rosto e das areas seguras
    assert 0.04 <= els[0]["x"] <= 0.96 and 0.10 <= els[0]["y"] <= 0.80
    assert 0.5 <= els[0]["escala"] <= 0.92 and "em (" in texto
    assert ctx["projeto"]()["cenas"] == []         # NAO e B-roll: nao tapa a pessoa
    png = tmp_path / "midia" / els[0]["arquivo"]
    assert png.exists()
    im = Image.open(png)
    assert im.size == (1000, 360) and im.mode == "RGBA"
    man = json.loads((tmp_path / "midia" / "assets.json").read_text(encoding="utf-8"))
    assert man[-1]["tipo"] == "manchete" and man[-1]["veiculo"] == "g1" and man[-1]["data"] == "07/10/2026"
    assert man[-1]["url"] == "https://g1.globo.com/x" and man[-1]["conferida_em"]
    acao = [e for e in eventos if e["tipo"] == "acao"][-1]
    assert acao["areas"] == ["elementos"] and "elementos" in acao["patch"]


def test_cartao_manchete_recusa_manchete_que_a_pagina_nao_tem(servidor, tmp_path, monkeypatch):
    import noticia
    inst, _, ctx, eventos = servidor
    monkeypatch.setattr(noticia, "baixar_pagina", lambda url: (200, "<html><body>outra coisa qualquer</body></html>"))
    texto, erro = chamar(inst, "cartao_manchete", {
        "titulo": "Prefeitura anuncia novo viaduto na zona norte",
        "veiculo": "Folha", "url": "https://folha.uol.com.br/x", "t0": 2.0, "t1": 6.0})
    assert erro and "nao contem a manchete" in texto
    assert ctx["projeto"]().get("elementos", []) == []
    assert not list((tmp_path / "midia").glob("manchete_*.png"))
    assert eventos[-1]["tipo"] == "aviso" and "recusada" in eventos[-1]["texto"]
    # sem url: recusada antes de abrir a rede
    texto, erro = chamar(inst, "cartao_manchete", {"titulo": "x y z", "veiculo": "Folha", "t0": 2.0, "t1": 6.0})
    assert erro


def test_cartao_manchete_recusa_titulo_longo(servidor):
    inst, _, ctx, _ = servidor
    texto, erro = chamar(inst, "cartao_manchete", {"titulo": "x" * 91, "fonte": "g1", "t0": 0, "t1": 2})
    assert erro and ctx["projeto"]()["elementos"] == []


# ================================================================== 3D ======
def test_listar_elementos_3d_traz_o_calendario(servidor):
    inst, _, _, _ = servidor
    texto, erro = chamar(inst, "listar_elementos_3d", {})
    ids = {e["id"] for e in json.loads(texto)}
    assert "calendario-dourado" in ids


def test_inserir_elemento_3d_valida_e_entra_no_projeto(servidor, tmp_path, monkeypatch):
    inst, _, ctx, eventos = servidor
    # o poster chama o ffmpeg para extrair um quadro; aqui o ffmpeg nao
    # existe, entao o poster e falsificado. O render do 3D e testado em
    # test_agente_pacote (grafo).
    monkeypatch.setattr(tres_d, "poster", lambda d, texto, destino, ffmpeg: (
        destino.write_bytes(b"png"), destino)[1])
    texto, erro = chamar(inst, "inserir_elemento_3d",
                         {"id": "calendario-dourado", "t0": 5.0, "t1": 9.0, "texto": "15/03"})
    assert not erro, texto
    els = ctx["projeto"]()["elementos3d"]
    assert len(els) == 1
    e = els[0]
    assert e["elemento"] == "calendario-dourado" and e["texto"] == "15/03"
    assert (e["t0"], e["t1"]) == (5.0, 9.0)
    assert (tmp_path / "midia" / e["poster"]).exists()
    acao = [x for x in eventos if x["tipo"] == "acao"][-1]
    assert acao["areas"] == ["elementos"]

    # id que nao existe, texto longo, janela curta demais
    t, erro = chamar(inst, "inserir_elemento_3d", {"id": "foguete", "t0": 1, "t1": 4})
    assert erro and "nao existe" in t
    t, erro = chamar(inst, "inserir_elemento_3d",
                     {"id": "calendario-dourado", "t0": 1, "t1": 4, "texto": "quinze de marco de 2026"})
    assert erro and "12" in t
    t, erro = chamar(inst, "inserir_elemento_3d", {"id": "calendario-dourado", "t0": 1, "t1": 1.5})
    assert not erro                        # janela curta e ALARGADA ate o minimo
    assert ctx["projeto"]()["elementos3d"][-1]["t1"] - 1 >= 2.8


def test_ferramentas_proprias_entram_na_pilha_de_desfazer(servidor, tmp_path, monkeypatch):
    inst, _, ctx, _ = servidor
    monkeypatch.setattr(tres_d, "poster", lambda d, texto, destino, ffmpeg: (
        destino.write_bytes(b"png"), destino)[1])
    chamar(inst, "inserir_elemento_3d", {"id": "calendario-dourado", "t0": 5.0, "t1": 9.0})
    assert ctx["projeto"]()["elementos3d"]
    texto, erro = chamar(inst, "desfazer", {})
    assert not erro, texto
    assert not ctx["projeto"]().get("elementos3d")


# ======================================================= video longo ======
def test_transcricao_longa_exige_trecho_e_trecho_devolve_so_a_janela(servidor):
    inst, _, ctx, _ = servidor
    # 30 min de fala: 4 000 palavras, uma a cada 0,45 s
    ctx["_estado"]["palavras"] = [{"text": "p%d" % i, "start": i * 0.45, "end": i * 0.45 + 0.4}
                                  for i in range(4000)]
    ctx["_estado"]["p"]["video"]["duracao"] = 1800.0
    texto, erro = chamar(inst, "ler_transcricao", {})
    assert erro and "t0 e t1" in texto and "4000 palavras" in texto
    texto, erro = chamar(inst, "ler_transcricao", {"t0": 420, "t1": 840})
    assert not erro
    pal = json.loads(texto)
    assert 900 < len(pal) < 950                     # 7 min de fala, e so eles
    assert pal[0]["fim"] > 420 and pal[-1]["ini"] < 840
    assert pal[0]["i"] >= 932 and pal[-1]["i"] <= 1866
    texto, erro = chamar(inst, "ler_transcricao", {"t0": 10, "t1": 5})
    assert erro


def test_transcricao_curta_continua_inteira_sem_argumentos(servidor):
    inst, _, ctx, _ = servidor
    ctx["_estado"]["palavras"] = [{"text": "oi", "start": 0.0, "end": 0.4},
                                  {"text": "gente", "start": 0.5, "end": 0.9}]
    texto, erro = chamar(inst, "ler_transcricao", {})
    assert not erro and len(json.loads(texto)) == 2
