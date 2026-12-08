"""Pesquisa com cards e print da manchete, pelo kit `vox` do agente.

    python -m pytest testes/test_agente_pesquisa.py -q

Travado aqui (agente independente, 12/10/2026):
  * `vox resultados` valida os itens (titulo + url http/https), numera,
    baixa a capa (og:image) com as travas de download e escreve o evento
    `resultados` em eventos.jsonl; sem capa nao e erro;
  * `vox print` recusa endereco interno sem abrir o chrome, grava o PNG em
    assets/ com a fonte em fontes.json; o que nao e imagem nao fica;
  * a rota de arquivos do agente so serve versoes/previas/assets/agente,
    nunca scripts/ ou entrada/, e nunca fora da pasta de trabalho.
"""

from __future__ import annotations

import io
import json
import sys
import urllib.parse
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "testes"))

import noticia  # noqa: E402
from agente import baixar, pesquisa, print_pagina  # noqa: E402

sys.path.insert(0, str(RAIZ / "_agente" / "kit"))
import vox  # noqa: E402


def _png(w=400, h=120):
    from PIL import Image
    im = Image.new("RGB", (w, h), (30, 40, 50))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


@pytest.fixture
def trab(tmp_path, monkeypatch):
    t = tmp_path / "trabalho"
    for s in ("entrada", "assets", "scripts", "previas", "versoes"):
        (t / s).mkdir(parents=True)
    monkeypatch.setattr(vox, "TRABALHO", t)
    return t


def eventos(t):
    f = t / "eventos.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []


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


def test_resultados_viram_cards_com_miniatura(trab, monkeypatch, capsys):
    monkeypatch.setattr(noticia, "baixar_pagina",
                        lambda url: (200, '<meta property="og:image" content="https://cdn.x/capa.png">'))
    monkeypatch.setattr(baixar, "conferir_url", lambda url: None)
    monkeypatch.setattr(baixar, "_baixar_bytes", lambda url: (_png(), url))
    (trab / "scripts" / "r.json").write_text(json.dumps({"consulta": "saidinha outubro 2026", "itens": [
        {"titulo": "Saidinha libera 3 mil presos", "url": "https://ndmais.com.br/a", "veiculo": "ND+",
         "data": "2026-10-07"},
        {"titulo": "STF decide", "url": "https://g1.globo.com/b", "veiculo": "G1"}]}), encoding="utf-8")
    assert vox.main(["resultados", "scripts/r.json"]) == 0
    texto = capsys.readouterr().out
    assert texto.startswith("2 resultado(s)") and "1. Saidinha" in texto and "2. STF" in texto
    ev = [e for e in eventos(trab) if e["tipo"] == "resultados"][-1]
    assert ev["consulta"] == "saidinha outubro 2026" and len(ev["itens"]) == 2
    assert (trab / "agente" / "miniaturas" / ev["itens"][0]["miniatura"]).exists()


def test_capa_que_falha_nao_derruba_a_lista(trab, monkeypatch):
    def quebra(url):
        raise OSError("rede fora")
    monkeypatch.setattr(noticia, "baixar_pagina", quebra)
    (trab / "scripts" / "r.json").write_text(json.dumps([{"titulo": "A", "url": "https://a.com/1"}]),
                                             encoding="utf-8")
    assert vox.main(["resultados", "scripts/r.json"]) == 0
    ev = [e for e in eventos(trab) if e["tipo"] == "resultados"][-1]
    assert ev["itens"][0]["miniatura"] is None


def test_resultados_sem_item_valido_e_erro(trab, capsys):
    (trab / "scripts" / "r.json").write_text(json.dumps([{"titulo": "A", "url": "nao-e-url"}]), encoding="utf-8")
    assert vox.main(["resultados", "scripts/r.json"]) == 2
    assert "nenhum resultado valido" in capsys.readouterr().err


# =================================================================== print ==
def test_print_recusa_endereco_interno_sem_abrir_o_chrome(trab, monkeypatch, capsys):
    chamou = []
    monkeypatch.setattr(print_pagina, "_executar_node", lambda *a, **k: chamou.append(1))
    assert vox.main(["print", "http://127.0.0.1:8000/x"]) == 2
    assert "rede interna" in capsys.readouterr().err and not chamou
    assert not list((trab / "assets").glob("print_*"))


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


def test_print_grava_png_e_fonte(trab, monkeypatch, capsys):
    _chrome_falso(monkeypatch, _png(), json.dumps({"titulo": "Saidinha libera presos", "largura": 400,
                                                   "altura": 120}))
    assert vox.main(["print", "https://ndmais.com.br/a"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["arquivo"].startswith("assets/print_") and d["titulo"] == "Saidinha libera presos"
    assert (trab / d["arquivo"]).exists()
    fontes = json.loads((trab / "assets" / "fontes.json").read_text(encoding="utf-8"))
    assert fontes[-1]["tipo"] == "print" and fontes[-1]["fonte"] == "ndmais.com.br"
    assert eventos(trab)[-1]["tipo"] == "asset"


def test_print_do_kit_que_nao_e_imagem_nao_fica(trab, monkeypatch):
    _chrome_falso(monkeypatch, b"isto nao e png")
    assert vox.main(["print", "https://a.com/x"]) == 2
    assert not list((trab / "assets").glob("print_*"))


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


# ============================================================ rota ==========
def test_rota_de_arquivos_do_agente_so_serve_o_que_deve(tmp_path, monkeypatch):
    import app as backend
    from starlette.testclient import TestClient
    pid = "20260101-000000-test"
    trab = tmp_path / pid / "_agente" / "trabalho"
    for s in ("versoes/v1", "previas", "scripts", "entrada"):
        (trab / s).mkdir(parents=True)
    (trab / "versoes" / "v1" / "final.mp4").write_bytes(b"0123456789")
    (trab / "previas" / "q.jpg").write_bytes(_png())
    (trab / "scripts" / "edicao.json").write_text("{}", encoding="utf-8")
    (trab / "entrada" / "projeto.json").write_text("{}", encoding="utf-8")
    (tmp_path / pid / "project.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(backend, "PROJETOS", tmp_path)
    c = TestClient(backend.app, raise_server_exceptions=False)
    base = "/api/projetos/%s/agente/arquivo/" % pid
    assert c.get(base + "versoes/v1/final.mp4").status_code == 200
    r = c.get(base + "versoes/v1/final.mp4", headers={"Range": "bytes=0-3"})
    assert r.status_code == 206 and r.content == b"0123"          # o player pula no tempo
    assert c.get(base + "previas/q.jpg").status_code == 200
    assert c.get(base + "scripts/edicao.json").status_code == 400
    assert c.get(base + "entrada/projeto.json").status_code == 400
    assert c.get(base + "previas/../../../project.json").status_code in (400, 404)
    assert c.get(base + "previas/..%5C..%5C..%5Cproject.json").status_code in (400, 404)
    assert c.get(base + "previas/nao.jpg").status_code == 404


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
