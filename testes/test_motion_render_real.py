"""Render REAL de cada composicao da biblioteca de motion (Remotion).

    python -m pytest testes/test_motion_render_real.py -q

Pula inteiro quando falta Node no PATH, o Chrome Headless Shell em
`_remotion/node_modules/.remotion` ou o site compilado em `_remotion/site`
(instalacao de desenvolvimento; na maquina do cliente isso fica em
<base>/Remotion). Com tudo no lugar, renderiza cada composicao do catalogo
por 1 s a 540x960 pelo mesmo `render.cjs` que o backend chama e confere:
  * o WebM existe e nao e vazio;
  * o container declara alfa (alpha_mode=1) e o quadro do meio tem pixels
    transparentes E pixels visiveis (a composicao e de verdade uma camada);
  * a saida relata 30 quadros e o tamanho pedido.
Demora ~10 s por composicao nesta maquina.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import motion_lib  # noqa: E402

REM = RAIZ / "_remotion"
NODE = shutil.which("node")
CHROME = next((REM / "node_modules" / ".remotion" / "chrome-headless-shell").rglob("chrome-headless-shell.exe"), None) \
    if (REM / "node_modules" / ".remotion" / "chrome-headless-shell").exists() else None
SITE = REM / "site" / "index.html"
FFMPEG = RAIZ / "_ffmpeg" / "bin" / "ffmpeg.exe"
FFPROBE = RAIZ / "_ffmpeg" / "bin" / "ffprobe.exe"
TEM_TUDO = bool(NODE) and CHROME is not None and SITE.exists() and FFMPEG.exists() and FFPROBE.exists()

ARGS = {
    "titulo": {"texto": "Você pode ser *preso*", "estilo": "destaque", "marcador": "pilula"},
    "card_noticia": {"titulo": "STF decide sobre cobrança abusiva", "veiculo": "G1", "dominio": "g1.globo.com"},
    "lower_third": {"nome": "Dra. Letícia", "cargo": "Advogada"},
    "contador": {"ate": 300, "sufixo": "%"},
    "checklist": {"itens": [{"texto": "um", "t": 0.3}, {"texto": "dois", "t": 0.6}]},
    "destaque": {"forma": "circulo", "largura": 0.4, "altura": 0.08},
    "juridico": {"item": "balanca"},
    "transicao": {"tipo": "wipe"},
    "grafico": {"titulo": "Multa", "pontos": [{"rotulo": "a", "valor": 40}, {"rotulo": "b", "valor": 20}]},
    "comparacao": {"a_titulo": "Antes", "a_itens": ["um"], "b_titulo": "Depois", "b_itens": ["dois"]},
    "linha_tempo": {"marcos": [{"rotulo": "Dia 1", "texto": "inicio"}, {"rotulo": "30 dias", "texto": "fim"}]},
}


def _alfa_do_quadro_do_meio(webm: Path, segundos: float) -> bytes:
    r = subprocess.run([str(FFMPEG), "-loglevel", "error", "-c:v", "libvpx-vp9", "-i", str(webm),
                        "-ss", "%.3f" % (segundos * 0.5), "-frames:v", "1", "-vf", "alphaextract",
                        "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-500:]
    return r.stdout


@pytest.mark.skipif(not TEM_TUDO, reason="precisa de Node + Chrome Headless Shell + site compilado em _remotion")
@pytest.mark.parametrize("tipo", list(motion_lib.TIPOS))
def test_renderiza_cada_composicao_com_alfa(tipo, tmp_path):
    seg = 0.5 if tipo == "transicao" else 1.0
    p = {"formato": "9:16", "video": {"fps": 30}, "tema": {"cor": "FFFFFF", "cor_destaque": "D4AF37"}}
    props = motion_lib.validar(tipo, {**ARGS[tipo], "t0": 2, "t1": 2 + seg}, p)
    props.update(largura=540, altura=960)
    webm = tmp_path / ("%s.webm" % tipo)
    pedido = {"composicao": motion_lib.composicao(tipo), "props": props, "saida": str(webm).replace("\\", "/"),
              "site": str(SITE.parent).replace("\\", "/"), "browserExecutable": str(CHROME).replace("\\", "/"),
              "licenseKey": "free-license", "codec": "vp9", "concurrency": None, "timeoutMs": 60000}
    arq = tmp_path / "pedido.json"; arq.write_text(json.dumps(pedido), encoding="utf-8")
    r = subprocess.run([NODE, str(REM / "render.cjs"), str(arq)], cwd=str(REM), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=240)
    linhas = [l for l in r.stdout.splitlines() if l.startswith("{")]
    assert linhas, "render.cjs nao escreveu a linha JSON:\n%s\n%s" % (r.stdout[-800:], r.stderr[-800:])
    res = json.loads(linhas[-1])
    assert res.get("ok"), res.get("erro")
    assert webm.exists() and webm.stat().st_size > 1024
    assert res["quadros"] == round(seg * 30) and (res["largura"], res["altura"]) == (540, 960)
    # alfa: o container declara e o quadro do meio tem transparente e visivel
    info = subprocess.run([str(FFPROBE), "-v", "error", "-show_streams", "-of", "json", str(webm)],
                          capture_output=True, text=True).stdout
    assert '"alpha_mode": "1"' in info.lower(), info[-600:]
    alfa = _alfa_do_quadro_do_meio(webm, seg)
    assert len(alfa) == 540 * 960
    visiveis = sum(1 for b in alfa if b > 0)
    assert visiveis > 200, "%s: quadro do meio sem nada visivel" % tipo
    if tipo != "transicao":        # a transicao e opaca no meio, de proposito
        assert alfa.count(0) > len(alfa) * 0.3, "%s: quadro do meio quase sem transparencia" % tipo
