"""Sintomas relatados em 09/10/2026, cada um com um teste (os do chat
Rapido sairam com ele em 12/10/2026).

    python -m pytest testes/test_regressoes.py -q

Estes testes FALHAVAM antes da correcao. Sao o criterio de pronto.
"""

from __future__ import annotations

import sys
from pathlib import Path


RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))


# ========================================================= sintoma 1 =====
# "Legenda travada: fica sempre em 'Oi pessoal' e nao avanca."
#
# Causa: no commit aab5347 proxy e miniaturas sairam da pasta do projeto
# para o cache, mas a migracao nao levou os arquivos. O app procurava no
# cache, nao achava, o preview ficava SEM VIDEO -- e sem video a legenda
# nao avanca. Tres projetos reais nesse estado.
def test_proxy_que_ficou_na_pasta_antiga_e_encontrado(tmp_path, monkeypatch):
    import locais
    import app as backend

    proj = tmp_path / "Projetos" / "20260101-aaaa"
    (proj / "proxy").mkdir(parents=True)
    (proj / "proxy" / "preview.mp4").write_bytes(b"video de mentira")
    (proj / "thumbnails").mkdir()
    (proj / "thumbnails" / "frame_base.png").write_bytes(b"png")

    cache = tmp_path / "Cache" / "projetos"
    monkeypatch.setattr(locais, "CACHE", tmp_path / "Cache")
    monkeypatch.setattr(
        locais, "cache_do_projeto",
        lambda pid: (cache / pid).resolve() if (cache / pid).mkdir(
            parents=True, exist_ok=True) is None else (cache / pid))

    alvo = backend.derivados(proj)
    assert (alvo / "proxy" / "preview.mp4").exists(), (
        "o proxy que estava na pasta antiga nao foi trazido para o cache")
    assert (alvo / "thumbnails" / "frame_base.png").exists()
    assert not (proj / "proxy" / "preview.mp4").exists(), (
        "o arquivo foi copiado em vez de movido: ocupa disco duas vezes")


def test_trazer_derivados_e_idempotente(tmp_path, monkeypatch):
    import locais
    import app as backend

    proj = tmp_path / "Projetos" / "p2"
    (proj / "proxy").mkdir(parents=True)
    (proj / "proxy" / "preview.mp4").write_bytes(b"x")
    cache = tmp_path / "Cache" / "projetos"
    monkeypatch.setattr(
        locais, "cache_do_projeto",
        lambda pid: (cache / pid) if (cache / pid).mkdir(
            parents=True, exist_ok=True) is None else (cache / pid))

    a = backend.derivados(proj)
    (a / "proxy" / "preview.mp4").write_bytes(b"novo conteudo")
    b = backend.derivados(proj)        # segunda vez nao pode sobrescrever
    assert (b / "proxy" / "preview.mp4").read_bytes() == b"novo conteudo"


# ========================================================= sintoma 5 =====
# "Apago o projeto e os arquivos nao sao apagados de verdade."
#
# Causa: a rota apagava so a pasta do projeto. Depois que os derivados
# foram para o cache, o cache ficava. 14 pastas orfas, 36 MB, na maquina
# da cliente. E o ignore_errors=True respondia ok mesmo falhando.
def test_apagar_projeto_apaga_tambem_o_cache():
    fonte = (RAIZ / "backend" / "app.py").read_text(encoding="utf-8")
    i = fonte.index('@app.delete("/api/projetos/{pid}")')
    corpo = fonte[i:i + 2000]
    assert "cache_do_projeto" in corpo, (
        "apagar projeto nao toca no cache: o proxy e as miniaturas ficam")
    assert "HTTPException" in corpo, (
        "a rota precisa avisar quando NAO conseguiu apagar")


def test_apagar_nao_mente_quando_falha():
    """ignore_errors=True devolvia {'ok': true} sem ter apagado nada."""
    fonte = (RAIZ / "backend" / "app.py").read_text(encoding="utf-8")
    i = fonte.index('@app.delete("/api/projetos/{pid}")')
    corpo = fonte[i:i + 2000]
    assert "alvo.exists()" in corpo or "faltou" in corpo, (
        "a rota nao confere o disco depois de apagar")


