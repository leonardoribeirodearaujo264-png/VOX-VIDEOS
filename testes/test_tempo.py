"""Mapa de tempo: casos compartilhados com o gemeo em JavaScript.

    python -m pytest testes/ -q

Os mesmos casos rodam em frontend/src/tempo.test.js. Se as duas
implementacoes divergirem, um dos dois quebra -- que e o unico jeito de
garantir que o preview e o render continuem calculando a mesma coisa.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))

import tempo  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "tempo.json").read_text(encoding="utf-8"))
TOL = 1e-4


def ids(lista):
    return [c["nome"] for c in lista]


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_duracao_saida(c):
    assert tempo.duracao_saida(c["cortes"], c["duracao"]) == pytest.approx(
        c["duracao_saida"], abs=TOL)


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_fonte_para_saida(c):
    for origem, esperado in c["fonte_para_saida"]:
        achado = tempo.fonte_para_saida(origem, c["cortes"], c["duracao"])
        assert achado is not None, "fonte %s deveria existir na saida" % origem
        assert achado == pytest.approx(esperado, abs=TOL)


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_saida_para_fonte(c):
    for origem, esperado in c["saida_para_fonte"]:
        achado = tempo.saida_para_fonte(origem, c["cortes"], c["duracao"])
        assert achado == pytest.approx(esperado, abs=TOL)


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_removido_nao_tem_saida(c):
    for t in c.get("removido", []):
        assert tempo.fonte_para_saida(t, c["cortes"], c["duracao"]) is None, (
            "instante %s foi cortado e nao pode ter posicao na saida" % t)
        assert not tempo.dentro(t, c["cortes"], c["duracao"])


@pytest.mark.parametrize("s", CASOS["saltos"], ids=ids(CASOS["saltos"]))
def test_proximo_salto(s):
    achado = tempo.proximo_salto(s["t_fonte"], s["cortes"], s["duracao"])
    if s["salto"] is None:
        assert achado is None
    else:
        assert achado == pytest.approx(s["salto"], abs=TOL)


# ----------------------------------------------------------- propriedades --
@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_ida_e_volta(c):
    """saida -> fonte -> saida tem de voltar ao mesmo lugar.

    E a propriedade que garante que o contador, a regua e o playhead nao
    deslizam um em relacao ao outro ao longo do video.
    """
    total = c["duracao_saida"]
    passo = max(total / 50.0, 0.01)
    t = 0.0
    while t < total - TOL:
        f = tempo.saida_para_fonte(t, c["cortes"], c["duracao"])
        volta = tempo.fonte_para_saida(f, c["cortes"], c["duracao"])
        assert volta is not None
        assert volta == pytest.approx(t, abs=1e-3)
        t += passo


@pytest.mark.parametrize("c", CASOS["casos"], ids=ids(CASOS["casos"]))
def test_monotonico(c):
    """Avancar na saida nunca anda para tras na fonte."""
    anterior = -1.0
    total = c["duracao_saida"]
    n = 40
    for i in range(n + 1):
        f = tempo.saida_para_fonte(total * i / n, c["cortes"], c["duracao"])
        assert f >= anterior - TOL
        anterior = f


def test_trechos_sobrepostos_viram_um():
    """Sobreposicao faria o ffmpeg repetir o pedaco comum."""
    assert tempo.trechos([[0, 5], [3, 8]], 10) == [[0.0, 8.0]]


def test_trechos_fora_do_video_sao_presos():
    assert tempo.trechos([[-5, 3], [8, 99]], 10) == [[0.0, 3.0], [8.0, 10.0]]


def test_corte_desativado_e_ignorado():
    cortes = [{"id": "a", "inicio": 0, "fim": 4, "ativo": True},
              {"id": "b", "inicio": 6, "fim": 9, "ativo": False}]
    assert tempo.trechos(cortes, 10) == [[0.0, 4.0]]


def test_lista_vazia_e_o_video_inteiro():
    assert tempo.trechos([], 7.5) == [[0.0, 7.5]]
    assert tempo.duracao_saida([], 7.5) == pytest.approx(7.5)


def test_video_sem_duracao_nao_estoura():
    assert tempo.trechos([], 0) == []
    assert tempo.duracao_saida([], 0) == 0
    assert tempo.saida_para_fonte(5, [], 0) == 0


def test_blocos_para_ffmpeg_e_a_mesma_lista():
    """O select do ffmpeg e o player tem de receber a MESMA coisa."""
    cortes = [[0, 14.1], [14.6, 22.7]]
    assert tempo.blocos_para_ffmpeg(cortes, 35.36) == tempo.trechos(cortes, 35.36)


# ------------------------------------------------- grade de quadros --------
@pytest.mark.parametrize("c", CASOS["quadros"], ids=ids(CASOS["quadros"]))
def test_quantizar(c):
    for cru, esperado in c["entradas"]:
        assert tempo.quantizar(cru, c["fps"]) == pytest.approx(esperado, abs=1e-5), (
            "%.4fs a %s fps" % (cru, c["fps"]))


@pytest.mark.parametrize("c", CASOS["ultimo_quadro"], ids=ids(CASOS["ultimo_quadro"]))
def test_ultimo_quadro(c):
    achado = tempo.ultimo_quadro(c["cortes"], c["duracao"], c["fps"])
    assert achado == pytest.approx(c["esperado"], abs=1e-5)


@pytest.mark.parametrize("c", CASOS["ultimo_quadro"], ids=ids(CASOS["ultimo_quadro"]))
def test_ultimo_quadro_nao_estoura_nem_volta(c):
    """O instante tem de estar DENTRO do ultimo trecho mantido."""
    tr = tempo.trechos(c["cortes"], c["duracao"])
    if not tr:
        assert tempo.ultimo_quadro(c["cortes"], c["duracao"], c["fps"]) == 0.0
        return
    inicio, fim = tr[-1]
    u = tempo.ultimo_quadro(c["cortes"], c["duracao"], c["fps"])
    assert inicio <= u <= fim, "fora do ultimo trecho"
    assert tempo.dentro(u, c["cortes"], c["duracao"]), "caiu num trecho removido"


def test_quantizar_cortes_alinha_os_dois_lados():
    fora = tempo.quantizar_cortes([[0.017, 14.1037]], 30)
    assert fora == [[0.033333, 14.1]]


def test_quantizar_cortes_preserva_o_resto_do_dicionario():
    d = tempo.quantizar_cortes(
        [{"id": "c1", "inicio": 0.017, "fim": 14.1037, "ativo": True}], 30)[0]
    assert d["id"] == "c1" and d["ativo"] is True
    assert d["inicio"] == pytest.approx(0.033333, abs=1e-5)
    assert d["fim"] == pytest.approx(14.1, abs=1e-5)


def test_quantizado_duas_vezes_da_o_mesmo():
    """Idempotente: reabrir um projeto nao pode mover os cortes."""
    for fps in (24, 30, 60):
        for t in (0.0, 1.234, 14.1037, 35.36):
            uma = tempo.quantizar(t, fps)
            assert tempo.quantizar(uma, fps) == pytest.approx(uma, abs=1e-9)


def test_arredondamento_igual_ao_javascript():
    """Math.round do JS, caso a caso -- inclusive o contraexemplo classico."""
    for cru, esperado in CASOS["arredondamento"]["entradas"]:
        assert tempo._arredonda_como_js(cru) == esperado, repr(cru)


# -------------------------------------- corte expresso em QUADRO -----------
def test_select_por_quadro_fecha_a_conta():
    """O MP4 tem de ter exatamente os quadros que o contador promete.

    Com `between(t,...)` os tres numeros divergiam: contador 34,100s,
    conta inclusiva 34,200s, MP4 real 34,000s. Em numero de quadro nao ha
    borda ambigua.
    """
    cortes = [[0.0, 14.1], [14.6, 22.7], [23.0, 34.9]]
    fps, dur = 30, 35.36
    faixas = tempo.quadros_mantidos(cortes, dur, fps)
    assert faixas == [[0, 423], [438, 681], [690, 1047]]

    quadros = tempo.duracao_saida_em_quadros(cortes, dur, fps)
    assert quadros == 1023
    # o contador e os quadros tem de dizer a mesma coisa
    assert quadros / fps == pytest.approx(
        tempo.duracao_saida(cortes, dur), abs=1e-6)


def test_faixas_de_quadro_sao_meio_abertas():
    """Com [ini, fim] inclusivo o quadro da borda entra em dois trechos."""
    faixas = tempo.quadros_mantidos([[0.0, 1.0], [1.0, 2.0]], 3.0, 30)
    assert faixas == [[0, 60]], "trechos colados viram um so"
    faixas = tempo.quadros_mantidos([[0.0, 1.0], [2.0, 3.0]], 3.0, 30)
    assert faixas == [[0, 30], [60, 90]]
    assert sum(b - a for a, b in faixas) == 60      # 2s a 30fps


def test_audio_e_video_usam_as_mesmas_bordas():
    """Audio corta por tempo e video por quadro; os limites tem de bater."""
    cortes = [[0.0, 14.1], [14.6, 22.7], [23.0, 34.9]]
    fps, dur = 30, 35.36
    qs = tempo.quadros_mantidos(cortes, dur, fps)
    ts = tempo.tempos_mantidos(cortes, dur, fps)
    assert len(qs) == len(ts)
    for (qa, qb), (ta, tb) in zip(qs, ts):
        assert ta == pytest.approx(qa / fps, abs=1e-6)
        assert tb == pytest.approx(qb / fps, abs=1e-6)


def test_select_do_video_e_meio_aberto_no_fim():
    """between(n,a,b) e inclusivo: o fim da faixa entra como b-1."""
    s = tempo.select_por_quadro([[0.0, 1.0]], 3.0, 30)
    assert s == "between(n,0,29)", "30 quadros: 0 a 29"


def test_sem_fps_nao_da_select_por_quadro():
    assert tempo.select_por_quadro([[0.0, 1.0]], 3.0, 0) is None
    assert tempo.quadros_mantidos([[0.0, 1.0]], 3.0, 0) == []


# ------------------------------------------------------------ recortar ----
RECORTES = [c for c in CASOS["recortes"] if "nome" in c]


@pytest.mark.parametrize("c", RECORTES, ids=ids(RECORTES))
def test_recortar(c):
    r = tempo.recortar(c["cortes"], c["duracao"], c["ini"], c["fim"])
    assert len(r) == len(c["esperado"])
    for (a, b), (ea, eb) in zip(r, c["esperado"]):
        assert a == pytest.approx(ea, abs=TOL)
        assert b == pytest.approx(eb, abs=TOL)


def test_recortar_as_partes_somam_a_duracao_de_saida_inteira():
    cortes = [[0, 10], [14, 25], [28, 35.36]]
    limites = [0, 14.31, 28.66, 35.36]
    soma = 0.0
    for i in range(len(limites) - 1):
        for a, b in tempo.recortar(cortes, 35.36, limites[i], limites[i + 1]):
            soma += b - a
    assert soma == pytest.approx(tempo.duracao_saida(cortes, 35.36), abs=TOL)


def test_recortar_nao_altera_os_cortes_recebidos():
    cortes = [{"id": "a", "inicio": 0, "fim": 10, "ativo": True}]
    copia = json.loads(json.dumps(cortes))
    tempo.recortar(cortes, 20, 2, 8)
    assert cortes == copia
