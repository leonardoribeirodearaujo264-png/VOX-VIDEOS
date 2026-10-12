"""Zoom com tremor e trecho em preto e branco (Etapa 3): filtros do render
e ferramentas.

    python -m pytest testes/test_zoom_pb.py -q
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caminhos  # noqa: E402
import ferramentas  # noqa: E402
import motor  # noqa: E402


def projeto():
    return {"video": {"duracao": 20.0, "fps": 30},
            "auto": {"zoom_dinamico": True, "zoom_intensidade": 1.06,
                     "zoom_trechos": [{"t0": 4, "t1": 6, "intensidade": 1.15, "tremor": True},
                                      {"t0": 10, "t1": 12, "intensidade": 1.1}],
                     "pb_trechos": [[8, 10]]}}


def test_tremor_entra_no_x_y_do_zoompan_so_no_trecho_marcado():
    zp = motor.filtro_zoompan(projeto(), [[2, 20]], 1080, 1920, 30)
    assert zp.startswith("zoompan=z='min(1+")
    # trecho 4-6 da fonte vira 2-4 na saida (bloco comeca em 2 s)
    assert "x='iw/2-(iw/zoom/2)+(between(it,2.000,4.000)*0.0120*sin(it*41.0))*iw'" in zp
    assert "cos(it*29.0)" in zp and "between(it,8.000,10.000)*0.0120" not in zp
    # sem tremor: x/y simples
    p = projeto(); p["auto"]["zoom_trechos"][0].pop("tremor")
    zp2 = motor.filtro_zoompan(p, [[2, 20]], 1080, 1920, 30)
    assert "x='iw/2-(iw/zoom/2)'" in zp2 and "sin(" not in zp2
    assert motor.filtro_zoompan({"video": {"duracao": 5}, "auto": {}}, None, 1080, 1920, 30) == ""


def test_pb_vira_hue_s0_no_tempo_da_saida():
    assert motor.filtro_pb(projeto(), [[2, 20]]) == "hue=s=0:enable='between(t,6.000,8.000)'"
    assert motor.filtro_pb(projeto(), None) == "hue=s=0:enable='between(t,8.000,10.000)'"
    assert motor.filtro_pb({"video": {"duracao": 5}, "auto": {}}, None) == ""


def test_ffmpeg_aceita_zoompan_com_tremor_e_pb(tmp_path):
    p = projeto()
    vf = ",".join([motor.filtro_zoompan(p, None, 540, 960, 25), motor.filtro_pb(p, None)])
    saida = tmp_path / "s.mp4"
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=540x960:r=25:d=11", "-vf", vf, "-t", "11", "-pix_fmt", "yuv420p", str(saida)],
                       capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr[-500:] + "\n" + vf
    # em 9 s (dentro do P&B) o quadro e cinza: canais iguais
    png = tmp_path / "q.png"
    subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-ss", "9", "-i", str(saida), "-frames:v", "1", str(png)],
                   check=True, creationflags=caminhos.SEM_JANELA)
    from PIL import Image
    im = Image.open(png).convert("RGB")
    sat = sum(max(c) - min(c) for c in (im.getpixel((x, y)) for x in range(0, 540, 20) for y in range(0, 960, 20)))
    assert sat < 27 * 48 * 6          # praticamente sem cor
    png2 = tmp_path / "q2.png"
    subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-ss", "2", "-i", str(saida), "-frames:v", "1", str(png2)],
                   check=True, creationflags=caminhos.SEM_JANELA)
    im2 = Image.open(png2).convert("RGB")
    sat2 = sum(max(c) - min(c) for c in (im2.getpixel((x, y)) for x in range(0, 540, 20) for y in range(0, 960, 20)))
    assert sat2 > sat * 3            # fora do trecho: colorido


class Ctx:
    def __init__(self):
        self.p = {"id": "t", "video": {"duracao": 20.0, "fps": 30}, "auto": {}}

    def aplicar(self, patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(self.p.get(k), dict):
                self.p[k].update(v)
            else:
                self.p[k] = v
        return self.p

    def d(self):
        return {"projeto": lambda: self.p, "palavras": lambda: [], "aplicar": self.aplicar, "rodada": "r"}


def test_ferramentas_zoom_tremor_e_preto_e_branco():
    c = Ctx()
    texto, patch = ferramentas.executar("zoom_em_trecho", {"t0": 3, "t1": 5, "intensidade": 1.2, "tremor": True}, c.d())
    assert "com tremor" in texto and c.p["auto"]["zoom_trechos"][0]["tremor"] is True
    texto, patch = ferramentas.executar("trecho_preto_e_branco", {"t0": 6, "t1": 8}, c.d())
    assert c.p["auto"]["pb_trechos"] == [[6.0, 8.0]] and "preto e branco" in texto
    ferramentas.executar("trecho_preto_e_branco", {"t0": 1, "t1": 2}, c.d())
    assert c.p["auto"]["pb_trechos"] == [[1.0, 2.0], [6.0, 8.0]]
    ferramentas.executar("trecho_preto_e_branco", {"limpar": True}, c.d())
    assert c.p["auto"]["pb_trechos"] == []
    assert "trecho_preto_e_branco" in ferramentas.MUTAM


# ---------------------------------------------------- zoom alternado ------
# Cortes invisiveis (12/10/2026): a cada emenda o enquadramento troca entre
# 1.0 e 1.07, seco. Gemeo em frontend/src/zoom.test.js.
def test_zoom_alternado_entra_nos_blocos_impares_em_tempo_de_saida():
    p = {"video": {"duracao": 20.0, "fps": 30},
         "auto": {"zoom_alternado": True, "zoom_alternado_intensidade": 1.07}}
    blocos = [[0, 4], [5, 8], [10, 20]]          # saida: 0-4, 4-7, 7-17
    assert motor.blocos_alternados(p["auto"], blocos, 20.0) == [(4.0, 7.0, 0.07)]
    z = motor.expressao_zoom(p, blocos)
    assert z == "min(1+gte(it,4.000000)*lt(it,7.000000)*0.0700,1.45)"
    zp = motor.filtro_zoompan(p, blocos, 1080, 1920, 30)
    assert zp.startswith("zoompan=z='min(1+gte(it,4.000000)")


def test_zoom_alternado_sem_corte_ou_desligado_nao_entra():
    p = {"video": {"duracao": 20.0, "fps": 30}, "auto": {"zoom_alternado": True}}
    assert motor.expressao_zoom(p, None) == ""
    assert motor.expressao_zoom(p, [[0, 20]]) == ""
    p["auto"]["zoom_alternado"] = False
    assert motor.expressao_zoom(p, [[0, 4], [5, 20]]) == ""


def test_zoom_alternado_soma_ao_global_e_respeita_o_teto():
    p = {"video": {"duracao": 20.0, "fps": 30},
         "auto": {"zoom_dinamico": True, "zoom_intensidade": 1.06,
                  "zoom_alternado": True, "zoom_alternado_intensidade": 9}}
    z = motor.expressao_zoom(p, [[0, 4], [5, 20]])
    assert "*0.3000" in z and z.endswith(",1.45)")       # intensidade presa em 1.3
