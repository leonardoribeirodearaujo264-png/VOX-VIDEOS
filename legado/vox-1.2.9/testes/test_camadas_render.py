"""Paridade preview = render das camadas que a caixa de transformacao mexe:
3D com rotacao/entrada/saida, motion que gira e redimensiona pela fila,
glifo do Instagram no @.

    python -m pytest testes/test_camadas_render.py -q

  * o 3D entra no filtergraph com rotate, alfa por quadro (a mesma cadeia
    das outras camadas) e scale por quadro, cada clipe com o tempo
    deslocado (origem) -- e o ffmpeg renderiza de verdade com clipes
    sinteticos;
  * `desloca_t` so troca a variavel de tempo;
  * o re-render do motion entra na fila com as props atuais, troca o
    arquivo so quando termina e, se falhar, o anterior continua valendo;
  * a fila recompila o site quando a assinatura das composicoes muda;
  * o chip do @ com --instagram tem o glifo a esquerda do texto.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import animacao as A  # noqa: E402
import caminhos  # noqa: E402
import remotion  # noqa: E402
from agente import tres_d  # noqa: E402


def test_desloca_t_so_a_variavel_de_tempo():
    assert A.desloca_t("lt(t,0.3)*clip((t-0.1)/0.2,0,1)+sin(t)", 1.5) == \
        "lt((t+1.500),0.3)*clip(((t+1.500)-0.1)/0.2,0,1)+sin((t+1.500))"
    assert A.desloca_t("trunc(iw*0.5)", 2.0) == "trunc(iw*0.5)"


def test_expressoes_com_origem_continuam_a_curva():
    anim = {"entrada": {"tipo": "aparecer", "dur": 0.5, "ease": "linear"},
            "saida": {"tipo": "aparecer", "dur": 0.5, "ease": "linear"}}
    ex0 = A.expressoes(anim, 2.0, 6.0, 1080, 1920, 0.5, 0.3)
    ex1 = A.expressoes(anim, 2.0, 6.0, 1080, 1920, 0.5, 0.3, origem=1.5)
    assert "(T+1.500)" in ex1["alpha_geq"] and "(T+" not in ex0["alpha_geq"]
    # a regua da saida (overlay) nao muda com a origem
    assert ex0["x"] == ex1["x"] and ex0["y"] == ex1["y"]


def _clipes(tmp_path: Path) -> dict:
    """Tres WebM VP9 com alfa (quadrado amarelo meio transparente) + o json."""
    arqs = {}
    for nome, dur in (("entrada", 0.4), ("parado", 0.6), ("saida", 0.4)):
        f = tmp_path / ("cal-x-%s.webm" % nome)
        r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi",
                            "-i", "color=c=0xFFD400@0.8:s=200x200:r=25:d=%.1f,format=yuva420p" % dur,
                            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", str(f)],
                           capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
        assert r.returncode == 0, r.stderr[-400:]
        arqs[nome] = {"arquivo": f.name, "duracao": dur, "quadros": int(dur * 25), "loop": nome == "parado"}
    arqs["parado"]["movimento"] = {"cx": 100.0, "cy_centro": 100.0, "coef_px": 4.0, "periodo_s": 0.6, "alt": 60.0}
    d = {"elemento": "cal", "variante": "x", "largura": 200, "altura": 200, "fps": 25,
         "face": {"cantos": "x"}, "texto": {"compensacao_ffmpeg": 0.057}, "clipes": arqs,
         "_pasta": str(tmp_path), "id": "cal-x"}
    return d


def test_3d_gira_anima_e_renderiza_de_verdade(tmp_path):
    d = _clipes(tmp_path)
    el = {"id": "d1", "elemento": "cal-x", "texto": "17", "t0": 1.0, "t1": 3.0, "x": 0.5, "y": 0.4,
          "escala": 0.5, "rot": 30, "entrada": {"tipo": "crescer", "dur": 0.4, "ease": "rebote"},
          "saida": {"tipo": "deslizar_baixo", "dur": 0.3, "ease": "suave"}, "flutuar": True}
    import grafo
    partes = tres_d.filtros(el, d, (1.0, 3.0), 540, 960, 1, 2, 3, "bg", "fim", 0,
                            grafo.escapar_caminho(tres_d.FONTE_TEXTO))
    vf = ";".join(partes)
    assert vf.count("rotate=a=0.52360") == 3                      # os tres clipes giram
    assert vf.count("scale2ref") == 3                             # alfa por quadro em cada um (mascara 2x2, so de T)
    assert vf.count("geq=lum='255*(") == 3
    assert "drawtext=" in vf and vf.count("drawtext=") == 1       # texto so no parado
    assert "e3d0par_p" in vf and "[fim]" in vf
    # o parado comeca 0,4 s depois do inicio: a curva continua de la
    assert "(T+0.400)" in vf
    assert "eval=frame" in vf                                     # crescer: scale por quadro
    # render real: fundo de 4 s + os tres clipes
    entradas = tres_d.entradas_ffmpeg(d, tres_d.voltas_do_parado(d, (1.0, 3.0)))
    cmd = [caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x224466:s=540x960:r=25:d=4"]
    for e in entradas:
        cmd += e
    saida = tmp_path / "s.mp4"
    cmd += ["-filter_complex", "[0:v]null[bg];" + vf, "-map", "[fim]", "-t", "4", "-pix_fmt", "yuv420p", str(saida)]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr[-800:] + "\n" + vf[:600]
    assert saida.stat().st_size > 2000
    # em 2,0 s (parado) ha amarelo no meio da tela; em 0,5 s (antes) nao
    def amarelo_em(t):
        png = tmp_path / ("q%.1f.png" % t)
        subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-ss", str(t), "-i", str(saida),
                        "-frames:v", "1", str(png)], check=True, creationflags=caminhos.SEM_JANELA)
        from PIL import Image
        im = Image.open(png).convert("RGB")
        w, h = im.size
        return sum(1 for x in range(int(w * 0.35), int(w * 0.65), 4) for y in range(int(h * 0.3), int(h * 0.5), 4)
                   if (lambda p: p[0] > 150 and p[1] > 120 and p[2] < 120)(im.getpixel((x, y))))
    assert amarelo_em(2.0) > 20 and amarelo_em(0.5) == 0


def test_sem_rotacao_nem_texto_nao_entra_rotate_nem_drawtext(tmp_path):
    d = _clipes(tmp_path)
    el = {"id": "d1", "elemento": "cal-x", "t0": 1.0, "t1": 3.0, "x": 0.5, "y": 0.4, "escala": 0.5}
    vf = ";".join(tres_d.filtros(el, d, (1.0, 3.0), 540, 960, 1, 2, 3, "bg", "fim", 0, "f"))
    assert "rotate=" not in vf and "drawtext=" not in vf and "alphaextract" in vf


# ------------------------------------------------------------- motion -----
@pytest.fixture
def mundo(monkeypatch, tmp_path):
    import app as backend
    import locais
    monkeypatch.setattr(locais, "BASE", tmp_path)
    monkeypatch.setattr(locais, "CONFIG", tmp_path / "config.json", raising=False)
    projetos = tmp_path / "Projetos"; projetos.mkdir()
    monkeypatch.setattr(backend, "PROJETOS", projetos)
    d = projetos / "p1"; (d / "midia").mkdir(parents=True); (d / "captions").mkdir()
    (d / "midia" / "velho.webm").write_bytes(b"velho")
    p = {"id": "p1", "video": {"arquivo": "v.mp4", "duracao": 10.0, "fps": 30, "largura": 1080, "altura": 1920},
         "formato": "9:16", "cortes": [], "elementos": [],
         "motion": [{"id": "mo1", "tipo": "titulo", "t0": 1, "t1": 4, "estado": "ok", "arquivo": "velho.webm",
                     "props": {"largura": 1080, "altura": 1920, "segundos": 3, "fps": 30, "x": 0.5, "y": 0.3,
                               "escala": 1, "rot": 0, "texto": "OI"}, "x": 0.5, "y": 0.3}]}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    monkeypatch.setattr(remotion, "garantir_site", lambda: False)
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False), backend, d


def _esperar(cond, s=10):
    fim = time.time() + s
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_re_render_troca_o_arquivo_so_quando_termina(mundo, monkeypatch):
    cliente, backend, d = mundo
    chamadas = []

    def render(tipo, props, destino, licenca=None, progresso=None, **k):
        chamadas.append(props)
        Path(destino).write_bytes(b"novo")
        return {"arquivo": Path(destino).name, "segundos": 1.0, "quadros": 90}
    monkeypatch.setattr(remotion, "renderizar", render)
    r = cliente.post("/api/projetos/p1/motion/mo1/render", json={"escala": 1.6, "rot": 15})
    assert r.status_code == 200, r.text
    m = r.json()["motion"]
    assert m["estado"] == "fila" and m["props_pendentes"]["escala"] == 1.6 and m["props_pendentes"]["rot"] == 15
    assert m["arquivo"] == "velho.webm"                      # o antigo segue ate o novo ficar pronto
    assert _esperar(lambda: backend.ler("p1")["motion"][0]["estado"] == "ok" and
                    backend.ler("p1")["motion"][0]["arquivo"] != "velho.webm")
    m = backend.ler("p1")["motion"][0]
    assert m["props"]["escala"] == 1.6 and m["props"]["rot"] == 15 and m["escala"] == 1.6 and m["rot"] == 15
    assert "props_pendentes" not in m and not (d / "midia" / "velho.webm").exists()
    assert (d / "midia" / m["arquivo"]).read_bytes() == b"novo"
    assert chamadas[0]["escala"] == 1.6 and chamadas[0]["texto"] == "OI"
    # mesma coisa de novo: igual, nao enfileira
    r = cliente.post("/api/projetos/p1/motion/mo1/render", json={})
    assert r.status_code == 200 and r.json().get("igual") is True


def test_re_render_que_falha_mantem_o_anterior(mundo, monkeypatch):
    cliente, backend, d = mundo

    def render(*a, **k):
        raise remotion.ErroRemotion("chrome caiu", acao="")
    monkeypatch.setattr(remotion, "renderizar", render)
    r = cliente.post("/api/projetos/p1/motion/mo1/render", json={"rot": 45})
    assert r.status_code == 200
    assert _esperar(lambda: backend.ler("p1")["motion"][0].get("erro"))
    m = backend.ler("p1")["motion"][0]
    assert m["estado"] == "ok" and m["arquivo"] == "velho.webm" and "mantido o render anterior" in m["erro"]
    assert m["props"]["rot"] == 0 and m["rot"] == 45           # a vontade fica; o WebM e o antigo


def test_fila_recompila_o_site_quando_as_composicoes_mudam(monkeypatch, tmp_path):
    import locais
    monkeypatch.setattr(locais, "BASE", tmp_path)
    proj = tmp_path / "Remotion" / "projeto"
    (proj / "site").mkdir(parents=True)
    (proj / "site" / "index.html").write_text("x")
    (tmp_path / "Remotion" / "node").mkdir()
    (tmp_path / "Remotion" / "node" / "node.exe").write_bytes(b"x")
    # bundler e CLI presentes: sem eles a fila reinstala as devDependencies
    # antes de compilar (poda da Etapa 4), e isso e outro teste (test_remotion)
    for rel in ("node_modules/@remotion/bundler/package.json", "node_modules/@remotion/cli/remotion-cli.js",
                "node_modules/@remotion/renderer/package.json"):
        (proj / rel).parent.mkdir(parents=True, exist_ok=True); (proj / rel).write_text("{}")
    # os pacotes de runtime tambem estao instalados (senao a compilacao os instalaria antes)
    for n in json.loads((remotion.FONTE / "package.json").read_text(encoding="utf-8"))["dependencies"]:
        (proj / "node_modules" / Path(*n.split("/")) / "package.json").parent.mkdir(parents=True, exist_ok=True)
        (proj / "node_modules" / Path(*n.split("/")) / "package.json").write_text("{}")
    npm = tmp_path / "Remotion" / "node" / "node_modules" / "npm" / "bin" / "npm-cli.js"
    npm.parent.mkdir(parents=True); npm.write_text("")       # a poda depois da compilacao usa o npm
    assert remotion.site_atualizado() is False                 # sem assinatura = velho
    rodou = []

    def rodar(cmd, cwd, t, cancelado, rotulo, **k):
        rodou.append((cmd[-1], rotulo))
        if rotulo.startswith("npm install"):                     # o install traz tambem os pacotes de runtime
            for n in json.loads((proj / "package.json").read_text(encoding="utf-8"))["dependencies"]:
                f = proj / "node_modules" / Path(*n.split("/")) / "package.json"
                f.parent.mkdir(parents=True, exist_ok=True); f.write_text("{}")
        return ""
    monkeypatch.setattr(remotion, "_rodar", rodar)
    monkeypatch.setattr(remotion, "garantir_site", remotion.garantir_site_real)   # a bateria o trava (conftest)
    assert remotion.garantir_site() is True
    # compila e, em seguida, poda de novo (Etapa 4: instalacao menor)
    assert rodou[0] == ("bundle.mjs", "compilacao") and any("prune" in r[1] or "poda" in r[1].lower() for r in rodou[1:]), rodou
    assert remotion.site_atualizado() is True
    assert (proj / "src" / "Root.tsx").exists()                 # copiou o codigo novo
    assert remotion.garantir_site() is False                   # ja esta em dia
    # mudou uma composicao: a assinatura muda
    monkeypatch.setattr(remotion, "assinatura_fonte", lambda: "outra")
    assert remotion.site_atualizado() is False


# ---------------------------------------------------------- instagram -----
def test_chip_com_instagram_tem_o_glifo_a_esquerda(tmp_path):
    import watermark as W
    sem = W.montar_chip("pilula", "@vox", 40, "FFFFFF", "000000", "Montserrat ExtraBold", None, "")
    com = W.montar_chip("pilula", "@vox", 40, "FFFFFF", "000000", "Montserrat ExtraBold", None, "",
                        instagram=True)
    # o glifo ocupa 1 letra (40 px) + folga de 0,32 (12 px) antes do texto
    assert com.width - sem.width == 40 + int(40 * 0.32)
    # na faixa do glifo ha o traco (branco); o texto comeca depois dela
    folga = int(40 * 0.45); pad = int(40 * 0.62)
    x0 = folga + pad
    brancos = lambda im, a, b: sum(1 for x in range(a, b, 2) for y in range(folga, com.height - folga, 2)  # noqa: E731
                                   if im.getpixel((x, y))[0] > 200 and im.getpixel((x, y))[3] > 200)
    assert brancos(com, x0, x0 + 40) > 30
    # a faixa entre o glifo e o texto e so fundo
    assert brancos(com, x0 + 41, x0 + 40 + 11) == 0
    # e pelo CLI, com --instagram, o PNG sai com o chip
    saida = tmp_path / "m.png"
    r = subprocess.run([sys.executable, str(RAIZ / "motor" / "watermark.py"), "--out", str(saida),
                        "--arroba", "@vox", "--instagram", "--x", "0.5", "--y", "0.5"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]
    assert saida.exists()


def test_compilar_instala_o_pacote_que_o_package_json_pede_e_nao_esta_instalado(tmp_path, monkeypatch):
    """Instalacao antiga + codigo novo: o bundler existe, mas `remotion-captions-themes` nao. Antes o VOX so
    reinstalava se o bundler faltasse e a compilacao quebrava com "Module not found" (28/10/2026)."""
    import json
    import locais
    import remotion
    monkeypatch.setattr(locais, "BASE", tmp_path)
    proj = tmp_path / "Remotion" / "projeto"
    (proj / "node_modules").mkdir(parents=True)
    (proj / "package.json").write_text(json.dumps(
        {"dependencies": {"remotion": "1", "@remotion/captions": "1", "remotion-captions-themes": "1"}}))

    def pacote(nome):
        d = proj / "node_modules" / Path(*nome.split("/"))
        d.mkdir(parents=True, exist_ok=True)
        (d / "package.json").write_text("{}")
    for n in ("remotion", "@remotion/captions", "@remotion/bundler"):
        pacote(n)
    (proj / "node_modules" / "@remotion" / "cli").mkdir(parents=True)
    (proj / "node_modules" / "@remotion" / "cli" / "remotion-cli.js").write_text("")
    assert remotion.dependencias_faltando() == ["remotion-captions-themes"]
    chamadas = []

    def npm(args, t, cancelado, rotulo):
        chamadas.append(args)
        pacote("remotion-captions-themes")                    # o npm install trouxe o que faltava
        return ""
    monkeypatch.setattr(remotion, "_npm", npm)
    assert remotion.garantir_ferramentas_de_compilacao() is True
    assert chamadas == [["install", "--include=dev", "--no-save"]]
    assert remotion.dependencias_faltando() == []
    assert remotion.garantir_ferramentas_de_compilacao() is False   # tudo la: nao reinstala
    assert len(chamadas) == 1


def test_compilar_avisa_claro_se_o_npm_nao_trouxe_o_pacote(tmp_path, monkeypatch):
    import json
    import locais
    import remotion
    monkeypatch.setattr(locais, "BASE", tmp_path)
    proj = tmp_path / "Remotion" / "projeto"
    (proj / "node_modules" / "@remotion" / "bundler").mkdir(parents=True)
    (proj / "node_modules" / "@remotion" / "bundler" / "package.json").write_text("{}")
    (proj / "node_modules" / "@remotion" / "cli").mkdir(parents=True)
    (proj / "node_modules" / "@remotion" / "cli" / "remotion-cli.js").write_text("")
    (proj / "package.json").write_text(json.dumps({"dependencies": {"remotion-captions-themes": "1"}}))
    monkeypatch.setattr(remotion, "_npm", lambda *a, **k: "")     # npm "funcionou" mas nada foi instalado
    with pytest.raises(remotion.ErroRemotion) as e:
        remotion.garantir_ferramentas_de_compilacao()
    assert e.value.codigo == "sem_dependencias" and "remotion-captions-themes" in str(e.value)
