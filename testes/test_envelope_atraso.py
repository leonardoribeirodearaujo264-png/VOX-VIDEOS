"""O envelope de audio (silencios, onda, corte) tem de estar na regua do VIDEO.

iPhone grava o audio comecando depois do video (medido: 181,7 ms). A
transcricao ja repunha esse atraso (`transcribe_local.extract_audio`), mas o
envelope lia o PCM cru e ficava 180 ms adiantado: silencios e onda
atravessados em relacao a imagem e a legenda.

    python -m pytest testes/test_envelope_atraso.py -q
"""

from __future__ import annotations

import subprocess

import numpy as np
import pytest

import caminhos
import motor

ATRASO = 0.2


def _video_com_atraso(pasta, atraso: float):
    """1,5 s de video; audio = 1 s de tom que so ENTRA `atraso` s depois."""
    saida = pasta / ("atraso_%d.mkv" % int(atraso * 1000))
    cmd = [caminhos.ffmpeg_exe(), "-y", "-v", "error",
           "-f", "lavfi", "-i", "color=c=black:s=64x64:r=25:d=1.5"]
    if atraso:
        cmd += ["-itsoffset", str(atraso)]
    cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-shortest", str(saida)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return saida


def _inicio_do_som_s(db: np.ndarray) -> float:
    """Primeiro instante (s) em que o envelope passa de -40 dBFS."""
    i = int(np.argmax(db > -40.0))
    assert db[i] > -40.0, "o envelope nao achou som nenhum"
    return i * motor.ENVELOPE_PASSO_S


@pytest.fixture
def arquivo_com_atraso(tmp_path):
    import transcribe_local
    v = _video_com_atraso(tmp_path, ATRASO)
    assert transcribe_local.audio_start_time(v) >= ATRASO - 0.02, "o arquivo de teste nao tem o atraso"
    return v


def test_envelope_comeca_na_regua_do_video(arquivo_com_atraso, tmp_path):
    db = motor._envelope_audio(arquivo_com_atraso, 1.5, tmp_path / "cache")
    inicio = _inicio_do_som_s(db)
    # ANTES: ~0,00 s (PCM cru, 200 ms adiantado). DEPOIS: ~0,20 s
    assert inicio == pytest.approx(ATRASO, abs=0.04)


def test_arquivo_sem_atraso_nao_muda(tmp_path):
    v = _video_com_atraso(tmp_path, 0.0)
    db = motor._envelope_audio(v, 1.5, tmp_path / "cache")
    assert _inicio_do_som_s(db) == pytest.approx(0.0, abs=0.04)


def test_silencio_inicial_acompanha_o_atraso(arquivo_com_atraso, tmp_path):
    """O primeiro trecho de silencio (o atraso) tem de existir: a fala so
    comeca em 0,2 s no tempo do video."""
    sil = motor.silencios(arquivo_com_atraso, -40.0, 0.1, duracao=1.5, cache=tmp_path / "cache" / "sil.json")
    assert sil and sil[0][0] == pytest.approx(0.0, abs=0.04)
    assert sil[0][1] == pytest.approx(ATRASO, abs=0.05)


def test_cache_antigo_do_envelope_nao_e_reaproveitado(arquivo_com_atraso, tmp_path):
    """Envelope gravado antes da correcao (formato 1) esta 180 ms adiantado:
    nao pode ser lido de volta."""
    cache = tmp_path / "cache"
    cache.mkdir()
    import json
    np.savez(cache / "envelope.npz", db=np.full(150, -80.0, np.float32), chave=np.array(json.dumps(
        {"impressao": motor._impressao_arquivo(arquivo_com_atraso), "passo": motor.ENVELOPE_PASSO_S,
         "hz": motor.ENVELOPE_HZ, "formato": 1})))
    db = motor._envelope_audio(arquivo_com_atraso, 1.5, cache)
    assert db.max() > -40.0                     # recalculou em vez de ler o silencio falso


def test_envelope_do_formato_novo_e_reaproveitado(arquivo_com_atraso, tmp_path, monkeypatch):
    """O controle inverso do cache antigo: o envelope gravado no formato 2 e
    lido de volta, sem decodificar o audio de novo."""
    cache = tmp_path / "cache"
    primeiro = motor._envelope_audio(arquivo_com_atraso, 1.5, cache)

    def nao_pode_decodificar(*a, **k):
        raise AssertionError("decodificou de novo")
    monkeypatch.setattr(motor.subprocess, "Popen", nao_pode_decodificar)
    segundo = motor._envelope_audio(arquivo_com_atraso, 1.5, cache)
    assert (primeiro == segundo).all()
