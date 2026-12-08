"""Biblioteca de cenarios e troca de cenario (backend/cenarios.py).

    python -m pytest testes/test_cenarios.py -q

O que fica travado:
  * `listar()` so oferece cenario com arquivo presente E linha em
    LICENCAS.md com licenca aceita (CC0/dominio publico/Unsplash/Pexels/
    gerado aqui): arquivo solto na pasta ou com CC BY nao aparece;
  * a biblioteca entregue tem pelo menos 6 cenarios, todos abaixo de
    600 kB e em 1080x1920 ou 1920x1080;
  * `aplicar` grava o modo `cenario` em p["fundo"] (id da biblioteca ou
    arquivo proprio de midia/, com `tipo` imagem/video), limita os
    parametros e devolve o patch; id desconhecido e erro que diz as opcoes;
  * `validar_arquivo` recusa o que nao e imagem/video legivel, com motivo;
  * o filtergraph do cenario (encaixe, desfoque, loop) + sombra + pessoa
    recortada RENDERIZA de verdade com video e mascara sinteticos, e o
    quadro de saida tem o cenario fora da pessoa e a pessoa por cima;
  * um cenario em VIDEO entra em loop e renderiza ate o fim da pessoa.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caminhos  # noqa: E402
import cenarios as CE  # noqa: E402
import composicao as C  # noqa: E402

W, H, FPS = 270, 480, 25
PX, PY, PW, PH = 85, 160, 100, 320


def test_lista_so_o_que_tem_licenca_registrada(tmp_path):
    from PIL import Image
    for nome in ("ok.jpg", "solto.jpg", "ccby.jpg"):
        Image.new("RGB", (400, 400), (90, 120, 150)).save(tmp_path / nome)
    (tmp_path / "LICENCAS.md").write_text(
        "# Licencas\n\n| id | arquivo | titulo | autor | licenca | origem | data |\n"
        "|---|---|---|---|---|---|---|\n"
        "| ok | ok.jpg | Sala | Alguem | CC0 | https://exemplo/ok | 2026-10-11 |\n"
        "| ccby | ccby.jpg | Outra | Alguem | CC BY 4.0 | https://exemplo/ccby | 2026-10-11 |\n"
        "| sumiu | sumiu.jpg | Sumida | Alguem | CC0 | https://exemplo/sumiu | 2026-10-11 |\n",
        encoding="utf-8")
    ids = [c["id"] for c in CE.listar(tmp_path)]
    assert ids == ["ok"]
    c = CE.listar(tmp_path)[0]
    assert c["licenca"] == "CC0" and c["largura"] == 400 and c["tipo"] == "imagem"
    assert CE.caminho("ok", tmp_path) == tmp_path / "ok.jpg"
    assert CE.caminho("solto", tmp_path) is None


def test_biblioteca_entregue_tem_licenca_tamanho_e_resolucao():
    lista = CE.listar()
    assert len(lista) >= 6, [c["id"] for c in lista]
    for c in lista:
        arq = CE.PASTA / c["arquivo"]
        assert arq.stat().st_size <= 600 * 1024, (c["id"], arq.stat().st_size)
        assert (c["largura"], c["altura"]) in ((1080, 1920), (1920, 1080)), c
        assert CE.licenca_aceita(c["licenca"]) and c["origem"]
        assert c["nome"] and c["autor"]
    # fotos e procedurais convivem; os procedurais sao gerados por este modulo
    assert {"estudio-escuro", "parede-neutra"} <= {c["id"] for c in lista}


def test_aplicar_grava_o_modo_e_limita(tmp_path):
    p = {"fundo": {"modo": "nenhum", "sombra": 0.4}}
    patch = CE.aplicar(p, "biblioteca-classica", desfoque=99, sombra=0.7, color_match=-1)
    f = p["fundo"]
    assert patch == {"fundo": f}
    assert f["modo"] == "cenario" and f["cenario_id"] == "biblioteca-classica"
    assert f["arquivo"] is None and f["tipo"] == "imagem" and f["encaixe"] == "cover"
    assert f["desfoque"] == 40.0 and f["sombra"] == 0.7 and f["color_match"] == 0.0
    # arquivo proprio (sem pasta: decide pelo nome)
    CE.aplicar(p, "meu.mp4")
    assert p["fundo"]["cenario_id"] is None and p["fundo"]["arquivo"] == "meu.mp4"
    assert p["fundo"]["tipo"] == "video"
    # arquivo proprio validado de verdade na pasta do projeto
    from PIL import Image
    (tmp_path / "midia").mkdir()
    Image.new("RGB", (640, 640), (10, 10, 10)).save(tmp_path / "midia" / "parede.png")
    CE.aplicar(p, "parede.png", pasta_projeto=tmp_path, escala=1.3, pos_x=0.9)
    assert p["fundo"]["tipo"] == "imagem" and p["fundo"]["escala"] == 1.3 and p["fundo"]["pos_x"] == 0.5
    with pytest.raises(ValueError, match="nao existe"):
        CE.aplicar(p, "nao-tem.jpg", pasta_projeto=tmp_path)
    with pytest.raises(ValueError, match="biblioteca"):
        CE.aplicar(p, "escritorio-de-marte")
    with pytest.raises(ValueError, match="encaixe"):
        CE.aplicar(p, "sala-moderna", encaixe="torto")
    CE.remover(p)
    assert p["fundo"]["modo"] == "nenhum" and p["fundo"]["sombra"] == 0.7
    assert CE.resolver({"modo": "cenario", "cenario_id": "sala-moderna"}, None) == CE.PASTA / "sala-moderna.jpg"
    assert CE.resolver({"modo": "cenario", "arquivo": "parede.png"}, tmp_path) == tmp_path / "midia" / "parede.png"
    assert CE.resolver({"modo": "cor"}, tmp_path) is None


def test_validar_arquivo_fala_o_motivo(tmp_path):
    from PIL import Image
    with pytest.raises(ValueError, match="nao existe"):
        CE.validar_arquivo(tmp_path / "x.jpg")
    (tmp_path / "doc.txt").write_text("oi")
    with pytest.raises(ValueError, match="nao e imagem nem video"):
        CE.validar_arquivo(tmp_path / "doc.txt")
    Image.new("RGB", (100, 100)).save(tmp_path / "mini.jpg")
    with pytest.raises(ValueError, match="pequena demais"):
        CE.validar_arquivo(tmp_path / "mini.jpg")
    (tmp_path / "quebrado.mp4").write_bytes(b"nada")
    with pytest.raises(ValueError, match="nao consegui ler o video"):
        CE.validar_arquivo(tmp_path / "quebrado.mp4")
    Image.new("RGB", (800, 600)).save(tmp_path / "ok.png")
    assert CE.validar_arquivo(tmp_path / "ok.png") == {"tipo": "imagem", "largura": 800, "altura": 600, "duracao": 0.0}


def test_procedural_gera_imagem_no_tamanho(tmp_path):
    from PIL import Image
    out = CE.gerar_procedural("estudio-escuro", tmp_path / "e.jpg", 270, 480)
    with Image.open(out) as im:
        assert im.size == (270, 480)
        px = np.asarray(im.convert("RGB"), np.int32)
    # escuro, com uma luz no alto: o topo-centro e mais claro que o canto de baixo
    assert px[100, 135].mean() > px[470, 10].mean() + 10
    with pytest.raises(ValueError, match="nao sei gerar"):
        CE.gerar_procedural("qualquer", tmp_path / "q.jpg")


# ------------------------------------------------------ render real --------
def _ffmpeg(*args):
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", *args],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr[-1200:]
    return r


def _pessoa_e_mascara(tmp: Path):
    pessoa, mascara = tmp / "pessoa.mp4", tmp / "alfa.mp4"
    box = "drawbox=x=%d:y=%d:w=%d:h=%d:color=%%s:t=fill" % (PX, PY, PW, PH)
    _ffmpeg("-f", "lavfi", "-i", "color=c=0x606060:s=%dx%d:r=%d:d=2,%s" % (W, H, FPS, box % "0xFF0000"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(pessoa))
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=%dx%d:r=%d:d=2,%s,format=gray" % (W, H, FPS, box % "white"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mascara))
    return pessoa, mascara


def _pixel(video: Path, t: float, x: int, y: int):
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-ss", "%.2f" % t, "-i", str(video),
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, creationflags=caminhos.SEM_JANELA)
    return np.frombuffer(r.stdout, np.uint8).reshape(H, W, 3)[y, x].astype(int)


def _duracao(video: Path) -> float:
    r = subprocess.run([caminhos.ffprobe_exe(), "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(video)], capture_output=True, text=True,
                       creationflags=caminhos.SEM_JANELA)
    return float(r.stdout.strip() or 0)


def montar_exemplo(fundo: dict, arquivo_cenario: Path, pessoa: Path, mascara: Path):
    """A ligacao que o integrador faz em grafo.montar no ramo
    `fundo["modo"] == "cenario"`, ao lado de `cor` e `desfoque`."""
    f = {**C.FUNDO_PADRAO, **fundo}
    entradas = [["-i", str(pessoa)], ["-i", str(mascara)],
                CE.entrada_ffmpeg(arquivo_cenario, f["tipo"], FPS)]
    partes = ["[0:v]format=yuv420p[pessoa0]",
              "[1:v]format=gray,split=2[alfa_p][alfa_s]"]
    partes += CE.filtros_cenario(2, f, W, H, FPS, "bg0")
    partes += CE.filtros_sombra(f, W, H, FPS, "alfa_s", "bg0", "bgs")
    partes += ["[pessoa0]format=yuva420p[pessoa_c]",
               "[pessoa_c][alfa_p]alphamerge[pessoa]",
               "[bgs][pessoa]overlay=0:0:shortest=1[comp]",
               "[comp]format=yuv420p[v]"]
    return entradas, ";".join(partes)


def _render(tmp_path, fundo, arquivo_cenario, nome="saida.mp4"):
    pessoa, mascara = _pessoa_e_mascara(tmp_path)
    entradas, fc = montar_exemplo(fundo, arquivo_cenario, pessoa, mascara)
    (tmp_path / "filter_complex.txt").write_text(fc, encoding="utf-8")
    saida = tmp_path / nome
    args = []
    for e in entradas:
        args += e
    _ffmpeg(*args, "-filter_complex", fc, "-map", "[v]", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", str(saida))
    return saida, fc


def test_cenario_imagem_renderiza_com_sombra_e_desfoque(tmp_path):
    from PIL import Image
    # cenario verde solido (o desfoque nao muda cor solida: a conferencia fica exata)
    cen = tmp_path / "verde.jpg"
    Image.new("RGB", (1920, 1080), (0, 200, 0)).save(cen, quality=95)
    fundo = {"modo": "cenario", "arquivo": "verde.jpg", "tipo": "imagem", "desfoque": 6,
             "sombra": 0.6, "escala": 1.0, "encaixe": "cover"}
    saida, fc = _render(tmp_path, fundo, cen)
    assert "gblur=sigma=1.50" in fc            # 6 px * 270/1080
    assert "lutyuv=y='val*0.480'" in fc and "[bgs]" in fc
    assert abs(_duracao(saida) - 2.0) < 0.2    # a imagem e infinita; quem manda e a pessoa
    verde = _pixel(saida, 1.0, 30, 100)
    assert verde[1] > 150 and verde[0] < 60, verde
    # pessoa por cima
    assert _pixel(saida, 1.0, 135, 300)[0] > 200
    # sombra: deslocada 3 px a esquerda (dx=-0,012*270) e borrada, escurece o verde rente a pessoa
    sombra = _pixel(saida, 1.0, PX - 1, 300)
    assert sombra[1] < verde[1] - 30, (sombra, verde)


def test_cenario_video_em_loop_dura_ate_o_fim_da_pessoa(tmp_path):
    cen = tmp_path / "cen.mp4"
    # cenario de 0,5 s: so com loop cobre os 2 s da pessoa
    _ffmpeg("-f", "lavfi", "-i", "color=c=0x0000FF:s=320x180:r=%d:d=0.5" % FPS,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cen))
    fundo = {"modo": "cenario", "arquivo": "cen.mp4", "tipo": "video", "desfoque": 0, "sombra": 0}
    saida, fc = _render(tmp_path, fundo, cen)
    assert "nullsink" in fc and "gblur" not in fc
    assert abs(_duracao(saida) - 2.0) < 0.2
    azul = _pixel(saida, 1.8, 30, 100)
    assert azul[2] > 150 and azul[0] < 60, azul


def test_cenario_da_biblioteca_renderiza(tmp_path):
    arq = CE.caminho("parede-neutra")
    assert arq is not None
    fundo = {"modo": "cenario", "cenario_id": "parede-neutra", "tipo": "imagem", "desfoque": 4, "sombra": 0.4}
    saida, _ = _render(tmp_path, fundo, arq)
    p = _pixel(saida, 0.5, 20, 60)
    assert p.mean() > 150, p                   # parede clara fora da pessoa
    assert _pixel(saida, 0.5, 135, 300)[0] > 200


def test_miniatura_da_biblioteca(tmp_path, monkeypatch):
    import locais
    monkeypatch.setattr(locais, "CACHE", tmp_path)
    m = CE.miniatura("sala-moderna", 120)
    from PIL import Image
    with Image.open(m) as im:
        assert im.width == 120
    assert CE.miniatura("sala-moderna", 120) == m
    shutil.rmtree(tmp_path / "cenarios")


def test_color_match_luz_pela_metade_tom_inteiro_e_gemeo_js():
    """Mesmos numeros do caso em frontend/src/profundidade.test.js."""
    g = C.ganho_color_match([120, 100, 90], [60, 70, 100], 1.0)
    assert [round(x, 4) for x in g] == [0.7, 0.8217, 1.3043]
    assert C.ganho_color_match([120, 100, 90], [60, 70, 100], 0.0) == [1.0, 1.0, 1.0]
    # cenario escuro: a luz da pessoa cai no maximo ate o piso 0,7, nunca apaga
    assert min(C.ganho_color_match([200, 200, 200], [10, 10, 10], 1.0)) >= 0.7
    # cenario de madeira (laranja): o tom sobe mas respeita o teto 1,35
    assert max(C.ganho_color_match([120, 120, 120], [200, 120, 40], 1.0)) <= 1.35


# ---------------------------------------------------- card nao e cenario ---
def test_card_da_manchete_nao_vira_cenario(tmp_path):
    """11/10/2026: o agente respondeu "poe a noticia atras de mim" com
    trocar_cenario(manchete_*.png) e o preview ficou um retangulo branco.
    O manifesto diz que o PNG e um card: recusa com a ferramenta certa."""
    import json
    import cenarios
    (tmp_path / "midia").mkdir()
    png = tmp_path / "midia" / "manchete_abc.png"
    png.write_bytes(b"x")
    (tmp_path / "midia" / "assets.json").write_text(json.dumps(
        [{"arquivo": "manchete_abc.png", "tipo": "manchete", "titulo": "t", "fonte": "G1"}]),
        encoding="utf-8")
    with pytest.raises(ValueError) as e:
        cenarios.aplicar({"fundo": {}}, "manchete_abc.png", pasta_projeto=tmp_path)
    assert "card_noticia" in str(e.value) and "cenario" in str(e.value)
    with pytest.raises(ValueError) as e:
        cenarios.aplicar({"fundo": {}}, "motion_titulo_1.webm", pasta_projeto=tmp_path)
    assert "motion graphics" in str(e.value)
    assert cenarios.nao_serve_de_cenario(tmp_path, "foto_escritorio.jpg") is None
