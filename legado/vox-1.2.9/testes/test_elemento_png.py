"""A rota /api/elemento.png: erros tipados, sem stack trace.

    python -m pytest testes/test_elemento_png.py -q

O caso que importa aqui e o 503. Quando o backend de rasterizacao falta, o
reportlab levanta RenderPMError e a mensagem que chegava na tela era:

    cannot import desired renderPM backend rlPyCairo
    Seek advice at the users list see https://groups.google.com/...

Isso nao diz a ninguem o que fazer. O 503 troca por "rode INSTALAR.bat", que
e a acao que resolve. Como a falha so acontece numa maquina sem o pacote,
este teste a SIMULA: substitui `motor.ferramenta` por uma que devolve o
stderr de verdade, copiado da ocorrencia real.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))

import app as backend  # noqa: E402
import motor  # noqa: E402

# stderr real, da ocorrencia de 08/10/2026. A linha do `raise` traz aspas
# triplas no original; aqui ela entra montada, senao fecharia esta string.
STDERR_SEM_CAIRO = "\n".join([
    "Traceback (most recent call last):",
    r'  File "D:\VOX-VIDEOS\motor\elemento.py", line 61, in <module>',
    "    main()",
    r'  File "D:\VOX-VIDEOS\_python\Lib\site-packages\reportlab\graphics\renderPM.py", line 36, in _getPMBackend',
    "    raise RenderPMError(f" + '"' * 3 + "cannot import desired renderPM backend {backend}",
    "reportlab.graphics.utils.RenderPMError: cannot import desired renderPM "
    "backend rlPyCairo",
    "Seek advice at the users list see "
    "https://groups.google.com/g/reportlab-users",
])


@pytest.fixture
def cliente():
    from starlette.testclient import TestClient
    return TestClient(backend.app, raise_server_exceptions=False)


@pytest.fixture
def icone_valido():
    import elementos
    nomes = sorted(elementos.disponiveis())
    assert nomes, "sem icones em _elementos/icones"
    return nomes[0]


def _falha(stderr: str):
    """Uma `ferramenta` que sempre falha com o stderr dado."""
    def fingir(*_a, **_k):
        return subprocess.CompletedProcess(args=[], returncode=1, stdout="",
                                           stderr=stderr)
    return fingir


def _sem_cache(monkeypatch, tmp_path):
    """Obriga a rota a rasterizar: sem isto o cache responde e nada falha.

    Foi exatamente o cache que escondeu este defeito num teste anterior que
    dizia "HTTP 200" sem nunca ter desenhado nada.
    """
    monkeypatch.setattr(backend, "RAIZ", tmp_path)
    # o cache dos icones mora na base da pessoa (locais), nao na pasta do
    # programa -- sem isolar aqui, o PNG real da base responde 200 e o
    # rasterizador quebrado passa despercebido
    import locais
    monkeypatch.setattr(locais, "CACHE_ELEMENTOS", tmp_path / "elementos")


def test_sem_rasterizador_devolve_503_com_acao(cliente, monkeypatch, tmp_path,
                                               icone_valido):
    _sem_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(motor, "ferramenta", _falha(STDERR_SEM_CAIRO))

    r = cliente.get("/api/elemento.png", params={"icone": icone_valido})
    assert r.status_code == 503
    detalhe = r.json()["detail"]
    assert "INSTALAR.bat" in detalhe, "a mensagem tem de dizer o que fazer"
    assert "ícones" in detalhe or "icones" in detalhe


def test_503_nao_vaza_stack_trace(cliente, monkeypatch, tmp_path, icone_valido):
    """O detalhe tecnico vai para o log, nunca para a tela do cliente."""
    _sem_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(motor, "ferramenta", _falha(STDERR_SEM_CAIRO))

    detalhe = cliente.get("/api/elemento.png",
                          params={"icone": icone_valido}).json()["detail"]
    for vazamento in ("Traceback", "rlPyCairo", "renderPM", "File \"",
                      "site-packages", "groups.google.com"):
        assert vazamento not in detalhe, (
            "'%s' nao pode aparecer na interface" % vazamento)


def test_outra_falha_vira_500_tambem_limpo(cliente, monkeypatch, tmp_path,
                                           icone_valido):
    _sem_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(motor, "ferramenta", _falha(
        'Traceback (most recent call last):\n  File "x.py", line 1\n'
        "MemoryError: sem memoria"))

    r = cliente.get("/api/elemento.png", params={"icone": icone_valido})
    assert r.status_code == 500
    detalhe = r.json()["detail"]
    assert "Traceback" not in detalhe and "MemoryError" not in detalhe
    assert icone_valido in detalhe, "a mensagem diz QUAL icone falhou"


def test_icone_inexistente_e_404(cliente):
    r = cliente.get("/api/elemento.png", params={"icone": "nao-existe-mesmo"})
    assert r.status_code == 404


def test_path_traversal_e_recusado(cliente):
    """O nome do icone vira caminho de arquivo: so o catalogo passa."""
    for tentativa in ("../../backend/app", "..\\..\\cofre", "/etc/passwd"):
        r = cliente.get("/api/elemento.png", params={"icone": tentativa})
        assert r.status_code == 404, tentativa


def test_cor_invalida_e_422(cliente, icone_valido):
    r = cliente.get("/api/elemento.png",
                    params={"icone": icone_valido, "cor": "nao-e-hex"})
    assert r.status_code == 422


def test_tamanho_absurdo_e_preso_nao_recusado(cliente, icone_valido):
    """Numero fora da faixa tinha sentido, so a escala estava errada."""
    r = cliente.get("/api/elemento.png",
                    params={"icone": icone_valido, "tamanho": 99999})
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"


def test_todos_os_icones_do_catalogo_desenham(cliente):
    """Criterio de aceitacao: nenhum icone quebrado.

    Nao mexe no cache de proposito -- aqui a pergunta e se a instalacao
    ATUAL consegue entregar os 63, do jeito que o editor vai pedir.
    """
    import elementos
    ruins = []
    for nome in sorted(elementos.disponiveis()):
        r = cliente.get("/api/elemento.png", params={"icone": nome})
        if r.status_code != 200 or len(r.content) < 500:
            ruins.append("%s (HTTP %d, %d bytes)"
                         % (nome, r.status_code, len(r.content)))
    assert not ruins, "icones que nao desenharam: " + ", ".join(ruins)
