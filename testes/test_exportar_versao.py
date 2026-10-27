"""Exportacao (A), 12/10/2026: exportar a VERSAO escolhida, MP4 que abre em
qualquer player, legenda sem buraco, kit respeitando a versao a mao e
"sair do modo a mao".

    python -m pytest testes/test_exportar_versao.py -q
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

import caminhos  # noqa: E402
import motor  # noqa: E402
from agente import trabalho, versao_mao  # noqa: E402

from test_versao_mao import _base, _cliente  # noqa: E402


def _lavfi(destino: Path, ar: int = 48000, pix: str = "yuv420p") -> Path:
    """MP4 minusculo de teste (0,5 s, 64x64) feito so com fontes lavfi."""
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc=s=64x64:r=10:d=0.5",
                        "-f", "lavfi", "-i", "sine=f=440:r=%d:d=0.5" % ar,
                        "-c:v", "libx264", "-pix_fmt", pix, "-c:a", "aac", "-ac", "2", "-ar", str(ar),
                        "-shortest", str(destino)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return destino


# ------------------------------------------------------------ ffprobe -----
def test_validacao_do_mp4(tmp_path):
    bom = _lavfi(tmp_path / "bom.mp4")
    assert motor.problemas_mp4(bom) == []
    motor.exigir_mp4_compativel(bom)
    a44 = _lavfi(tmp_path / "a44.mp4", ar=44100)
    assert motor.problemas_mp4(a44) == ["áudio a 44100 Hz"]
    with pytest.raises(RuntimeError, match="O MP4 saiu com áudio a 44100 Hz, esperado H.264 yuv420p e AAC 48 kHz"):
        motor.exigir_mp4_compativel(a44)
    c444 = _lavfi(tmp_path / "c444.mp4", pix="yuv444p")
    assert any("yuv444p" in x for x in motor.problemas_mp4(c444))


def test_encoder_sempre_h264_yuv420p_high():
    for enc in ("libx264", "h264_nvenc", "h264_qsv", "h264_amf"):
        a = motor.params_encoder("alta", enc)
        assert a[a.index("-pix_fmt") + 1] == "yuv420p" and a[a.index("-profile:v") + 1] == "high"
    # encoder HEVC nunca sai: volta para o libx264
    assert motor.params_encoder("alta", "hevc_nvenc")[1] == "libx264"
    assert motor.AUDIO_SAIDA == ["-ar", "48000", "-ac", "2"]


# ------------------------------------------------------ exportar-versao ----
def _esperar(tid: str) -> dict:
    import tarefas
    fim = time.time() + 60
    while time.time() < fim:
        t = tarefas.ver(tid)
        if t["estado"] != "rodando":
            return t
        time.sleep(0.05)
    raise AssertionError("tarefa nao terminou")


def _pronto(tmp_path, monkeypatch):
    import app as backend
    d, p, trab, ed = _base(tmp_path)
    c = _cliente(tmp_path, monkeypatch)
    monkeypatch.setattr(backend.lic, "ativa", lambda: True)
    return backend, c, d, trab


def test_exportar_versao_copia_a_versao_compativel(tmp_path, monkeypatch):
    backend, c, d, trab = _pronto(tmp_path, monkeypatch)
    _lavfi(trab / "versoes" / "v3" / "final.mp4")
    monkeypatch.setattr(backend, "_kit_montar", lambda: (_ for _ in ()).throw(AssertionError("nao renderiza")))
    r = c.post("/api/projetos/p1/agente/exportar-versao", json={"versao": "v3"})
    assert r.status_code == 200, r.text
    print("EXPORTAR-VERSAO", json.dumps(r.json(), ensure_ascii=False)[:300])
    t = _esperar(r.json()["id"])
    assert t["estado"] == "ok", t
    res = t["resultado"]
    print("RESULTADO", json.dumps(res, ensure_ascii=False))
    assert res["arquivo"] == "final.mp4" and res["versao"] == "v3"
    for k in ("duracao", "largura", "altura", "fps", "codec", "tem_audio"):
        assert k in res
    saida = d / "renders" / "final.mp4"
    assert saida.read_bytes() == (trab / "versoes" / "v3" / "final.mp4").read_bytes()
    assert c.post("/api/projetos/p1/agente/exportar-versao", json={"versao": "../x"}).status_code == 400
    assert c.post("/api/projetos/p1/agente/exportar-versao", json={"versao": "v9"}).status_code == 404


def test_exportar_versao_fora_do_padrao_renderiza_de_novo_pelo_kit(tmp_path, monkeypatch):
    backend, c, d, trab = _pronto(tmp_path, monkeypatch)
    _lavfi(trab / "versoes" / "v3" / "final.mp4", ar=44100)      # o 0xc00d5212 do Windows
    chamadas = []

    class Kit:
        ErroMontar = RuntimeError

        @staticmethod
        def montar(trab_, arquivo, destino=None, **k):
            chamadas.append((Path(arquivo).parent.name, destino))
            _lavfi(Path(destino) / "final.mp4")

    monkeypatch.setattr(backend, "_kit_montar", lambda: Kit)
    r = c.post("/api/projetos/p1/agente/exportar-versao", json={"versao": "v3"})
    t = _esperar(r.json()["id"])
    assert t["estado"] == "ok", t
    assert chamadas and chamadas[0][0] == "v3" and chamadas[0][1] is not None
    assert motor.problemas_mp4(d / "renders" / "final.mp4") == []
    # versao da IA nao vira vN nova
    assert sorted(x.name for x in (trab / "versoes").iterdir()) == ["v3"]

    # se o kit tambem entregar fora do padrao, a tarefa falha com a frase clara
    class KitRuim(Kit):
        @staticmethod
        def montar(trab_, arquivo, destino=None, **k):
            _lavfi(Path(destino) / "final.mp4", ar=44100)

    monkeypatch.setattr(backend, "_kit_montar", lambda: KitRuim)
    t = _esperar(c.post("/api/projetos/p1/agente/exportar-versao", json={"versao": "v3"}).json()["id"])
    assert t["estado"] == "erro" and "esperado H.264 yuv420p e AAC 48 kHz" in t["erro"], t


def test_exportar_versao_com_opcoes_iguais_copia(tmp_path, monkeypatch):
    """Exportacao (C): FPS original (ou o mesmo da versao) e qualidade alta
    mantem a copia rapida, sem render."""
    backend, c, d, trab = _pronto(tmp_path, monkeypatch)
    _lavfi(trab / "versoes" / "v3" / "final.mp4")                 # 10 fps
    monkeypatch.setattr(backend, "_kit_montar", lambda: (_ for _ in ()).throw(AssertionError("nao renderiza")))
    for opc in ({"fps": None, "qualidade": "alta", "hardware": "auto"},
                {"fps": 10, "qualidade": None, "hardware": "auto"}):
        r = c.post("/api/projetos/p1/agente/exportar-versao", json={"versao": "v3", **opc})
        assert r.status_code == 200, r.text
        t = _esperar(r.json()["id"])
        assert t["estado"] == "ok", t
        res = t["resultado"]
        assert res["versao"] == "v3" and res["copiou"] is True and res["qualidade"] == "alta"
        assert "fps" in res and res["fps_pedido"] is None
    assert (d / "renders" / "final.mp4").read_bytes() == (trab / "versoes" / "v3" / "final.mp4").read_bytes()
    assert c.post("/api/projetos/p1/agente/exportar-versao",
                  json={"versao": "v3", "qualidade": "ultra"}).status_code == 400


def test_exportar_versao_com_fps_e_qualidade_renderiza_da_fonte(tmp_path, monkeypatch):
    """FPS 24 / qualidade maxima: renderiza da FONTE pelo kit (nunca recodifica
    o final.mp4 da versao) passando o FPS e o CRF 18 do motor."""
    backend, c, d, trab = _pronto(tmp_path, monkeypatch)
    _lavfi(trab / "versoes" / "v3" / "final.mp4")
    monkeypatch.setattr(backend.motor, "capacidades", lambda: {"escolhido": "libx264", "hardware": []})
    pego = {}

    class Kit:
        ErroMontar = RuntimeError

        @staticmethod
        def montar(trab_, arquivo, destino=None, codificacao=None, **k):
            pego.update(arquivo=Path(arquivo), destino=destino, codificacao=codificacao)
            _lavfi(Path(destino) / "final.mp4")

    monkeypatch.setattr(backend, "_kit_montar", lambda: Kit)
    r = c.post("/api/projetos/p1/agente/exportar-versao",
               json={"versao": "v3", "fps": 24, "qualidade": "maxima", "hardware": "auto"})
    t = _esperar(r.json()["id"])
    assert t["estado"] == "ok", t
    cod = pego["codificacao"]
    assert pego["arquivo"].parent.name == "v3" and pego["destino"] is not None
    assert cod["fps"] == 24
    v = cod["video"]
    assert v[v.index("-crf") + 1] == "18" and v[v.index("-c:v") + 1] == "libx264"
    assert v[v.index("-pix_fmt") + 1] == "yuv420p"
    res = t["resultado"]
    assert res["versao"] == "v3" and res["fps_pedido"] == 24 and res["qualidade"] == "maxima"
    assert res["copiou"] is False
    assert motor.problemas_mp4(d / "renders" / "final.mp4") == []


def test_kit_codificacao_numa_passada(tmp_path, monkeypatch):
    """O kit com `codificacao`: legenda + fps no mesmo filtro e os args do
    encoder escolhido (sem o intermediario CRF 16)."""
    import montar
    vistos = {}

    class R:
        returncode = 0
        stderr = ""

    def falso_run(args, **k):
        vistos["args"] = args
        Path(args[-1]).write_bytes(b"x")
        return R()

    monkeypatch.setattr(montar, "_rodar_ffmpeg",
                        lambda args, cwd, dur, avisar, rotulo, timeout=7200: (falso_run(args).returncode, ""))
    monkeypatch.setattr(motor, "filtro_audio", lambda *a, **k: "[0:a]anull[a]")
    import grafo
    monkeypatch.setattr(grafo, "montar", lambda *a, **k: ([], "[0:v]null[v]", None))
    q = {"video": {"tem_audio": True}}
    cod = {"fps": 24, "video": motor.params_encoder("maxima", "libx264")}
    montar._render_imagem(q, tmp_path / "f.mov", None, None, 1080, 1920, None, None, None, {}, {},
                          30.0, False, tmp_path / "final.mp4", tmp_path, lambda *a, **k: None,
                          ass=tmp_path / "l.ass", codificacao=cod)
    a = vistos["args"]
    filtros = a[a.index("-filter_complex") + 1]
    assert filtros.endswith(",fps=24[vo]") and "ass=" in filtros
    assert a[a.index("-map") + 1] == "[vo]"
    assert a[a.index("-crf") + 1] == "18" and "16" not in a[a.index("-crf") + 1]


def test_etapas_da_exportacao_com_acento():
    import app as backend
    assert "Conferindo as configurações" in backend.ETAPAS_EXPORTAR
    assert not any("configuracoes" in e for e in backend.ETAPAS_EXPORTAR)


# ---------------------------------------------------------- legenda --------
def test_legenda_nao_some_na_pausa_curta(tmp_path, monkeypatch):
    """v8 a mao: "saidinha," 7,22-8,00 e "ou" em 8,24 -> aos 8,0 s a tela ficava
    sem legenda. A palavra fica ate a proxima comecar (pausa ate 1 s)."""
    pal = [{"text": "saidinha,", "start": 7.22, "end": 8.0},
           {"text": "ou", "start": 8.24, "end": 8.26},
           {"text": "fim", "start": 12.0, "end": 12.5}]
    f = motor.fechar_buracos(pal)
    assert f[0]["end"] == 8.24 and f[1]["end"] == 8.26     # 8,26 -> 12,0 e pausa longa: fica
    tr = tmp_path / "transcript.json"
    tr.write_text(json.dumps({"words": pal}), encoding="utf-8")
    vistos = {}

    def falsa(nome, *args, **k):
        vistos["palavras"] = json.loads(Path(args[0]).read_text(encoding="utf-8"))["words"]
        Path(args[args.index("--out") + 1]).write_text("[Script Info]", encoding="utf-8")
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(motor, "ferramenta", falsa)
    p = {"legenda": {"estilo": "08-juridico-premium", "ajustes": {"y_pct": 72}}, "video": {"duracao": 35.36}}
    # sem cortes e com cortes: os dois caminhos passam pelas palavras sem buraco
    for blocos in (None, [[0.0, 35.36]]):
        assert motor.ass_do_projeto(p, tr, tmp_path / "legenda.ass", blocos=blocos)
        w = {x["text"]: x for x in vistos["palavras"]}
        assert w["saidinha,"]["start"] <= 8.0 < w["saidinha,"]["end"]


def test_modo_mao_mantem_a_legenda_ligada(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    ed["audio"] = {**ed["audio"], "desvinculado": True,
                   "trechos": [{"id": "a0", "t0": 0.0, "t1": 6.0, "em": 0.0},
                               {"id": "a1", "t0": 7.0, "t1": 35.3, "em": 7.0}]}
    patch = versao_mao.edicao_para_editor(trab, d, ed, p)
    assert patch["legenda"]["ativa"] is True and patch["legenda"]["estilo"] == "08-juridico-premium"
    assert not ((patch.get("trilhas") or {}).get("CC") or {}).get("oculta")


# ------------------------------------------------- kit honra a versao a mao
def test_kit_marca_em_posicao_livre():
    import montar
    a = montar.args_marca({"arroba": "@teste.vox", "pos": "sup-esq", "x": 0.78, "y": 0.12},
                          Path("m.png"), 1080, 1920)
    assert a[a.index("--x") + 1] == "0.78" and a[a.index("--y") + 1] == "0.12"
    assert "--x" not in montar.args_marca({"arroba": "@a", "pos": "sup-esq"}, Path("m.png"), 1080, 1920)


def test_kit_audio_desvinculado_usa_os_trechos(tmp_path, monkeypatch):
    import montar
    trab = tmp_path / "trab"
    (trab / "entrada").mkdir(parents=True)
    (trab / "entrada" / "video.mov").write_bytes(b"x")
    (trab / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/video.mov", "duracao": 35.36, "fps": 30, "tem_audio": True}), encoding="utf-8")
    trechos = [{"id": "a0", "t0": 0.0, "t1": 6.0, "em": 0.0, "volume": 1, "fade_in": 0, "fade_out": 0},
               {"id": "a0b", "t0": 7.0, "t1": 35.36, "em": 7.0, "volume": 1, "fade_in": 0, "fade_out": 0}]
    ed = {"manter": [[0.0, 35.36]], "audio": {"normalizar": True, "desvinculado": True, "trechos": trechos},
          "marca": {"arroba": "@teste.vox", "pos": "sup-esq", "x": 0.78, "y": 0.12}}
    arq = trab / "edicao.json"
    arq.write_text(json.dumps(ed), encoding="utf-8")
    pego = {}

    def falso_render(trab_, ed_, pj, q, *resto, **k):
        pego["q"] = q
        return {}

    monkeypatch.setattr(montar, "_render", falso_render)
    montar.montar(trab, arq, destino=tmp_path / "saida")
    q = pego["q"]
    assert q["trilhas"]["A1"]["desvinculada"] is True and q["audio_trechos"] == trechos
    af = motor.filtro_audio(q, [[0.0, 35.36]], 30.0)
    sem = motor.filtro_audio({**q, "trilhas": {}}, [[0.0, 35.36]], 30.0)
    assert af != sem


# ------------------------------------------------------- sair-modo-mao -----
def test_sair_modo_mao_salva_o_pendente_e_restaura(tmp_path, monkeypatch):
    d, p, trab, ed = _base(tmp_path)
    c = _cliente(tmp_path, monkeypatch)
    assert c.post("/api/projetos/p1/agente/modo-mao", json={"versao": "v3"}).status_code == 200
    proj = json.loads((d / "project.json").read_text(encoding="utf-8"))
    proj["marca"]["x"] = 0.8                     # a pessoa moveu o @ e nao salvou
    (d / "project.json").write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
    r = c.post("/api/projetos/p1/agente/sair-modo-mao")
    assert r.status_code == 200, r.text
    j = r.json()
    print("SAIR-MODO-MAO", json.dumps({"salvou": j["salvou"], "versoes": [v["versao"] for v in j["versoes"]],
                                        "modo_mao": j["projeto"].get("modo_mao")}, ensure_ascii=False))
    assert j["salvou"] == "v4" and "modo_mao" not in j["projeto"]
    assert json.loads((trab / "versoes" / "v4" / "edicao.json").read_text(encoding="utf-8"))["marca"]["x"] == 0.8
    assert not j["projeto"].get("cortes")         # o editor de antes (sem cortes) voltou
    assert not (d / "agente" / "editor_antes_modo_mao.json").exists()
    assert list((d / "agente").glob("editor_antes_modo_mao.*.json"))   # renomeado, nao apagado

    # sem mudancas: nao cria versao
    assert c.post("/api/projetos/p1/agente/modo-mao", json={"versao": "v3"}).status_code == 200
    r2 = c.post("/api/projetos/p1/agente/sair-modo-mao").json()
    assert r2["salvou"] is None and "modo_mao" not in r2["projeto"]
