"""Selos da serie (PARTE n / Continua na parte n+1): partes, janelas no tempo certo e preparo."""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import selos  # noqa: E402
import tempo as T  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "serie.json").read_text(encoding="utf-8"))
DUR = 35.36


@pytest.mark.parametrize("c", CASOS["partes"], ids=[c["nome"] for c in CASOS["partes"]])
def test_partes_batem_com_os_casos_compartilhados(c):
    got = [[p["n"], p["ini"], p["fim"], p["saida"]] for p in selos.partes_da_serie(c["serie"], c["cortes"], c["dur"])]
    assert len(got) == len(c["partes"])
    for linha, esperado in zip(got, c["partes"]):
        assert linha == pytest.approx(esperado, abs=1e-5)


def por_id(js):
    return {j["id"]: j for j in js}


def test_sem_serie_ou_uma_parte_nao_ha_selo():
    assert selos.janelas(None, [], DUR) == []
    assert selos.janelas({}, [], DUR) == []
    assert selos.janelas({"pontos": [99]}, [], DUR) == []


def test_duas_partes_sem_cortes():
    j = por_id(selos.janelas({"pontos": [14.3]}, [], DUR))
    assert set(j) == {"selo-parte-1", "selo-parte-2", "selo-continua-1"}     # a ultima parte nao tem "Continua"
    assert (j["selo-parte-1"]["t0"], j["selo-parte-1"]["t1"]) == (0.0, 3.0)
    assert j["selo-parte-1"]["texto"] == "*PARTE* 1"
    assert (j["selo-parte-2"]["t0"], j["selo-parte-2"]["t1"]) == (14.3, 17.3)
    assert j["selo-continua-1"]["texto"] == "Continua na *parte* 2"
    assert j["selo-continua-1"]["t0"] == pytest.approx(14.3 - 2.5)
    assert j["selo-continua-1"]["t1"] == pytest.approx(14.3)


def test_continua_desligado_e_formato_n_de_total():
    s = {"pontos": [14.3], "selo": {"formato": "parte_de_total", "continua": False}}
    j = por_id(selos.janelas(s, [], DUR))
    assert set(j) == {"selo-parte-1", "selo-parte-2"}
    assert j["selo-parte-2"]["texto"] == "*PARTE* 2/2"


def test_a_duracao_vale_na_saida_com_cortes_no_meio_do_selo():
    # parte 1 = 0-10 e 12-14,3 mantidos (buraco 10-12): 3 s de saida terminam em 10 s + 1 s... na fonte: 13,0
    cortes = [[0, 10], [12, DUR]]
    j = por_id(selos.janelas({"pontos": [14.3]}, cortes, DUR))
    p1 = j["selo-parte-1"]
    assert p1["t0"] == 0.0 and p1["segundos"] == 3.0
    assert p1["t1"] == pytest.approx(3.0)
    # o "Continua" da parte 1 pega os 2,5 s finais da parte (todos depois do buraco): 11,8 a 14,3 na saida e 11,8 -> 14,3
    c1 = j["selo-continua-1"]
    assert c1["t1"] == pytest.approx(14.3)
    assert T.fonte_para_saida(c1["t1"], cortes, DUR) - T.fonte_para_saida(c1["t0"], cortes, DUR) == pytest.approx(2.5, abs=1e-3)


def test_selo_que_atravessa_o_buraco_tem_3_s_de_saida():
    cortes = [[0, 1.5], [3.5, DUR]]                  # buraco de 2 s dentro dos primeiros 3 s
    j = por_id(selos.janelas({"pontos": [20]}, cortes, DUR))
    p1 = j["selo-parte-1"]
    s0 = T.fonte_para_saida(p1["t0"], cortes, DUR)
    s1 = T.fonte_para_saida(p1["t1"], cortes, DUR)
    assert p1["t1"] == pytest.approx(5.0)            # 1,5 s antes do buraco + 1,5 s depois = 3 s
    assert s1 - s0 == pytest.approx(3.0, abs=1e-3)


def test_parte_que_comeca_depois_de_um_buraco_ancora_no_primeiro_trecho_mantido():
    cortes = [[0, 10], [16, DUR]]                    # 10-16 removido; a parte 2 (a partir de 14,3) so existe de 16 em diante
    j = por_id(selos.janelas({"pontos": [14.3]}, cortes, DUR))
    assert j["selo-parte-2"]["t0"] == pytest.approx(16.0)


def test_parte_vazia_nao_ganha_selo():
    j = por_id(selos.janelas({"pontos": [20]}, [[0, 10]], DUR))       # a parte 2 foi toda cortada
    assert "selo-parte-2" not in j and "selo-parte-1" in j


def test_selo_nao_passa_da_parte_curta():
    j = por_id(selos.janelas({"pontos": [2.0]}, [], DUR))             # parte 1 de 2 s: o selo e de 2 s
    assert j["selo-parte-1"]["segundos"] == pytest.approx(2.0)
    assert j["selo-parte-1"]["t1"] == pytest.approx(2.0)


# ---------------------------------------------------------------- itens ----
def projeto(**extra):
    return {"video": {"duracao": DUR, "fps": 30}, "formato": "9:16", "cortes": [], "serie": {"pontos": [14.3]}, **extra}


def test_itens_sao_motion_titulo_com_props_validas():
    its = selos.itens(projeto())
    assert {i["id"] for i in its} == {"selo-parte-1", "selo-parte-2", "selo-continua-1"}
    for i in its:
        assert i["tipo"] == "titulo" and i["origem"] == "serie" and i["estado"] == "fila"
        assert i["props"]["maiusculas"] is True and i["props"]["estilo"] == "destaque"
    p2 = next(i for i in its if i["id"] == "selo-parte-2")
    assert p2["props"]["texto"] == "*PARTE* 2" and p2["props"]["segundos"] == 3.0
    cont = next(i for i in its if i["id"] == "selo-continua-1")
    assert cont["props"]["y"] < p2["props"]["y"]                     # o "Continua" fica no topo


def test_mesmo_texto_mesmas_props_para_o_cache_do_remotion():
    a = {i["id"]: i["props"] for i in selos.itens(projeto())}
    b = {i["id"]: i["props"] for i in selos.itens(projeto(serie={"pontos": [20.0]}))}
    assert a["selo-parte-2"] == b["selo-parte-2"]                    # a posicao no video nao entra nas props


def test_sem_serie_nenhum_item():
    assert selos.itens(projeto(serie={})) == []
    assert selos.itens({"video": {}, "serie": {"pontos": [1]}}) == []


# -------------------------------------------------------------- preparar ----
def test_preparar_renderiza_cada_selo_e_devolve_os_caminhos(tmp_path, monkeypatch):
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    chamadas = []

    def falso(tipo, props, destino, licenca=None):
        chamadas.append((tipo, props["texto"]))
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"webm")

    prontos, caminhos, avisos = selos.preparar(projeto(), tmp_path, falso)
    assert avisos == []
    assert sorted(t for _, t in chamadas) == ["*PARTE* 1", "*PARTE* 2", "Continua na *parte* 2"]
    assert {p["id"] for p in prontos} == set(caminhos)
    assert all(p["estado"] == "ok" and caminhos[p["id"]].exists() for p in prontos)


def test_preparar_sem_remotion_avisa_e_nao_levanta(tmp_path, monkeypatch):
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: False)
    monkeypatch.setattr(remotion, "estado", lambda: {"motivo": "Remotion nao instalado"})
    prontos, caminhos, avisos = selos.preparar(projeto(), tmp_path, lambda *a, **k: pytest.fail("nao deveria renderizar"))
    assert prontos == [] and caminhos == {}
    assert len(avisos) == 1 and "ficaram de fora" in avisos[0] and "Remotion nao instalado" in avisos[0]


def test_preparar_um_selo_que_falha_nao_derruba_os_outros(tmp_path, monkeypatch):
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: True)

    def falso(tipo, props, destino, licenca=None):
        if "Continua" in props["texto"]:
            raise RuntimeError("chrome caiu")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"webm")

    prontos, caminhos, avisos = selos.preparar(projeto(), tmp_path, falso)
    assert {p["id"] for p in prontos} == {"selo-parte-1", "selo-parte-2"}
    assert len(avisos) == 1 and "selo-continua-1" in avisos[0] and "chrome caiu" in avisos[0]


def test_preparar_sem_serie_nao_toca_no_remotion(tmp_path, monkeypatch):
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: pytest.fail("nao deveria consultar"))
    assert selos.preparar(projeto(serie={}), tmp_path, lambda *a, **k: None) == ([], {}, [])


def test_continua_termina_antes_do_fim_da_parte():
    # o WebM nao pode chegar ao ultimo quadro: com a parte exportada sozinha ele acrescentava um quadro
    j = por_id(selos.janelas({"pontos": [14.3]}, [], DUR))
    assert j["selo-continua-1"]["segundos"] == pytest.approx(selos.DURACAO_CONTINUA_S - selos.FOLGA_FIM_S)
    assert j["selo-continua-1"]["t1"] == pytest.approx(14.3)           # a janela (enable) continua indo ate o fim
    assert j["selo-parte-2"]["segundos"] == 3.0
