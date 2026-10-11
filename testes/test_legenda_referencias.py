"""Legenda com os recursos das referencias (Etapa 3): acumular, fantasma,
destaque por peso e pilula na palavra ativa -- no ASS (render) e nos
presets novos.

    python -m pytest testes/test_legenda_referencias.py -q

  * acumular: a palavra ainda nao falada nao entra no dialogo;
  * fantasma: ela entra apagada (\\alpha&HA6&) e volta opaca;
  * destaque_negrito: a palavra ativa e a chave levam \\b1 (peso), nao cor;
  * caixa_destaque + caixa_bloco: a ativa ganha \\3c na cor de destaque com
    texto escuro (a pilula); sem caixa de bloco a pilula nao se aplica;
  * os quatro presets novos existem, carregam e renderizam de verdade.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caminhos  # noqa: E402
import caption_styles as C  # noqa: E402

PALAVRAS = [{"text": "o", "start": 0.2, "end": 0.4}, {"text": "cliente", "start": 0.45, "end": 0.9},
            {"text": "tem", "start": 1.0, "end": 1.2}, {"text": "direito", "start": 1.25, "end": 1.8}]


def base(**extra) -> dict:
    p = json.loads((RAIZ / "presets" / "legendas" / "06-clean.json").read_text(encoding="utf-8"))
    p.update({"max_palavras": 4, "animacao": "pop", "intensidade": 108, "cor_destaque": "F5A623"})
    p.update(extra)
    return p


def dialogos(p):
    return [l for l in C.gerar(p, PALAVRAS, 0.0).splitlines() if l.startswith("Dialogue")]


def test_acumular_esconde_as_palavras_futuras():
    d = dialogos(base(acumular=True))
    assert "cliente" not in d[0] and "tem" not in d[0]            # 1a fala: so "o"
    assert "cliente" in d[1] and "tem" not in d[1]
    assert "direito" in d[3]
    d2 = dialogos(base())
    assert "direito" in d2[0]                                     # sem acumular: bloco inteiro


def test_fantasma_mostra_a_futura_apagada():
    d = dialogos(base(acumular=True, fantasma=True))
    assert "{\\alpha&HA6&}cliente{\\alpha&H00&}" in d[0]
    assert "{\\alpha&HA6&}cliente" not in d[1]                    # falada: opaca
    d2 = dialogos(base(acumular=True, fantasma=True, fantasma_alpha=200))
    assert "\\alpha&HC8&" in d2[0]


def test_destaque_por_peso_usa_b1_e_nao_cor():
    d = dialogos(base(destaque_negrito=True, cor="FFFFFF", cor_destaque="FFFFFF"))
    assert "\\b1" in d[0] and "\\b0" in d[0]
    # "direito" e palavra-chave: negrito mesmo quando nao e a ativa
    assert "{\\c&H00FFFFFF\\b1}direito{\\c&H00FFFFFF\\b0}" in d[0]


def test_pilula_so_com_caixa_de_bloco():
    d = dialogos(base(caixa_bloco=True, caixa_alpha=40, caixa_destaque=True, contorno_px=10))
    assert "\\3c&H2823A6F5" in d[0] and "\\c&H00141414" in d[0]
    assert "\\3c&H28000000" in d[0]                              # fecha de volta na cor da caixa
    assert "BorderStyle" not in d[0]
    sem = dialogos(base(caixa_destaque=True))
    assert "&H2823A6F5" not in sem[0]


def test_sobrepor_aceita_os_campos_novos(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps(base()), encoding="utf-8")
    p = C.carregar(f, ["acumular=true", "fantasma=1", "destaque_negrito=true", "caixa_destaque=true",
                       "fantasma_alpha=150", "destaque_fonte=Instrument Serif", "destaque_italico=true"])
    assert p["acumular"] is True and p["fantasma"] is True and p["fantasma_alpha"] == 150
    assert p["destaque_fonte"] == "Instrument Serif" and p["destaque_italico"] is True


@pytest.mark.parametrize("nome", ["13-estudio-roxo", "14-cartao-bege", "15-serif-editorial", "16-painel-terracota"])
def test_presets_das_referencias_geram_ass_e_renderizam(tmp_path, nome):
    p = json.loads((RAIZ / "presets" / "legendas" / (nome + ".json")).read_text(encoding="utf-8"))
    assert p["id"] == nome and p["acumular"] is True and p["maiusculas"] is False
    ass = C.gerar(p, PALAVRAS, 0.0)
    assert ass.count("Dialogue") == 4
    f = tmp_path / "l.ass"
    f.write_text(ass, encoding="utf-8")
    saida = tmp_path / "q.png"
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=0x334455:s=1080x1920:r=25:d=2", "-ss", "1.3", "-vf",
                        "ass=l.ass:fontsdir='%s'" % str(caminhos.FONTES).replace("\\", "/").replace(":", "\\:"),
                        "-frames:v", "1", str(saida)], capture_output=True, text=True, cwd=str(tmp_path),
                       creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr[-400:]
    from PIL import Image
    im = Image.open(saida).convert("RGB")
    w, h = im.size
    # ha texto claro na faixa da legenda (y_pct - 12% .. y_pct)
    y0, y1 = int(h * (p["y_pct"] - 12) / 100), int(h * p["y_pct"] / 100)
    # fundo 0x334455 soma 204; qualquer letra (branca, lilas, creme) passa de 400
    claros = sum(1 for x in range(0, w, 6) for y in range(y0, y1, 4) if sum(im.getpixel((x, y))) > 400)
    assert claros > 30, nome
