"""Teste "nada no rosto": o que as ferramentas inserem nao cruza a caixa do
rosto em nenhum instante do intervalo, nem a legenda, nem outra camada --
a menos que a pessoa force.

    python -m pytest testes/test_nada_no_rosto.py -q

A trilha de rosto e sintetica (pessoa no meio, andando um pouco), injetada
no ctx como o app faz; nenhum video e lido.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import arranjo  # noqa: E402
import ferramentas  # noqa: E402
import rosto  # noqa: E402

DUR = 23.0
PRESET = {"tamanho": 82, "y_pct": 73, "margem_lateral_pct": 6.3}


def trilha_sintetica():
    # rosto no meio-alto, oscilando 5% para os lados: [x,y,w,h]
    import math
    caixas = []
    for i in range(int(DUR * 5)):
        t = i / 5.0
        caixas.append([round(0.30 + 0.05 * math.sin(t), 4), 0.26, 0.40, 0.28])
    return {"amostras_por_s": 5.0, "caixas": caixas, "cobertura": 1.0}


class Ctx:
    def __init__(self, pasta: Path):
        self.p = {"id": "t", "formato": "9:16",
                  "video": {"arquivo": "t.mp4", "duracao": DUR, "fps": 30, "largura": 1080, "altura": 1920},
                  "legenda": {"estilo": "01-reels-impacto", "ajustes": {}, "ativa": True},
                  "auto": {}, "cortes": [], "elementos": [], "cenas": [], "marca": {"ativa": False},
                  "fundo": {"modo": "nenhum"}}
        self.pasta = pasta; (pasta / "midia").mkdir(exist_ok=True)
        self.trilha = trilha_sintetica()

    def aplicar(self, patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(self.p.get(k), dict):
                self.p[k].update(v)
            else:
                self.p[k] = v
        return self.p

    def como_dict(self):
        return {"projeto": lambda: self.p, "palavras": lambda: [], "aplicar": self.aplicar,
                "pasta": self.pasta, "rodada": "r1", "tarefa": lambda n, a: "ok",
                "rosto": lambda: self.trilha, "preset_legenda": lambda: PRESET}


def caixa_do_icone(e):
    w, h = e["tamanho"] / 1080, e["tamanho"] / 1920
    return [e["x"] - w / 2, e["y"] - h / 2, w, h]


def rosto_no_intervalo(trilha, t0, t1):
    return rosto.uniao(trilha, t0, t1, margem=0.0)


def test_icones_nunca_tapam_o_rosto_nem_a_legenda_nem_um_ao_outro(tmp_path):
    ctx = Ctx(tmp_path); d = ctx.como_dict()
    legenda = arranjo.caixa_legenda(PRESET, (1080, 1920))
    pedidos = [("gavel", 1, 4), ("scale", 2, 5), ("calendar", 3, 6), ("timer", 10, 13), ("flame", 10.5, 14)]
    for icone, t0, t1 in pedidos:
        resumo, patch = ferramentas.executar("adicionar_elemento", {"icone": icone, "t0": t0, "t1": t1}, d)
        assert "em (" in resumo
    els = ctx.p["elementos"]
    assert len(els) == 5
    for e in els:
        c = caixa_do_icone(e)
        r = rosto_no_intervalo(ctx.trilha, e["t0"], e["t1"])
        assert not arranjo.cobre_rosto(c, r), ("tapou o rosto", e, r)
        assert not arranjo.cruza(c, legenda), ("tapou a legenda", e)
        assert c[1] >= arranjo.SEGURA_TOPO["9:16"] - 1e-6 and c[1] + c[3] <= 1 - arranjo.SEGURA_BASE["9:16"] + 1e-6
    # os que convivem no tempo nao se sobrepoem
    for a in els:
        for b in els:
            if a is b or b["t0"] >= a["t1"] or a["t0"] >= b["t1"]:
                continue
            assert not arranjo.cruza(caixa_do_icone(a), caixa_do_icone(b)), (a, b)


def test_posicao_pedida_no_rosto_e_movida_e_a_resposta_diz(tmp_path):
    ctx = Ctx(tmp_path); d = ctx.como_dict()
    resumo, _ = ferramentas.executar("adicionar_elemento",
                                     {"icone": "gavel", "t0": 1, "t1": 4, "x": 0.5, "y": 0.40}, d)
    e = ctx.p["elementos"][0]
    assert not arranjo.cobre_rosto(caixa_do_icone(e), rosto_no_intervalo(ctx.trilha, 1, 4))
    assert "tapava o rosto" in resumo and "movi" in resumo


def test_forcar_posicao_obedece_a_pessoa(tmp_path):
    ctx = Ctx(tmp_path); d = ctx.como_dict()
    ferramentas.executar("adicionar_elemento",
                         {"icone": "gavel", "t0": 1, "t1": 4, "x": 0.5, "y": 0.40, "forcar_posicao": True}, d)
    e = ctx.p["elementos"][0]
    assert (e["x"], e["y"]) == (0.5, 0.40)


def test_sem_trilha_supoe_o_meio_e_avisa(tmp_path):
    ctx = Ctx(tmp_path); d = ctx.como_dict(); d["rosto"] = lambda: None
    resumo, _ = ferramentas.executar("adicionar_elemento", {"icone": "gavel", "t0": 1, "t1": 4}, d)
    e = ctx.p["elementos"][0]
    assert "sem trilha de rosto" in resumo
    assert not arranjo.cobre_rosto(caixa_do_icone(e), arranjo.ROSTO_SUPOSTO)


def test_motion_tambem_passa_pelo_layout(tmp_path, monkeypatch):
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda *a, **k: {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    ctx = Ctx(tmp_path); d = ctx.como_dict()
    resumo, _ = ferramentas.executar("adicionar_motion",
                                     {"tipo": "titulo", "texto": "SAIDINHA", "t0": 0.5, "t1": 3.5, "y": 0.45}, d)
    m = ctx.p["motion"][0]
    caixa = [m["x"] - 0.45, m["y"] - 0.09, 0.9, 0.18]
    rosto = rosto_no_intervalo(ctx.trilha, 0.5, 3.5)
    if m.get("divisao"):
        # titulo largo nao cabe acima da cabeca: TELA DIVIDIDA -- a pessoa vai
        # para a faixa de baixo; o rosto a evitar e o reenquadrado (2026-10-12)
        import divisao
        dv = next(x for x in ctx.p["divisoes"] if x["id"] == m["divisao"])
        enq = divisao.enquadramento(dv["altura"], rosto); enq["oy"] = dv["oy"]
        rosto = divisao.rosto_na_tela(rosto, dv["altura"], enq)
        assert "TELA DIVIDIDA" in resumo and m["y"] < dv["altura"]
    assert not arranjo.cobre_rosto(caixa, rosto), (m, resumo)
    assert m["props"]["y"] == m["y"]
    # lower third fica embaixo mesmo
    ferramentas.executar("adicionar_motion", {"tipo": "lower_third", "nome": "Ana", "t0": 5, "t1": 9}, d)
    assert ctx.p["motion"][1]["y"] == pytest.approx(0.86)
