"""A1 desvinculada: o audio exportado sai SO dos `audio_trechos`
(CONTRATO-VERSAO-MAO.md, secao 4). Testa a string do filtro e uma rodada
minima de ffmpeg sobre 2 s de seno (lavfi) -- nenhum render de video."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
import motor  # noqa: E402

FFMPEG = Path(r"D:\VOX-VIDEOS\_ffmpeg\bin\ffmpeg.exe")
SR = 48000


def projeto(trechos, desvinculada=True, **auto):
    return {
        "video": {"duracao": 2.0},
        "auto": {"normalizar": False, **auto},
        "trilhas": {"A1": {"desvinculada": desvinculada}},
        "audio_trechos": trechos,
    }


def test_vinculada_continua_no_caminho_antigo():
    p = projeto([{"id": "a0", "t0": 0, "t1": 1, "em": 0}], desvinculada=False)
    af = motor.filtro_audio(p, None)
    assert "amix" not in af and af.startswith("[0:a]")


def test_string_do_filtro():
    p = projeto([
        {"id": "a0", "t0": 0.0, "t1": 0.5, "em": 0.0, "volume": 1},
        {"id": "a1", "t0": 1.0, "t1": 1.5, "em": 1.0, "volume": 0.5,
         "fade_in": 0.1, "fade_out": 0.2},
    ])
    af = motor.filtro_audio(p, None, 30)
    assert "asplit=3[c0][c1][c2]" in af
    assert "[c0]volume=0,apad,atrim=end_sample=96000" in af       # 2 s exatos
    assert "atrim=start_sample=0:end_sample=24000,asetpts=N/SR/TB[t0]" in af
    assert ("atrim=start_sample=48000:end_sample=72000,asetpts=N/SR/TB,"
            "volume=0.5000,afade=t=in:st=0:d=0.1000,"
            "afade=t=out:st=0.3000:d=0.2000,adelay=48000S:all=1[t1]") in af
    assert "amix=inputs=3:duration=first:dropout_transition=0:normalize=0" in af
    assert af.endswith("apad[a]")


def test_total_segue_os_cortes_da_v1():
    # V1 mantem [0, 0.5] e [1, 2] -> saida de 1,5 s
    p = projeto([{"id": "a0", "t0": 0, "t1": 2, "em": 0}])
    af = motor.filtro_audio(p, [[0, 0.5], [1, 2]], 30)
    assert "atrim=end_sample=72000" in af
    # o trecho e cortado no fim da saida
    assert "atrim=start_sample=0:end_sample=72000" in af


def _rodar(af, tmp_path):
    saida = tmp_path / "s.raw"  # PCM cru: o cabecalho WAV do ffmpeg nao tem 44 bytes
    cmd = [str(FFMPEG), "-v", "error", "-y", "-f", "lavfi",
           "-i", "sine=frequency=440:sample_rate=48000:duration=2",
           "-filter_complex", af, "-map", "[a]", "-t", "2",
           "-ac", "1", "-ar", str(SR), "-f", "s16le", "-c:a", "pcm_s16le", str(saida)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    dados = np.frombuffer(saida.read_bytes(), dtype=np.int16).astype(float)
    return dados / 32768.0


@pytest.mark.skipif(not FFMPEG.exists(), reason="ffmpeg do VOX ausente")
def test_ffmpeg_trecho_apagado_e_silencio(tmp_path):
    # desvinculou (um trecho de 2 s), cortou em 1 s e apagou a segunda metade
    p = projeto([{"id": "a0a", "t0": 0, "t1": 1, "em": 0}])
    p["auto"]["normalizar"] = False
    af = motor.filtro_audio(p, None, 30)
    # roda o filtro inteiro, como a exportacao (limitador incluso)
    x = _rodar(af, tmp_path)
    assert abs(len(x) / SR - 2.0) < 0.005           # tamanho = saida do video
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)))  # noqa: E731
    assert rms(x[int(0.1 * SR):int(0.9 * SR)]) > 0.05  # 1o trecho tem som (seno de amplitude 1/8)
    assert rms(x[int(1.05 * SR):]) < 1e-3               # apagado = silencio


@pytest.mark.skipif(not FFMPEG.exists(), reason="ffmpeg do VOX ausente")
def test_ffmpeg_trecho_movido_toca_no_em(tmp_path):
    # trecho [0, 0.5] da fonte movido para 1,2 s na saida
    p = projeto([{"id": "a0", "t0": 0, "t1": 0.5, "em": 1.2}])
    x = _rodar(motor.filtro_audio(p, None, 30), tmp_path)
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)))  # noqa: E731
    assert abs(len(x) / SR - 2.0) < 0.005
    assert rms(x[:int(1.15 * SR)]) < 1e-3
    assert rms(x[int(1.25 * SR):int(1.65 * SR)]) > 0.05
    assert rms(x[int(1.75 * SR):]) < 1e-3
