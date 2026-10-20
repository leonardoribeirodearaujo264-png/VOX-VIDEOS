"""Pedido por audio: a pessoa grava no microfone e o texto vira o pedido.

Transcricao LOCAL, com o mesmo faster-whisper `small` das legendas (ja vem
no instalador): sem internet, sem custo e sem mandar a voz para ninguem.
O modelo fica carregado depois do primeiro uso (~2 s para carregar; um
pedido de 10 s transcreve em poucos segundos na CPU).

Sem o "prompt verbatim" das legendas: aqui o que importa e o pedido limpo,
nao os "ahn" e "tipo assim".
"""

from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))

import caminhos  # noqa: E402

MAX_SEGUNDOS = 300          # 5 min de fala e mais que qualquer pedido
MODELO = "small"

_modelo = None
_trava = threading.Lock()


class ErroDitado(RuntimeError):
    """Mensagem pronta para a tela."""


def _para_wav(origem: Path, destino: Path) -> float:
    """Qualquer formato do navegador (webm/opus, ogg, mp4) -> wav 16 kHz mono."""
    r = subprocess.run([caminhos.ffmpeg_exe(), "-y", "-v", "error", "-i", str(origem),
                        "-t", str(MAX_SEGUNDOS + 1), "-ac", "1", "-ar", "16000", str(destino)],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA, timeout=120)
    if r.returncode != 0 or not destino.exists() or destino.stat().st_size < 1000:
        raise ErroDitado("Não consegui ler a gravação. Grave de novo, falando perto do microfone.")
    return (destino.stat().st_size - 44) / 32000.0     # wav 16 kHz mono 16 bits


def _carregar():
    """Todos os nucleos (ate 8): fala curta, memoria cabe. Medido em
    20/10/2026, 4 nucleos, 7,6 s de fala: 2 threads (o padrao das legendas)
    10,5 s; 4 threads 6,6 s. Faltou memoria -> volta ao carregador das
    legendas, que usa menos threads e explica o erro."""
    global _modelo
    if _modelo is None:
        import os
        import transcribe_local
        try:
            from faster_whisper import WhisperModel
            _modelo = WhisperModel(MODELO, device="cpu", compute_type="int8",
                                   download_root=str(transcribe_local.MODELS_DIR),
                                   cpu_threads=max(1, min(8, os.cpu_count() or 4)))
        except (RuntimeError, MemoryError):
            _modelo = transcribe_local._carregar_modelo(MODELO, False)
    return _modelo


def preparar() -> None:
    """Carrega o modelo em segundo plano enquanto a pessoa ainda fala."""
    def _ir():
        with _trava:
            try:
                _carregar()
            except Exception:  # noqa: BLE001 - o erro aparece de novo no transcrever, com mensagem
                pass
    threading.Thread(target=_ir, daemon=True, name="ditado-modelo").start()


def transcrever(audio: Path) -> dict:
    """{texto, segundos}. Levanta ErroDitado com mensagem para a tela."""
    wav = audio.with_suffix(".ditado.wav")
    try:
        segundos = _para_wav(audio, wav)
        if segundos < 0.4:
            raise ErroDitado("A gravação ficou curta demais. Segure o botão e fale o pedido.")
        if segundos > MAX_SEGUNDOS:
            raise ErroDitado("A gravação passou de 5 minutos. Mande o pedido em partes.")
        with _trava:                       # um ditado por vez (o modelo nao e thread-safe)
            try:
                modelo = _carregar()
            except RuntimeError as e:
                raise ErroDitado(str(e)) from None
            segs, _ = modelo.transcribe(str(wav), language="pt", beam_size=1, vad_filter=True,
                                        condition_on_previous_text=False)
            texto = " ".join(s.text.strip() for s in segs).strip()
        if not texto:
            raise ErroDitado("Não entendi nenhuma palavra. Grave de novo, falando perto do microfone.")
        return {"texto": texto, "segundos": round(segundos, 1)}
    finally:
        for f in (wav, audio):
            try:
                f.unlink()
            except OSError:
                pass
