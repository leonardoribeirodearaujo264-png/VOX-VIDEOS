"""Tela dividida (motor/divisao.py), os mesmos casos do gemeo em JS."""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))

import divisao  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "divisao.json").read_text(encoding="utf-8"))["casos"]


def test_casos_batem_com_o_arquivo_compartilhado():
    gerados = {c["nome"]: c for c in divisao.casos()}
    assert {c["nome"] for c in CASOS} == set(gerados)
    for c in CASOS:
        assert c["espera"] == gerados[c["nome"]]["espera"], c["nome"]


def test_enquadramento_centra_o_rosto_na_faixa_de_baixo_e_a_legenda_fica_na_divisa():
    rosto = [0.30, 0.20, 0.40, 0.30]              # centro y 0.35
    e = divisao.enquadramento(0.40, rosto)
    assert e["hb"] == 0.6 and e["oy"] == 0.05      # janela 0.05..0.65 centrada no rosto
    r = divisao.rosto_na_tela(rosto, 0.40, e)
    assert r[1] == 0.55 and r[3] == 0.30            # rosto inteiro, abaixo da divisa
    y = divisao.y_pct_legenda(0.40, rosto, e)
    assert 42.0 <= y <= 47.5 and y / 100 < r[1]     # entre a divisa e a testa
    # rosto que ja esta embaixo: a janela nao passa do fim do quadro
    e2 = divisao.enquadramento(0.40, [0.3, 0.6, 0.4, 0.35])
    assert e2["oy"] == 0.4
    # cobrir: a pessoa some e a legenda vai para baixo
    assert divisao.enquadramento(1.0, rosto)["hb"] == 0 and divisao.rosto_na_tela(rosto, 1.0) is None
    assert divisao.y_pct_legenda(1.0, rosto) == 78.0


def test_criar_ou_juntar_e_podar():
    divs, d = divisao.criar_ou_juntar([], 2.0, 5.0, 0.4, cor="112233")
    assert d["id"] == "dv1" and d["cor"] == "112233" and len(divs) == 1
    divs, d2 = divisao.criar_ou_juntar(divs, 4.0, 8.0, 0.5)
    assert d2["id"] == "dv1" and d2["t0"] == 2.0 and d2["t1"] == 8.0 and d2["altura"] == 0.5
    divs, d3 = divisao.criar_ou_juntar(divs, 10.0, 12.0, 0.3)
    assert d3["id"] == "dv2" and d3["altura"] == 0.35
    p = {"divisoes": divs, "motion": [{"id": "mo1", "divisao": "dv2"}], "elementos": []}
    assert [x["id"] for x in divisao.podar(p)] == ["dv2"]
    p["motion"][0]["divisao"] = "dv1"; p["elementos"].append({"id": "e1", "divisao": "dv2"})
    assert divisao.podar(p) is None
    assert divisao.em(divs, 3.0)["id"] == "dv1" and divisao.em(divs, 9.0) is None


def test_fontes_da_faixa_tem_duracao_e_o_overlay_termina_com_o_video():
    """12/10/2026: a fonte `color` da faixa e infinita; sem `d=` o video de
    saida nunca terminava e a exportacao de 35 s passou de 37 min (medido:
    frame 8403 aos 4m40s de saida). Com `d=` e `shortest=1` a replay do
    mesmo filtergraph acabou em 18,8 s."""
    import dividir
    divs = [{"id": "d1", "t0": 5.78, "t1": 10.0, "altura": 0.5, "cor": "0B0B0F", "oy": 0.1}]
    _, partes = dividir.filtros_pessoa("pessoa_src", "pessoa_div", divs, [[0, 35.36]], 1080, 1920, 30.0,
                                       35.36, "dvp", cor_faixa="cor", fundir=False)
    texto = ";".join(partes)
    assert "color=c=0x0B0B0F:s=1080x960:r=30.0:d=36.360" in texto
    assert "overlay=0:0:shortest=1:" in texto
    _, partes = dividir.filtros_pessoa("alfa_src", "alfa_div", divs, [[0, 35.36]], 1080, 1920, 30.0,
                                       35.36, "dva", cor_faixa="black", fundir=False)
    assert "color=c=black:s=1080x960:r=30.0:d=36.360" in ";".join(partes)
    _, partes = dividir.filtros_faixa("bg", "bgf", divs, [[0, 35.36]], 1080, 1920, 30.0, 35.36, "fx")
    texto = ";".join(partes)
    assert ":d=36.360" in texto and "shortest=1" in texto


# ------------------------------------------------------------- pessoa em cima ----
ROSTO = [0.30, 0.20, 0.40, 0.30]


def test_padrao_continua_pessoa_embaixo_e_sem_campo_novo():
    """Sem pedir, nada muda: o enquadramento nao ganha a chave `pessoa` e a divisao criada tambem nao."""
    assert "pessoa" not in divisao.enquadramento(0.40, ROSTO)
    divs, d = divisao.criar_ou_juntar([], 2.0, 5.0, 0.4)
    assert "pessoa" not in d
    divs, d = divisao.criar_ou_juntar([], 2.0, 5.0, 0.4, pessoa="baixo")     # "baixo" pedido: igual ao padrao
    assert "pessoa" not in d
    # so a string exata "cima" vira em cima
    for ruim in ("CIMA", "up", True, 1, ""):
        assert not divisao.eh_cima(ruim)
    assert divisao.enquadramento(0.40, ROSTO, "Cima") == divisao.enquadramento(0.40, ROSTO)


def test_pessoa_em_cima_o_rosto_fica_na_faixa_de_cima_e_a_legenda_na_divisa():
    e = divisao.enquadramento(0.40, ROSTO, "cima")
    assert e["pessoa"] == "cima" and e["hb"] == 0.6
    r = divisao.rosto_na_tela(ROSTO, 0.40, e, "cima")
    assert 0 <= r[1] and r[1] + r[3] <= e["hb"]                 # rosto inteiro dentro da faixa de cima
    y = divisao.y_pct_legenda(0.40, ROSTO, e, "cima") / 100
    assert r[1] + r[3] < y <= e["hb"]                           # legenda entre o queixo e a divisa
    assert y > e["hb"] - 0.05                                   # e logo acima da divisa


def test_pessoa_em_cima_o_card_fica_na_area_segura_de_baixo():
    for altura in (0.35, 0.40, 0.45, 0.50):
        x, y, w, h = divisao.caixa_elemento(altura, "cima")
        assert y >= (1 - altura)                                 # dentro da faixa de baixo
        assert y + h <= 1 - divisao.SEGURA_BAIXO + 1e-9          # nunca sob a interface do app
        cx, cy = divisao.centro_elemento(altura, "cima")
        assert abs(cy - (y + h / 2)) < 1e-4
    # a faixa pedida para um card de 0.15 ja o comporta
    a = divisao.altura_para(0.15, "cima")
    assert divisao.caixa_elemento(a, "cima")[3] >= 0.15 - 1e-9


def test_pessoa_em_cima_rosto_grande_a_legenda_desce_para_baixo_do_card_e_nunca_cobre_o_rosto():
    grande = [0.20, 0.10, 0.60, 0.50]
    e = divisao.enquadramento(0.50, grande, "cima")
    r = divisao.rosto_na_tela(grande, 0.50, e, "cima")
    y = divisao.y_pct_legenda(0.50, grande, e, "cima") / 100
    assert y == divisao.LEGENDA_SOB_O_CARD                       # sem espaco sobre o peito
    assert y - divisao.BLOCO_LEGENDA > r[1] + r[3]               # e o bloco nao cruza o rosto
    # cobrir tudo: a pessoa some, a legenda vai para baixo, como sempre
    assert divisao.y_pct_legenda(1.0, grande, None, "cima") == 78.0


def test_pessoa_em_cima_a_janela_fica_dentro_do_quadro():
    for rosto in ([0.3, 0.05, 0.4, 0.30], [0.3, 0.02, 0.4, 0.2], [0.3, 0.5, 0.4, 0.3], None):
        e = divisao.enquadramento(0.40, rosto, "cima")
        assert 0.0 <= e["oy"] <= 1 - e["hb"] + 1e-9


def test_criar_ou_juntar_em_cima():
    import pytest
    divs, d = divisao.criar_ou_juntar([], 2.0, 5.0, 0.4, pessoa="cima")
    assert d["pessoa"] == "cima"
    # sem dizer a orientacao, herda a da divisao que cruza o trecho
    divs, d2 = divisao.criar_ou_juntar(divs, 4.0, 8.0, 0.5)
    assert d2["id"] == d["id"] and d2["pessoa"] == "cima" and d2["t1"] == 8.0
    # pedir a orientacao igual tambem junta
    divs, d3 = divisao.criar_ou_juntar(divs, 7.0, 9.0, 0.4, pessoa="cima")
    assert d3["id"] == d["id"]
    # orientacao diferente no mesmo trecho: erro claro
    with pytest.raises(ValueError, match="pessoa em cima"):
        divisao.criar_ou_juntar(divs, 5.0, 6.0, 0.4, pessoa="baixo")
    divs_b, _ = divisao.criar_ou_juntar([], 2.0, 5.0, 0.4)
    with pytest.raises(ValueError, match="pessoa embaixo"):
        divisao.criar_ou_juntar(divs_b, 3.0, 4.0, 0.4, pessoa="cima")
    # trechos separados podem ter orientacoes diferentes
    divs, d4 = divisao.criar_ou_juntar(divs, 20.0, 22.0, 0.4)
    assert "pessoa" not in d4 and len(divs) == 2


def test_legenda_do_render_herda_a_orientacao():
    import dividir
    q = {"video": {"duracao": 35.36}, "divisoes": [
        {"id": "dv1", "t0": 1.0, "t1": 4.0, "altura": 0.40, "oy": 0.12, "pessoa": "cima"},
        {"id": "dv2", "t0": 6.0, "t1": 9.0, "altura": 0.40, "oy": 0.05}]}
    cima, baixo = dividir.divisoes_para_legenda(q, None)
    assert cima["y_pct"] == divisao.y_pct_legenda(0.40, None, {"altura": 0.4, "hb": 0.6, "oy": 0.12, "pessoa": "cima"})
    assert baixo["y_pct"] == divisao.y_pct_legenda(0.40, None, {"altura": 0.4, "hb": 0.6, "oy": 0.05})
    assert cima["y_pct"] != baixo["y_pct"]


def test_render_real_a_pessoa_em_cima_e_o_padrao_nao_mudou():
    """ffmpeg de verdade numa fonte sintetica com um 'rosto' branco: embaixo, a faixa do elemento
    esta em [0, altura] e o rosto em altura + (y - oy); em cima, a faixa esta em [1 - altura, 1]
    e o rosto em y - oy. Medido nos pixels do quadro."""
    import shutil
    import subprocess
    import dividir
    import pytest
    ff = shutil.which("ffmpeg") or str(RAIZ / "_ffmpeg" / "bin" / "ffmpeg.exe")
    if shutil.which("ffmpeg") is None and not Path(ff).exists():
        pytest.skip("ffmpeg nao encontrado")
    np = pytest.importorskip("numpy")
    L, A = 540, 960                                              # metade da resolucao: o teste fica rapido
    rosto = [0.30, 0.20, 0.40, 0.30]
    medido = {}
    for pessoa in (None, "cima"):
        altura = 0.40
        enq = divisao.enquadramento(altura, rosto, pessoa)
        div = {"id": "dv1", "t0": 1.0, "t1": 3.0, "altura": altura, "cor": "FF0000", "oy": enq["oy"],
               **({"pessoa": pessoa} if pessoa else {})}
        _, partes = dividir.filtros_pessoa("v0", "vout", [div], None, L, A, 30, 4.0, "t", cor_faixa="cor", fundir=False)
        fonte = ("color=c=0x404040:s=%dx%d:r=30:d=4,drawbox=x=%d:y=%d:w=%d:h=%d:color=white:t=fill"
                 % (L, A, int(rosto[0] * L), int(rosto[1] * A), int(rosto[2] * L), int(rosto[3] * A)))
        p = subprocess.run([ff, "-v", "error", "-y", "-filter_complex", fonte + "[v0];" + ";".join(partes), "-map", "[vout]",
                            "-ss", "2", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        assert p.returncode == 0, p.stderr.decode(errors="replace")[-300:]
        img = np.frombuffer(p.stdout, dtype=np.uint8).reshape(A, L, 3)
        vermelho = np.where((img[:, L // 2, 0] > 200) & (img[:, L // 2, 1] < 60))[0]
        branco = np.where(img[:, L // 2, :].min(axis=1) > 235)[0]
        medido[pessoa or "baixo"] = (vermelho.min() / A, (vermelho.max() + 1) / A, branco.min() / A, (branco.max() + 1) / A)
    vb, vc = medido["baixo"], medido["cima"]
    assert (vb[0], vb[1]) == (0.0, 0.4)                          # padrao: faixa em cima, como sempre
    assert vb[2] == pytest.approx(0.55, abs=0.003) and vb[3] == pytest.approx(0.85, abs=0.003)
    assert (vc[0], vc[1]) == (0.6, 1.0)                          # em cima: a faixa do elemento vai para baixo
    enq = divisao.enquadramento(0.40, rosto, "cima")
    esperado = divisao.rosto_na_tela(rosto, 0.40, enq, "cima")
    assert vc[2] == pytest.approx(esperado[1], abs=0.003) and vc[3] == pytest.approx(esperado[1] + esperado[3], abs=0.003)
    assert vc[3] < vc[0]                                         # o rosto esta inteiro acima da faixa do elemento


def test_faixa_sobre_o_fundo_e_alfa_seguem_a_orientacao():
    """filtros_faixa (pessoa em composicao com fundo trocado) e filtros_pessoa com faixa preta (o alfa do recorte)
    usam a MESMA posicao da faixa: embaixo do quadro com a pessoa em cima, no topo como sempre no padrao."""
    import dividir
    larg, alt = 1080, 1920
    ah = int(round(0.40 * alt / 2.0)) * 2
    for pessoa, y_faixa in ((None, 0), ("cima", alt - ah)):
        div = {"id": "d1", "t0": 5.0, "t1": 10.0, "altura": 0.40, "cor": "0B0B0F", "oy": 0.1, **({"pessoa": pessoa} if pessoa else {})}
        _, faixa = dividir.filtros_faixa("bg", "bgf", [div], [[0, 35.36]], larg, alt, 30.0, 35.36, "x")
        assert ("overlay=0:%d:shortest=1" % y_faixa) in ";".join(faixa)
        _, alfa = dividir.filtros_pessoa("a", "af", [div], [[0, 35.36]], larg, alt, 30.0, 35.36, "al", cor_faixa="black", fundir=False)
        txt = ";".join(alfa)
        assert ("overlay=0:%d:shortest=1" % y_faixa) in txt                                   # a faixa (preta) no mesmo lugar
        y_pessoa = 0 if pessoa else ah
        assert ("overlay=0:%d:enable" % y_pessoa) in txt                                        # e a pessoa no outro
        if pessoa:
            assert ("crop=%d:%d:0:" % (larg, alt - ah)) in txt                                   # janela sem fresta de 1 px
