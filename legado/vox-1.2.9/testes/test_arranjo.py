"""Layout inteligente: os mesmos casos do gemeo em JS (casos/arranjo.json),
mais o teste "nada no rosto" e a trilha de rosto.

    python -m pytest testes/test_arranjo.py -q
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
import rosto  # noqa: E402

CASOS = json.loads((RAIZ / "casos" / "arranjo.json").read_text(encoding="utf-8"))["casos"]


def _ids(cs):
    return [c["nome"][:50] for c in cs]


@pytest.mark.parametrize("c", CASOS, ids=_ids(CASOS))
def test_caso_compartilhado(c):
    r = arranjo.encaixar(c["quer"][0], c["quer"][1], tela=c["tela"], rosto=c["rosto"],
                         legenda=c["legenda"], ocupadas=c["ocupadas"], cobrir=bool(c.get("cobrir")))
    for k, v in c["espera"].items():
        if isinstance(v, (int, float)):
            assert abs(r[k] - v) < 0.02, (k, r)
        else:
            assert r[k] == v, (k, r)
    # na frente (livre/reduzido) nada toca o rosto nem a legenda; na tela
    # dividida a pessoa vai para a faixa de baixo (motor/divisao.py)
    if r["modo"] in ("livre", "reduzido"):
        w, h = c["quer"][0] * r["escala"], c["quer"][1] * r["escala"]
        caixa = [r["x"] - w / 2, r["y"] - h / 2, w, h]
        rost = c["rosto"] or arranjo.ROSTO_SUPOSTO
        assert not arranjo.cobre_rosto(caixa, rost), ("tapou o rosto", caixa, rost)
        if c["legenda"]:
            assert not arranjo.cruza(caixa, c["legenda"]), ("tapou a legenda", caixa)
        for o in c["ocupadas"]:
            assert not arranjo.cruza(caixa, o), ("sobrepos outro", caixa, o)
        fmt = arranjo.formato_de(*c["tela"])
        assert caixa[1] >= arranjo.SEGURA_TOPO[fmt] - 1e-6
        assert caixa[1] + caixa[3] <= 1 - arranjo.SEGURA_BASE[fmt] + 1e-6


def test_preferido_vale_quando_livre_e_e_movido_quando_tapa_o_rosto():
    tela = [1080, 1920]
    rosto_ = [0.30, 0.28, 0.40, 0.26]
    r = arranjo.encaixar(0.2, 0.1, tela=tela, rosto=rosto_, preferido=(0.5, 0.15))
    assert (r["x"], r["y"], r["regiao"]) == (0.5, 0.15, "preferido")
    r = arranjo.encaixar(0.2, 0.1, tela=tela, rosto=rosto_, preferido=(0.5, 0.40))
    assert r["regiao"] != "preferido" and not arranjo.cobre_rosto(
        [r["x"] - 0.1, r["y"] - 0.05, 0.2, 0.1], rosto_)
    # a pessoa mandou: fica onde pediu, marcado como forcado
    r = arranjo.encaixar(0.2, 0.1, tela=tela, rosto=rosto_, preferido=(0.5, 0.40), forcar=True)
    assert r["modo"] == "forcado" and (r["x"], r["y"]) == (0.5, 0.40)


def test_caixa_da_legenda_segue_o_preset():
    c = arranjo.caixa_legenda({"tamanho": 82, "y_pct": 73, "margem_lateral_pct": 6.3}, [1080, 1920])
    assert c[0] == pytest.approx(0.063) and c[2] == pytest.approx(0.874)
    assert c[1] + c[3] == pytest.approx(0.73, abs=1e-3)
    assert arranjo.caixa_legenda(None, [1080, 1920]) is None


# ============================================================== rosto =======
def _trilha(caixas, fps=5.0):
    return rosto.preencher({"amostras_por_s": fps,
                            "amostras": [[i / fps] + (list(c) + [0.9] if c else [None])
                                         for i, c in enumerate(caixas)]})


def test_preencher_interpola_buracos_curtos_e_respeita_os_longos():
    a = [0.3, 0.3, 0.4, 0.3]; b = [0.5, 0.3, 0.4, 0.3]
    t = _trilha([a, None, None, b])                       # 2 amostras sem rosto (0,4 s)
    assert t["caixas"][1][0] == pytest.approx(0.3667, abs=1e-3)
    assert t["caixas"][2][0] == pytest.approx(0.4333, abs=1e-3)
    t = _trilha([a] + [None] * 8 + [b])                   # 1,6 s sem rosto: fica None
    assert t["caixas"][4] is None
    t = _trilha([None, None, a])                          # comeco sem rosto: copia o proximo
    assert t["caixas"][0] == a


def test_caixa_em_e_uniao():
    a = [0.3, 0.3, 0.4, 0.3]; b = [0.5, 0.3, 0.4, 0.3]
    t = _trilha([a, b, b, b])
    assert rosto.caixa_em(t, 0.1)[0] == pytest.approx(0.4)
    assert rosto.caixa_em(t, 9.0) == b
    u = rosto.uniao(t, 0.0, 0.6, margem=0.0)
    assert u == [0.3, 0.3, 0.6, 0.3]
    u = rosto.uniao(t, 0.0, 0.6, margem=0.05)
    assert u[0] == pytest.approx(0.25) and u[2] == pytest.approx(0.70)
    assert rosto.uniao(_trilha([None, None]), 0, 1) is None
    assert rosto.caixa_em(None, 1.0) is None


def test_medir_amostra_o_video_e_usa_o_detector_injetado(tmp_path):
    """Video sintetico de 2 s; o detector e um duble que 'acha' um rosto que
    anda para a direita. O que se prova: amostragem a 5/s, escala do quadro,
    normalizacao e cache."""
    import subprocess
    import caminhos
    v = tmp_path / "v.mp4"
    subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=gray:s=360x640:r=25:d=2", "-pix_fmt", "yuv420p", str(v)], check=True)
    vistos = []

    def detectar(q):
        h, w = q.shape[:2]
        vistos.append((w, h))
        i = len(vistos) - 1
        return [0.2 + 0.01 * i, 0.3, 0.3, 0.2, 0.95]
    cache = tmp_path / "rosto.json"
    t = rosto.trilha(v, 360, 640, 2.0, cache=cache, detectar=detectar)
    assert 9 <= len(t["caixas"]) <= 11                   # 2 s a 5/s
    assert vistos[0] == (rosto.LARGURA_ANALISE, int(round(rosto.LARGURA_ANALISE * 640 / 360)))
    assert t["caixas"][3][0] == pytest.approx(0.23)
    assert t["cobertura"] == 1.0
    # cache: a segunda chamada nao detecta de novo
    n = len(vistos)
    t2 = rosto.trilha(v, 360, 640, 2.0, cache=cache, detectar=detectar)
    assert len(vistos) == n and t2["caixas"] == t["caixas"]


def test_detector_real_carrega_o_modelo_entregue():
    """O YuNet (OpenCV Zoo, MIT) viaja em _modelos/rosto e abre no OpenCV
    embarcado. Sem isto o layout cairia no 'rosto suposto' em todo cliente."""
    assert rosto.MODELO.exists(), rosto.MODELO
    assert (rosto.MODELO.parent / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    d = rosto.detector(320, 568)
    assert d is not None


def test_sem_rosto_camada_atras_da_pessoa_pode_cruzar_o_rosto_mas_nao_a_legenda():
    rosto_ = [0.30, 0.28, 0.40, 0.26]
    legenda = [0.06, 0.68, 0.88, 0.12]
    r = arranjo.encaixar(0.2, 0.1, tela=(1080, 1920), rosto=rosto_, legenda=legenda,
                         preferido=(0.5, 0.40), sem_rosto=True)
    assert (r["x"], r["y"], r["regiao"], r["modo"]) == (0.5, 0.40, "preferido", "livre")
    r = arranjo.encaixar(0.2, 0.1, tela=(1080, 1920), rosto=rosto_, legenda=legenda,
                         preferido=(0.5, 0.72), sem_rosto=True)
    assert r["regiao"] != "preferido"
    # sem a opcao, o mesmo pedido em cima do rosto e movido
    r = arranjo.encaixar(0.2, 0.1, tela=(1080, 1920), rosto=rosto_, legenda=legenda, preferido=(0.5, 0.40))
    assert r["regiao"] != "preferido"


def test_tela_dividida_e_cobrir_sao_as_saidas_quando_nada_cabe_na_frente():
    """Decisao da cliente (2026-10-11): nada em cima do rosto. Elemento que nao
    cabe inteiro acima da cabeca vai para a TELA DIVIDIDA (nunca reduzido
    abaixo de 80%, nunca no terco de cima, nunca atras); `cobrir` so a pedido."""
    rosto_ = [0.08, 0.08, 0.84, 0.55]          # enquadramento fechado
    r = arranjo.encaixar(0.9, 0.26, tela=(1080, 1920), rosto=rosto_, legenda=[0.06, 0.66, 0.88, 0.14])
    assert r["modo"] == "tela_dividida" and r["altura"] == 0.36 and (r["x"], r["y"]) == (0.5, 0.18)
    assert r["escala"] == 1.0
    assert "sem_espaco" not in {c["espera"]["modo"] for c in CASOS}
    assert min(arranjo.PASSOS_ESCALA) >= 0.8
    r = arranjo.encaixar(0.9, 0.26, tela=(1080, 1920), rosto=rosto_, cobrir=True)
    assert r["modo"] == "cobrir" and r["altura"] == 1.0
    # pequeno ainda pode ir para o lado; grande, nao
    r = arranjo.encaixar(0.2, 0.1, tela=(1080, 1920), rosto=[0.3, 0.05, 0.4, 0.3])
    assert r["regiao"] == "lado"
    r = arranjo.encaixar(0.6, 0.2, tela=(1080, 1920), rosto=[0.3, 0.05, 0.4, 0.3])
    assert r["modo"] == "tela_dividida"
