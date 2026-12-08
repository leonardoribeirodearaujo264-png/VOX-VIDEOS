"""Uma rodada do "Editar com IA": o agente independente, na pasta do projeto.

Desde 12/10/2026 o agente NAO usa as ferramentas do app (modelos prontos,
layout automatico, tela dividida). Ele trabalha como um editor no terminal:
dentro de `<projeto>/_agente/trabalho/` le a transcricao, escreve o plano e
os scripts, chama o kit `vox` (FFmpeg, legenda, Remotion, recorte, print,
download seguro), renderiza, OLHA os quadros que gerou, corrige e entrega
uma versao em `versoes/vN/`. As ferramentas do app ficam para a edicao
manual ("Ajustar a mao").

Esta ponte:
  * prepara a pasta (video, transcricao -- transcreve se faltar --, skills);
  * abre o Claude Agent SDK com a chave de API do cliente, `cwd` na pasta,
    PowerShell + Read/Write/Edit/Glob/Grep + WebSearch/WebFetch + Skill +
    ajudantes, ambiente MINIMO e PATH so com os programas do VOX;
  * passa cada ferramenta pela cerca (agente/guarda.py);
  * le `eventos.jsonl` e `previas/` ao vivo e manda para a tela;
  * vigia tempo e disco da rodada; Parar mata a arvore inteira de processos.

Eventos SSE para a tela: `rodada`, `pensando`, `texto`, `etapa`, `passo`,
`quadro`, `previa`, `versao`, `resultados`, `asset`, `motion`, `pergunta`,
`aviso`, `erro`, `cancelado`, `custo`/`fim`.
"""

from __future__ import annotations

import asyncio
import collections
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import caminhos
import locais

from agente import custo as _custo, guarda, trabalho
from agente import sem_janela as _sem_janela

# O SDK espera a CLI iniciar por CLAUDE_CODE_STREAM_CLOSE_TIMEOUT (ms, minimo
# 60 s), lido do ambiente DO VOX. Medido em 12/10/2026: com uma transcricao e
# a trilha de rosto ocupando a CPU (i5-3470), a CLI levou mais de 60 s para
# responder e a rodada morria com "Control request timeout: initialize".
os.environ.setdefault("CLAUDE_CODE_STREAM_CLOSE_TIMEOUT", "300000")

NOME_TELA = "Editar com IA"
SESSAO_QUENTE_MIN = 55          # retomar a conversa inteira so com o cache de 1 h ainda valendo
PASTA_AGENTE = caminhos.RAIZ / "_agente"          # skills, prompt, kit, estilos
KIT = PASTA_AGENTE / "kit"
MAX_TURNOS = 250
TIMEOUT_PERGUNTA_S = 600
INTERVALO_VIGIA_S = 1.0

# rodadas vivas, por projeto: cancelar e responder chegam por OUTRA conexao
_ATIVAS: dict[str, "Rodada"] = {}

FERRAMENTAS = ["PowerShell", "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "WebSearch",
               "WebFetch", "Skill", "Task", "Agent", "TodoWrite", "AskUserQuestion", "ToolSearch",
               "BashOutput", "KillShell"]
# Bash fica de fora: com Git Bash instalado viriam rm/curl/ssh do MSYS; o
# PowerShell existe em todo Windows e e o que a cerca conhece.
BLOQUEADAS = ["Bash", "NotebookEdit", "CronCreate", "CronDelete", "CronList", "EnterWorktree",
              "ExitWorktree", "ListAgents", "SendMessage", "ScheduleWakeup", "Workflow", "ReportFindings",
              "Monitor", "RemoteTrigger", "PushNotification"]

ROTULOS = {
    "WebSearch": "pesquisando na internet", "WebFetch": "lendo uma pagina",
    "Read": "lendo", "Write": "escrevendo", "Edit": "ajustando", "MultiEdit": "ajustando",
    "Glob": "procurando arquivos", "Grep": "procurando no texto", "PowerShell": "rodando",
    "Task": "chamando um ajudante", "Agent": "chamando um ajudante",
    "AskUserQuestion": "perguntando para voce", "TodoWrite": "organizando as etapas",
    "Skill": "lendo uma skill", "ToolSearch": "escolhendo a ferramenta",
}


class SemChave(RuntimeError):
    pass


# ============================================================ ambiente =====
def limite_tempo_s(duracao_video: float) -> int:
    """Teto de uma rodada: 20 min + 6x a duracao do video, no maximo 2 h.
    35 s -> 23,5 min; 5 min -> 50 min."""
    return int(min(7200, 1200 + 6 * max(0.0, float(duracao_video or 0))))


def executaveis() -> list[Path]:
    """Os programas do VOX que o agente pode EXECUTAR (por nome, pelo PATH, ou
    pelo caminho completo)."""
    out = [KIT / "vox.cmd", Path(sys.executable).with_name("python.exe")]
    try:
        out += [Path(caminhos.ffmpeg_exe()), Path(caminhos.ffprobe_exe())]
    except Exception:  # sem ffmpeg o kit avisa ao rodar; a lista so fica menor
        pass
    return [p for p in out if p.exists()]


def _pasta_powershell() -> Path:
    raiz = Path(os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows")
    return raiz / "System32" / "WindowsPowerShell" / "v1.0"


def ambiente(trab: Path, chave: str, cache_1h: bool = False) -> dict:
    """O ambiente INTEIRO do processo do agente (e de tudo que ele abrir).

    Nada do ambiente do VOX vai junto: sem USERPROFILE/APPDATA/LOCALAPPDATA
    reais, sem o PATH do sistema. TEMP fica dentro da pasta de trabalho, e a
    "casa" do processo e a pasta de configuracao do agente na base."""
    sysroot = os.environ.get("SystemRoot") or r"C:\Windows"
    casa = pasta_config() / "casa"
    casa.mkdir(parents=True, exist_ok=True)
    tmp = trab / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    caminhos_exe = []
    for p in [KIT, Path(sys.executable).parent]:
        caminhos_exe.append(str(p))
    try:
        caminhos_exe.append(str(Path(caminhos.ffmpeg_exe()).parent))
    except Exception:
        pass
    caminhos_exe.append(str(_pasta_powershell()))
    env = {
        **guarda.chave_no_ambiente(chave),
        "PATH": os.pathsep.join(dict.fromkeys(caminhos_exe)),
        "PATHEXT": ".COM;.EXE;.BAT;.CMD",
        "SystemRoot": sysroot, "windir": sysroot, "SystemDrive": sysroot[:2],
        "ComSpec": str(Path(sysroot) / "System32" / "cmd.exe"),
        "PSModulePath": str(_pasta_powershell() / "Modules"),
        "TEMP": str(tmp), "TMP": str(tmp),
        "USERPROFILE": str(casa), "HOME": str(casa), "HOMEDRIVE": str(casa)[:2], "HOMEPATH": str(casa)[2:],
        "APPDATA": str(casa / "AppData" / "Roaming"), "LOCALAPPDATA": str(casa / "AppData" / "Local"),
        "NUMBER_OF_PROCESSORS": os.environ.get("NUMBER_OF_PROCESSORS", "4"),
        "PROCESSOR_ARCHITECTURE": os.environ.get("PROCESSOR_ARCHITECTURE", "AMD64"),
        "OS": "Windows_NT",
        "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
        "VOX_TRABALHO": str(trab), "VOX_RAIZ": str(caminhos.RAIZ), "VOX_DIR_BASE": str(locais.BASE),
        "CLAUDE_CONFIG_DIR": str(pasta_config()),
        "CLAUDE_CODE_USE_POWERSHELL_TOOL": "1",
        # render com recorte da pessoa passa de 10 min (o maximo padrao); em
        # segundo plano ele morreria no fim da rodada (12/10/2026)
        "BASH_DEFAULT_TIMEOUT_MS": "1800000", "BASH_MAX_TIMEOUT_MS": "3600000",
        "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CODE_ENTRYPOINT": "sdk-py",
    }
    if cache_1h:
        # Existe na CLI empacotada (conferido em 12/10/2026 com grep no
        # claude.exe: ENABLE_PROMPT_CACHING_1H; padrao com chave de API = 5 min).
        # Escrever no cache de 1 h custa 2x a entrada (5 min: 1,25x), mas a
        # rodada seguinte que RETOMA a conversa le os ~150 mil tokens a 0,1x em
        # vez de reescreve-los -- os ajustes vinham com mais de 5 min de
        # intervalo e pagavam a reescrita inteira. So vale para rodada que
        # sera retomada (Opus/conversa); ajuste leve abre sessao nova e fica
        # nos 5 min.
        env["ENABLE_PROMPT_CACHING_1H"] = "1"
    return env


class GrupoDeProcessos:
    """Job Object do Windows com "matar ao fechar": todo processo que o agente
    abrir (e os que ESSES abrirem) fica preso nele, inclusive o neto que vira
    orfao quando o processo do meio sai -- caso que o `taskkill /T` nao pega
    (render disparado em segundo plano sobreviveu ao fim da rodada em
    12/10/2026). Fora do Windows nao faz nada; vale o matar_arvore."""

    _KILL_ON_JOB_CLOSE = 0x2000
    _EXTENDED_LIMIT = 9

    def __init__(self):
        self.job = None
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.OpenProcess.restype = wintypes.HANDLE
        self._k = k
        job = k.CreateJobObjectW(None, None)
        if not job:
            raise OSError(ctypes.get_last_error(), "CreateJobObject falhou")

        class _Basica(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class _Io(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

        class _Estendida(ctypes.Structure):
            _fields_ = [("Basic", _Basica), ("Io", _Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = _Estendida()
        info.Basic.LimitFlags = self._KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(wintypes.HANDLE(job), self._EXTENDED_LIMIT, ctypes.byref(info),
                                         ctypes.sizeof(info)):
            err = ctypes.get_last_error()
            k.CloseHandle(wintypes.HANDLE(job))
            raise OSError(err, "SetInformationJobObject falhou")
        self.job = job

    def prender(self, pid: int) -> bool:
        if not self.job or not pid:
            return False
        from ctypes import wintypes
        h = self._k.OpenProcess(0x0100 | 0x0001, False, int(pid))     # SET_QUOTA | TERMINATE
        if not h:
            return False
        try:
            return bool(self._k.AssignProcessToJobObject(wintypes.HANDLE(self.job), wintypes.HANDLE(h)))
        finally:
            self._k.CloseHandle(wintypes.HANDLE(h))

    def matar(self) -> None:
        if not self.job:
            return
        from ctypes import wintypes
        self._k.TerminateJobObject(wintypes.HANDLE(self.job), 1)
        self._k.CloseHandle(wintypes.HANDLE(self.job))
        self.job = None


def matar_arvore(pid: int) -> None:
    """Mata o processo e TODOS os filhos (ffmpeg, python, Remotion...)."""
    if not pid:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=_sem_janela.SEM_JANELA, timeout=30)
    else:
        try:
            os.killpg(os.getpgid(pid), 9)
        except OSError:
            pass


# ============================================================== estado =====
def estado() -> dict:
    """Para a tela decidir o que mostrar ANTES de qualquer rodada."""
    import cofre
    try:
        from claude_agent_sdk import __version__ as v
    except Exception:
        return {"pronto": False, "motivo": "O motor do %s não está instalado neste "
                                            "computador. Reinstale o VOX Videos." % NOME_TELA,
                "codigo": "sem_sdk"}
    tem = bool(cofre.chave())
    return {"pronto": tem, "sdk": v, "modelo": _custo.MODELO_PRINCIPAL,
            "teto_usd": _custo.TETO_PADRAO_USD,
            "motivo": None if tem else "Falta a chave de API. Abra a Configuração "
                                        "(engrenagem) e cole a sua chave.",
            "codigo": None if tem else "sem_chave",
            "skills": [s.name for s in _skills()]}


def _skills() -> list[Path]:
    p = PASTA_AGENTE / ".claude" / "skills"
    return sorted(x for x in p.iterdir() if (x / "SKILL.md").exists()) if p.exists() else []


def pasta_config() -> Path:
    """Sessoes e cache do processo do agente: na base da pessoa, nunca em ~/.claude."""
    p = locais.DADOS / "agente"
    p.mkdir(parents=True, exist_ok=True)
    return p


def copiar_skills(trab: Path) -> list[str]:
    """As skills e o guia vao para <trabalho>/.claude/skills a cada rodada (a
    cerca deixa o agente LER ali, nunca gravar). Copia fresca: uma versao
    nova do VOX troca as skills de todos os projetos."""
    destino = trab / ".claude" / "skills"
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    nomes = []
    for s in _skills():
        shutil.copytree(s, destino / s.name)
        nomes.append(s.name)
    return nomes


def sistema(trab: Path) -> str:
    base = PASTA_AGENTE / "PROMPT-EDITOR.md"
    texto = base.read_text(encoding="utf-8") if base.exists() else ""
    pj = {}
    try:
        pj = json.loads((trab / "entrada" / "projeto.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    vs = trabalho.versoes(trab)
    try:
        import remotion
        motion = "ativado" if remotion.disponivel() else "NAO instalado (use imagens/cards feitos em Python)"
    except Exception:
        motion = "indisponivel"
    return (texto + "\n\n## Este projeto (agora)\n"
            "- pasta de trabalho: a pasta atual (use caminhos RELATIVOS)\n"
            "- video: entrada/%s, %.1f s, %sx%s, formato %s\n"
            "- transcricao: %s\n"
            "- versoes ja entregues: %s\n"
            "- motion graphics (Remotion): %s\n"
            "- data de hoje: %s\n"
            % (Path(pj.get("fonte") or "video").name, float(pj.get("duracao") or 0),
               pj.get("largura"), pj.get("altura"), pj.get("formato") or "9:16",
               "entrada/transcricao.json (palavras com tempo)" if pj.get("transcrito") else "AUSENTE",
               ", ".join(v["versao"] for v in vs) or "nenhuma", motion,
               datetime.now().strftime("%d/%m/%Y")))


# ================================================================ rodada ====
class Rodada:
    def __init__(self, pid: str, pasta: Path, ctx: dict, pedido: str,
                 teto_usd: float | None, modelo: str | None, versao_atual: str | None = None):
        self.id = uuid.uuid4().hex[:12]
        self.pid, self.pasta, self.ctx, self.pedido = pid, Path(pasta), ctx, pedido
        self.versao_atual = versao_atual
        # stderr do motor: antes ia para o lixo e a queda aparecia so como
        # "exit code 1 ... Check stderr output for details" (12/10/2026)
        self.stderr = collections.deque(maxlen=300)
        self.teto = float(teto_usd or _custo.TETO_PADRAO_USD)
        self.modelo_pedido = modelo          # a tela pode escolher; senao, rotear() escolhe
        self.modelo = modelo or _custo.MODELO_PRINCIPAL
        self.leve = False                    # ajuste simples: sessao nova com resumo
        self.com_resumo = False              # sessao nova + resumo (ajuste leve ou conversa fria)
        self.motivo_rota = ""
        self.fila: asyncio.Queue = asyncio.Queue()
        self.cancelada = False
        self.motivo_parada: str | None = None
        self.client = None
        self.pergunta: asyncio.Future | None = None
        self.inicio = time.time()
        self.trab: Path | None = None
        self.pids: list[int] = []
        # pids que NAO entraram no Job Object: so estes precisam de taskkill
        # (o Job mata o resto, netos inclusive). Medido em 14/10/2026: taskkill
        # leva ~0,2 s por pid, mesmo morto; um por um, e duas vezes, o Parar
        # demorava dezenas de segundos numa rodada longa.
        self.pids_fora: list[int] = []
        self._pids_mortos: set[int] = set()
        # recados que a pessoa mandou NO MEIO da rodada: entram no proximo
        # passo (hook PostToolUse) ou, se a rodada acabar antes, viram a
        # proxima mensagem da mesma conversa
        self.pendentes: list[str] = []
        self.registro: list[dict] = []
        self.versoes_novas: list[str] = []
        self._nome_da_chamada: dict[str, str] = {}
        self._tarefa: asyncio.Task | None = None
        self._pos_eventos = 0
        self._previas_vistas: set[str] = set()
        self.anexos: list[str] = []
        self.grupo: GrupoDeProcessos | None = None
        self.sessao_retomada: str | None = None
        self.acumulado_antes = 0.0
        self.vistos: list[dict] = []          # eventos desta rodada (para quem reconecta)
        self.ouvintes: list[asyncio.Queue] = []
        self.tarefas: list[asyncio.Task] = []

    def emitir(self, ev: dict) -> None:
        self.fila.put_nowait(ev)

    # ----------------------------------------------------------- sessao --
    def _arq_sessao(self) -> Path:
        return self.pasta / "agente" / "sessao_trabalho.json"

    def _sessao_anterior(self) -> str | None:
        try:
            sid = json.loads(self._arq_sessao().read_text(encoding="utf-8")).get("session_id") or None
        except (OSError, ValueError):
            return None
        if not sid:
            return None
        if not any(pasta_config().glob("projects/*/%s.jsonl" % sid)):
            try:
                self._arq_sessao().unlink()
            except OSError:
                pass
            return None
        return sid

    def _guardar_sessao(self, sid: str | None, acumulado: float | None = None) -> None:
        if sid:
            self._arq_sessao().parent.mkdir(parents=True, exist_ok=True)
            self._arq_sessao().write_text(json.dumps(
                {"session_id": sid, "custo_acumulado_usd": acumulado,
                 "em": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")

    def _acumulado_anterior(self, sid: str | None) -> float:
        """O SDK devolve o custo ACUMULADO da conversa retomada (medido em
        12/10/2026: o 1o ajuste veio com US$ 1,25 = 0,76 da edicao + 0,49 dele).
        Guardamos o acumulado para mostrar e somar so o desta rodada."""
        if not sid:
            return 0.0
        try:
            d = json.loads(self._arq_sessao().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0.0
        if d.get("session_id") != sid:
            return 0.0
        return float(d.get("custo_acumulado_usd") or 0.0)

    # -------------------------------------------------------- permissao --
    async def _pode_usar(self, nome: str, entrada: dict, contexto):
        """A cerca (hook) ja decidiu antes; aqui so a pergunta a pessoa."""
        from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny
        if nome == "AskUserQuestion":
            respostas = await self._perguntar(entrada)
            if respostas is None:
                return PermissionResultDeny(message="a pessoa nao respondeu; siga com a opcao mais "
                                                    "segura e diga o que assumiu")
            return PermissionResultAllow(updated_input={**entrada, "answers": respostas})
        if nome in FERRAMENTAS:
            return PermissionResultAllow()
        return PermissionResultDeny(message="O %s nao usa %s." % (NOME_TELA, nome))

    async def _perguntar(self, entrada: dict) -> dict | None:
        self.pergunta = self.loop.create_future()
        self.emitir({"tipo": "pergunta", "rodada": self.id, "perguntas": entrada.get("questions") or []})
        try:
            return await asyncio.wait_for(self.pergunta, TIMEOUT_PERGUNTA_S)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            return None
        finally:
            self.pergunta = None

    def responder(self, respostas: dict) -> bool:
        f = self.pergunta
        if f is None or f.done():
            return False
        self.loop.call_soon_threadsafe(f.set_result, respostas)
        return True

    # ------------------------------------------------------------ opcoes --
    def _registrar(self, nome, entrada, motivo):
        self.registro.append({"ferramenta": nome, "negado": motivo})
        if motivo:
            self.emitir({"tipo": "bloqueado", "ferramenta": nome, "texto": motivo})

    def _opcoes(self, chave: str):
        from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher
        hook = guarda.fazer_hook(self.trab, executaveis(), self._registrar)
        agentes = {
            "pesquisador": AgentDefinition(
                description="Pesquisa na internet noticias e imagens para o video: confere a "
                            "pagina, devolve titulo, veiculo, data e URL reais.",
                prompt=(PASTA_AGENTE / "PESQUISADOR.md").read_text(encoding="utf-8")
                if (PASTA_AGENTE / "PESQUISADOR.md").exists() else
                "Voce pesquisa na internet para um editor de video. Responda em portugues, curto, "
                "com fonte real de cada item. Nunca invente manchete.",
                tools=["WebSearch", "WebFetch"], model="sonnet", maxTurns=15),
        }
        return ClaudeAgentOptions(
            max_buffer_size=8_000_000,
            system_prompt=sistema(self.trab),
            model=self.modelo,
            # AskUserQuestion fica FORA da lista de aprovadas: so assim ela cai no
            # can_use_tool e a pergunta chega a tela (aprovada direto, o agente
            # seguiria sem resposta)
            allowed_tools=[f for f in FERRAMENTAS if f != "AskUserQuestion"],
            disallowed_tools=BLOQUEADAS,
            permission_mode="default",
            can_use_tool=self._pode_usar,
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[hook])],
                   "PostToolUse": [HookMatcher(matcher=None, hooks=[self._entregar_recados])],
                   "PostToolUseFailure": [HookMatcher(matcher=None, hooks=[self._entregar_recados])]},
            cwd=self.trab,
            setting_sources=["project"],
            skills="all",
            agents=agentes,
            env=ambiente(self.trab, chave, cache_1h=not self.leve),
            max_turns=MAX_TURNOS,
            # o teto do SDK vale por rodada (o processo comeca em "usado 0",
            # visto no registro da conversa em 12/10/2026)
            max_budget_usd=self.teto,
            include_partial_messages=True,
            resume=self.sessao_retomada,
            stderr=self._guardar_stderr,
        )

    def _guardar_stderr(self, linha: str) -> None:
        """Cada linha do stderr do motor: memoria (para classificar o erro) e
        `agente/motor_stderr.log` do projeto (para diagnostico)."""
        linha = (linha or "").rstrip()
        if not linha:
            return
        self.stderr.append(linha)
        try:
            f = self.pasta / "agente" / "motor_stderr.log"
            f.parent.mkdir(parents=True, exist_ok=True)
            with f.open("a", encoding="utf-8") as fh:
                fh.write("%s %s\n" % (datetime.now().isoformat(timespec="seconds"), linha[:2000]))
        except OSError:
            pass

    # ------------------------------------------------------------ vigia --
    async def _vigiar(self) -> None:
        """Eventos do kit e previas ao vivo; teto de tempo e de disco."""
        limite = limite_tempo_s(self._duracao)
        ultimo_disco = 0.0
        while True:
            await asyncio.sleep(INTERVALO_VIGIA_S)
            self._escoar_eventos()
            agora = time.time()
            if agora - self.inicio > limite and not self.cancelada:
                self.motivo_parada = ("Parei: a rodada passou do tempo máximo (%d min). As versões já "
                                      "entregues ficam; peça o resto em outra rodada." % (limite // 60))
                await self.cancelar(motivo=self.motivo_parada)
                return
            if agora - ultimo_disco > 10:
                ultimo_disco = agora
                mb = await asyncio.to_thread(trabalho.tamanho_mb, self.trab)
                if mb > trabalho.LIMITE_DISCO_MB and not self.cancelada:
                    self.motivo_parada = ("Parei: a pasta de trabalho passou de %d MB. Apague prévias antigas "
                                          "ou versões que não quer mais." % trabalho.LIMITE_DISCO_MB)
                    await self.cancelar(motivo=self.motivo_parada)
                    return

    def _escoar_eventos(self) -> None:
        evs, self._pos_eventos = trabalho.eventos(self.trab, self._pos_eventos)
        for e in evs:
            tipo = e.get("tipo") or "passo"
            ev = {k: v for k, v in e.items() if k not in ("tipo",)}
            if tipo == "versao" and ev.get("versao"):
                self.versoes_novas.append(ev["versao"])
                ev["versoes"] = trabalho.versoes(self.trab)
            self.emitir({"tipo": tipo, **ev})

    # ------------------------------------------------------------- rodar --
    async def rodar(self) -> None:
        import cofre
        self.loop = asyncio.get_running_loop()
        self._tarefa = asyncio.current_task()
        resultado = None
        vigia = None
        try:
            chave = cofre.chave()
            if not chave:
                raise SemChave("Falta a chave de API. Abra a Configuração (engrenagem) e cole a sua "
                               "chave da Anthropic.")
            self.emitir({"tipo": "rodada", "id": self.id, "modo": "trabalho"})
            await self._preparar()
            _, self._pos_eventos = trabalho.eventos(self.trab, 0)     # so o que vier desta rodada
            if self._pos_eventos == 0 and (self.trab / "eventos.jsonl").exists():
                self._pos_eventos = (self.trab / "eventos.jsonl").stat().st_size
            from claude_agent_sdk import ClaudeSDKClient
            self._rotear()
            env = ambiente(self.trab, chave, cache_1h=not self.leve)
            try:
                self.grupo = GrupoDeProcessos()
            except OSError as e:          # sem Job Object: fica o taskkill /T (avisado no registro)
                self.registro.append({"grupo": str(e)})
                self.grupo = None
            _sem_janela.RODADA.set((env, self._ao_abrir))
            self.client = ClaudeSDKClient(self._opcoes(chave))
            await self.client.connect()
            vigia = asyncio.ensure_future(self._vigiar())
            self.emitir({"tipo": "pensando", "rotulo": "lendo o pedido"})
            await self.client.query(self._prompt())
            async for m in self.client.receive_response():
                resultado = self._traduzir(m) or resultado
                if self.cancelada:
                    break
            # Retomada com um aviso pendente na fila do motor (ex.: comando que
            # morreu no fim da rodada anterior): ele responde ao aviso com um
            # resultado de 0 turnos ANTES do pedido. Visto em 12/10/2026: a
            # rodada acabava em 34 s sem fazer nada. Lemos a resposta de verdade.
            if resultado is not None and not resultado.num_turns and not self.cancelada:
                vazio = resultado
                it = self.client.receive_response().__aiter__()
                try:
                    # se nada mais vier em 2 min, o vazio era o resultado mesmo
                    m = await asyncio.wait_for(it.__anext__(), 120)
                    resultado = self._traduzir(m) or None
                    async for m in it:
                        resultado = self._traduzir(m) or resultado
                        if self.cancelada:
                            break
                except (asyncio.TimeoutError, StopAsyncIteration):
                    resultado = resultado or vazio
                resultado = resultado or vazio
            # recado que chegou depois do ultimo passo: vira a proxima
            # mensagem da MESMA conversa (o editor sabe tudo o que ja fez)
            while self.pendentes and not self.cancelada:
                textos, self.pendentes = self.pendentes, []
                self.emitir({"tipo": "pensando", "rotulo": "lendo o seu recado"})
                await self.client.query(texto_recado(textos, no_fim=True))
                async for m in self.client.receive_response():
                    resultado = self._traduzir(m) or resultado
                    if self.cancelada:
                        break
        except asyncio.CancelledError:
            if not self.cancelada:
                raise
        except SemChave as e:
            self.emitir({"tipo": "erro", "texto": str(e), "acao": "Configuracao > chave de API",
                         "codigo": "sem_chave"})
        except Exception as e:  # tudo vira mensagem na tela, nunca silencio
            self.emitir({"tipo": "erro", **_traduzir_excecao(e, "\n".join(self.stderr))})
        finally:
            if vigia is not None:
                vigia.cancel()
            await self._fechar(resultado)

    async def _preparar(self) -> None:
        self.emitir({"tipo": "pensando", "rotulo": "preparando a pasta de trabalho"})
        projeto = self.ctx["projeto"]()
        tr = self.pasta / "captions" / "transcript.json"
        if not tr.exists():
            self.emitir({"tipo": "passo", "texto": "transcrevendo o video (so na primeira vez)"})
            await asyncio.to_thread(self.ctx["transcrever"])
            projeto = self.ctx["projeto"]()
        self.trab = await asyncio.to_thread(trabalho.preparar, self.pasta, projeto)
        await asyncio.to_thread(copiar_skills, self.trab)
        for a in self.anexos:            # imagens que a pessoa arrastou para o chat
            origem = self.pasta / "midia" / a
            if origem.is_file():
                await asyncio.to_thread(shutil.copy2, origem, self.trab / "assets" / a)
        self._duracao = float((projeto.get("video") or {}).get("duracao") or 0)

    def _rotear(self) -> None:
        """Modelo e contexto da rodada (custo.rotear). Ajuste leve: Sonnet e
        sessao NOVA (sem retomar ~150 mil tokens de conversa; o resumo vai no
        pedido) -- acumulado 0, e a sessao nova passa a ser a guardada, para a
        proxima rodada retomar ESTA (que ja tem o resumo e o ajuste). O resto
        retoma a conversa guardada."""
        tem_versao = bool(trabalho.versoes(self.trab)) if self.trab is not None else False
        rota = _custo.rotear(self.pedido, tem_versao, self.modelo_pedido)
        self.modelo, self.leve, self.motivo_rota = rota["modelo"], rota["leve"], rota["motivo"]
        if eh_continuar(self.pedido):
            # "Continuar" (botao depois de uma queda): RETOMA a conversa que
            # caiu -- ela sabe o que ja ficou pronto e qual comando parou
            self.modelo = self.modelo_pedido or _custo.MODELO_PRINCIPAL
            self.leve, self.motivo_rota = False, "continuar de onde parou"
        self.com_resumo = self.leve
        if self.leve:
            self.sessao_retomada, self.acumulado_antes = None, 0.0
            return
        sid = self._sessao_anterior()
        if sid and not self._sessao_quente():
            # Voltar depois de um tempo (outro projeto, "Ajustar a mao", app
            # fechado): o cache do modelo ja esfriou e retomar regravaria a
            # conversa inteira. Sessao nova com o resumo curto -- mesmo contexto
            # para a pessoa, sem pagar ~150 mil tokens de novo (12/10/2026).
            sid, self.com_resumo = None, True
        self.sessao_retomada = sid
        self.acumulado_antes = self._acumulado_anterior(sid)

    def _sessao_quente(self) -> bool:
        """A ultima rodada desta conversa terminou ha menos de SESSAO_QUENTE_MIN
        minutos (o cache de 1 h ainda vale e retomar sai barato)."""
        try:
            em = json.loads(self._arq_sessao().read_text(encoding="utf-8")).get("em")
            return (datetime.now() - datetime.fromisoformat(em)).total_seconds() < SESSAO_QUENTE_MIN * 60
        except (OSError, ValueError, TypeError):
            return False

    def _prompt(self) -> str:
        p = PEDIDO_CONTINUAR if eh_continuar(self.pedido) else self.pedido
        if self.com_resumo and self.trab is not None:
            p = resumo_sessao_nova(self.trab, self.pasta, self.versao_atual) + "\n\n## Pedido agora\n" + p
        if self.anexos:
            p += "\n\n(a pessoa enviou estas imagens, ja em assets/: %s)" % ", ".join(self.anexos)
        if self.versao_atual:
            p +="\n\n(a pessoa esta vendo a versao %s no preview)" % self.versao_atual
        mao = versao_mao_mais_nova(self.trab) if self.trab is not None else None
        if mao and not (self.com_resumo and self.trab is not None):
            p += "\n\n" + _frase_mao(mao)          # com resumo, a frase ja vai nele
        return p

    async def _fechar(self, resultado) -> None:
        try:
            if self.client is not None:
                # parado: o processo ja foi morto, nao ha o que esperar
                await asyncio.wait_for(self.client.disconnect(), 2 if self.cancelada else 10)
        except Exception as e:  # o processo ja morreu ou nao respondeu: a arvore e morta abaixo
            self.registro.append({"fechar": type(e).__name__})
        await self._matar_tudo()                             # nada fica rodando depois da rodada
        _ATIVAS.pop(self.pid, None)
        if self.trab is not None:
            self._escoar_eventos()
        if self.cancelada:
            self.emitir({"tipo": "cancelado", "texto": self.motivo_parada or "Parado. As versões já "
                         "entregues ficaram.", "versoes": trabalho.versoes(self.trab) if self.trab else []})
        uso = None
        if resultado is not None:
            total = float(resultado.total_cost_usd or 0.0)
            anterior = self.acumulado_antes if resultado.session_id == self.sessao_retomada else 0.0
            custo = round(max(0.0, total - anterior), 6)
            linha = _custo.registrar(locais.DADOS / "uso.jsonl", resultado, custo=custo, modelo=self.modelo)
            uso = {"custo_usd": custo, "custo_acumulado_usd": round(total, 6),
                   "custo_brl": round(custo * _custo.DOLAR_EM_REAL, 2),
                   "tokens_entrada": linha["tokens_entrada"], "tokens_saida": linha["tokens_saida"],
                   "turnos": resultado.num_turns, "segundos": round(time.time() - self.inicio, 1),
                   "modelo": self.modelo,
                   "contexto": "sessao nova (resumo)" if self.com_resumo else "conversa retomada"}
            self._guardar_sessao(resultado.session_id, total)
            if resultado.subtype and resultado.subtype != "success":
                self.emitir({"tipo": "aviso", "texto": _motivo_parada(resultado)})
            elif not resultado.num_turns and not self.cancelada:
                # rodada que terminou sem o modelo agir: nunca em silencio
                self.emitir({"tipo": "aviso", "texto": "O editor terminou sem trabalhar (%s). Peça de novo; "
                             "se repetir, clique em \"nova conversa\"." % ((resultado.result or "")[:200]
                                                                         or resultado.stop_reason or "sem motivo")})
        self.emitir({"tipo": "fim", "uso": uso, "rodada": self.id, "versoes_novas": self.versoes_novas,
                     "versoes": trabalho.versoes(self.trab) if self.trab else []})
        self.emitir({"tipo": "__fim__"})

    # ---------------------------------------------------------- traducao --
    def _traduzir(self, m) -> Any:
        from claude_agent_sdk import (AssistantMessage, ResultMessage, StreamEvent, SystemMessage,
                                      TextBlock, ToolResultBlock, ToolUseBlock, UserMessage)
        if isinstance(m, StreamEvent):
            ev = m.event or {}
            if ev.get("type") == "content_block_delta":
                d = ev.get("delta") or {}
                if d.get("type") == "text_delta" and d.get("text") and not m.parent_tool_use_id:
                    self.emitir({"tipo": "texto", "delta": d["text"]})
            return None
        if isinstance(m, AssistantMessage):
            if getattr(m, "error", None):
                # erro da API dentro da resposta (o SDK nao levanta excecao)
                self.emitir({"tipo": "aviso", "texto": "O editor recebeu um erro do serviço: %s" % m.error})
            for b in m.content:
                if isinstance(b, ToolUseBlock):
                    self._nome_da_chamada[b.id] = b.name
                    self.emitir({"tipo": "etapa", "rotulo": _rotulo(b.name, b.input or {}, m.parent_tool_use_id),
                                 "ferramenta": b.name})
                elif isinstance(b, TextBlock) and m.parent_tool_use_id and b.text.strip():
                    self.emitir({"tipo": "etapa", "rotulo": "ajudante: " + b.text.strip()[:80]})
            return None
        if isinstance(m, UserMessage):
            if isinstance(m.content, list):
                for b in m.content:
                    if isinstance(b, ToolResultBlock) and b.is_error:
                        t = b.content if isinstance(b.content, str) else json.dumps(b.content)[:300]
                        if "Bloqueado:" in (t or ""):
                            continue                         # a cerca ja avisou (evento `bloqueado`)
                        self.emitir({"tipo": "etapa", "rotulo": "corrigindo: %s" % (t or "")[:140]})
            return None
        if isinstance(m, SystemMessage):
            if m.subtype == "init":
                self.emitir({"tipo": "pensando", "rotulo": "agente pronto"})
            return None
        if isinstance(m, ResultMessage):
            return m
        return None

    def _ao_abrir(self, pid: int) -> None:
        self.pids.append(pid)
        if self.grupo is None or not self.grupo.prender(pid):
            self.pids_fora.append(pid)
            if self.grupo is not None:
                self.registro.append({"grupo": "nao prendi o processo %s" % pid})

    async def _matar_tudo(self) -> None:
        """Job Object (pega ate neto orfao) e taskkill so no que ficou fora
        dele -- em paralelo, e cada pid uma vez so."""
        if self.grupo is not None:
            await asyncio.to_thread(self.grupo.matar)
        alvos = [p for p in self.pids_fora if p not in self._pids_mortos]
        self._pids_mortos.update(alvos)
        if alvos:
            await asyncio.gather(*(asyncio.to_thread(matar_arvore, p) for p in alvos))

    # ------------------------------------------------------------ recados --
    def mandar(self, texto: str) -> None:
        """A pessoa mandou uma mensagem com a rodada rodando."""
        self.pendentes.append(texto)
        self.emitir({"tipo": "recado", "texto": texto})

    async def _entregar_recados(self, input_data, tool_use_id, context):
        """Hook PostToolUse: entrega os recados ao editor entre um passo e
        outro, sem interromper o que ele esta fazendo. So na conversa
        principal (nunca dentro do pesquisador)."""
        if not self.pendentes or self.cancelada or input_data.get("agent_id"):
            return {}
        textos, self.pendentes = self.pendentes, []
        self.emitir({"tipo": "passo", "texto": "recado entregue ao editor"})
        return {"hookSpecificOutput": {
            "hookEventName": input_data.get("hook_event_name", "PostToolUse"),
            "additionalContext": texto_recado(textos)}}

    # ------------------------------------------------------------ cancelar --
    async def cancelar(self, motivo: str | None = None) -> None:
        """Parar = parar DE VERDADE: o processo do agente e tudo o que ele abriu
        (ffmpeg, python, Remotion) morrem. As versoes entregues ficam."""
        self.cancelada = True
        if motivo:
            self.motivo_parada = motivo
        self.emitir({"tipo": "pensando", "rotulo": "parando"})
        if self.pergunta is not None and not self.pergunta.done():
            self.pergunta.cancel()
        await self._matar_tudo()
        if self._tarefa is not None and not self._tarefa.done() and self._tarefa is not asyncio.current_task():
            self._tarefa.cancel()


def _rotulo(nome: str, entrada: dict, ajudante) -> str:
    rot = ROTULOS.get(nome, nome)
    if nome in ("PowerShell", "Bash"):
        cmd = str(entrada.get("command") or "").strip().splitlines()[0][:90] if entrada.get("command") else ""
        rot = entrada.get("description") or ("rodando: %s" % cmd)
    elif nome in ("Read", "Write", "Edit", "MultiEdit") and entrada.get("file_path"):
        rot = "%s %s" % (rot, Path(str(entrada["file_path"])).name)
    elif nome == "WebSearch" and entrada.get("query"):
        rot = "pesquisando: %s" % str(entrada["query"])[:70]
    elif nome == "WebFetch" and entrada.get("url"):
        rot = "lendo %s" % str(entrada["url"])[:70]
    elif nome == "Skill" and entrada.get("skill"):
        rot = "usando a skill %s" % entrada["skill"]
    elif nome in ("Task", "Agent"):
        rot = "chamando o %s" % entrada.get("subagent_type", "ajudante")
    return ("ajudante: " + rot) if ajudante else rot


def _motivo_parada(r) -> str:
    s = r.subtype or ""
    if "budget" in s:
        # sem valor aqui: o total do SDK e o da conversa inteira, nao o da rodada
        return ("Parei: a rodada chegou ao teto de gasto. As versões já entregues ficam; "
                "peça o resto em outra rodada ou suba o teto.")
    if "max_turns" in s:
        return "Parei: a rodada deu voltas demais. As versões já entregues ficam."
    if r.is_error:
        return "O agente terminou com erro: %s" % ((r.result or "")[:300] or s)
    return "Rodada terminou: %s" % s


# Rede de verdade (no texto do erro OU no stderr do motor)
_SINAIS_REDE = ("getaddrinfo", "enotfound", "econnreset", "econnrefused", "etimedout", "eai_again",
                "fetch failed", "network", "socket hang up", "unable to connect", "connection error",
                "certificate", "proxy")

# A queda que nao e rede nem chave: a pessoa retoma com Continuar
TEXTO_INTERROMPIDA = "A edição parou no meio. Clique em Continuar para retomar de onde parou."
PEDIDO_CONTINUAR = ("Continue de onde parou. Antes, confira o que já está pronto (assets/, previas/, "
                    "versoes/ e scripts/plano.json) e refaça só o passo que não terminou; não refaça "
                    "o que já existe.")


def texto_recado(textos: list[str], no_fim: bool = False) -> str:
    """Como o recado chega ao editor."""
    corpo = "\n".join("- " + t for t in textos)
    if no_fim:
        return ("A pessoa mandou isto enquanto voce trabalhava (chegou depois do ultimo passo):\n"
                + corpo + "\nFaca o que ela pediu, partindo do que voce ja entregou nesta conversa.")
    return ("MENSAGEM NOVA DA PESSOA, enviada agora, no meio da edicao:\n" + corpo +
            "\nLeve em conta a partir deste ponto. Se muda o que voce esta fazendo, ajuste o rumo "
            "(sem refazer o que ja serve); se e um pedido a mais, inclua antes de terminar. "
            "Diga em uma frase curta que recebeu.")


def eh_continuar(pedido: str) -> bool:
    return (pedido or "").strip().lower().rstrip(".!") in ("continuar", "continua", "continue")


def _traduzir_excecao(e: Exception, stderr: str = "") -> dict:
    nome = type(e).__name__
    t = str(e)
    baixo = (t + "\n" + (stderr or "")).lower()
    if "401" in t or "authentication" in baixo or "invalid x-api-key" in baixo or "api key" in baixo:
        return {"texto": "A chave de API foi recusada (inválida ou revogada).",
                "acao": "Confira a chave em Configuração e cole de novo.", "codigo": "chave_invalida"}
    if "402" in t or "credit" in baixo or "billing" in baixo:
        return {"texto": "A conta da API está sem crédito.",
                "acao": "Adicione crédito em console.anthropic.com", "codigo": "sem_credito"}
    if "429" in t or "rate" in baixo:
        return {"texto": "A API pediu para esperar (limite de uso).",
                "acao": "Tente de novo em um minuto.", "codigo": "limite"}
    if nome in ("CLINotFoundError",):
        return {"texto": "O motor do %s não foi encontrado. Reinstale o VOX Videos." % NOME_TELA,
                "codigo": "sem_sdk"}
    if any(s in baixo for s in _SINAIS_REDE):
        return {"texto": "Sem conexão com a internet.", "acao": "Confira a internet e a chave de API e "
                "clique em Continuar.", "codigo": "rede", "continuar": True}
    # o resto (motor caiu, processo saiu com erro, excecao interna): nada a ver
    # com internet ou chave. O detalhe tecnico fica no log do projeto.
    import logging
    logging.getLogger("vox").error("rodada do agente parou: %s: %s | stderr: %s", nome, t[:500],
                                   (stderr or "")[-2000:])
    return {"texto": TEXTO_INTERROMPIDA, "codigo": "interrompida", "continuar": True}


# ============================================================== entrada ====
def _sse(tipo: str, **dados) -> str:
    """Mesmo formato do resto do app: o tipo vai DENTRO do JSON (aovivo.fatiarSSE)."""
    return "data: %s\n\n" % json.dumps({"tipo": tipo, **dados}, ensure_ascii=False)


GUARDAR_NO_HISTORICO = {"plano", "passo", "quadro", "previa", "versao", "resultados", "asset", "motion", "bloqueado",
                        "aviso", "erro", "pergunta", "cancelado"}


async def _distribuir(r: "Rodada") -> None:
    """Le a fila da rodada, grava o historico e repassa cada evento a todos os
    ouvintes (as telas conectadas). Roda ate o `__fim__`, com ou sem tela:
    fechar a gaveta, recarregar a pagina ou a conexao cair NAO param o
    agente -- quem para e o botao Parar."""
    texto_acum = ""
    try:
        while True:
            ev = await r.fila.get()
            if ev.get("tipo") == "__fim__":
                break
            if ev["tipo"] == "texto":
                texto_acum += ev["delta"]
            elif ev["tipo"] in GUARDAR_NO_HISTORICO or ev["tipo"] == "fim":
                if texto_acum.strip():
                    historico_add(r.pasta, {"papel": "ia", "texto": texto_acum})
                    texto_acum = ""
                if ev["tipo"] == "fim":
                    historico_add(r.pasta, {"papel": "fim", "uso": ev.get("uso"),
                                            "versoes_novas": ev.get("versoes_novas")})
                else:
                    historico_add(r.pasta, {"papel": ev["tipo"],
                                            **{k: v for k, v in ev.items() if k not in ("tipo", "versoes")}})
            r.vistos.append(ev)
            for q in list(r.ouvintes):
                q.put_nowait(ev)
    finally:
        if texto_acum.strip():
            historico_add(r.pasta, {"papel": "ia", "texto": texto_acum})
        if _ATIVAS.get(r.pid) is r:
            _ATIVAS.pop(r.pid, None)
        for q in list(r.ouvintes):
            q.put_nowait({"tipo": "__fim__"})


async def _ouvir(r: "Rodada", desde_o_comeco: bool):
    """Gerador SSE de UM ouvinte. Sair (conexao caiu) so tira o ouvinte."""
    q: asyncio.Queue = asyncio.Queue()
    if desde_o_comeco:
        for ev in list(r.vistos):          # quem chega no meio ve o que ja aconteceu
            q.put_nowait(ev)
    r.ouvintes.append(q)
    try:
        while True:
            ev = await q.get()
            if ev.get("tipo") == "__fim__":
                break
            ev = dict(ev)
            tipo = ev.pop("tipo")
            yield _sse(tipo, **ev)
            if tipo == "fim":
                break
    finally:
        if q in r.ouvintes:
            r.ouvintes.remove(q)


async def correr(pid: str, pasta: Path, ctx: dict, pedido: str, teto_usd: float | None = None,
                 modelo: str | None = None, versao_atual: str | None = None,
                 anexos: list[str] | None = None):
    """Gerador SSE: UMA rodada, do pedido ao fim. `anexos`: imagens que a
    pessoa arrastou para o chat (em midia/ do projeto)."""
    if pid in _ATIVAS:
        yield _sse("erro", texto="Já há uma rodada do %s rodando neste projeto. Espere ou clique em "
                                 "Parar." % NOME_TELA)
        yield _sse("fim", uso=None, versoes=[])
        return
    r = Rodada(pid, pasta, ctx, pedido, teto_usd, modelo, versao_atual)
    r.anexos = [Path(a).name for a in (anexos or []) if (Path(pasta) / "midia" / Path(a).name).is_file()]
    _ATIVAS[pid] = r
    historico_add(pasta, {"papel": "eu", "texto": pedido})
    r.tarefas = [asyncio.ensure_future(r.rodar()), asyncio.ensure_future(_distribuir(r))]
    async for linha in _ouvir(r, desde_o_comeco=True):
        yield linha


async def acompanhar(pid: str):
    """Reconectar a uma rodada em andamento (a tela foi reaberta): primeiro o
    que ja aconteceu nesta rodada, depois ao vivo ate o fim."""
    r = _ATIVAS.get(pid)
    if r is None:
        yield _sse("fim", uso=None, versoes=[], sem_rodada=True)
        return
    yield _sse("reconectado", pedido=r.pedido, desde=round(time.time() - r.inicio, 1))
    async for linha in _ouvir(r, desde_o_comeco=True):
        yield linha


def mandar(pid: str, texto: str) -> bool:
    """Recado no meio da rodada. False = nao ha rodada rodando."""
    r = _ATIVAS.get(pid)
    if r is None or r.cancelada:
        return False
    historico_add(r.pasta, {"papel": "eu", "texto": texto, "no_meio": True})
    r.mandar(texto)
    return True


async def cancelar(pid: str) -> bool:
    r = _ATIVAS.get(pid)
    if not r:
        return False
    await r.cancelar()
    return True


def responder(pid: str, respostas: dict) -> bool:
    r = _ATIVAS.get(pid)
    return bool(r and r.responder(respostas))


def ativa(pid: str) -> bool:
    return pid in _ATIVAS


# ================================================ resumo (sessao nova) =====
RESUMO_MENSAGENS = 6
RESUMO_CHARS = 400


def resumo_sessao_nova(trab: Path, pasta: Path, versao_atual: str | None = None) -> str:
    """O que um ajuste leve precisa saber sem retomar a conversa inteira:
    versoes (pedido + notas), a edicao.json da versao em tela e as ultimas
    mensagens do chat. Uns poucos mil tokens no lugar de ~150 mil."""
    vs = trabalho.versoes(trab)
    atual = versao_atual if any(v["versao"] == versao_atual for v in vs) else (vs[-1]["versao"] if vs else None)
    linhas = ["## Contexto (sessao nova: a conversa anterior NAO esta carregada)",
              "Este e um ajuste rapido sobre uma versao que ja existe. Parta da edicao abaixo, mude so o "
              "que foi pedido, renderize e entregue como versao nova (ou use `vox voltar` para voltar).",
              "", "### Versoes entregues"]
    def curto(t: str) -> str:
        return " ".join((t or "").split())[:RESUMO_CHARS]

    mao = versao_mao_mais_nova(trab)
    if mao:
        atual = mao                      # a pessoa ajustou a mao depois: parte dela
    for v in vs:
        linhas.append("- %s: pedido \"%s\"; notas: %s" % (v.get("rotulo") or v["versao"], curto(v.get("pedido")),
                                                          curto(v.get("notas")) or "-"))
    if not vs:
        linhas.append("- nenhuma")
    if atual:
        linhas += ["", "### Versao em tela", "%s -- edicao em versoes/%s/edicao.json" % (atual, atual)]
        if mao:
            linhas.append(_frase_mao(mao))
    msgs = [h for h in historico(pasta) if h.get("papel") in ("eu", "ia") and (h.get("texto") or "").strip()]
    if msgs and msgs[-1].get("papel") == "eu":
        msgs = msgs[:-1]                 # o pedido desta rodada ja vem abaixo
    if msgs:
        linhas += ["", "### Ultimas mensagens do chat"]
        for h in msgs[-RESUMO_MENSAGENS:]:
            linhas.append("- %s: %s" % ("pessoa" if h["papel"] == "eu" else "voce", curto(h["texto"])))
    return "\n".join(linhas)


def versao_mao_mais_nova(trab: Path | None) -> str | None:
    """A versao mais nova, se for a mao (CONTRATO-VERSAO-MAO.md): o proximo
    pedido parte dela, e nao da ultima versao da IA."""
    try:
        vs = trabalho.versoes(trab) if trab is not None else []
    except OSError:
        return None
    return vs[-1]["versao"] if vs and vs[-1].get("origem") == "mao" else None


def _frase_mao(v: str) -> str:
    return ("(a pessoa esta na %s à mão -- ela mexeu nas camadas no editor: parta de "
            "versoes/%s/edicao.json, que tem as mudancas dela em `notas` e os ids das camadas; "
            "mantenha o que ela ajustou e mude so o que for pedido)" % (v, v))


# ============================================================== historico ===
def _arq_hist(pasta: Path) -> Path:
    return pasta / "agente" / "historico_trabalho.json"


def historico(pasta: Path) -> list[dict]:
    try:
        return json.loads(_arq_hist(pasta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def historico_add(pasta: Path, item: dict) -> None:
    h = historico(pasta)
    h.append({**item, "em": datetime.now().isoformat(timespec="seconds")})
    _arq_hist(pasta).parent.mkdir(parents=True, exist_ok=True)
    _arq_hist(pasta).write_text(json.dumps(h[-600:], ensure_ascii=False), encoding="utf-8")


def limpar(pasta: Path) -> None:
    """Apaga a conversa E a sessao: a proxima rodada comeca do zero. As
    versoes ficam."""
    for f in (_arq_hist(pasta), pasta / "agente" / "sessao_trabalho.json"):
        try:
            f.unlink()
        except OSError:
            pass
