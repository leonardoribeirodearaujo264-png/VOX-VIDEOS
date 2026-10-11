"""A cerca do agente e a trava do download: o que NUNCA pode passar.

    python -m pytest testes/test_agente_cerca.py -q

O agente roda no computador do cliente. Estes testes travam:
  * Bash negado; Edit/Write negados; Read fora do projeto negado; Read dentro
    do projeto e da pasta de skills permitido;
  * o processo do agente so recebe a chave de API (nada mais do ambiente);
  * download: so http/https, IP interno recusado (inclusive via DNS que
    resolve para interno), tamanho acima do limite recusado, arquivo que nao
    e imagem recusado, e o manifesto registra fonte/URL/licenca/data.
Nada aqui fala com a rede: `urlopen` e `getaddrinfo` sao substituidos.
"""

from __future__ import annotations

import asyncio
import io
import json
import socket
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

from agente import baixar, guarda  # noqa: E402


# ============================================================== cerca ======
def _hook(raizes):
    return guarda.fazer_hook_cerca(raizes)


def _roda(hook, nome, entrada):
    return asyncio.run(hook({"tool_name": nome, "tool_input": entrada,
                             "hook_event_name": "PreToolUse"}, "tu1", None))


def _negou(d):
    return (d or {}).get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def test_bash_negado(tmp_path):
    h = _hook([tmp_path])
    assert _negou(_roda(h, "Bash", {"command": "dir C:\\"}))
    assert _negou(_roda(h, "Bash(ls)", {"command": "ls"}))


@pytest.mark.parametrize("nome", ["Edit", "Write", "NotebookEdit", "MultiEdit"])
def test_escrita_negada_mesmo_dentro(tmp_path, nome):
    h = _hook([tmp_path])
    d = _roda(h, nome, {"file_path": str(tmp_path / "project.json"), "content": "x"})
    assert _negou(d)
    assert "mcp__vox__" in d["hookSpecificOutput"]["permissionDecisionReason"]


def test_leitura_fora_do_projeto_negada(tmp_path):
    proj = tmp_path / "p"; proj.mkdir()
    h = _hook([proj])
    fora = tmp_path / "segredo.txt"
    fora.write_text("x")
    d = _roda(h, "Read", {"file_path": str(fora)})
    assert _negou(d)
    assert "projeto" in d["hookSpecificOutput"]["permissionDecisionReason"].lower()
    # subir pela arvore tambem nao
    assert _negou(_roda(h, "Read", {"file_path": str(proj / ".." / "segredo.txt")}))
    assert _negou(_roda(h, "Grep", {"pattern": "x", "path": str(Path.home())}))


def test_leitura_dentro_permitida(tmp_path):
    proj = tmp_path / "p"; proj.mkdir()
    skills = tmp_path / "skills"; skills.mkdir()
    h = _hook([proj, skills])
    assert _roda(h, "Read", {"file_path": str(proj / "project.json")}) == {}
    assert _roda(h, "Read", {"file_path": str(skills / "a" / "SKILL.md")}) == {}
    assert _roda(h, "Glob", {"pattern": "*.json"}) == {}          # sem path: cwd = projeto
    assert _roda(h, "mcp__vox__cortar_silencios", {}) == {}      # as do VOX passam


def test_registro_recebe_cada_decisao(tmp_path):
    visto = []
    h = guarda.fazer_hook_cerca([tmp_path], lambda n, e, d: visto.append((n, d)))
    _roda(h, "Bash", {"command": "x"})
    _roda(h, "Read", {"file_path": str(tmp_path / "a")})
    assert visto == [("Bash", "negado"), ("Read", "ok")]


def test_ambiente_so_leva_a_chave():
    assert guarda.chave_no_ambiente("sk-ant-teste") == {"ANTHROPIC_API_KEY": "sk-ant-teste"}


# ============================================================ download ======
def test_url_que_nao_e_http_recusada():
    for u in ("file:///C:/Windows/win.ini", "ftp://x/y.png", "javascript:alert(1)", "", "x"):
        with pytest.raises(baixar.DownloadRecusado):
            baixar.conferir_url(u)


@pytest.mark.parametrize("host", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.9",
                                  "169.254.169.254", "0.0.0.0", "[::1]", "localhost"])
def test_ip_interno_recusado(monkeypatch, host):
    def resolve(h, *a, **k):
        ip = "127.0.0.1" if h == "localhost" else h.strip("[]")
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(fam, socket.SOCK_STREAM, 6, "", (ip, 80))]
    monkeypatch.setattr(baixar.socket, "getaddrinfo", resolve)
    with pytest.raises(baixar.DownloadRecusado):
        baixar.conferir_url("http://%s/img.png" % host)


def test_dns_que_resolve_para_interno_recusado(monkeypatch):
    monkeypatch.setattr(baixar.socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 443))])
    with pytest.raises(baixar.DownloadRecusado):
        baixar.conferir_url("https://imagens.exemplo.com/a.png")


class _Resp(io.BytesIO):
    def __init__(self, dados, url="https://imagens.exemplo.com/a.png", ct="image/png"):
        super().__init__(dados)
        self.url = url
        self.headers = {"Content-Type": ct, "Content-Length": str(len(dados))}

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Abridor:
    """No lugar de `baixar._abridor`: devolve a resposta pronta, sem rede."""

    def __init__(self, resp):
        self.resp = resp

    def open(self, req, timeout=None):
        return self.resp


def _publico(monkeypatch):
    monkeypatch.setattr(baixar.socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])


def test_tamanho_acima_do_limite_recusado(monkeypatch, tmp_path):
    _publico(monkeypatch)
    grande = b"\x89PNG" + b"\0" * (baixar.LIMITE_BYTES + 10)
    monkeypatch.setattr(baixar, "_abridor", _Abridor(_Resp(grande)))
    with pytest.raises(baixar.DownloadRecusado) as e:
        baixar.baixar_para_projeto(tmp_path, "https://imagens.exemplo.com/a.png", "x", "", "")
    assert "MB" in str(e.value)
    assert not list((tmp_path / "midia").glob("*.png")) if (tmp_path / "midia").exists() else True


def test_nao_imagem_recusada(monkeypatch, tmp_path):
    _publico(monkeypatch)
    monkeypatch.setattr(baixar, "_abridor", _Abridor(_Resp(b"<html>oi</html>", ct="text/html")))
    with pytest.raises(baixar.DownloadRecusado):
        baixar.baixar_para_projeto(tmp_path, "https://imagens.exemplo.com/a.png", "x", "", "")
    assert not (tmp_path / "midia" / "assets.json").exists()


def test_imagem_valida_entra_com_manifesto(monkeypatch, tmp_path):
    from PIL import Image
    _publico(monkeypatch)
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), (200, 30, 30)).save(buf, "PNG")
    monkeypatch.setattr(baixar, "_abridor", _Abridor(_Resp(buf.getvalue())))
    e = baixar.baixar_para_projeto(tmp_path, "https://imagens.exemplo.com/a.png",
                                   "tribunal", "Wikimedia Commons", "CC BY-SA 4.0")
    assert (tmp_path / "midia" / e["arquivo"]).exists()
    assert (e["largura"], e["altura"]) == (120, 80)
    man = json.loads((tmp_path / "midia" / "assets.json").read_text(encoding="utf-8"))
    assert man[-1]["url"] == "https://imagens.exemplo.com/a.png"
    assert man[-1]["fonte"] == "Wikimedia Commons"
    assert man[-1]["licenca"] == "CC BY-SA 4.0"
    assert man[-1]["baixado_em"][:2] == "20"


def test_imagem_minuscula_recusada(monkeypatch, tmp_path):
    from PIL import Image
    _publico(monkeypatch)
    buf = io.BytesIO()
    Image.new("RGB", (16, 16)).save(buf, "PNG")
    monkeypatch.setattr(baixar, "_abridor", _Abridor(_Resp(buf.getvalue())))
    with pytest.raises(baixar.DownloadRecusado):
        baixar.baixar_para_projeto(tmp_path, "https://imagens.exemplo.com/a.png", "x", "", "")
