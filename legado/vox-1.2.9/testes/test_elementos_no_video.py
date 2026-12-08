"""Elemento e cena entram no video NO INSTANTE que o usuario escolheu.

    python -m pytest testes/test_elementos_no_video.py -q

O QUE ESTES TESTES PRENDEM

Elemento e cena sao guardados em tempo da FONTE -- e o que a timeline
mostra e o que o preview toca. O `select` da exportacao corta o video e o
`setpts` renumera os quadros: dali em diante o filtergraph vive em tempo da
SAIDA. Enquanto grafo.py jogava t0/t1 crus no `enable=between(t,...)`, as
duas reguas eram comparadas como se fossem a mesma.

Medido em 09/10/2026, video de 23,23s com remocao de silencio ligada
(saida de 15,66s):

    icone pedido em  2,0- 4,0s  saiu em 2,25-3,75  (devia ser 0,69-2,69)
    icone pedido em 17,5-19,5s  NAO SAIU           (17,5 > 15,66)
    B-roll pedido em 18,0-19,5s NAO SAIU

Era o "escolhi o elemento e ele nao entra no video" da cliente: o terco
final da timeline era zona morta.

A segunda metade dos testes prende a outra causa: elemento invalido era
descartado em silencio, duas vezes (app.py e grafo.py). Agora cada descarte
vira uma mensagem que diz qual item e o que fazer.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import grafo  # noqa: E402
import tempo  # noqa: E402

DUR = 23.233
FPS = 30.0

# Os blocos MANTIDOS medidos no video de teste (fala do SAPI com silencio
# proposital na frente, no meio e no fim). Duracao de saida: 15,66s.
BLOCOS = [[0.0, 0.15], [1.460792, 5.833417], [6.621292, 8.595521],
          [9.358437, 13.075146], [13.870833, 16.392896],
          [17.193333, 19.971396], [23.082, 23.233]]
DUR_SAIDA = 15.66


def projeto(elementos=None, cenas=None):
    return {"video": {"duracao": DUR, "fps": FPS, "largura": 1080,
                      "altura": 1920},
            "auto": {}, "fundo": {"modo": "nenhum"},
            "cenas": cenas or [], "elementos": elementos or []}


def elemento(**kw):
    base = {"id": "e1", "icone": "flame", "cor": "FFE600", "tamanho": 180,
            "x": 0.5, "y": 0.28, "t0": 2.0, "t1": 4.0, "entrada": "pop",
            "transicao": 0.25, "opacidade": 1.0}
    base.update(kw)
    return base


def cena(**kw):
    base = {"id": "s1", "t0": 7.0, "t1": 8.4, "transicao": 0.1,
            "arquivo": "b.mp4", "tipo": "video", "modo": "cobrir",
            "escala": 1, "pos_x": 0, "pos_y": 0}
    base.update(kw)
    return base


def montar(q, blocos=None, pngs=None, cenas_ok=None, matte=None):
    return grafo.montar(q, None, None, blocos, 1080, 1920, matte, None,
                        cenas_ok if cenas_ok is not None else {}, None,
                        pngs_elementos=pngs if pngs is not None
                        else {"e1": Path("e1.png")})


def janelas(vf: str, rotulo: str) -> list[tuple[float, float]]:
    """Todas as janelas `enable=between(t,a,b)` dos overlays de `rotulo`."""
    out = []
    for parte in vf.split(";"):
        if ("[%s" % rotulo) not in parte or "enable=" not in parte:
            continue
        m = re.search(r"enable='between\(t,([\d.]+),([\d.]+)\)'", parte)
        if m:
            out.append((float(m.group(1)), float(m.group(2))))
    return out


# ------------------------------------------------- o mapa fonte -> saida ----
def test_sem_corte_a_janela_nao_se_move():
    assert grafo._janela_na_saida(2.0, 4.0, None, DUR) == (2.0, 4.0)
    assert grafo._janela_na_saida(2.0, 4.0, [], DUR) == (2.0, 4.0)


def test_com_corte_a_janela_anda_para_tras():
    s0, s1 = grafo._janela_na_saida(2.0, 4.0, BLOCOS, DUR)
    assert s0 == pytest.approx(0.689208, abs=1e-5)
    assert s1 == pytest.approx(2.689208, abs=1e-5)


def test_a_janela_concorda_com_motor_tempo():
    """FONTE UNICA: grafo nao pode ter uma segunda ideia do mapa de tempo."""
    for t0, t1 in [(2.0, 4.0), (7.0, 8.4), (10.0, 12.5), (14.0, 16.0),
                   (17.5, 19.5)]:
        s0, s1 = grafo._janela_na_saida(t0, t1, BLOCOS, DUR)
        assert s0 == pytest.approx(tempo.fonte_para_saida(t0, BLOCOS, DUR),
                                   abs=1e-5)
        assert s1 == pytest.approx(tempo.fonte_para_saida(t1, BLOCOS, DUR),
                                   abs=1e-5)


def test_trecho_que_atravessa_um_silencio_vira_uma_janela_so():
    """O buraco some na saida: as duas pontas ficam coladas, nao separadas."""
    s0, s1 = grafo._janela_na_saida(5.0, 7.0, BLOCOS, DUR)
    # 5,0-5,83 sobra, 5,83-6,62 e silencio removido, 6,62-7,0 sobra
    assert s1 - s0 == pytest.approx((5.833417 - 5.0) + (7.0 - 6.621292),
                                    abs=1e-4)


def test_trecho_inteiramente_removido_devolve_none():
    # 5,9-6,5 cai inteiro dentro do silencio entre os blocos 2 e 3
    assert grafo._janela_na_saida(5.9, 6.5, BLOCOS, DUR) is None


def test_janela_nunca_passa_do_fim_do_arquivo():
    """A regressao em uma linha: nada pode ser agendado depois do fim."""
    for t0 in (0.0, 5.0, 12.0, 17.5, 19.9):
        j = grafo._janela_na_saida(t0, t0 + 2.0, BLOCOS, DUR)
        if j is not None:
            assert j[1] <= DUR_SAIDA + 0.01, "janela %s passa do fim" % (j,)


# -------------------------------------- elemento no filtergraph exportado ----
def test_elemento_entra_no_tempo_da_saida_e_nao_no_da_fonte():
    _, vf, _ = montar(projeto([elemento(t0=2.0, t1=4.0)]), BLOCOS)
    (a, b), = janelas(vf, "comel")
    assert (a, b) == (pytest.approx(0.689, abs=0.002),
                      pytest.approx(2.689, abs=0.002))


def test_elemento_no_fim_da_timeline_continua_aparecendo():
    """O caso que a cliente relatou: icone aos 17,5s nao entrava no video."""
    _, vf, _ = montar(projeto([elemento(t0=17.5, t1=19.5)]), BLOCOS)
    (a, b), = janelas(vf, "comel")
    assert a < DUR_SAIDA and b <= DUR_SAIDA + 0.01, (
        "o elemento foi agendado para %.2f-%.2f num video de %.2fs"
        % (a, b, DUR_SAIDA))
    assert a == pytest.approx(13.042, abs=0.002)


def test_o_deslocamento_no_tempo_bate_com_a_janela():
    """setpts e enable tem de falar do MESMO instante."""
    _, vf, _ = montar(projeto([elemento(t0=17.5, t1=19.5)]), BLOCOS)
    (a, _b), = janelas(vf, "comel")
    m = re.search(r"setpts=PTS-STARTPTS\+([\d.]+)/TB\[el0\]", vf)
    assert m, vf
    assert float(m.group(1)) == pytest.approx(a, abs=0.002)


def test_sem_corte_o_elemento_fica_onde_foi_pedido():
    _, vf, _ = montar(projeto([elemento(t0=2.0, t1=4.0)]), None)
    assert janelas(vf, "comel") == [(2.0, 4.0)]


# ------------------------------------------------- cena e B-roll, idem ----
def test_broll_entra_no_tempo_da_saida():
    q = projeto(cenas=[cena(t0=18.0, t1=19.5)])
    _, vf, _ = montar(q, BLOCOS, pngs={}, cenas_ok={"s1": Path("b.mp4")})
    (a, b), = janelas(vf, "combr")
    # a cena ganha a transicao (0,1s) de cada lado
    assert a == pytest.approx(13.542 - 0.1, abs=0.01)
    assert b <= DUR_SAIDA + 0.2, "B-roll agendado depois do fim do arquivo"


def test_cena_atras_da_pessoa_entra_no_tempo_da_saida():
    q = projeto(cenas=[cena(id="s1", modo="atras", t0=14.0, t1=16.0)])
    q["fundo"] = {"modo": "cor", "cor": "101014"}
    # cena ATRAS so existe quando ha recorte: a exportacao sempre gera o
    # alfa neste caso (precisa_recorte em app.py), entao o teste tambem.
    _, vf, compondo = montar(q, BLOCOS, pngs={},
                             cenas_ok={"s1": Path("b.mp4")},
                             matte=Path("_alfa.mp4"))
    assert compondo
    (a, b), = janelas(vf, "bgc")
    esperado = tempo.fonte_para_saida(14.0, BLOCOS, DUR)
    assert a == pytest.approx(esperado - 0.1, abs=0.01)
    assert b <= DUR_SAIDA + 0.2


def test_cena_sem_arquivo_escolhido_e_ignorada_sem_erro():
    """O botao + cria a cena vazia de proposito: o arquivo vem depois."""
    q = projeto(cenas=[cena(arquivo=None)])
    _, vf, _ = montar(q, BLOCOS, pngs={}, cenas_ok={})
    assert janelas(vf, "combr") == []


# ---------------------------------------------- nada e descartado calado ----
def test_elemento_sem_desenho_falha_com_mensagem():
    q = projeto([elemento(icone=None)])
    with pytest.raises(RuntimeError) as e:
        montar(q, BLOCOS, pngs={})
    assert "elemento" in str(e.value).lower()
    assert "Elementos" in str(e.value), "a mensagem tem de dizer onde mexer"


def test_elemento_com_tempo_invertido_falha_com_mensagem():
    q = projeto([elemento(t0=5.0, t1=5.0)])
    with pytest.raises(RuntimeError) as e:
        montar(q, BLOCOS)
    assert "5.00" in str(e.value)


def test_elemento_dentro_de_silencio_removido_falha_com_mensagem():
    q = projeto([elemento(t0=5.9, t1=6.5)])
    with pytest.raises(RuntimeError) as e:
        montar(q, BLOCOS)
    assert "remove" in str(e.value)
    assert "silencios" in str(e.value), "tem de dizer como resolver"


def test_cena_com_arquivo_sumido_falha_com_mensagem():
    q = projeto(cenas=[cena(arquivo="sumiu.mp4")])
    with pytest.raises(RuntimeError) as e:
        montar(q, BLOCOS, pngs={}, cenas_ok={})
    assert "sumiu.mp4" in str(e.value)
    assert "Fundo" in str(e.value)


def test_cena_sem_id_ganha_um_em_vez_de_estourar_keyerror():
    """project.json antigo e preset chegam sem id; antes era KeyError cru."""
    c = cena(arquivo=None)
    c.pop("id")
    montar(projeto(cenas=[c]), BLOCOS, pngs={}, cenas_ok={})
    assert c["id"] == "cena0"



def test_fontsdir_absoluto_de_outro_disco_entra_escapado():
    """Programa no D:, projetos no C:: os.path.relpath nao existe entre
    discos e o export estourava ValueError (CI da v1.0.5, execucao #7).
    O caminho agora vai absoluto, com o dois-pontos escapado."""
    import grafo
    assert grafo.escapar_caminho(r"D:\VOX Videos\_fontes") == "'D\:/VOX Videos/_fontes'"
    assert grafo.escapar_caminho("C:/x/_fontes") == "'C\:/x/_fontes'"
