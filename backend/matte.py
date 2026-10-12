"""Recorte da pessoa para a exportacao.

LICENCA -- o motivo desta implementacao existir:

O RobustVideoMatting era rapido (0,03 s/quadro) e estavel no tempo, mas e
**GPL-3.0**: usa-lo obrigaria a abrir o codigo deste editor, inclusive se ele
for oferecido a clientes. Foi removido.

No lugar entra o U2-Net (U2NETP), carregado pelo `rembg` (MIT); os pesos sao
Apache-2.0. Da para entregar comercialmente sem abrir nada.

O preco e alto e honesto: nesta maquina, cerca de **1 s por quadro** contra
0,03 do modelo GPL. A causa nao e o modelo: e nao haver GPU. Com uma placa
NVIDIA o BiRefNet (MIT) roda em tempo comparavel e com borda bem melhor no
cabelo.

Tres economias que mantem isso utilizavel:
  * o modelo trabalha em 320x320 fixo (e o tamanho de entrada dele); a
    mascara e ampliada depois, entao processar o quadro maior nao melhora
    nada e so custa tempo;
  * `passo` segmenta 1 quadro a cada N. Antes a mascara era REPETIDA nos
    vizinhos (degrau a cada N quadros); agora e INTERPOLADA entre dois
    quadros-chave, entao a borda anda junto com a pessoa em vez de pular;
  * cache por projeto: o alfa so e refeito quando o arquivo de origem ou
    algum parametro do recorte muda (`chave()` + sidecar `.json` ao lado
    do mp4). Reexportar com outra legenda nao paga o recorte de novo.

Estabilidade (o que tirou o "tremor" da borda):
  * o U2NETP nao tem estado recorrente e normaliza cada quadro pelo proprio
    minimo/maximo, entao a mascara oscila de um quadro para o outro mesmo
    com a pessoa parada. `suavizar` aplica MEDIANA MOVEL centrada sobre os
    quadros-chave (janela de 3 ou 5): um quadro que "pisca" sozinho e
    descartado, e a borda que de fato se move e preservada (a media
    deixaria rastro na mao que se mexe; a mediana nao);
  * `borda` (feather) e um gaussiano na mascara, em px da tela de 1080, com
    a MESMA conta do preview (segmentacao.js): sigma = borda * 320/1080 * 2;
  * `erosao` morde a borda para dentro em px da tela (opcional, 0 por
    padrao: a `contencao` ja faz esse papel e e ela que o preview usa).

Medidas de tremor (media do |diferenca| entre quadros consecutivos, em
fracao 0..1 da mascara) saem no sidecar: `tremor_bruto` e
`tremor_suavizado`. Veja testes/test_matte_estavel.py e o relatorio da
Etapa 4.

O preview NAO usa este modelo: usa o MediaPipe Selfie (Apache-2.0) no
navegador, a 30 quadros por segundo. Os dois compartilham a matematica de
composicao (composicao.py / composicao.js), entao posicao, escala e tempo
batem; o que muda e a qualidade da borda, melhor no arquivo final.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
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
# Sobe quando a MATEMATICA da mascara muda (remapeamento, feather, mediana):
# um alfa em cache feito pela versao antiga nao vale mais.
VERSAO_MASCARA = 2
SUAVIZAR_PADRAO = 3   # quadros-chave na mediana movel (impar: 1, 3 ou 5)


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


# ------------------------------------------------------------ mascara ------
def remapear(pha: np.ndarray, contencao: float) -> np.ndarray:
    """Probabilidade 0..1 -> alfa 0..1 apertado em volta do limiar.

    E o MESMO remapeamento do preview (segmentacao.js): aperta a transicao
    sem serrilhar a borda. `contencao` maior morde mais para dentro e tira a
    franja clara que sobra no cabelo.
    """
    lim = max(0.05, min(0.95, float(contencao)))
    a = np.clip((pha - lim) / (1 - lim), 0.0, 1.0)
    return a * a * (3 - 2 * a)


def refinar_borda(alfa: np.ndarray, borda: float = 2.0, erosao: float = 0.0,
                  largura_tela: int = 1080) -> np.ndarray:
    """Erosao e feather de UMA mascara 0..1 (float), devolve uint8 0..255.

    `borda` e `erosao` sao em px da tela de `largura_tela`; a mascara esta
    em LADO x LADO, entao os dois sao convertidos para a escala dela. O
    feather segue a conta do preview: sigma = borda * (lado/1080) * 2.
    """
    import cv2
    m = np.ascontiguousarray(alfa, dtype=np.float32)
    lado = m.shape[1]
    fator = lado / float(largura_tela)
    e_px = int(round(max(0.0, float(erosao)) * fator))
    if e_px > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * e_px + 1, 2 * e_px + 1))
        m = cv2.erode(m, k)
    if borda and borda > 0:
        sigma = max(0.5, float(borda) * fator * 2.0)
        m = cv2.GaussianBlur(m, (0, 0), sigma)
    return np.clip(m * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _mediana3(a, b, c):
    """Mediana ponto a ponto de tres mascaras, sem ordenar (3 ops vetoriais)."""
    return np.maximum(np.minimum(a, b), np.minimum(np.maximum(a, b), c))


def mediana_movel(mascaras: list, janela: int = SUAVIZAR_PADRAO) -> list:
    """Mediana movel CENTRADA sobre uma lista de mascaras (float), com as
    pontas repetidas. Janela 1 devolve copia; 3 e 5 sao as usadas."""
    n = len(mascaras)
    if n == 0:
        return []
    j = int(janela)
    if j <= 1 or n == 1:
        return [np.array(m, dtype=np.float32) for m in mascaras]
    r = j // 2
    out = []
    for i in range(n):
        idx = [min(n - 1, max(0, i + k)) for k in range(-r, r + 1)]
        if j == 3:
            out.append(_mediana3(mascaras[idx[0]], mascaras[idx[1]], mascaras[idx[2]]))
        else:
            out.append(np.median(np.stack([mascaras[k] for k in idx]), axis=0).astype(np.float32))
    return out


def tremor(mascaras: list) -> dict:
    """Quanto a mascara muda de um quadro para o outro: media e maximo do
    |diferenca| medio por quadro, em fracao 0..1. 0 = parada."""
    difs = []
    for a, b in zip(mascaras[:-1], mascaras[1:]):
        difs.append(float(np.mean(np.abs(np.asarray(a, np.float32) - np.asarray(b, np.float32)))))
    if not difs:
        return {"media": 0.0, "maximo": 0.0}
    return {"media": float(np.mean(difs)), "maximo": float(np.max(difs))}


class _Fila:
    """Transforma a sequencia de quadros-chave do modelo na sequencia de
    mascaras de saida, em fluxo (sem guardar o video inteiro).

    Quadro-chave K_j cobre os quadros [j*passo, (j+1)*passo). A saida S_j e
    a mediana centrada dos K vizinhos (janela `suavizar`); os quadros entre
    S_j e S_{j+1} sao interpolados linearmente. Para emitir o segmento j e
    preciso ter S_{j+1}, que precisa de K_{j+1+r}: a espera e de (1+r)*passo
    quadros, e no fim `fechar()` repete a ultima chave para completar.
    """

    def __init__(self, passo: int, suavizar: int):
        self.passo = max(1, int(passo))
        self.r = max(0, int(suavizar) // 2)
        self.chaves: list = []        # K_j ainda necessarias (janela deslizante)
        self.base = 0                 # indice global de chaves[0]
        self.proximo = 0              # proximo segmento j a emitir
        self.n_chaves = 0

    def _k(self, j: int):
        j = min(self.n_chaves - 1, max(0, j))
        return self.chaves[j - self.base]

    def _s(self, j: int):
        if self.r == 0:
            return self._k(j)
        vals = [self._k(j + k) for k in range(-self.r, self.r + 1)]
        if len(vals) == 3:
            return _mediana3(*vals)
        return np.median(np.stack(vals), axis=0).astype(np.float32)

    def _segmento(self, j: int, quantos: int, ultimo: bool):
        s0 = self._s(j)
        if ultimo:
            return [s0] * quantos
        s1 = self._s(j + 1)
        out = []
        for f in range(quantos):
            t = f / float(self.passo)
            out.append(s0 * (1.0 - t) + s1 * t)
        return out

    def _podar(self):
        # chaves abaixo de (proximo - r) nao entram em mais nenhuma mediana
        minimo = self.proximo - self.r
        while self.base < minimo and self.chaves:
            self.chaves.pop(0)
            self.base += 1

    def empurrar(self, chave: np.ndarray) -> list:
        """Recebe K_m; devolve as mascaras de saida que ficaram prontas."""
        self.chaves.append(np.asarray(chave, np.float32))
        self.n_chaves += 1
        m = self.n_chaves - 1
        out = []
        # S_{j+1} precisa de K ate j+1+r; logo o segmento j fecha quando m >= j+1+r
        while self.proximo + 1 + self.r <= m:
            out += self._segmento(self.proximo, self.passo, ultimo=False)
            self.proximo += 1
            self._podar()
        return out

    def fechar(self, total_quadros: int) -> list:
        """Emite o que falta para completar `total_quadros` mascaras."""
        out = []
        if self.n_chaves == 0:
            return out
        emitidos = self.proximo * self.passo
        ultimo_j = self.n_chaves - 1
        while self.proximo < ultimo_j:
            out += self._segmento(self.proximo, self.passo, ultimo=False)
            self.proximo += 1
            emitidos += self.passo
        # o ultimo segmento: segura a ultima chave suavizada ate o fim
        resto = total_quadros - emitidos
        if resto > 0:
            out += self._segmento(ultimo_j, resto, ultimo=True)
        elif resto < 0:
            # mais mascaras do que quadros (nao deveria): corta
            out = out[:len(out) + resto]
        return out


def suavizar_sequencia(chaves: list, passo: int, total: int,
                       suavizar: int = SUAVIZAR_PADRAO) -> list:
    """Versao de lista da `_Fila`, para testes e medicoes: quadros-chave ->
    `total` mascaras de saida (float32 0..1)."""
    fila = _Fila(passo, suavizar)
    out = []
    for k in chaves:
        out += fila.empurrar(k)
    out += fila.fechar(total)
    return out


# ------------------------------------------------------------- cache -------
def impressao_arquivo(src: Path) -> str:
    """Impressao barata do arquivo fonte: tamanho, mtime e o sha1 do
    primeiro e do ultimo MB. Ler 2 MB em vez de 30 (ou 3 000) nao muda a
    resposta na pratica e nao faz o cliente esperar para saber que o alfa
    ja esta pronto."""
    h = hashlib.sha1()
    try:
        st = src.stat()
        h.update(("%d:%d" % (st.st_size, int(st.st_mtime))).encode())
        with open(src, "rb") as f:
            h.update(f.read(1 << 20))
            if st.st_size > (2 << 20):
                f.seek(-(1 << 20), 2)
                h.update(f.read(1 << 20))
    except OSError:
        return "ausente"
    return h.hexdigest()


def chave(src: Path, contencao: float, borda: float, passo: int,
          suavizar: int = SUAVIZAR_PADRAO, erosao: float = 0.0) -> str:
    """Identidade do alfa: fonte + todos os parametros que mudam a mascara."""
    dados = {
        "fonte": impressao_arquivo(Path(src)),
        "contencao": round(float(contencao), 4),
        "borda": round(float(borda), 3),
        "passo": int(max(1, passo)),
        "suavizar": int(suavizar),
        "erosao": round(float(erosao), 3),
        "lado": LADO,
        "versao": VERSAO_MASCARA,
    }
    return hashlib.sha1(json.dumps(dados, sort_keys=True).encode()).hexdigest()


def _sidecar(destino: Path) -> Path:
    return destino.with_name(destino.stem + ".json")


def estatisticas(destino: Path) -> dict | None:
    """O sidecar do alfa (chave, tempo, tremor), ou None."""
    try:
        return json.loads(_sidecar(Path(destino)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def em_cache(destino: Path, chave_atual: str) -> bool:
    """Ha um alfa pronto para exatamente estes parametros?"""
    destino = Path(destino)
    if not destino.exists() or destino.stat().st_size < 1024:
        return False
    st = estatisticas(destino)
    return bool(st) and st.get("chave") == chave_atual


# ------------------------------------------------------------- gerar -------
def gerar(src: Path, destino: Path, env: dict, duracao: float, fps: float,
          contencao: float = 0.55, borda: float = 2.0,
          passo: int = 2, progresso=None, suavizar: int = SUAVIZAR_PADRAO,
          erosao: float = 0.0, largura_tela: int = 1080) -> Path:
    """Escreve `destino` (mp4 em tons de cinza) com o alfa da pessoa.

    Reaproveita o arquivo se ele ja foi feito para a MESMA fonte e os
    MESMOS parametros (ver `chave`). Ao lado do mp4 fica um `.json` com a
    chave, o tempo gasto e as medidas de tremor antes/depois da suavizacao.
    """
    src, destino = Path(src), Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    k = chave(src, contencao, borda, passo, suavizar, erosao)
    if em_cache(destino, k):
        if progresso:
            progresso(1.0)
        return destino

    inicio = time.time()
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
    passo = max(1, int(passo))
    fila = _Fila(passo, suavizar)
    n = 0            # quadros lidos
    emitidos = 0
    inferencias = 0
    # tremor: do fluxo "bruto" (chave repetida, como era antes) e do emitido
    dif_bruto: list[float] = []
    dif_suave: list[float] = []
    ult_bruto = None
    ult_suave = None

    def escrever(mascaras):
        nonlocal emitidos, ult_suave
        for m in mascaras:
            if ult_suave is not None:
                dif_suave.append(float(np.mean(np.abs(m - ult_suave))))
            ult_suave = m
            escritor.stdin.write(refinar_borda(remapear(m, contencao), borda, erosao,
                                               largura_tela).tobytes())
            emitidos += 1

    try:
        while True:
            bruto = leitor.stdout.read(tam)
            if not bruto or len(bruto) < tam:
                break
            if n % passo == 0:
                q = np.frombuffer(bruto, np.uint8).reshape(LADO, LADO, 3)
                x = (q.astype(np.float32) / 255.0 - MEDIA) / DESVIO
                x = np.transpose(x, (2, 0, 1))[None]
                pha = sessao.run(None, {nome_ent: x})[0][0, 0].astype(np.float32)
                mn, mx = float(pha.min()), float(pha.max())
                pha = (pha - mn) / (mx - mn + 1e-8)
                inferencias += 1
                if ult_bruto is not None:
                    # a chave repetida `passo` vezes: so muda na troca de chave
                    dif_bruto.append(float(np.mean(np.abs(pha - ult_bruto))))
                    dif_bruto += [0.0] * (passo - 1)
                ult_bruto = pha
                escrever(fila.empurrar(pha))
            n += 1
            if progresso and n % 5 == 0:
                progresso(min(1.0, n / total))
        escrever(fila.fechar(n))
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
    if emitidos != n:
        raise RuntimeError("recorte emitiu %d mascaras para %d quadros" % (emitidos, n))

    gasto = time.time() - inicio
    st = {
        "chave": k, "quadros": n, "inferencias": inferencias,
        "tempo_s": round(gasto, 2),
        "s_por_quadro": round(gasto / max(1, n), 4),
        "s_por_inferencia": round(gasto / max(1, inferencias), 4),
        "passo": passo, "suavizar": int(suavizar), "borda": float(borda),
        "erosao": float(erosao), "contencao": float(contencao),
        "tremor_bruto": round(float(np.mean(dif_bruto)), 6) if dif_bruto else 0.0,
        "tremor_bruto_max": round(float(np.max(dif_bruto)), 6) if dif_bruto else 0.0,
        "tremor_suavizado": round(float(np.mean(dif_suave)), 6) if dif_suave else 0.0,
        "tremor_suavizado_max": round(float(np.max(dif_suave)), 6) if dif_suave else 0.0,
    }
    _sidecar(destino).write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    return destino


_SESSAO = None


def alfa_de_quadro(src: Path, env: dict, t: float, destino: Path, contencao: float = 0.55,
                   borda: float = 2.0, erosao: float = 0.0, largura_tela: int = 1080) -> Path:
    """Alfa da pessoa em UM instante, como PNG cinza LADO x LADO.

    E o recorte da autoconferencia do agente (app.quadro_composto): o video
    inteiro leva minutos, um quadro leva ~1 s (0,78 s de inferencia medido),
    e o agente precisa VER a pessoa na frente do titulo que mandou para
    tras. Mesma rede, mesmo remapeamento e mesma borda do `gerar`.
    """
    global _SESSAO
    import cv2
    src, destino = Path(src), Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        [caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", "%.3f" % max(0.0, t),
         "-i", str(src), "-frames:v", "1", "-vf", "scale=%d:%d" % (LADO, LADO), "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"],
        capture_output=True, env=env, creationflags=caminhos.SEM_JANELA)
    tam = LADO * LADO * 3
    if r.returncode != 0 or len(r.stdout) < tam:
        raise RuntimeError("nao consegui ler o quadro em %.2fs para o recorte: %s"
                           % (t, (r.stderr or b"").decode("utf-8", "replace")[-300:]))
    if _SESSAO is None:
        _SESSAO = _sessao()
    nome_ent = _SESSAO.get_inputs()[0].name
    q = np.frombuffer(r.stdout[:tam], np.uint8).reshape(LADO, LADO, 3)
    x = (q.astype(np.float32) / 255.0 - MEDIA) / DESVIO
    x = np.transpose(x, (2, 0, 1))[None]
    pha = _SESSAO.run(None, {nome_ent: x})[0][0, 0].astype(np.float32)
    mn, mx = float(pha.min()), float(pha.max())
    pha = (pha - mn) / (mx - mn + 1e-8)
    m = refinar_borda(remapear(pha, contencao), borda, erosao, largura_tela)
    if not cv2.imwrite(str(destino), m):
        raise RuntimeError("nao consegui gravar o alfa do quadro em %s" % destino)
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
