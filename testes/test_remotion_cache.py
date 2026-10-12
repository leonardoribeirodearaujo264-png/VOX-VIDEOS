"""Cache de render do Remotion (backend/remotion.py): mesma composicao com as
mesmas props NAO renderiza de novo.

    python -m pytest testes/test_remotion_cache.py -q

O Node e substituido por um duble (monkeypatch de subprocess.Popen) que
escreve o WebM e devolve a linha JSON do render.cjs. O que fica travado:
  * a primeira chamada abre o Node, grava o WebM no destino, registra o
    render na licenca e guarda uma copia em <base>/Cache/motion/<chave>.webm;
  * a segunda chamada com as MESMAS props nao abre o Node: copia do cache,
    devolve {"cache": True, "segundos": 0}, chama progresso(1.0) e NAO
    registra render na licenca;
  * props diferentes (um caractere) renderizam de novo;
  * um arquivo de cache vazio e ignorado (renderiza);
  * `usar_cache=False` forca o Node;
  * a Fila tambem se beneficia: dois itens iguais = um render;
  * `limpar_cache` tira os menos usados quando passa do limite.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import locais  # noqa: E402
import motion_lib  # noqa: E402
import remotion  # noqa: E402


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(locais, "BASE", tmp_path)
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(locais, "CACHE", tmp_path / "Cache")
    monkeypatch.setattr(locais, "CONFIG", tmp_path / "Config" / "config.json")
    monkeypatch.setattr(remotion, "REGISTRO", tmp_path / "Config" / "uso_remotion.jsonl")
    monkeypatch.setattr(remotion, "FILA", remotion.Fila())
    locais.gravar_config({"remotion_aceite": {"aceito": True}})
    for rel in ("node/node.exe", "projeto/node_modules/@remotion/renderer/package.json",
                "projeto/node_modules/.remotion/chrome-headless-shell/win64/x/chrome-headless-shell.exe",
                "projeto/site/index.html", "projeto/render.cjs"):
        f = tmp_path / "Remotion" / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x")
    (tmp_path / "Remotion" / "projeto" / "site" / ".vox-assinatura").write_text(remotion.assinatura_fonte(), encoding="utf-8")
    return tmp_path


class _Proc:
    """Duble do processo do render.cjs: escreve o WebM e a linha JSON."""
    def __init__(self, cmd, **kw):
        pedido = json.loads(Path(cmd[2]).read_text(encoding="utf-8"))
        Path(pedido["saida"]).write_bytes(b"\x1aE\xdf\xa3webm-" + pedido["composicao"].encode())
        self.stdout = iter(["progresso 0.500\n",
                            json.dumps({"ok": True, "saida": pedido["saida"], "bytes": 10, "segundos": 1.2,
                                        "quadros": 30, "largura": pedido["props"]["largura"],
                                        "altura": pedido["props"]["altura"], "fps": 30}) + "\n"])
        self.stderr = type("E", (), {"read": lambda s: ""})()
        self.returncode = 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


@pytest.fixture
def node(monkeypatch):
    chamadas = []

    def popen(cmd, **kw):
        chamadas.append(cmd)
        return _Proc(cmd, **kw)
    monkeypatch.setattr(remotion.subprocess, "Popen", popen)
    return chamadas


def _props(**extra):
    p = {"formato": "9:16", "video": {"fps": 30}, "tema": {"cor": "FFFFFF", "cor_destaque": "D4AF37"}}
    return motion_lib.validar("titulo", {"texto": "Olá *mundo*", "t0": 1, "t1": 4, **extra}, p)


def _renders_registrados():
    try:
        return sum(1 for l in remotion.REGISTRO.read_text(encoding="utf-8").splitlines() if json.loads(l).get("ok"))
    except OSError:
        return 0


def test_segunda_chamada_com_as_mesmas_props_nao_abre_o_node(base, node):
    props = _props()
    d1 = base / "p" / "midia" / "a.webm"
    prog = []
    r1 = remotion.renderizar("titulo", props, d1, progresso=prog.append)
    assert len(node) == 1 and d1.exists() and r1["cache"] is False and r1["guardado_no_cache"] is True
    assert _renders_registrados() == 1
    chave = remotion.chave_cache("Titulo", props)
    em_cache = base / "Cache" / "motion" / (chave + ".webm")
    assert em_cache.exists() and em_cache.read_bytes() == d1.read_bytes()

    d2 = base / "p" / "midia" / "b.webm"
    prog2 = []
    r2 = remotion.renderizar("titulo", dict(props), d2, progresso=prog2.append)
    assert len(node) == 1, "a segunda chamada abriu o Node"
    assert r2 == {"arquivo": "b.webm", "segundos": 0, "cache": True, "quadros": None, "largura": 1080, "altura": 1920}
    assert d2.read_bytes() == d1.read_bytes() and prog2 == [1.0]
    assert _renders_registrados() == 1, "render do cache nao pode contar na licenca"


def test_prop_diferente_renderiza_de_novo(base, node):
    remotion.renderizar("titulo", _props(), base / "a.webm")
    remotion.renderizar("titulo", _props(texto="Olá *mundo*!"), base / "b.webm")
    remotion.renderizar("titulo", _props(escala=1.1), base / "c.webm")
    assert len(node) == 3
    assert len(list((base / "Cache" / "motion").glob("*.webm"))) == 3


def test_cache_vazio_e_ignorado_e_usar_cache_false_forca_o_node(base, node):
    props = _props()
    vazio = base / "Cache" / "motion" / (remotion.chave_cache("Titulo", props) + ".webm")
    vazio.parent.mkdir(parents=True); vazio.write_bytes(b"")
    remotion.renderizar("titulo", props, base / "a.webm")
    assert len(node) == 1 and vazio.stat().st_size > 0          # renderizou e sobrescreveu
    remotion.renderizar("titulo", props, base / "b.webm", usar_cache=False)
    assert len(node) == 2


def test_tipo_desconhecido_e_erro_antes_de_qualquer_coisa(base, node):
    with pytest.raises(remotion.ErroRemotion) as ex:
        remotion.renderizar("holograma", {}, base / "x.webm")
    assert "nao existe" in str(ex.value) and not node


def test_fila_com_dois_itens_iguais_faz_um_render(base, node):
    props = _props()
    feitos = []
    remotion.FILA.ao_terminar = lambda pid, mid, campos: feitos.append((mid, campos))
    remotion.FILA.enfileirar("p", "mo1", "titulo", props, base / "p" / "midia" / "mo1.webm", None)
    remotion.FILA.enfileirar("p", "mo2", "titulo", dict(props), base / "p" / "midia" / "mo2.webm", None)
    fim = time.time() + 10
    while len(feitos) < 2 and time.time() < fim:
        time.sleep(0.05)
    assert [m for m, _ in feitos] == ["mo1", "mo2"]
    assert all(c["estado"] == "ok" for _, c in feitos)
    assert len(node) == 1
    assert feitos[1][1]["render_s"] == 0                       # o segundo veio do cache


def test_limpar_cache_tira_os_menos_usados(base):
    pasta = base / "Cache" / "motion"; pasta.mkdir(parents=True)
    for i in range(4):
        a = pasta / ("%064x.webm" % i); a.write_bytes(b"x" * 1048576)
        import os
        os.utime(a, (1000 + i, 1000 + i))
    r = remotion.limpar_cache(max_mb=2)
    assert r["removidos"] == 2 and r["mb"] == 2
    assert sorted(p.name for p in pasta.glob("*.webm")) == ["%064x.webm" % 2, "%064x.webm" % 3]


def test_acerto_de_cache_nao_e_perdido_por_um_contexto_de_chat_com_estado_velho(base, monkeypatch, tmp_path):
    """Visto nas folhas de 11/10/2026: com props ja em cache, a fila terminava
    em milissegundos e gravava `ok` no disco, mas o contexto do chat (que
    guarda o projeto em memoria) ainda dizia `fila`; a insercao SEGUINTE
    reescrevia o disco com o estado velho e o motion nunca ficava pronto.
    O `aplicar` do contexto tem de puxar do disco o que a fila ja gravou."""
    import app as backend
    projetos = tmp_path / "Projetos"; projetos.mkdir(exist_ok=True)
    monkeypatch.setattr(backend, "PROJETOS", projetos)
    d = projetos / "p1"; (d / "midia").mkdir(parents=True); (d / "captions").mkdir(); (d / "source").mkdir()
    p = {"id": "p1", "video": {"arquivo": "v.mp4", "duracao": 20.0, "fps": 30, "largura": 1080, "altura": 1920},
         "formato": "9:16", "cortes": [], "elementos": [], "legenda": {"estilo": None, "ajustes": {}, "ativa": True},
         "auto": {}, "fundo": {"modo": "nenhum"}, "marca": {}, "cenas": [],
         "motion": [{"id": "mo1", "tipo": "titulo", "t0": 1, "t1": 4, "estado": "fila", "arquivo": "a.webm",
                     "props": {"x": 0.5, "y": 0.3}, "x": 0.5, "y": 0.3, "erro": None}]}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    _, ctx = backend._ctx_chat("p1")
    # a fila termina (acerto de cache) e grava no disco, sem o contexto saber
    backend._motion_terminou("p1", "mo1", {"estado": "ok", "arquivo": "a.webm", "render_s": 0, "erro": None,
                                           "props": {"x": 0.5, "y": 0.3}})
    assert json.loads((d / "project.json").read_text(encoding="utf-8"))["motion"][0]["estado"] == "ok"
    # o contexto entrega o projeto com os campos da fila relidos do disco...
    assert ctx["projeto"]()["motion"][0]["estado"] == "ok"
    # ...e mesmo um patch montado de uma copia VELHA (`fila`) nao desfaz o `ok`
    velho = json.loads(json.dumps(p["motion"]))
    assert velho[0]["estado"] == "fila"
    ctx["aplicar"]({"motion": velho + [{"id": "mo2", "tipo": "titulo", "t0": 5, "t1": 8, "estado": "fila",
                                        "arquivo": "b.webm", "props": {}, "x": 0.5, "y": 0.3, "erro": None}]})
    no_disco = json.loads((d / "project.json").read_text(encoding="utf-8"))["motion"]
    assert [m["estado"] for m in no_disco] == ["ok", "fila"]            # o `ok` da fila sobreviveu
    assert ctx["projeto"]()["motion"][0]["estado"] == "ok"
