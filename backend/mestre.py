"""Copia mestre: o video do cliente em 1080p, 30 fps, SDR, feita UMA vez.

Por que existe (medido em 28/10/2026, i5-3470 4 nucleos, iPhone 4K 120 fps HDR
HLG de 58 s): so decodificar o HEVC 4K anda a 28 quadros/s, e cada exportacao
decodificava o original inteiro de novo, mais o ajuste de cor HDR: 25 minutos
para 54 s de video. A copia leve de 720p (copia_edicao.py) nao serve para
entregar: sai sem ajuste de cor (cores lavadas) e em 720p (imagem mole).

O mestre e o que a exportacao precisa e nada alem: o mesmo enquadramento que a
exportacao faria (cobrir o canvas), 30 fps, a mesma conversao HDR -> SDR do
original, H.264 de alta qualidade. Feito na primeira exportacao do projeto; as
seguintes leem dele. O original continua intacto em source/.

So serve quando nada precisa do original em resolucao cheia: fonte do mesmo
formato da saida (9:16 num 9:16), sem fundo trocado (o recorte da pessoa).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import motor

NOME = "video_mestre.mp4"
NOME_FICHA = "video_mestre.json"
NOME_PARTE = "video_mestre.parte.mp4"
CRF = "16"
# o excedente que o "cobrir" corta: acima disso o mestre perderia area util
# (um 16:9 num 9:16 precisa do 4K para nao ampliar), entao fica o original
SOBRA_MAXIMA = 1.12


def necessario(pj: dict, larg: int, alt: int) -> bool:
    """Fonte pesada: HDR, mais de 30 fps ou bem mais pixels do que a saida."""
    sw, sh = int(pj.get("largura") or 0), int(pj.get("altura") or 0)
    return bool(pj.get("hdr")) or float(pj.get("fps") or 0) > 30.5 or sw * sh > 1.5 * larg * alt


def serve(pj: dict, larg: int, alt: int) -> bool:
    """O mestre no tamanho da saida nao amplia nada e nao joga area util fora."""
    sw, sh = int(pj.get("largura") or 0), int(pj.get("altura") or 0)
    if not sw or not sh:
        return False
    esc = max(larg / sw, alt / sh)                      # fator do "cobrir"
    return esc <= 1.0 and sw * esc <= larg * SOBRA_MAXIMA and sh * esc <= alt * SOBRA_MAXIMA


def filtro(pj: dict, larg: int, alt: int) -> str:
    partes = []
    if float(pj.get("fps") or 0) > 30.5:
        partes.append("fps=30")
    # reduz ANTES do ajuste de cor (o 4K tem 4x os pixels da saida)
    partes.append("scale=%d:%d:force_original_aspect_ratio=increase:force_divisible_by=2" % (larg, alt))
    if pj.get("hdr"):
        partes.append(motor.filtro_hdr_sdr({"hdr": True, "transferencia": pj.get("transferencia")}))
    else:
        partes.append("format=yuv420p")
    partes += ["crop=%d:%d" % (larg, alt), motor.SETPARAMS]
    return ",".join(partes)


def comando(src: Path, saida: Path, pj: dict, larg: int, alt: int, audio_aac: bool) -> list[str]:
    return ["-y", "-threads", "0", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", filtro(pj, larg, alt),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", CRF, "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-g", "30",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            # AAC de origem passa sem recodificar (uma geracao a menos); o resto vira AAC
            *(["-c:a", "copy"] if audio_aac else ["-c:a", "aac", "-b:a", "256k"]),
            "-movflags", "+faststart", "-f", "mp4", str(saida)]


def _ficha(src: Path, larg: int, alt: int) -> dict:
    st = src.stat()
    return {"origem": src.name, "tamanho": st.st_size, "mtime": int(st.st_mtime), "larg": larg, "alt": alt}


def usar(trab: Path, pj: dict, larg: int, alt: int) -> dict | None:
    """O mestre pronto e valido para esta saida: o que sobrescreve o projeto.json
    na montagem (como a copia leve), ou None. Valido = existe, e do MESMO original
    (tamanho e data) e do mesmo canvas."""
    arq = Path(trab) / "entrada" / NOME
    ficha = Path(trab) / "entrada" / NOME_FICHA
    src = Path(trab) / str(pj.get("fonte") or "")
    try:
        if not arq.is_file() or arq.stat().st_size == 0 or not src.is_file():
            return None
        if json.loads(ficha.read_text(encoding="utf-8")) != _ficha(src, larg, alt):
            return None
    except (OSError, ValueError):
        return None
    # o mestre so baixa para 30 quando a fonte passa de 30,5 fps (24 e 25 fps ficam como sao)
    fps = 30 if float(pj.get("fps") or 0) > 30.5 else float(pj.get("fps") or 30)
    return {"largura": larg, "altura": alt, "fps": fps, "rotacao": 0, "hdr": False,
            "fonte_usada": "entrada/" + NOME}


def garantir(trab: Path, pj: dict, larg: int, alt: int, progresso=None, cancelado=None) -> bool:
    """Cria o mestre se a fonte for pesada e ele servir. True = existe e vale.
    `progresso(fracao, texto)` alimenta a barra da exportacao."""
    trab = Path(trab)
    if not (necessario(pj, larg, alt) and serve(pj, larg, alt)):
        return False
    if usar(trab, pj, larg, alt) is not None:
        return True
    import copia_edicao
    src = trab / str(pj["fonte"])
    dur = float(pj.get("duracao") or 0)
    info = copia_edicao.sondar(src)
    parte = trab / "entrada" / NOME_PARTE
    destino = trab / "entrada" / NOME
    parte.unlink(missing_ok=True)

    def andou(f: float) -> None:
        if progresso:
            progresso(f, "preparando a cópia em 1080p (só na primeira exportação): %d%%" % int(f * 100))

    try:
        r = motor.ff_ao_vivo(comando(src, parte, pj, larg, alt, info.get("codec_audio") == "aac"),
                             duracao=float(info.get("duracao") or dur), aofracao=andou,
                             cancelado=cancelado, timeout=7200)
        if r.returncode != 0 or not parte.is_file() or parte.stat().st_size == 0:
            raise RuntimeError("não consegui preparar a cópia em 1080p: " + (r.stderr or "")[-600:])
        os.replace(parte, destino)
        (trab / "entrada" / NOME_FICHA).write_text(json.dumps(_ficha(src, larg, alt)), encoding="utf-8")
    finally:
        parte.unlink(missing_ok=True)
    return True
