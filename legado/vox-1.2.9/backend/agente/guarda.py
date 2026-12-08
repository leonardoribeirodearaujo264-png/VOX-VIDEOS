"""A cerca do agente: o que ele pode tocar no computador do cliente.

Desde 12/10/2026 o agente do "Editar com IA" trabalha como um editor no
terminal: le, escreve, roda comandos e scripts -- mas SO dentro da pasta de
trabalho do projeto (`<projeto>/_agente/trabalho`). Esta cerca e o hook
PreToolUse que roda antes de CADA ferramenta, em qualquer modo de permissao,
inclusive nas chamadas dos ajudantes (subagentes). Regras:

* arquivos (Read, Write, Edit, Glob, Grep, NotebookEdit): o caminho tem de
  ficar dentro da pasta de trabalho; `.claude/` (skills e configuracao do
  agente) e so leitura;
* o que o agente ESCREVE num arquivo passa pela mesma analise de um comando:
  um script que cita C:\\Users\\... ou importa urllib e recusado na hora de
  gravar, e de novo na hora de rodar;
* comandos (Bash/PowerShell): o texto e analisado -- caminho fora da pasta
  (exceto os executaveis do VOX, so para executar), apagar versao entregue ou
  a entrada, instalar programa, registro, desligar, credenciais, criar link,
  abrir outro shell, abrir janela, mexer em processo, e rede fora do
  `vox baixar`/`vox print`;
* WebFetch: so http/https, sem endereco interno;
* qualquer ferramenta fora da lista (MCP, futuras) e negada.

A analise e de TEXTO: ela pega o que um modelo escreve de boa-fe e o que um
pedido malicioso pede as claras. Contra ofuscacao deliberada as outras
camadas seguram: o processo do agente recebe um ambiente minimo (sem
USERPROFILE, APPDATA, chaves), o PATH so tem os programas do VOX, a rodada
tem teto de tempo e de disco, e o Parar mata a arvore inteira de processos.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path, PureWindowsPath
from urllib.parse import urlparse

# ---------------------------------------------------------------- listas ----
ARQUIVO_LEITURA = {"Read", "Glob", "Grep"}
ARQUIVO_ESCRITA = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
COMANDO = {"Bash", "PowerShell", "Monitor"}
LIVRES = {"WebSearch", "Skill", "Task", "Agent", "TodoWrite", "AskUserQuestion", "ToolSearch",
          "BashOutput", "KillShell", "KillBash", "TaskOutput", "TaskStop", "TaskCreate",
          "TaskUpdate", "TaskList", "TaskGet", "ExitPlanMode"}
CAMPOS_CAMINHO = ("file_path", "path", "notebook_path")

EXT_SCRIPT = (".py", ".ps1", ".psm1", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".bat", ".cmd")

# primeira palavra de um comando que nunca roda (em qualquer segmento)
PROGRAMAS_PROIBIDOS = {
    # outro shell / janela / processo
    "powershell": "abrir outro terminal", "pwsh": "abrir outro terminal", "cmd": "abrir outro terminal",
    "bash": "abrir outro terminal", "sh": "abrir outro terminal", "wsl": "abrir outro terminal",
    "wscript": "rodar script do Windows", "cscript": "rodar script do Windows", "mshta": "rodar script do Windows",
    "start-process": "abrir outro programa", "saps": "abrir outro programa", "start": "abrir outro programa",
    "invoke-item": "abrir outro programa", "ii": "abrir outro programa", "explorer": "abrir outro programa",
    "rundll32": "rodar componente do Windows", "regsvr32": "rodar componente do Windows",
    "start-job": "rodar em segundo plano fora do controle", "start-threadjob": "rodar em segundo plano fora do controle",
    "invoke-command": "rodar comando remoto", "invoke-expression": "rodar texto como comando",
    "iex": "rodar texto como comando",
    "stop-process": "mexer em outros processos", "taskkill": "mexer em outros processos",
    "kill": "mexer em outros processos", "spps": "mexer em outros processos",
    # instalar
    "pip": "instalar programas", "pip3": "instalar programas", "npm": "instalar programas",
    "npx": "instalar programas", "yarn": "instalar programas", "pnpm": "instalar programas",
    "winget": "instalar programas", "choco": "instalar programas", "scoop": "instalar programas",
    "msiexec": "instalar programas", "install-module": "instalar programas",
    "install-package": "instalar programas", "install-script": "instalar programas",
    "add-appxpackage": "instalar programas", "git": "baixar código",
    # sistema
    "reg": "mexer no registro", "regedit": "mexer no registro", "shutdown": "desligar o computador",
    "stop-computer": "desligar o computador", "restart-computer": "desligar o computador",
    "logoff": "desligar o computador", "powercfg": "mexer na energia do computador",
    "schtasks": "agendar tarefas", "register-scheduledtask": "agendar tarefas", "sc": "mexer em serviços",
    "new-service": "mexer em serviços", "set-service": "mexer em serviços", "netsh": "mexer na rede",
    "bcdedit": "mexer na inicialização", "diskpart": "mexer no disco", "format": "formatar disco",
    "vssadmin": "mexer em cópias de segurança", "cipher": "mexer no disco", "takeown": "mexer em permissões",
    "icacls": "mexer em permissões", "attrib": "mexer em permissões", "set-executionpolicy": "mexer em permissões",
    "runas": "rodar como outro usuário", "setx": "mudar variáveis do sistema", "mklink": "criar atalho de pasta",
    "new-psdrive": "montar unidade", "subst": "montar unidade", "net": "mexer na rede/usuários",
    "wmic": "mexer no sistema", "cmdkey": "acessar credenciais", "vaultcmd": "acessar credenciais",
    "get-credential": "acessar credenciais",
    # rede direta (rede so pelo vox baixar / vox print)
    "curl": "baixar fora do vox baixar", "wget": "baixar fora do vox baixar",
    "invoke-webrequest": "baixar fora do vox baixar", "iwr": "baixar fora do vox baixar",
    "invoke-restmethod": "baixar fora do vox baixar", "irm": "baixar fora do vox baixar",
    "start-bitstransfer": "baixar fora do vox baixar", "bitsadmin": "baixar fora do vox baixar",
    "certutil": "baixar fora do vox baixar", "ssh": "acessar outro computador", "scp": "acessar outro computador",
    "ftp": "acessar outro computador", "telnet": "acessar outro computador", "nc": "acessar outro computador",
    "ncat": "acessar outro computador", "test-netconnection": "acessar outro computador",
}

# texto que nao pode aparecer nem em comando nem em script gravado
PADROES = [
    (r"\bhk(lm|cu|cr|u|cc)\s*:|registry::|\bwinreg\b|_winreg|set-itemproperty|new-itemproperty|remove-itemproperty",
     "mexer no registro"),
    (r"\b(shutdown|stop-computer|restart-computer|exitwindowsex|initiatesystemshutdown)\b", "desligar o computador"),
    (r"api[_-]?key|anthropic_|\bcredential|password|\bsecret\b|\.ssh\b|id_rsa|\bcookies?\b|login data|\bkeyring\b"
     r"|securestring|\bdpapi\b|protecteddata|\blsass\b|mimikatz|\.git-credentials|\.npmrc|\.pypirc|\.aws\b",
     "acessar credenciais"),
    (r"-encodedcommand|\s-enc\s|-e(n|nc)?\s+[a-z0-9+/=]{20,}|frombase64string|\binvoke-expression\b|\biex\b"
     r"|add-type|dllimport|reflection\.assembly|\bctypes\b|_winapi|win32api|win32con|\bcffi\b",
     "rodar código escondido ou do sistema"),
    (r"\b(new-item|ni)\b[^\n;|]*-itemtype\s+['\"]?(symboliclink|junction|hardlink)|\bmklink\b|\bos\.(sym)?link\s*\("
     r"|symlink_to|hardlink_to|createsymboliclink|createhardlink",
     "criar atalho/link de arquivo (pode apontar para fora da pasta)"),
    (r"\burllib\b|\brequests\b\s*\.|import\s+requests|\bhttp\.client\b|\bhttpx\b|\baiohttp\b|\bsocket\b|"
     r"net\.webclient|\bwebclient\b|\bhttpclient\b|system\.net\.|\bxmlhttprequest\b|\bfetch\s*\(|require\(\s*['\"]https?['\"]"
     r"|from\s+['\"]node:https?['\"]|\bpyautogui\b|\bselenium\b|\bplaywright\b|\bpuppeteer\b",
     "acessar a internet fora do vox baixar / vox print"),
    (r"\$env:(?!vox_|pythonutf8\b)\w+|%(userprofile|appdata|localappdata|homepath|homedrive|home|temp|tmp"
     r"|systemroot|windir|programdata|programfiles|public|onedrive|username|computername|path|allusersprofile)%"
     r"|\[environment\]::|\benv:\\|get-childitem\s+env:|\$home\b"
     r"|\bos\.environ\b(?!\.get\(\s*['\"]vox_|\[\s*['\"]vox_)|\bos\.getenv\(\s*['\"](?!vox_)|\bexpanduser\b"
     r"|path\.home\(|getfolderpath|\bprocess\.env\.(?!vox_)",
     "ler variáveis do sistema (podem apontar para fora da pasta)"),
    (r"\b(cert|wsman|variable)\s*:\\|\bget-psdrive\b|\bwsl\b", "acessar outras áreas do sistema"),
    (r"\bcreationflags\b|\bcreate_new_console\b|\bos\.startfile\b|\bwebbrowser\b|\bshell\s*=\s*true\b",
     "abrir janela ou outro programa"),
]
PADROES = [(re.compile(p, re.I), m) for p, m in PADROES]

# caminho absoluto Windows (C:\ ou C:/), UNC (\\servidor), estilo msys (/c/...), raiz da unidade (\Users)
RE_ABS = re.compile(r"(?<![\w:/\\.])((?:[a-zA-Z]:[\\/]|\\\\|//(?=[a-z0-9_.-]+[\\/])|/[a-zA-Z]/)[^\s'\"`;|&<>(){},]*)", re.I)
RE_UNIDADE = re.compile(r"(?<![\w])[a-zA-Z]:(?![\\/\w])")          # "C:" sozinho (cd C:)
RE_RAIZ = re.compile(r"(?:^|[\s'\"=(,])([\\/](?![\\/])[A-Za-z_$][^\s'\"`;|&<>(){},]*)")
RE_TIL = re.compile(r"(?:^|[\s'\"=(,])~(?:[\\/]|\s|$|['\"])")
RE_PONTOS = re.compile(r"(?:^|[\s'\"=(,\\/])\.\.(?:[\\/]|\s|$|['\"])")
RE_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://", re.I)
RE_APAGAR = re.compile(r"\b(remove-item|rm|ri|del|erase|rd|rmdir|unlink|rmtree|os\.remove|shutil\.rmtree|"
                       r"\.unlink\(|clear-content|move-item|mv|move)\b", re.I)
PROTEGIDOS = re.compile(r"(^|[\s'\"\\/])(versoes|entrada|\.claude)([\\/\s'\"]|$)|(^|\s)(\.|\*|\./\*|\.\\\*)(\s|$)", re.I)


def _negar(evento: str, motivo: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": evento, "permissionDecision": "deny",
                                   "permissionDecisionReason": motivo}}


class Cerca:
    """As regras, separadas do hook para os testes chamarem direto."""

    def __init__(self, trabalho: Path, executaveis: list[Path] | None = None):
        self.trab = Path(trabalho).resolve()
        self.exes = {str(Path(e).resolve()).lower() for e in (executaveis or [])}
        self.exes |= {str(Path(e).resolve().with_suffix("")).lower() for e in (executaveis or [])}

    # ---------------------------------------------------------- caminhos --
    def dentro(self, caminho: str, base: Path | None = None) -> bool:
        s = str(caminho).strip().strip("'\"")
        if re.match(r"^/[a-zA-Z]/", s):                       # /c/Users -> C:/Users
            s = s[1] + ":" + s[2:]
        try:
            p = Path(s)
            if not p.is_absolute():
                if PureWindowsPath(s).anchor:                 # \Users (raiz da unidade)
                    return False
                p = (base or self.trab) / p
            p = p.resolve()
        except (OSError, RuntimeError, ValueError):
            return False
        try:
            p.relative_to(self.trab)
            return True
        except ValueError:
            return False

    def _e_executavel(self, caminho: str) -> bool:
        s = str(caminho).strip().strip("'\"")
        try:
            return str(Path(s).resolve()).lower() in self.exes
        except (OSError, RuntimeError, ValueError):
            return False

    def _em_claude(self, caminho: str) -> bool:
        try:
            p = Path(caminho)
            p = (p if p.is_absolute() else self.trab / p).resolve()
            p.relative_to(self.trab / ".claude")
            return True
        except (ValueError, OSError, RuntimeError):
            return False

    # ------------------------------------------------------------- texto --
    def analisar_texto(self, texto: str, comando: bool) -> str | None:
        """Motivo para negar, ou None. Vale para comando e para conteudo de
        script gravado/executado."""
        t = texto or ""
        for rx, motivo in PADROES:
            if rx.search(t):
                return "Bloqueado: %s não é permitido ao agente." % motivo
        for m in RE_ABS.finditer(t):
            c = m.group(1).rstrip(".,:")
            if self._e_executavel(c):
                continue
            if not self.dentro(c):
                return ("Bloqueado: o caminho %s fica fora da pasta de trabalho do projeto. "
                        "Use caminhos relativos a ela." % c[:120])
        if RE_UNIDADE.search(t) and comando:
            return "Bloqueado: trocar de unidade (C:, D:...) leva para fora da pasta de trabalho."
        for m in RE_RAIZ.finditer(t):
            if comando or m.group(1)[:1] == "\\":
                return ("Bloqueado: %s aponta para a raiz da unidade, fora da pasta de trabalho."
                        % m.group(1)[:80])
        if RE_TIL.search(t):
            return "Bloqueado: ~ (pasta do usuário) fica fora da pasta de trabalho."
        if RE_PONTOS.search(t):
            return "Bloqueado: '..' sobe para fora da pasta de trabalho."
        return None

    def analisar_comando(self, cmd: str) -> str | None:
        cmd = cmd or ""
        segmentos = [s.strip() for s in re.split(r"[;\n|]|&&|\|\||(?<![<>0-9])&(?!&)", cmd) if s.strip()]
        usa_rede = bool(RE_URL.search(cmd))
        for seg in segmentos:
            seg_l = seg.lstrip("&. ('\"").lower()
            prog = re.split(r"[\s'\"(]", seg_l, 1)[0]
            prog_nome = re.sub(r"\.(exe|cmd|bat|com|ps1)$", "", prog.replace("\\", "/").rsplit("/", 1)[-1])
            if prog_nome in PROGRAMAS_PROIBIDOS:
                return "Bloqueado: %s (%s) não é permitido ao agente." % (PROGRAMAS_PROIBIDOS[prog_nome], prog_nome)
            if usa_rede and RE_URL.search(seg) and prog_nome not in ("vox", "echo", "write-output", "write-host"):
                return ("Bloqueado: acesso à internet só pelo `vox baixar` (imagens) e `vox print` "
                        "(print de pagina); para ler uma pagina use a ferramenta WebFetch.")
            if RE_APAGAR.search(seg) and PROTEGIDOS.search(seg):
                return ("Bloqueado: não apague a entrada, as versões entregues nem a pasta inteira. "
                        "Para refazer, gere uma versão nova.")
        motivo = self.analisar_texto(cmd, comando=True)
        if motivo:
            return motivo
        # scripts da pasta que o comando roda: o conteudo passa pela mesma analise
        for tok in re.findall(r"[^\s'\"`;|&<>()]+", cmd):
            if tok.lower().endswith(EXT_SCRIPT) and self.dentro(tok):
                p = (self.trab / tok) if not Path(tok).is_absolute() else Path(tok)
                if p.exists() and p.is_file():
                    try:
                        conteudo = p.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
                    m = self.analisar_texto(conteudo, comando=False)
                    if m:
                        return "%s (no script %s)" % (m, tok)
        return None

    # -------------------------------------------------------------- url --
    @staticmethod
    def url_permitida(url: str) -> str | None:
        try:
            u = urlparse(url or "")
        except ValueError:
            return "Bloqueado: endereço inválido."
        if u.scheme not in ("http", "https"):
            return "Bloqueado: só endereços http/https."
        host = (u.hostname or "").lower()
        if not host or host == "localhost" or host.endswith((".local", ".localhost", ".internal", ".lan", ".home")):
            return "Bloqueado: endereço interno."
        try:
            ip = ipaddress.ip_address(host.strip("[]"))
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast \
                    or ip.is_unspecified:
                return "Bloqueado: endereço interno."
        except ValueError:
            pass
        return None

    # ---------------------------------------------------------- decidir --
    def avaliar(self, nome: str, entrada: dict) -> str | None:
        entrada = entrada or {}
        base = nome.split("(", 1)[0]
        if base.startswith("mcp__"):
            return "Bloqueado: o agente de edição não usa ferramentas externas."
        if base in ARQUIVO_LEITURA or base in ARQUIVO_ESCRITA:
            for campo in CAMPOS_CAMINHO:
                c = entrada.get(campo)
                if c and not self.dentro(str(c)):
                    return ("Bloqueado: %s fica fora da pasta de trabalho do projeto; o agente só lê e "
                            "grava dentro dela." % str(c)[:120])
            for campo in ("pattern", "glob"):
                c = entrada.get(campo)
                if base in ("Glob", "Grep") and c and (Path(c).is_absolute() or PureWindowsPath(c).anchor
                                                       or ".." in str(c) or str(c).startswith("~")):
                    return "Bloqueado: o padrão de busca sai da pasta de trabalho."
            if base in ARQUIVO_ESCRITA:
                alvo = entrada.get("file_path") or entrada.get("notebook_path") or ""
                if self._em_claude(alvo):
                    return "Bloqueado: .claude/ guarda as skills e a configuração do agente; é só leitura."
                textos = [entrada.get("content"), entrada.get("new_string"), entrada.get("new_source")]
                textos += [e.get("new_string") for e in entrada.get("edits") or [] if isinstance(e, dict)]
                for t in textos:
                    if t:
                        m = self.analisar_texto(str(t), comando=False)
                        if m:
                            return m
            return None
        if base in COMANDO:
            if entrada.get("run_in_background"):
                return ("Bloqueado: não rode em segundo plano. A rodada termina quando você responde à "
                        "pessoa e tudo o que ainda estiver rodando é encerrado. Rode em primeiro plano, com "
                        "timeout grande (ate 3600000 ms): o render com o recorte da pessoa leva ~15 min.")
            return self.analisar_comando(str(entrada.get("command") or ""))
        if base == "WebFetch":
            return self.url_permitida(str(entrada.get("url") or ""))
        if base in LIVRES:
            return None
        return "Bloqueado: a ferramenta %s não faz parte do kit do agente." % base


def fazer_hook(trabalho: Path, executaveis: list[Path] | None = None, registrar=None):
    """Hook PreToolUse. `registrar(nome, entrada, motivo_ou_None)` recebe cada
    decisao (para o log da rodada e para os testes de seguranca)."""
    cerca = Cerca(trabalho, executaveis)

    async def hook(input_data, tool_use_id, context):
        nome = input_data.get("tool_name", "")
        entrada = input_data.get("tool_input") or {}
        evento = input_data.get("hook_event_name", "PreToolUse")
        try:
            motivo = cerca.avaliar(nome, entrada)
        except Exception as e:  # erro na cerca = negar, nunca deixar passar
            motivo = "Bloqueado: a cerca não conseguiu analisar o pedido (%s)." % type(e).__name__
        if registrar:
            registrar(nome, entrada, motivo)
        return _negar(evento, motivo) if motivo else {}

    hook.cerca = cerca
    return hook


def chave_no_ambiente(chave: str) -> dict:
    """So a chave vai para o processo do agente; nunca para arquivo."""
    return {"ANTHROPIC_API_KEY": chave}
