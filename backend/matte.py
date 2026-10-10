"""Recorte da pessoa para a exportacao.

LICENCA -- o motivo desta implementacao existir:

O RobustVideoMatting era rapido (0,03 s/quadro) e estavel no tempo, mas e
**GPL-3.0**: usa-lo obrigaria a abrir o codigo deste editor, inclusive se ele
for oferecido a clientes. Foi removido.

No lugar entra o U2-Net (U2NETP), carregado pelo `rembg` (MIT); os pesos sao
Apache-2.0. Da para entregar comercialmente sem abrir nada.

O preco e alto e honesto: nesta maquina, **1,0 s por quadro** contra 0,03 do
modelo GPL -- cerca de 18 minutos para 35 s de video, em vez de 1. A causa
nao e o modelo: e nao haver GPU. Com uma placa NVIDIA o BiRefNet (MIT) roda
em tempo comparavel e com borda bem melhor no cabelo.

Duas economias que mantem isso utilizavel:
  * o modelo trabalha em 320x320 fixo (e o tamanho de entrada dele); a
    mascara e ampliada depois, entao processar o quadro maior nao melhora
    nada e so custa tempo;
  * `passo` segmenta 1 quadro a cada N e reaproveita a mascara nos vizinhos.
    O U2NETP nao tem estado recorrente, entao a mascara ja oscila de um
    quadro para o outro; repetir por 2 quadros troca uma oscilacao por outra
    e corta o tempo pela metade.

O preview NAO usa este modelo: usa o MediaPipe Selfie (Apache-2.0) no
navegador, a 30 quadros por segundo. Os dois compartilham a matematica de
composicao (composicao.py / composicao.js), entao posicao, escala e tempo
batem; o que muda e a qualidade da borda, melhor no arquivo final.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402

RAIZ = caminhos.RAIZ
# "recorte", nao "rembg": a pasta guarda os PESOS do u2netp, e o CI barra
# qualquer item chamado rembg no pacote (execucao #4 da v1.0.5).
MODELOS = caminhos.MODELOS / "recorte"
MODELO_ARQ = MODELOS / "models" / "u2netp" / "u2netp.onnx"

LADO = 320            # entrada fixa do U2NETP
MEDIA, DESVIO = 0.485, 0.229


def disponivel() -> bool:
    """Os pesos baixam sob demanda; aqui so dizemos se ja estao em cache."""
    return MODELO_ARQ.exists()


def baixar(progresso=None) -> None:
    """Puxa os pesos (4,4 MB), se eles ainda nao vieram com a instalacao.

    O recorte NAO usa o rembg: a inferencia roda direto no onnxruntime, em
    `_sessao()`. O rembg entrava aqui so como baixador dos pesos -- e
    arrastava scipy, scikit-image, pymatting, numba e llvmlite junto, 335 MB
    que o app nunca importa.

    O instalador entrega os pesos prontos, entao este caminho nao deve rodar
    na maquina do cliente. Ele fica para quem desenvolve e para uma
    instalacao incompleta, e usa o rembg so se ele existir.
    """
    if MODELO_ARQ.exists():
        if progresso:
            progresso(1.0)
        return
    os.environ.setdefault("U2NET_HOME", str(MODELOS))
    if progresso:
        progresso(0.0)
    try:
        from rembg import new_session
    except ImportError:
        raise RuntimeError(
            "Faltam os arquivos do recorte de fundo e nao da para baixa-los "
            "nesta instalacao. Rode o instalador de novo: ele traz os "
            "arquivos prontos.\nEsperado em: %s" % MODELO_ARQ) from None
    new_session("u2netp")
    if progresso:
        progresso(1.0)


def _sessao():
    import onnxruntime as ort
    if not MODELO_ARQ.exists():
        baixar()
    so = ort.SessionOptions()
    # Metade dos nucleos, no maximo 4. Com todos, o onnxruntime reserva
    # arena de memoria por thread e o recorte morreu com MemoryError pedindo
    # 1,17 MiB numa maquina com 3 GB livres -- nao era falta de memoria no
    # total, era fragmentacao entre arenas. Metade das threads leva alguns
    # minutos a mais e nao derruba o render do cliente.
    so.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 4) // 2))
    return ort.InferenceSession(str(MODELO_ARQ), so,
                                providers=["CPUExecutionProvider"])


def gerar(src: Path, destino: Path, env: dict, duracao: float, fps: float,
          contencao: float = 0.55, borda: float = 2.0,
          passo: int = 2, progresso=None) -> Path:
    """Escreve `destino` (mp4 em tons de cinza) com o alfa da pessoa."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    sessao = _sessao()
    nome_ent = sessao.get_inputs()[0].name

    leitor = subprocess.Popen(
        [caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", str(src),
         "-vf", "scale=%d:%d" % (LADO, LADO), "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        creationflags=caminhos.SEM_JANELA)

    escritor = subprocess.Popen(
        [caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
         "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (LADO, LADO),
         "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
         "-pix_fmt", "yuv420p", str(destino)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        creationflags=caminhos.SEM_JANELA)

    tam = LADO * LADO * 3
    total = max(1, int(duracao * fps))
    lim = max(0.05, min(0.95, contencao))
    n = 0
    ultima = None
    try:
        while True:
            bruto = leitor.stdout.read(tam)
            if not bruto or len(bruto) < tam:
                break
            if n % max(1, passo) == 0 or ultima is None:
                q = np.frombuffer(bruto, np.uint8).reshape(LADO, LADO, 3)
                x = (q.astype(np.float32) / 255.0 - MEDIA) / DESVIO
                x = np.transpose(x, (2, 0, 1))[None]
                pha = sessao.run(None, {nome_ent: x})[0][0, 0]
                mn, mx = float(pha.min()), float(pha.max())
                pha = (pha - mn) / (mx - mn + 1e-8)
                # mesmo remapeamento do preview (segmentacao.js): aperta a
                # transicao em volta do limiar sem serrilhar a borda
                a = np.clip((pha - lim) / (1 - lim), 0, 1)
                ultima = (a * a * (3 - 2 * a) * 255).astype(np.uint8)
            escritor.stdin.write(ultima.tobytes())
            n += 1
            if progresso and n % 5 == 0:
                progresso(min(1.0, n / total))
    finally:
        try:
            escritor.stdin.close()
        except Exception:
            pass
        escritor.wait()
        leitor.stdout.close()
        leitor.wait()

    if not destino.exists() or destino.stat().st_size < 1024:
        raise RuntimeError("recorte nao gerou arquivo utilizavel")
    return destino


def medias_de_cor(src: Path, env: dict, instantes: list[float]) -> list[float]:
    """Media RGB do video em alguns instantes, para o color match.

    Amostra poucos quadros de proposito: a media de cor de uma cena nao muda o
    suficiente para justificar ler o video inteiro.
    """
    soma = np.zeros(3, dtype=np.float64)
    n = 0
    for t in instantes:
        r = subprocess.run(
            [caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", "%.2f" % t,
             "-i", str(src), "-frames:v", "1", "-vf", "scale=64:-1",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, env=env,
        creationflags=caminhos.SEM_JANELA)
        if r.returncode == 0 and r.stdout:
            a = np.frombuffer(r.stdout, np.uint8).astype(np.float64)
            if a.size >= 3:
                soma += a[: (a.size // 3) * 3].reshape(-1, 3).mean(axis=0)
                n += 1
    return list(soma / n) if n else [128.0, 128.0, 128.0]
