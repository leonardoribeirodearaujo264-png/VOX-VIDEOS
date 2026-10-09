"""Fade nas emendas de corte, no audio do export.

    python -m pytest testes/test_audio_emendas.py -q

O `aselect` cola os trechos sem transicao: a onda salta de um valor para
outro e o ouvido registra um ESTALO. O envelope de volume troca o degrau por
uma rampa curta. O preview faz o mesmo, com o mesmo numero (Preview.jsx,
FADE_EMENDA_MS) -- e o que mantem os dois iguais.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import motor  # noqa: E402

BLOCOS = [[0.0, 14.1], [14.6, 22.7], [23.0, 34.9]]


def test_sem_cortes_nao_ha_envelope():
    """Sem emenda nao ha estalo: nao mexer no ganho e o certo."""
    assert motor.envelope_emendas(None) is None
    assert motor.envelope_emendas([]) is None


def test_envelope_cobre_todas_as_emendas_em_tempo_de_saida():
    e = motor.envelope_emendas(BLOCOS)
    assert e is not None
    tempos = sorted(float(x) for x in re.findall(r"abs\(t-([0-9.]+)\)", e))
    # 0 (comeco), 14.1 e 22.2 (juntas), 34.1 (fim) -- em tempo de SAIDA,
    # que e o que vale depois do aselect/asetpts
    assert tempos == pytest.approx([0.0, 14.1, 22.2, 34.1], abs=1e-6)


def test_o_fade_usa_a_constante_compartilhada():
    e = motor.envelope_emendas(BLOCOS)
    larguras = sorted({float(x) for x in re.findall(r"/([0-9.]+)\)", e)})
    assert len(larguras) == 1, "todas as emendas usam a mesma rampa"
    assert larguras[0] == pytest.approx(motor.FADE_EMENDA, abs=1e-9)


def test_preview_usa_o_mesmo_numero():
    """Se os dois lados divergirem, um estala e o outro nao."""
    jsx = (RAIZ / "frontend" / "src" / "componentes" / "Preview.jsx").read_text(
        encoding="utf-8")
    m = re.search(r"const FADE_EMENDA_MS = (\d+)", jsx)
    assert m, "Preview.jsx perdeu a constante FADE_EMENDA_MS"
    assert int(m.group(1)) == pytest.approx(motor.FADE_EMENDA * 1000, abs=0.5)




def test_ganho_zero_na_emenda_e_um_longe_dela():
    """Confere a matematica da expressao, avaliada em Python."""
    import math

    e = motor.envelope_emendas(BLOCOS)
    expr = re.search(r"volume='(.+)':eval=frame", e).group(1)

    def avaliar(t):
        return eval(expr.replace("min(", "min(").replace("abs(", "abs("),  # noqa: S307
                    {"min": min, "abs": abs, "t": t, "math": math})

    assert avaliar(14.1) == pytest.approx(0.0, abs=1e-9)   # na emenda
    assert avaliar(22.2) == pytest.approx(0.0, abs=1e-9)
    assert avaliar(7.0) == pytest.approx(1.0, abs=1e-9)    # longe
    assert avaliar(18.0) == pytest.approx(1.0, abs=1e-9)
    # na metade da rampa, meio ganho
    assert avaliar(14.1 + motor.FADE_EMENDA / 2) == pytest.approx(0.5, abs=1e-6)




# =========================== corte por amostra =============================
PROJETO = {"auto": {"normalizar": True},
           "video": {"duracao": 35.36, "audio_inicio": 0.181678}}
SR, FPS = 48000, 30


def test_soma_das_amostras_bate_com_os_quadros_do_video():
    """O criterio que fecha a conta: amostras == quadros x 1600."""
    import tempo
    faixas = tempo.amostras_mantidas(BLOCOS, 35.36, FPS, SR)
    quadros = tempo.duracao_saida_em_quadros(BLOCOS, 35.36, FPS)
    assert sum(b - a for a, b in faixas) == quadros * (SR // FPS)
    assert sum(b - a for a, b in faixas) == 1636800


def test_corta_por_amostra_e_nao_por_tempo():
    """`aselect` escolhe quadros de audio (~21ms) e perdia pedaco na emenda."""
    af = motor.filtro_audio(PROJETO, BLOCOS, FPS)
    assert "atrim=start_sample=" in af
    assert "aselect" not in af


def test_repoe_o_atraso_da_origem_antes_de_cortar():
    """Sem isto a fala sai adiantada em relacao a imagem -- medido: 182ms."""
    af = motor.filtro_audio(PROJETO, BLOCOS, FPS)
    i_delay = af.index("adelay=")
    i_trim = af.index("atrim=")
    assert i_delay < i_trim, "o atraso tem de ser reposto ANTES do corte"
    assert "adelay=181.678" in af


def test_origem_sem_atraso_nao_ganha_adelay():
    p = {"auto": {}, "video": {"duracao": 35.36, "audio_inicio": 0.0}}
    assert "adelay" not in motor.filtro_audio(p, BLOCOS, FPS)


def test_as_faixas_sao_as_mesmas_do_video():
    import tempo
    af = motor.filtro_audio(PROJETO, BLOCOS, FPS)
    amostras = tempo.amostras_mantidas(BLOCOS, 35.36, FPS, SR)
    for a, b in amostras:
        assert "start_sample=%d:end_sample=%d" % (a, b) in af


def test_a_ordem_dos_filtros_preserva_o_fade():
    """loudnorm depois do volume: antes, a normalizacao desfaria a rampa."""
    af = motor.filtro_audio(PROJETO, BLOCOS, FPS)
    assert af.index("concat=") < af.index("volume=") < af.index("loudnorm")


def test_apad_e_protecao_nao_correcao():
    """A soma ja bate; o apad so impede que um filtro adiante encurte."""
    af = motor.filtro_audio(PROJETO, BLOCOS, FPS)
    assert af.rstrip().endswith("apad[a]")


def test_sem_corte_a_cadeia_fica_linear():
    af = motor.filtro_audio(PROJETO, None, FPS)
    assert ";" not in af and "asplit" not in af and "apad" not in af
