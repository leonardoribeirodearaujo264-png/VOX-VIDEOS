"""Defeitos que ja escaparam para o pacote, agora com teste.

    python -m pytest testes/test_instalacao.py -q

Cada teste aqui corresponde a algo que QUEBROU de verdade em 09/10/2026,
durante o trabalho do instalador. Nenhum deles foi pego pelas conferencias
que existiam, e dois so apareceram com o app ja instalado.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))


# ------------------------------------------------- import que faltava ----
def _modulos_importados(arq: Path) -> set[str]:
    arvore = ast.parse(arq.read_text(encoding="utf-8"))
    nomes = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for a in no.names:
                nomes.add((a.asname or a.name).split(".")[0])
        elif isinstance(no, ast.ImportFrom) and no.module:
            for a in no.names:
                nomes.add(a.asname or a.name)
            nomes.add(no.module.split(".")[0])
    return nomes


def _usa(arq: Path, modulo: str) -> bool:
    arvore = ast.parse(arq.read_text(encoding="utf-8"))
    for no in ast.walk(arvore):
        if (isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name)
                and no.value.id == modulo):
            return True
    return False


ARQUIVOS_PY = sorted(
    [p for p in (RAIZ / "backend").glob("*.py") if not p.name.startswith("_")]
    + [p for p in (RAIZ / "motor").glob("*.py") if not p.name.startswith("_")])


@pytest.mark.parametrize("arq", ARQUIVOS_PY, ids=lambda p: p.name)
def test_quem_usa_caminhos_importa_caminhos(arq):
    """`caption_preview.py` chamava caminhos.ffprobe_exe() sem importar.

    O erro so aparecia quando o app rodava a ferramenta por subprocess, e
    como ninguem conferia o retorno, a galeria de estilos simplesmente
    nunca era gerada -- sem mensagem nenhuma.
    """
    if _usa(arq, "caminhos"):
        assert "caminhos" in _modulos_importados(arq), (
            "%s usa `caminhos.` mas nao o importa" % arq.name)


@pytest.mark.parametrize("arq", ARQUIVOS_PY, ids=lambda p: p.name)
def test_nao_chama_ffmpeg_pelo_nome(arq):
    """O PATH do cliente pode ter outra build, sem libx264 ou sem libass.

    O que roda tem de ser o FFmpeg que veio no instalador.
    """
    texto = arq.read_text(encoding="utf-8")
    for proibido in ('"ffmpeg",', '"ffprobe",', '["ffmpeg"]', '["ffprobe"]'):
        assert proibido not in texto, (
            "%s chama o ffmpeg pelo nome (%s): use caminhos.ffmpeg_exe()"
            % (arq.name, proibido))


# ------------------------------------------------------- caminho do ff ----
def test_ffmpeg_exe_e_absoluto():
    import caminhos
    for f in (caminhos.ffmpeg_exe(), caminhos.ffprobe_exe()):
        assert Path(f).is_absolute() or f in ("ffmpeg", "ffprobe"), f


# ------------------------------------------- video sem fala nao quebra ----
def test_transcricao_vazia_nao_e_erro(tmp_path, monkeypatch):
    """Musica, B-roll ou tela gravada em silencio dao zero palavras.

    Antes, `transcrever` levantava RuntimeError e o "Fazer tudo" morria --
    o cliente importava um video sem fala e nao tinha o que fazer.
    """
    import motor as m

    transcripts = tmp_path / "transcripts"
    transcripts.mkdir()
    (transcripts / "v.json").write_text(
        json.dumps({"words": [], "language_code": "pt"}), encoding="utf-8")

    class Falso:
        returncode = 0
        stdout = "0 words"
        stderr = ""

    # `rodar_ao_vivo` e nao `ferramenta`: a transcricao passou a ser lida
    # linha a linha enquanto roda, para dar progresso num video longo.
    # `ferramenta` so devolve quando o processo acaba, e numa transcricao de
    # meia hora o progresso chegava todo no fim.
    monkeypatch.setattr(m, "rodar_ao_vivo", lambda *a, **k: Falso())
    dados = m.transcrever(tmp_path / "v.mp4", tmp_path / "transcript.json")
    assert dados["words"] == []
    assert (tmp_path / "transcript.json").exists()


def test_sem_json_nenhum_continua_sendo_erro(tmp_path, monkeypatch):
    """Vazio e aceitavel; o motor nao gravar nada nao e."""
    import motor as m

    class Falso:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(m, "rodar_ao_vivo", lambda *a, **k: Falso())
    with pytest.raises(RuntimeError):
        m.transcrever(tmp_path / "v.mp4", tmp_path / "transcript.json")


# ------------------------------------------- detector de rosto opcional ----
def test_preview_sobrevive_sem_detector_de_rosto(monkeypatch):
    """O OpenCV 5 removeu o CascadeClassifier das ligacoes Python.

    O preview de legenda usava-o direto e estourava com AttributeError.
    Sem detector, ele deve escolher o quadro pela luz, nao desistir.
    """
    import caption_preview as cp

    class CvSemCascade:
        pass

    monkeypatch.setitem(sys.modules, "cv2", CvSemCascade())
    assert cp._detector_de_rosto() is None


# ---------------------------------------------- pastas do usuario -------
def test_sugestao_de_pasta_evita_onedrive():
    """Video grande dentro do OneDrive vira upload a cada exportacao."""
    import locais
    assert not locais.dentro_do_onedrive(Path("D:/VOX Videos"))
    assert locais.dentro_do_onedrive(
        Path("C:/Users/x/OneDrive/Documentos/VOX Videos"))


def test_versao_compara_numericamente():
    import versao
    assert versao.mais_nova("1.0.1", "1.0.0")
    assert versao.mais_nova("1.10.0", "1.9.0")   # 10 > 9, nao "1" < "9"
    assert not versao.mais_nova("1.0.0", "1.0.0")
    assert not versao.mais_nova("0.9.9", "1.0.0")


# ------------------------------------------- atualizacao automatica -----
def test_nao_baixa_sem_soma_publicada():
    """Executavel da rede sem conferencia e exatamente como se instala
    coisa ruim na maquina de alguem. Sem soma, nao baixa."""
    import atualizacao as at
    info = {"instalador": {"nome": "x.exe", "url": "https://exemplo/x.exe",
                           "bytes": 10}, "soma_url": None}
    with pytest.raises(at.FalhaNaAtualizacao):
        at.baixar(info)


def test_soma_divergente_apaga_o_arquivo(tmp_path, monkeypatch):
    """Se nao bater, o arquivo some ANTES de o erro subir: nao se deixa um
    executavel de origem duvidosa no disco."""
    import atualizacao as at

    destino = tmp_path / "falso.exe"

    class Resposta:
        def __init__(self, dados):
            self._d = dados
        def read(self, n=-1):
            d, self._d = self._d, b""
            return d
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    monkeypatch.setattr(at, "_soma_publicada", lambda *a: "0" * 64)
    monkeypatch.setattr(at.urllib.request, "urlopen",
                        lambda *a, **k: Resposta(b"conteudo qualquer"))
    info = {"instalador": {"nome": "falso.exe", "url": "https://x/falso.exe",
                           "bytes": 17},
            "soma_url": "https://x/falso.exe.sha256"}
    with pytest.raises(at.FalhaNaAtualizacao):
        at.baixar(info, destino)
    assert not destino.exists(), "o arquivo com soma errada ficou no disco"


def test_le_a_soma_do_arquivo_certo(monkeypatch):
    """O .sha256 pode listar varios arquivos; pegar a linha errada
    aprovaria um binario que nao e o nosso."""
    import atualizacao as at
    texto = ("aaaa  outro.exe\n"
             "bbbb  VOX-Videos-Setup-1.0.0.exe\n")
    monkeypatch.setattr(at, "_pedir", lambda *a, **k: texto.encode())
    assert at._soma_publicada("u", "VOX-Videos-Setup-1.0.0.exe") == "bbbb"


def test_sem_rede_nao_e_erro(monkeypatch):
    """O editor funciona offline; falha de rede nao pode virar aviso."""
    import atualizacao as at

    def estoura(*a, **k):
        raise OSError("sem rede")

    monkeypatch.setattr(at, "_pedir", estoura)
    assert at.ultima() is None


# -------------------------------------------- instalador nao pode travar ---
def test_toda_caixa_do_instalador_respeita_modo_silencioso():
    """`/SUPPRESSMSGBOXES` silencia as caixas DO INNO, nao as do [Code].

    Um MsgBox sem guarda trava a instalacao silenciosa para sempre: no CI a
    esteira fica pendurada esperando um clique que ninguem vai dar, e numa
    instalacao automatizada o administrador ve o processo parado sem
    explicacao. Aqui, quatro ciclos de teste empilharam quatro caixas na
    tela da usuaria.
    """
    iss = (RAIZ / "instalador" / "vox.iss").read_text(encoding="utf-8")
    linhas = iss.splitlines()
    for i, linha in enumerate(linhas):
        sem_comentario = linha.split("{")[0]
        if "MsgBox(" not in sem_comentario:
            continue
        # a guarda pode estar na propria linha ou nas 6 anteriores
        vizinhanca = "\n".join(linhas[max(0, i - 6):i + 1])
        assert "WizardSilent" in vizinhanca, (
            "MsgBox na linha %d do vox.iss sem guarda de WizardSilent()" % (i + 1))


def test_instalador_nao_baixa_em_modo_silencioso():
    """Puxar 130 MB sem ninguem olhando e abusar da maquina alheia."""
    iss = (RAIZ / "instalador" / "vox.iss").read_text(encoding="utf-8")
    assert "if (not WizardSilent()) and TemInternet() then" in iss, (
        "o download do WebView2 precisa ser pulado em modo silencioso")


def test_instalador_le_as_duas_visoes_do_registro():
    """O EdgeUpdate e 32 bits e registra em WOW6432Node; o instalador roda
    em 64 e nao o encontrava. Media: HKLM=0, HKLM32=1 na mesma maquina."""
    iss = (RAIZ / "instalador" / "vox.iss").read_text(encoding="utf-8")
    for vista in ("HKLM32", "HKLM64", "HKCU32", "HKCU64"):
        assert vista in iss, "falta conferir %s" % vista


# ------------------------------------- nenhum subprocesso abre janela ----
@pytest.mark.parametrize("arq", ARQUIVOS_PY, ids=lambda p: p.name)
def test_todo_subprocesso_esconde_a_janela(arq):
    """O app roda sob pythonw.exe, que nao tem console.

    Nessa situacao o Windows cria um console NOVO para cada filho que for
    programa de console -- e ffmpeg, ffprobe e as ferramentas em Python sao
    todos. Uma usuaria viu janelas pretas pulando na frente do editor a
    cada analise de audio e miniatura.

    Nao aparece em desenvolvimento: ali se roda com `python.exe`, que ja
    tem console, e os filhos herdam o dele. So quem abre pelo atalho ve.
    """
    texto = arq.read_text(encoding="utf-8")
    arvore = ast.parse(texto)
    faltando = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        f = no.func
        if not (isinstance(f, ast.Attribute)
                and isinstance(f.value, ast.Name)
                and f.value.id == "subprocess"
                and f.attr in ("run", "Popen", "call", "check_output")):
            continue
        chaves = {k.arg for k in no.keywords if k.arg}
        if "creationflags" not in chaves:
            faltando.append(no.lineno)
    assert not faltando, (
        "%s: subprocess sem creationflags nas linhas %s -- use "
        "caminhos.SEM_JANELA" % (arq.name, faltando))


def test_sem_janela_e_o_sinalizador_certo():
    import caminhos
    import subprocess as sp
    if sys.platform == "win32":
        assert caminhos.SEM_JANELA == sp.CREATE_NO_WINDOW
    else:
        assert caminhos.SEM_JANELA == 0


def test_transcricao_limita_as_threads():
    """ctranslate2 reserva arena POR THREAD; com todos os nucleos o modelo
    estourava com mkl_malloc numa maquina com memoria apertada."""
    fonte = (RAIZ / "motor" / "transcribe_local.py").read_text(encoding="utf-8")
    assert "min(4, (os.cpu_count() or 4) // 2)" in fonte, (
        "a transcricao voltou a usar todos os nucleos")


def test_subir_o_servidor_nao_cria_projects_na_pasta_do_programa(tmp_path, monkeypatch):
    """CI da v1.0.5 (execucao #2): "entrou: projects". garantir_pastas()
    criava a pasta legada dentro do pacote quando o empacotar subia o
    servidor para prova-lo."""
    import caminhos
    raiz = tmp_path / "programa"
    for nome in ("PRESETS_APP", "FONTES", "ICONES", "MODELOS"):
        monkeypatch.setattr(caminhos, nome, raiz / nome.lower())
    monkeypatch.setattr(caminhos, "PROJETOS", raiz / "projects")
    caminhos.garantir_pastas()
    assert not (raiz / "projects").exists(), "a pasta legada voltou a nascer"
    assert (raiz / "presets_app").exists()
    # e nenhuma pasta chamada "cache" (execucao #3 do CI: "entrou: cache")
    assert not list(raiz.rglob("cache")), "cache dentro da pasta do programa"
    assert not hasattr(caminhos, "CACHE_ELEMENTOS"), (
        "o cache dos icones e locais.CACHE_ELEMENTOS; caminhos nao deve ter um")


def test_nenhum_caminho_do_app_se_chama_rembg():
    """Execucao #4 do CI da v1.0.5: "entrou: rembg". Era a pasta dos PESOS
    do recorte, _modelos/rembg -- o nome do baixador, nao do que ela guarda.
    A barreira do pacote barra qualquer item chamado rembg, e esta certa."""
    import re
    for arq in list((RAIZ / "backend").glob("*.py")) + list((RAIZ / "motor").glob("*.py"))             + [RAIZ / ".github" / "workflows" / "instalador.yml", RAIZ / "empacotar.py"]:
        s = arq.read_text(encoding="utf-8")
        assert not re.search(r"""['"]rembg['"]\s*\)?\s*/|/\s*['"]rembg['"]|_modelos[\/]rembg|'_modelos','rembg'""", s), (
            "%s ainda aponta para uma pasta chamada rembg" % arq.name)


def test_nada_do_app_escreve_na_pasta_do_programa():
    """CI da v1.0.5 (#8): depois de desinstalar, a pasta do programa ficava
    para tras com _uso/ e _elementos/cache gerados pelo app. A pasta do
    programa e so leitura; o que o app gera vai para a base (locais)."""
    import re
    for arq in list((RAIZ / "backend").glob("*.py")) + list((RAIZ / "motor").glob("*.py")):
        if arq.name.startswith("_"):
            continue
        s = arq.read_text(encoding="utf-8")
        assert not re.search(r'RAIZ\s*/\s*"_uso"', s), "%s grava uso na pasta do programa" % arq.name
        assert not re.search(r'RAIZ\s*/\s*"_elementos"\s*/\s*"cache"', s), (
            "%s usa cache dentro da pasta do programa" % arq.name)
    import ia, locais
    assert Path(ia.REGISTRO).parent == Path(locais.DADOS)
    iss = (RAIZ / "instalador" / "vox.iss").read_text(encoding="utf-8")
    for nome in ("{app}\_python", "{app}\_uso", "{app}\models"):
        assert nome in iss, "o desinstalador nao apaga " + nome


def test_referencias_de_estilo_nunca_entram_no_pacote():
    """`_referencias/` (videos e analise de terceiros: material de estudo, nao
    produto) esta na lista JAMAIS do empacotador, e o filtro recusa qualquer
    caminho que passe por ela."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import empacotar
    assert "_referencias" in empacotar.JAMAIS
    assert empacotar._limpo(Path("_referencias") / "ref1.mp4") is False
    assert empacotar._limpo(Path("_referencias") / "analise" / "ref1.perfil.json") is False
    assert empacotar._limpo(Path("backend") / "app.py") is True


def test_pth_do_pywin32_fica_no_pacote_e_o_do_setuptools_sai():
    """Esteira v1.2.0 (12/10/2026): o pacote nao subia -- `mcp` importa
    `pywintypes`, que so existe no sys.path pelo pywin32.pth; o empacotador
    cortava TODOS os .pth. Fica o .pth de pacote que viaja; sai o de pacote
    cortado."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import empacotar
    sp = Path("_python") / "Lib" / "site-packages"
    assert empacotar._limpo(sp / "pywin32.pth") is True
    assert empacotar._limpo(sp / "distutils-precedence.pth") is False
    assert empacotar._limpo(sp / "pytest-9.1.1.pth") is False      # pacote cortado: .pth orfao sai
