"""Tela dividida com a pessoa EM CIMA (so quando o usuario pede) pelo caminho das ferramentas:
`posicionar` e `arranjo.encaixar`. O padrao (pessoa embaixo) nao pode mudar."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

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
