"""Explicacoes (backend/explicacao_lib.py + tipo `explicacao` do catalogo + `vox explicacao`).

Sem rede e sem Remotion: so a resolucao de tempo, o literal e a validacao."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
for pasta in ("motor", "backend", "_agente/kit"):
    sys.path.insert(0, str(RAIZ / pasta))

import explicacao_lib as E  # noqa: E402
import motion_lib  # noqa: E402

FRASE = ("hoje eu vou conectar o Instagram o LinkedIn o YouTube e o TikTok em 30 segundos clique em Conectores "
         "e digite Metricool").split()


def palavras(ritmo=0.4, inicio=0.0):
    out, t = [], inicio
    for w in FRASE:
        out.append({"text": w, "start": round(t, 2), "end": round(t + ritmo - 0.05, 2)})
        t += ritmo
    return out


P = {"formato": "9:16", "video": {"fps": 30, "duracao": 30.0}, "tema": {}}
SPEC = {"trecho": {"de_palavra": 4, "ate_palavra": 13}, "fundo": "claro", "altura_frac": 0.4,
        "batidas": [{"modelo": "titulo_painel", "em": 4, "texto": "Conectar o *Instagram*", "kicker": "redes sociais"},
                    {"modelo": "icones", "em": 5, "itens": [{"marca": "Instagram", "em": 5}, {"marca": "TikTok", "em": 9}]},
                    {"modelo": "numero", "em": 10, "valor": 30, "sufixo": " s"}]}


def test_indices_viram_segundos_da_saida_relativos_ao_painel():
    w = palavras()
    r = E.resolver(SPEC, w, [], 30.0)
    assert r["t0"] == pytest.approx(w[4]["start"] - E.FOLGA_INICIO, abs=0.01)
    assert r["segundos"] == pytest.approx(r["t1"] - r["t0"], abs=0.01)
    b = r["batidas"]
    assert b[0]["t"] == pytest.approx(w[4]["start"] - r["t0"] - E.ANTECEDENCIA, abs=0.01)
    assert b[1]["itens"][1]["t"] == pytest.approx(w[9]["start"] - r["t0"] - E.ANTECEDENCIA, abs=0.01)
    assert "em" not in b[0] and "em" not in b[1]["itens"][0]


def test_com_corte_no_meio_a_batida_cai_na_palavra_certa_da_saida():
    w = palavras()
    # corta 1,2 s no meio do trecho (da palavra 6 a 8): as palavras depois dele chegam mais cedo na saida
    manter = [[0.0, w[6]["start"]], [w[9]["start"], 30.0]]
    r = E.resolver(SPEC, w, manter, 30.0)
    sem = E.resolver(SPEC, w, [], 30.0)
    assert r["batidas"][1]["itens"][1]["t"] < sem["batidas"][1]["itens"][1]["t"] - 0.5
    assert r["segundos"] < sem["segundos"] - 0.5
    # palavra que caiu no corte nao pode ser ancora de batida
    ruim = json.loads(json.dumps(SPEC))
    ruim["batidas"][1]["itens"][1]["em"] = 7
    with pytest.raises(ValueError, match="cai num trecho cortado"):
        E.resolver(ruim, w, manter, 30.0)


def test_trecho_e_indices_invalidos_sao_recusados():
    w = palavras()
    with pytest.raises(ValueError, match="trecho"):
        E.resolver({"trecho": {"de_palavra": 5, "ate_palavra": 999}, "batidas": []}, w, [], 30.0)
    with pytest.raises(ValueError, match="de_palavra"):
        E.resolver({"batidas": []}, w, [], 30.0)
    fora = json.loads(json.dumps(SPEC))
    fora["batidas"][0]["em"] = 1
    with pytest.raises(ValueError, match="fora do trecho"):
        E.resolver(fora, w, [], 30.0)


def test_literal_so_aceita_o_que_foi_dito():
    w = palavras()
    r = E.resolver(SPEC, w, [], 30.0)
    E.conferir_literal(r["batidas"], r["fala"])                                  # tudo dito: passa
    inventado = json.loads(json.dumps(r["batidas"]))
    inventado[0]["texto"] = "Garantia de resultado"
    with pytest.raises(ValueError, match="nao foi dito"):
        E.conferir_literal(inventado, r["fala"])
    errado = json.loads(json.dumps(r["batidas"]))
    errado[2]["valor"] = 99
    with pytest.raises(ValueError, match="numero"):
        E.conferir_literal(errado, r["fala"])
    marca = json.loads(json.dumps(r["batidas"]))
    marca[1]["itens"][0]["marca"] = "Facebook"                                   # marca que ninguem citou
    with pytest.raises(ValueError, match="nao foi dito"):
        E.conferir_literal(marca, r["fala"])


def test_literal_tolera_erro_de_transcricao_proximo():
    fala = E._palavras_norm("clique em Metripool agora")                         # a transcricao errou o nome
    E.conferir_literal([{"modelo": "campo_digitando", "texto": "Metricool"}], fala)
    with pytest.raises(ValueError):
        E.conferir_literal([{"modelo": "campo_digitando", "texto": "Zapier"}], fala)


def test_catalogo_valida_batidas_limites_e_enums():
    r = E.resolver(SPEC, palavras(), [], 30.0)
    r.pop("fala")
    props = motion_lib.validar("explicacao", r, P)
    assert props["lugar"] == "faixa" and props["fundo"] == "claro" and props["y"] == pytest.approx(0.2)   # faixa de cima
    assert [b["modelo"] for b in props["batidas"]] == ["titulo_painel", "icones", "numero"]
    assert props["batidas"][2]["decimais"] == 0 and props["largura_frac"] == 1.0
    with pytest.raises(ValueError, match="fundo"):
        motion_lib.validar("explicacao", {**r, "fundo": "rosa"}, P)
    with pytest.raises(ValueError, match="modelo"):
        motion_lib.validar("explicacao", {**r, "batidas": [{"modelo": "pizza", "t": 0}]}, P)
    with pytest.raises(ValueError, match="1 a 8"):
        motion_lib.validar("explicacao", {**r, "batidas": [{"modelo": "icones", "t": 0, "itens": []}]}, P)
    with pytest.raises(ValueError, match="fora do painel"):
        motion_lib.validar("explicacao", {**r, "batidas": [{"modelo": "titulo_painel", "t": 99, "texto": "x"}]}, P)
    with pytest.raises(ValueError, match="maximo e 60"):
        motion_lib.validar("explicacao", {**r, "batidas": [{"modelo": "titulo_painel", "t": 0, "texto": "x" * 61}]}, P)


def test_y_pode_ser_pedido_para_a_pessoa_em_cima():
    r = E.resolver(SPEC, palavras(), [], 30.0)
    r.pop("fala")
    assert motion_lib.validar("explicacao", {**r, "y": 0.8}, P)["y"] == 0.8


def test_kit_conferir_nao_renderiza_e_recusa_texto_inventado(tmp_path, monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("vox_kit_expl", RAIZ / "_agente" / "kit" / "vox.py")
    vox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vox)
    (tmp_path / "entrada").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "entrada" / "transcricao.json").write_text(json.dumps({"words": palavras()}), encoding="utf-8")
    (tmp_path / "scripts" / "expl.json").write_text(json.dumps(SPEC), encoding="utf-8")
    monkeypatch.setattr(vox, "TRABALHO", tmp_path)
    monkeypatch.setattr(vox, "projeto", lambda: {"duracao": 30.0, "formato": "9:16"})
    a = type("A", (), {"spec": "scripts/expl.json", "saida": "assets/x.webm", "edicao": None, "so_conferir": True})()
    vox.c_explicacao(a)
    r = json.loads(capsys.readouterr().out)
    assert r["ok"] and r["conferido"]["no_edicao_json"]["arquivo"] == "assets/x.webm"
    assert [b["modelo"] for b in r["conferido"]["batidas"]] == ["titulo_painel", "icones", "numero"]
    ruim = json.loads(json.dumps(SPEC))
    ruim["batidas"][0]["texto"] = "Resultado garantido"
    (tmp_path / "scripts" / "ruim.json").write_text(json.dumps(ruim), encoding="utf-8")
    a.spec = "scripts/ruim.json"
    with pytest.raises(vox.Erro, match="nao foi dito"):
        vox.c_explicacao(a)
