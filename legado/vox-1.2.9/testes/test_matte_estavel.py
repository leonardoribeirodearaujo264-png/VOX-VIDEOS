"""Recorte estavel (backend/matte.py), com mascaras sinteticas -- sem rodar o
modelo, que leva minutos.

    python -m pytest testes/test_matte_estavel.py -q

O que fica travado aqui:
  * a mediana movel temporal REDUZ o tremor entre quadros (medido com a
    mesma metrica que o sidecar do alfa grava) e apaga um quadro que "pisca"
    sozinho, sem borrar a borda que de fato se move;
  * com `passo` > 1 a mascara e INTERPOLADA entre quadros-chave (nao mais
    repetida em degrau), e a fila em fluxo emite exatamente um quadro por
    quadro lido, para qualquer passo/total;
  * o feather (`borda`) deixa a borda sem serrilhado: ha niveis
    intermediarios e nenhum salto 0 -> 255 entre pixels vizinhos; a erosao
    morde para dentro (area menor), nunca para fora;
  * o cache por chave: mesma fonte + mesmos parametros nao refaz o alfa
    (o modelo nem e carregado); fonte ou parametro diferente muda a chave.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import matte  # noqa: E402

L = 64


def _circulo(cx: float, cy: float, r: float, lado: int = L) -> np.ndarray:
    yy, xx = np.mgrid[0:lado, 0:lado].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    return np.clip((r - d) / 2.0 + 0.5, 0, 1).astype(np.float32)   # borda suave de 2 px


def _sequencia_tremida(n: int = 40, semente: int = 7):
    """Pessoa parada + oscilacao de borda por quadro + um quadro que pisca."""
    rng = np.random.default_rng(semente)
    brutas = []
    for i in range(n):
        m = _circulo(32, 34, 18 + rng.normal(0, 0.9))         # raio oscila: e o tremor
        m = np.clip(m + rng.normal(0, 0.04, m.shape), 0, 1)
        if i == 20:
            m = _circulo(32, 34, 11)                           # piscada: some meio corpo
        brutas.append(m.astype(np.float32))
    return brutas


def test_mediana_reduz_tremor_e_apaga_piscada():
    brutas = _sequencia_tremida()
    suaves = matte.mediana_movel(brutas, 3)
    tb, ts = matte.tremor(brutas), matte.tremor(suaves)
    assert len(suaves) == len(brutas)
    assert ts["media"] < 0.6 * tb["media"], (tb, ts)
    assert ts["maximo"] < 0.5 * tb["maximo"], (tb, ts)
    # a piscada (quadro 20) sumiu: o quadro suavizado parece com os vizinhos
    salto = np.mean(np.abs(brutas[20] - brutas[19]))
    assert salto > 0.1
    # (o ruido por pixel de 0,04 continua; o que some e o SALTO da piscada)
    assert np.mean(np.abs(suaves[20] - brutas[19])) < 0.4 * salto
    # janela 5 tambem funciona e nao e pior que a 3 no tremor medio
    t5 = matte.tremor(matte.mediana_movel(brutas, 5))
    assert t5["media"] <= ts["media"] * 1.05


def test_mediana_preserva_movimento_real():
    # uma pessoa que anda 1 px por quadro: a mediana nao pode atrasar a borda
    seq = [_circulo(20 + i, 32, 16) for i in range(12)]
    suaves = matte.mediana_movel(seq, 3)
    for i in range(1, 11):
        assert np.mean(np.abs(suaves[i] - seq[i])) < 0.01


@pytest.mark.parametrize("passo,total,suavizar", [(1, 10, 3), (2, 11, 3), (3, 35, 3), (3, 36, 5),
                                                  (1, 1, 3), (4, 2, 3), (3, 100, 1), (5, 7, 5)])
def test_fila_emite_um_quadro_por_quadro_e_interpola(passo, total, suavizar):
    rng = np.random.default_rng(1)
    nk = (total - 1) // passo + 1
    chaves = [rng.random((8, 8)).astype(np.float32) for _ in range(nk)]
    saida = matte.suavizar_sequencia(chaves, passo, total, suavizar)
    assert len(saida) == total
    ref = matte.mediana_movel(chaves, suavizar)
    for j in range(nk):
        assert np.allclose(saida[j * passo], ref[j])
    # entre duas chaves a mascara e a interpolacao linear (nao o degrau)
    if passo > 1 and nk > 1:
        meio = saida[1]
        esperado = ref[0] * (1 - 1 / passo) + ref[1] * (1 / passo)
        assert np.allclose(meio, esperado)


def test_passo_interpolado_tem_menos_tremor_que_degrau():
    seq = [_circulo(20 + i, 32, 16) for i in range(30)]       # movimento continuo
    passo = 3
    chaves = seq[::passo]
    degrau = [chaves[i // passo] for i in range(30)]           # como era antes
    interp = matte.suavizar_sequencia(chaves, passo, 30, 1)
    assert matte.tremor(interp)["maximo"] < 0.5 * matte.tremor(degrau)["maximo"]


def test_feather_sem_serrilhado_e_erosao_para_dentro():
    dura = (_circulo(32, 32, 20) > 0.5).astype(np.float32)   # borda dura 0/1
    sem = matte.refinar_borda(dura, borda=0.0, erosao=0.0, largura_tela=1080)
    # largura_tela=216: a mascara de teste tem 64 px, a real 320 -- mesma razao 320/1080
    com = matte.refinar_borda(dura, borda=3.0, erosao=0.0, largura_tela=216)
    inter = np.count_nonzero((com > 8) & (com < 247))
    assert inter > 100, inter
    # nenhum salto abrupto entre pixels vizinhos na mascara com feather
    salto = max(np.abs(np.diff(com.astype(int), axis=0)).max(),
                np.abs(np.diff(com.astype(int), axis=1)).max())
    assert salto < 0.5 * 255, salto
    # sem feather a borda e dura (salto de quase 255)
    assert np.abs(np.diff(sem.astype(int), axis=1)).max() >= 240
    # erosao: area menor, e tudo o que sobrou estava dentro da original
    ero = matte.refinar_borda(dura, borda=0.0, erosao=20.0, largura_tela=216)
    assert (ero > 127).sum() < (sem > 127).sum()
    assert not ((ero > 127) & (sem <= 127)).any()
    # preto e branco continuam exatos longe da borda
    assert com[32, 32] == 255 and com[2, 2] == 0


def _video_sintetico(destino: Path, dur: float = 0.5):
    import subprocess
    import caminhos
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi",
                        "-i", "color=c=gray:s=64x64:r=10:d=%.1f" % dur,
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(destino)],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr[-300:]
    return destino


def test_cache_nao_refaz_e_chave_muda_com_parametros(tmp_path, monkeypatch):
    src = _video_sintetico(tmp_path / "fonte.mp4")
    dst = tmp_path / "_alfa.mp4"
    k = matte.chave(src, 0.55, 2.0, 3)
    # um alfa "pronto" com a chave certa
    dst.write_bytes(b"\0" * 4096)
    matte._sidecar(dst).write_text(json.dumps({"chave": k, "tempo_s": 1}), encoding="utf-8")

    def nao_pode(*a, **kw):
        raise AssertionError("o modelo foi carregado com o alfa em cache")
    monkeypatch.setattr(matte, "_sessao", nao_pode)
    chamadas = []
    out = matte.gerar(src, dst, {}, 0.5, 10, 0.55, 2.0, passo=3,
                      progresso=lambda f: chamadas.append(f))
    assert out == dst and chamadas == [1.0]

    # parametro diferente -> chave diferente -> nao esta em cache
    assert matte.chave(src, 0.55, 3.0, 3) != k
    assert matte.chave(src, 0.55, 2.0, 2) != k
    assert matte.chave(src, 0.55, 2.0, 3, suavizar=5) != k
    assert not matte.em_cache(dst, matte.chave(src, 0.55, 3.0, 3))
    # fonte diferente -> chave diferente
    outro = _video_sintetico(tmp_path / "outra.mp4", 0.7)
    assert matte.chave(outro, 0.55, 2.0, 3) != k
    # sidecar com chave velha: gerar tentaria rodar o modelo (e aqui falha de proposito)
    with pytest.raises(AssertionError):
        matte.gerar(src, dst, {}, 0.5, 10, 0.55, 3.0, passo=3)
