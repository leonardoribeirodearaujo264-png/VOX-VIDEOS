"""Copia leve de edicao: o video que a tela reproduz enquanto se edita.

Por que existe (medido em 12/10/2026, i5-3470 4 nucleos, Intel HD 2500):
o video do iPhone e HEVC 10 bits 1080x1920 60 fps HLG. Decodificar so na
CPU anda a 0,515x; a conversao antiga na importacao (libx264 crf16 em
resolucao cheia) andava a 0,257x -- 37 minutos para 9:30 de video. E o
proxy rodava AO MESMO TEMPO, a partir do mesmo original, disputando os 4
nucleos; quando a conversao acabava a tela pedia outro proxy e levava 409.

Agora e UMA passada so a partir do original:
  - `fps=30` antes de tudo (metade dos quadros a filtrar num video 60 fps);
  - `scale` para 720 no lado curto antes de qualquer outro filtro;
  - HDR so ganha a etiqueta bt709 (sem tonemap: ver `filtro`);
  - saida em MP4 fragmentado, que a tela ja consegue tocar enquanto cresce.
O original fica intacto em source/ e e dele que a exportacao le.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

import caminhos
import locais
import motor

LADO_CURTO = 720
CRF = "28"
NOME = "preview.mp4"
NOME_PARTE = "preview.parte.mp4"
NOME_AUDIO = "audio.m4a"

# MP4 fragmentado: cada keyframe fecha um pedaco tocavel, entao o arquivo
# serve para a tela antes de terminar. No fim vira MP4 normal por remux.
FRAGMENTADO = "+frag_keyframe+empty_moov+default_base_moof"

_LOG = logging.getLogger("vox")
# deteccao de hardware em memoria tambem, para nao ler o JSON toda vez
_DECODIF: dict[str, str] = {}


# ------------------------------------------------------------- sondagem ----
def sondar(src: Path) -> dict:
    """O que decide se precisa de copia: codec, bits, HDR e tamanho."""
    r = motor.rodar([caminhos.ffprobe_exe(), "-v", "error", "-show_format",
                     "-show_streams", "-of", "json", str(src)])
    try:
        d = json.loads(r.stdout or "{}")
    except ValueError:
        d = {}
    st = d.get("streams") or []
    v = next((s for s in st if s.get("codec_type") == "video"), {})
    a = next((s for s in st if s.get("codec_type") == "audio"), None)
    rot = 0
    for sd in v.get("side_data_list") or []:
        if sd.get("rotation") is not None:
            rot = int(sd["rotation"])
    w, h = int(v.get("width", 0) or 0), int(v.get("height", 0) or 0)
    if rot in (90, -90, 270, -270):
        w, h = h, w
    fr = (v.get("r_frame_rate") or "0/1").split("/")
    try:
        fps = float(fr[0]) / float(fr[1]) if len(fr) == 2 and float(fr[1]) else 0.0
    except ValueError:
        fps = 0.0
    pix = str(v.get("pix_fmt") or "")
    bits = int(v.get("bits_per_raw_sample") or 0) or (10 if "10" in pix else 12 if "12" in pix else 8)
    return {"codec": str(v.get("codec_name") or "").lower(), "pix_fmt": pix,
            "bits": bits, "largura": w, "altura": h, "fps": round(fps, 3),
            "hdr": v.get("color_transfer") in ("arib-std-b67", "smpte2084"),
            "tem_audio": bool(a),
            "codec_audio": str((a or {}).get("codec_name") or "").lower(),
            "duracao": float((d.get("format") or {}).get("duration") or 0)}


def compativel(info: dict) -> bool:
    """Video que o navegador toca direto e esta CPU aguenta: sem copia."""
    w, h = int(info.get("largura") or 0), int(info.get("altura") or 0)
    return (info.get("codec") == "h264" and info.get("pix_fmt") in ("yuv420p", "yuvj420p")
            and not info.get("hdr") and 0 < max(w, h) <= 1920 and 0 < min(w, h) <= 1080)


# ---------------------------------------------- decodificacao por hardware ----
def _arquivo_cache() -> Path:
    return Path(locais.DADOS) / "decodificacao.json"


def _ler_cache() -> dict:
    try:
        return json.loads(_arquivo_cache().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _testar(src: Path, hw: str) -> bool:
    """Decodifica 1 s do PROPRIO arquivo com esse acelerador.

    Sucesso so com codigo 0 e sem "Failed"/"Error" no log: quando o driver
    nao tem o perfil (HD 2500 com HEVC 10 bits), o ffmpeg avisa "Failed
    setup" e cai para a CPU devolvendo 0 -- o codigo sozinho mentiria.
    """
    try:
        r = subprocess.run(
            [caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "warning",
             "-hwaccel", hw, "-i", str(src), "-t", "1", "-an",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
            encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    err = r.stderr or ""
    ruim = ("Failed", "Error", "hwaccel initialisation returned error")
    return r.returncode == 0 and not any(x in err for x in ruim)


def decodificador(src: Path, codec: str, bits: int = 8) -> str | None:
    """O `-hwaccel` que funciona nesta maquina para esse codec, ou None (CPU).

    Testado UMA vez por maquina e por codec+bits; o resultado fica em
    DADOS/decodificacao.json. Sem hwaccel_output_format: os quadros voltam
    para a memoria comum e os filtros de CPU continuam funcionando.
    """
    chave = "%s-%dbit" % (codec or "?", int(bits or 8))
    if chave in _DECODIF:
        v = _DECODIF[chave]
        return None if v == "cpu" else v
    cache = _ler_cache()
    if chave in cache:
        _DECODIF[chave] = cache[chave]
        return None if cache[chave] == "cpu" else cache[chave]
    achado = "cpu"
    for hw in ("d3d11va", "dxva2", "qsv"):
        if _testar(src, hw):
            achado = hw
            break
    _DECODIF[chave] = achado
    cache[chave] = achado
    try:
        _arquivo_cache().parent.mkdir(parents=True, exist_ok=True)
        _arquivo_cache().write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except OSError:
        pass
    _LOG.info("decodificacao de %s: %s", chave, achado)
    return None if achado == "cpu" else achado


# ------------------------------------------------------------- comandos ----
def filtro(info: dict, lado: int = LADO_CURTO) -> str:
    """fps -> scale -> (tonemap) -> setparams. A ordem e o ganho."""
    w, h = int(info.get("largura") or 0), int(info.get("altura") or 0)
    partes = []
    if float(info.get("fps") or 0) > 30.5:
        partes.append("fps=30")
    if w and h and min(w, h) > lado:
        partes.append("scale=%d:-2" % lado if w <= h else "scale=-2:%d" % lado)
    else:
        partes.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
    if info.get("hdr"):
        # SEM tonemap na copia de edicao. Medido em 12/10/2026 (3 min de
        # iPhone HEVC HLG, i5-3470): com motor.TONEMAP depois de fps+scale
        # 720 = 0,073x; sem ele (format+setparams) = 0,692x, ~10x mais
        # rapido, cores um pouco mais chapadas mas boas para editar (quadro
        # comparado). zscale sem linearizar: 0,087x e estourado, recusado.
        # O tonemap completo continua so na exportacao, que le o original.
        partes += ["format=yuv420p", motor.SETPARAMS]
    return ",".join(partes)


def comando(src: Path, saida: Path, info: dict, hw: str | None = None,
            lado: int = LADO_CURTO) -> list[str]:
    """Argumentos do ffmpeg (sem o executavel) para a passada unica."""
    entrada = (["-hwaccel", hw] if hw else []) + ["-i", str(src)]
    return ["-y", "-threads", "0", *entrada,
            "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", filtro(info, lado),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", CRF,
            "-pix_fmt", "yuv420p", "-g", "30", "-threads", "0",
            "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", FRAGMENTADO, "-f", "mp4", str(saida)]


def extrair_audio(src: Path, dst: Path) -> bool:
    """Audio primeiro, em segundos: a transcricao nao espera o video."""
    parte = dst.with_name("audio.parte.m4a")
    dst.parent.mkdir(parents=True, exist_ok=True)
    for codec in (["-c:a", "copy"], ["-c:a", "aac", "-b:a", "128k"]):
        parte.unlink(missing_ok=True)
        r = motor.ff(["-y", "-i", str(src), "-vn", "-map", "0:a:0", *codec,
                      "-movflags", "+faststart", str(parte)], timeout=600)
        if r.returncode == 0 and parte.exists() and parte.stat().st_size > 0:
            parte.replace(dst)
            return True
    parte.unlink(missing_ok=True)
    return False


def finalizar(parte: Path, dst: Path) -> None:
    """MP4 fragmentado -> MP4 normal com o indice na frente (copia, segundos)."""
    tmp = dst.with_name("preview.remux.mp4")
    tmp.unlink(missing_ok=True)
    r = motor.ff(["-y", "-i", str(parte), "-c", "copy",
                  "-movflags", "+faststart", str(tmp)], timeout=600)
    if r.returncode != 0 or not tmp.exists():
        tmp.unlink(missing_ok=True)
        raise RuntimeError("não consegui fechar a cópia de edição: "
                           + (r.stderr or "")[-400:])
    tmp.replace(dst)
    parte.unlink(missing_ok=True)


def descartar_orfas(pastas) -> int:
    """Copias pela metade de um app fechado no meio: nao ha tarefa viva
    para elas (o registro de tarefas e so memoria), entao vao para o lixo
    e a copia recomeca quando o projeto abrir. Nao existe trava em arquivo."""
    n = 0
    for pasta in pastas:
        for nome in (NOME_PARTE, "preview.remux.mp4", "audio.parte.m4a"):
            f = Path(pasta) / nome
            try:
                if f.exists():
                    f.unlink()
                    n += 1
            except OSError:
                pass
    return n
