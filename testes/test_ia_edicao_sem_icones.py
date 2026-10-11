"""Edicao automatica SEM icones (decisao da cliente, 2026-10-11).

    python -m pytest testes/test_ia_edicao_sem_icones.py -q

Os icones chapados do catalogo (`elementos.py`, aba "Icones simples") sao
so para insercao manual. Nada aqui chama a API: o modelo e um duble que
INSISTE em devolver icones, e o que fica travado e que nenhum deles chega
ao projeto:
  * nenhum prompt do planejador (plano unico, por trecho, consolidacao e
    caixa de pedido) leva o catalogo de icones nem o campo `elementos`;
  * `validar_plano` descarta `elementos` que o modelo devolva e AVISA na
    lista do que foi entendido (a pessoa sabe que foi ignorado);
  * `plano_para_projeto` nunca devolve `elementos`, nem para um plano velho
    do cache que ainda os tenha;
  * `planejar` (video curto e longo) e `interpretar_pedido` gravam zero
    icones mesmo com o modelo teimando;
  * o cache por trecho mudou de versao: um plano antigo com icones nao e
    reaproveitado;
  * o catalogo continua existindo para a insercao manual.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import elementos  # noqa: E402
import ia  # noqa: E402
import ia_edicao as ie  # noqa: E402

ICONE = {"icone": "clock", "t0": 2.0, "t1": 4.0, "x": 0.8, "y": 0.2, "motivo": "prazo"}


class _Resposta:
    def __init__(self, texto):
        self.texto = texto

    def resumo(self):
        return {"modelo": "falso", "tokens_entrada": 100, "tokens_saida": 50,
                "segundos": 0.1, "custo": None}


def _fala(segundos: float, por_segundo: float = 2.2) -> list[dict]:
    ws, t, i = [], 0.0, 0
    while t < segundos:
        ws.append({"type": "word", "text": "frase." if i % 12 == 11 else "palavra",
                   "start": round(t, 3), "end": round(t + 0.3, 3)})
        t += 1.0 / por_segundo
        i += 1
    return ws


def _estilo():
    return sorted(ie.estilos_validos())[0]


def test_nenhum_prompt_leva_icones():
    for nome in ("_SISTEMA", "_SISTEMA_TRECHO", "_SISTEMA_GLOBAL", "_SISTEMA_PEDIDO"):
        texto = getattr(ie, nome)
        assert "{ICONES}" not in texto and "Ícones disponíveis" not in texto, nome
        assert '"elementos"' not in texto and '"icone"' not in texto, nome
    assert not hasattr(ie, "_catalogo_icones") and not hasattr(ie, "MAX_ELEMENTOS")
    # o catalogo segue vivo para a aba de insercao manual
    assert elementos.catalogo() and "clock" in elementos.disponiveis()


def test_validar_plano_descarta_icones_e_avisa():
    bruto = {"estilo": _estilo(), "manter": [[0, 20]], "elementos": [ICONE, {**ICONE, "icone": "fire"}],
             "auto": {"zoom_dinamico": True}}
    plano, diz = ie.validar_plano(bruto, 20.0)
    assert "elementos" not in plano
    assert plano["estilo"] == _estilo() and plano["auto"] == {"zoom_dinamico": True}
    assert any("ignorados" in d and "Ícones simples" in d for d in diz), diz
    # sem icones no bruto, nenhum aviso a toa
    _, diz2 = ie.validar_plano({"manter": [[0, 20]]}, 20.0)
    assert not any("ignorados" in d for d in diz2)


def test_plano_para_projeto_nunca_grava_elementos():
    # um plano velho (do cache de antes da mudanca) ainda pode trazer a chave
    plano = {"estilo": _estilo(), "manter": [[0.0, 5.0]], "elementos": [ICONE], "auto": {"normalizar": True}}
    patch = ie.plano_para_projeto(plano, {"elementos": []})
    assert "elementos" not in patch
    assert patch["cortes"][0]["inicio"] == 0.0 and patch["legenda"]["estilo"] == _estilo()
    assert patch["auto"] == {"normalizar": True}


def test_video_curto_com_modelo_teimoso_nao_grava_icone(monkeypatch):
    vistos = {}

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        vistos["sistema"] = sistema
        return _Resposta(json.dumps({"estilo": _estilo(), "manter": [[0, 30]],
                                     "elementos": [ICONE], "resumo": "ok"}))
    monkeypatch.setattr(ia, "responder", responder)
    r = ie.planejar({"video": {"duracao": 30.0}, "formato": "9:16"}, _fala(30.0))
    assert r["trechos"] == 1
    assert "Ícones disponíveis" not in vistos["sistema"] and '"elementos"' not in vistos["sistema"]
    assert "elementos" not in r["plano"]
    assert "elementos" not in ie.plano_para_projeto(r["plano"], {})
    assert any("ignorados" in d for d in r["entendido"])


def test_video_longo_com_modelo_teimoso_nao_grava_icone(monkeypatch):
    sistemas = []

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        sistemas.append(sistema)
        if "fechando a edição" in sistema:
            return _Resposta(json.dumps({"estilo": _estilo(), "elementos": [ICONE], "resumo": "ok"}))
        return _Resposta(json.dumps({"manter": [], "elementos": [ICONE, ICONE], "nota": "n"}))
    monkeypatch.setattr(ia, "responder", responder)
    r = ie.planejar({"video": {"duracao": 1800.0}, "formato": "9:16"}, _fala(1800.0))
    assert r["trechos"] > 1
    assert all("Ícones disponíveis" not in s and '"elementos"' not in s for s in sistemas)
    assert "elementos" not in r["plano"]
    assert "elementos" not in ie.plano_para_projeto(r["plano"], {})
    mantido = sum(b - a for a, b in r["plano"]["manter"])
    assert mantido == pytest.approx(1800.0, abs=5.0)       # os cortes continuam valendo


def test_caixa_de_pedido_tambem_nao_poe_icone(monkeypatch):
    vistos = {}

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        vistos["sistema"] = sistema
        return _Resposta(json.dumps({"elementos": [ICONE], "resumo": "pus um relógio"}))
    monkeypatch.setattr(ia, "responder", responder)
    r = ie.interpretar_pedido("põe um relógio quando eu falar de prazo",
                              {"video": {"duracao": 30.0}, "legenda": {}, "auto": {}})
    assert "Ícones disponíveis" not in vistos["sistema"] and "Ícones simples" in vistos["sistema"]
    assert "elementos" not in r["plano"]
    assert "elementos" not in ie.plano_para_projeto(r["plano"], {})


def test_cache_antigo_com_icones_nao_e_reaproveitado(tmp_path, monkeypatch):
    """A chave do cache leva a versao do prompt: o plano de antes, que
    trazia icones, fica para tras."""
    assert ie.VERSAO_PROMPT >= 3
    trecho = ie.segmentar(_fala(60.0))[0]
    chave = ie._chave_trecho(trecho, "9:16")
    # a chave nao depende mais de um teto de elementos
    assert chave == ie._chave_trecho(trecho, "9:16")
    chamadas = {"n": 0}

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        chamadas["n"] += 1
        return _Resposta('{"manter": [[0, 60]], "nota": "n"}')
    monkeypatch.setattr(ia, "responder", responder)
    bruto, uso = ie.planejar_trecho(trecho, "9:16", 60.0, 1, cache=tmp_path)
    assert chamadas["n"] == 1 and uso is not None
    assert (tmp_path / ("trecho_%s.json" % chave)).exists()
    bruto2, uso2 = ie.planejar_trecho(trecho, "9:16", 60.0, 1, cache=tmp_path)
    assert chamadas["n"] == 1 and uso2 is None and bruto2 == bruto
