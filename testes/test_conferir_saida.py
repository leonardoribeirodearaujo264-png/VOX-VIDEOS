"""Conferencia do arquivo exportado: duracao do video contra o planejado e
audio contra video. Nada conferia o MP4 depois do render, e `-shortest`
esconde um audio curto.

    python -m pytest testes/test_conferir_saida.py -q
"""

from __future__ import annotations

import subprocess

import caminhos
import motor


# ------------------------------------------------------------ a conta ----
def test_dentro_da_tolerancia_nao_avisa():
    assert motor.avaliar_duracoes(10.00, 10.02, 10.03, tol_s=0.08) == []


def test_video_mais_curto_que_o_planejado_avisa_em_quadros():
    msg = motor.avaliar_duracoes(9.50, 9.50, 10.00, tol_s=0.08, fps=30.0)
    assert len(msg) == 1
    assert "9,50" in msg[0] and "10,00" in msg[0] and "15 quadros" in msg[0]


def test_audio_curto_demais_avisa_quanto_falta():
    msg = motor.avaliar_duracoes(10.00, 9.60, 10.00, tol_s=0.08, tol_audio_s=0.12)
    assert any("áudio termina 0,40 s antes" in m for m in msg)


def test_audio_longo_demais_avisa():
    msg = motor.avaliar_duracoes(10.00, 10.50, 10.00, tol_s=0.08, tol_audio_s=0.12)
    assert any("áudio termina 0,50 s depois" in m for m in msg)


def test_sem_audio_ou_sem_duracao_nao_inventa_aviso():
    assert motor.avaliar_duracoes(10.0, None, 10.0) == []
    assert motor.avaliar_duracoes(None, None, 10.0) == []


# ------------------------------------------------- com um MP4 de verdade ----
def _mp4(pasta, video_s: float, audio_s: float):
    saida = pasta / "saida.mp4"
    cmd = [caminhos.ffmpeg_exe(), "-y", "-v", "error",
           "-f", "lavfi", "-i", "color=c=black:s=64x64:r=25:d=%s" % video_s,
           "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=%s" % audio_s,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(saida)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return saida


def test_mp4_correto_passa(tmp_path):
    f = _mp4(tmp_path, 2.0, 2.0)
    assert motor.conferir_duracao_saida(f, 2.0, 25.0) == []


def test_mp4_com_audio_curto_e_pego(tmp_path):
    f = _mp4(tmp_path, 2.0, 1.2)
    msg = motor.conferir_duracao_saida(f, 2.0, 25.0)
    assert any("áudio termina" in m and "antes" in m for m in msg)


def test_mp4_com_duracao_diferente_do_plano_e_pego(tmp_path):
    f = _mp4(tmp_path, 2.0, 2.0)
    msg = motor.conferir_duracao_saida(f, 2.6, 25.0)
    assert any("vídeo tem" in m for m in msg)


def test_arquivo_ilegivel_vira_aviso_nao_excecao(tmp_path):
    ruim = tmp_path / "ruim.mp4"
    ruim.write_bytes(b"nao e video")
    msg = motor.conferir_duracao_saida(ruim, 2.0, 25.0)
    assert msg and "não consegui" in msg[0]


# --------------------------------------------------- a rota de exportar ----
def test_a_rota_confere_a_saida_e_nao_guarda_resultado_com_aviso():
    from pathlib import Path
    fonte = (Path(__file__).resolve().parent.parent / "backend" / "app.py").read_text(encoding="utf-8")
    i = fonte.index('@app.post("/api/projetos/{pid}/exportar")')
    corpo = fonte[i:fonte.index("@app.", i + 10)]
    assert "motor.conferir_duracao_saida(" in corpo
    assert '"conferencia"' in corpo
    assert "if not avisos and not conferencia" in corpo        # resultado com ressalva nao e reaproveitado


def test_ffprobe_ausente_ou_travado_vira_aviso_nao_excecao(tmp_path, monkeypatch):
    """O MP4 ja foi exportado quando isto roda: nenhuma falha da medicao pode
    derrubar a resposta da exportacao."""
    import subprocess as sp
    f = tmp_path / "x.mp4"
    f.write_bytes(b"x")
    for erro in (FileNotFoundError("ffprobe"), sp.TimeoutExpired("ffprobe", 120), OSError("boom")):
        def falha(*a, **k):
            raise erro
        monkeypatch.setattr(motor.subprocess, "run", falha)
        msg = motor.conferir_duracao_saida(f, 2.0, 25.0)
        assert msg == ["não consegui medir a duração do arquivo exportado"]
