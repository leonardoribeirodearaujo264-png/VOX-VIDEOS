"""A edicao automatica APLICA o corte, nao so o mede.

    python -m pytest testes/test_auto_aplica_cortes.py -q

O QUE ESTE TESTE PRENDE

Ate 09/10/2026 a rota POST /api/projetos/{pid}/auto guardava os blocos de
fala em `analise` e ia embora. `cortes` continuava vazio. Resultado medido
num projeto de 23,23s com 6 silencios:

    timeline  um clipe inteirico de 23,23s
    contador  23,23s
    arquivo   15,66s  (a exportacao remede o silencio por conta propria)

Do lado da cliente, "Fazer tudo" completava a barra e nao mudava nada na
tela: "a edicao automatica nao funciona".

E nao era so aparencia. Elemento e cena sao posicionados contra essa
timeline, entao um icone escolhido aos 17,5s -- dentro do video que o
preview mostra -- ficava fora do arquivo de 15,66s.

A regra: o que a timeline mostra e o que sai no arquivo. Uma regua so.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import app as backend  # noqa: E402
import motor  # noqa: E402
import tempo  # noqa: E402

DUR = 23.233
FPS = 30.0

# silencios medidos no video de teste (fala do sintetizador do Windows)
SILENCIOS = [[0.0, 1.610792], [5.683417, 6.771292], [8.445521, 9.508437],
             [12.925146, 14.020833], [16.242896, 17.343333],
             [19.821396, 23.232]]


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    """Um projeto de verdade em disco, com o trabalho pesado substituido.

    Transcrever e gerar os cards levam minutos e dependem do modelo; o que
    este teste mede e o que a rota GRAVA, entao so o medidor de silencio
    precisa ser real -- e ele e deterministico a partir da lista acima.
    """
    pid = "20260101-000000-test"
    d = tmp_path / pid
    for sub in ("source", "captions", "renders", "midia"):
        (d / sub).mkdir(parents=True)
    (d / "source" / "v.mp4").write_bytes(b"nao e lido: motor.silencios e falso")
    p = {"id": pid, "nome": "v", "video": {"arquivo": "v.mp4", "duracao": DUR,
                                           "fps": FPS, "largura": 1080,
                                           "altura": 1920, "tem_audio": True},
         **json.loads(json.dumps(backend.PROJETO_BASE))}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")

    monkeypatch.setattr(backend, "PROJETOS", tmp_path)
    monkeypatch.setattr(motor, "silencios", lambda *a, **k: SILENCIOS)
    monkeypatch.setattr(backend.motor, "silencios", lambda *a, **k: SILENCIOS)
    monkeypatch.setattr(backend.motor, "transcrever",
                        lambda *a, **k: {"words": [], "idioma": "pt",
                                         "modelo": "fake"})
    monkeypatch.setattr(backend.motor, "ass_do_projeto", lambda *a, **k: None)
    monkeypatch.setattr(backend.motor, "ferramenta",
                        lambda *a, **k: type("R", (), {"returncode": 1,
                                                       "stderr": "",
                                                       "stdout": ""})())
    return pid


def rodar_auto(pid, cliente):
    r = cliente.post("/api/projetos/%s/auto" % pid)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    import time
    for _ in range(200):
        t = cliente.get("/api/tarefas/%s" % tid).json()
        if t["estado"] != "rodando":
            return t
        time.sleep(0.05)
    raise AssertionError("a tarefa nao terminou")


@pytest.fixture
def cliente():
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False)


def test_fazer_tudo_grava_os_cortes_no_projeto(projeto, cliente):
    t = rodar_auto(projeto, cliente)
    assert t["estado"] == "ok", t.get("erro")
    p = cliente.get("/api/projetos/%s" % projeto).json()
    assert p["cortes"], "Fazer tudo terminou e a timeline continuou inteirica"
    assert len(p["cortes"]) == len(p["analise"]["blocos"])


def test_a_timeline_passa_a_dizer_a_duracao_do_arquivo(projeto, cliente):
    """O numero da tela e o numero do MP4. Era 23,23 contra 15,66."""
    t = rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    saida = tempo.duracao_saida(p["cortes"], DUR)
    assert saida < DUR - 5, "nao cortou nada"
    assert t["resultado"]["duracao_depois"] == pytest.approx(saida, abs=0.05)
    assert t["resultado"]["duracao_antes"] == pytest.approx(DUR, abs=0.01)


def test_o_corte_gravado_e_o_mesmo_que_a_exportacao_usaria(projeto, cliente):
    """Nenhuma mudanca no arquivo entregue: so o editor para de mentir."""
    rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    esperado = motor.manter(DUR, SILENCIOS,
                            float(p["auto"]["silencio_margem"]))
    gravado = [[c["inicio"], c["fim"]] for c in p["cortes"]]
    assert len(gravado) == len(esperado)
    for (a, b), (x, y) in zip(gravado, esperado):
        # gravar() prende na grade de quadros, entao o valor anda no maximo
        # um quadro -- e passa a ser o MESMO numero que o ffmpeg le
        assert a == pytest.approx(x, abs=1.0 / FPS)
        assert b == pytest.approx(y, abs=1.0 / FPS)
        # ja esta na grade: regravar nao move (ver test_alinhar_cortes.py)
        assert tempo.quantizar(a, FPS) == a
        assert tempo.quantizar(b, FPS) == b


def test_os_cortes_tem_id_para_a_timeline_poder_mexer(projeto, cliente):
    """Sem id, excluir/ripple/dividir da timeline nao acham o trecho."""
    rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    ids = [c.get("id") for c in p["cortes"]]
    assert all(ids), "corte sem id: a timeline nao consegue selecionar"
    assert len(set(ids)) == len(ids), "ids repetidos"
    assert all(c.get("ativo") is True for c in p["cortes"])


def test_nao_passa_por_cima_do_corte_que_o_usuario_fez(projeto, cliente):
    meu = [{"id": "meu", "inicio": 1.0, "fim": 9.0, "ativo": True}]
    cliente.patch("/api/projetos/%s" % projeto, json={"cortes": meu})
    rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    assert len(p["cortes"]) == 1 and p["cortes"][0]["id"] == "meu"


def test_com_remover_silencios_desligado_nao_corta(projeto, cliente):
    cliente.patch("/api/projetos/%s" % projeto,
                  json={"auto": {"remover_silencios": False}})
    rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    assert p["cortes"] == []
    assert p["analise"]["silencios"], "mesmo sem cortar, continua medindo"
