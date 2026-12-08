"""Exportar uma parte: validacao, nome do arquivo, trechos da parte e camadas que ficam de fora."""
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import partes  # noqa: E402
import selos  # noqa: E402

DUR = 35.36


def proj(**extra):
    return {"nome": "Vídeo saidinha", "video": {"duracao": DUR, "fps": 30}, "cortes": [],
            "serie": {"pontos": [14.3, 28.6667]}, **extra}


def test_validar_aceita_1_a_n():
    assert [partes.validar(proj(), n) for n in (1, 2, 3)] == [1, 2, 3]


@pytest.mark.parametrize("ruim", [0, 4, -1, "2", 2.0, True, None])
def test_validar_recusa_parte_invalida(ruim):
    with pytest.raises(ValueError):
        partes.validar(proj(), ruim)


def test_validar_sem_serie_recusa():
    with pytest.raises(ValueError, match="nao esta dividido"):
        partes.validar(proj(serie={}), 1)


def test_validar_parte_toda_cortada_recusa():
    with pytest.raises(ValueError, match="nenhum trecho mantido"):
        partes.validar(proj(cortes=[[0, 10]], serie={"pontos": [20]}), 2)


def test_validar_recusa_audio_solto():
    with pytest.raises(ValueError, match="audio solto"):
        partes.validar(proj(audio_trechos=[{"t0": 0, "t1": 1, "em": 0}]), 1)


def test_nome_do_arquivo_e_seguro():
    assert partes.nome_arquivo(proj(), 2) == "Video-saidinha-parte-2.mp4"
    assert partes.nome_arquivo({"nome": "a/b:c*?\"<>|"}, 1) == "a-b-c-parte-1.mp4"
    assert partes.nome_arquivo({"nome": "   "}, 3) == "video-parte-3.mp4"
    assert partes.nome_arquivo({}, 1) == "video-parte-1.mp4"


def test_blocos_da_parte_respeitam_os_cortes_do_export():
    # os trechos mantidos DESTA exportacao (ex.: silencios medidos agora) mandam, nao so os do projeto
    export = [[0, 10], [12, 20], [25, DUR]]
    assert partes.blocos_da_parte(export, {"pontos": [14.3]}, DUR, 1) == [[0, 10], [12, 14.3]]
    assert partes.blocos_da_parte(export, {"pontos": [14.3]}, DUR, 2) == [[14.3, 20], [25, DUR]]
    assert partes.blocos_da_parte(None, {"pontos": [14.3]}, DUR, 2) == [[14.3, DUR]]


def test_as_partes_cobrem_o_video_sem_sobrar_nem_repetir():
    export = [[0, 10], [12, 20], [25, DUR]]
    todas = [t for n in (1, 2, 3) for t in partes.blocos_da_parte(export, {"pontos": [14.3, 28.6667]}, DUR, n)]
    total = sum(b - a for a, b in todas)
    assert total == pytest.approx(sum(b - a for a, b in export))


def test_so_da_parte_tira_camadas_que_ficam_em_outra_parte_e_nao_altera_o_original():
    q = proj(elementos=[{"id": "e1", "t0": 1, "t1": 3}, {"id": "e2", "t0": 20, "t1": 22}, {"id": "e3", "t0": 13, "t1": 16}],
             motion=[{"id": "m1", "t0": 30, "t1": 33}], cenas=[], divisoes=[{"id": "d", "t0": 2, "t1": 4}],
             auto={"zoom_trechos": [{"t0": 1, "t1": 2}, {"t0": 31, "t1": 32}], "remover_silencios": True})
    original = repr(q)
    f = partes.so_da_parte(q, [[0, 14.3]])
    assert [e["id"] for e in f["elementos"]] == ["e1", "e3"]          # e3 atravessa o ponto: fica
    assert f["motion"] == [] and [d["id"] for d in f["divisoes"]] == ["d"]
    assert f["auto"]["zoom_trechos"] == [{"t0": 1, "t1": 2}] and f["auto"]["remover_silencios"] is True
    assert repr(q) == original


def test_item_sem_tempo_e_mantido():
    assert partes.so_da_parte({"elementos": [{"id": "x"}]}, [[0, 1]])["elementos"] == [{"id": "x"}]


def test_item_que_encosta_na_borda_nao_conta_como_dentro():
    f = partes.so_da_parte({"elementos": [{"id": "x", "t0": 14.3, "t1": 16}]}, [[0, 14.3]])
    assert f["elementos"] == []


def test_selos_so_da_parte_pedida():
    its = selos.itens({**proj(), "formato": "9:16"}, parte=2)
    assert sorted(i["id"] for i in its) == ["selo-continua-2", "selo-parte-2"]
    ultimo = selos.itens({**proj(), "formato": "9:16"}, parte=3)
    assert [i["id"] for i in ultimo] == ["selo-parte-3"]              # a ultima parte nao tem "Continua"
    assert {i["id"] for i in selos.itens({**proj(), "formato": "9:16"})} == {
        "selo-parte-1", "selo-parte-2", "selo-parte-3", "selo-continua-1", "selo-continua-2"}
