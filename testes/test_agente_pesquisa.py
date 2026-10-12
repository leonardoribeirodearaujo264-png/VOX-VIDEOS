"""Pesquisa com cards, print da manchete e o quadro depois da mudanca visual.

    python -m pytest testes/test_agente_pesquisa.py -q

Parte 2 (12/10/2026). Travado aqui:
  * `mostrar_resultados` valida os itens (titulo + url http/https), numera,
    baixa a capa (og:image) com as travas de download e emite `resultados`;
    sem capa nao e erro;
  * `print_manchete` recusa endereco interno sem abrir o chrome, grava o PNG
    em midia/ com o manifesto (tipo print) e emite a acao com a imagem;
  * o quadro depois de uma mudanca visual escolhe o instante certo (meio da
    camada mexida) e emite `quadro` com a URL servida pela rota;
  * as rotas de miniatura/quadro so servem nomes simples dentro de agente/.
"""

from __future__ import annotations

import asyncio
import io
import json
import sys
import time
import urllib.parse
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "testes"))

import noticia  # noqa: E402
from agente import baixar, miniaturas, mcp_vox, pesquisa, print_pagina  # noqa: E402
from mcp.types import CallToolRequestParams  # noqa: E402


def _png(w=400, h=120):
    from PIL import Image
    im = Image.new("RGB", (w, h), (30, 40, 50))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def chamar(inst, nome, args):
    """Pelo servidor MCP de verdade, como em test_agente_mcp.py."""
    h = inst._request_handlers["tools/call"].handler
    r = asyncio.run(h(None, CallToolRequestParams(name=nome, arguments=args)))
    return r.content[0].text, bool(r.is_error)


@pytest.fixture
def servidor(tmp_path):
    from test_agente_mcp import fazer_ctx
    (tmp_path / "midia").mkdir()
    ctx = fazer_ctx(tmp_path)
    ctx["pid"] = "p1"
    eventos = []
    cfg, nomes = mcp_vox.montar(ctx, tmp_path, eventos.append, "ffmpeg-inexistente")
    return cfg["instance"], nomes, ctx, eventos


# ================================================================ pesquisa ==
def test_imagem_de_capa():
    html = '<html><head><meta property="og:image" content="/img/capa.jpg"></head></html>'
    assert pesquisa.imagem_de_capa(html, "https://x.com/noticia/1") == "https://x.com/img/capa.jpg"
    html2 = '<meta content="https://cdn/x.png" name="twitter:image">'
    assert pesquisa.imagem_de_capa(html2, "https://x.com/") == "https://cdn/x.png"
    assert pesquisa.imagem_de_capa("<html></html>", "https://x.com/") is None


def test_validar_itens_numera_e_recusa_lixo():
    itens = pesquisa.validar_itens([
        {"titulo": "A", "url": "https://g1.globo.com/a", "veiculo": "G1", "data": "2026-10-07"},
        {"titulo": "", "url": "https://x"}, {"titulo": "B", "url": "ftp://x/b"}, "nada",
        {"titulo": "C", "url": "https://folha.uol.com.br/c"}])
    assert [i["n"] for i in itens] == [1, 2]
    assert itens[1]["veiculo"] == "folha.uol.com.br"
    with pytest.raises(ValueError):
        pesquisa.validar_itens([{"titulo": "x", "url": "javascript:alert(1)"}])


def test_mostrar_resultados_emite_cards_com_miniatura(servidor, tmp_path, monkeypatch):
    inst, nomes, ctx, eventos = servidor
    assert "mcp__vox__mostrar_resultados" in nomes
    monkeypatch.setattr(noticia, "baixar_pagina",
                        lambda url: (200, '<meta property="og:image" content="https://cdn.x/capa.png">'))
    monkeypatch.setattr(baixar, "conferir_url", lambda url: None)
    monkeypatch.setattr(baixar, "_baixar_bytes", lambda url: (_png(), url))
    texto, erro = chamar(inst, "mostrar_resultados", {"consulta": "saidinha outubro 2026", "itens": [
        {"titulo": "Saidinha libera 3 mil presos", "url": "https://ndmais.com.br/a", "veiculo": "ND+",
         "data": "2026-10-07"},
        {"titulo": "STF decide", "url": "https://g1.globo.com/b", "veiculo": "G1"}]})
    assert not erro, texto
    assert texto.startswith("2 resultado(s)") and "1. Saidinha" in texto and "2. STF" in texto
    ev = [e for e in eventos if e["tipo"] == "resultados"][-1]
    assert ev["consulta"] == "saidinha outubro 2026" and len(ev["itens"]) == 2
    assert ev["itens"][0]["miniatura_url"].startswith("/api/projetos/p1/agente/miniatura/m_")
    assert (tmp_path / "agente" / "miniaturas" / ev["itens"][0]["miniatura"]).exists()


def test_capa_que_falha_nao_derruba_a_lista(servidor, monkeypatch):
    inst, _, _, eventos = servidor

    def quebra(url):
        raise OSError("rede fora")
    monkeypatch.setattr(noticia, "baixar_pagina", quebra)
    texto, erro = chamar(inst, "mostrar_resultados", {"consulta": "x", "itens": [
        {"titulo": "A", "url": "https://a.com/1"}]})
    assert not erro
    ev = [e for e in eventos if e["tipo"] == "resultados"][-1]
    assert ev["itens"][0]["miniatura"] is None and ev["itens"][0]["miniatura_url"] is None


def test_mostrar_resultados_sem_item_valido_e_erro(servidor):
    inst, _, _, _ = servidor
    texto, erro = chamar(inst, "mostrar_resultados",
                         {"consulta": "x", "itens": [{"titulo": "A", "url": "nao-e-url"}]})
    assert erro and "nenhum resultado valido" in texto


# =================================================================== print ==
def test_print_manchete_recusa_endereco_interno_sem_abrir_o_chrome(servidor, monkeypatch):
    inst, nomes, _, eventos = servidor
    assert "mcp__vox__print_manchete" in nomes
    chamou = []
    monkeypatch.setattr(print_pagina, "_executar_node", lambda *a, **k: chamou.append(1))
    texto, erro = chamar(inst, "print_manchete", {"url": "http://127.0.0.1:8000/x"})
    assert erro and "interna" in texto and not chamou
    assert eventos[-1]["tipo"] == "aviso"


def _chrome_falso(monkeypatch, conteudo, stdout="{}"):
    import remotion
    monkeypatch.setattr(remotion, "_node", lambda: Path("node.exe"))
    monkeypatch.setattr(remotion, "_chrome", lambda: Path("chrome.exe"))
    monkeypatch.setattr(baixar, "conferir_url", lambda url: urllib.parse.urlparse(url))

    class R:
        returncode = 0
        stderr = ""

    R.stdout = stdout

    def falso_node(cmd, timeout):
        Path(cmd[4]).write_bytes(conteudo)
        return R()
    monkeypatch.setattr(print_pagina, "_executar_node", falso_node)


def test_print_manchete_grava_png_e_manifesto(servidor, tmp_path, monkeypatch):
    inst, _, _, eventos = servidor
    _chrome_falso(monkeypatch, _png(), json.dumps({"titulo": "Saidinha libera presos", "largura": 400, "altura": 120}))
    texto, erro = chamar(inst, "print_manchete", {"url": "https://ndmais.com.br/a"})
    assert not erro, texto
    d = json.loads(texto)
    assert d["arquivo"].startswith("print_") and d["titulo"] == "Saidinha libera presos"
    assert (tmp_path / "midia" / d["arquivo"]).exists()
    man = json.loads((tmp_path / "midia" / "assets.json").read_text(encoding="utf-8"))
    assert man[-1]["tipo"] == "print" and man[-1]["dominio"] == "ndmais.com.br"
    acao = [e for e in eventos if e["tipo"] == "acao"][-1]
    assert acao["ferramenta"] == "print_manchete" and acao["imagem"].endswith(d["arquivo"])


def test_print_que_nao_e_imagem_e_recusado(tmp_path, monkeypatch):
    _chrome_falso(monkeypatch, b"isto nao e png")
    (tmp_path / "midia").mkdir()
    with pytest.raises(print_pagina.PrintRecusado):
        print_pagina.capturar(tmp_path, "https://a.com/x")
    assert not list((tmp_path / "midia").glob("print_*"))


def test_cenario_recusa_o_print_tambem(tmp_path):
    import cenarios
    (tmp_path / "midia").mkdir()
    (tmp_path / "midia" / "print_ab.png").write_bytes(_png())
    (tmp_path / "midia" / "assets.json").write_text(json.dumps([{"arquivo": "print_ab.png", "tipo": "print"}]))
    assert cenarios.nao_serve_de_cenario(tmp_path, "print_ab.png") is not None


# ================================================================== quadro ==
def test_instante_do_quadro():
    p = {"video": {"duracao": 30}}
    patch = {"motion": [{"id": "m1", "t0": 2, "t1": 6}, {"id": "m2", "t0": 10, "t1": 14}]}
    assert miniaturas.instante("adicionar_motion", {}, patch, p, 0) == 12
    assert miniaturas.instante("ajustar_camada", {"id": "m1"}, patch, p, 0) == 4
    assert miniaturas.instante("conferir", {"t": 7.5}, {}, p, 0) == 7.5
    assert miniaturas.instante("trocar_cenario", {}, {"fundo": {}}, p, 9) == 9
    assert miniaturas.instante("trocar_cenario", {}, {}, p, 99) == 15


def test_quadro_emitido_depois_de_mudanca_visual(tmp_path, monkeypatch):
    png = tmp_path / "q.png"
    png.write_bytes(_png(1080, 1920))
    eventos = []
    ctx = {"quadro": lambda t: png, "pid": "p1", "projeto": lambda: {"video": {"duracao": 20}}}
    monkeypatch.setattr(miniaturas, "_esperar_motion", lambda ctx, t: None)
    miniaturas.gerar(ctx, tmp_path, "ajustar_camada", {"id": "x"},
                     {"motion": [{"id": "x", "t0": 1, "t1": 3}]}, 0.0, eventos.append)
    fim = time.time() + 5
    while time.time() < fim and not eventos:
        time.sleep(0.05)
    assert eventos and eventos[0]["tipo"] == "quadro" and eventos[0]["t"] == 2.0
    assert eventos[0]["url"].startswith("/api/projetos/p1/agente/quadro/q_")
    assert list((tmp_path / "agente" / "quadros").glob("q_*.jpg"))
    miniaturas.gerar(ctx, tmp_path, "ler_timeline", {}, {}, 0.0, eventos.append)
    time.sleep(0.2)
    assert len(eventos) == 1


def test_rotas_de_miniatura_e_quadro_so_nomes_simples(tmp_path, monkeypatch):
    import app as backend
    from starlette.testclient import TestClient
    pid = "20260101-000000-test"
    d = tmp_path / pid / "agente" / "quadros"
    d.mkdir(parents=True)
    (d / "q_1.jpg").write_bytes(_png())
    monkeypatch.setattr(backend, "PROJETOS", tmp_path)
    c = TestClient(backend.app, raise_server_exceptions=False)
    assert c.get("/api/projetos/%s/agente/quadro/q_1.jpg" % pid).status_code == 200
    assert c.get("/api/projetos/%s/agente/quadro/nao.jpg" % pid).status_code == 404
    assert c.get("/api/projetos/%s/agente/quadro/..%%5Cproject.json" % pid).status_code in (400, 404)


def test_imagem_arrastada_para_o_chat_entra_em_midia_sem_mexer_no_projeto(tmp_path, monkeypatch):
    import app as backend
    from starlette.testclient import TestClient
    pid = "20260101-000000-test"
    d = tmp_path / pid
    (d / "midia").mkdir(parents=True)
    p = {"id": pid, "video": {"arquivo": "v.mp4", "duracao": 5, "fps": 30}, "fundo": {"modo": "nenhum"}}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    monkeypatch.setattr(backend, "PROJETOS", tmp_path)
    c = TestClient(backend.app, raise_server_exceptions=False)
    r = c.post("/api/projetos/%s/midia?alvo=agente" % pid, files={"file": ("foto.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["arquivo"] == "foto.png" and (d / "midia" / "foto.png").exists()
    assert json.loads((d / "project.json").read_text(encoding="utf-8"))["fundo"]["modo"] == "nenhum"
    man = json.loads((d / "midia" / "assets.json").read_text(encoding="utf-8"))
    assert man[-1]["tipo"] == "enviada"
