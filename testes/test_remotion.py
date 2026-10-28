"""Motion graphics (Remotion) instalado pelo usuario: aceite, pecas, fila, falha.

    python -m pytest testes/test_remotion.py -q

Nada aqui baixa nada nem chama Node/Chrome: a instalacao e o render sao
substituidos por dubles. O que fica travado:
  * sem aceite nao instala (400); o aceite fica na config da base;
  * sem as pecas, `estado()` diz o motivo, `disponivel()` e False e as
    ferramentas de motion SOMEM do catalogo (o agente nao oferece);
  * `adicionar_motion` grava o item em `fila` e entrega para a Fila; a Fila
    renderiza em thread e o callback grava `ok`/`falhou` no projeto;
  * render que falha vira `falhou` com erro, sem derrubar a fila;
  * `arquivos_motion` separa ok / pendente / falho com aviso para cada um;
  * `remover()` apaga a pasta e tira o aceite;
  * o SHA-256 do Node e conferido: zip errado e descartado com erro claro;
  * o empacotador NAO leva Node/Chrome/Remotion e leva o nosso codigo;
  * o Remotion e OBRIGATORIO para edicao automatica e modelos:
    `estado()['obrigatorio']` e True e `bloqueio()` e None so quando pronto
    -- senao diz o que falta e como resolver (instalar / aceitar / esperar);
  * a instalacao termina com a poda: `npm prune --omit=dev`, cache do
    webpack e mapas fora, renderer e Chrome ficam; bundler e CLI sao
    devDependencies no package.json e o lock esta sincronizado;
  * recompilar o site depois da poda reinstala o bundler com `npm install`
    (nunca `npm ci`, que apagaria o Chrome) e poda de novo.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import empacotar  # noqa: E402
import ferramentas  # noqa: E402
import grafo  # noqa: E402
import locais  # noqa: E402
import remotion  # noqa: E402
import tarefas  # noqa: E402

DUR = 23.0


def projeto_base() -> dict:
    return {"id": "t", "formato": "9:16",
            "video": {"arquivo": "t.mp4", "duracao": DUR, "fps": 30, "largura": 1080, "altura": 1920},
            "legenda": {"estilo": None, "ajustes": {}, "ativa": True}, "auto": {},
            "cortes": [], "elementos": [], "cenas": [], "marca": {"ativa": False},
            "fundo": {"modo": "nenhum"}}


class Ctx:
    def __init__(self, pasta: Path, p=None):
        self.p = p or projeto_base(); self.pasta = pasta
        (pasta / "midia").mkdir(exist_ok=True)

    def aplicar(self, patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(self.p.get(k), dict):
                self.p[k].update(v)
            else:
                self.p[k] = v
        return self.p

    def como_dict(self):
        return {"projeto": lambda: self.p, "palavras": lambda: [], "aplicar": self.aplicar,
                "pasta": self.pasta, "rodada": "r1", "tarefa": lambda n, a: "ok"}


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Base isolada: config, registro e pasta do Remotion dentro do tmp."""
    monkeypatch.setattr(locais, "BASE", tmp_path)
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(locais, "CONFIG", tmp_path / "Config" / "config.json")
    monkeypatch.setattr(remotion, "REGISTRO", tmp_path / "Config" / "uso_remotion.jsonl")
    monkeypatch.setattr(remotion, "FILA", remotion.Fila())
    ferramentas.CATALOGO = None
    return tmp_path


def _pecas(base: Path):
    proj = base / "Remotion" / "projeto"
    for rel in ("node/node.exe", "projeto/node_modules/@remotion/renderer/package.json",
                "projeto/node_modules/.remotion/chrome-headless-shell/win64/x/chrome-headless-shell.exe",
                "projeto/site/index.html", "projeto/render.cjs"):
        f = base / "Remotion" / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x")
    # um site compilado de verdade leva a assinatura das composicoes: sem
    # ela a fila recompila antes de renderizar (site velho)
    (proj / "site" / ".vox-assinatura").write_text(remotion.assinatura_fonte(), encoding="utf-8")
    return proj


def _aceitar():
    locais.gravar_config({"remotion_aceite": {"aceito": True}})


# ============================================================== estado ======
def test_sem_ativar_nada_existe_e_o_catalogo_nao_oferece(base):
    e = remotion.estado()
    assert e["aceito"] is False and e["instalado"] is False and e["pronto"] is False
    assert "Ative em Configuracao" in e["motivo"]
    assert e["aviso_licenca"].startswith("O Remotion e um software de terceiros")
    assert "remotion.pro" in e["link_licenca"]
    assert remotion.disponivel() is False
    nomes = {f["nome"] for f in ferramentas.catalogo()}
    assert "adicionar_motion" not in nomes and "remover_motion" not in nomes
    # a ferramenta chamada direto tambem recusa, com o motivo
    (base / "p").mkdir(exist_ok=True); ctx = Ctx(base / "p")
    with pytest.raises(ferramentas.ErroFerramenta) as ex:
        ferramentas.executar("adicionar_motion", {"tipo": "titulo", "texto": "x", "t0": 1, "t1": 4}, ctx.como_dict())
    assert "Ative em Configuracao" in str(ex.value) and "cartao_manchete" in str(ex.value)


def test_aceite_sem_pecas_e_pecas_sem_aceite(base):
    _aceitar()
    e = remotion.estado()
    assert e["aceito"] and not e["pronto"] and "incompleta" in e["motivo"]
    _pecas(base)
    assert remotion.estado()["pronto"] is True
    assert {f["nome"] for f in ferramentas.catalogo()} >= {"adicionar_motion", "remover_motion"}
    # tirar o aceite esconde de novo, mesmo com tudo instalado
    cfg = locais._ler_config(); cfg.pop("remotion_aceite"); locais.CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
    assert remotion.disponivel() is False


def test_instalar_exige_aceite_e_registra(base, monkeypatch):
    with pytest.raises(remotion.ErroRemotion) as ex:
        remotion.instalar(False)
    assert ex.value.codigo == "sem_aceite"
    assert remotion.aceito() is False
    # com aceite: a tarefa comeca (o trabalho em si e substituido)
    monkeypatch.setattr(tarefas, "iniciar", lambda tipo, etapas, alvo, pid=None: {"id": "t1", "tipo": tipo, "etapas": etapas, "pid": pid})
    t = remotion.instalar(True)
    assert t["pid"] == "__remotion__" and len(t["etapas"]) == 8
    assert "Reduzindo a instalacao" in t["etapas"]
    assert remotion.aceito() is True
    assert locais._ler_config()["remotion_aceite"]["versao"] == remotion.REMOTION


def test_sha256_do_node_e_conferida(base, monkeypatch):
    """Zip com conteudo diferente do publicado: descartado, com erro claro."""
    zipf = base / "Remotion" / "_download" / remotion.NODE_ZIP
    zipf.parent.mkdir(parents=True)
    with zipfile.ZipFile(zipf, "w") as z:
        z.writestr("node-%s-win-x64/node.exe" % remotion.NODE_VERSAO, b"falso")
    assert hashlib.sha256(zipf.read_bytes()).hexdigest() != remotion.NODE_SHA256
    monkeypatch.setattr(remotion, "_baixar", lambda *a, **k: pytest.fail("nao devia baixar: o zip ja existe"))
    capturado = {}

    def iniciar(tipo, etapas, alvo, pid=None):
        class T:
            id = "t2"
            def etapa(self, i, msg=""): capturado["etapa"] = (i, msg)
            def progresso_na_etapa(self, f, msg=""): pass
        try:
            alvo(T())
        except RuntimeError as e:
            capturado["erro"] = str(e)
        return {"id": "t2"}
    monkeypatch.setattr(tarefas, "iniciar", iniciar)
    monkeypatch.setattr(tarefas, "cancelado", lambda tid: False)
    remotion.instalar(True)
    assert "SHA-256" in capturado["erro"] and "descartado" in capturado["erro"]
    assert not zipf.exists()
    assert not (base / "Remotion" / "node" / "node.exe").exists()


def test_remover_apaga_tudo_e_tira_o_aceite(base, monkeypatch):
    _aceitar(); _pecas(base)
    assert remotion.estado()["pronto"]
    r = remotion.remover()
    assert r["ok"] and r["removido"]
    assert not (base / "Remotion").exists()
    assert remotion.aceito() is False and remotion.estado()["pronto"] is False


# ========================================================= obrigatorio ======
def test_obrigatorio_e_bloqueio_dizem_o_que_falta_e_como_resolver(base, monkeypatch):
    """A edicao automatica e os modelos exigem o Remotion. `bloqueio()` e a
    frase que a ferramenta/rota devolve; tem de dizer o que falta E o que
    fazer, em cada situacao."""
    e = remotion.estado()
    assert e["obrigatorio"] is True
    b = remotion.bloqueio()
    assert b and "nao instalado" in b and "edicao automatica" in b and "modelos" in b
    assert "Configuracao > Motion graphics" in b and "Instalar agora" in b
    assert e["bloqueio"] == b
    # aceitou, mas as pecas nao estao la: manda reinstalar e diz o que falta
    _aceitar()
    b = remotion.bloqueio()
    assert "incompleta" in b and "Chrome Headless Shell" in b and "Node.js" in b
    assert "Baixar e instalar de novo" in b
    # instalacao em curso: pede para esperar e diz a etapa
    original = tarefas.do_projeto
    monkeypatch.setattr(tarefas, "do_projeto", lambda pid: [
        {"id": "t9", "etapa": 3, "etapas": [{"nome": n} for n in remotion.ETAPAS_INSTALACAO]}]
        if pid == "__remotion__" else [])
    b = remotion.bloqueio()
    assert "sendo instalado" in b and "Baixando o Remotion (npm)" in b and "Espere" in b
    assert remotion.estado()["bloqueio"] == b
    monkeypatch.setattr(tarefas, "do_projeto", original)
    # pronto: nada bloqueia
    _pecas(base)
    assert remotion.bloqueio() is None
    assert remotion.estado()["bloqueio"] is None and remotion.estado()["obrigatorio"] is True


# ================================================================ poda ======
def _instalacao_falsa(base: Path, com_bundler: bool = True) -> Path:
    """Pecas + node/npm + o que a poda deve tirar (cache do webpack, mapas) e
    o que ela NAO pode tirar (renderer, Chrome, site)."""
    proj = _pecas(base)
    npm = base / "Remotion" / "node" / "node_modules" / "npm" / "bin" / "npm-cli.js"
    npm.parent.mkdir(parents=True, exist_ok=True); npm.write_bytes(b"x")
    nm = proj / "node_modules"
    if com_bundler:
        for rel in ("@remotion/bundler/package.json", "@remotion/cli/remotion-cli.js", "webpack/package.json"):
            f = nm / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x")
    (nm / ".cache" / "webpack").mkdir(parents=True, exist_ok=True)
    (nm / ".cache" / "webpack" / "0.pack").write_bytes(b"c" * 300_000)
    (proj / "site" / "bundle.js").write_bytes(b"js")
    (proj / "site" / "bundle.js.map").write_bytes(b"m" * 200_000)
    (nm / "@remotion" / "renderer" / "dist").mkdir(parents=True, exist_ok=True)
    (nm / "@remotion" / "renderer" / "dist" / "index.js").write_bytes(b"js")
    (nm / "@remotion" / "renderer" / "dist" / "index.js.map").write_bytes(b"m" * 100_000)
    return proj


def _podar_de_mentira(proj: Path):
    """O que o `npm prune --omit=dev` de verdade faz: tira as devDependencies."""
    for rel in ("@remotion/bundler", "@remotion/cli", "webpack"):
        shutil.rmtree(proj / "node_modules" / rel, ignore_errors=True)


def test_poda_roda_npm_prune_e_apaga_cache_e_mapas_sem_tocar_nas_pecas(base, monkeypatch):
    _aceitar(); proj = _instalacao_falsa(base)
    comandos = []

    def rodar(cmd, cwd, t, cancelado, rotulo, **k):
        comandos.append((rotulo, [str(c) for c in cmd], Path(cwd)))
        if rotulo == "npm prune":
            _podar_de_mentira(proj)
        return ""
    monkeypatch.setattr(remotion, "_rodar", rodar)
    r = remotion.podar()
    assert [c[0] for c in comandos] == ["npm prune"]
    rotulo, cmd, cwd = comandos[0]
    assert cmd[0].endswith("node.exe") and cmd[1].endswith("npm-cli.js") and cwd == proj
    assert cmd[2:4] == ["prune", "--omit=dev"] and "--loglevel=error" in cmd
    # saiu: cache do webpack e bundler
    assert not (proj / "node_modules" / ".cache").exists()
    assert remotion._bundler() is None and remotion._cli() is None
    # ficou: tudo o que o render usa -- inclusive o mapa do site: o renderer
    # abre site/bundle.js.map em todo render (medido em 11/10/2026: sem ele,
    # ENOENT e o render falha)
    assert (proj / "site" / "bundle.js").exists() and (proj / "site" / "index.html").exists()
    assert (proj / "site" / "bundle.js.map").exists()
    assert (proj / "node_modules" / "@remotion" / "renderer" / "dist" / "index.js.map").exists()
    assert (proj / "node_modules" / "@remotion" / "renderer" / "dist" / "index.js").exists()
    assert remotion._renderer() is not None and remotion._chrome() is not None
    assert remotion.estado()["pronto"] is True and remotion.site_atualizado() is True
    assert r["antes_mb"] >= r["depois_mb"] >= 0
    # idempotente: podar de novo nao quebra nada
    comandos.clear()
    remotion.podar()
    assert remotion.estado()["pronto"] is True and [c[0] for c in comandos] == ["npm prune"]


def test_poda_que_tira_o_renderer_e_erro_claro(base, monkeypatch):
    """Se alguem puser o renderer em devDependencies, a poda o apagaria: o
    erro tem de dizer isso, nao 'render falhou' dez minutos depois."""
    _aceitar(); proj = _instalacao_falsa(base)

    def rodar(cmd, cwd, t, cancelado, rotulo, **k):
        shutil.rmtree(proj / "node_modules" / "@remotion" / "renderer")
        return ""
    monkeypatch.setattr(remotion, "_rodar", rodar)
    with pytest.raises(remotion.ErroRemotion) as ex:
        remotion.podar()
    assert ex.value.codigo == "poda" and "renderer" in str(ex.value) and "package.json" in str(ex.value)


def test_recompilar_depois_da_poda_reinstala_o_bundler_e_poda_de_novo(base, monkeypatch):
    """O VOX atualizou e as composicoes mudaram: a fila recompila. O bundler
    foi podado, entao `npm install` (NUNCA `npm ci`: ele apaga o node_modules
    e levaria o Chrome junto) o traz de volta, compila e poda de novo."""
    _aceitar(); proj = _instalacao_falsa(base, com_bundler=False)
    (proj / "site" / ".vox-assinatura").write_text("velha", encoding="utf-8")
    assert remotion.site_atualizado() is False and remotion._bundler() is None
    comandos = []

    def rodar(cmd, cwd, t, cancelado, rotulo, **k):
        cmd = [str(c) for c in cmd]
        comandos.append(rotulo)
        if rotulo.startswith("npm install"):
            assert cmd[2] == "install" and "--include=dev" in cmd and "--no-save" in cmd
            assert "ci" not in cmd
            for rel in ("@remotion/bundler/package.json", "@remotion/cli/remotion-cli.js"):
                f = proj / "node_modules" / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x")
            for n in json.loads((proj / "package.json").read_text(encoding="utf-8"))["dependencies"]:
                f = proj / "node_modules" / Path(*n.split("/")) / "package.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"{}")
        elif rotulo == "compilacao":
            assert cmd[1] == "bundle.mjs" and remotion._bundler() is not None, "compilou sem o bundler"
            (proj / "node_modules" / ".cache").mkdir(exist_ok=True)
        elif rotulo == "npm prune":
            assert "--omit=dev" in cmd
            _podar_de_mentira(proj)
        else:
            pytest.fail("comando inesperado: %s" % rotulo)
        return ""
    monkeypatch.setattr(remotion, "_rodar", rodar)
    assert remotion.garantir_site() is True
    assert comandos == ["npm install (bundler)", "compilacao", "npm prune"]
    assert remotion.site_atualizado() is True
    assert remotion._bundler() is None and not (proj / "node_modules" / ".cache").exists()
    assert remotion._chrome() is not None and remotion._renderer() is not None
    # com o site em dia nao faz nada
    comandos.clear()
    assert remotion.garantir_site() is False and comandos == []
    # com o bundler ainda la (instalacao nova), compilar nao reinstala
    for rel in ("@remotion/bundler/package.json", "@remotion/cli/remotion-cli.js"):
        f = proj / "node_modules" / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"x")
    (proj / "site" / ".vox-assinatura").write_text("velha", encoding="utf-8")
    comandos.clear()
    remotion.compilar_site()
    assert comandos == ["compilacao"]


def test_package_json_do_remotion_separa_bundler_de_renderer():
    """A poda so funciona se o package.json disser o que e de compilar e o
    que e de renderizar -- e o package-lock tem de concordar, senao o
    `npm ci` recusa."""
    pj = json.loads((RAIZ / "_remotion" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((RAIZ / "_remotion" / "package-lock.json").read_text(encoding="utf-8"))
    assert {"@remotion/bundler", "@remotion/cli"} <= set(pj["devDependencies"])
    for prod in ("@remotion/renderer", "remotion", "react", "react-dom"):
        assert prod in pj["dependencies"], prod
    assert not set(pj["devDependencies"]) & set(pj["dependencies"])
    raiz = lock["packages"][""]
    assert raiz["dependencies"] == pj["dependencies"]
    assert raiz["devDependencies"] == pj["devDependencies"]
    pk = lock["packages"]
    assert pk["node_modules/@remotion/bundler"].get("dev") is True
    assert pk["node_modules/webpack"].get("dev") is True
    for prod in ("@remotion/renderer", "remotion", "react", "react-dom",
                 *pk["node_modules/@remotion/renderer"]["dependencies"]):
        assert not pk["node_modules/" + prod].get("dev"), "%s seria podado" % prod
    # o bundle.mjs nao deve ser chamado sem o bundler: e o que garante_ferramentas faz
    assert "bundle.mjs" in remotion.ARQUIVOS_NOSSOS


# ================================================================ fila ======
def test_adicionar_motion_entra_na_fila_e_a_fila_grava_o_resultado(base, monkeypatch):
    import cofre
    _aceitar(); _pecas(base)
    (base / "p").mkdir(); ctx = Ctx(base / "p")
    monkeypatch.setattr(cofre, "chave_remotion", lambda: "rk_minha")
    chamadas = []

    def render(tipo, props, destino, licenca=None, progresso=None, **k):
        chamadas.append((tipo, props, Path(destino), licenca))
        progresso(0.5)
        Path(destino).write_bytes(b"webm")
        return {"arquivo": Path(destino).name, "segundos": 12.3, "quadros": 90}
    monkeypatch.setattr(remotion, "renderizar", render)
    gravados = []
    remotion.FILA.ao_terminar = lambda pid, mid, campos: gravados.append((pid, mid, campos))

    resumo, patch = ferramentas.executar("adicionar_motion", {
        "tipo": "titulo", "texto": "SAIDINHA", "t0": 2.0, "t1": 5.0, "entrada": "subir"}, ctx.como_dict())
    assert "fila" in resumo
    m = ctx.p["motion"][0]
    assert m["id"] == "mo1" and m["estado"] == "fila" and m["arquivo"].startswith("motion_titulo_")
    # a fila termina em segundo plano
    fim = time.time() + 10
    while not gravados and time.time() < fim:
        time.sleep(0.05)
    assert gravados, "a fila nao chamou o callback"
    pid, mid, campos = gravados[0]
    assert pid == "t" and mid == "mo1" and campos["estado"] == "ok" and campos["render_s"] == 12.3
    tipo, props, destino, lic = chamadas[0]
    assert tipo == "titulo" and lic == "rk_minha" and props["segundos"] == 3.0 and props["entrada"] == "subir"
    assert destino == base / "p" / "midia" / m["arquivo"] and destino.exists()
    sit = remotion.FILA.situacao("mo1")
    assert sit["estado"] == "ok" and sit["progresso"] == 1.0


def test_render_que_falha_vira_falhou_sem_derrubar_a_fila(base, monkeypatch):
    import cofre
    _aceitar(); _pecas(base)
    (base / "p").mkdir(); ctx = Ctx(base / "p")
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    vez = {"n": 0}

    def render(tipo, props, destino, licenca=None, progresso=None, **k):
        vez["n"] += 1
        if vez["n"] == 1:
            raise remotion.ErroRemotion("o Remotion nao conseguiu renderizar o titulo: Chrome crashed",
                                        acao="A exportacao segue sem este efeito.")
        Path(destino).write_bytes(b"webm")
        return {"arquivo": Path(destino).name, "segundos": 1.0, "quadros": 30}
    monkeypatch.setattr(remotion, "renderizar", render)
    gravados = []
    remotion.FILA.ao_terminar = lambda pid, mid, campos: gravados.append((mid, campos))
    ferramentas.executar("adicionar_motion", {"tipo": "titulo", "texto": "a", "t0": 1, "t1": 4}, ctx.como_dict())
    ferramentas.executar("adicionar_motion", {"tipo": "card_noticia", "titulo": "b", "t0": 5, "t1": 8}, ctx.como_dict())
    fim = time.time() + 10
    while len(gravados) < 2 and time.time() < fim:
        time.sleep(0.05)
    assert [g[0] for g in gravados] == ["mo1", "mo2"]
    assert gravados[0][1]["estado"] == "falhou" and "Chrome crashed" in gravados[0][1]["erro"]
    assert gravados[1][1]["estado"] == "ok"                   # a fila continuou


def test_adicionar_motion_valida_antes_de_enfileirar(base, monkeypatch):
    _aceitar(); _pecas(base)
    (base / "p").mkdir(); ctx = Ctx(base / "p")
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda *a, **k: pytest.fail("nao devia enfileirar"))
    for args in ({"tipo": "titulo", "t0": 1, "t1": 1.5, "texto": "x"},
                 {"tipo": "titulo", "t0": 1, "t1": 4},
                 {"tipo": "contador", "t0": 1, "t1": 4},
                 {"tipo": "foguete", "t0": 1, "t1": 4}):
        with pytest.raises(ferramentas.ErroFerramenta):
            ferramentas.executar("adicionar_motion", args, ctx.como_dict())
    assert "motion" not in ctx.p


# ============================================================ exportacao =====
def test_arquivos_motion_avisa_pendente_falho_e_sumido(tmp_path):
    import app
    (tmp_path / "midia").mkdir()
    (tmp_path / "midia" / "ok.webm").write_bytes(b"w")
    q = {"motion": [
        {"id": "mo1", "tipo": "titulo", "arquivo": "ok.webm", "t0": 1, "t1": 4, "estado": "ok"},
        {"id": "mo2", "tipo": "card", "arquivo": "sumiu.webm", "t0": 5, "t1": 8, "estado": "ok"},
        {"id": "mo3", "tipo": "contador", "arquivo": "c.webm", "t0": 9, "t1": 12, "estado": "falhou",
         "erro": "Chrome crashed"},
        {"id": "mo4", "tipo": "lower_third", "arquivo": "l.webm", "t0": 13, "t1": 16, "estado": "fila"},
    ]}
    caminhos, avisos = app.arquivos_motion(q, tmp_path)
    assert list(caminhos) == ["mo1"]
    assert len(avisos) == 3
    assert "nao existe" in avisos[0] and "Chrome crashed" in avisos[1] and "fila" in avisos[2]


def test_grafo_compoe_o_webm_com_alfa_no_tempo_da_saida(tmp_path):
    w = tmp_path / "m.webm"; w.write_bytes(b"w")
    q = {"video": {"duracao": 20.0, "fps": 30}, "auto": {}, "fundo": {"modo": "nenhum"},
         "cortes": [], "elementos": [],
         "motion": [{"id": "mo1", "tipo": "titulo", "arquivo": "m.webm", "t0": 4.0, "t1": 7.0},
                    {"id": "mo2", "tipo": "card", "arquivo": "x.webm", "t0": 9.0, "t1": 12.0}]}
    entradas, vf, _ = grafo.montar(q, None, None, None, 1080, 1920, None, None, {}, None,
                                   pngs_elementos={}, caminhos_motion={"mo1": w})
    planas = [" ".join(e) for e in entradas]
    assert sum("libvpx-vp9" in e and "m.webm" in e for e in planas) == 1
    assert "[commo0]" in vf and "enable='between(t,4.000,7.000)'" in vf
    assert "commo1" not in vf
    _, vf2, _ = grafo.montar(q, None, None, [[2.0, 20.0]], 1080, 1920, None, None, {}, None,
                             pngs_elementos={}, caminhos_motion={"mo1": w})
    assert "enable='between(t,2.000,5.000)'" in vf2


# ============================================================== pacote ======
def test_instalador_nao_leva_remotion_e_leva_o_nosso_codigo():
    for proibido in ("_remotion/node", "_remotion/runtime", "_remotion/chrome", "_remotion/site"):
        assert proibido not in empacotar.INCLUIR
    for nosso in ("_remotion/src", "_remotion/public", "_remotion/package.json",
                  "_remotion/package-lock.json", "_remotion/bundle.mjs", "_remotion/render.cjs"):
        assert nosso in empacotar.INCLUIR, nosso
    # node_modules continua barrado pelo filtro geral; node/ simplesmente nao
    # esta em INCLUIR (o empacotador copia so o que INCLUIR lista)
    assert not empacotar._limpo(Path("_remotion/node_modules/react/index.js"))
    assert empacotar._limpo(Path("_remotion/src/Titulo.tsx"))


def test_conferencia_do_pacote_barra_remotion_dentro(tmp_path):
    r = tmp_path / "_remotion"; (r / "src").mkdir(parents=True)
    for a in ("package.json", "package-lock.json", "bundle.mjs", "render.cjs"):
        (r / a).write_text("x")
    (r / "src" / "Root.tsx").write_text("x")
    assert empacotar.conferir_remotion(r) == []
    (r / "node" / "node.exe").parent.mkdir(parents=True); (r / "node" / "node.exe").write_bytes(b"x")
    erros = empacotar.conferir_remotion(r)
    assert erros and "nao distribui" in erros[0]


def test_cancelar_mata_o_subprocesso_mesmo_sem_saida(tmp_path):
    """npm ci fica mudo ate o fim; o cancelamento tem de agir mesmo assim."""
    import sys as _sys
    class T:
        def progresso_na_etapa(self, f, msg=""): pass
    pedido = {"n": 0}

    def cancelado():
        pedido["n"] += 1
        return pedido["n"] > 3            # ~1 s depois de comecar
    t0 = time.time()
    with pytest.raises(remotion._Cancelado):
        remotion._rodar([_sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, T(),
                        cancelado, "dormindo")
    assert time.time() - t0 < 10, "o cancelamento esperou o processo terminar"
