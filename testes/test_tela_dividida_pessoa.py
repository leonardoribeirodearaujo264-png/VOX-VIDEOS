"""Tela dividida com a pessoa EM CIMA (so quando o usuario pede) pelo caminho das ferramentas:
`posicionar` e `arranjo.encaixar`. O padrao (pessoa embaixo) nao pode mudar."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "testes"))

import arranjo  # noqa: E402
import divisao  # noqa: E402
import ferramentas  # noqa: E402

ROSTO_MEIO = [0.30, 0.28, 0.40, 0.26]          # rosto no meio da tela: acima da cabeca cabe um card pequeno
ROSTO_ALTO = [0.20, 0.10, 0.60, 0.40]          # rosto alto e grande: nada cabe acima, divide


def trilha(caixa, n=400):
    return {"amostras_por_s": 5.0, "caixas": [list(caixa)] * n, "cobertura": 1.0}


def contexto(caixa):
    gravado = []
    return {"rosto": lambda: trilha(caixa), "aplicar": lambda patch: gravado.append(patch), "_gravado": gravado}


def projeto(**extra):
    return {"formato": "9:16", "video": {"duracao": 35.36, "largura": 1080, "altura": 1920}, "divisoes": [],
            "legenda": {"ativa": False}, "elementos": [], "motion": [], "elementos3d": [], "cenas": [], **extra}


# --------------------------------------------------------------- arranjo ----
def test_encaixar_pessoa_cima_forca_a_divisao_mesmo_quando_o_card_cabe():
    quer = (0.5, 0.12)
    livre = arranjo.encaixar(*quer, tela=(1080, 1920), rosto=ROSTO_MEIO)
    assert livre["modo"] in ("livre", "reduzido") and "pessoa" not in livre            # padrao: cabe acima da cabeca
    r = arranjo.encaixar(*quer, tela=(1080, 1920), rosto=ROSTO_MEIO, pessoa="cima")
    assert r["modo"] == "tela_dividida" and r["pessoa"] == "cima" and r["regiao"] == "faixa_de_baixo"
    assert r["altura"] == divisao.altura_para(0.12, "cima")
    assert r["y"] > 1 - r["altura"] and r["y"] < 1 - divisao.SEGURA_BAIXO               # centro do card na faixa de baixo, dentro da area segura


def test_encaixar_cobrir_e_forcar_ganham_do_pedido_de_pessoa_em_cima():
    c = arranjo.encaixar(0.5, 0.12, tela=(1080, 1920), rosto=ROSTO_MEIO, cobrir=True, pessoa="cima")
    assert c["modo"] == "cobrir" and c["altura"] == 1.0 and "pessoa" not in c
    f = arranjo.encaixar(0.5, 0.12, tela=(1080, 1920), rosto=ROSTO_MEIO, forcar=True, preferido=(0.5, 0.2), pessoa="cima")
    assert f["modo"] == "forcado"


def test_encaixar_valores_que_nao_sao_cima_nao_mudam_nada():
    base = arranjo.encaixar(0.5, 0.12, tela=(1080, 1920), rosto=ROSTO_MEIO)
    for v in (None, "baixo", "CIMA", "up", True):
        assert arranjo.encaixar(0.5, 0.12, tela=(1080, 1920), rosto=ROSTO_MEIO, pessoa=v) == base


# ------------------------------------------------------------ posicionar ----
def test_posicionar_padrao_nao_muda_card_que_cabe_nao_divide():
    ctx, p = contexto(ROSTO_MEIO), projeto()
    r = ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.5, 0.12)
    assert r["modo"] in ("livre", "reduzido") and not ctx["_gravado"] and p["divisoes"] == []


def test_posicionar_padrao_rosto_alto_divide_com_a_pessoa_embaixo_como_sempre():
    ctx, p = contexto(ROSTO_ALTO), projeto()
    r = ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.8, 0.26)
    assert r["modo"] == "tela_dividida" and "pessoa" not in r
    d = p["divisoes"][0]
    assert "pessoa" not in d and r["y"] < d["altura"]                                   # elemento na faixa de CIMA
    assert "faixa de cima" in r["nota"] and "EM CIMA" not in r["nota"]


def test_posicionar_pessoa_cima_so_quando_pedida():
    ctx, p = contexto(ROSTO_MEIO), projeto()
    r = ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.5, 0.12, pessoa="cima")
    d = p["divisoes"][0]
    assert d["pessoa"] == "cima" and r["pessoa"] == "cima"
    assert 1 - d["altura"] < r["y"] < 1 - divisao.SEGURA_BAIXO                          # card na faixa de baixo, area segura
    assert "PESSOA EM CIMA" in r["nota"]
    assert d["y_pct_legenda"] is not None and d["oy"] is not None
    # a conferencia: o rosto, no quadro de saida, esta inteiro na faixa de cima e o card nao o cobre
    rosto_tela = divisao.rosto_na_tela(ROSTO_MEIO, d["altura"], None, "cima")
    assert rosto_tela is not None and rosto_tela[1] + rosto_tela[3] <= 1 - d["altura"] + 1e-9


def test_posicionar_camada_nova_no_trecho_com_pessoa_em_cima_herda_a_faixa_de_baixo():
    ctx, p = contexto(ROSTO_MEIO), projeto()
    ferramentas.posicionar(ctx, p, 2.0, 6.0, 0.5, 0.12, pessoa="cima")
    r2 = ferramentas.posicionar(ctx, p, 3.0, 5.0, 0.4, 0.10)                            # sem pedir de novo
    assert r2["modo"] == "tela_dividida" and r2["pessoa"] == "cima"
    assert len(p["divisoes"]) == 1 and p["divisoes"][0]["pessoa"] == "cima"
    assert 1 - p["divisoes"][0]["altura"] < r2["y"] < 1 - divisao.SEGURA_BAIXO


def test_posicionar_fora_do_trecho_com_pessoa_em_cima_volta_ao_padrao():
    ctx, p = contexto(ROSTO_MEIO), projeto()
    ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.5, 0.12, pessoa="cima")
    r = ferramentas.posicionar(ctx, p, 12.0, 15.0, 0.5, 0.12)
    assert r["modo"] in ("livre", "reduzido") and len(p["divisoes"]) == 1


def test_posicionar_pedir_baixo_onde_ja_ha_pessoa_em_cima_e_erro_claro():
    ctx, p = contexto(ROSTO_MEIO), projeto()
    ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.5, 0.12, pessoa="cima")
    antes = [dict(d) for d in p["divisoes"]]
    with pytest.raises(ferramentas.ErroFerramenta, match="pessoa em cima"):
        ferramentas.posicionar(ctx, p, 3.0, 4.0, 0.5, 0.12, pessoa="baixo")
    assert p["divisoes"] == antes


def test_posicionar_pedir_cima_onde_ja_ha_pessoa_embaixo_e_erro_claro():
    ctx, p = contexto(ROSTO_ALTO), projeto()
    ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.8, 0.26)                                 # divide, pessoa embaixo
    with pytest.raises(ferramentas.ErroFerramenta, match="pessoa embaixo"):
        ferramentas.posicionar(ctx, p, 3.0, 4.0, 0.5, 0.12, pessoa="cima")


def test_ferramentas_oferecem_o_argumento_pessoa_so_com_baixo_e_cima():
    achou = 0
    for f in ferramentas.catalogo() if hasattr(ferramentas, "catalogo") else ferramentas.FERRAMENTAS:
        props = (f.get("args") or {}).get("properties") or {}
        if "pessoa" in props:
            achou += 1
            assert props["pessoa"]["enum"] == ["baixo", "cima"]
            assert "so quando o usuario" in props["pessoa"]["description"].lower().replace("só", "so")
    assert achou >= 2                                                                   # adicionar_elemento e adicionar_motion


# ----------------------------------------------------- achados da revisao ----
def test_icone_pedido_com_a_pessoa_em_cima_fica_na_faixa_de_baixo_dentro_da_area_segura(tmp_path):
    from test_nada_no_rosto import Ctx
    ctx = Ctx(tmp_path)
    d = ctx.como_dict()
    resumo, _ = ferramentas.executar("adicionar_elemento", {"icone": "gavel", "t0": 1, "t1": 4, "pessoa": "cima"}, d)
    dv = ctx.p["divisoes"][0]
    e = ctx.p["elementos"][0]
    assert dv["pessoa"] == "cima" and e.get("divisao") == dv["id"] and "PESSOA EM CIMA" in resumo
    meia = e["tamanho"] / 1920 / 2
    assert e["y"] - meia >= 1 - dv["altura"] - 1e-6                    # dentro da faixa de baixo
    assert e["y"] + meia <= 1 - divisao.SEGURA_BAIXO + 1e-6            # e nunca sob a interface do app


def test_icone_grande_demais_para_a_faixa_de_baixo_e_recusado_com_a_saida_clara(tmp_path):
    from test_nada_no_rosto import Ctx
    ctx = Ctx(tmp_path)
    d = ctx.como_dict()
    with pytest.raises(ferramentas.ErroFerramenta, match="nao cabe na faixa de baixo"):
        ferramentas.executar("adicionar_elemento", {"icone": "gavel", "t0": 1, "t1": 4, "tamanho": 500, "pessoa": "cima"}, d)
    assert not ctx.p.get("elementos")                                    # nada foi gravado


def test_pessoa_com_valor_invalido_e_erro_nao_silencio():
    ctx, p = contexto(ROSTO_MEIO), projeto()
    for ruim in ("Cima", "top", True, 1):
        with pytest.raises(ferramentas.ErroFerramenta, match="baixo"):
            ferramentas.posicionar(ctx, p, 2.0, 5.0, 0.5, 0.12, pessoa=ruim)
    assert p["divisoes"] == []


def test_trecho_que_cruza_divisoes_de_lados_diferentes_e_erro_claro():
    import pytest as _pt
    divs, _ = divisao.criar_ou_juntar([], 2.0, 4.0, 0.4)                          # embaixo
    divs, _ = divisao.criar_ou_juntar(divs, 6.0, 8.0, 0.4, pessoa="cima")         # em cima
    with _pt.raises(ValueError, match="lados diferentes"):
        divisao.criar_ou_juntar(divs, 3.0, 7.0, 0.4)
    # as divisoes nao foram alteradas pela tentativa
    assert [(d["t0"], d["t1"]) for d in divs] == [(2.0, 4.0), (6.0, 8.0)]


def test_legenda_de_duas_linhas_nunca_cobre_o_rosto_com_a_pessoa_em_cima():
    """Varredura: rostos de 10 a 35 % da altura, em varias posicoes e faixas. O bloco da legenda (2 linhas)
    termina no `pe` e sobe 0,11 (valor fixo no teste, independente do codigo): nunca pode cruzar a caixa do rosto."""
    ruins = []
    for altura in (0.35, 0.40, 0.45, 0.50):
        for fy in (0.05, 0.10, 0.20, 0.30, 0.40, 0.50):
            for fh in (0.10, 0.15, 0.20, 0.25, 0.30, 0.35):
                rosto = [0.30, fy, 0.40, fh]
                e = divisao.enquadramento(altura, rosto, "cima")
                r = divisao.rosto_na_tela(rosto, altura, e, "cima")
                if r is None:
                    continue
                pe = divisao.y_pct_legenda(altura, rosto, e, "cima") / 100
                if r[1] < pe and r[1] + r[3] > pe - 0.11 and pe < 1 - altura + 1e-9:
                    ruins.append((altura, fy, fh, pe, r))
    assert not ruins, ruins[:3]


def test_relatorio_do_quadro_diz_de_que_lado_esta_a_pessoa():
    import camadas
    p = projeto(divisoes=[{"id": "dv1", "t0": 1.0, "t1": 4.0, "altura": 0.4, "oy": 0.1, "pessoa": "cima"},
                          {"id": "dv2", "t0": 6.0, "t1": 9.0, "altura": 0.4, "oy": 0.1}])
    ctx = contexto(ROSTO_MEIO)
    assert camadas.relatorio_quadro(p, ctx, 2.0)["tela_dividida"]["pessoa"] == "cima"
    assert camadas.relatorio_quadro(p, ctx, 7.0)["tela_dividida"]["pessoa"] == "baixo"
