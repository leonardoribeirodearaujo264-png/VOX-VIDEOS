"""Copiar estilo (parte A): fonte do Google Fonts, fontes no render, comparar,
estilos salvos e rota barata para mudanca de estilo.

    python -m pytest testes/test_copiar_estilo.py -q

Sem rede: o HTTP do Google Fonts e simulado; o video e um lavfi de 1 s.
"""

from __future__ import annotations

import io
import json
import struct
import subprocess
import sys
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

import fontes_google  # noqa: E402
import montar  # noqa: E402
import vox  # noqa: E402


def _ttf_falso(assinatura=b"\x00\x01\x00\x00") -> bytes:
    return assinatura + struct.pack(">HHHH", 4, 64, 2, 0) + b"\x00" * 16 * 4 + b"\x00" * 200


CSS = """
@font-face { font-family: 'Poppins'; font-style: normal; font-weight: 700;
  src: url(https://fonts.gstatic.com/s/poppins/v1/Poppins-Bold.ttf) format('truetype'); }
@font-face { font-family: 'Poppins'; font-style: normal; font-weight: 800;
  src: url(https://fonts.gstatic.com/s/poppins/v1/Poppins-ExtraBold.ttf) format('truetype'); }
"""


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _rede_falsa(monkeypatch, respostas: dict):
    pedidos = []

    def abrir(url):
        pedidos.append(url)
        for prefixo, dados in respostas.items():
            if url.startswith(prefixo):
                if isinstance(dados, tuple):              # redirecionamento
                    return dados[0], dados[1], None
                return 200, None, _Resp(dados)
        return 404, None, None
    monkeypatch.setattr(fontes_google, "_abrir", abrir)
    monkeypatch.setattr(fontes_google, "_conferir_rede", lambda url: None)
    return pedidos


@pytest.fixture
def trabalho(tmp_path, monkeypatch):
    t = tmp_path / "trabalho"
    (t / "entrada").mkdir(parents=True)
    (t / "entrada" / "projeto.json").write_text(json.dumps({"fonte": "entrada/v.mp4", "duracao": 1.0}),
                                                encoding="utf-8")
    monkeypatch.setattr(vox, "TRABALHO", t.resolve())
    return t.resolve()


# ------------------------------------------------------------ vox fonte ----
def test_fonte_baixa_do_google_valida_e_registra(trabalho, monkeypatch):
    pedidos = _rede_falsa(monkeypatch, {"https://fonts.googleapis.com/css2": CSS.encode(),
                                        "https://fonts.gstatic.com/": _ttf_falso()})
    assert vox.main(["fonte", "Poppins", "--pesos", "700,800"]) == 0
    assert pedidos[0].startswith("https://fonts.googleapis.com/css2?family=Poppins:wght@700;800")
    pasta = trabalho / "assets" / "fontes"
    assert sorted(f.name for f in pasta.iterdir()) == ["Poppins-700.ttf", "Poppins-800.ttf"]
    reg = json.loads((trabalho / "assets" / "fontes.json").read_text(encoding="utf-8"))
    assert {r["peso"] for r in reg} == {700, 800}
    assert all(r["fonte"] == "Google Fonts" and r["licenca"] == "OFL/Apache (Google Fonts)" for r in reg)


def test_fonte_recusa_bytes_que_nao_sao_fonte(trabalho, monkeypatch):
    _rede_falsa(monkeypatch, {"https://fonts.googleapis.com/css2": CSS.encode(),
                              "https://fonts.gstatic.com/": b"<html>nao sou fonte</html>" * 10})
    assert vox.main(["fonte", "Poppins"]) == 2
    assert not list((trabalho / "assets" / "fontes").glob("*.ttf"))
    with pytest.raises(fontes_google.FonteRecusada):
        fontes_google.validar_fonte(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
    assert fontes_google.validar_fonte(_ttf_falso(b"OTTO")) == "otf"


def test_fonte_recusa_host_que_nao_e_do_google(trabalho, monkeypatch):
    css_mau = CSS.replace("https://fonts.gstatic.com", "https://exemplo.com")
    _rede_falsa(monkeypatch, {"https://fonts.googleapis.com/css2": css_mau.encode(),
                              "https://exemplo.com/": _ttf_falso()})
    assert vox.main(["fonte", "Poppins"]) == 2
    for url in ("http://fonts.gstatic.com/x.ttf", "https://fonts.gstatic.com.mal.com/x.ttf",
                "https://127.0.0.1/x.ttf", "file:///C:/Windows/Fonts/arial.ttf"):
        with pytest.raises(fontes_google.FonteRecusada):
            fontes_google.conferir_host(url, fontes_google.HOSTS_ARQUIVO)


def test_fonte_redirecionamento_para_fora_do_google_e_recusado(monkeypatch):
    _rede_falsa(monkeypatch, {"https://fonts.gstatic.com/a.ttf": (302, "https://exemplo.com/a.ttf")})
    with pytest.raises(fontes_google.FonteRecusada):
        fontes_google.buscar("https://fonts.gstatic.com/a.ttf", fontes_google.HOSTS_ARQUIVO, 1000)


def test_nome_de_fonte_invalido_nao_vai_para_a_url():
    for ruim in ("../../x", "Poppins&evil=1", "", "a" * 80):
        with pytest.raises(fontes_google.FonteRecusada):
            fontes_google.validar_familia(ruim)


# -------------------------------------------------------------- fontsdir ----
def test_fontsdir_junta_vox_e_projeto(tmp_path):
    raiz = tmp_path / "_fontes"
    raiz.mkdir()
    (raiz / "Inter.ttf").write_bytes(_ttf_falso())
    trab = tmp_path / "trab"
    assert montar.pasta_fontes(trab, raiz) == raiz                    # sem fonte baixada: a do VOX direto
    (trab / "assets" / "fontes").mkdir(parents=True)
    (trab / "assets" / "fontes" / "Poppins-800.ttf").write_bytes(_ttf_falso())
    junta = montar.pasta_fontes(trab, raiz)
    assert junta == trab / "previas" / "_fontes_render"
    assert sorted(f.name for f in junta.iterdir()) == ["Inter.ttf", "Poppins-800.ttf"]
    filtro = montar._filtro_ass(trab / "v1" / "legenda.ass", junta)
    assert "_fontes_render" in filtro and filtro.startswith("ass='")
    (trab / "assets" / "fontes" / "Poppins-800.ttf").unlink()
    (trab / "assets" / "fontes" / "Anton-400.ttf").write_bytes(_ttf_falso())
    assert sorted(f.name for f in montar.pasta_fontes(trab, raiz).iterdir()) == ["Anton-400.ttf", "Inter.ttf"]


# -------------------------------------------------------------- comparar ----
def test_comparar_lado_a_lado(trabalho):
    from PIL import Image
    import caminhos
    (trabalho / "assets").mkdir()
    Image.new("RGB", (90, 160), (200, 30, 30)).save(trabalho / "assets" / "ref.png")
    video = trabalho / "versoes" / "v1" / "final.mp4"
    video.parent.mkdir(parents=True)
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=blue:s=180x320:d=1", "-pix_fmt", "yuv420p", str(video)],
                       capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert vox.main(["comparar", "assets/ref.png", "versoes/v1/final.mp4", "0.5"]) == 0
    saida = trabalho / "previas" / "comparar.jpg"
    im = Image.open(saida)
    assert im.height == 720 + 34
    assert im.getpixel((20, 300))[0] > 150                      # esquerda = referencia (vermelha)
    assert im.getpixel((im.width - 20, 300))[2] > 150           # direita = quadro do video (azul)
    eventos = [json.loads(l) for l in (trabalho / "eventos.jsonl").read_text(encoding="utf-8").splitlines()]
    assert eventos[-1]["tipo"] == "quadro" and eventos[-1]["arquivo"] == "previas/comparar.jpg"


def test_comparar_fora_da_pasta_e_recusado(trabalho):
    assert vox.main(["comparar", "../fora.png", "v.mp4", "0"]) == 2


# ---------------------------------------------------------- meus estilos ----
def _modulo_falso(monkeypatch, estilos):
    m = types.ModuleType("meus_estilos")
    m.listar = lambda: [{"id": e["id"], "nome": e["nome"], "criado_em": "2026-10-12", "miniatura": None}
                        for e in estilos]

    def carregar(chave):
        for e in estilos:
            if chave in (e["id"], e["nome"]):
                return e
        raise KeyError(chave)
    m.carregar = carregar
    monkeypatch.setitem(sys.modules, "meus_estilos", m)


def test_estilos_meus_lista_e_mostra(trabalho, monkeypatch, capsys):
    est = {"id": "amarelo-forte", "nome": "Amarelo forte",
           "legenda": {"estilo": "02-reels-amarelo", "ajustes": {"fonte": "Poppins ExtraBold"}},
           "marca": {"arroba": "@meuperfil"}, "elementos": {}, "fontes": [{"familia": "Archivo Black", "pesos": [400]}]}
    _modulo_falso(monkeypatch, [est])
    assert vox.main(["estilos-meus"]) == 0
    assert "amarelo-forte" in capsys.readouterr().out
    assert vox.main(["estilo-meu", "Amarelo forte"]) == 0
    out = capsys.readouterr().out
    assert '"02-reels-amarelo"' in out and 'vox fonte "Archivo Black"' in out     # fonte que falta: avisa
    (trabalho / "assets" / "fontes").mkdir(parents=True)
    (trabalho / "assets" / "fontes" / "ArchivoBlack-400.ttf").write_bytes(_ttf_falso())
    assert vox.main(["estilo-meu", "amarelo-forte"]) == 0
    assert "vox fonte" not in capsys.readouterr().out
    assert vox.main(["estilo-meu", "nao-existe"]) == 2


def test_estilos_meus_vazio(trabalho, monkeypatch, capsys):
    _modulo_falso(monkeypatch, [])
    assert vox.main(["estilos-meus"]) == 0
    assert "nenhum estilo" in capsys.readouterr().out


# ------------------------------------------------------------------ rota ----
@pytest.mark.parametrize("pedido, leve", [
    ("legenda palavra por palavra com destaque amarelo", True),
    ("usa o modelo Notícia Urgente", True),
    ("aplica o estilo Amarelo forte", True),
    ("deixa a legenda igual a essa", True),
    ("deixa a legenda igual a essa imagem", True),
    ("aplica o meu estilo salvo", True),
    ("usa o modelo Notícia Urgente e pesquisa uma notícia sobre o STF", False),
    ("deixa a legenda igual a essa e corta o começo", False),
    ("aplica o estilo X e troca o fundo", False),
    ("pesquisa uma notícia e coloca com destaque", False),
])
def test_mudanca_de_estilo_vai_para_a_rota_barata(pedido, leve):
    from agente import custo
    r = custo.rotear(pedido, tem_versao=True)
    assert r["leve"] is leve, (pedido, r)


def test_estilo_sem_versao_continua_primeira_edicao():
    from agente import custo
    assert custo.rotear("usa o modelo Notícia Urgente", tem_versao=False)["leve"] is False


def test_estilo_meu_sugere_familia_e_peso_do_google_fonts():
    """'Montserrat Bold' guardado no estilo vira `vox fonte "Montserrat" --pesos 700`
    (visto em 12/10/2026: o agente pediu "Montserrat Bold" e o Google recusou)."""
    assert vox._familia_e_peso("Montserrat Bold") == ("Montserrat", {700})
    assert vox._familia_e_peso("Poppins ExtraBold") == ("Poppins", {800})
    assert vox._familia_e_peso("Bebas Neue") == ("Bebas Neue", {400, 700})


def test_comparar_mesma_largura_e_rotulo_com_acento(tmp_path):
    """Os dois lados na mesma largura (o tamanho da letra se compara pela
    largura); print de celular mais estreito nao engana mais."""
    from PIL import Image
    ref, q = tmp_path / "ref.png", tmp_path / "q.png"
    Image.new("RGB", (540, 1170), (200, 0, 0)).save(ref)
    Image.new("RGB", (405, 720), (0, 0, 200)).save(q)
    saida = vox.comparar_imagens(ref, q, tmp_path / "c.jpg")
    im = Image.open(saida)
    assert im.width == 2 * 405 + 12
    assert im.height == 34 + round(1170 * 405 / 540)


def test_vox_fonte_com_peso_no_nome_tenta_familia_e_peso(tmp_path, monkeypatch):
    """`vox fonte "Montserrat Bold"`: o nome inteiro primeiro (pode ser familia,
    como "Archivo Black"); se o Google recusar, "Montserrat" peso 700."""
    pedidos = []

    def falso(familia, pesos, destino):
        pedidos.append((familia, pesos))
        if familia == "Montserrat Bold":
            raise fontes_google.FonteRecusada("HTTP 400")
        return [{"arquivo": Path(destino) / "Montserrat-700.ttf", "familia": familia, "peso": 700, "url": "x"}]

    monkeypatch.setattr(fontes_google, "baixar_familia", falso)
    monkeypatch.setattr(vox, "registrar_fonte", lambda d: None)
    monkeypatch.setattr(vox, "evento", lambda *a, **k: None)
    monkeypatch.setattr(vox, "caminho", lambda r, *a: tmp_path / r)
    assert vox.main(["fonte", "Montserrat Bold"]) == 0
    assert pedidos[0][0] == "Montserrat Bold" and pedidos[1] == ("Montserrat", "700")
