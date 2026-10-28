"""Motion graphics com Remotion -- instalado pelo PROPRIO usuario, na base dele.

O VOX nao distribui o Remotion. O instalador leva so o nosso codigo
(`_remotion/src`, `package.json` + `package-lock.json`, `bundle.mjs`,
`render.cjs`). Quando a pessoa clica "Ativar motion graphics" na
Configuracao, le o aviso de licenca e aceita, o VOX baixa e instala, na
base dela (`<base>/Remotion`), direto das fontes oficiais:

  node/        Node.js portatil, zip oficial do nodejs.org, SHA-256 FIXA aqui
  projeto/     copia do nosso codigo + `npm ci` (integridade sha512 de cada
               pacote conferida pelo npm contra o package-lock) + o Chrome
               Headless Shell baixado pelo proprio Remotion + `site/`
               compilado aqui, na maquina dela

Tudo com progresso, cancelavel, e repetivel: cada passo pula o que ja esta
pronto. "Desativar e remover" apaga a pasta inteira.

Licenca. E do usuario, com a Remotion: gratuita para pessoa fisica e empresa
de ate 3 pessoas; acima disso, "Remotion for Automators" (US$ 0,01 por
render, minimo US$ 100/mes), comprada em remotion.pro. A chave dele,
opcional, fica no cofre do Windows e vai no `licenseKey` de cada render;
sem chave vai "free-license". O VOX so conta os renders localmente.

Obrigatorio (revisao de 2026-10-11). A edicao automatica e os modelos
dependem do Remotion: a tela pede a instalacao na PRIMEIRA ABERTURA
(`PrimeiraAbertura.jsx`), com os mesmos termos. `bloqueio()` e a frase que
as ferramentas (`editar_automaticamente`, `aplicar_modelo`,
`gerar_tres_versoes`) e as rotas mostram quando ele falta. O restante do
editor (corte, legenda, zoom, icones simples, exportacao) funciona sem ele.

Tamanho. O `npm ci` traz o bundler (webpack/rspack, esbuild, studio) so
para compilar o site UMA vez na maquina do usuario; depois de compilar,
`podar()` roda `npm prune --omit=dev` e apaga o cache do webpack
(`node_modules/.cache`, 174 MB medidos): 816 MB viram 454 MB. Quando as
composicoes mudam (atualizacao do VOX), `compilar_site` reinstala o que
falta com `npm install` (NAO `npm ci`: o `ci` apaga o node_modules inteiro,
e o Chrome Headless Shell mora em `node_modules/.remotion`), compila e poda
de novo.

Falha. Sem download ou com render falhando, o VOX segue normal: as
ferramentas de motion somem do catalogo, a exportacao avisa o que ficou de
fora, nada trava.

Fila. O render roda em segundo plano, um por vez (`Fila`), com progresso;
o item nasce em `fila`, passa a `renderizando` e termina em `ok` ou
`falhou`, sempre gravado no project.json pelo app.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import urllib.request
import zipfile
from collections import deque
from datetime import datetime
from pathlib import Path

import caminhos
import locais

FONTE = caminhos.RAIZ / "_remotion"            # o nosso codigo, no instalador
REGISTRO = locais.DADOS / "uso_remotion.jsonl"
REMOTION = "4.0.534"
NODE_VERSAO = "v24.14.0"
NODE_ZIP = "node-%s-win-x64.zip" % NODE_VERSAO
NODE_URL = "https://nodejs.org/dist/%s/%s" % (NODE_VERSAO, NODE_ZIP)
# SHA-256 publicada em https://nodejs.org/dist/v24.14.0/SHASUMS256.txt,
# conferida em 11/10/2026. Fixa AQUI de proposito: baixar o hash do mesmo
# lugar que o zip nao confere nada.
NODE_SHA256 = "313fa40c0d7b18575821de8cb17483031fe07d95de5994f6f435f3b345f85c66"
NODE_ZIP_MB = 35
DOWNLOAD_ESTIMADO_MB = 220        # zip do Node + pacotes npm + Chrome Headless Shell
TIMEOUT_RENDER_S = 240
# tipo -> composicao: o catalogo e o motion_lib (Etapa 4); `card` fica so
# para projetos antigos ja gravados
TIPOS = {t: d["composicao"] for t, d in __import__("motion_lib").TIPOS.items()} | {"card": "Card"}
ARQUIVOS_NOSSOS = ("package.json", "package-lock.json", "bundle.mjs", "render.cjs",
                   "remotion.config.ts", "tsconfig.json", "webpack-legendas.mjs")
PASTAS_NOSSAS = ("src", "public")
LINK_LICENCA = "https://www.remotion.pro/license"
AVISO_LICENCA = (
    "O Remotion e um software de terceiros, da Remotion AG, com licenca propria. "
    "E gratuito para pessoa fisica e para empresas de ate 3 pessoas. Empresas "
    "maiores precisam comprar a licenca diretamente da Remotion (plano "
    "\"Remotion for Automators\", cobrado por render). O VOX Videos nao "
    "distribui o Remotion nem paga essa licenca: ao ativar, o VOX baixa o "
    "Node.js (nodejs.org), os pacotes do Remotion (npm) e o Chrome Headless "
    "Shell para o seu computador, e voce passa a ser responsavel pelo uso.")


class ErroRemotion(RuntimeError):
    def __init__(self, msg: str, *, acao: str = "", codigo: str = ""):
        super().__init__(msg)
        self.acao = acao
        self.codigo = codigo


# ------------------------------------------------------------- caminhos ----
def pasta() -> Path:
    return locais.BASE / "Remotion"


def _node() -> Path | None:
    p = pasta() / "node" / "node.exe"
    return p if p.exists() else None


def _projeto() -> Path:
    return pasta() / "projeto"


def _renderer() -> Path | None:
    p = _projeto() / "node_modules" / "@remotion" / "renderer" / "package.json"
    return p.parent if p.exists() else None


def _chrome() -> Path | None:
    base = _projeto() / "node_modules" / ".remotion" / "chrome-headless-shell"
    if base.exists():
        for p in base.rglob("chrome-headless-shell.exe"):
            return p
    return None


def _bundler() -> Path | None:
    """O @remotion/bundler so existe antes da poda: compilar o site precisa
    dele; renderizar, nao."""
    p = _projeto() / "node_modules" / "@remotion" / "bundler" / "package.json"
    return p.parent if p.exists() else None


def _cli() -> Path | None:
    p = _projeto() / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    return p if p.exists() else None


# Pastas que `podar()` apaga depois de compilar: nada disso e lido pelo
# render. `.cache` e o cache do webpack/rspack que o bundle deixa (174 MB
# medidos em 11/10/2026).
#
# Os mapas `.map` NAO entram aqui. Medido em 11/10/2026 na instalacao
# podada: o renderer abre `site/bundle.js.map` em todo render (para
# traduzir erros do bundle) e, sem o arquivo, o render falha com ENOENT.
PODA_PASTAS = ("node_modules/.cache",)


def _site() -> Path | None:
    p = _projeto() / "site" / "index.html"
    return p.parent if p.exists() else None


def _npm_cli() -> Path | None:
    p = pasta() / "node" / "node_modules" / "npm" / "bin" / "npm-cli.js"
    return p if p.exists() else None


def assinatura_fonte() -> str:
    """SHA-256 do nosso codigo das composicoes (src/ + config). Quando o
    VOX atualiza e as composicoes mudam, o site compilado na maquina do
    usuario fica velho: uma prop nova (rot, por exemplo) seria ignorada
    pelo zod e o render sairia diferente do preview. A assinatura gravada
    junto do site diz se ele ainda vale."""
    h = hashlib.sha256()
    # RECURSIVO e com public/: antes so os arquivos soltos de src/ contavam,
    # e uma mudanca so em src/legendas/estilos.ts ou numa fonte de
    # public/fontes deixava o site velho na maquina da pessoa (12/10/2026)
    for pasta in ("src", "public"):
        for a in sorted((FONTE / pasta).rglob("*")):
            if a.is_file():
                h.update(a.relative_to(FONTE).as_posix().encode()); h.update(a.read_bytes())
    for a in ("remotion.config.ts", "package.json", "bundle.mjs", "webpack-legendas.mjs"):
        if (FONTE / a).exists():
            h.update((FONTE / a).read_bytes())
    return h.hexdigest()


def _arquivo_assinatura() -> Path:
    return _projeto() / "site" / ".vox-assinatura"


def site_atualizado() -> bool:
    if _site() is None:
        return False
    try:
        return _arquivo_assinatura().read_text(encoding="utf-8").strip() == assinatura_fonte()
    except OSError:
        return False


class _SemTarefa:
    """Dublê de tarefa para _rodar fora de uma tarefa (fila de render)."""
    id = None

    def etapa(self, *a, **k):
        pass

    def progresso_na_etapa(self, *a, **k):
        pass


def _copiar_nosso_codigo(proj: Path) -> None:
    proj.mkdir(parents=True, exist_ok=True)
    for a in ARQUIVOS_NOSSOS:
        if (FONTE / a).exists():
            shutil.copy2(FONTE / a, proj / a)
    for d in PASTAS_NOSSAS:
        if (FONTE / d).exists():
            shutil.copytree(FONTE / d, proj / d, dirs_exist_ok=True)


def _env_node() -> dict:
    return {"PATH": str(pasta() / "node") + os.pathsep + os.environ.get("PATH", "")}


def _npm(args: list[str], t, cancelado, rotulo: str) -> str:
    node = _node(); npm = _npm_cli()
    if node is None or npm is None:
        raise ErroRemotion("o Node do Remotion nao esta instalado", codigo="sem_node")
    return _rodar([str(node), str(npm), *args, "--no-audit", "--no-fund", "--loglevel=error"],
                  _projeto(), t or _SemTarefa(), cancelado or (lambda: False), rotulo,
                  env_extra=_env_node())


def garantir_ferramentas_de_compilacao(t=None, cancelado=None) -> bool:
    """Depois da poda o bundler e o CLI nao existem mais. Para compilar o
    site de novo (ou baixar o Chrome), reinstala as devDependencies com
    `npm install` a partir do package-lock (integridade conferida; nada e
    gravado no package.json/lock por causa do --no-save). Devolve True se
    precisou reinstalar.

    NAO e `npm ci`: o `ci` apaga o node_modules inteiro antes de instalar,
    e o Chrome Headless Shell (280 MB) mora em node_modules/.remotion.
    """
    if _bundler() is not None and _cli() is not None and not dependencias_faltando():
        return False
    _npm(["install", "--include=dev", "--no-save"], t, cancelado, "npm install (bundler)")
    if _bundler() is None or _cli() is None:
        raise ErroRemotion("npm terminou mas o @remotion/bundler nao esta instalado; "
                           "em Configuracao, clique em \"Baixar e instalar de novo\"", codigo="sem_bundler")
    faltam = dependencias_faltando()
    if faltam:
        raise ErroRemotion("o npm terminou mas ainda faltam pacotes do Remotion (%s); verifique a internet e "
                           "tente de novo, ou em Configuracao clique em \"Baixar e instalar de novo\""
                           % ", ".join(faltam), codigo="sem_dependencias")
    return True


def dependencias_faltando() -> list[str]:
    """Pacotes que o package.json do projeto pede (dependencies) e que nao estao em node_modules.

    O VOX atualiza o NOSSO codigo (src/, package.json e lock) mas so instalava pacote quando o bundler tinha
    sido podado. Uma instalacao feita antes de entrar `remotion-captions-themes` ficava com o codigo novo e sem o
    pacote: a compilacao falhava com "Module not found" (visto em 28/10/2026 no chat: "compilacao falhou (codigo 1)").
    """
    try:
        deps = json.loads((_projeto() / "package.json").read_text(encoding="utf-8")).get("dependencies") or {}
    except (OSError, ValueError):
        return []
    return sorted(n for n in deps if not (_projeto() / "node_modules" / Path(*n.split("/")) / "package.json").exists())


def compilar_site(t=None, cancelado=None) -> None:
    """Copia o nosso codigo e roda o webpack (bundle.mjs) na maquina do
    usuario; grava a assinatura ao lado do site. Se o bundler foi podado,
    reinstala antes (ver `garantir_ferramentas_de_compilacao`)."""
    proj = _projeto()
    _copiar_nosso_codigo(proj)
    node = _node()
    if node is None:
        raise ErroRemotion("o Node do Remotion nao esta instalado", codigo="sem_node")
    garantir_ferramentas_de_compilacao(t, cancelado)
    _rodar([str(node), "bundle.mjs"], proj, t or _SemTarefa(), cancelado or (lambda: False),
           "compilacao", env_extra=_env_node())
    if _site() is None:
        raise ErroRemotion("a compilacao terminou mas o site nao apareceu", codigo="site")
    _arquivo_assinatura().write_text(assinatura_fonte(), encoding="utf-8")


def podar(t=None, cancelado=None) -> dict:
    """Depois de compilar: tira o que so serve para compilar.

    1. `npm prune --omit=dev`: remove as devDependencies do package.json
       (@remotion/bundler, @remotion/cli e tudo o que so elas puxam:
       webpack, rspack, esbuild, babel, studio). O npm ignora as pastas que
       comecam com ponto, entao `.remotion` (Chrome) fica.
    2. apaga `node_modules/.cache` (cache do webpack).

    Os `.map` do site ficam: o renderer precisa deles (ver PODA_PASTAS).
    Medido em 11/10/2026: 816 MB antes, 454 MB depois (render conferido de verdade).

    Devolve {antes_mb, depois_mb}. Idempotente: numa arvore ja podada o
    prune nao tira nada e a limpeza nao acha nada.
    """
    proj = _projeto()
    # node/ + projeto/: o que fica instalado (sem a pasta _download, que
    # a instalacao apaga no fim)
    antes = _tamanho_mb(pasta() / "node") + _tamanho_mb(proj)
    _npm(["prune", "--omit=dev"], t, cancelado, "npm prune")
    if _renderer() is None:
        raise ErroRemotion("a poda tirou o @remotion/renderer; o package.json do Remotion esta "
                           "errado (renderer tem de ser dependency, nao devDependency)", codigo="poda")
    for rel in PODA_PASTAS:
        shutil.rmtree(proj / rel, ignore_errors=True)
    invalidar_tamanho()
    return {"antes_mb": antes, "depois_mb": _tamanho_mb(pasta() / "node") + _tamanho_mb(proj)}


def garantir_site() -> bool:
    """Antes de um render: recompila o site se as composicoes mudaram (e
    poda de novo, porque a recompilacao reinstala o bundler). Devolve True
    se recompilou."""
    if site_atualizado():
        return False
    compilar_site()
    podar()
    return True


def pecas() -> dict:
    return {"node": _node(), "renderer": _renderer(), "chrome": _chrome(), "site": _site(),
            "script": (_projeto() / "render.cjs") if (_projeto() / "render.cjs").exists() else None}


def aceito() -> bool:
    return bool((locais._ler_config().get("remotion_aceite") or {}).get("aceito"))


def _tamanho_mb(p: Path) -> int:
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) // 1048576
    except OSError:
        return 0


# Tamanho da pasta do Remotion, para a Configuracao -- medido FORA do pedido.
#
# `_tamanho_mb(pasta())` percorre ~12 mil arquivos (454 MB): 1,6 s medidos em
# 12/10/2026, e `/api/config` levava 1,9-2,4 s. Era a "Configuracao demora
# para abrir". O numero so muda quando se instala, atualiza ou poda; entao
# ele e calculado numa thread, guardado, e o pedido devolve o que ja se
# sabe (None na primeira vez, e a tela escreve "calculando").
VALIDADE_TAMANHO_S = 600.0
_TAMANHO = {"mb": None, "em": 0.0, "pasta": None, "calculando": False}
_TRAVA_TAMANHO = threading.Lock()


def _medir_tamanho(p: Path) -> None:
    mb = _tamanho_mb(p)
    with _TRAVA_TAMANHO:
        _TAMANHO.update({"mb": mb, "em": time.time(), "pasta": str(p), "calculando": False})


def tamanho_mb_em_cache() -> int | None:
    """O tamanho conhecido da pasta (MB), sem esperar a medicao.

    None enquanto a primeira medicao corre. Uma medicao vencida (mais de
    VALIDADE_TAMANHO_S) e refeita em segundo plano e, ate terminar, vale o
    numero antigo.
    """
    p = pasta()
    if not p.exists():
        return 0
    with _TRAVA_TAMANHO:
        mesma = _TAMANHO["pasta"] == str(p)
        fresco = mesma and (time.time() - _TAMANHO["em"]) < VALIDADE_TAMANHO_S
        if fresco:
            return _TAMANHO["mb"]
        if not _TAMANHO["calculando"]:
            _TAMANHO["calculando"] = True
            threading.Thread(target=_medir_tamanho, args=(p,), daemon=True,
                             name="remotion-tamanho").start()
        return _TAMANHO["mb"] if mesma else None


def invalidar_tamanho() -> None:
    """Depois de instalar, atualizar ou podar: a proxima consulta remede."""
    with _TRAVA_TAMANHO:
        _TAMANHO["em"] = 0.0


def estado() -> dict:
    """Para a Configuracao: aceite, pecas, instalacao em curso, chave, contador."""
    import cofre
    import tarefas
    p = pecas()
    faltam = [k for k, v in p.items() if v is None]
    instalando = next((t for t in tarefas.do_projeto("__remotion__")), None)
    try:
        chave = cofre.chave_remotion()
    except Exception:
        chave = None
    pronto = aceito() and not faltam
    return {
        "aceito": aceito(), "instalado": not faltam, "faltam": faltam, "pronto": pronto,
        # a edicao automatica e os modelos exigem o Remotion; a tela pede a
        # instalacao na primeira abertura e mostra `bloqueio` onde falta
        "obrigatorio": True,
        "bloqueio": None if pronto else _frase_bloqueio(faltam, instalando),
        "instalando": instalando["id"] if instalando else None,
        "motivo": None if pronto else (
            "Motion graphics nao ativado. Ative em Configuracao > Motion graphics."
            if not aceito() else
            "Instalacao do Remotion incompleta (falta %s). Em Configuracao, clique em "
            "\"Baixar e instalar\" de novo." % ", ".join(faltam)),
        "tem_chave_licenca": bool(chave),
        "chave_disfarcada": cofre.disfarce(chave) if chave else None,
        "composicoes": list(TIPOS), "renders": contador(),
        "versao": REMOTION, "node": NODE_VERSAO,
        "pasta": str(pasta()), "tamanho_mb": tamanho_mb_em_cache(),
        "download_estimado_mb": DOWNLOAD_ESTIMADO_MB,
        "aviso_licenca": AVISO_LICENCA, "link_licenca": LINK_LICENCA,
        "fila": FILA.resumo(),
        "site_atualizado": site_atualizado() if not faltam else False,
    }


def disponivel() -> bool:
    """O que o catalogo de ferramentas consulta: sem isto, `adicionar_motion`
    nem aparece para o modelo."""
    return aceito() and not [k for k, v in pecas().items() if v is None]


NOMES_PECAS = {"node": "o Node.js", "renderer": "o renderizador do Remotion",
               "chrome": "o Chrome Headless Shell", "site": "o site compilado das composicoes",
               "script": "o script de render"}


def _frase_bloqueio(faltam: list[str], instalando: dict | None) -> str:
    """O que falta e como resolver, em uma frase para a tela."""
    if instalando:
        etapas = instalando.get("etapas") or []
        i = instalando.get("etapa") or 0
        nome = etapas[i]["nome"] if i < len(etapas) else "instalando"
        return ("Motion graphics (Remotion) ainda esta sendo instalado (%s). Espere a "
                "instalacao terminar e tente de novo." % nome)
    if not aceito():
        return ("Motion graphics (Remotion) nao instalado. A edicao automatica e os modelos "
                "precisam dele. Instale em Configuracao > Motion graphics: leia e aceite os "
                "termos da licenca e clique em \"Instalar agora\".")
    return ("Instalacao do Remotion incompleta: falta %s. Em Configuracao > Motion graphics, "
            "clique em \"Baixar e instalar de novo\"."
            % ", ".join(NOMES_PECAS.get(k, k) for k in faltam))


def bloqueio() -> str | None:
    """None quando o Remotion esta pronto; senao a frase que a ferramenta ou
    a rota devolve para a tela (o que falta + como resolver). Quem chama:
    `editar_automaticamente`, `aplicar_modelo`, `gerar_tres_versoes` e as
    rotas correspondentes -- nenhuma delas pode seguir sem o Remotion."""
    import tarefas
    faltam = [k for k, v in pecas().items() if v is None]
    if aceito() and not faltam:
        return None
    instalando = next((t for t in tarefas.do_projeto("__remotion__")), None)
    return _frase_bloqueio(faltam, instalando)


# ------------------------------------------------------------ instalacao ----
class _Cancelado(RuntimeError):
    pass


def _baixar(url: str, destino: Path, t, esperado_mb: int, cancelado) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(destino.suffix + ".parte")
    req = urllib.request.Request(url, headers={"User-Agent": "VOX Videos"})
    with urllib.request.urlopen(req, timeout=60) as r, tmp.open("wb") as f:
        total = int(r.headers.get("Content-Length") or 0) or esperado_mb * 1048576
        lido = 0
        while True:
            if cancelado():
                raise _Cancelado()
            b = r.read(256 * 1024)
            if not b:
                break
            f.write(b); lido += len(b)
            t.progresso_na_etapa(min(0.99, lido / total), "%d de %d MB" % (lido // 1048576, total // 1048576))
    os.replace(tmp, destino)


def _rodar(cmd: list[str], cwd: Path, t, cancelado, rotulo: str, progresso_de=None,
           env_extra: dict | None = None, timeout_s: int = 1800) -> str:
    """Subprocesso com cancelamento de verdade e, se `progresso_de` souber
    ler a linha, com progresso.

    A leitura do stdout fica numa thread: `npm ci` com --loglevel=error nao
    escreve NADA ate terminar, e um laco preso em `for linha in stdout`
    so veria o cancelamento 40 s depois do clique (medido em 11/10/2026).
    Aqui o laco principal acorda a cada 0,3 s, olha o cancelamento e mata o
    processo na hora. stderr vai junto no stdout para a mensagem de erro.
    """
    import queue
    env = {**os.environ, **(env_extra or {})}
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", env=env,
                            creationflags=caminhos.SEM_JANELA)
    fila: queue.Queue = queue.Queue()

    def ler():
        try:
            for linha in proc.stdout:
                fila.put(linha)
        finally:
            fila.put(None)
    threading.Thread(target=ler, daemon=True).start()
    saida: list[str] = []
    t0 = time.time()
    acabou = False
    while not acabou:
        try:
            linha = fila.get(timeout=0.3)
            if linha is None:
                acabou = True
            else:
                saida.append(linha)
                if len(saida) > 400:
                    del saida[:200]
                if progresso_de:
                    f = progresso_de(linha)
                    if f is not None:
                        t.progresso_na_etapa(f, rotulo)
        except queue.Empty:
            pass
        if cancelado():
            proc.kill(); raise _Cancelado()
        if time.time() - t0 > timeout_s:
            proc.kill(); raise RuntimeError("%s passou de %d s" % (rotulo, timeout_s))
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("%s falhou (codigo %s):\n%s" % (rotulo, proc.returncode,
                                                            "".join(saida[-15:])[-1500:]))
    return "".join(saida)


def _progresso_chrome(linha: str):
    # "Getting Headless Shell - 105 Mb/120.1 Mb"
    import re
    m = re.search(r"(\d+(?:\.\d+)?) Mb/(\d+(?:\.\d+)?) Mb", linha)
    if m:
        return min(0.99, float(m.group(1)) / float(m.group(2)))
    return None


ETAPAS_INSTALACAO = ["Baixando o Node.js", "Conferindo o Node.js", "Preparando o projeto",
                     "Baixando o Remotion (npm)", "Baixando o Chrome Headless Shell",
                     "Compilando as composicoes", "Reduzindo a instalacao", "Conferindo"]


def instalar(aceite: bool) -> dict:
    """Comeca a instalacao como TAREFA (progresso + cancelar). Exige o aceite."""
    import tarefas
    if not aceite:
        raise ErroRemotion("Para ativar, leia o aviso de licenca e marque que aceita.",
                           codigo="sem_aceite")
    if any(True for _ in tarefas.do_projeto("__remotion__")):
        raise ErroRemotion("A instalacao do Remotion ja esta em andamento.", codigo="em_curso")
    locais.gravar_config({"remotion_aceite": {"aceito": True, "em": datetime.now().isoformat(timespec="seconds"),
                                              "versao": REMOTION, "aviso": AVISO_LICENCA[:80] + "..."}})
    raiz = pasta()

    def trabalho(t):
        cancelado = lambda: tarefas.cancelado(t.id)  # noqa: E731
        try:
            raiz.mkdir(parents=True, exist_ok=True)
            dl = raiz / "_download"
            # 1. Node
            t.etapa(0, "nodejs.org, %d MB" % NODE_ZIP_MB)
            if not _node():
                zipf = dl / NODE_ZIP
                if not zipf.exists():
                    _baixar(NODE_URL, zipf, t, NODE_ZIP_MB, cancelado)
                t.etapa(1, "SHA-256 do zip")
                real = hashlib.sha256(zipf.read_bytes()).hexdigest()
                if real != NODE_SHA256:
                    zipf.unlink(missing_ok=True)
                    raise RuntimeError("o Node.js baixado nao bate com a assinatura esperada "
                                       "(SHA-256 %s). O download foi descartado; tente de novo." % real[:12])
                with zipfile.ZipFile(zipf) as z:
                    z.extractall(raiz)
                shutil.rmtree(raiz / "node", ignore_errors=True)
                (raiz / ("node-%s-win-x64" % NODE_VERSAO)).rename(raiz / "node")
            else:
                t.etapa(1, "ja conferido")
            if cancelado():
                raise _Cancelado()
            # 2. nosso projeto
            if cancelado():
                raise _Cancelado()
            t.etapa(2, "copiando as composicoes do VOX")
            proj = _projeto()
            _copiar_nosso_codigo(proj)
            node = str(_node()); npm = _npm_cli()
            if npm is None:
                raise RuntimeError("o zip do Node.js veio sem o npm")
            # 3. npm ci: cada pacote e conferido pelo sha512 do package-lock
            if cancelado():
                raise _Cancelado()
            t.etapa(3, "npm ci (integridade conferida pelo package-lock), ~160 MB")
            if _renderer() is None:
                _rodar([node, str(npm), "ci", "--no-audit", "--no-fund", "--loglevel=error"],
                       proj, t, cancelado, "npm ci",
                       env_extra={"PATH": str(raiz / "node") + os.pathsep + os.environ.get("PATH", "")})
                if _renderer() is None:
                    raise RuntimeError("npm terminou mas @remotion/renderer nao esta instalado")
            # 4. Chrome Headless Shell, pelo proprio Remotion (versao fixada por ele)
            if cancelado():
                raise _Cancelado()
            t.etapa(4, "chrome-headless-shell, ~120 MB")
            if _chrome() is None:
                # numa reinstalacao depois da poda o CLI pode ter sumido
                garantir_ferramentas_de_compilacao(t, cancelado)
                _rodar([node, str(_cli()), "browser", "ensure"], proj, t, cancelado,
                       "download do Chrome", progresso_de=_progresso_chrome)
                if _chrome() is None:
                    raise RuntimeError("o Remotion terminou mas o Chrome Headless Shell nao esta na pasta")
            # 5. site
            if cancelado():
                raise _Cancelado()
            t.etapa(5, "webpack das composicoes")
            if not site_atualizado():
                compilar_site(t, cancelado)
            # 6. poda: o bundler ja fez o trabalho dele
            if cancelado():
                raise _Cancelado()
            t.etapa(6, "npm prune --omit=dev e cache do webpack")
            poda = podar(t, cancelado)
            # 7. conferencia
            t.etapa(7, "versoes")
            v = subprocess.run([node, "--version"], capture_output=True, text=True,
                               creationflags=caminhos.SEM_JANELA).stdout.strip()
            if not v.startswith("v"):
                raise RuntimeError("o Node instalado nao responde")
            faltam = [k for k, x in pecas().items() if x is None]
            if faltam:
                raise RuntimeError("instalacao incompleta: falta %s" % ", ".join(faltam))
            shutil.rmtree(dl, ignore_errors=True)
            invalidar_tamanho()
            return {"ok": True, "node": v, "remotion": REMOTION, "pasta": str(raiz),
                    "tamanho_mb": _tamanho_mb(raiz), "antes_da_poda_mb": poda["antes_mb"]}
        except _Cancelado:
            raise RuntimeError("instalacao cancelada; o que ja foi baixado fica e e "
                               "reaproveitado se voce tentar de novo")

    return tarefas.iniciar("remotion", ETAPAS_INSTALACAO, trabalho, "__remotion__")


def remover() -> dict:
    """Desativar e remover: cancela instalacao em curso, apaga a pasta, tira o aceite."""
    import tarefas
    for t in tarefas.do_projeto("__remotion__"):
        tarefas.pedir_cancelamento(t["id"])
    FILA.limpar()
    for _ in range(20):
        if not any(True for _ in tarefas.do_projeto("__remotion__")):
            break
        time.sleep(0.25)
    erro = None
    if pasta().exists():
        try:
            shutil.rmtree(pasta())
        except OSError as e:
            erro = str(e)
    cfg = locais._ler_config()
    cfg.pop("remotion_aceite", None)
    locais.CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": erro is None, "erro": erro, "removido": not pasta().exists()}


# -------------------------------------------------------------- contador ----
def contador() -> dict:
    n = falhas = no_mes = 0
    seg = 0.0
    mes = datetime.now().strftime("%Y-%m")
    try:
        for linha in REGISTRO.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            if d.get("ok"):
                n += 1; seg += float(d.get("segundos") or 0)
                if str(d.get("em", "")).startswith(mes):
                    no_mes += 1
            else:
                falhas += 1
    except OSError:
        pass
    return {"renders": n, "renders_no_mes": no_mes, "falhas": falhas, "segundos": round(seg, 1),
            "custo_estimado_usd": round(n * 0.01, 2),
            "aviso": "contagem local; a cobranca, se houver, e da sua conta na Remotion"}


def _registrar(linha: dict) -> None:
    try:
        REGISTRO.parent.mkdir(parents=True, exist_ok=True)
        with REGISTRO.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ----------------------------------------------------------------- cache ----
# Mesma composicao + mesmas props = mesmo WebM. O render do Remotion custa
# 8-20 s por clipe nesta maquina (medido em 11/10/2026, 540x960, 2 s) e,
# para quem tem o plano pago, US$ 0,01 cada; re-aplicar um modelo, desfazer
# e refazer, ou mover uma camada sem mudar o conteudo nao pode pagar isso
# de novo. A chave inclui a assinatura do nosso codigo das composicoes:
# quando o VOX atualiza e o Titulo muda, o cache antigo deixa de valer.
CACHE_VERSAO = "1"
CACHE_MAX_MB = 600


def pasta_cache() -> Path:
    return locais.CACHE / "motion"


def chave_cache(composicao: str, props: dict) -> str:
    """SHA-256 do JSON canonico das props + nome da composicao + assinatura
    do codigo das composicoes (+ versao deste formato de cache)."""
    h = hashlib.sha256()
    h.update(("vox-motion/" + CACHE_VERSAO + "/" + composicao + "\n").encode("utf-8"))
    h.update(json.dumps(props, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    h.update(assinatura_fonte().encode("ascii"))
    return h.hexdigest()


def _arquivo_cache(chave: str) -> Path:
    return pasta_cache() / (chave + ".webm")


def no_cache(composicao: str, props: dict) -> Path | None:
    """O WebM em cache para esta composicao+props, se existir e nao estiver vazio."""
    a = _arquivo_cache(chave_cache(composicao, props))
    try:
        if a.is_file() and a.stat().st_size > 0:
            os.utime(a, None)        # marca o uso: a limpeza tira os mais antigos
            return a
    except OSError:
        pass
    return None


def guardar_cache(composicao: str, props: dict, arquivo: Path) -> Path | None:
    """Copia um WebM recem-renderizado para o cache (gravacao atomica)."""
    try:
        pasta_cache().mkdir(parents=True, exist_ok=True)
        destino = _arquivo_cache(chave_cache(composicao, props))
        tmp = destino.with_suffix(".parte")
        shutil.copy2(arquivo, tmp)
        os.replace(tmp, destino)
        return destino
    except OSError:
        return None


def limpar_cache(max_mb: int = CACHE_MAX_MB) -> dict:
    """Mantem o cache dentro de `max_mb`, tirando os menos usados primeiro."""
    p = pasta_cache()
    if not p.exists():
        return {"removidos": 0, "mb": 0}
    arquivos = []
    for a in p.glob("*.webm"):
        try:
            st = a.stat(); arquivos.append((st.st_mtime, st.st_size, a))
        except OSError:
            continue
    total = sum(t for _, t, _ in arquivos)
    removidos = 0
    for _, tam, a in sorted(arquivos):
        if total <= max_mb * 1048576:
            break
        try:
            a.unlink(); total -= tam; removidos += 1
        except OSError:
            pass
    return {"removidos": removidos, "mb": total // 1048576}


# ---------------------------------------------------------------- render ----
def renderizar(tipo: str, props: dict, destino: Path, *, licenca: str | None = None,
               progresso=None, timeout_s: int = TIMEOUT_RENDER_S, usar_cache: bool = True) -> dict:
    """Renderiza (ou busca no cache) a composicao do `tipo` com `props` em
    `destino`. Com cache, devolve {"arquivo", "segundos": 0, "cache": True}
    sem abrir o Node e sem contar render na licenca."""
    import motion_lib
    try:
        comp = motion_lib.composicao(tipo)
    except ValueError as e:
        raise ErroRemotion(str(e))
    if not disponivel():
        raise ErroRemotion(estado()["motivo"], codigo="indisponivel")
    destino = Path(destino); destino.parent.mkdir(parents=True, exist_ok=True)
    if usar_cache:
        pronto = no_cache(comp, props)
        if pronto is not None:
            try:
                shutil.copy2(pronto, destino)
            except OSError as e:
                raise ErroRemotion("nao consegui copiar o motion do cache: %s" % e, codigo="cache")
            if progresso:
                progresso(1.0)
            return {"arquivo": destino.name, "segundos": 0, "cache": True, "quadros": None,
                    "largura": props.get("largura"), "altura": props.get("altura")}
    faixa = faixa_da_explicacao(tipo, props)
    if faixa:
        return _renderizar_faixa(tipo, comp, props, faixa, destino, licenca, progresso, timeout_s, usar_cache)
    proj = _projeto()
    pedido = {"composicao": comp, "props": props, "saida": str(destino).replace("\\", "/"),
              "site": str(_site()).replace("\\", "/"),
              "browserExecutable": str(_chrome()).replace("\\", "/"),
              "licenseKey": (licenca or "").strip() or "free-license",
              "codec": "vp9", "concurrency": None, "timeoutMs": 60000}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8",
                                     dir=str(destino.parent)) as f:
        f.write(json.dumps(pedido)); arq = f.name
    env = {**os.environ, "NODE_PATH": str(proj / "node_modules"), "REMOTION_DISABLE_UPDATE_CHECK": "1"}
    t0 = time.time(); saida_json: dict = {}; erro_txt = ""
    try:
        proc = subprocess.Popen([str(_node()), str(proj / "render.cjs"), arq], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                cwd=str(proj), env=env, creationflags=caminhos.SEM_JANELA)
        try:
            for linha in proc.stdout:
                linha = linha.strip()
                if linha.startswith("progresso ") and progresso:
                    try:
                        progresso(float(linha.split()[1]))
                    except (ValueError, IndexError):
                        pass
                elif linha.startswith("{"):
                    try:
                        saida_json = json.loads(linha)
                    except ValueError:
                        pass
                if time.time() - t0 > timeout_s:
                    proc.kill()
                    raise ErroRemotion("o render do motion passou de %d s e foi interrompido" % timeout_s,
                                       codigo="timeout")
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill(); raise ErroRemotion("o render do motion nao terminou", codigo="timeout")
        erro_txt = (proc.stderr.read() or "")[-800:]
    except FileNotFoundError as ex:
        raise ErroRemotion("nao consegui iniciar o Node do Remotion: %s" % ex, codigo="sem_node")
    finally:
        try:
            os.unlink(arq)
        except OSError:
            pass
    seg = round(time.time() - t0, 1)
    if not saida_json.get("ok") or not destino.exists():
        msg = saida_json.get("erro") or erro_txt.strip() or ("Node saiu com codigo %s" % proc.returncode)
        _registrar({"em": datetime.now().isoformat(timespec="seconds"), "ok": False, "tipo": tipo,
                    "segundos": seg, "erro": msg[:300]})
        raise ErroRemotion("o Remotion nao conseguiu renderizar o %s: %s" % (tipo, msg[:300]),
                           acao="A exportacao segue sem este efeito.", codigo="render")
    _registrar({"em": datetime.now().isoformat(timespec="seconds"), "ok": True, "tipo": tipo,
                "segundos": seg, "quadros": saida_json.get("quadros"), "bytes": saida_json.get("bytes"),
                "com_licenca": bool((licenca or "").strip())})
    em_cache = guardar_cache(comp, props, destino) if usar_cache else None
    if em_cache is not None:
        limpar_cache()
    return {"arquivo": destino.name, "segundos": seg, "quadros": saida_json.get("quadros"),
            "largura": saida_json.get("largura"), "altura": saida_json.get("altura"), "cache": False,
            "guardado_no_cache": em_cache is not None}


def faixa_da_explicacao(tipo: str, props: dict):
    """(altura_px, topo_px) quando a explicacao cobre so uma faixa de largura total do quadro; senao None.

    Renderizar o quadro cheio (1080x1920) para pintar so 864 px de cima custava ~55 s; so a faixa custa 16-29 s
    (medido em 27/10/2026, 96 quadros), e preencher o resto com transparencia leva 3 s no ffmpeg."""
    if tipo != "explicacao" or props.get("lugar") != "faixa":
        return None
    try:
        larg, alt = int(props["largura"]), int(props["altura"])
        frac, y = float(props["altura_frac"]), float(props["y"])
        if abs(float(props.get("largura_frac", 1.0)) - 1.0) > 1e-6 or abs(float(props.get("x", 0.5)) - 0.5) > 1e-6:
            return None
        if frac >= 0.999 or abs(float(props.get("rot", 0.0))) > 1e-6:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    alt_px = int(round(alt * frac / 2.0)) * 2                  # par, para o vp9
    topo = int(round(y * alt - alt_px / 2.0))
    if alt_px < 64 or topo < 0 or topo + alt_px > alt:
        return None
    return alt_px, topo


def preencher_quadro_cheio(faixa_webm: Path, destino: Path, largura: int, altura: int, topo: int) -> None:
    """Poe o WebM da faixa num quadro transparente do tamanho da tela (o que o resto do VOX espera de um motion)."""
    cmd = [caminhos.ffmpeg_exe(), "-y", "-loglevel", "error", "-c:v", "libvpx-vp9", "-i", str(faixa_webm),
           "-vf", "format=yuva420p,pad=%d:%d:0:%d:color=black@0" % (largura, altura, topo),
           "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-b:v", "0", "-crf", "24",
           "-row-mt", "1", "-deadline", "realtime", "-cpu-used", "8", "-an", str(destino)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=caminhos.SEM_JANELA, timeout=300)
    if r.returncode != 0 or not Path(destino).exists():
        raise ErroRemotion("nao consegui preencher o quadro do motion: %s" % (r.stderr or "")[-300:], codigo="render")


def _renderizar_faixa(tipo, comp, props, faixa, destino, licenca, progresso, timeout_s, usar_cache) -> dict:
    alt_px, topo = faixa
    props_faixa = {**props, "altura": alt_px, "altura_frac": 1.0, "y": 0.5}
    parcial = Path(destino).with_name(Path(destino).stem + "_faixa.webm")
    try:
        r = renderizar(tipo, props_faixa, parcial, licenca=licenca, progresso=progresso, timeout_s=timeout_s,
                       usar_cache=usar_cache)
        preencher_quadro_cheio(parcial, Path(destino), int(props["largura"]), int(props["altura"]), topo)
    finally:
        try:
            parcial.unlink()
        except OSError:
            pass
    em_cache = guardar_cache(comp, props, Path(destino)) if usar_cache else None
    if em_cache is not None:
        limpar_cache()
    return {**r, "arquivo": Path(destino).name, "largura": props.get("largura"), "altura": props.get("altura"),
            "faixa_px": [alt_px, topo], "guardado_no_cache": em_cache is not None}


def novo_nome(tipo: str, props: dict | None = None) -> str:
    """Nome do WebM no projeto. Com `props`, e deterministico (prefixo da
    chave de cache): o mesmo motion com as mesmas props reaproveita o nome
    e o arquivo; sem props, um nome novo."""
    if props:
        try:
            import motion_lib
            return "motion_%s_%s.webm" % (tipo, chave_cache(motion_lib.composicao(tipo), props)[:10])
        except ValueError:
            pass
    return "motion_%s_%s.webm" % (tipo, uuid.uuid4().hex[:6])


# ------------------------------------------------------------------ fila ----
class Fila:
    """Um render por vez, em thread, sem travar a edicao.

    `ao_terminar(pid, mid, campos)` e quem grava o resultado no project.json
    (o app injeta, para este modulo nao conhecer o formato do projeto).
    """

    def __init__(self):
        self._itens: deque = deque()
        self._estado: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._acorda = threading.Event()
        self._thread: threading.Thread | None = None
        self.ao_terminar = None

    def enfileirar(self, pid: str, mid: str, tipo: str, props: dict, destino: Path,
                   licenca: str | None) -> dict:
        with self._lock:
            self._itens.append({"pid": pid, "mid": mid, "tipo": tipo, "props": props,
                                "destino": Path(destino), "licenca": licenca})
            self._estado[mid] = {"pid": pid, "estado": "fila", "progresso": 0.0,
                                 "posicao": len(self._itens)}
        self._garantir_thread()
        self._acorda.set()
        return dict(self._estado[mid])

    def _garantir_thread(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._laco, name="remotion-fila", daemon=True)
            self._thread.start()

    def _laco(self):
        while True:
            self._acorda.wait(timeout=2.0)
            self._acorda.clear()
            while True:
                with self._lock:
                    item = self._itens.popleft() if self._itens else None
                    for i, x in enumerate(self._itens):
                        self._estado[x["mid"]]["posicao"] = i + 1
                if item is None:
                    break
                self._renderizar(item)

    def _renderizar(self, item: dict):
        mid = item["mid"]
        with self._lock:
            self._estado[mid].update(estado="renderizando", progresso=0.0, posicao=0)

        def prog(f):
            with self._lock:
                self._estado[mid]["progresso"] = f
        try:
            # composicoes mudaram (atualizacao do VOX)? recompila antes
            garantir_site()
            r = renderizar(item["tipo"], item["props"], item["destino"], licenca=item["licenca"],
                           progresso=prog)
            campos = {"estado": "ok", "arquivo": r["arquivo"], "render_s": r["segundos"], "erro": None,
                      "props": item["props"]}
        except ErroRemotion as e:
            campos = {"estado": "falhou", "erro": "%s %s" % (e, e.acao)}
        except Exception as e:  # nunca mata a thread da fila
            campos = {"estado": "falhou", "erro": "%s: %s" % (type(e).__name__, e)}
        with self._lock:
            self._estado[mid].update(estado=campos["estado"], progresso=1.0, erro=campos.get("erro"))
        if self.ao_terminar:
            try:
                self.ao_terminar(item["pid"], mid, campos)
            except Exception as e:
                with self._lock:
                    self._estado[mid]["erro"] = "gravar resultado: %s" % e

    def situacao(self, mid: str) -> dict | None:
        with self._lock:
            d = self._estado.get(mid)
            return dict(d) if d else None

    def resumo(self) -> dict:
        with self._lock:
            return {"na_fila": len(self._itens),
                    "renderizando": [m for m, d in self._estado.items() if d["estado"] == "renderizando"]}

    def limpar(self):
        with self._lock:
            self._itens.clear()


FILA = Fila()
