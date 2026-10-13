"""Prévia do agente pela copia leve; erro da sessao pela causa real; Continuar.

Caso real (12/10/2026): iPhone 4K 120 fps HDR, 30 s. A prévia do kit lia o
original (ajuste de cor HDR em ponto flutuante) e passava de 15 min; a
rodada caiu com "exit code 1" e a tela dizia "Confira a internet e a chave
de API", que nao tinha nada a ver."""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "backend"), str(RAIZ / "motor"), str(RAIZ / "_agente" / "kit")]

from agente import sessao  # noqa: E402


def test_queda_que_nao_e_rede_nem_chave_vira_continuar():
    e = Exception("Command failed with exit code 1 (exit code: 1)\nError output: Check stderr output for details")
    r = sessao._traduzir_excecao(e, "algum erro interno do motor")
    assert r["codigo"] == "interrompida" and r["continuar"] is True
    assert r["texto"] == "A edição parou no meio. Clique em Continuar para retomar de onde parou."
    assert "internet" not in r["texto"] and "chave" not in str(r.get("acao") or "")


def test_rede_de_verdade_continua_dizendo_internet():
    r = sessao._traduzir_excecao(Exception("exit code 1"), "TypeError: fetch failed\n getaddrinfo ENOTFOUND api.anthropic.com")
    assert r["codigo"] == "rede" and "internet" in r["acao"]
    assert sessao._traduzir_excecao(Exception("401 invalid x-api-key"))["codigo"] == "chave_invalida"


def test_continuar_retoma_a_conversa_com_o_pedido_de_retomada():
    assert sessao.eh_continuar("Continuar") and sessao.eh_continuar(" continua. ")
    assert not sessao.eh_continuar("continua a legenda mais alta")
    assert "refaça só o passo que não terminou" in sessao.PEDIDO_CONTINUAR


def test_stderr_do_motor_fica_guardado(tmp_path):
    r = sessao.Rodada("p", tmp_path, {}, "oi", None, None)
    r._guardar_stderr("Error: algo quebrou")
    assert list(r.stderr) == ["Error: algo quebrou"]
    assert "algo quebrou" in (tmp_path / "agente" / "motor_stderr.log").read_text(encoding="utf-8")


def test_trabalho_liga_a_copia_leve(tmp_path, monkeypatch):
    import locais
    from agente import trabalho
    pasta = tmp_path / "Projetos" / "p1"
    (pasta / "source").mkdir(parents=True)
    (pasta / "source" / "Ok.MOV").write_bytes(b"x")
    cache = tmp_path / "cache"
    (cache / "proxy").mkdir(parents=True)
    (cache / "proxy" / "preview.mp4").write_bytes(b"leve")
    monkeypatch.setattr(locais, "cache_do_projeto", lambda pid: cache)
    monkeypatch.setattr(trabalho, "_dados_leve", lambda arq: {"largura": 720, "altura": 1280, "fps": 30.0})
    trab = trabalho.preparar(pasta, {"id": "p1", "video": {"arquivo": "Ok.MOV", "duracao": 30, "hdr": True}})
    pj = json.loads((trab / "entrada" / "projeto.json").read_text(encoding="utf-8"))
    assert pj["fonte_leve"] == "entrada/video_leve.mp4" and pj["leve"]["largura"] == 720
    assert (trab / "entrada" / "video_leve.mp4").read_bytes() == b"leve"
    assert pj["fonte"].startswith("entrada/video")                   # o original continua para exportar


def test_kit_analisa_pela_copia_leve(tmp_path, monkeypatch):
    import vox
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "video.mov").write_bytes(b"orig")
    (tmp_path / "entrada" / "video_leve.mp4").write_bytes(b"leve")
    (tmp_path / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/video.mov", "fonte_leve": "entrada/video_leve.mp4", "duracao": 30}), encoding="utf-8")
    monkeypatch.setattr(vox, "TRABALHO", tmp_path)
    assert vox.fonte().name == "video_leve.mp4"


def test_montar_previa_le_a_leve_e_exportacao_le_o_original():
    """Leitura do codigo: a escolha da fonte no kit depende de `destino`
    (exportacao) -- e a versao registra de qual video saiu."""
    txt = (RAIZ / "_agente" / "kit" / "montar.py").read_text(encoding="utf-8")
    assert 'if destino is None and pj.get("fonte_leve")' in txt
    assert '"fonte": pj.get("fonte_usada") or pj["fonte"]' in txt
    app = (RAIZ / "backend" / "app.py").read_text(encoding="utf-8")
    assert 'da_leve = "video_leve" in str(ed.get("fonte") or "")' in app


def test_dica_de_gravacao_so_uma_vez_e_so_para_video_pesado(tmp_path, monkeypatch):
    import app
    import locais
    monkeypatch.setattr(locais, "DADOS", tmp_path)
    assert app._video_pesado({"largura": 2160, "altura": 3840, "fps": 30})
    assert app._video_pesado({"largura": 1080, "altura": 1920, "fps": 60})
    assert app._video_pesado({"largura": 1080, "altura": 1920, "fps": 30, "hdr": True})
    assert not app._video_pesado({"largura": 1080, "altura": 1920, "fps": 30, "hdr": False})
    assert not app._dica_vista()
    app._marcar_dica_vista()
    assert app._dica_vista()
    assert "1080p a 30 qps" in app.DICA_GRAVACAO and "Mais Compatível" in app.DICA_GRAVACAO


def test_exportacao_sai_a_30_fps_de_video_120_salvo_pedido():
    import grafo
    base = {"video": {"duracao": 5.0, "largura": 1080, "altura": 1920, "fps": 120.0, "hdr": False},
            "formato": "9:16"}
    _, vf, _ = grafo.montar({**base, "render": {}}, None, None, None, 1080, 1920, None, None, {}, None)
    assert "fps=30" in vf
    _, vf60, _ = grafo.montar({**base, "render": {"fps": 60}}, None, None, None, 1080, 1920, None, None, {}, None)
    assert "fps=60" in vf60
    _, vf30, _ = grafo.montar({**base, "video": {**base["video"], "fps": 30.0}}, None, None, None,
                              1080, 1920, None, None, {}, None)
    assert "fps=" not in vf30.split("[pessoa_src]")[0]


def test_chave_da_exportacao_ignora_contadores_e_ve_mudanca_real(tmp_path):
    import app
    d = tmp_path / "p"
    (d / "source").mkdir(parents=True)
    (d / "midia").mkdir()
    src = d / "source" / "v.mov"; src.write_bytes(b"x")
    tr = d / "captions" / "transcript.json"
    q = {"legenda": {"estilo": "07-minimal"}, "cortes": [{"inicio": 1, "fim": 2}], "revisao": 3,
         "etapas": {"render": False}, "motion": [{"id": "m1", "arquivo": "a.webm", "estado": "fila"}]}
    a = app._chave_exportacao(q, d, src, tr, {"qualidade": "alta"})
    q2 = {**q, "revisao": 9, "etapas": {"render": True}, "ultimo_render": {"em": "x"},
          "motion": [{"id": "m1", "arquivo": "a.webm", "estado": "ok", "render_s": 4}]}
    assert app._chave_exportacao(q2, d, src, tr, {"qualidade": "alta"}) == a            # nada que muda a imagem
    assert app._chave_exportacao(q, d, src, tr, {"qualidade": "maxima"}) != a           # opcao
    assert app._chave_exportacao({**q, "cortes": [{"inicio": 1, "fim": 3}]}, d, src, tr, {"qualidade": "alta"}) != a
    (d / "midia" / "logo.png").write_bytes(b"1")
    assert app._chave_exportacao(q, d, src, tr, {"qualidade": "alta"}) != a           # arquivo novo
