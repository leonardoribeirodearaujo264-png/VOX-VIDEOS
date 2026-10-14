"""Monta o pacote que o cliente baixa.

Rode do lado de QUEM VENDE, nunca na maquina do cliente:

    python empacotar.py              # ZIP enxuto (~45 MB), baixa o resto
    python empacotar.py --completo   # ZIP com tudo dentro (~1 GB), sem internet

A diferenca entre os dois:

  ENXUTO     carrega so o editor e a interface ja construida. Na primeira
             execucao o INSTALAR.bat baixa Python, bibliotecas e FFmpeg dos
             sites oficiais. Precisa de internet boa, leva de 5 a 15 min.

  COMPLETO   carrega tambem _python/ e _ffmpeg/, se existirem nesta maquina.
             Instala em ~3 min e funciona offline. O arquivo fica grande
             demais para e-mail -- vai por link.

POR QUE A INTERFACE VAI PRONTA: construir exige Node.js, que e ferramenta de
programador. Nenhum cliente tem motivo para instalar Node por causa de um
editor de video. O `dist` e gerado aqui, uma vez, e viaja no pacote.

POR QUE O FFMPEG NAO VAI NO ENXUTO: o build usado inclui libx264, que e GPL.
Distribuir o binario dentro de um produto fechado exige oferecer o codigo
correspondente. Deixando o instalador baixar do site oficial, o cliente o
recebe de quem o publica, com licenca e fonte no mesmo lugar. Ver
THIRD_PARTY_LICENSES.md antes de mudar isto.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
SAIDA = RAIZ / "_pacote"
NOME = "VOX-Videos"

# O que o cliente precisa receber. Caminho relativo a raiz.
INCLUIR = [
    "backend", "motor", "presets", "_fontes", "_elementos/icones",
    # Editar com IA: elementos 3D (webm com alfa + json da face) e a pasta
    # do agente (prompt, skills com licenca conferida, LICENCAS.md)
    "_elementos/3d", "_agente",
    # Troca de cenario (Etapa 4): biblioteca licenciada (CC0 + procedurais)
    # com LICENCAS.md; cenarios.listar() so oferece o que tem linha na tabela
    "_cenarios",
    # Motion graphics (Remotion): o VOX NAO distribui o Remotion. Vai so o
    # NOSSO codigo (composicoes, package.json + lock, scripts); Node, pacotes
    # do Remotion e Chrome sao baixados pelo usuario ao ativar (remotion.py).
    "_remotion/src", "_remotion/public", "_remotion/package.json",
    "_remotion/package-lock.json", "_remotion/bundle.mjs", "_remotion/render.cjs",
    "_remotion/remotion.config.ts", "_remotion/tsconfig.json", "_remotion/LICENCAS.md",
    # aliases das legendas de pacote (bundle.mjs e remotion.config.ts importam);
    # faltou no 1.2.3 #20: "Could not resolve ./webpack-legendas.mjs"
    "_remotion/webpack-legendas.mjs",
    "frontend/dist",
    "vox.pyw",
    "INSTALAR.bat", "START-VOX-VIDEOS.bat", "STOP-VOX-VIDEOS.bat",
    "DESINSTALAR.bat", "requirements.txt",
    "README.md", "TERMOS.md", "THIRD_PARTY_LICENSES.md", "PENDENCIAS.md",
]

# Nunca, em hipotese alguma. A primeira linha e a que importa: projects/
# guarda video de cliente real.
JAMAIS = {
    "projects", "_tmp", "_uso", "_instalacao", "node_modules", ".git",
    # videos de referencia e a analise deles: material de estudo, nao produto
    "_referencias",
    ".venv", "python-ref.txt", ".env", "_pacote", "_backup",
    # cache de icones ja rasterizados: nao e conteudo do produto, e foi ele
    # que escondeu a falha do rasterizador num teste que dizia "HTTP 200".
    # Se viajasse no pacote, esconderia a mesma falha na maquina do cliente.
    "cache",
}

# Dependencias que o app NAO importa em lugar nenhum e que so entraram de
# carona. Medido em 09/10/2026: 353 MB. O teste em
# _motion/_tmp/testar_corte_deps.py esconde todas elas e prova que o app
# importa, que o onnxruntime carrega o u2netp e que a inferencia roda.
#
# `rembg` lidera a lista porque ele nunca participou do recorte: servia so
# para BAIXAR os pesos, e o instalador ja os entrega prontos.
#
# `pip`, `setuptools` e `wheel` existem para INSTALAR pacote. Num pacote
# fechado nao ha o que instalar, e deixa-los dentro so da ao cliente uma
# forma de quebrar a propria instalacao.
SEM_USO = {
    "rembg", "scipy", "scipy.libs", "skimage", "numba", "llvmlite",
    "networkx", "pymatting", "pooch",
    # `jsonschema` SAIU desta lista em 10/10/2026: o mcp (Claude Agent SDK)
    # o importa na carga. Com ele cortado, "Editar com IA" morria no import.
    "gradio", "gradio_client", "aiohttp", "watchdog",
    # NAO acrescente `click` nem `tqdm` aqui. Eles parecem dependencia de
    # CLI do rembg, e nao sao: o uvicorn importa `click` no topo do
    # uvicorn/main.py, e o faster-whisper importa `tqdm`. Removi os dois
    # em 09/10/2026 e o servidor parou de subir -- com a agravante de o
    # conferir.py dizer "tudo certo", porque ele nao importava uvicorn.
    "pip", "setuptools", "wheel", "pkg_resources", "_distutils_hack",
    # framework de teste: entrou aqui para rodar a suite, nao tem o que
    # fazer na maquina do cliente.  NAO entra nesta lista: o
    # huggingface_hub, que o faster-whisper usa, o importa em execucao.
    "pytest", "_pytest", "pluggy", "iniconfig",
}

# Ruido que so pesa.
# _examples: numpy traz numpy/random/_examples/numba -- exemplos de codigo,
# nao o pacote numba. A varredura do CI e por NOME e barrou o pacote por
# causa dele (execucao #5 da v1.0.5). Exemplo nao tem o que fazer no
# cliente.
LIXO = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache",
        "_examples"}

# Presets feitos por QUEM EDITA nesta instalacao, nao pelo produto.
# Um deles guardava o @ de uma cliente real: se viajasse no pacote, viraria a
# marca d'agua padrao de todo mundo que instalasse o editor. O .gitignore ja
# barrava isso no repositorio; faltava barrar aqui, no pacote -- a mesma
# falha, em dois lugares diferentes.
def _preset_do_usuario(rel: pathlib.Path) -> bool:
    partes = rel.parts
    if partes[:1] != ("presets",) or rel.suffix != ".json":
        return False
    if len(partes) == 2:          # presets/<qualquer>.json
        return True
    return rel.name.startswith("_")   # presets/legendas/_meu_padrao.json


def _sem_uso(p: Path) -> bool:
    """O caminho esta dentro de um pacote que o app nao importa?

    Compara so o nome imediatamente depois de site-packages, para nao
    cortar por engano um arquivo que apenas CITE um desses nomes.
    """
    partes = p.parts
    for i, parte in enumerate(partes):
        if parte == "site-packages" and i + 1 < len(partes):
            alvo = partes[i + 1]
            raiz = alvo.split("-")[0].split(".")[0]
            return alvo in SEM_USO or raiz in SEM_USO
    return False


def _limpo(p: Path) -> bool:
    partes = set(p.parts)
    if partes & JAMAIS or partes & LIXO:
        return False
    if _sem_uso(p):
        return False
    # Um .pth orfao de pacote removido faz o Python imprimir
    # ModuleNotFoundError em TODA execucao -- inclusive na primeira do
    # cliente. Por isso os .pth de pacote CORTADO (setuptools:
    # distutils-precedence.pth) saem. Mas o .pth de pacote que FICA e
    # parte dele: o pywin32 so e importavel pelo pywin32.pth (poe win32/,
    # win32/lib/ e pythonwin/ no sys.path), e o `mcp` do Claude Agent SDK
    # importa `pywintypes` na carga -- sem o .pth o backend nao subia dentro
    # do pacote (esteira v1.2.0, 12/10/2026; o conferir.py pegou).
    if p.suffix == ".pth" and "site-packages" in p.parts:
        raiz = p.stem.split("-")[0].split(".")[0]
        return not (p.name == "distutils-precedence.pth" or raiz in SEM_USO)
    # _python/Scripts/ sao atalhos de console criados pelo pip (tqdm.exe,
    # wheel.exe, uvicorn.exe...). O app nunca os chama -- ele importa os
    # modulos. Varios apontam para pacotes que o corte removeu, entao
    # rodariam com erro se o cliente clicasse neles por curiosidade.
    if "Scripts" in p.parts and "_python" in p.parts:
        return False
    if _preset_do_usuario(p):
        return False
    if p.name.startswith("_app_v1") or p.name.startswith("_App_v1"):
        return False  # backup antigo, com caminho de maquina dentro
    return p.suffix not in {".pyc", ".pyo", ".log"}


def construir_interface() -> None:
    dist = RAIZ / "frontend" / "dist" / "index.html"
    print("[1/4] construindo a interface...")
    r = subprocess.run("npm run build", cwd=RAIZ / "frontend", shell=True,
                       capture_output=True, text=True)
    if r.returncode != 0 or not dist.exists():
        print(r.stdout[-2000:])
        print(r.stderr[-2000:], file=sys.stderr)
        raise SystemExit("a interface nao foi construida -- pacote abortado")
    print("      ok")


def reunir(completo: bool) -> Path:
    destino = SAIDA / NOME
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)

    alvos = list(INCLUIR)
    if completo:
        for extra in ("_python", "_ffmpeg", "_modelos", "models"):
            if (RAIZ / extra).exists():
                alvos.append(extra)
            else:
                print("      aviso: %s nao existe aqui, ficou de fora" % extra)

    print("[2/4] reunindo arquivos...")
    n = 0
    for rel in alvos:
        origem = RAIZ / rel
        if not origem.exists():
            print("      FALTA: %s" % rel)
            continue
        if origem.is_file():
            alvo = destino / rel
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, alvo)
            n += 1
            continue
        for f in origem.rglob("*"):
            if not f.is_file():
                continue
            r = f.relative_to(RAIZ)
            if not _limpo(r):
                continue
            alvo = destino / r
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, alvo)
            n += 1
    print("      %d arquivos" % n)
    return destino


def conferir(destino: Path, permitir_exemplo: bool = False) -> None:
    """Ultima trava antes de o pacote sair. Falhar aqui e barato."""
    print("[3/4] conferindo...")
    erros = []

    vazou = [p for p in destino.rglob("*")
             if set(p.relative_to(destino).parts) & JAMAIS]
    if vazou:
        erros.append("material que nao podia sair: %s"
                     % ", ".join(str(p.relative_to(destino)) for p in vazou[:5]))

    midia = [p for p in destino.rglob("*")
             if p.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".wav"}]
    if midia:
        erros.append("VIDEO DE CLIENTE no pacote: %s"
                     % ", ".join(p.name for p in midia[:5]))

    pessoais = [p for p in destino.rglob("*.json")
                if _preset_do_usuario(p.relative_to(destino))]
    if pessoais:
        erros.append("preset pessoal no pacote (pode conter @ de cliente): %s"
                     % ", ".join(p.name for p in pessoais))

    for obrigatorio in ("frontend/dist/index.html", "INSTALAR.bat",
                        "THIRD_PARTY_LICENSES.md", "TERMOS.md", "README.md",
                        "backend/app.py", "motor/caminhos.py",
                        "requirements.txt"):
        if not (destino / obrigatorio).exists():
            erros.append("falta o arquivo obrigatorio: %s" % obrigatorio)

    import re
    # As fronteiras importam: sem elas, um blob base64 de fonte dentro do
    # PIL casa com AKIA+16 por coincidencia e aborta o pacote inteiro.
    # Chave de verdade aparece isolada, nao no meio de uma corrida base64.
    suspeitas = re.compile(
        r"(?<![A-Za-z0-9])sk-ant-[A-Za-z0-9_\-]{20,}"
        r"|(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{36}(?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{50,}"
        # ativacao por e-mail: a chave de servico do Supabase e a PRIVADA
        # Ed25519 (prefixo DER pkcs8) nunca podem viajar no app
        r"|(?<![A-Za-z0-9])sb_secret_[A-Za-z0-9_\-]{20,}"
        r"|MC4CAQAwBQYDK2VwBCIEI")
    for f in destino.rglob("*"):
        if f.suffix in {".py", ".js", ".json", ".bat", ".md", ".txt"}:
            try:
                if suspeitas.search(f.read_text(encoding="utf-8",
                                                errors="ignore")):
                    erros.append("possivel chave de API em %s"
                                 % f.relative_to(destino))
            except OSError:
                pass

    # O corte tem de ter acontecido de fato
    sp = destino / "_python" / "Lib" / "site-packages"
    if sp.exists():
        for proibido in ("rembg", "scipy", "numba", "llvmlite", "skimage",
                         "pip", "setuptools"):
            if (sp / proibido).exists():
                erros.append("pacote sem uso entrou no pacote: " + proibido)

    # Modelo que nada usa, 171 MB
    if list(destino.rglob("isnet-general-use*")):
        erros.append("isnet-general-use entrou no pacote (nada o usa)")

    # Editar com IA: o motor do agente tem de viajar junto (o cliente nao
    # instala nada), e nada que o cliente ve pode chamar o produto de
    # terceiro pelo nome -- a marca permitida e "powered by Claude".
    if sp.exists():
        exe = sp / "claude_agent_sdk" / "_bundled" / "claude.exe"
        if not exe.exists():
            erros.append("o motor do Editar com IA (claude_agent_sdk/_bundled/claude.exe) "
                         "nao entrou no pacote")
        for dep in ("claude_agent_sdk", "mcp", "jsonschema", "anyio"):
            if not (sp / dep).exists():
                erros.append("dependencia do Editar com IA faltando: " + dep)
    erros += conferir_skills(destino / "_agente")
    erros += conferir_marca(destino)
    erros += conferir_remotion(destino / "_remotion")

    # O segredo de exemplo nao pode sair daqui: com ele, qualquer pessoa
    # que leia o codigo emite a propria chave.
    lic = destino / "backend" / "licenca.py"
    if lic.exists() and not permitir_exemplo:
        t = lic.read_text(encoding="utf-8", errors="ignore")
        if 'VOX_SEGREDO_LICENCA", _EXEMPLO' in t:
            erros.append("o pacote saiu com o segredo de licenca de exemplo")

    if erros:
        for e in erros:
            print("      ERRO: %s" % e)
        raise SystemExit("pacote abortado")
    print("      ok")


# Licencas que permitem redistribuir a skill dentro de um produto vendido.
# CC-BY-SA, GPL e AGPL ficam FORA de proposito: herdariam a licenca ou
# obrigariam a abrir o codigo do editor.
LICENCAS_OK = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC",
               "CC0-1.0", "CC-BY-4.0", "Unlicense"}


def _licenca_da_skill(pasta: Path) -> str | None:
    """`license:` do cabecalho YAML do SKILL.md, ou o nome no arquivo LICENSE."""
    sk = pasta / "SKILL.md"
    if sk.exists():
        t = sk.read_text(encoding="utf-8", errors="ignore")
        if t.startswith("---"):
            cab = t.split("---", 2)[1]
            for linha in cab.splitlines():
                if linha.strip().lower().startswith("license:"):
                    return linha.split(":", 1)[1].strip().strip("\"'")
    for nome in ("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCA", "LICENCA.md"):
        f = pasta / nome
        if f.exists():
            t = f.read_text(encoding="utf-8", errors="ignore")[:600].lower()
            if "mit license" in t:
                return "MIT"
            if "apache license" in t and "2.0" in t:
                return "Apache-2.0"
            if "bsd" in t and "redistribution" in t:
                return "BSD-3-Clause" if "neither the name" in t else "BSD-2-Clause"
            if "isc license" in t:
                return "ISC"
            if "cc0" in t or "creativecommons.org/publicdomain/zero" in t:
                return "CC0-1.0"
            if "unlicense" in t:
                return "Unlicense"
            return "desconhecida"
    return None


def conferir_skills(pasta_agente: Path) -> list[str]:
    """FALHA o pacote se alguma skill nao tem licenca redistribuivel.

    E aqui que o pedido "confira a licenca de cada uma antes de incluir" vira
    barreira, e nao lembrete: uma skill copiada do GitHub sem LICENSE e
    'todos os direitos reservados', e nao pode viajar no instalador.
    """
    erros = []
    skills = pasta_agente / ".claude" / "skills"
    if not skills.exists():
        return erros
    for d in sorted(skills.iterdir()):
        if not d.is_dir():
            continue
        if not (d / "SKILL.md").exists():
            erros.append("skill %s sem SKILL.md" % d.name)
            continue
        lic = _licenca_da_skill(d)
        if lic is None:
            erros.append("skill %s SEM licenca: acrescente `license:` no SKILL.md ou um "
                         "arquivo LICENSE (ver _agente/LICENCAS.md)" % d.name)
        elif lic not in LICENCAS_OK:
            erros.append("skill %s com licenca '%s', que nao permite redistribuir no "
                         "instalador (aceitas: %s)" % (d.name, lic, ", ".join(sorted(LICENCAS_OK))))
    return erros


def conferir_remotion(pasta: Path) -> list[str]:
    """O VOX nao distribui o Remotion: Node, pacotes, Chrome e site compilado
    NAO podem estar no pacote. O nosso codigo (que o usuario compila ao
    ativar) tem de estar."""
    erros = []
    for rel, nome in (("node", "Node.js"), ("runtime", "runtime do Remotion"), ("chrome", "Chrome Headless Shell"),
                      ("site", "site compilado do Remotion"), ("node_modules", "node_modules do Remotion")):
        if (pasta / rel).exists():
            erros.append("o VOX nao distribui o Remotion, mas %s entrou no pacote (_remotion/%s)" % (nome, rel))
    for rel in ("src", "package.json", "package-lock.json", "bundle.mjs", "render.cjs", "webpack-legendas.mjs"):
        if not (pasta / rel).exists():
            erros.append("Remotion: falta o nosso %s em _remotion/ (o usuario compila a partir dele)" % rel)
    return erros


def conferir_marca(destino: Path) -> list[str]:
    """Nada que o cliente ve pode dizer "Claude Code". O que e permitido e
    "powered by Claude". O SDK em si (site-packages) fica de fora da busca:
    e codigo do fornecedor, nao texto nosso."""
    erros = []
    alvos = [destino / "frontend" / "dist", destino / "backend", destino / "_agente",
             destino / "README.md", destino / "TERMOS.md"]
    for raiz in alvos:
        if not raiz.exists():
            continue
        arquivos = [raiz] if raiz.is_file() else [
            f for f in raiz.rglob("*") if f.suffix in (".js", ".html", ".py", ".md", ".txt", ".json")]
        for f in arquivos:
            try:
                t = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if "Claude Code" in t:
                erros.append("texto 'Claude Code' em %s (use 'powered by Claude')"
                             % f.relative_to(destino))
    return erros


def injetar_segredo(destino: Path, permitir_exemplo: bool) -> None:
    """Poe o segredo de licenca real no pacote, lendo do ambiente.

    O segredo tem de viajar DENTRO do pacote: a conferencia e HMAC, entao a
    instalacao do cliente precisa do mesmo valor que o gerador de chaves.
    Mas ele nao pode morar no repositorio, que vai publico. Entao o
    repositorio guarda o valor de exemplo e o segredo de verdade entra aqui,
    na hora de montar o ZIP.

    Sem a variavel definida o empacotamento PARA. Um pacote assinado com o
    segredo de exemplo aceita chave feita por qualquer um que leia o codigo,
    e esse erro so apareceria depois de vendido.
    """
    print("[3/4] injetando o segredo de licenca...")
    segredo = os.environ.get("VOX_SEGREDO_LICENCA", "").strip()
    alvo = destino / "backend" / "licenca.py"
    if not alvo.exists():
        raise SystemExit("backend/licenca.py nao veio para o pacote")

    if not segredo:
        if not permitir_exemplo:
            print()
            print("  O pacote NAO foi gerado: falta o segredo de licenca.")
            print()
            print("  Defina uma vez, numa janela do PowerShell:")
            print()
            print('    [Environment]::SetEnvironmentVariable(')
            print('      "VOX_SEGREDO_LICENCA",')
            print('      [Convert]::ToBase64String(')
            print('        (1..32 | %% { Get-Random -Max 256 })), "User")')
            print()
            print("  Feche e reabra o terminal, e rode o empacotador de")
            print("  novo. Guarde esse valor: e ele que assina as chaves,")
            print("  e trocar depois invalida toda chave ja vendida.")
            print()
            print("  Para um pacote de teste, use --licenca-exemplo.")
            raise SystemExit("pacote abortado: sem segredo de licenca")
        print("      AVISO: usando o segredo de EXEMPLO (--licenca-exemplo).")
        print("      Este pacote nao serve para vender.")
        return

    texto = alvo.read_text(encoding="utf-8")
    velho = 'os.environ.get("VOX_SEGREDO_LICENCA", _EXEMPLO)'
    if velho not in texto:
        raise SystemExit(
            "licenca.py mudou de forma e nao reconheci onde injetar o "
            "segredo -- corrija o empacotador antes de gerar o pacote")
    # A definicao de _EXEMPLO tambem sai: o texto "troque-este-segredo" nao
    # pode existir em lugar nenhum do pacote (a varredura do CI barra, e com
    # razao). O placeholder nunca e igual ao segredo real, entao a conferencia
    # "e o segredo de exemplo?" continua respondendo nao.
    definicao = '_EXEMPLO = "troque-este-segredo-antes-de-vender-vox-videos-2026"'
    if definicao not in texto:
        raise SystemExit(
            "licenca.py mudou a definicao de _EXEMPLO e nao reconheci onde "
            "apagar o texto de exemplo -- corrija o empacotador")
    if '_PACOTE = ""' not in texto:
        raise SystemExit(
            "licenca.py mudou a linha _PACOTE e nao reconheci onde embutir o "
            "segredo -- corrija o empacotador")
    texto = texto.replace(velho,
                          'os.environ.get("VOX_SEGREDO_LICENCA", %r)' % segredo)
    # o embutido ganha da variavel do Windows (ver licenca.py)
    texto = texto.replace('_PACOTE = ""', "_PACOTE = %r" % segredo, 1)
    texto = texto.replace(definicao, '_EXEMPLO = "(exemplo removido no pacote)"')
    alvo.write_text(texto, encoding="utf-8")
    print("      ok (%d caracteres)" % len(segredo))


def provar_que_roda(destino: Path) -> None:
    """Roda o conferir.py DE DENTRO do pacote, com o Python do pacote.

    POR QUE EXISTE: em 09/10/2026 o corte de dependencias removeu `click`,
    que parece coisa de linha de comando e e o que o uvicorn importa no
    topo. O pacote saiu sem servidor. Todas as conferencias estaticas
    passaram -- a lista de arquivos estava certa, o segredo estava certo,
    nada proibido entrou. So faltava o programa funcionar.

    Conferir a lista de ingredientes nao prova que o bolo assa. Esta etapa
    assa.
    """
    py = destino / "_python" / "python.exe"
    if not py.exists():
        print("      (pacote sem Python embutido: nada a provar)")
        return
    print("[4/5] provando que o pacote roda...")
    r = subprocess.run([str(py), "motor/conferir.py"], cwd=str(destino),
                       capture_output=True, text=True, timeout=600)
    saida = (r.stdout or "") + (r.stderr or "")
    for linha in saida.splitlines():
        if linha.strip():
            print("      " + linha.strip()[:96])
    if r.returncode != 0 or "Tudo certo" not in saida:
        raise SystemExit(
            "pacote abortado: o conferir.py falhou DENTRO do pacote")


def zipar(destino: Path, completo: bool) -> Path:
    sufixo = "completo" if completo else "instalador"
    zpath = SAIDA / ("%s-%s.zip" % (NOME, sufixo))
    print("[4/4] compactando...")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(destino.rglob("*")):
            if f.is_file():
                z.write(f, Path(NOME) / f.relative_to(destino))
    mb = zpath.stat().st_size / 1048576
    print("      %s  (%.0f MB)" % (zpath, mb))
    return zpath


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--completo", action="store_true",
                    help="inclui Python, FFmpeg e modelos (instala offline)")
    ap.add_argument("--sem-build", action="store_true",
                    help="reaproveita o dist que ja existe")
    ap.add_argument("--licenca-exemplo", action="store_true",
                    help="pacote de TESTE: aceita o segredo de exemplo")
    a = ap.parse_args()

    SAIDA.mkdir(exist_ok=True)
    if not a.sem_build:
        construir_interface()
    elif not (RAIZ / "frontend" / "dist" / "index.html").exists():
        raise SystemExit("--sem-build pedido, mas nao ha dist construido")

    destino = reunir(a.completo)
    injetar_segredo(destino, a.licenca_exemplo)
    conferir(destino, a.licenca_exemplo)
    provar_que_roda(destino)
    z = zipar(destino, a.completo)

    print()
    print("Pronto. Envie este arquivo:")
    print("  %s" % z)
    print()
    print("O cliente descompacta e da dois cliques em INSTALAR.bat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
