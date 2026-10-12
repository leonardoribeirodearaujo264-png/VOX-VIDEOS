"""Rodada exportar (A), 12/10/2026: projeto antigo "(à mão)" sem legenda
duplicada, nomes de qualidade, aviso de processador em português simples,
estimativa de tempo e cópia H.264 do vídeo HEVC do iPhone.

    python -m pytest testes/test_rodada_exportar.py -q
"""

from __future__ import annotations

import io
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import motor  # noqa: E402

from test_versao_mao import _base, _cliente  # noqa: E402


def _velho(tmp_path, monkeypatch):
    d, p, trab, ed = _base(tmp_path)
    velho = tmp_path / "Projetos" / "p2"
    (velho / "source").mkdir(parents=True)
    (velho / "project.json").write_text(json.dumps(
        {**p, "id": "p2", "nome": "teste · v3 (à mão)",
         "legenda": {"estilo": "08-juridico-premium", "ativa": True},
         "origem_agente": {"projeto": "p1", "versao": "v3"}}), encoding="utf-8")
    return velho, _cliente(tmp_path, monkeypatch)


# ------------------------------------------------ projeto antigo à mão ----
def test_projeto_antigo_oculta_cc_uma_vez_e_avisa(tmp_path, monkeypatch):
    velho, c = _velho(tmp_path, monkeypatch)
    r = c.get("/api/projetos/p2")
    assert r.status_code == 200, r.text
    q = r.json()
    assert q["trilhas"]["CC"]["oculta"] is True and q["legenda_no_video"] is True
    assert q["projeto_antigo_mao"] == {
        "projeto": "p1", "versao": "v3",
        "texto": "Projeto antigo: a legenda já está no vídeo. Para editar tudo, abra a versão no projeto original."}
    disco = json.loads((velho / "project.json").read_text(encoding="utf-8"))
    assert disco["trilhas"]["CC"]["oculta"] is True and disco["legenda_no_video"] is True
    assert disco["legenda"]["estilo"] == "08-juridico-premium"     # nada mais mudou

    # a pessoa religa a CC: a segunda abertura respeita a escolha
    disco["trilhas"]["CC"]["oculta"] = False
    (velho / "project.json").write_text(json.dumps(disco), encoding="utf-8")
    q2 = c.get("/api/projetos/p2").json()
    assert q2["trilhas"]["CC"]["oculta"] is False
    assert q2["projeto_antigo_mao"]["versao"] == "v3"


def test_projeto_normal_nao_ganha_marca(tmp_path, monkeypatch):
    _velho(tmp_path, monkeypatch)
    c = _cliente(tmp_path, monkeypatch)
    q = c.get("/api/projetos/p1").json()
    assert "projeto_antigo_mao" not in q and "legenda_no_video" not in q


def test_exportacao_sem_legenda_quando_cc_oculta():
    import app as backend
    q = backend.com_padroes({"id": "x", "legenda": {"estilo": "08", "ativa": True},
                             "trilhas": {"CC": {"oculta": True}}})
    backend.aplicar_trilhas_na_exportacao(q)
    assert q["legenda"]["ativa"] is False      # sem ASS, sem filtro de legenda
    q = backend.com_padroes({"id": "x", "legenda": {"estilo": "08", "ativa": True}})
    backend.aplicar_trilhas_na_exportacao(q)
    assert q["legenda"]["ativa"] is True


# ---------------------------------------------------------- qualidade -----
def test_mapa_de_qualidade():
    def crf(q, enc="libx264"):
        a = motor.params_encoder(q, enc)
        return a[a.index("-crf" if enc == "libx264" else "-cq") + 1]
    assert [crf(q) for q in ("maxima", "alta", "media", "rapida")] == ["18", "20", "21", "24"]
    assert crf("qualquer") == "20" and crf("alta", "h264_nvenc") == "20"
    import app as backend
    assert backend.PROJETO_BASE["render"]["qualidade"] == "alta"


# ------------------------------------------------------- capacidades -----
def test_aviso_de_processador_em_portugues(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "_CAPS", None)
    monkeypatch.setattr(motor, "ff", lambda *a, **k: type("R", (), {"returncode": 1, "stderr": "Error"})())
    caps = motor.capacidades()
    assert caps["aviso"] == "Este computador vai usar o processador para gerar o vídeo. Pode levar alguns minutos."
    assert "NVENC" not in caps["aviso"] and caps["tempo_por_segundo"] == 6.0
    c = _cliente(tmp_path, monkeypatch)
    r = c.get("/api/capacidades").json()
    assert r["tempo_por_segundo"] == 6.0 and r["aviso"] == caps["aviso"]
    assert c.get("/api/capacidades?encoder=h264_qsv").json()["tempo_por_segundo"] == 2.0


# ------------------------------------------------------------- HEVC -------
def test_hevc_do_iphone_vira_copia_h264(tmp_path, monkeypatch):
    import app as backend
    import tarefas
    (tmp_path / "Projetos").mkdir()
    c = _cliente(tmp_path, monkeypatch)
    info = {"duracao": 1.0, "largura": 64, "altura": 64, "fps": 10, "rotacao": 0, "codec": "hevc",
            "tem_audio": True, "audio_inicio": 0, "hdr": False, "tamanho_mb": 0.1}
    monkeypatch.setattr(backend, "dados_video", lambda path: {**info, "codec": "h264"}
                        if path.name.endswith("-h264.mp4") else dict(info))
    chamadas = []

    def ff_falso(args, duracao, aofracao=None, cancelado=None, timeout=None):
        chamadas.append(args)
        Path(args[-1]).write_bytes(b"h264")
        return type("R", (), {"returncode": 0, "stderr": ""})()
    monkeypatch.setattr(backend.motor, "ff_ao_vivo", ff_falso)

    r = c.post("/api/projetos", files={"file": ("IMG_0001.MOV", io.BytesIO(b"hevc" * 10), "video/quicktime")})
    assert r.status_code == 200, r.text
    q = r.json()
    assert q["aviso_iphone"] == "Vídeo do iPhone detectado: preparando uma cópia que funciona em qualquer player."
    assert q["tarefa"]["tipo"] == "converter"
    fim = time.time() + 20
    while tarefas.ver(q["tarefa"]["id"])["estado"] == "rodando" and time.time() < fim:
        time.sleep(0.05)
    assert tarefas.ver(q["tarefa"]["id"])["estado"] == "ok", tarefas.ver(q["tarefa"]["id"])
    a = chamadas[0]
    for par in (["-c:v", "libx264"], ["-crf", "16"], ["-preset", "veryfast"], ["-pix_fmt", "yuv420p"],
                ["-c:a", "aac"], ["-ar", "48000"], ["-movflags", "+faststart"]):
        assert a[a.index(par[0]) + 1] == par[1]
    src = tmp_path / "Projetos" / q["id"] / "source"
    assert (src / "IMG_0001.MOV").read_bytes() == b"hevc" * 10          # original intacto
    p = json.loads((tmp_path / "Projetos" / q["id"] / "project.json").read_text(encoding="utf-8"))
    assert p["video"]["arquivo"] == "IMG_0001-h264.mp4"
    assert p["video"]["original"] == "IMG_0001.MOV" and p["video"]["convertido_de"] == "hevc"


def test_h264_nao_converte(tmp_path, monkeypatch):
    import app as backend
    (tmp_path / "Projetos").mkdir()
    c = _cliente(tmp_path, monkeypatch)
    monkeypatch.setattr(backend, "dados_video", lambda path: {
        "duracao": 1.0, "largura": 64, "altura": 64, "fps": 10, "rotacao": 0, "codec": "h264",
        "tem_audio": True, "audio_inicio": 0, "hdr": False, "tamanho_mb": 0.1})
    q = c.post("/api/projetos", files={"file": ("a.mp4", io.BytesIO(b"x"), "video/mp4")}).json()
    assert "aviso_iphone" not in q and "tarefa" not in q
