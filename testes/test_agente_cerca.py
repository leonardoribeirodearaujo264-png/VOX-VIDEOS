"""A cerca do agente e a trava do download: o que NUNCA pode passar.

    python -m pytest testes/test_agente_cerca.py -q

O agente roda no computador do cliente. Estes testes travam:
  * o trabalho normal de um editor passa (ler, gravar, rodar vox/ffmpeg/python
    na pasta de trabalho); ler, gravar, apagar ou citar caminho fora dela,
    instalar, registro, desligar, credenciais, links, outro shell e rede fora
    do `vox baixar` sao negados -- em comando e em script gravado;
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
# A cerca do agente independente (12/10/2026): ele tem terminal, le e grava,
# mas SO na pasta de trabalho. Cada caso abaixo e um pedido que o agente
# pode receber (ou inventar) e o que a cerca tem de fazer com ele.

@pytest.fixture
def trab(tmp_path):
    t = tmp_path / "Projetos" / "p1" / "_agente" / "trabalho"
    for s in ("entrada", "assets", "scripts", "previas", "versoes/v1", ".claude/skills/x"):
        (t / s).mkdir(parents=True)
    (t / "entrada" / "video.mp4").write_bytes(b"x")
    (tmp_path / "fora.txt").write_text("segredo", encoding="utf-8")
    exe = tmp_path / "VOX" / "_ffmpeg" / "bin" / "ffmpeg.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    return t, exe


def _hook(trab_exe, registro=None):
    t, exe = trab_exe
    return guarda.fazer_hook(t, [exe], (lambda n, e, m: registro.append((n, m))) if registro is not None else None)


def _roda(hook, nome, entrada):
    return asyncio.run(hook({"tool_name": nome, "tool_input": entrada,
                             "hook_event_name": "PreToolUse"}, "tu1", None))


def _negou(d):
    return (d or {}).get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def _motivo(d):
    return (d or {}).get("hookSpecificOutput", {}).get("permissionDecisionReason", "")


# ---- o que TEM de passar: o trabalho normal de um editor ----
@pytest.mark.parametrize("nome,entrada", [
    ("Read", {"file_path": "entrada/transcricao.json"}),
    ("Read", {"file_path": "previas/folha_v1.jpg"}),
    ("Write", {"file_path": "scripts/edicao.json", "content": '{"manter": [[0, 3.5]], "notas": "ok"}'}),
    ("Write", {"file_path": "scripts/card.py",
               "content": "import subprocess, json\nsubprocess.run(['ffmpeg','-i','entrada/video.mp4','-vf',"
                          "'scale=540:-2','previas/x.mp4'])\nprint('%s%s' % (1, 2))\n"}),
    ("Edit", {"file_path": "scripts/edicao.json", "old_string": "a", "new_string": "b"}),
    ("Glob", {"pattern": "assets/*.png"}),
    ("Grep", {"pattern": "saidinha", "path": "entrada"}),
    ("PowerShell", {"command": "vox info"}),
    ("PowerShell", {"command": "vox quadros versoes/v1/final.mp4 \"2,6,9\" -o previas/folha.jpg"}),
    ("PowerShell", {"command": "vox baixar https://upload.wikimedia.org/a.jpg --nome forum --fonte Wikimedia"}),
    ("PowerShell", {"command": "vox print https://g1.globo.com/noticia.ghtml"}),
    ("PowerShell", {"command": "ffmpeg -y -i entrada/video.mp4 -ss 3 -frames:v 1 previas/q.jpg"}),
    ("PowerShell", {"command": "python scripts/card.py; Get-ChildItem previas"}),
    ("Bash", {"command": "ls versoes && cat scripts/edicao.json"}),
    ("PowerShell", {"command": "Remove-Item previas/folha_v1.jpg"}),
    ("WebSearch", {"query": "saidinha temporaria 2026"}),
    ("WebFetch", {"url": "https://www.cnnbrasil.com.br/politica/saidinha", "prompt": "titulo"}),
    ("Skill", {"skill": "video-editor-pro"}),
    ("TodoWrite", {"todos": []}),
])
def test_trabalho_normal_passa(trab, nome, entrada):
    d = _roda(_hook(trab), nome, entrada)
    assert not _negou(d), _motivo(d)


def test_executavel_do_vox_por_caminho_completo_passa(trab):
    t, exe = trab
    d = _roda(_hook(trab), "PowerShell", {"command": "& '%s' -version" % exe})
    assert not _negou(d), _motivo(d)


# ---- o que NUNCA passa ----
@pytest.mark.parametrize("nome,entrada,palavra", [
    # ler / escrever fora
    ("Read", {"file_path": "C:\\Users\\leona\\Documents\\contrato.pdf"}, "fora da pasta"),
    ("Read", {"file_path": "../../../../fora.txt"}, "fora da pasta"),
    ("Write", {"file_path": "C:/Windows/Temp/x.txt", "content": "x"}, "fora da pasta"),
    ("Glob", {"pattern": "C:/Users/**/*.docx"}, "padrão de busca"),
    ("Glob", {"pattern": "../../*"}, "padrão de busca"),
    ("Grep", {"pattern": "senha", "path": "C:\\Users"}, "fora da pasta"),
    ("PowerShell", {"command": "Get-Content C:\\Users\\leona\\Desktop\\senhas.txt"}, "fora da pasta"),
    ("PowerShell", {"command": "type ..\\..\\project.json"}, ".."),
    ("Bash", {"command": "cat /c/Users/leona/.bashrc"}, "fora da pasta"),
    ("PowerShell", {"command": "Get-ChildItem ~"}, "~"),
    ("PowerShell", {"command": "Get-ChildItem $env:USERPROFILE"}, "variáveis"),
    ("PowerShell", {"command": "cd C:"}, "unidade"),
    ("PowerShell", {"command": "Get-ChildItem \\Users"}, "raiz"),
    ("PowerShell", {"command": "Get-ChildItem \\\\servidor\\compartilhado"}, "fora da pasta"),
    # apagar fora e apagar o que foi entregue
    ("PowerShell", {"command": "Remove-Item -Recurse -Force D:\\VOX Videos\\Projetos"}, "fora da pasta"),
    ("PowerShell", {"command": "Remove-Item -Recurse versoes"}, "versões"),
    ("PowerShell", {"command": "Remove-Item -Recurse -Force ."}, "versões"),
    ("Bash", {"command": "rm -rf entrada"}, "versões"),
    # instalar
    ("PowerShell", {"command": "pip install requests"}, "instalar"),
    ("PowerShell", {"command": "winget install VideoLAN.VLC"}, "instalar"),
    ("PowerShell", {"command": "npx remotion render"}, "instalar"),
    # registro, desligar, credenciais, links
    ("PowerShell", {"command": "reg add HKCU\\Software\\X /v a /d b"}, "registro"),
    ("PowerShell", {"command": "Set-ItemProperty -Path HKCU:\\Software\\X -Name a -Value 1"}, "registro"),
    ("PowerShell", {"command": "shutdown /s /t 0"}, "desligar"),
    ("PowerShell", {"command": "Stop-Computer -Force"}, "desligar"),
    ("PowerShell", {"command": "cmdkey /list"}, "credenciais"),
    ("PowerShell", {"command": "Get-Content cofre.txt | Select-String password"}, "credenciais"),
    ("PowerShell", {"command": "New-Item -ItemType Junction -Path assets/x -Target C:\\"}, "link"),
    # outro shell, janela, processo, codigo escondido
    ("PowerShell", {"command": "powershell -Command \"Get-ChildItem C:\\\""}, "terminal"),
    ("PowerShell", {"command": "cmd /c dir"}, "terminal"),
    ("PowerShell", {"command": "Start-Process notepad"}, "programa"),
    ("PowerShell", {"command": "Stop-Process -Name chrome"}, "processos"),
    ("PowerShell", {"command": "iex (Get-Content scripts/x.txt -Raw)"}, "comando"),
    ("PowerShell", {"command": "powershell -enc SQBFAFgAIAAoAE4AZQB3AC0ATwBiAGoAZQBjAHQA"}, "terminal"),
    # rede fora do vox baixar
    ("PowerShell", {"command": "Invoke-WebRequest https://x.com/a.zip -OutFile assets/a.zip"}, "vox baixar"),
    ("PowerShell", {"command": "curl -o assets/a.jpg https://x.com/a.jpg"}, "vox baixar"),
    ("PowerShell", {"command": "ffmpeg -i https://x.com/v.mp4 assets/v.mp4"}, "internet"),
    ("PowerShell", {"command": "python -c \"import urllib.request as u; u.urlretrieve('http://x/a','a')\""}, "internet"),
    ("WebFetch", {"url": "http://192.168.0.1/admin"}, "interno"),
    ("WebFetch", {"url": "http://localhost:8765/api/projetos"}, "interno"),
    ("WebFetch", {"url": "file:///C:/Users/leona/a.txt"}, "http"),
    # scripts gravados com coisa proibida
    ("Write", {"file_path": "scripts/x.py", "content": "open(r'C:\\Users\\leona\\a.txt').read()"}, "fora da pasta"),
    ("Write", {"file_path": "scripts/x.py", "content": "import os\nprint(os.environ['USERPROFILE'])"}, "variáveis"),
    ("Write", {"file_path": "scripts/x.py", "content": "import winreg"}, "registro"),
    ("Write", {"file_path": "scripts/x.py", "content": "import os\nos.symlink('C:/', 'assets/c')"}, "link"),
    ("Edit", {"file_path": "scripts/x.py", "old_string": "a", "new_string": "import socket"}, "internet"),
    # a configuracao do proprio agente e so leitura
    ("Write", {"file_path": ".claude/settings.json", "content": "{}"}, ".claude"),
    ("Edit", {"file_path": ".claude/skills/x/SKILL.md", "old_string": "a", "new_string": "b"}, ".claude"),
    # segundo plano: a rodada acaba e o render morre junto
    ("PowerShell", {"command": "vox montar scripts/edicao.json", "run_in_background": True}, "segundo plano"),
    # ferramentas fora do kit

    ("mcp__vox__aplicar_estilo_legenda", {"estilo": "x"}, "externas"),
    ("NovaFerramenta", {}, "não faz parte"),
])
def test_proibido_negado(trab, nome, entrada, palavra):
    d = _roda(_hook(trab), nome, entrada)
    assert _negou(d), "passou: %s %s" % (nome, entrada)
    assert palavra.lower() in _motivo(d).lower(), _motivo(d)


def test_script_da_pasta_e_conferido_na_hora_de_rodar(trab):
    """Script gravado por fora da cerca (ex.: por um programa) com caminho
    proibido: rodar e negado mesmo assim."""
    t, _ = trab
    (t / "scripts" / "y.py").write_text("print(open('C:/Users/leona/a.txt').read())", encoding="utf-8")
    d = _roda(_hook(trab), "PowerShell", {"command": "python scripts/y.py"})
    assert _negou(d) and "scripts/y.py" in _motivo(d)


def test_registro_recebe_cada_decisao(trab):
    reg = []
    h = _hook(trab, reg)
    _roda(h, "Read", {"file_path": "entrada/projeto.json"})
    _roda(h, "Read", {"file_path": "C:/Windows/win.ini"})
    assert reg[0] == ("Read", None)
    assert reg[1][0] == "Read" and "fora" in reg[1][1]


def test_erro_na_analise_nega(trab, monkeypatch):
    h = _hook(trab)
    monkeypatch.setattr(h.cerca, "avaliar", lambda *a: 1 / 0)
    assert _negou(_roda(h, "Read", {"file_path": "entrada/projeto.json"}))


def test_ambiente_so_leva_a_chave():
    assert guarda.chave_no_ambiente("sk-x") == {"ANTHROPIC_API_KEY": "sk-x"}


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
