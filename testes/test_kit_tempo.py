"""Tempo da edicao automatica (medido em 12/10/2026: 35 s de video, 1015 s).

  * `vox motion-lote` renderiza varios motions LADO A LADO (antes: um depois
    do outro, 52 + 86 + 101 s), valida tudo antes do primeiro render e um
    motion que falha nao derruba os outros;
  * `vox montar --previa` queima a legenda NO MESMO passo do render (antes:
    um segundo passo de 26-31 s so para a legenda).

Nada aqui renderiza: o Remotion e o ffmpeg sao trocados por falsos.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

import montar  # noqa: E402
import motion_lib  # noqa: E402
import remotion  # noqa: E402
import vox  # noqa: E402


@pytest.fixture
def trab(tmp_path, monkeypatch):
    t = tmp_path / "trabalho"
    (t / "entrada").mkdir(parents=True)
    (t / "scripts").mkdir()
    (t / "entrada" / "video.mov").write_bytes(b"x" * 100)
    (t / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/video.mov", "duracao": 10.0, "fps": 30, "formato": "9:16", "largura": 1080,
         "altura": 1920, "tem_audio": True}), encoding="utf-8")
    monkeypatch.setattr(vox, "TRABALHO", t.resolve())
    monkeypatch.setitem(sys.modules, "cofre", types.SimpleNamespace(chave_remotion=lambda: None))

    def validar(tipo, args, p):
        if tipo not in ("titulo", "card_noticia", "juridico"):
            raise ValueError("tipo de motion '%s' nao existe" % tipo)
        return {**args, "tipo_ok": tipo}
    monkeypatch.setattr(motion_lib, "validar", validar)
    return t.resolve()


class RemotionFalso:
    """Faz o papel de remotion.renderizar: demora `espera` s e conta quantos rodam juntos."""

    def __init__(self, espera=0.4, falhar=()):
        self.espera, self.falhar = espera, set(falhar)
        self.agora = self.pico = 0
        self.chamadas = []
        self.trava = threading.Lock()

    def __call__(self, tipo, props, destino, licenca=None, **k):
        with self.trava:
            self.agora += 1
            self.pico = max(self.pico, self.agora)
            self.chamadas.append(tipo)
        try:
            time.sleep(self.espera)
            if tipo in self.falhar:
                raise remotion.ErroRemotion("falhou de proposito")
            Path(destino).parent.mkdir(parents=True, exist_ok=True)
            Path(destino).write_bytes(b"webm")
            return {"arquivo": Path(destino).name, "segundos": self.espera, "cache": False}
        finally:
            with self.trava:
                self.agora -= 1


def _lote(trab, itens):
    (trab / "scripts" / "lote.json").write_text(json.dumps(itens), encoding="utf-8")
    return "scripts/lote.json"


ITENS = [{"tipo": "juridico", "props": {"item": "a"}, "saida": "assets/calendario.webm"},
         {"tipo": "titulo", "props": "scripts/titulo.json", "saida": "assets/titulo.webm"},
         {"tipo": "card_noticia", "props": {"titulo": "c"}, "saida": "assets/card.webm"}]


def test_motion_lote_renderiza_em_paralelo(trab, monkeypatch, capsys):
    (trab / "scripts" / "titulo.json").write_text(json.dumps({"texto": "T"}), encoding="utf-8")
    falso = RemotionFalso(espera=0.4)
    monkeypatch.setattr(remotion, "renderizar", falso)
    t0 = time.time()
    assert vox.main(["motion-lote", _lote(trab, ITENS)]) == 0
    gasto = time.time() - t0
    assert falso.pico == 3                       # os tres ao mesmo tempo
    assert gasto < 0.4 * 3 * 0.75                # bem menos que a soma (1,2 s)
    out = json.loads(capsys.readouterr().out)
    assert [m["tipo"] for m in out["motions"]] == ["juridico", "titulo", "card_noticia"]   # ordem do lote
    assert all(m["ok"] for m in out["motions"])
    for it in ITENS:
        assert (trab / it["saida"]).exists()
        meta = json.loads((trab / it["saida"]).with_suffix(".props.json").read_text(encoding="utf-8"))
        assert meta["tipo"] == it["tipo"]
    assert json.loads((trab / "assets" / "titulo.props.json").read_text(encoding="utf-8"))["props"]["texto"] == "T"
    # eventos de varias threads: toda linha e JSON inteiro; 3 "renderizando" + 3 "pronto"
    linhas = [json.loads(l) for l in (trab / "eventos.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(l["tipo"] for l in linhas) == ["motion"] * 3 + ["passo"] * 3


def test_motion_lote_respeita_paralelos(trab, monkeypatch, capsys):
    (trab / "scripts" / "titulo.json").write_text(json.dumps({"texto": "T"}), encoding="utf-8")
    falso = RemotionFalso(espera=0.05)
    monkeypatch.setattr(remotion, "renderizar", falso)
    assert vox.main(["motion-lote", _lote(trab, ITENS), "--paralelos", "1"]) == 0
    assert falso.pico == 1
    assert json.loads(capsys.readouterr().out)["paralelos"] == 1


def test_motion_lote_valida_tudo_antes_de_renderizar(trab, monkeypatch, capsys):
    falso = RemotionFalso(espera=0.01)
    monkeypatch.setattr(remotion, "renderizar", falso)
    ruim = [ITENS[0], {"tipo": "nao_existe", "props": {}, "saida": "assets/x.webm"}]
    assert vox.main(["motion-lote", _lote(trab, ruim)]) == 2
    assert falso.chamadas == []                  # nada renderizado: o erro aparece em segundos
    assert "item 2" in capsys.readouterr().err
    repetida = [ITENS[0], {**ITENS[2], "saida": ITENS[0]["saida"]}]
    assert vox.main(["motion-lote", _lote(trab, repetida)]) == 2
    assert "se repete" in capsys.readouterr().err
    assert vox.main(["motion-lote", _lote(trab, [{"tipo": "titulo", "saida": "a.webm"}])]) == 2
    assert falso.chamadas == []


def test_motion_lote_um_falha_os_outros_ficam(trab, monkeypatch, capsys):
    (trab / "scripts" / "titulo.json").write_text(json.dumps({"texto": "T"}), encoding="utf-8")
    falso = RemotionFalso(espera=0.05, falhar={"titulo"})
    monkeypatch.setattr(remotion, "renderizar", falso)
    assert vox.main(["motion-lote", _lote(trab, ITENS)]) == 2
    cap = capsys.readouterr()
    out = json.loads(cap.out)
    assert [m["ok"] for m in out["motions"]] == [True, False, True]
    assert "1 de 3 motions falharam" in cap.err and "titulo" in cap.err
    assert (trab / "assets" / "calendario.webm").exists() and (trab / "assets" / "card.webm").exists()


def test_motion_sozinho_continua_igual(trab, monkeypatch, capsys):
    falso = RemotionFalso(espera=0.01)
    monkeypatch.setattr(remotion, "renderizar", falso)
    assert vox.main(["motion", "titulo", "--props", '{"texto": "Oi"}', "-o", "assets/t.webm"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["arquivo"] == "assets/t.webm" and out["props"] == "assets/t.props.json"
    assert falso.chamadas == ["titulo"]


# ------------------------------------------------------------- previa ----
def _ffmpeg_falso(chamadas):
    def run(args, *a, **k):
        args = [str(x) for x in args]
        chamadas.append(args)
        Path(args[-1]).parent.mkdir(parents=True, exist_ok=True)
        Path(args[-1]).write_bytes(b"mp4")
        return subprocess.CompletedProcess(args, 0, "", "")
    return run


def _montar_com_legenda(trab, monkeypatch, previa):
    import motor
    (trab / "entrada" / "transcricao.json").write_text(json.dumps(
        {"words": [{"text": "Oi.", "start": 0.5, "end": 1.0}]}), encoding="utf-8")

    def ass_falso(q, tr, destino, larg, alt, blocos=None):
        Path(destino).write_text("[Script Info]\n", encoding="utf-8")
        return Path(destino)
    monkeypatch.setattr(motor, "ass_do_projeto", ass_falso)
    chamadas = []
    rodar = _ffmpeg_falso(chamadas)
    monkeypatch.setattr(montar.subprocess, "run", rodar)
    # o render e a queima passam por _rodar_ffmpeg (progresso); aqui so interessa o comando montado
    monkeypatch.setattr(montar, "_rodar_ffmpeg",
                        lambda args, cwd, dur, avisar, rotulo, timeout=7200: (rodar(args).returncode, ""))
    ed = trab / "scripts" / "edicao.json"
    ed.write_text(json.dumps({"manter": [[0.0, 9.0]], "legenda": {"estilo": "08-juridico-premium"}}),
                  encoding="utf-8")
    r = montar.montar(trab, ed, previa=previa)
    return r, chamadas


def test_previa_queima_a_legenda_no_mesmo_passo(trab, monkeypatch):
    r, chamadas = _montar_com_legenda(trab, monkeypatch, previa=True)
    assert len(chamadas) == 1                    # um ffmpeg so (antes: render + queima)
    fc = chamadas[0][chamadas[0].index("-filter_complex") + 1]
    assert "ass='" in fc and fc.index("ass='") < fc.index("scale=540:-2[vp]")
    assert chamadas[0][-1].endswith("previa_v1.mp4")
    assert r["arquivo"] == "previas/previa_v1.mp4"
    assert not list((trab / "previas").glob("sem_legenda*"))
    assert not (trab / "versoes").exists() or not list((trab / "versoes").iterdir())


def test_versao_final_continua_com_sem_legenda_e_queima_separada(trab, monkeypatch):
    r, chamadas = _montar_com_legenda(trab, monkeypatch, previa=False)
    renders = [c for c in chamadas if "-filter_complex" in c]
    queima = [c for c in chamadas if "-vf" in c and any(x.startswith("ass='") for x in c)]
    assert len(renders) == 1 and len(queima) == 1
    assert "ass='" not in renders[0][renders[0].index("-filter_complex") + 1]
    assert renders[0][-1].endswith("sem_legenda.mp4")      # o "sobe a legenda" reaproveita
    assert (trab / "versoes" / "v1" / "_chave.txt").exists()
    assert r["versao"] == "v1"


def test_kit_garante_o_site_do_remotion_antes_de_renderizar_e_avisa_quando_recompila(trab, monkeypatch, capsys):
    """Sem isto o render saia com a composicao ANTIGA (site compilado velho)."""
    chamadas = []
    monkeypatch.setattr(remotion, "garantir_site", lambda *a, **k: chamadas.append(1) or True)
    monkeypatch.setattr(remotion, "renderizar", RemotionFalso(espera=0.0))
    (trab / "scripts" / "titulo.json").write_text(json.dumps({"texto": "T"}), encoding="utf-8")
    assert vox.main(["motion", "titulo", "--props", "scripts/titulo.json", "-o", "assets/t.webm"]) == 0
    assert chamadas == [1]
    eventos = [json.loads(l) for l in (trab / "eventos.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any("atualizei as composicoes" in e.get("texto", "") for e in eventos)


def test_rodar_ffmpeg_avisa_progresso_por_porcentagem(tmp_path):
    """O render longo nao pode parecer travado: cada ~5% vira um evento `progresso` (e nunca `passo`)."""
    import caminhos
    import montar
    eventos = []
    saida = tmp_path / "s.mp4"
    codigo, erro = montar._rodar_ffmpeg(
        [caminhos.ffmpeg_exe(), "-hide_banner", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=6",
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(saida)],
        tmp_path, 6.0, lambda tipo, texto="", **k: eventos.append((tipo, texto, k)), "renderizando")
    assert codigo == 0 and saida.stat().st_size > 1000, erro
    assert eventos and all(e[0] == "progresso" for e in eventos)
    pcts = [e[2]["pct"] for e in eventos]
    assert pcts == sorted(pcts) and 0 <= pcts[0] and pcts[-1] <= 99
    assert eventos[0][1].startswith("renderizando: ") and eventos[0][1].endswith("%")


def test_rodar_ffmpeg_devolve_o_erro_sem_travar(tmp_path):
    import caminhos
    import montar
    codigo, erro = montar._rodar_ffmpeg([caminhos.ffmpeg_exe(), "-y", "-i", str(tmp_path / "nao_existe.mp4"),
                                         str(tmp_path / "x.mp4")], tmp_path, 1.0, lambda *a, **k: None, "x")
    assert codigo != 0 and "nao_existe" in erro
