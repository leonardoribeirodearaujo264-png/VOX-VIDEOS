"""Copia leve de edicao (backend/copia_edicao.py + iniciar_proxy).

Causa raiz que estes testes travam (12/10/2026): a importacao convertia o
HEVC do iPhone em qualidade cheia (37 min para 9:30) AO MESMO TEMPO que a
tela pedia o proxy; o segundo pedido de proxy levava 409 "ja existe proxy
em andamento". Agora: uma passada so, pedido repetido reusa a tarefa.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

import pytest

import caminhos
import copia_edicao
import locais
import motor
import tarefas


def _ff(*args):
    r = subprocess.run([caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r


def _tem_x265() -> bool:
    r = subprocess.run([caminhos.ffmpeg_exe(), "-hide_banner", "-encoders"],
                       capture_output=True, text=True)
    return "libx265" in (r.stdout or "")


@pytest.fixture
def base(tmp_path, monkeypatch):
    import app as backend
    proj = tmp_path / "Projetos"
    proj.mkdir()
    monkeypatch.setattr(backend, "PROJETOS", proj)
    monkeypatch.setattr(locais, "CACHE", tmp_path / "Cache")
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")

    def cache(pid):
        p = tmp_path / "Cache" / "projetos" / pid
        p.mkdir(parents=True, exist_ok=True)
        return p
    monkeypatch.setattr(locais, "cache_do_projeto", cache)
    monkeypatch.setattr(backend, "_tira_ao_fundo", lambda pid: None)
    monkeypatch.setattr(copia_edicao, "_DECODIF", {})
    return backend, proj


def _projeto(backend, proj, video: Path, pid="20261012-0000-abcd", **extra):
    d = proj / pid
    (d / "source").mkdir(parents=True)
    dst = d / "source" / video.name
    dst.write_bytes(video.read_bytes())
    p = {"id": pid, "nome": "t", "video": {"arquivo": video.name,
                                          **backend.dados_video(dst), **extra},
         **json.loads(json.dumps(backend.PROJETO_BASE))}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    return pid, d


def _esperar(tid, limite=60):
    fim = time.time() + limite
    while time.time() < fim:
        t = tarefas.ver(tid)
        if t["estado"] != "rodando":
            return t
        time.sleep(0.1)
    raise AssertionError("tarefa nao terminou")


# ------------------------------------------------------------- comando ----
def test_passada_unica_fps_escala_sem_tonemap_crf28():
    info = {"largura": 1080, "altura": 1920, "fps": 59.94, "hdr": True}
    args = copia_edicao.comando(Path("in.mov"), Path("out.parte.mp4"), info, "d3d11va")
    vf = args[args.index("-vf") + 1]
    assert vf.startswith("fps=30,scale=720:-2,")
    # sem tonemap na copia de edicao (0,073x com ele, 0,692x sem)
    assert "tonemap" not in vf and "zscale" not in vf
    assert vf.index("scale=720") < vf.index("setparams")
    assert args[args.index("-crf") + 1] == "28"
    assert args[args.index("-g") + 1] == "30"
    assert args[args.index("-preset") + 1] == "veryfast"
    assert args.index("-hwaccel") < args.index("-i")
    assert "+frag_keyframe+empty_moov+default_base_moof" in args
    # SDR paisagem: sem tonemap, escala pelo lado curto (altura)
    vf2 = copia_edicao.filtro({"largura": 1920, "altura": 1080, "fps": 30, "hdr": False})
    assert vf2 == "scale=-2:720"


# ----------------------------------------------------------- compativel ----
def test_h264_compativel_nao_converte(base, tmp_path):
    backend, proj = base
    v = tmp_path / "comp.mp4"
    _ff("-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=1", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(v))
    assert copia_edicao.compativel(copia_edicao.sondar(v))
    assert not copia_edicao.compativel({"codec": "hevc", "pix_fmt": "yuv420p10le",
                                        "largura": 1080, "altura": 1920, "hdr": True})

    from fastapi.testclient import TestClient
    cli = TestClient(backend.app)
    with v.open("rb") as f:
        r = cli.post("/api/projetos", files={"file": ("comp.mp4", f, "video/mp4")})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["video"]["copia_edicao"] == "original"
    assert p["etapas"]["proxy"] is True
    assert "tarefa" not in p
    m = cli.get("/api/projetos/%s/midia/proxy" % p["id"])
    assert m.status_code == 200 and m.content == v.read_bytes()


# --------------------------------------------------------- hardware ----
def test_decodificacao_cai_para_cpu_e_fica_guardada(base, monkeypatch, tmp_path):
    chamadas = []

    def falso(args, **kw):
        chamadas.append(args[args.index("-hwaccel") + 1])
        if args[args.index("-hwaccel") + 1] == "d3d11va":       # rc 0 mas falhou
            return subprocess.CompletedProcess(args, 0, "", "Failed setup for format d3d11")
        return subprocess.CompletedProcess(args, 1, "", "Error")
    monkeypatch.setattr(copia_edicao.subprocess, "run", falso)
    assert copia_edicao.decodificador(tmp_path / "x.mov", "hevc", 10) is None
    assert chamadas == ["d3d11va", "dxva2", "qsv"]
    salvo = json.loads((tmp_path / "Config" / "decodificacao.json").read_text())
    assert salvo == {"hevc-10bit": "cpu"}
    # segunda vez (mesmo processo ou outro): nao testa de novo
    monkeypatch.setattr(copia_edicao, "_DECODIF", {})
    assert copia_edicao.decodificador(tmp_path / "x.mov", "hevc", 10) is None
    assert len(chamadas) == 3

    def bom(args, **kw):
        return subprocess.CompletedProcess(args, 0, "", "")
    monkeypatch.setattr(copia_edicao.subprocess, "run", bom)
    assert copia_edicao.decodificador(tmp_path / "x.mov", "h264", 8) == "d3d11va"


# ---------------------------------------------- reuso, cancelar, orfas ----
def _ff_lento(estado):
    def falso(args, duracao, aofracao=None, cancelado=None, timeout=0):
        saida = Path(args[-1])
        estado["parte_antiga_existia"] = saida.exists() and saida.read_bytes() == b"velho"
        saida.write_bytes(b"pedaco")
        estado["rodando"].set()
        while not estado["solta"].is_set():
            if cancelado and cancelado():
                raise motor.Cancelado("cancelado durante o ffmpeg")
            aofracao(0.5)
            time.sleep(0.05)
        return subprocess.CompletedProcess(args, 0, "", "")
    return falso


def test_segundo_pedido_reusa_e_cancelar_libera(base, monkeypatch, tmp_path):
    backend, proj = base
    v = tmp_path / "a.mp4"
    _ff("-f", "lavfi", "-i", "testsrc2=s=320x240:r=60:d=1", "-c:v", "libx264", str(v))
    pid, d = _projeto(backend, proj, v)
    pasta = backend.derivados(d) / "proxy"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "preview.parte.mp4").write_bytes(b"velho")      # sobra de app fechado

    estado = {"rodando": threading.Event(), "solta": threading.Event()}
    monkeypatch.setattr(motor, "ff_ao_vivo", _ff_lento(estado))
    monkeypatch.setattr(copia_edicao, "decodificador", lambda *a: None)

    t1 = backend.iniciar_proxy(pid)
    assert estado["rodando"].wait(20)
    assert estado["parte_antiga_existia"] is False          # orfa descartada antes
    t2 = backend.iniciar_proxy(pid)                         # antes: 409
    assert t2["id"] == t1["id"]
    time.sleep(0.2)
    viva = tarefas.ver(t1["id"])
    assert viva["pronto_ate"] == pytest.approx(0.5, abs=0.1)
    # a tela ja toca o pedaco que cresce
    r = backend.midia(pid, "proxy")
    assert Path(r.path).name == "preview.parte.mp4"
    assert "x-pronto-ate" in {k.lower() for k in r.headers}

    backend.cancelar_proxy(pid)
    fim = _esperar(t1["id"])
    assert fim["estado"] != "rodando"
    assert not (pasta / "preview.parte.mp4").exists()
    assert tarefas.rodando_do_tipo(pid, "proxy") is None
    # liberado: um novo pedido cria tarefa nova
    estado["solta"].set()
    t3 = backend.iniciar_proxy(pid)
    assert t3["id"] != t1["id"]
    _esperar(t3["id"])


def test_orfa_no_inicio_do_app_e_descartada(tmp_path):
    pasta = tmp_path / "projetos" / "x" / "proxy"
    pasta.mkdir(parents=True)
    (pasta / "preview.parte.mp4").write_bytes(b"x")
    (pasta / "preview.mp4").write_bytes(b"pronto")
    assert copia_edicao.descartar_orfas([pasta]) == 1
    assert not (pasta / "preview.parte.mp4").exists()
    assert (pasta / "preview.mp4").exists()


# --------------------------------------------- ponta a ponta (audio antes) --
def test_audio_primeiro_e_copia_real(base, monkeypatch, tmp_path):
    backend, proj = base
    v = tmp_path / "iphone.mov"
    cod = (["-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-x265-params", "log-level=error"]
           if _tem_x265() else ["-c:v", "libx264", "-pix_fmt", "yuv422p"])
    _ff("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=60:d=1",
        "-f", "lavfi", "-i", "sine=f=440:d=1", *cod, "-c:a", "aac",
        "-color_primaries", "bt2020", "-color_trc", "arib-std-b67",
        "-colorspace", "bt2020nc", "-shortest", str(v))
    pid, d = _projeto(backend, proj, v)
    ordem = []
    ext_real, ff_real = copia_edicao.extrair_audio, motor.ff_ao_vivo
    monkeypatch.setattr(copia_edicao, "extrair_audio",
                        lambda *a: (ordem.append("audio"), ext_real(*a))[1])
    monkeypatch.setattr(motor, "ff_ao_vivo",
                        lambda *a, **k: (ordem.append("video"), ff_real(*a, **k))[1])
    monkeypatch.setattr(copia_edicao, "decodificador", lambda *a: None)

    t = _esperar(backend.iniciar_proxy(pid)["id"], limite=120)
    assert t["estado"] == "ok", t.get("erro")
    assert ordem == ["audio", "video"]
    pasta = backend.derivados(d) / "proxy"
    assert (pasta / "audio.m4a").exists()
    assert (pasta / "preview.mp4").exists() and not (pasta / "preview.parte.mp4").exists()
    info = copia_edicao.sondar(pasta / "preview.mp4")
    assert (info["largura"], info["altura"], info["fps"]) == (720, 1280, 30)
    assert info["codec"] == "h264" and not info["hdr"]
    assert t["pronto_ate"] == pytest.approx(info["duracao"], abs=0.2)
    # a transcricao passa a ler o audio extraido
    assert backend.fonte_da_fala(d / "source" / v.name) == pasta / "audio.m4a"
