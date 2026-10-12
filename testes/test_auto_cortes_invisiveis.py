"""Fazer tudo grava cortes INVISIVEIS: emenda entre palavras, com folga, e
respiro dentro da frase fica (motor/emendas.py ligado na rota /auto).

    python -m pytest testes/test_auto_cortes_invisiveis.py -q

Antes de 12/10/2026 a rota gravava os blocos do silencedetect antes de
transcrever: um silencio medido de 0,9 s entre "pessoal," e "hoje," (respiro
de virgula) virava emenda, e a borda caia a 0,15 s da palavra sem olhar onde
a palavra de fato terminava. Este teste falhava: o corte dentro da frase
estava la.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import app as backend  # noqa: E402
import emendas  # noqa: E402
import motor  # noqa: E402

DUR = 20.0
FPS = 30.0
# silencios do audio: ponta inicial, um respiro de virgula (0,9 s) e uma
# pausa de 1,5 s depois de ponto final
SILENCIOS = [[0.0, 1.4], [5.05, 5.95], [9.1, 10.6]]
PALAVRAS = [
    {"start": 1.5, "end": 2.0, "text": "Oi"}, {"start": 2.0, "end": 5.0, "text": "pessoal,"},
    {"start": 5.9, "end": 7.0, "text": "hoje"}, {"start": 7.0, "end": 9.0, "text": "tem."},
    {"start": 10.7, "end": 12.0, "text": "Veja"}, {"start": 12.0, "end": 20.0, "text": "bem."},
]


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    pid = "20260101-000000-test"
    d = tmp_path / pid
    for sub in ("source", "captions", "renders", "midia"):
        (d / sub).mkdir(parents=True)
    (d / "source" / "v.mp4").write_bytes(b"falso")
    p = {"id": pid, "nome": "v", "video": {"arquivo": "v.mp4", "duracao": DUR, "fps": FPS,
                                           "largura": 1080, "altura": 1920, "tem_audio": True},
         **json.loads(json.dumps(backend.PROJETO_BASE))}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    monkeypatch.setattr(backend, "PROJETOS", tmp_path)
    monkeypatch.setattr(backend.motor, "silencios", lambda *a, **k: SILENCIOS)

    def transcrever(src, destino, **k):
        Path(destino).write_text(json.dumps({"words": PALAVRAS}), encoding="utf-8")
        return {"words": PALAVRAS, "idioma": "pt", "modelo": "fake"}
    monkeypatch.setattr(backend.motor, "transcrever", transcrever)
    monkeypatch.setattr(backend.motor, "ass_do_projeto", lambda *a, **k: None)
    monkeypatch.setattr(backend.motor, "ferramenta",
                        lambda *a, **k: type("R", (), {"returncode": 1, "stderr": "", "stdout": ""})())
    monkeypatch.setattr(backend, "_exigir_remotion", lambda: None)
    return pid


@pytest.fixture
def cliente():
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False)


def rodar_auto(pid, cliente):
    r = cliente.post("/api/projetos/%s/auto" % pid)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    for _ in range(400):
        t = cliente.get("/api/tarefas/%s" % tid).json()
        if t["estado"] != "rodando":
            return t
        time.sleep(0.05)
    raise AssertionError("a tarefa nao terminou")


def test_padrao_do_projeto_e_normal_com_zoom_alternado():
    a = backend.PROJETO_BASE["auto"]
    assert a["corte_intensidade"] == "normal" and a["zoom_alternado"] is True


def test_respiro_de_virgula_fica_e_a_pausa_longa_sai_com_folga(projeto, cliente):
    t = rodar_auto(projeto, cliente)
    assert t["estado"] == "ok", t.get("erro")
    p = cliente.get("/api/projetos/%s" % projeto).json()
    blocos = [[c["inicio"], c["fim"]] for c in p["cortes"]]
    # a ponta inicial sai (silencio antes da primeira palavra), o respiro de
    # 0,9 s entre "pessoal," e "hoje" FICA, a pausa de 1,5 s depois de "tem." sai
    assert len(blocos) == 2, blocos
    # a pausa e a uniao do audio com a transcricao ("tem." 9,0 -> "Veja" 10,7),
    # com a folga de 0,15 s de cada lado
    assert blocos[0][0] == pytest.approx(1.4 - 0.15, abs=1 / FPS)
    assert blocos[0][1] == pytest.approx(9.0 + 0.15, abs=1 / FPS)
    assert blocos[1][0] == pytest.approx(10.7 - 0.15, abs=1 / FPS)
    # nenhuma borda dentro de palavra
    for a, b in blocos:
        for w in PALAVRAS:
            for t_ in (a, b):
                assert not (w["start"] + 1e-6 < t_ < w["end"] - 1e-6)
    for (a, b), (x, y) in zip(p["analise"]["blocos"], blocos):
        assert a == pytest.approx(x, abs=1 / FPS) and b == pytest.approx(y, abs=1 / FPS)


def test_a_intensidade_agressiva_tira_o_respiro_da_virgula(projeto, cliente):
    cliente.patch("/api/projetos/%s" % projeto,
                  json={"auto": {"corte_intensidade": "agressiva",
                                 **{k: v for k, v in emendas.parametros("agressiva").items()
                                    if k != "pausa_frase"}}})
    rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    blocos = [[c["inicio"], c["fim"]] for c in p["cortes"]]
    assert len(blocos) == 3, blocos
    assert blocos[0][1] == pytest.approx(5.0 + 0.08, abs=1 / FPS)    # folga depois de "pessoal,"
    assert blocos[1][0] == pytest.approx(5.9 - 0.08, abs=1 / FPS)    # folga antes de "hoje"


def test_a_ferramenta_cortar_silencios_segue_a_mesma_regra(projeto, monkeypatch):
    import ferramentas
    pasta = backend.PROJETOS / projeto
    (pasta / "captions" / "transcript.json").write_text(json.dumps({"words": PALAVRAS}), encoding="utf-8")
    p = backend.com_padroes(backend.ler(projeto))
    aplicado = {}
    ctx = {"pasta": str(pasta), "palavras": lambda: PALAVRAS,
           "aplicar": lambda patch: aplicado.update(patch), "projeto": lambda: p}
    monkeypatch.setattr(motor, "silencios", lambda *a, **k: SILENCIOS)
    monkeypatch.setattr(ferramentas.motor, "silencios", lambda *a, **k: SILENCIOS)
    txt, patch = ferramentas.executar("cortar_silencios", {}, ctx)
    blocos = [[c["inicio"], c["fim"]] for c in patch["cortes"]]
    assert len(blocos) == 2 and patch["auto"]["corte_intensidade"] == "normal"
    txt, patch = ferramentas.executar("cortar_silencios", {"intensidade": "agressiva"}, ctx)
    assert len(patch["cortes"]) == 3 and patch["auto"]["corte_intensidade"] == "agressiva"


def test_sem_silencio_no_audio_a_transcricao_decide(projeto, cliente, monkeypatch):
    """Gravacao com ruido de fundo: o silencedetect nao acha nada, mas a fala
    para 1,7 s depois de "tem." -- o corte sai da transcricao."""
    monkeypatch.setattr(backend.motor, "silencios", lambda *a, **k: [])
    rodar_auto(projeto, cliente)
    p = cliente.get("/api/projetos/%s" % projeto).json()
    blocos = [[c["inicio"], c["fim"]] for c in p["cortes"]]
    assert len(blocos) == 2, blocos
    assert blocos[0][1] == pytest.approx(9.0 + 0.15, abs=1 / FPS)
    assert blocos[1][0] == pytest.approx(10.7 - 0.15, abs=1 / FPS)
