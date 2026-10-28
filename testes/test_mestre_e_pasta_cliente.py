"""Copia mestre 1080p (backend/mestre.py) e pasta do cliente (backend/pasta_cliente.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))

import mestre  # noqa: E402
import pasta_cliente  # noqa: E402

IPHONE = {"largura": 2160, "altura": 3840, "fps": 120.0, "hdr": True, "transferencia": "arib-std-b67",
          "fonte": "entrada/video.mov", "duracao": 57.6}


def test_necessario_so_para_fonte_pesada():
    assert mestre.necessario(IPHONE, 1080, 1920)                                     # 4K HDR 120 fps
    assert mestre.necessario({**IPHONE, "hdr": False, "fps": 30, "largura": 1080, "altura": 1920}, 1080, 1920) is False
    assert mestre.necessario({**IPHONE, "hdr": False, "fps": 60, "largura": 1080, "altura": 1920}, 1080, 1920)


def test_serve_so_quando_nao_amplia_nem_joga_area_fora():
    assert mestre.serve(IPHONE, 1080, 1920)                                          # 9:16 em 9:16
    paisagem_4k = {**IPHONE, "largura": 3840, "altura": 2160}
    assert mestre.serve(paisagem_4k, 1080, 1920) is False                            # 16:9 num 9:16 perderia o 4K
    assert mestre.serve({**IPHONE, "largura": 540, "altura": 960}, 1080, 1920) is False   # ampliaria
    assert mestre.serve({**IPHONE, "largura": 0}, 1080, 1920) is False


def test_filtro_reduz_antes_da_cor_e_baixa_o_fps():
    f = mestre.filtro(IPHONE, 1080, 1920)
    assert f.startswith("fps=30,scale=1080:1920:force_original_aspect_ratio=increase")
    assert f.index("scale=1080:1920") < f.index("lut3d")                              # reduz ANTES do ajuste de cor
    assert f.endswith("crop=1080:1920," + mestre.motor.SETPARAMS)
    sdr = mestre.filtro({**IPHONE, "hdr": False, "fps": 30}, 1080, 1920)
    assert "fps=" not in sdr and "lut3d" not in sdr and "format=yuv420p" in sdr


def test_comando_copia_audio_aac_e_recodifica_o_resto():
    com_aac = mestre.comando(Path("a.mov"), Path("m.mp4"), IPHONE, 1080, 1920, True)
    sem_aac = mestre.comando(Path("a.mov"), Path("m.mp4"), IPHONE, 1080, 1920, False)
    assert com_aac[com_aac.index("-c:a") + 1] == "copy"
    assert sem_aac[sem_aac.index("-c:a") + 1] == "aac"


def _trab(tmp_path: Path) -> Path:
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "video.mov").write_bytes(b"x" * 100)
    return tmp_path


def test_usar_exige_arquivo_ficha_igual_e_mesmo_original(tmp_path):
    trab = _trab(tmp_path)
    assert mestre.usar(trab, IPHONE, 1080, 1920) is None                              # sem mestre
    (trab / "entrada" / mestre.NOME).write_bytes(b"m")
    assert mestre.usar(trab, IPHONE, 1080, 1920) is None                              # sem ficha
    (trab / "entrada" / mestre.NOME_FICHA).write_text(
        json.dumps(mestre._ficha(trab / "entrada" / "video.mov", 1080, 1920)), encoding="utf-8")
    u = mestre.usar(trab, IPHONE, 1080, 1920)
    assert u == {"largura": 1080, "altura": 1920, "fps": 30, "rotacao": 0, "hdr": False,
                 "fonte_usada": "entrada/video_mestre.mp4"}
    assert mestre.usar(trab, IPHONE, 1920, 1080) is None                              # outro canvas
    (trab / "entrada" / "video.mov").write_bytes(b"y" * 200)                          # original trocado
    assert mestre.usar(trab, IPHONE, 1080, 1920) is None


def test_garantir_cria_uma_vez_e_reaproveita(tmp_path, monkeypatch):
    trab = _trab(tmp_path)
    chamadas = []

    def falso(args, duracao, aofracao=None, cancelado=None, timeout=0):
        chamadas.append(args)
        aofracao(0.5)
        Path(args[-1]).write_bytes(b"mestre")
        return type("R", (), {"returncode": 0, "stderr": ""})()

    monkeypatch.setattr(mestre.motor, "ff_ao_vivo", falso)
    import copia_edicao
    monkeypatch.setattr(copia_edicao, "sondar", lambda src: {"codec_audio": "aac", "duracao": 57.6})
    marcas = []
    assert mestre.garantir(trab, IPHONE, 1080, 1920, progresso=lambda f, m: marcas.append((f, m)))
    assert (trab / "entrada" / mestre.NOME).read_bytes() == b"mestre"
    assert not (trab / "entrada" / mestre.NOME_PARTE).exists()                        # nada pela metade
    assert marcas and "1080p" in marcas[0][1]
    assert mestre.garantir(trab, IPHONE, 1080, 1920)                                  # 2a vez: pronto, sem ffmpeg
    assert len(chamadas) == 1


def test_garantir_nao_faz_para_fonte_leve_nem_que_nao_serve(tmp_path):
    trab = _trab(tmp_path)
    assert mestre.garantir(trab, {**IPHONE, "hdr": False, "fps": 30, "largura": 1080, "altura": 1920}, 1080, 1920) is False
    assert mestre.garantir(trab, {**IPHONE, "largura": 3840, "altura": 2160}, 1080, 1920) is False


def test_garantir_falha_do_ffmpeg_nao_deixa_resto(tmp_path, monkeypatch):
    trab = _trab(tmp_path)

    def quebrado(args, duracao, aofracao=None, cancelado=None, timeout=0):
        Path(args[-1]).write_bytes(b"pela metade")
        return type("R", (), {"returncode": 1, "stderr": "erro do ffmpeg"})()

    monkeypatch.setattr(mestre.motor, "ff_ao_vivo", quebrado)
    import copia_edicao
    monkeypatch.setattr(copia_edicao, "sondar", lambda src: {"codec_audio": "", "duracao": 57.6})
    with pytest.raises(RuntimeError, match="erro do ffmpeg"):
        mestre.garantir(trab, IPHONE, 1080, 1920)
    assert list((trab / "entrada").glob("video_mestre*")) == []


# ---- pasta do cliente ----
def test_copiar_cria_a_pasta_e_nunca_sobrescreve(tmp_path):
    origem = tmp_path / "final.mp4"
    origem.write_bytes(b"video")
    base = tmp_path / "Desktop" / "VOX Exportados"
    a = pasta_cliente.copiar(origem, "inss video", "v2", base=base)
    b = pasta_cliente.copiar(origem, "inss video", "v2", base=base)
    assert a.name == "inss video-v2.mp4" and b.name == "inss video-v2 (2).mp4"
    assert a.read_bytes() == b"video" and not list(base.glob("*.parte"))


def test_copiar_limpa_o_nome_e_aceita_projeto_sem_versao(tmp_path):
    origem = tmp_path / "final.mp4"
    origem.write_bytes(b"v")
    d = pasta_cliente.copiar(origem, 'Caso: "A/B"?', None, base=tmp_path / "pasta")
    assert d.name == "Caso A B.mp4"


def test_copiar_devolve_none_se_nao_deu(tmp_path):
    assert pasta_cliente.copiar(tmp_path / "nao_existe.mp4", "x", base=tmp_path / "p") is None


def test_pasta_padrao_fica_na_area_de_trabalho_falsa_dos_testes(tmp_path):
    origem = tmp_path / "f.mp4"
    origem.write_bytes(b"v")
    d = pasta_cliente.copiar(origem, "proj", "v1")
    assert d.parent.name == pasta_cliente.NOME_PASTA and "area_de_trabalho" in str(d.parent.parent)


def test_usar_mantem_o_fps_real_quando_a_fonte_nao_passa_de_30(tmp_path):
    """Revisao: fonte de 24/25/29,97 fps em 4K nao e reamostrada para 30; declarar 30 desalinharia corte e audio."""
    trab = _trab(tmp_path)
    for fps in (24.0, 25.0, 29.97, 120.0):
        pj = {**IPHONE, "fps": fps}
        (trab / "entrada" / mestre.NOME).write_bytes(b"m")
        (trab / "entrada" / mestre.NOME_FICHA).write_text(
            json.dumps(mestre._ficha(trab / "entrada" / "video.mov", 1080, 1920)), encoding="utf-8")
        u = mestre.usar(trab, pj, 1080, 1920)
        assert u["fps"] == (30 if fps > 30.5 else fps)
        assert ("fps=30" in mestre.filtro(pj, 1080, 1920)) == (fps > 30.5)


def test_nome_reservado_do_windows_nao_vira_arquivo(tmp_path):
    origem = tmp_path / "f.mp4"
    origem.write_bytes(b"v")
    d = pasta_cliente.copiar(origem, "CON", None, base=tmp_path / "p")
    assert d.name == "CON_.mp4"
    assert not list((tmp_path / "p").glob("*.parte"))
