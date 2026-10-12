"""O que o redesenho da tela (Parte 3, 12/10/2026) pediu ao backend.

    python -m pytest testes/test_redesenho_backend.py -q

  * tira de miniaturas (uma por segundo, um JPEG so) e onda do audio para a
    timeline;
  * trilhas da timeline: EL oculta e CC oculta valem na exportacao; A1 muda
    silencia o arquivo;
  * ferramenta pela tela (biblioteca de motion) passa pela MESMA
    `ferramentas.executar` do chat;
  * renomear projeto;
  * a atualizacao automatica nunca oferece pre-release nem rascunho.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import app as backend  # noqa: E402
import atualizacao  # noqa: E402
import motor  # noqa: E402


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    pid = "20260101-000000-test"
    d = tmp_path / pid
    for sub in ("source", "captions", "renders", "midia"):
        (d / sub).mkdir(parents=True)
    (d / "source" / "v.mp4").write_bytes(b"falso")
    p = {"id": pid, "nome": "v", "video": {"arquivo": "v.mp4", "duracao": 4.0, "fps": 30, "largura": 1080,
                                           "altura": 1920, "tem_audio": True},
         **json.loads(json.dumps(backend.PROJETO_BASE))}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    monkeypatch.setattr(backend, "PROJETOS", tmp_path)
    monkeypatch.setattr(backend, "derivados", lambda dd: tmp_path / "cache" / dd.name)
    monkeypatch.setattr(backend, "cache_analise", lambda pid_: tmp_path / "cache" / pid_ / "analise" / "silencios.json")
    return pid


@pytest.fixture
def cliente():
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False)


def test_trilhas_nascem_no_projeto():
    t = backend.PROJETO_BASE["trilhas"]
    assert t["EL"]["oculta"] is False and t["A1"]["muda"] is False and t["CC"]["oculta"] is False


def test_tira_gera_um_jpeg_por_segundo(projeto, cliente, monkeypatch):
    def ffmpeg_falso(cmd, timeout=0):
        from PIL import Image
        saida = Path(cmd[-1])
        vf = cmd[cmd.index("-vf") + 1]
        assert "fps=1" in vf and "tile=4x1" in vf and "scale=54:96" in vf
        Image.new("RGB", (54 * 4, 96), (20, 30, 40)).save(saida)
        return type("R", (), {"returncode": 0, "stderr": ""})()
    monkeypatch.setattr(backend.motor, "rodar", ffmpeg_falso)
    monkeypatch.setattr(backend.motor, "_impressao_arquivo", lambda f: {"x": 1})
    r = cliente.get("/api/projetos/%s/tira" % projeto)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["pronta"] and d["n"] == 4 and d["larg"] == 54 and d["alt"] == 96 and d["passo"] == 1.0
    # a URL vai num url() de CSS: so caracteres seguros (era um dict cru)
    import re
    assert re.fullmatch(r"/api/projetos/[\w-]+/tira\.jpg\?v=[0-9a-f]{12}", d["url"]), d["url"]
    jpg = cliente.get("/api/projetos/%s/tira.jpg" % projeto)
    assert jpg.status_code == 200 and jpg.headers["content-type"].startswith("image/jpeg")
    # segunda chamada: cache, sem ffmpeg
    monkeypatch.setattr(backend.motor, "rodar", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rodou de novo")))
    assert cliente.get("/api/projetos/%s/tira" % projeto).json()["pronta"]


def test_onda_vem_do_envelope_em_blocos_de_50ms(projeto, cliente, monkeypatch):
    # 4 s a 10 ms = 400 janelas: -inf (silencio) ate 0 dB
    db = np.linspace(-60.0, 0.0, 400)
    monkeypatch.setattr(backend.motor, "_envelope_audio", lambda src, dur, cache, **k: db)
    r = cliente.get("/api/projetos/%s/onda" % projeto)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["passo"] == 0.05 and len(d["picos"]) == 80
    assert 0.0 <= d["picos"][0] < 0.01 and d["picos"][-1] == 1.0
    assert all(0.0 <= x <= 1.0 for x in d["picos"])


def test_a1_muda_silencia_a_exportacao():
    p = {"video": {"duracao": 4.0, "tem_audio": True}, "auto": {}, "trilhas": {"A1": {"muda": True}}}
    assert "volume=0" in motor.filtro_audio(p, None, 30)
    p["trilhas"]["A1"]["muda"] = False
    assert "volume=0" not in motor.filtro_audio(p, None, 30)


def test_ferramenta_pela_tela_passa_pela_mesma_ferramenta(projeto, cliente, monkeypatch):
    r = cliente.post("/api/projetos/%s/ferramenta/adicionar_elemento" % projeto,
                     json={"icone": "arrow-right", "t0": 1.0, "t1": 2.5})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["projeto"]["elementos"] and d["projeto"]["elementos"][0]["icone"] == "arrow-right"
    assert "patch" in d and "resumo" in d
    assert cliente.post("/api/projetos/%s/ferramenta/exportar" % projeto, json={}).status_code == 404
    r = cliente.post("/api/projetos/%s/ferramenta/adicionar_elemento" % projeto, json={"icone": "nao-existe", "t0": 1, "t1": 2})
    assert r.status_code == 400 and "nao-existe" in r.text


def test_renomear_projeto(projeto, cliente):
    r = cliente.patch("/api/projetos/%s/nome" % projeto, json={"nome": "  Saidinha final  "})
    assert r.status_code == 200 and r.json()["nome"] == "Saidinha final"
    assert cliente.patch("/api/projetos/%s/nome" % projeto, json={"nome": "  "}).status_code == 400


def test_atualizacao_nao_oferece_pre_release(monkeypatch):
    base = {"tag_name": "v9.9.9", "assets": [{"name": "VOX-Videos-Setup-9.9.9.exe", "browser_download_url": "u", "size": 1},
                                             {"name": "x.sha256", "browser_download_url": "s"}]}
    monkeypatch.setattr(atualizacao, "_pedir", lambda url, timeout=0: json.dumps({**base, "prerelease": True}).encode())
    assert atualizacao.ultima() is None
    monkeypatch.setattr(atualizacao, "_pedir", lambda url, timeout=0: json.dumps({**base, "draft": True}).encode())
    assert atualizacao.ultima() is None
    monkeypatch.setattr(atualizacao, "_pedir", lambda url, timeout=0: json.dumps({**base, "prerelease": False}).encode())
    u = atualizacao.ultima()
    assert u and u["versao"] == "9.9.9" and u["instalador"]["nome"].endswith(".exe")
    assert atualizacao.API.endswith("/releases/latest")


def test_deteccao_de_rosto_nao_bloqueia_fazer_tudo(projeto, monkeypatch):
    """Teste de uso real de 12/10/2026 (redesenho): o editor abre o projeto e
    dispara a trilha de rosto; "Fazer tudo" logo depois recebia 409 "ja
    existe uma tarefa deste projeto em andamento: rosto". A trilha so grava o
    proprio cache (derivados/analise/rosto.json, atomico): nao disputa
    legenda nem render, entao e tarefa leve."""
    import tarefas
    monkeypatch.setattr(tarefas, "do_projeto", lambda pid: [{"tipo": "rosto", "estado": "rodando", "projeto": pid}])
    backend.exigir_livre(projeto)                       # nao levanta
    monkeypatch.setattr(tarefas, "do_projeto", lambda pid: [{"tipo": "exportar", "estado": "rodando", "projeto": pid}])
    with pytest.raises(backend.HTTPException):
        backend.exigir_livre(projeto)                   # exportar continua exclusiva


def test_motion_pendente_sai_no_tamanho_pedido_no_compositor():
    """Teste de uso real de 12/10/2026: "aumenta o card" -- o render novo leva
    47-213 s, e nesse intervalo o quadro de conferencia (e a exportacao)
    mostravam o WebM antigo no tamanho antigo; o agente conferiu tres vezes e
    viu tres quadros iguais. O compositor agora aplica a diferenca de escala
    em torno do ponto renderizado, como o preview."""
    import profundidade
    mo = {"id": "mo1", "tipo": "card_noticia", "t0": 2, "t1": 5, "x": 0.7, "y": 0.25, "escala": 0.5,
          "props": {"x": 0.5, "y": 0.25, "escala": 1.0}}
    partes = ";".join(profundidade.filtros_motion(mo, 0, 1, (2.0, 5.0), 1080, 1920, "a", "b"))
    assert "scale=540:960" in partes
    # o ponto renderizado (0.5, 0.25) do WebM escalado cai em (0.7, 0.25) da tela
    assert "overlay=x='486.000':y='240.000'" in partes, partes
    # sem diferenca: tela cheia, sem deslocamento
    mo2 = {**mo, "x": 0.5, "escala": 1.0}
    p2 = ";".join(profundidade.filtros_motion(mo2, 0, 1, (2.0, 5.0), 1080, 1920, "a", "b"))
    assert "scale=1080:1920" in p2 and "overlay=x='0.000':y='0.000'" in p2
