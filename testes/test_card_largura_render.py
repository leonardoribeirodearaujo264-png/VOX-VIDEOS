"""A escala do card de noticia muda a LARGURA do cartao renderizado.

    VOX_REMOTION_BASE=D:/VOX-VIDEOS/_tmp/base_qualidade python -m pytest testes/test_card_largura_render.py -q

Teste de uso real de 12/10/2026: "joga para o lado direito" encolheu o card
para escala 0,556 e o editor o pos em x 0,71 contando 0,9 x 0,556 = 50 % da
tela. O componente do Remotion ignorava a escala na largura (fixa em 90 %), e
o MP4 saiu com o card passando da borda direita. Medido depois da correcao:
escala 0,556 -> 51,6 % da tela; escala 1 -> 91,7 % (a sombra soma ~1,5 %).

Render de verdade: so roda onde o Remotion esta instalado (variavel
VOX_REMOTION_BASE apontando para uma base com ele). Sem isso, pulado -- e a
conferencia estatica abaixo continua valendo.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))


def test_componente_usa_a_escala_na_largura():
    src = (RAIZ / "_remotion" / "src" / "CardNoticia.tsx").read_text(encoding="utf-8")
    assert "Math.min(0.9, fracBase * escala)" in src


@pytest.mark.skipif(not os.environ.get("VOX_REMOTION_BASE"), reason="sem base com Remotion instalado")
def test_largura_renderizada_acompanha_a_escala(tmp_path, monkeypatch):
    # NUNCA locais.definir_base aqui: ela grava o ponteiro da pasta padrao
    # do computador (12/10/2026: o atalho do VOX passou a abrir a base de
    # teste). Basta apontar o Remotion para a base que ja o tem instalado.
    import caminhos
    import remotion
    monkeypatch.setattr(remotion, "pasta", lambda: Path(os.environ["VOX_REMOTION_BASE"]) / "Remotion")
    from PIL import Image
    if not remotion.disponivel():
        pytest.skip("Remotion nao instalado nesta base")
    remotion.garantir_site()
    props = {"largura": 1080, "altura": 1920, "segundos": 4.0, "fps": 30, "x": 0.5, "y": 0.25,
             "titulo": "Saidinha libera quase 3 mil presos no DF e no Maranhao", "veiculo": "ND Mais",
             "data": "10/10/2026", "dominio": "ndmais.com.br", "variante": "manchete"}
    larguras = {}
    for esc in (0.5, 1.0):
        dst = tmp_path / ("c%s.webm" % esc)
        remotion.renderizar("card_noticia", {**props, "escala": esc}, dst)
        png = tmp_path / ("c%s.png" % esc)
        subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-c:v", "libvpx-vp9", "-ss", "2.0", "-i", str(dst),
                        "-frames:v", "1", str(png)], creationflags=caminhos.SEM_JANELA, check=True)
        im = Image.open(png).convert("RGBA")
        bb = im.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
        larguras[esc] = (bb[2] - bb[0]) / im.width
    assert larguras[0.5] == pytest.approx(0.45, abs=0.03), larguras
    assert larguras[1.0] == pytest.approx(0.9, abs=0.03), larguras
