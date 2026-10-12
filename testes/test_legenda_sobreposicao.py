"""O fim de cada evento da legenda nunca passa do inicio do seguinte.

Visto em 12/10/2026: aos 18,5 s dois blocos ficavam 0,06 s juntos e o quadro
saia "CUMPTERACESSO A ESSEPARA" (caption_styles comeca o bloco 60 ms antes;
fechar_buracos esticava o anterior ate a proxima palavra)."""
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))
import motor  # noqa: E402

ASS = """[Script Info]
PlayResX: 1080

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:17.96,0:00:18.52,L,,0,0,0,,CUMPRE OS REQUISITOS PARA
Dialogue: 0,0:00:18.46,0:00:18.92,L,,0,0,0,,{\fad(40,0)}TER
Dialogue: 0,0:00:18.92,0:00:19.10,L,,0,0,0,,TER ACESSO
Dialogue: 0,0:00:18.92,0:00:19.10,Caixa,,0,0,0,,caixa no mesmo instante
"""


def sobreposicoes(texto: str) -> list:
    ev = []
    for l in texto.splitlines():
        if l.startswith("Dialogue:"):
            c = l[9:].split(",", 9)
            ev.append((c[0].strip(), c[3], motor._ass_t(c[1]), motor._ass_t(c[2])))
    ruins = []
    for chave in {(a, b) for a, b, _, _ in ev}:
        lista = sorted([e for e in ev if (e[0], e[1]) == chave], key=lambda e: e[2])
        for a, b in zip(lista, lista[1:]):
            if b[2] > a[2] + 1e-6 and a[3] > b[2] + 1e-6:
                ruins.append((a, b))
    return ruins


def test_fim_nunca_passa_do_inicio_do_seguinte(tmp_path):
    f = tmp_path / "l.ass"
    f.write_text(ASS, encoding="utf-8")
    assert sobreposicoes(f.read_text(encoding="utf-8"))           # o bug existe no arquivo de entrada
    assert motor.sem_sobreposicao(f) == 1
    t = f.read_text(encoding="utf-8")
    assert sobreposicoes(t) == []
    assert "0:00:17.96,0:00:18.46,L" in t                          # cortado no inicio do bloco seguinte
    assert "0:00:18.92,0:00:19.10,Caixa" in t                       # outro estilo nao e mexido


def test_legenda_real_da_ultima_versao_fica_sem_sobreposicao(tmp_path):
    real = RAIZ / "_tmp" / "aceite_agente" / "Projetos" / "20261012-210000-pedg" / "_agente" / "trabalho" / "versoes" / "v1" / "legenda.ass"
    if not real.exists():
        import pytest
        pytest.skip("versao de teste ausente")
    f = tmp_path / "real.ass"
    shutil.copy2(real, f)
    antes = len(sobreposicoes(f.read_text(encoding="utf-8-sig")))
    motor.sem_sobreposicao(f)
    assert antes > 0 and sobreposicoes(f.read_text(encoding="utf-8")) == []


def test_plano_aparece_no_chat_e_todo_passo_e_anunciado(tmp_path, monkeypatch, capsys):
    """Log da sessao de 12/10/2026: o plano nunca foi escrito no chat e o passo 3
    (noticia) nao foi anunciado. `vox plano` vira mensagem; `vox passo` avisa pulo."""
    import json
    sys.path.insert(0, str(RAIZ / "_agente" / "kit"))
    import vox
    monkeypatch.setattr(vox, "TRABALHO", tmp_path)
    (tmp_path / "scripts").mkdir()
    assert vox.main(["plano", "marcar as falas", "cortar silencios", "pesquisar a noticia"]) == 0
    assert vox.main(["passo", "1"]) == 0
    assert vox.main(["passo", "3"]) == 0
    out = capsys.readouterr().out
    assert "1. marcar as falas" in out and "Passo 3/3: pesquisar a noticia" in out
    assert "passo(s) 2 nao anunciado" in out
    ev = [json.loads(l) for l in (tmp_path / "eventos.jsonl").read_text(encoding="utf-8").splitlines()]
    assert ev[0]["tipo"] == "plano" and ev[0]["passos"][2] == "pesquisar a noticia"
    assert [e["texto"] for e in ev[1:]] == ["Passo 1/3: marcar as falas", "Passo 3/3: pesquisar a noticia"]
    from agente import sessao
    assert "plano" in sessao.GUARDAR_NO_HISTORICO
