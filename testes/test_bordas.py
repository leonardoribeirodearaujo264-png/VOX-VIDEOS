"""Bordas das palavras pela energia (motor/bordas.py).

Envelope sintetico de 10 ms: -70 dB de silencio, -20 dB onde ha voz. Cada
teste diz onde a voz ESTA e onde o whisper MARCOU, e confere para onde a borda
vai.

    python -m pytest testes/test_bordas.py -q
"""

from __future__ import annotations

import numpy as np
import pytest

import bordas


def env(voz: list[tuple[float, float]], total_s: float = 3.0) -> np.ndarray:
    e = np.full(int(total_s / 0.01), -70.0, np.float32)
    for a, b in voz:
        e[int(round(a / 0.01)):int(round(b / 0.01))] = -20.0
    return e


def palavra(texto, ini, fim):
    return {"type": "word", "text": texto, "start": ini, "end": fim}


def test_inicio_marcado_antes_da_voz_vai_para_onde_a_voz_comeca():
    """O caso do "Oi": o whisper marcou 0,00 s; a voz so comeca em 0,50 s."""
    ws = [palavra("Oi", 0.0, 0.9)]
    r = bordas.refinar_por_energia(ws, env([(0.5, 0.9), (1.5, 2.0)]))
    assert ws[0]["start"] == pytest.approx(0.48, abs=0.03)
    assert ws[0]["start_whisper"] == 0.0                      # o valor do whisper fica guardado
    assert r["bordas_ajustadas"] >= 1


def test_palavra_depois_de_pausa_nao_comeca_dentro_do_silencio():
    ws = [palavra("Oi", 0.5, 0.9), palavra("tudo", 1.4, 2.0)]
    bordas.refinar_por_energia(ws, env([(0.5, 0.9), (1.5, 2.0)]))
    assert ws[1]["start"] == pytest.approx(1.48, abs=0.03)    # voz em 1,50 s
    assert ws[0]["start"] == pytest.approx(0.5, abs=0.03)     # ja estava certa: nao muda


def test_fim_marcado_antes_da_cauda_e_estendido():
    ws = [palavra("fim", 1.5, 1.85)]                           # voz vai ate 2,00 s
    bordas.refinar_por_energia(ws, env([(1.5, 2.0)]))
    assert 1.99 <= ws[0]["end"] <= 2.06
    assert ws[0]["end_whisper"] == 1.85


def test_fim_marcado_dentro_do_silencio_e_encolhido():
    ws = [palavra("a", 0.5, 1.3), palavra("b", 2.0, 2.4)]      # voz de "a" acaba em 0,9
    bordas.refinar_por_energia(ws, env([(0.5, 0.9), (2.0, 2.4)]))
    assert ws[0]["end"] == pytest.approx(0.93, abs=0.04)


def test_palavra_ja_alinhada_nao_e_mexida():
    ws = [palavra("a", 0.5, 0.9), palavra("b", 1.5, 2.0)]
    antes = [dict(w) for w in ws]
    r = bordas.refinar_por_energia(ws, env([(0.5, 0.9), (1.5, 2.0)]))
    assert r["bordas_ajustadas"] == 0
    assert ws == antes


def test_nunca_inverte_nem_sobrepoe_a_vizinha():
    ws = [palavra("a", 0.0, 0.9), palavra("b", 0.95, 1.2), palavra("c", 1.25, 2.0)]
    bordas.refinar_por_energia(ws, env([(0.5, 0.9), (1.0, 1.2), (1.5, 2.0)]))
    for w in ws:
        assert w["start"] <= w["end"]
    for a, b in zip(ws, ws[1:]):
        assert b["start"] >= a["end"] - 1e-6                   # nunca sobrepoe


def test_sem_envelope_ou_sem_palavras_nao_faz_nada():
    ws = [palavra("a", 0.0, 0.5)]
    assert bordas.refinar_por_energia(ws, np.zeros(0, np.float32))["bordas_ajustadas"] == 0
    assert bordas.refinar_por_energia([], env([(0.5, 0.9)]))["bordas_ajustadas"] == 0
    assert ws == [palavra("a", 0.0, 0.5)]


def test_so_palavras_entram_na_conta():
    itens = [{"type": "spacing", "text": " ", "start": 0.9, "end": 1.4},
             palavra("Oi", 0.0, 0.9)]
    bordas.refinar_por_energia(itens, env([(0.5, 0.9)]))
    assert itens[0] == {"type": "spacing", "text": " ", "start": 0.9, "end": 1.4}
    assert itens[1]["start"] == pytest.approx(0.48, abs=0.03)


def test_palavra_alem_do_fim_do_audio_nao_e_mexida():
    """O whisper as vezes passa do fim do audio. Sem envelope ali, ajustar
    seria inventar: a borda ia parar perto do fim do envelope (2,96 s para uma
    palavra em 5,00-5,30 s)."""
    ws = [palavra("fim", 5.0, 5.3)]
    r = bordas.refinar_por_energia(ws, env([(2.5, 3.0)], total_s=3.0))     # voz ate o ultimo instante
    assert ws == [palavra("fim", 5.0, 5.3)]
    assert r["bordas_ajustadas"] == 0


def test_envelope_rms_dos_10_ms():
    sr = 16000
    y = np.concatenate([np.zeros(sr // 2), 0.5 * np.sin(2 * np.pi * 440 * np.arange(sr // 2) / sr)]).astype(np.float32)
    e = bordas.envelope_rms_db(y, sr)
    assert len(e) == 100
    assert e[:45].max() < -100 and e[55:].min() > -12          # RMS de 0,5*sin = 0,354 = -9 dB


# ---- palavras CURTAS: nao entram no ramo "palavra longa demais" ----------
def test_palavra_curta_com_inicio_no_silencio_avanca_ate_a_voz():
    ws = [palavra("ai", 0.35, 0.70)]                            # 0,35 s: palavra curta
    bordas.refinar_por_energia(ws, env([(0.5, 0.9), (1.5, 2.0)]))
    assert ws[0]["start"] == pytest.approx(0.48, abs=0.03)


def test_palavra_curta_com_voz_antes_do_inicio_recua_ate_a_voz():
    ws = [palavra("ai", 0.62, 0.90)]                            # voz ja soa desde 0,50 s
    bordas.refinar_por_energia(ws, env([(0.5, 0.9), (1.5, 2.0)]))
    assert ws[0]["start"] == pytest.approx(0.48, abs=0.03)
    assert ws[0]["start_whisper"] == 0.62


def test_palavra_curta_com_fim_no_silencio_encolhe_ate_a_voz():
    ws = [palavra("ai", 0.50, 0.85), palavra("b", 2.0, 2.3)]    # voz de "ai" acaba em 0,70
    bordas.refinar_por_energia(ws, env([(0.5, 0.7), (2.0, 2.3)]))
    assert ws[0]["end"] == pytest.approx(0.73, abs=0.04)


def test_palavra_curta_com_fim_antes_da_cauda_estende():
    ws = [palavra("ai", 0.50, 0.62), palavra("b", 2.0, 2.3)]    # voz de "ai" vai ate 0,80
    bordas.refinar_por_energia(ws, env([(0.5, 0.8), (2.0, 2.3)]))
    assert ws[0]["end"] == pytest.approx(0.83, abs=0.04)


def test_nunca_deixa_uma_palavra_comecar_antes_de_a_anterior_acabar():
    """O whisper as vezes entrega sobreposicao (2 em 79 palavras no arquivo
    medido); a saida do refinamento tem de sair em ordem."""
    ws = [palavra("ter", 1.0, 1.60), palavra("acesso", 1.30, 2.0)]      # entrada ja sobreposta
    bordas.refinar_por_energia(ws, env([(1.0, 1.25), (1.35, 2.0)]))
    assert ws[0]["end"] <= ws[1]["start"] + 1e-6
    assert ws[0]["start"] <= ws[0]["end"] and ws[1]["start"] <= ws[1]["end"]


def test_a_transcricao_refina_depois_de_juntar_e_pode_ser_desligada():
    """Sem whisper nos testes: confere a ligacao no codigo. O refinamento roda
    sobre as palavras ja juntadas (e o `juntar` recalcula o espacamento), usa o
    WAV que a transcricao ja extraiu e tem a chave VOX_BORDAS_ENERGIA=0."""
    from pathlib import Path
    fonte = (Path(__file__).resolve().parent.parent / "motor" / "transcribe_local.py").read_text(encoding="utf-8")
    assert "bordas.envelope_do_wav(wav)" in fonte
    assert "bordas.refinar_por_energia(soltas, envelope)" in fonte
    assert fonte.index("bordas.refinar_por_energia(") > fonte.index("payload = juntar(")
    assert 'VOX_BORDAS_ENERGIA' in fonte
    assert "refinado_por_energia" in fonte                       # o resultado (ou o erro) fica no arquivo


def test_pausa_dentro_da_palavra_nao_come_a_primeira_silaba():
    """Caso do Codex: "casa" em 0,50-1,00 s; a voz soa em 0,50-0,65, para, e
    volta em 0,77-1,00. O ramo da palavra longa tratava a pausa de dentro como
    a pausa que o whisper engoliu e levava o inicio para 0,76 s."""
    ws = [palavra("casa", 0.50, 1.00)]
    bordas.refinar_por_energia(ws, env([(0.5, 0.65), (0.77, 1.0)]))
    assert ws[0]["start"] == pytest.approx(0.50, abs=0.03)
    assert "start_whisper" not in ws[0]


def test_pausa_engolida_de_verdade_continua_sendo_corrigida():
    """O contrario: 0,5 s de silencio no comeco da janela (nenhuma voz antes da
    subida) -- o inicio avanca, como no caso do "Oi"."""
    ws = [palavra("Oi", 0.0, 0.9)]
    bordas.refinar_por_energia(ws, env([(0.5, 0.9)]))
    assert ws[0]["start"] == pytest.approx(0.48, abs=0.03)


# ---- audio ruim (revisao): o refinamento nao pode piorar o que esta certo ----
def test_ruido_de_fundo_constante_nao_move_palavras_ja_alinhadas():
    e = env([(0.5, 0.9), (1.5, 2.0)])
    e[e < -60] = -38.0                                         # piso de ruido alto e constante
    ws = [palavra("a", 0.5, 0.9), palavra("b", 1.5, 2.0)]
    antes = [dict(w) for w in ws]
    bordas.refinar_por_energia(ws, e)
    assert ws == antes


def test_fala_sem_pausa_nao_mexe_nas_bordas_entre_palavras():
    """Palavras coladas (sem pausa de 100 ms) nao tem borda 'vizinha a pausa'."""
    ws = [palavra("a", 0.50, 0.80), palavra("b", 0.80, 1.10), palavra("c", 1.10, 1.50)]
    antes = [dict(w) for w in ws]
    bordas.refinar_por_energia(ws, env([(0.5, 1.5)]))
    for w, a in zip(ws[1:], antes[1:]):
        assert w["start"] == a["start"]
    for w, a in zip(ws[:-1], antes[:-1]):
        assert w["end"] == a["end"]


def test_o_limiar_reportado_e_o_que_decidiu():
    ws = [palavra("Oi", 0.0, 0.9)]
    r = bordas.refinar_por_energia(ws, env([(0.5, 0.9)]))
    assert -70.0 < r["limiar_db"] < -20.0
