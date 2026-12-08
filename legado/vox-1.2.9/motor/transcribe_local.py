"""Local word-level transcription with faster-whisper.

Drop-in replacement for video-use's helpers/transcribe.py (ElevenLabs Scribe).
Writes the SAME JSON schema to <edit_dir>/transcripts/<stem>.json, so every
downstream video-use helper (pack_transcripts.py, render.py) works unchanged.

Cost: zero. Everything runs on this machine.

Schema produced:
    {"language_code", "language_probability", "text",
     "words": [{"text","start","end","type","speaker_id"}]}
    type is "word" or "spacing"; spacing entries carry the inter-word gap,
    which is what pack_transcripts.py reads to break phrases.

=== POR QUE EM BLOCOS ===

A primeira versao mandava o arquivo inteiro para o `model.transcribe` e
esperava. Em 35 segundos de video isso e invisivel; em 30 minutos tem tres
consequencias, as tres medidas nesta maquina em 09/10/2026:

  1. SEM PROGRESSO. A barra ficava em 20% por 28 minutos. Quem esta
     olhando conclui que travou, mata o app e perde o trabalho.
  2. SEM VOLTA. Fechar o app no meio jogava os 28 minutos fora: na
     reabertura comecava do zero.
  3. SEM FREIO. Nao havia como desistir: o processo so parava no fim.

Agora o audio e cortado em blocos de ~3 minutos, emendados DENTRO DO
SILENCIO para nao partir palavra, e cada bloco terminado vai para o disco.
O que isso da: progresso real (um bloco = 1/N da barra), retomada (bloco
gravado nao se transcreve de novo) e cancelamento (entre blocos, e tambem
dentro deles).

A memoria tambem cai: o audio de um bloco sao 11 MB de float32 em vez dos
115 MB do arquivo inteiro, e a lista de palavras do bloco e liberada depois
de gravada.

Usage:
    python transcribe_local.py <video> [--edit-dir DIR] [--language pt]
                               [--model small] [--audio-track 0] [--force]
                               [--bloco 120] [--cancelar-se ARQUIVO]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import caminhos  # noqa: E402
import bordas  # noqa: E402

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"

# Tamanho de bloco, em segundos de audio.
#
# Dividir nao e de graca. O faster-whisper processa em janelas de 30s e
# enche a ultima com silencio: cada bloco paga uma janela parcial, e meia
# janela de enchimento em media. Num video de 30 minutos:
#
#     bloco   blocos   enchimento   passos da barra   trabalho perdido
#                                                     numa queda
#      120s      15       ~210s (+12%)      15             ate 2 min
#      180s      10       ~135s  (+8%)      10             ate 3 min
#      300s       6        ~75s  (+4%)       6             ate 5 min
#
# 180s e o meio: uma batida de barra a cada ~3 minutos ja prova de sobra
# que o app esta vivo (o problema era 28 minutos sem nenhuma), perder 3
# minutos de trabalho numa queda e aceitavel, e 8% e um preco que se pode
# explicar. O audio de um bloco sao 11 MB de float32, contra 115 MB do
# arquivo inteiro.
#
# Quem quiser trocar: o numero esta aqui e a conta esta na tabela.
BLOCO_PADRAO = 180.0

# Quanto o ponto de emenda pode se afastar do alvo para cair num silencio.
# Com 30s de folga praticamente todo video com fala tem onde emendar; sem
# achar, corta no tempo exato.
FOLGA_EMENDA = 30.0

# Nudges Whisper toward verbatim output. Whisper is trained to clean up
# disfluencies; a prompt full of them raises the odds it keeps hesitations,
# repetitions and false starts -- which is exactly the editorial signal we cut on.
VERBATIM_PROMPT = {
    "pt": "Ahn... entao, tipo assim, eh... quer dizer, nao, espera, deixa eu comecar de novo. E, e, e isso ai, ne?",
    "en": "Uh... so, like, um... I mean, no, wait, let me start over. And, and, and that is it, right?",
    "es": "Eh... entonces, o sea, este... quiero decir, no, espera, dejame empezar de nuevo.",
}

MARCA_PROGRESSO = "PROGRESSO "   # linha legivel por maquina, em stdout


class Cancelado(RuntimeError):
    """A transcricao foi interrompida de proposito. Nao e falha."""


def run(cmd: list[str], **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw,
                          creationflags=caminhos.SEM_JANELA)


def count_audio_tracks(video: Path) -> int:
    out = run([caminhos.ffprobe_exe(), "-v", "error", "-select_streams", "a",
               "-show_entries", "stream=index", "-of", "csv=p=0", str(video)])
    return len([ln for ln in out.stdout.splitlines() if ln.strip()])


def audio_start_time(video: Path, track: int = 0) -> float:
    """Em que instante a trilha de audio comeca, segundo o proprio arquivo."""
    r = run([caminhos.ffprobe_exe(), "-v", "error", "-select_streams", f"a:{track}",
             "-show_entries", "stream=start_time", "-of", "csv=p=0",
             str(video)])
    try:
        return max(0.0, float((r.stdout or "0").strip() or 0))
    except ValueError:
        return 0.0


def extract_audio(video: Path, dest: Path, track: int = 0) -> None:
    """Extrai o audio JA ALINHADO a linha do tempo do video.

    Gravacao de celular costuma trazer a trilha de audio comecando depois do
    video: o microfone entra depois da camera. Medido num .mov de iPhone,
    181,7ms. Extraindo so com `-map 0:a`, o WAV comeca na primeira amostra da
    trilha, entao o instante 0 do WAV e o instante 0,18 do VIDEO -- e toda a
    transcricao herda esse deslocamento. A legenda aparecia 182ms antes de a
    palavra ser dita, no preview e no arquivo final.

    `adelay` repoe esse silencio no comeco. Depois disso o tempo de cada
    palavra e o tempo do video, que e o que a legenda precisa.

    Vale para transcricoes NOVAS. Projeto ja transcrito mantem os tempos
    antigos ate ser transcrito de novo.
    """
    atraso = audio_start_time(video, track)
    cmd = [caminhos.ffmpeg_exe(), "-y", "-i", str(video), "-map", f"0:a:{track}", "-vn"]
    if atraso > 0.0005:
        cmd += ["-af", f"adelay={atraso * 1000.0:.3f}:all=1"]
    cmd += ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dest)]
    r = run(cmd)
    if r.returncode != 0 or not dest.exists():
        raise RuntimeError("ffmpeg audio extraction failed:\n" + r.stderr[-1500:])


def _memoria_livre_mb() -> int | None:
    """Memoria que o processo ainda consegue pedir, em MB.

    Nao e a RAM livre: o que limita e a memoria VIRTUAL disponivel, que
    depende do arquivo de paginacao. Num disco cheio o Windows nao
    consegue aumenta-lo, e a alocacao falha mesmo com RAM sobrando -- foi
    exatamente o caso medido em 09/10/2026.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        st = Status()
        st.dwLength = ctypes.sizeof(Status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None
        return int(min(st.ullAvailPhys, st.ullAvailPageFile) / 1048576)
    except Exception:
        return None


def transcript_path(edit_dir: Path, video: Path, track: int = 0) -> Path:
    suffix = "" if track == 0 else ".track%d" % track
    return edit_dir / "transcripts" / (video.stem + suffix + ".json")


def parciais_de(out_path: Path) -> Path:
    """Pasta dos blocos ja prontos, ao lado do destino final."""
    return out_path.with_suffix(".parcial")


# ------------------------------------------------------- blocos de audio ----
def _duracao_wav(wav: Path) -> float:
    with wave.open(str(wav), "rb") as w:
        return w.getnframes() / float(w.getframerate() or 1)


def silencios_do_wav(wav: Path, limiar_db: float = -32.0,
                     minimo_s: float = 0.35) -> list[tuple[float, float]]:
    """Silencios do WAV, para escolher onde emendar os blocos.

    Limiar e minimo sao mais FROUXOS do que os da edicao automatica de
    proposito: aqui nao se corta nada do video, so se procura um lugar
    calmo para trocar de bloco. Uma pausa de 0,35s ja serve.
    """
    r = run([caminhos.ffmpeg_exe(), "-hide_banner", "-nostats", "-i", str(wav),
             "-af", "silencedetect=noise=%ddB:d=%.2f" % (int(limiar_db), minimo_s),
             "-f", "null", "-"])
    fora: list[tuple[float, float]] = []
    ini = None
    for m in re.finditer(r"silence_(start|end):\s*(-?[\d.]+)", r.stderr or ""):
        tipo, v = m.group(1), float(m.group(2))
        if tipo == "start":
            ini = v
        elif ini is not None:
            fora.append((max(0.0, ini), v))
            ini = None
    return fora


def planejar_blocos(duracao: float, alvo: float = BLOCO_PADRAO,
                    silencios: list[tuple[float, float]] | None = None,
                    folga: float = FOLGA_EMENDA) -> list[list[float]]:
    """Corta [0, duracao] em blocos de ~`alvo`, emendando dentro do silencio.

    Emendar no meio de uma palavra produz duas meias-palavras, uma em cada
    bloco, e o Whisper inventa o resto. Por isso cada emenda e empurrada
    para o MEIO do silencio mais proximo do alvo, dentro de `folga`
    segundos. Sem silencio por perto, corta no alvo mesmo.
    """
    if duracao <= 0:
        return []
    if duracao <= alvo:
        return [[0.0, round(duracao, 3)]]

    meios = sorted((a + b) / 2.0 for a, b in (silencios or []))
    cortes: list[float] = []
    t = alvo
    while t < duracao - 1.0:
        melhor = None
        for m in meios:
            if abs(m - t) > folga:
                continue
            # tem de andar para frente do corte anterior e sobrar bloco
            if m <= (cortes[-1] if cortes else 0.0) + 1.0 or m >= duracao - 1.0:
                continue
            if melhor is None or abs(m - t) < abs(melhor - t):
                melhor = m
        corte = melhor if melhor is not None else t
        if corte > (cortes[-1] if cortes else 0.0) + 1.0:
            cortes.append(round(corte, 3))
        t = corte + alvo

    bordas = [0.0, *cortes, round(duracao, 3)]
    return [[bordas[i], bordas[i + 1]] for i in range(len(bordas) - 1)
            if bordas[i + 1] - bordas[i] > 0.05]


def _ler_bloco(wav: Path, a: float, b: float):
    """Amostras de [a, b) como float32 em [-1, 1], direto do WAV.

    Ler o pedaco em vez de recortar com ffmpeg evita um processo por bloco
    e mantem a memoria no tamanho do bloco: 180s a 16 kHz sao 11,5 MB.
    """
    import numpy as np

    with wave.open(str(wav), "rb") as w:
        sr = w.getframerate()
        total = w.getnframes()
        ini = max(0, min(total, int(round(a * sr))))
        fim = max(ini, min(total, int(round(b * sr))))
        w.setpos(ini)
        cru = w.readframes(fim - ini)
    return np.frombuffer(cru, dtype=np.int16).astype(np.float32) / 32768.0


# ------------------------------------------------------------- impressao ----
def _impressao(video: Path, duracao: float, language, model_size, track,
               vad, alvo) -> dict:
    """O que identifica ESTA transcricao. Mudou algo, os parciais nao servem."""
    try:
        st = video.stat()
        tamanho, mtime = st.st_size, int(st.st_mtime)
    except OSError:
        tamanho, mtime = 0, 0
    return {"arquivo": video.name, "tamanho": tamanho, "mtime": mtime,
            "duracao": round(duracao, 3), "idioma": language or "auto",
            "modelo": model_size, "trilha": track, "vad": bool(vad),
            "bloco": alvo, "formato": 1}


def _blocos_prontos(pasta: Path, impressao: dict,
                    blocos: list[list[float]]) -> dict[int, dict]:
    """Blocos ja gravados que servem para ESTE plano. Os outros vao embora."""
    plano = pasta / "plano.json"
    try:
        guardada = json.loads(plano.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        guardada = None
    if guardada != {"impressao": impressao, "blocos": blocos}:
        # Plano diferente: parcial de outro video, outro modelo ou outro
        # tamanho de bloco. Aproveitar isso daria transcricao misturada.
        if pasta.exists():
            shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir(parents=True, exist_ok=True)
        plano.write_text(json.dumps({"impressao": impressao, "blocos": blocos},
                                    indent=2, ensure_ascii=False),
                         encoding="utf-8")
        return {}

    fora: dict[int, dict] = {}
    for f in sorted(pasta.glob("bloco_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            i = int(d["i"])
        except (OSError, ValueError, KeyError, TypeError):
            f.unlink(missing_ok=True)      # parcial truncado por queda: refaz
            continue
        if 0 <= i < len(blocos) and d.get("a") == blocos[i][0]:
            fora[i] = d
    return fora


# --------------------------------------------------------------- esquema ----
def palavras_do_bloco(segments, deslocamento: float = 0.0,
                      ate: float | None = None,
                      cancelado=None) -> tuple[list[dict], str]:
    """Segmentos do faster-whisper -> palavras no tempo do VIDEO.

    `deslocamento` e o inicio do bloco: o modelo conta do zero dentro do
    pedaco que recebeu, e aqui isso volta para a linha do tempo do video.

    `ate` descarta o que escapou para fora do bloco, contado DENTRO do
    bloco. Whisper as vezes estende o ultimo segmento alguns decimos
    adiante do audio que recebeu; sem este corte a palavra apareceria duas
    vezes, uma em cada bloco.

    O `cancelado` e checado AQUI, e nao so entre blocos: o gerador do
    faster-whisper entrega segmento a segmento, entao desistir custa
    segundos em vez de minutos.
    """
    SPK = "speaker_0"
    palavras: list[dict] = []
    texto: list[str] = []

    for seg in segments:
        if cancelado is not None and cancelado():
            raise Cancelado("cancelado durante o bloco")
        seg_words = getattr(seg, "words", None) or []
        if not seg_words:
            # Sem tempo por palavra: usa o intervalo do segmento, para a
            # linha do tempo nao perder o texto.
            t = (seg.text or "").strip()
            if t and (ate is None or seg.start < ate):
                fim = min(seg.end, ate) if ate is not None else seg.end
                palavras.append({"text": t,
                                 "start": round(seg.start + deslocamento, 3),
                                 "end": round(fim + deslocamento, 3),
                                 "type": "word", "speaker_id": SPK})
                texto.append(t)
            continue
        for w in seg_words:
            t = (w.word or "").strip()
            if not t:
                continue
            if ate is not None and w.start >= ate:
                continue
            palavras.append({"text": t,
                             "start": round(w.start + deslocamento, 3),
                             "end": round(w.end + deslocamento, 3),
                             "type": "word", "speaker_id": SPK,
                             "logprob": round(getattr(w, "probability", 1.0), 4)})
            texto.append(t)
    return palavras, " ".join(texto)


def juntar(blocos: list[dict], idioma: str, prob: float) -> dict:
    """Palavras de todos os blocos, em ordem, com o espacamento recalculado.

    O `spacing` nao pode ser gravado por bloco: o intervalo entre a ultima
    palavra de um bloco e a primeira do seguinte so existe depois de os dois
    estarem prontos. Por isso ele e montado aqui, de uma vez.
    """
    palavras: list[dict] = []
    texto: list[str] = []
    prev_end: float | None = None
    for b in blocos:
        for w in b.get("words") or []:
            # Tempo nunca anda para tras.
            #
            # Na emenda de dois blocos isso pode acontecer: a ultima palavra
            # de um bloco e cortada pelo inicio (so o `start` entra na
            # janela), mas o `end` que o Whisper deu pode passar do fim do
            # bloco -- e a primeira palavra do bloco seguinte comeca ali.
            # Duas palavras sobrepostas fazem a legenda destacar as duas ao
            # mesmo tempo. Aparar o inicio resolve sem mexer no texto.
            if prev_end is not None and w["start"] < prev_end:
                w = {**w, "start": round(prev_end, 3)}
                if w["end"] <= w["start"]:
                    w["end"] = round(w["start"] + 0.04, 3)
            if prev_end is not None and w["start"] > prev_end + 1e-6:
                palavras.append({"text": " ", "start": round(prev_end, 3),
                                 "end": round(w["start"], 3),
                                 "type": "spacing",
                                 "speaker_id": w.get("speaker_id", "speaker_0")})
            palavras.append(w)
            texto.append(w["text"])
            prev_end = w["end"]
    return {"language_code": idioma,
            "language_probability": round(prob, 4),
            "text": " ".join(texto),
            "words": palavras,
            "_engine": "faster-whisper (local, em blocos)"}


def to_scribe_schema(segments, info) -> dict:
    """Compatibilidade: converter uma transcricao inteira de uma vez."""
    palavras, _ = palavras_do_bloco(segments, 0.0, None, None)
    d = juntar([{"words": palavras}], info.language, info.language_probability)
    d["_engine"] = "faster-whisper (local)"
    return d


# ------------------------------------------------------------- o trabalho ---
def _carregar_modelo(model_size: str, verbose: bool):
    if verbose:
        print("  loading model '%s' (int8/CPU)" % model_size, flush=True)
    from faster_whisper import WhisperModel

    # O ctranslate2 reserva arena de memoria POR THREAD. Com todos os
    # nucleos, o modelo `small` pedia mais memoria do que a maquina
    # tinha e estourava com `mkl_malloc: failed to allocate memory` --
    # no meio do trabalho da cliente, com um traceback na tela. E o
    # mesmo que ja tinha acontecido no recorte (ver backend/matte.py).
    #
    # Metade dos nucleos, no maximo 4: alguns minutos a mais, e
    # transcreve em vez de morrer.
    threads = max(1, min(4, (os.cpu_count() or 4) // 2))
    try:
        return WhisperModel(model_size, device="cpu", compute_type="int8",
                            download_root=str(MODELS_DIR), cpu_threads=threads)
    except (RuntimeError, MemoryError) as e:
        if "alloc" not in str(e).lower():
            raise
        livre = _memoria_livre_mb()
        raise RuntimeError(
            "Nao ha memoria suficiente para carregar o modelo de "
            "transcricao.\n"
            "Livre agora: %s MB.\n\n"
            "O que costuma resolver, em ordem:\n"
            "  1. Fechar o navegador e outros programas pesados.\n"
            "  2. Liberar espaco no disco C: -- sem espaco o Windows "
            "nao consegue aumentar a memoria virtual, e e isso que "
            "costuma causar este erro mesmo com RAM sobrando.\n"
            "  3. Reiniciar o computador.\n\n"
            "Detalhe tecnico: %s" % (livre if livre else "?", e)) from None


def transcribe_one(video: Path, edit_dir: Path, language: str | None = "pt",
                   model_size: str = "small", track: int = 0,
                   force: bool = False, verbose: bool = True,
                   vad: bool = True, bloco_s: float = BLOCO_PADRAO,
                   aoandar=None, cancelado=None, retomar: bool = True) -> Path:
    """Transcreve `video` em blocos, com progresso, retomada e cancelamento.

    `aoandar(dict)` e chamado a cada bloco pronto; `cancelado()` e checado
    durante o trabalho e, quando devolve True, levanta `Cancelado` deixando
    os blocos ja prontos no disco para a proxima vez.
    """
    out_path = transcript_path(edit_dir, video, track)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists() and not force:
        if verbose:
            print("cached: %s" % out_path)
        return out_path

    n_tracks = count_audio_tracks(video)
    if n_tracks == 0:
        raise RuntimeError("%s has no audio stream" % video.name)
    if n_tracks > 1 and verbose:
        print("  note: %d audio tracks, using track %d" % (n_tracks, track), flush=True)

    t0 = time.time()
    pasta = parciais_de(out_path)
    pasta.mkdir(parents=True, exist_ok=True)

    def andar(**kw) -> None:
        d = {"segundos": round(time.time() - t0, 1), **kw}
        if verbose:
            print(MARCA_PROGRESSO + json.dumps(d, ensure_ascii=False),
                  flush=True)
        if aoandar is not None:
            aoandar(d)

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / (video.stem + ".wav")
        if verbose:
            print("  extracting audio from %s" % video.name, flush=True)
        andar(fase="audio", feito_s=0.0, total_s=0.0)
        extract_audio(video, wav, track)
        if cancelado is not None and cancelado():
            raise Cancelado("cancelado na extracao do audio")

        duracao = _duracao_wav(wav)
        blocos = planejar_blocos(duracao, bloco_s, silencios_do_wav(wav))
        impressao = _impressao(video, duracao, language, model_size, track,
                               vad, bloco_s)
        prontos = _blocos_prontos(pasta, impressao, blocos) if retomar else {}
        if prontos and verbose:
            print("  retomando: %d de %d blocos ja estavam prontos"
                  % (len(prontos), len(blocos)), flush=True)

        total_s = sum(b - a for a, b in blocos) or 1.0
        feito_s = sum(blocos[i][1] - blocos[i][0] for i in prontos)
        andar(fase="blocos", bloco=len(prontos), blocos=len(blocos),
              feito_s=round(feito_s, 1), total_s=round(total_s, 1),
              retomados=len(prontos))

        idioma = language or "pt"
        prob = 1.0
        modelo = None
        for i, (a, b) in enumerate(blocos):
            if i in prontos:
                idioma = prontos[i].get("idioma") or idioma
                continue
            if cancelado is not None and cancelado():
                raise Cancelado("cancelado entre blocos")
            if modelo is None:
                modelo = _carregar_modelo(model_size, verbose)
            if verbose:
                print("  bloco %d/%d  [%.1fs-%.1fs]"
                      % (i + 1, len(blocos), a, b), flush=True)

            audio = _ler_bloco(wav, a, b)
            segments, info = modelo.transcribe(
                audio,
                language=language,
                beam_size=5,
                word_timestamps=True,
                condition_on_previous_text=False,   # stops repetition-loop drift
                initial_prompt=VERBATIM_PROMPT.get((language or "pt")[:2]),
                # VAD fora para alinhamento forcado: ele descarta os silencios e
                # devolve timestamps numa linha de tempo COMPRIMIDA. Num audio de
                # 33.1s a transcricao voltava como 25.9s, e a conferencia de
                # sincronia acusava 1.1s de desvio que nao existia.
                vad_filter=vad,
                vad_parameters=({"min_silence_duration_ms": 700,
                                 "speech_pad_ms": 200} if vad else None),
                temperature=[0.0, 0.2, 0.4],
            )
            # `ate=b-a`: o que o modelo estender alem do bloco pertence ao
            # bloco seguinte, que vai transcrever esse audio de verdade.
            palavras, _ = palavras_do_bloco(segments, a, b - a, cancelado)
            del audio
            idioma = info.language or idioma
            prob = float(info.language_probability or prob)

            # Gravacao atomica: um bloco meio escrito, se o app cair agora,
            # seria lido como pronto na proxima abertura.
            alvo = pasta / ("bloco_%04d.json" % i)
            tmp_json = alvo.with_suffix(".parte")
            tmp_json.write_text(json.dumps(
                {"i": i, "a": a, "b": b, "idioma": idioma,
                 "prob": round(prob, 4), "words": palavras},
                ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_json, alvo)
            prontos[i] = {"i": i, "a": a, "b": b, "idioma": idioma,
                          "words": palavras}

            feito_s += b - a
            andar(fase="blocos", bloco=i + 1, blocos=len(blocos),
                  feito_s=round(feito_s, 1), total_s=round(total_s, 1),
                  palavras=sum(len(prontos[k].get("words") or [])
                               for k in prontos))
        del modelo
        # envelope de energia (10 ms) do MESMO WAV que o whisper ouviu, na regua
        # do video: serve para pôr as bordas das palavras onde a voz de fato
        # comeca e termina (motor/bordas.py). Sem segunda decodificacao.
        envelope, erro_envelope = None, None
        desligado = os.environ.get("VOX_BORDAS_ENERGIA", "1") == "0"
        if not desligado:
            try:
                envelope = bordas.envelope_do_wav(wav)
            except Exception as e:  # noqa: BLE001 -- sem refinamento, a transcricao crua serve
                erro_envelope = "%s: %s" % (type(e).__name__, e)

    payload = juntar([prontos[i] for i in sorted(prontos)], idioma, prob)
    if envelope is not None:
        try:
            soltas = [dict(w) for w in payload["words"] if w.get("type") == "word"]
            resumo = bordas.refinar_por_energia(soltas, envelope)
            # o espacamento e recalculado pelo `juntar`, que tambem apara sobreposicao
            payload = juntar([{"words": soltas}], idioma, prob)
            payload["refinado_por_energia"] = resumo
        except Exception as e:  # noqa: BLE001 -- a transcricao crua continua valendo
            erro_envelope = "%s: %s" % (type(e).__name__, e)
    if desligado:
        payload["refinado_por_energia"] = {"desligado": True}      # escolha, nao falha
    elif erro_envelope:
        # nada de falha calada: o motivo fica no arquivo e no log
        payload["refinado_por_energia"] = {"erro": erro_envelope}
        print("  aviso: bordas nao refinadas (%s)" % erro_envelope, file=sys.stderr, flush=True)
    tmp_out = out_path.with_suffix(".parte")
    tmp_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    os.replace(tmp_out, out_path)
    # So depois de o destino final existir: se cair antes disto, os blocos
    # continuam no disco e a proxima abertura retoma de onde parou.
    shutil.rmtree(pasta, ignore_errors=True)

    if verbose:
        n = sum(1 for w in payload["words"] if w["type"] == "word")
        print("  saved: %s (%d words, lang=%s, %.1fs)"
              % (out_path, n, payload["language_code"], time.time() - t0))
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="Local word-level transcription (faster-whisper)")
    ap.add_argument("video", type=Path)
    ap.add_argument("--edit-dir", type=Path, default=None)
    ap.add_argument("--language", default="pt", help="ISO code, or 'auto' to detect")
    ap.add_argument("--model", default="small",
                    help="tiny|base|small|medium|large-v3 (default small)")
    ap.add_argument("--audio-track", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="ignore cache")
    ap.add_argument("--no-vad", action="store_true",
                    help="desliga o VAD; obrigatorio para alinhamento forcado")
    ap.add_argument("--bloco", type=float, default=BLOCO_PADRAO,
                    help="segundos de audio por bloco (0 = tudo de uma vez)")
    ap.add_argument("--cancelar-se", type=Path, default=None,
                    help="arquivo que, se existir, interrompe a transcricao")
    ap.add_argument("--do-zero", action="store_true",
                    help="ignora blocos parciais de uma tentativa anterior")
    a = ap.parse_args()

    video = a.video.resolve()
    if not video.exists():
        sys.exit("video not found: %s" % video)
    edit_dir = (a.edit_dir or (video.parent / "edit")).resolve()
    lang = None if a.language == "auto" else a.language

    bandeira = a.cancelar_se
    cancelado = (lambda: bandeira.exists()) if bandeira else None

    try:
        transcribe_one(video, edit_dir, lang, a.model, a.audio_track, a.force,
                       vad=not a.no_vad,
                       bloco_s=a.bloco if a.bloco > 0 else 1e9,
                       cancelado=cancelado, retomar=not a.do_zero)
    except Cancelado as e:
        # Codigo proprio: quem chamou precisa distinguir "a pessoa desistiu"
        # de "a transcricao quebrou". Sair 0 esconderia; sair 1 mentiria.
        print("CANCELADO: %s" % e, flush=True)
        sys.exit(7)


if __name__ == "__main__":
    main()
