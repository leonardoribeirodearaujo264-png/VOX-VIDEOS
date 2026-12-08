"""Motor local de edicao: analise, transcricao e render.

Este modulo e o que faz o VOX funcionar sozinho. Nenhuma etapa aqui depende
de IA generativa externa nem de alguem rodando comando no terminal: tudo sai
de FFmpeg, faster-whisper e das ferramentas de motor/.

Regra nao negociavel: o arquivo de origem nunca e tocado. O render le o
original e escreve em renders/.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402
import tempo  # noqa: E402

# Tudo vem de caminhos.py: a instalacao pode estar em qualquer pasta, de
# qualquer maquina. Antes era um punhado de caminhos escritos a mao
# apontando para a pasta de um usuario -- so rodava naquela maquina.
BIN = caminhos.MOTOR
PRESETS_LEG = caminhos.PRESETS_LEGENDA
PY = caminhos.python_do_motor()
ENV = caminhos.ambiente()

# HDR do iPhone (HLG/PQ) -> SDR. O setparams no FIM e obrigatorio: o filtro
# overlay descarta as propriedades de cor definidas antes dele, e sem a tag
# correta o player converte de novo e lava a imagem.
def transferencia(arq: Path) -> str | None:
    """color_transfer do video (arib-std-b67 = HLG do iPhone, smpte2084 = PQ)."""
    try:
        r = subprocess.run([caminhos.ffprobe_exe(), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=color_transfer", "-of", "csv=p=0", str(arq)], capture_output=True, text=True,
                           timeout=60, creationflags=caminhos.SEM_JANELA)
        return (r.stdout or "").strip().split(",")[0].strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


# O MESMO ajuste de cor HDR->SDR do TONEMAP (zscale + tonemap hable), gravado
# numa LUT 3D (64^3) para o HLG do iPhone. Medido em 12/10/2026 (Ok.MOV, 4K
# 120 fps HLG): o TONEMAP em ponto flutuante por quadro era o gargalo da
# exportacao (mais de 2 min de CPU por segundo de video); a LUT da a mesma
# imagem (PSNR 44,5 dB, SSIM 0,98 contra o TONEMAP) a uma fracao do custo.
_CADEIA_LUT_HLG = ("haldclutsrc=level=8:rate=1,format=gbrp16le,"
                   "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=gbr:range=pc,"
                   "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                   "zscale=t=bt709:p=bt709:m=gbr:r=pc,format=rgb48le")


def lut_hlg_sdr() -> Path | None:
    """A LUT HLG->SDR no cache (gerada uma vez por maquina, ~2 s). None se
    nao der para gerar: quem chama volta para o TONEMAP."""
    try:
        import locais
        destino = Path(locais.CACHE) / "luts" / "hlg_sdr_hable_64.cube"
        if destino.exists() and destino.stat().st_size > 1_000_000:
            return destino
        import numpy as np
        r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", _CADEIA_LUT_HLG,
                            "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, timeout=120,
                           creationflags=caminhos.SEM_JANELA)
        px = np.frombuffer(r.stdout, dtype="<u2").reshape(-1, 3) / 65535.0
        if r.returncode != 0 or px.shape[0] != 64 ** 3:
            return None
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(".tmp")
        linhas = ["LUT_3D_SIZE 64"] + ["%.6f %.6f %.6f" % tuple(c) for c in px]
        tmp.write_text(chr(10).join(linhas) + chr(10), encoding="ascii")
        os.replace(tmp, destino)
        return destino
    except Exception:  # noqa: BLE001 -- sem LUT, o TONEMAP de sempre
        logging.getLogger("vox").exception("LUT HLG nao foi gerada")
        return None


def filtro_hdr_sdr(v: dict) -> str:
    """HDR -> SDR: a LUT no HLG, o TONEMAP no resto (PQ, desconhecido)."""
    if v.get("transferencia") == "arib-std-b67":
        lut = lut_hlg_sdr()
        if lut is not None:
            cam = str(lut).replace(chr(92), "/").replace(":", chr(92) + ":")
            return ("scale=in_color_matrix=bt2020:in_range=tv:out_range=pc,format=rgb48le,"
                    "lut3d=file='%s':interp=tetrahedral,"
                    "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" % cam)
    return TONEMAP


TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
           "tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:p=bt709:r=tv,format=yuv420p")
SETPARAMS = ("setparams=color_primaries=bt709:color_trc=bt709:"
             "colorspace=bt709:range=tv")

# Codigo de saida que o transcribe_local usa para dizer "a pessoa
# desistiu", em vez de "quebrei". Tem de bater com o `sys.exit(7)` de la.
CODIGO_CANCELADO = 7


def transcricao_marca() -> str:
    """O prefixo das linhas de progresso do transcribe_local.

    Lido de la, e nao copiado para ca: duas copias da mesma string em
    arquivos diferentes e uma delas envelhecer silenciosamente.
    """
    sys.path.insert(0, str(BIN))
    import transcribe_local
    return transcribe_local.MARCA_PROGRESSO


def rodar(args: list[str], timeout: int = 7200) -> subprocess.CompletedProcess:
    # creationflags: sem ele, cada ffmpeg abre uma janela de console preta
    # na frente do editor. Ver caminhos.SEM_JANELA.
    return subprocess.run(args, capture_output=True, text=True, env=ENV,
                          timeout=timeout,
                          creationflags=caminhos.SEM_JANELA)


def ff(args: list[str], timeout: int = 7200) -> subprocess.CompletedProcess:
    return rodar([caminhos.ffmpeg_exe(), "-hide_banner", "-nostats", *args], timeout)


def ferramenta(nome: str, *args: str, timeout: int = 7200):
    return rodar([PY, str(BIN / (nome + ".py")), *args], timeout)


class Cancelado(RuntimeError):
    """O trabalho foi interrompido de proposito. Nao e falha."""


# Quanto esperar o filho sair sozinho depois de pedir para parar.
#
# Pedir e matar sao coisas diferentes e a diferenca importa: a transcricao,
# avisada, grava o bloco em que esta e sai -- esse bloco nao precisa ser
# refeito depois. Morta no meio, o bloco se perde. 20s cobrem o bloco de
# 120s mais folga; passando disso, mata, porque nao da para deixar um
# ffmpeg orfao comendo os 4 nucleos da maquina.
ESPERA_PARA_MORRER = 20.0


def rodar_ao_vivo(args: list[str], aolinha=None, cancelado=None,
                  bandeira: Path | None = None, timeout: int = 7200,
                  intervalo: float = 0.25) -> subprocess.CompletedProcess:
    """Como `rodar`, mas lendo a saida LINHA A LINHA enquanto acontece.

    `subprocess.run(capture_output=True)` so devolve quando o processo
    termina. Numa transcricao de 28 minutos isso significa que o progresso
    que a ferramenta imprime chega todo de uma vez, no fim, quando nao
    serve mais para nada.

    `bandeira` e o arquivo que a ferramenta observa para saber que deve
    parar. Com ela, cancelar e um pedido: o filho termina o que esta
    fazendo, grava, e sai -- entao nada do trabalho ja feito se perde.
    Sem ela (ou se o filho ignorar), vai `terminate` e, no limite, `kill`.
    """
    linhas: list[str] = []
    p = subprocess.Popen(args, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace",
                         bufsize=1, env=ENV,
                         creationflags=caminhos.SEM_JANELA)

    import threading

    def drenar(fluxo, destino: list[str], chama: bool) -> None:
        # Numa thread: ler stdout e stderr no mesmo laco daria impasse
        # quando um dos dois enchesse o buffer do sistema.
        for linha in iter(fluxo.readline, ""):
            destino.append(linha)
            if chama and aolinha is not None:
                try:
                    aolinha(linha.rstrip("\r\n"))
                except Exception:
                    pass          # progresso nunca derruba o trabalho
        fluxo.close()

    erros: list[str] = []
    ths = [threading.Thread(target=drenar, args=(p.stdout, linhas, True),
                            daemon=True),
           threading.Thread(target=drenar, args=(p.stderr, erros, False),
                            daemon=True)]
    for t in ths:
        t.start()

    limite = time.monotonic() + timeout
    pedido_em: float | None = None
    while p.poll() is None:
        if cancelado is not None and cancelado() and pedido_em is None:
            pedido_em = time.monotonic()
            if bandeira is not None:
                try:
                    bandeira.parent.mkdir(parents=True, exist_ok=True)
                    bandeira.write_text("cancelado", encoding="utf-8")
                except OSError:
                    p.terminate()
            else:
                p.terminate()
        if pedido_em is not None and time.monotonic() - pedido_em > ESPERA_PARA_MORRER:
            p.kill()
            break
        if time.monotonic() > limite:
            p.kill()
            raise subprocess.TimeoutExpired(args, timeout)
        time.sleep(intervalo)

    p.wait()
    for t in ths:
        t.join(timeout=5)
    return subprocess.CompletedProcess(args, p.returncode, "".join(linhas),
                                       "".join(erros))


def ff_ao_vivo(args: list[str], duracao: float, aofracao=None,
               cancelado=None, timeout: int = 7200):
    """FFmpeg com progresso de verdade, em fracao de 0 a 1.

    `-progress pipe:1` faz o ffmpeg escrever `out_time_us=...` a cada
    meio segundo. Dividido pela duracao, da a fracao pronta -- que e o que
    a barra precisa. Sem isto, exportar 30 minutos de video e uma barra
    parada: o cliente nao sabe se faltam dois minutos ou vinte.
    """
    def aolinha(linha: str) -> None:
        if aofracao is None or duracao <= 0:
            return
        if linha.startswith("out_time_us=") or linha.startswith("out_time_ms="):
            try:
                v = float(linha.split("=", 1)[1])
            except ValueError:
                return
            # out_time_us e microssegundos; out_time_ms, apesar do nome,
            # tambem vem em microssegundos no ffmpeg. Os dois dividem por 1e6.
            aofracao(max(0.0, min(1.0, (v / 1e6) / duracao)))

    r = rodar_ao_vivo([caminhos.ffmpeg_exe(), "-hide_banner", "-nostats",
                       "-progress", "pipe:1", *args],
                      aolinha=aolinha, cancelado=cancelado, timeout=timeout)
    if cancelado is not None and cancelado():
        raise Cancelado("cancelado durante o ffmpeg")
    return r


# ------------------------------------------------------------ hardware ----
_CAPS: dict | None = None


def capacidades() -> dict:
    """Testa de verdade cada encoder, em vez de confiar em -encoders.

    `ffmpeg -encoders` lista h264_nvenc, h264_qsv e h264_amf em qualquer build
    completo, mesmo sem GPU: a lista e do build, nao da maquina. So uma
    codificacao real de um frame diz se o driver existe.
    """
    global _CAPS
    if _CAPS is not None:
        return _CAPS
    achados = []
    for enc, rotulo in (("h264_nvenc", "NVIDIA NVENC"),
                        ("h264_qsv", "Intel Quick Sync"),
                        ("h264_amf", "AMD AMF")):
        r = ff(["-loglevel", "error", "-f", "lavfi",
                "-i", "color=black:s=320x240:d=0.1", "-c:v", enc,
                "-f", "null", "-"], timeout=90)
        if r.returncode == 0 and "Error" not in (r.stderr or ""):
            achados.append({"encoder": enc, "nome": rotulo})
    if not achados:
        # o detalhe tecnico fica no log; a pessoa ve so a frase de AVISO_CPU
        logging.getLogger("vox").info(
            "Nenhum encoder de hardware funcional nesta maquina: os drivers "
            "NVENC/QSV/AMF nao respondem. O render usa CPU (libx264).")
    escolhido = achados[0]["encoder"] if achados else "libx264"
    _CAPS = {"hardware": achados,
             "escolhido": escolhido,
             "nome": achados[0]["nome"] if achados else "libx264 (CPU)",
             "aviso": None if achados else AVISO_CPU,
             "tempo_por_segundo": tempo_por_segundo(escolhido)}
    return _CAPS


# Texto para a pessoa quando nao ha placa de video que ajude no render.
AVISO_CPU = ("Este computador vai usar o processador para gerar o vídeo. "
             "Pode levar alguns minutos.")

# Segundos de exportacao por segundo de video final. Medido neste i5:
# 35 s em 1080x1920 levaram ~210 s no libx264 (~6 s/s); os encoders de
# hardware ficam em ~2 s/s (a montagem dos filtros continua na CPU).
TEMPO_POR_SEGUNDO_CPU = 6.0
TEMPO_POR_SEGUNDO_HW = 2.0


def tempo_por_segundo(encoder: str | None) -> float:
    """Estimativa de segundos de exportacao por segundo de video final."""
    return TEMPO_POR_SEGUNDO_HW if str(encoder or "").startswith("h264_") else TEMPO_POR_SEGUNDO_CPU


# Todo MP4 final sai assim: H.264 High 8 bits yuv420p + AAC 48 kHz estereo +
# faststart. Fora disso o player do Windows responde "0xc00d5212" (codec
# ausente): HEVC/10 bits/4:4:4 ou audio fora do padrao. Os encoders de
# hardware recebem o perfil e o pix_fmt explicitos para nao sairem em HEVC.
AUDIO_SAIDA = ["-ar", "48000", "-ac", "2"]


CRF_QUALIDADE = {"maxima": "18", "alta": "20", "media": "21", "rapida": "24"}


def params_encoder(qualidade: str, escolhido: str) -> list[str]:
    # maxima = a antiga "alta" (CRF 18); "alta" virou o padrao com CRF 20,
    # visualmente igual e bem mais leve. Nome desconhecido cai no padrao.
    crf = CRF_QUALIDADE.get(qualidade, CRF_QUALIDADE["alta"])
    if escolhido == "libx264":
        # "alta" em veryfast: medido em 28/10/2026 (54 s, i5-3470, 1080x1920): medium 120 s e 48,5 MB,
        # veryfast 78 s e 41,6 MB, SSIM 0,9544 x 0,9520 entre eles -- a diferenca nao se ve; so "maxima" usa medium
        return ["-c:v", "libx264", "-preset",
                "medium" if qualidade == "maxima" else "veryfast",
                "-crf", crf, "-pix_fmt", "yuv420p", "-profile:v", "high"]
    if not str(escolhido).startswith("h264_"):
        # encoder desconhecido (ex.: hevc_*) nao entra: volta para o libx264
        return params_encoder(qualidade, "libx264")
    return ["-c:v", escolhido, "-cq", crf, "-pix_fmt", "yuv420p", "-profile:v", "high"]


def problemas_mp4(caminho: Path) -> list[str]:
    """O que o MP4 tem fora do padrao (lista vazia = compativel)."""
    r = subprocess.run([caminhos.ffprobe_exe(), "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,profile,pix_fmt,sample_rate,channels",
                        "-of", "json", str(caminho)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=ENV, creationflags=caminhos.SEM_JANELA, timeout=120)
    if r.returncode != 0:
        return ["um arquivo ilegível"]
    if not (r.stdout or "").strip():
        # o ffprobe de verdade sempre imprime ao menos "{}" com -of json;
        # saida vazia = runner substituido (testes do kit com ffmpeg falso)
        return []
    streams = (json.loads(r.stdout).get("streams") or [])
    ruins = []
    v = [s for s in streams if s.get("codec_type") == "video"]
    a = [s for s in streams if s.get("codec_type") == "audio"]
    if not v:
        ruins.append("nenhum vídeo")
    for s in v[:1]:
        if s.get("codec_name") != "h264":
            ruins.append("vídeo %s" % s.get("codec_name"))
        if s.get("pix_fmt") != "yuv420p":
            ruins.append("cores %s" % s.get("pix_fmt"))
        if (s.get("profile") or "") not in ("High", "Main", "Constrained Baseline", "Baseline"):
            ruins.append("perfil %s" % s.get("profile"))
    for s in a[:1]:
        if s.get("codec_name") != "aac":
            ruins.append("áudio %s" % s.get("codec_name"))
        if str(s.get("sample_rate")) != "48000":
            ruins.append("áudio a %s Hz" % s.get("sample_rate"))
        if int(s.get("channels") or 0) != 2:
            ruins.append("áudio com %s canais" % s.get("channels"))
    return ruins


def exigir_mp4_compativel(caminho: Path) -> None:
    """Falha com mensagem clara se o MP4 nao abre em qualquer player."""
    ruins = problemas_mp4(caminho)
    if ruins:
        raise RuntimeError("O MP4 saiu com %s, esperado H.264 yuv420p e AAC 48 kHz"
                           % ", ".join(ruins))


def _s(x: float) -> str:
    return ("%.2f" % x).replace(".", ",")


def avaliar_duracoes(video_s, audio_s, esperado_s, tol_s: float = 0.08,
                     tol_audio_s: float = 0.12, fps: float | None = None) -> list[str]:
    """Compara as duracoes do arquivo exportado com o planejado. So a conta.

    `tol_s`: quanto o video pode fugir do planejado (2 quadros a 30 fps ~ 0,07).
    `tol_audio_s`: folga entre audio e video (o AAC tem ~3 quadros de audio de
    enchimento no fim). Duracao ausente (sem audio, ffprobe sem o campo) nao
    gera aviso: nao se acusa o que nao foi medido.
    """
    avisos: list[str] = []
    if video_s is not None and esperado_s is not None and abs(video_s - esperado_s) > tol_s:
        quadros = " (%d quadros)" % round(abs(video_s - esperado_s) * fps) if fps else ""
        avisos.append("o vídeo tem %s s, mas o planejado era %s s: diferença de %s s%s"
                      % (_s(video_s), _s(esperado_s), _s(abs(video_s - esperado_s)), quadros))
    if video_s is not None and audio_s is not None and abs(audio_s - video_s) > tol_audio_s:
        avisos.append("o áudio termina %s s %s do vídeo"
                      % (_s(abs(audio_s - video_s)), "antes" if audio_s < video_s else "depois"))
    return avisos


def conferir_duracao_saida(caminho: Path, esperado_s: float, fps: float) -> list[str]:
    """Le as duracoes do MP4 pronto e devolve os avisos (lista vazia = bate).

    Nunca levanta: um arquivo que nao deu para medir vira um aviso escrito,
    porque quem exportou ja gastou minutos e precisa saber.
    """
    try:
        r = subprocess.run([caminhos.ffprobe_exe(), "-v", "error", "-show_entries",
                            "stream=codec_type,duration", "-of", "json", str(caminho)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=ENV, creationflags=caminhos.SEM_JANELA, timeout=120)
        if r.returncode != 0:
            raise ValueError(r.stderr)
        streams = json.loads(r.stdout or "{}").get("streams") or []
    except (ValueError, OSError, subprocess.SubprocessError):
        # ffprobe ausente, travado (timeout) ou saida ilegivel: o arquivo ja
        # foi exportado, entao isto vira aviso escrito, nunca excecao
        return ["não consegui medir a duração do arquivo exportado"]

    def duracao(tipo):
        for s in streams:
            if s.get("codec_type") == tipo:
                try:
                    return float(s["duration"])
                except (KeyError, TypeError, ValueError):
                    return None
        return None

    fps = float(fps or 30.0)
    return avaliar_duracoes(duracao("video"), duracao("audio"), float(esperado_s),
                            tol_s=max(0.08, 2.0 / fps), fps=fps)


def fechar_buracos(palavras: list[dict], ate_s: float = 1.0) -> list[dict]:
    """Cada palavra fica na tela ate a proxima comecar (pausa curta).

    O caption_styles termina cada passo do karaoke no `end` da palavra; numa
    pausa de respiracao (ex.: "saidinha," 7,22-8,00 e "ou" so em 8,24) a
    legenda SUMIA da tela no meio da frase. O preview mantem o texto; o
    export agora tambem. Pausa maior que `ate_s` continua sem legenda."""
    out = [dict(w) for w in palavras]
    for w, prox in zip(out, out[1:]):
        try:
            fim, ini = float(w["end"]), float(prox["start"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 < ini - fim <= ate_s:
            w["end"] = ini
    return out


# ----------------------------------------------------------- transcricao ----
def caminho_transcricao_crua(destino: Path, src: Path) -> Path:
    """Onde o transcribe_local grava o JSON cru desta origem.

    Antes isto era um `rglob("*.json")` em busca do primeiro arquivo com
    "words" dentro. Funcionava por acidente: era o unico JSON ali. Com a
    transcricao em blocos passou a haver `bloco_0003.json` -- que TAMBEM
    tem "words", e so de um pedaco do video. A busca podia devolver 2
    minutos de fala em vez de 30. O nome e deduzivel; nao ha por que
    procurar.
    """
    return destino.parent / "transcripts" / (src.stem + ".json")


def pasta_parcial(destino: Path, src: Path) -> Path:
    """Blocos de uma transcricao interrompida, esperando a retomada."""
    return caminho_transcricao_crua(destino, src).with_suffix(".parcial")


def bandeira_cancelar(destino: Path, src: Path) -> Path:
    return pasta_parcial(destino, src) / "CANCELAR"


def transcrever(src: Path, destino: Path, idioma: str = "pt",
                modelo: str = "small", aoandar=None, cancelado=None) -> dict:
    """--no-vad e obrigatorio: com o VAD ligado o faster-whisper devolve os
    tempos numa linha comprimida (33,1s de audio voltavam como 25,9s) e a
    legenda sai adiantada em relacao a fala.

    `aoandar(dict)` recebe o progresso que a ferramenta imprime, bloco a
    bloco. `cancelado()` sendo True faz a ferramenta parar deixando os
    blocos prontos no disco -- a proxima chamada retoma dali.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    bandeira = bandeira_cancelar(destino, src)
    bandeira.unlink(missing_ok=True)   # sobra de um cancelamento anterior

    def aolinha(linha: str) -> None:
        if not linha.startswith(transcricao_marca()):
            return
        try:
            d = json.loads(linha[len(transcricao_marca()):])
        except ValueError:
            return
        if aoandar is not None:
            aoandar(d)

    r = rodar_ao_vivo(
        [PY, str(BIN / "transcribe_local.py"), str(src), "--edit-dir",
         str(destino.parent), "--language", idioma, "--model", modelo,
         "--no-vad", "--force", "--cancelar-se", str(bandeira)],
        aolinha=aolinha, cancelado=cancelado, bandeira=bandeira)
    bandeira.unlink(missing_ok=True)

    if r.returncode == CODIGO_CANCELADO:
        raise Cancelado("transcricao cancelada; os blocos prontos ficaram "
                        "no disco e a proxima vez retoma deles")
    if r.returncode != 0:
        raise RuntimeError("transcricao falhou: " + (r.stderr or "")[-700:])

    # Transcricao VAZIA nao e falha: e um video sem fala. Musica, ruido
    # ambiente, uma tela gravada em silencio -- tudo isso produz zero
    # palavras, e o editor tem de seguir sem legenda em vez de recusar o
    # arquivo. Antes, "Fazer tudo" num video desses morria com
    # "transcricao sem palavras" e o cliente nao tinha o que fazer.
    #
    # Falha de verdade e a ferramenta quebrar (returncode) ou nao gravar
    # JSON nenhum -- ai o motor de transcricao esta com problema.
    cru = caminho_transcricao_crua(destino, src)
    achado = None
    if cru.exists():
        try:
            d = json.loads(cru.read_text(encoding="utf-8"))
            if isinstance(d, dict) and "words" in d:
                achado = d
        except (OSError, ValueError):
            achado = None
    if achado is None:
        raise RuntimeError(
            "o motor de transcricao nao gravou nada em %s: %s"
            % (cru, (r.stdout or "")[-500:]))
    palavras = [w for w in achado["words"]
                if w.get("type") == "word" and (w.get("text") or "").strip()]
    dados = {"words": palavras, "idioma": idioma, "modelo": modelo}
    destino.write_text(json.dumps(dados, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    return dados


def transcricao_pendente(destino: Path, src: Path) -> dict | None:
    """Quantos blocos de uma transcricao interrompida esperam no disco.

    E isto que permite a interface dizer "retomar de 40%" em vez de
    oferecer comecar de novo depois de o app ter sido fechado no meio.
    """
    pasta = pasta_parcial(destino, src)
    try:
        plano = json.loads((pasta / "plano.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    blocos = plano.get("blocos") or []
    prontos = len(list(pasta.glob("bloco_*.json")))
    if not blocos or not prontos:
        return None
    return {"blocos": len(blocos), "prontos": prontos,
            "fracao": round(prontos / len(blocos), 3),
            "pasta": str(pasta)}


def descartar_parcial(destino: Path, src: Path) -> None:
    shutil.rmtree(pasta_parcial(destino, src), ignore_errors=True)


# -------------------------------------------------------------- silencio ----
def _ler_silencios(texto: str) -> list[list[float]]:
    ini, fora = None, []
    for m in re.finditer(r"silence_(start|end):\s*(-?[\d.]+)", texto or ""):
        tipo, v = m.group(1), float(m.group(2))
        if tipo == "start":
            ini = v
        elif ini is not None:
            fora.append([max(0.0, ini), v])
            ini = None
    return fora


def _impressao_arquivo(src: Path) -> dict:
    try:
        st = src.stat()
        return {"tamanho": st.st_size, "mtime": int(st.st_mtime)}
    except OSError:
        return {"tamanho": 0, "mtime": 0}


# ------------------------------------------------------- envelope de audio ----
# Passo do envelope: 10 ms. O silencedetect decide por AMOSTRA; aqui a decisao
# e por janela de 10 ms com o PICO absoluto da janela, que e o mais perto do
# criterio dele sem decodificar duas vezes. Num video de 30 min sao 180 000
# janelas (720 kB em float32) -- cabe no cache e em memoria.
ENVELOPE_PASSO_S = 0.010
ENVELOPE_HZ = 16000


def _envelope_audio(src: Path, duracao: float, cache_dir: Path | None,
                    aofracao=None, cancelado=None):
    """Pico por janela de 10 ms, em dBFS, decodificando o audio UMA vez.

    E a parte cara (ler o arquivo inteiro). Fica em cache por arquivo, e a
    partir dela qualquer limiar e qualquer minimo saem em milissegundos.
    Medido em 10/10/2026: o agente chamou `cortar_silencios` TRES vezes com
    limiares diferentes num video de 30 min, e cada vez eram 8 a 13 min de
    silencedetect do zero -- 30 dos 36 min da rodada.
    """
    import numpy as np
    # formato 2 (21/10/2026): o envelope entra na regua do VIDEO. Arquivo de
    # celular traz o audio comecando depois da imagem (iPhone: 181,7 ms) e o
    # PCM cru deixava silencios e onda 180 ms adiantados. Envelope gravado no
    # formato 1 esta nessa regua errada e nao e reaproveitado.
    chave = {"impressao": _impressao_arquivo(src), "passo": ENVELOPE_PASSO_S,
             "hz": ENVELOPE_HZ, "formato": 2}
    arq = (cache_dir / "envelope.npz") if cache_dir is not None else None
    if arq is not None and arq.exists():
        try:
            with np.load(arq, allow_pickle=False) as z:
                if json.loads(str(z["chave"])) == chave:
                    return z["db"]
        except (OSError, ValueError, KeyError):
            pass
    janela = int(ENVELOPE_HZ * ENVELOPE_PASSO_S)
    esperado = int(max(1.0, duracao) * ENVELOPE_HZ) * 2
    import transcribe_local
    atraso = transcribe_local.audio_start_time(src)
    # mesma compensacao do `extract_audio` da transcricao: o silencio que o
    # microfone "perdeu" no comeco volta, e o instante 0 do envelope e o do video
    repor = ["-af", "adelay=%.3f:all=1" % (atraso * 1000.0)] if atraso > 0.0005 else []
    proc = subprocess.Popen(
        [caminhos.ffmpeg_exe(), "-v", "error", "-i", str(src), "-vn", *repor, "-ac", "1",
         "-ar", str(ENVELOPE_HZ), "-f", "s16le", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV,
        creationflags=caminhos.SEM_JANELA)
    picos: list = []
    sobra = b""
    lido = 0
    try:
        while True:
            if cancelado and cancelado():
                proc.kill()
                raise Cancelado("analise de audio cancelada")
            b = proc.stdout.read(1 << 20)
            if not b:
                break
            lido += len(b)
            dados = sobra + b
            n = (len(dados) // (janela * 2)) * (janela * 2)
            if n:
                am = np.frombuffer(dados[:n], dtype=np.int16).reshape(-1, janela)
                picos.append(np.abs(am.astype(np.int32)).max(axis=1))
            sobra = dados[n:]
            if aofracao and esperado:
                aofracao(min(0.99, lido / esperado))
        if sobra:
            am = np.frombuffer(sobra[:len(sobra) // 2 * 2], dtype=np.int16)
            if am.size:
                picos.append(np.array([np.abs(am.astype(np.int32)).max()]))
        proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    if proc.returncode not in (0, None) and not picos:
        raise RuntimeError("nao consegui decodificar o audio de %s" % src.name)
    pico = np.concatenate(picos).astype(np.float32) if picos else np.zeros(0, np.float32)
    db = 20.0 * np.log10(np.maximum(pico, 1.0) / 32768.0)
    if arq is not None:
        try:
            arq.parent.mkdir(parents=True, exist_ok=True)
            tmp = arq.with_suffix(".parte.npz")
            np.savez(tmp, db=db, chave=np.array(json.dumps(chave)))
            os.replace(tmp, arq)
        except OSError:
            pass
    return db


def _silencios_do_envelope(db, limiar_db: float, minimo_s: float) -> list[list[float]]:
    """Trechos [ini, fim] onde o pico fica abaixo do limiar por >= minimo_s."""
    import numpy as np
    if db is None or len(db) == 0:
        return []
    quieto = db < float(limiar_db)
    # bordas: +1 entra no silencio, -1 sai
    borda = np.diff(np.concatenate(([0], quieto.astype(np.int8), [0])))
    inicios = np.flatnonzero(borda == 1)
    fins = np.flatnonzero(borda == -1)
    minimo_janelas = max(1, int(round(minimo_s / ENVELOPE_PASSO_S)))
    fora = []
    for a, b in zip(inicios, fins):
        if b - a >= minimo_janelas:
            fora.append([round(float(a) * ENVELOPE_PASSO_S, 3), round(float(b) * ENVELOPE_PASSO_S, 3)])
    return fora


def silencios(src: Path, limiar_db: float = -32.0, minimo_s: float = 0.8,
              duracao: float = 0.0, aofracao=None, cancelado=None,
              cache: Path | None = None) -> list[list[float]]:
    """Trechos de silencio do audio de `src`.

    Tres coisas que faltavam e doem em video longo:

    PROGRESSO. O silencedetect percorre o arquivo inteiro. Medido aqui num
    .mp4 de 30 min e 2,1 GB: 93 segundos com a barra parada em "Analisando
    o audio". Com `-progress` a barra anda.

    CANCELAMENTO. Nao havia como desistir desses 93 segundos.

    CACHE. O resultado so depende do arquivo e dos dois parametros, e
    "Fazer tudo" logo depois de "Analisar silencios" repetia a conta
    inteira. Com o cache, a segunda vez e instantanea -- e se o app fechar
    no meio do trabalho, a analise nao precisa ser refeita na volta.
    """
    chave = {"impressao": _impressao_arquivo(src),
             "limiar": float(limiar_db), "minimo": float(minimo_s),
             "formato": 2}                      # 2: sai do envelope na regua do video
    if cache is not None:
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("chave") == chave:
                return [[float(a), float(b)] for a, b in d["silencios"]]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    # Desde 11/10/2026: o audio e decodificado UMA vez para um envelope de
    # picos (10 ms) que fica em cache ao lado deste arquivo; a deteccao para
    # qualquer limiar/minimo e um passo em numpy. Antes, cada combinacao de
    # parametros era uma passada inteira do silencedetect pelo arquivo.
    db = _envelope_audio(src, duracao, cache.parent if cache is not None else None,
                         aofracao=aofracao, cancelado=cancelado)
    fora = _silencios_do_envelope(db, limiar_db, minimo_s)

    if cache is not None:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache.with_suffix(".parte")
            tmp.write_text(json.dumps({"chave": chave, "silencios": fora}),
                           encoding="utf-8")
            os.replace(tmp, cache)
        except OSError:
            pass          # cache e conveniencia; nunca derruba a analise
    return fora


def manter(duracao: float, cortar: list[list[float]],
           margem: float = 0.15) -> list[list[float]]:
    """Inverte os trechos a remover, devolvendo o que fica."""
    blocos, t = [], 0.0
    for a, b in sorted(cortar):
        a, b = a + margem, b - margem
        if b - a <= 0.05:
            continue
        if a > t:
            blocos.append([t, min(a, duracao)])
        t = max(t, b)
    if t < duracao:
        blocos.append([t, duracao])
    return [x for x in blocos if x[1] - x[0] > 0.08]


# ---------------------------------------------------------------- legenda ----
def ass_do_projeto(p: dict, transcript: Path, destino: Path,
                   larg: int = 1080, alt: int = 1920,
                   blocos: list[list[float]] | None = None,
                   na_grade: bool = False) -> Path | None:
    """Gera o ASS usando o MESMO motor do preview: um unico renderizador.

    `larg`/`alt` sao o quadro de saida. O preset guarda posicao em
    PORCENTAGEM, entao o mesmo preset serve para o vertical e para o
    YouTube -- o que muda e so o tamanho do canvas.

    `blocos` sao os trechos MANTIDOS em tempo da FONTE: a MESMA lista que vai
    para o `select` do filtergraph. Ela e obrigatoria quando o video e
    cortado, porque o libass desenha DEPOIS do `select`+`setpts`, ou seja no
    relogio da SAIDA, enquanto a transcricao esta no da FONTE. Sem traduzir,
    a legenda atrasa um pouco mais a cada corte e o texto que cai depois da
    nova duracao nao aparece nunca. Quem chama tem de passar a mesma lista
    que mandou para o grafo -- nao uma lista recalculada, que poderia
    divergir.

    `na_grade`: o grafo corta por NUMERO DE QUADRO (`tempo.select_por_quadro`),
    que arredonda cada borda para um quadro. Com `na_grade=True` a legenda
    usa essas mesmas bordas (`tempo.tempos_mantidos`, fps do projeto ou 30
    como o grafo). So a exportacao passa True: a previa corta com `-ss/-t`,
    nao com select, e o quadro de um instante so nao tem corte.
    """
    leg = p.get("legenda") or {}
    estilo = leg.get("estilo")
    if not estilo or not transcript.exists():
        return None
    preset = PRESETS_LEG / ("%s.json" % estilo)
    if not preset.exists():
        raise RuntimeError("preset inexistente: %s" % estilo)
    if json.loads(preset.read_text(encoding="utf-8")).get("premium"):
        # legenda premium (gradiente, brilho): nao e ASS, e a camada do
        # Remotion feita por legenda_premium.camada() e posta no lugar dele
        return None

    bruto = json.loads(transcript.read_text(encoding="utf-8"))
    if blocos:
        originais = bruto.get("words") or []
        # A duracao nunca pode encurtar os blocos: `trechos()` prende tudo
        # dentro dela, e um projeto com duracao ausente apagaria a legenda
        # inteira em silencio.
        dur = float((p.get("video") or {}).get("duracao") or 0.0)
        dur = max(dur, max(float(b) for _, b in blocos))
        # so as PALAVRAS vao para a grade; as divisoes de tela (abaixo) seguem
        # com os blocos que o grafo recebe, como antes
        blocos_da_legenda = blocos
        if na_grade:
            fps = float((p.get("video") or {}).get("fps") or 30)
            blocos_da_legenda = tempo.tempos_mantidos(blocos, dur, fps)
        bruto["words"] = tempo.remapear_palavras(originais, blocos_da_legenda, dur)
        if originais and not bruto["words"]:
            logging.getLogger("vox").warning(
                "legenda vazia: nenhuma das %d palavras sobreviveu aos "
                "cortes", len(originais))
            return None
    # sempre um arquivo proprio: as palavras saem com os buracos fechados
    bruto["words"] = fechar_buracos(bruto.get("words") or [])
    destino.parent.mkdir(parents=True, exist_ok=True)
    palavras = destino.with_name(destino.stem + ".saida.json")
    palavras.write_text(json.dumps(bruto, ensure_ascii=False),
                        encoding="utf-8")

    args = [str(palavras), "--preset", str(preset), "--out", str(destino),
            "--largura", str(int(larg)), "--altura", str(int(alt))]
    if p.get("divisoes"):
        # tela dividida: a legenda vai para a divisa nesses trechos (tempo da saida)
        import dividir
        divs = dividir.divisoes_para_legenda(p, blocos)
        if divs:
            args += ["--divisoes", json.dumps(divs)]
    for k, v in (leg.get("ajustes") or {}).items():
        if isinstance(v, bool):
            v = "true" if v else "false"
        args += ["--sobrepor", "%s=%s" % (k, v)]
    r = ferramenta("caption_styles", *args)
    if r.returncode != 0 or not destino.exists():
        raise RuntimeError("legenda falhou: " + (r.stderr or "")[-700:])
    sem_sobreposicao(destino)
    return destino


def _ass_t(s: str) -> float:
    h, m, rest = s.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def _ass_fmt(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def sem_sobreposicao(ass: Path) -> int:
    """O fim de cada evento da legenda nunca passa do inicio do seguinte.

    O caption_styles comeca cada bloco 60 ms antes da 1a palavra (entrada com
    fade) e o fechar_buracos estica o bloco anterior ate o inicio da proxima
    palavra: os dois ficavam 0,06 s na tela juntos, no mesmo lugar, e o
    quadro saia "CUMPTERACESSO A ESSEPARA" (18,5 s, 12/10/2026). Vale para
    todo ASS gerado aqui (exportacao do app e versoes do agente). Eventos que
    comecam no MESMO instante (caixa + texto) nao se tocam. Devolve quantos
    fins foram cortados."""
    linhas = ass.read_text(encoding="utf-8-sig").splitlines()
    eventos = []   # (indice, camada, estilo, ini, fim, campos)
    for i, l in enumerate(linhas):
        if not l.startswith("Dialogue:"):
            continue
        campos = l[len("Dialogue:"):].split(",", 9)
        if len(campos) < 10:
            continue
        try:
            eventos.append([i, campos[0].strip(), campos[3], _ass_t(campos[1]), _ass_t(campos[2]), campos])
        except ValueError:
            continue
    cortes = 0
    grupos: dict = {}
    for e in eventos:
        grupos.setdefault((e[1], e[2]), []).append(e)
    for lista in grupos.values():
        lista.sort(key=lambda e: e[3])
        for e in lista:
            seguinte = next((x[3] for x in lista if x[3] > e[3] + 1e-6), None)
            if seguinte is not None and e[4] > seguinte + 1e-6:
                e[4] = seguinte
                e[5][2] = _ass_fmt(seguinte)
                linhas[e[0]] = "Dialogue:" + ",".join(e[5])
                cortes += 1
    if cortes:
        ass.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return cortes


def ass_para_ffmpeg(p: Path) -> str:
    """Caminho do ASS como o filtergraph do ffmpeg aceita no Windows.

    Duas armadilhas, nesta ordem:
      1. a barra invertida escapa dentro do filtergraph, entao C:\\Users
         chegava como C:Users. Por isso tudo vira barra normal.
      2. o dois-pontos separa opcoes de filtro, entao o "D:" do drive precisa
         de UMA barra invertida. Com duas (\\\\:) o ffmpeg le a barra escapada,
         o dois-pontos volta a separar opcoes e o caminho e cortado ao meio --
         foi o que quebrou o render com "Unable to parse original_size".
    """
    return str(p).replace("\\", "/").replace(":", r"\:")


# ------------------------------------------------------------------ zoom ----
# Rampa de entrada do zoom por trecho, em segundos: o tamanho do pulo de
# escala quando a enfase comeca. Meio segundo e o que parece intencional;
# instantaneo parece glitch e dois segundos nao chega a tempo da palavra.
RAMPA_ZOOM = 0.5


def expressao_zoom(p: dict, blocos: list[list[float]] | None) -> str:
    """A expressao `z` do zoompan: zoom global, zoom por trecho, ou os dois.

    O PULO DE GATO ESTA NO TEMPO. Os trechos vem do chat e da timeline em
    tempo da FONTE -- "a palavra 'importante' comeca em 16,1s do arquivo
    original". Mas o `select`/`setpts` do corte roda ANTES deste filtro,
    entao o `it` que o zoompan ve e o tempo da SAIDA. Sem converter, um zoom
    pedido para 16,1s cairia em 16,1s do video JA CORTADO, que pode ser outra
    frase inteira. `tempo.fonte_para_saida` e a mesma conversao que o player
    usa, entao a enfase cai na mesma palavra na tela e no arquivo.

    Devolve "" quando nao ha zoom nenhum -- o chamador nem adiciona o filtro.
    """
    auto = p.get("auto") or {}
    dur = max(1.0, float((p.get("video") or {}).get("duracao") or 1))
    mantidos = blocos if blocos else []

    termos: list[str] = []
    if auto.get("zoom_dinamico"):
        intens = float(auto.get("zoom_intensidade") or 1.06)
        fim = tempo.duracao_saida(mantidos, dur) or dur
        termos.append("min((%0.4f-1)*it/%0.2f,%0.4f)"
                      % (intens, fim, intens - 1))

    for z in (auto.get("zoom_trechos") or []):
        if not isinstance(z, dict):
            continue
        try:
            t0, t1 = float(z.get("t0")), float(z.get("t1"))
            k = float(z.get("intensidade") or 1.12)
        except (TypeError, ValueError):
            continue
        if t1 - t0 < 0.05 or k <= 1.0:
            continue
        # O trecho pedido pode cair em cima de um corte. Interseta com o que
        # sobrou e converte cada pedaco: assim a enfase vale no material que
        # existe, em vez de ser descartada calada por causa de um buraco.
        for a, b in tempo.trechos(mantidos, dur):
            lo, hi = max(a, t0), min(b, t1)
            if hi - lo < 0.05:
                continue
            sa = tempo.fonte_para_saida(lo, mantidos, dur)
            sb = tempo.fonte_para_saida(hi, mantidos, dur)
            if sa is None or sb is None or sb - sa < 0.05:
                continue
            rampa = max(0.1, min(RAMPA_ZOOM, (sb - sa) / 2.0))
            termos.append(
                "between(it,%.3f,%.3f)*%0.4f*min((it-%.3f)/%.3f,1)"
                % (sa, sb, k - 1.0, sa, rampa))

    # Zoom ALTERNADO entre blocos vizinhos (cortes invisiveis): a cada
    # emenda o enquadramento troca entre 1.0 e `zoom_alternado_intensidade`,
    # seco, sem rampa -- e o disfarce classico do jump cut. Em tempo da
    # SAIDA, por bloco mantido: os impares ganham o zoom. gte/lt (e nao
    # between) para o quadro exato da emenda pertencer a UM bloco so.
    # Gemeo: frontend/src/zoom.js (estadoZoom).
    termos += termos_zoom_alternado(auto, mantidos, dur)

    if not termos:
        return ""
    # O teto existe porque zoom global e zoom de trecho se somam no mesmo
    # instante: 1.3 + 1.12 passaria de qualquer coisa que se possa chamar de
    # enquadramento.
    return "min(1+%s,1.45)" % ("+".join(termos))


ZOOM_ALTERNADO_PADRAO = 1.07


def blocos_alternados(auto: dict, mantidos, dur: float) -> list[tuple[float, float, float]]:
    """(inicio, fim, extra) em tempo da SAIDA dos blocos que ganham o zoom
    alternado; vazio quando desligado ou quando ha um bloco so."""
    if not (auto or {}).get("zoom_alternado"):
        return []
    try:
        k = float(auto.get("zoom_alternado_intensidade") or ZOOM_ALTERNADO_PADRAO)
    except (TypeError, ValueError):
        k = ZOOM_ALTERNADO_PADRAO
    k = max(1.0, min(1.3, k))
    tr = tempo.trechos(mantidos, dur)
    if k <= 1.0 or len(tr) < 2:
        return []
    fora, acc = [], 0.0
    for i, (a, b) in enumerate(tr):
        if i % 2 == 1:
            fora.append((round(acc, 6), round(acc + (b - a), 6), round(k - 1.0, 4)))
        acc += b - a
    return fora


def termos_zoom_alternado(auto: dict, mantidos, dur: float) -> list[str]:
    return ["gte(it,%.6f)*lt(it,%.6f)*%0.4f" % (sa, sb, extra)
            for sa, sb, extra in blocos_alternados(auto, mantidos, dur)]


# "Zoom com tremor" (referencia 4): nos trechos com `tremor: true` o centro
# do enquadramento balanca um pouco -- senos de frequencias diferentes em x
# e y, amplitude pequena. Nao e aleatorio: e funcao do tempo, entao o
# preview (frontend/src/zoom.js) e o render dao o mesmo deslocamento.
TREMOR_AMPL = 0.012          # fracao da largura/altura
TREMOR_FX, TREMOR_FY = 41.0, 29.0


def expressoes_tremor(p: dict, blocos: list[list[float]] | None) -> tuple[str, str]:
    """(dx, dy) em FRACAO da largura/altura, no tempo da saida (`it`);
    ("", "") quando nenhum trecho tem tremor."""
    auto = p.get("auto") or {}
    dur = max(1.0, float((p.get("video") or {}).get("duracao") or 1))
    mantidos = blocos if blocos else []
    tx, ty = [], []
    for z in (auto.get("zoom_trechos") or []):
        if not isinstance(z, dict) or not z.get("tremor"):
            continue
        try:
            t0, t1 = float(z.get("t0")), float(z.get("t1"))
        except (TypeError, ValueError):
            continue
        for a, b in tempo.trechos(mantidos, dur):
            lo, hi = max(a, t0), min(b, t1)
            if hi - lo < 0.05:
                continue
            sa = tempo.fonte_para_saida(lo, mantidos, dur)
            sb = tempo.fonte_para_saida(hi, mantidos, dur)
            if sa is None or sb is None or sb - sa < 0.05:
                continue
            tx.append("between(it,%.3f,%.3f)*%.4f*sin(it*%.1f)" % (sa, sb, TREMOR_AMPL, TREMOR_FX))
            ty.append("between(it,%.3f,%.3f)*%.4f*cos(it*%.1f)" % (sa, sb, TREMOR_AMPL, TREMOR_FY))
    if not tx:
        return "", ""
    return "(%s)" % "+".join(tx), "(%s)" % "+".join(ty)


def filtro_zoompan(p: dict, blocos, larg: int, alt: int, fps) -> str:
    """O zoompan inteiro (z + tremor), ou "" sem zoom. Um so lugar para os
    dois pipelines (motor.construir_filtros e grafo.montar)."""
    z_expr = expressao_zoom(p, blocos)
    if not z_expr:
        return ""
    dx, dy = expressoes_tremor(p, blocos)
    x = "iw/2-(iw/zoom/2)" + (("+%s*iw" % dx) if dx else "")
    y = "ih/2-(ih/zoom/2)" + (("+%s*ih" % dy) if dy else "")
    return "zoompan=z='%s':d=1:x='%s':y='%s':s=%dx%d:fps=%s" % (z_expr, x, y, larg, alt, fps)


def janelas_pb(p: dict, blocos) -> list[tuple[float, float]]:
    """Trechos em preto e branco (`auto.pb_trechos`, tempo da fonte) no
    tempo da SAIDA."""
    auto = p.get("auto") or {}
    dur = max(1.0, float((p.get("video") or {}).get("duracao") or 1))
    mantidos = blocos if blocos else []
    fora = []
    for tr in (auto.get("pb_trechos") or []):
        if not (isinstance(tr, (list, tuple)) and len(tr) == 2):
            continue
        try:
            t0, t1 = float(tr[0]), float(tr[1])
        except (TypeError, ValueError):
            continue
        for a, b in tempo.trechos(mantidos, dur):
            lo, hi = max(a, t0), min(b, t1)
            if hi - lo < 0.05:
                continue
            sa = tempo.fonte_para_saida(lo, mantidos, dur)
            sb = tempo.fonte_para_saida(hi, mantidos, dur)
            if sa is not None and sb is not None and sb - sa >= 0.05:
                fora.append((round(sa, 3), round(sb, 3)))
    return fora


def filtro_pb(p: dict, blocos) -> str:
    """`hue=s=0` so nos trechos em preto e branco; "" sem nenhum."""
    jan = janelas_pb(p, blocos)
    if not jan:
        return ""
    return "hue=s=0:enable='%s'" % "+".join("between(t,%.3f,%.3f)" % j for j in jan)


# ----------------------------------------------------------------- render ----
def construir_filtros(p: dict, caps: dict, ass: Path | None,
                      marca: Path | None, blocos: list[list[float]] | None,
                      larg: int, alt: int) -> tuple[str, str]:
    """Monta o grafo de video e o de audio.

    A ordem importa: tonemap -> escala/enquadramento -> zoom -> legenda ->
    marca -> setparams. O setparams fica por ultimo porque o overlay da marca
    apaga as propriedades de cor definidas antes dele.
    """
    v = p["video"]
    auto = p.get("auto") or {}
    partes = []

    if blocos:
        sel = "+".join("between(t,%.3f,%.3f)" % (a, b) for a, b in blocos)
        partes.append("select='%s',setpts=N/FRAME_RATE/TB" % sel)

    if v.get("hdr"):
        partes.append(TONEMAP)

    partes.append("scale=%d:%d:force_original_aspect_ratio=increase" % (larg, alt))
    partes.append("crop=%d:%d" % (larg, alt))

    zp = filtro_zoompan(p, blocos, larg, alt, v.get("fps") or 30)
    if zp:
        # zoompan e nao crop: crop so aceita x/y variaveis no tempo, nao w/h.
        partes.append(zp)
    pb = filtro_pb(p, blocos)
    if pb:
        partes.append(pb)

    if ass is not None:
        # `ass=` (e nao `subtitles=`) com nome relativo, rodando com cwd na
        # pasta do arquivo: e exatamente o que o caption_preview usa, entao
        # preview e render chegam ao libass pelo mesmo caminho. De quebra,
        # some o inferno de escapar "D:\" dentro do filtergraph.
        partes.append("ass=%s" % ass.name)

    vf = ",".join(partes)
    if marca is not None:
        vf = "[0:v]%s[base];[base][1:v]overlay=0:0,%s[v]" % (vf, SETPARAMS)
    else:
        vf = "[0:v]%s,%s[v]" % (vf, SETPARAMS)

    return vf, filtro_audio(p, blocos,
                            float((p.get('video') or {}).get('fps') or 0))


# Duracao do fade em cada emenda de corte, em segundos.
#
# O `aselect` e um corte seco: a onda salta de um valor para outro e o
# ouvido registra isso como um ESTALO. 10ms e curto demais para soar como
# uma queda de volume (a silaba nao perde nada) e longo o bastante para a
# transicao deixar de ser um degrau. O mesmo numero e usado no preview, em
# Preview.jsx -- se mudar aqui, mude la.
FADE_EMENDA = 0.010


def envelope_emendas(blocos: list[list[float]] | None) -> str | None:
    """Expressao de `volume` que suaviza cada emenda, em tempo de SAIDA.

    Depois do `aselect,asetpts` a linha do tempo ja e a da saida: os trechos
    estao colados. As emendas ficam nos tempos acumulados, e em cada uma a
    onda da um salto. Aqui o ganho desce e sobe em rampa em volta de cada
    uma -- inclusive do inicio e do fim do video, que sao emendas contra o
    silencio.

    Devolve None quando nao ha emenda (sem corte, nada a suavizar).
    """
    if not blocos or len(blocos) < 1:
        return None
    d = FADE_EMENDA
    # tempos de saida onde a onda salta: 0, cada junta, e o fim
    pontos = [0.0]
    acc = 0.0
    for a, b in blocos:
        acc += b - a
        pontos.append(round(acc, 6))
    if len(pontos) < 2:
        return None
    # ganho = o menor dos ganhos de cada emenda; longe de todas, vale 1
    partes = ["min(1,abs(t-%.6f)/%.4f)" % (s, d) for s in pontos]
    expr = partes[0]
    for x in partes[1:]:
        expr = "min(%s,%s)" % (expr, x)
    return "volume='%s':eval=frame" % expr


def faixas_de_amostra(blocos, duracao: float, fps: float, sr: int = 48000):
    """Trechos mantidos como faixas de AMOSTRA, ou lista vazia."""
    return tempo.amostras_mantidas(blocos, duracao, fps, sr) if blocos else []


def filtro_audio(p: dict, blocos: list[list[float]] | None,
                 fps: float = 0, sr: int = 48000) -> str:
    """Cadeia de audio: corte por amostra, fade nas emendas e tratamento.

    O CORTE E POR AMOSTRA, nao por tempo. Duas coisas que o `aselect` nao
    fazia, as duas medidas neste projeto:

    1. EXATIDAO. O aselect escolhe QUADROS DE AUDIO (~21ms a 48kHz). Cada
       emenda perdia uma fracao de quadro e, somando tres trechos, a trilha
       saia 0,1s mais curta que o video -- e, com `-shortest`, levava o video
       junto. `atrim` com start_sample/end_sample corta na amostra: 1600 por
       quadro a 48kHz/30fps, exato.

    2. O ATRASO DA ORIGEM. Gravacao de celular traz a trilha comecando depois
       do video -- 181,7ms no arquivo em que isto foi medido. O `asetpts`
       renumerava do zero e jogava o atraso fora: a fala saia 182ms
       ADIANTADA em relacao a imagem, do inicio ao fim. `adelay` repoe esse
       silencio antes de cortar; so entao a amostra 0 corresponde ao quadro 0.

    Depois do corte vem o fade das emendas, e so depois o tratamento (ruido,
    voz, loudness) -- nessa ordem porque o loudnorm desfaria a rampa.
    """
    auto = p.get("auto") or {}
    v = p.get("video") or {}
    dur = float(v.get("duracao") or 0)
    faixas = faixas_de_amostra(blocos, dur, fps, sr)

    # ---- tratamento, igual com ou sem corte ----
    pos = []
    # trilha A1 muda na timeline: o arquivo sai sem som (o contrario do que
    # a pessoa ve/ouve no preview seria mentira)
    if ((p.get("trilhas") or {}).get("A1") or {}).get("muda"):
        pos.append("volume=0")
    env = envelope_emendas(tempo.tempos_mantidos(blocos, dur, fps))         if faixas and fps else None
    if env:
        pos.append(env)
    if auto.get("reduzir_ruido"):
        pos.append("afftdn=nf=-25")
    if auto.get("melhorar_voz"):
        pos.append("highpass=f=90,lowpass=f=12000,"
                   "equalizer=f=220:t=q:w=1.2:g=-2,"
                   "equalizer=f=3200:t=q:w=1.4:g=3")
    if auto.get("normalizar", True):
        # linear=false: com linear=true o loudnorm preserva picos acima de 1.0
        # que a origem trouxe, e o audio sai clipado em 0 dBFS.
        pos.append("loudnorm=I=-14:TP=-1.5:LRA=11:linear=false")
    # level=false, senao o alimiter renormaliza a saida de volta ao teto.
    pos.append("alimiter=limit=0.891:level=false")
    pos.append("aresample=%d" % sr)

    a1 = (p.get("trilhas") or {}).get("A1") or {}
    if a1.get("desvinculada"):
        # sem o envelope das emendas da V1: aqui cada trecho traz o proprio fade
        pos_d = [x for x in pos if x != env]
        return filtro_audio_trechos(p, faixas, dur, pos_d, sr)

    if not faixas:
        return "[0:a]" + ",".join(pos) + "[a]"

    # ---- corte por amostra ----
    entrada = ["aresample=%d" % sr]
    atraso = float(v.get("audio_inicio") or 0)
    if atraso > 0.0005:
        entrada.append("adelay=%.3f:all=1" % (atraso * 1000.0))

    n = len(faixas)
    partes = ["[0:a]%s,asplit=%d%s" % (",".join(entrada), n,
                                       "".join("[c%d]" % i for i in range(n)))]
    for i, (a, b) in enumerate(faixas):
        partes.append("[c%d]atrim=start_sample=%d:end_sample=%d,"
                      "asetpts=N/SR/TB[t%d]" % (i, a, b, i))
    partes.append("%sconcat=n=%d:v=0:a=1[corte]"
                  % ("".join("[t%d]" % i for i in range(n)), n))
    # apad fica como PROTECAO, nao como correcao: a soma das amostras ja bate
    # com os quadros do video. Se algum filtro adiante encurtar por conta
    # propria, o `-shortest` ainda termina no video.
    partes.append("[corte]%s,apad[a]" % ",".join(pos))
    return ";".join(partes)


def filtro_audio_trechos(p: dict, faixas: list, dur: float, pos: list[str],
                         sr: int = 48000) -> str:
    """A1 desvinculada (CONTRATO-VERSAO-MAO.md, secao 4): o audio sai SO dos
    `audio_trechos` -- {t0, t1 (FONTE), em (SAIDA), volume, fade_in, fade_out}.

    Cada trecho: corte por amostra na fonte, volume, fades e `adelay` ate o
    `em`. Uma base muda do tamanho EXATO da saida (soma das faixas da V1, ou
    o video inteiro) entra primeiro no `amix` com duration=first: e ela que
    fixa o comprimento, e buraco entre trechos vira silencio. normalize=0
    para o amix nao dividir o volume pelo numero de entradas. A mesma regra
    roda no preview (frontend/src/audio_trechos.js, `tocarEm`).
    """
    v = p.get("video") or {}
    total = sum(b - a for a, b in faixas) if faixas else int(round(dur * sr))
    total = max(1, int(total))
    trechos = []
    for t in p.get("audio_trechos") or []:
        try:
            t0 = max(0.0, float(t.get("t0") or 0))
            t1 = min(float(t.get("t1") or 0), dur) if dur else float(t.get("t1") or 0)
            em = max(0.0, float(t.get("em") or 0))
        except (TypeError, ValueError):
            continue
        a, b = int(round(t0 * sr)), int(round(t1 * sr))
        ini = int(round(em * sr))
        if b - a < 1 or ini >= total:
            continue
        b = min(b, a + (total - ini))      # nada passa do fim da saida
        trechos.append((a, b, ini, t))

    entrada = ["aresample=%d" % sr]
    atraso = float(v.get("audio_inicio") or 0)
    if atraso > 0.0005:
        entrada.append("adelay=%.3f:all=1" % (atraso * 1000.0))
    n = len(trechos)
    partes = ["[0:a]%s,asplit=%d%s" % (",".join(entrada), n + 1,
                                       "".join("[c%d]" % i for i in range(n + 1)))]
    # base muda: o proprio audio a volume 0, completado e cortado no total
    partes.append("[c0]volume=0,apad,atrim=end_sample=%d,asetpts=N/SR/TB[b]" % total)
    for i, (a, b, ini, t) in enumerate(trechos):
        n_am = b - a
        len_s = n_am / sr
        f = ["atrim=start_sample=%d:end_sample=%d" % (a, b), "asetpts=N/SR/TB"]
        vol = t.get("volume")
        vol = 1.0 if vol is None else max(0.0, min(2.0, float(vol)))
        if abs(vol - 1.0) > 1e-6:
            f.append("volume=%.4f" % vol)
        fi = max(0.0, min(len_s, float(t.get("fade_in") or 0)))
        fo = max(0.0, min(len_s - fi, float(t.get("fade_out") or 0)))
        if fi > 0.0005:
            f.append("afade=t=in:st=0:d=%.4f" % fi)
        if fo > 0.0005:
            f.append("afade=t=out:st=%.4f:d=%.4f" % (len_s - fo, fo))
        if ini > 0:
            # adelay em AMOSTRAS (sufixo S): exato como o atrim
            f.append("adelay=%dS:all=1" % ini)
        partes.append("[c%d]%s[t%d]" % (i + 1, ",".join(f), i))
    partes.append("[b]%samix=inputs=%d:duration=first:dropout_transition=0:"
                  "normalize=0[mix]" % ("".join("[t%d]" % i for i in range(n)), n + 1))
    partes.append("[mix]%s,apad[a]" % ",".join(pos))
    return ";".join(partes)


def duracao_de(src: Path) -> float:
    r = rodar([caminhos.ffprobe_exe(), "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", str(src)], timeout=120)
    try:
        return float((r.stdout or "0").strip())
    except ValueError:
        return 0.0
