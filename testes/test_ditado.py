"""Pedido por audio (20/10/2026): grava no microfone, transcreve local.

    python -m pytest testes/test_ditado.py -q

Uma fala de verdade (voz sintetizada do Windows, "Maria") vira webm/opus,
como o navegador grava, e passa pela rota /api/ditado. Medido: modelo ja
carregado (o botao chama /preparar ao comecar a gravar), 7,6 s de fala
transcrevem em ~7 s numa CPU de 4 nucleos.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caminhos  # noqa: E402
import microfone  # noqa: E402


def test_microfone_so_para_a_tela_do_vox():
    assert microfone.eh_nossa_tela("http://127.0.0.1:8765/")
    assert microfone.eh_nossa_tela("http://localhost:5173/x")
    assert not microfone.eh_nossa_tela("https://site-qualquer.com/")
    assert not microfone.eh_nossa_tela("http://127.0.0.1.evil.com/")
    assert not microfone.eh_nossa_tela(None)


def _fala(tmp_path: Path) -> Path | None:
    if sys.platform != "win32":
        return None
    wav = tmp_path / "fala.wav"
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$v=$s.GetInstalledVoices()|?{$_.VoiceInfo.Culture.Name -like 'pt*'}|select -First 1;"
          "if(-not $v){exit 3}; $s.SelectVoice($v.VoiceInfo.Name); $s.SetOutputToWaveFile('%s');"
          "$s.Speak('Deixa a legenda amarela e corta os silencios.'); $s.Dispose()" % wav)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60)
    if r.returncode != 0 or not wav.exists():
        return None
    webm = tmp_path / "fala.webm"
    subprocess.run([caminhos.ffmpeg_exe(), "-y", "-v", "error", "-i", str(wav), "-c:a", "libopus",
                    "-b:a", "32k", str(webm)], check=True, timeout=60)
    return webm


def test_fala_vira_texto_pela_rota(tmp_path):
    webm = _fala(tmp_path)
    if webm is None:
        pytest.skip("sem voz em portugues do Windows para gerar a fala")
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        pytest.skip("sem faster-whisper")
    if not list((RAIZ / "models").glob("models--Systran--faster-whisper-small")):
        pytest.skip("modelo small nao baixado")
    from fastapi.testclient import TestClient
    import app as backend
    c = TestClient(backend.app)
    assert c.post("/api/ditado/preparar").json() == {"ok": True}
    r = c.post("/api/ditado", files={"file": ("fala.webm", webm.read_bytes(), "audio/webm")})
    assert r.status_code == 200, r.text
    t = r.json()["texto"].lower()
    assert "legenda" in t and "amarela" in t


def test_gravacao_ilegivel_vira_mensagem():
    from fastapi.testclient import TestClient
    import app as backend
    r = TestClient(backend.app).post("/api/ditado", files={"file": ("x.webm", b"lixo" * 20, "audio/webm")})
    assert r.status_code == 400 and "Grave de novo" in r.json()["detail"]
