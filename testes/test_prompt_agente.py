"""O prompt do editor e as skills trazem as regras de pedido grande:
plano numerado, uma versão só, tempo do card, no máximo 2 elementos,
aviso de notícia antiga, @ no topo. E o sistema() diz a data de hoje.

    python -m pytest testes/test_prompt_agente.py -q
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

AG = RAIZ / "_agente"
SK = AG / ".claude" / "skills"
PROMPT = (AG / "PROMPT-EDITOR.md").read_text(encoding="utf-8")
PRO = (SK / "video-editor-pro" / "SKILL.md").read_text(encoding="utf-8")
GUIA = (SK / "guia-edicao-vox" / "SKILL.md").read_text(encoding="utf-8")
NOT = (SK / "video-editor-pro" / "referencias" / "noticias.md").read_text(encoding="utf-8")


def _uma_linha(t: str) -> str:
    return " ".join(t.split())


P, PR, G, N = (_uma_linha(t) for t in (PROMPT, PRO, GUIA, NOT))


def test_prompt_tem_secao_pedidos_grandes():
    assert "## Pedidos grandes" in PROMPT
    assert "passos numerados" in P and "no máximo 7" in P
    assert '`vox plano' in P and '`vox passo 3`' in P and 'Passo 3/6' in P
    assert "Uma versão só, no fim" in P and "vox montar --previa" in P


def test_skill_tem_plano_numerado_e_uma_versao():
    assert "passos numerados" in PR and "no máximo 7" in PR
    assert "Uma versão só, no fim" in PR
    assert "passos numerados" in G and "Uma versão só no fim" in G


def test_regra_do_card_nas_falas():
    for t in (P, PR):
        assert "INÍCIO da palavra" in t
        assert "1,5 a 5 s" in t
        assert "vox transcricao --palavras" in t
        assert "vox rosto" in t
    assert "1,5 a 5 s" in G


def test_no_maximo_dois_elementos():
    for t in (P, PR, G):
        assert "2 elementos gráficos" in t


def test_noticia_recente_com_aviso_de_data():
    for t in (P, PR, G, N):
        assert "30 dias" in t
    assert "MAIS RECENTE" in P and "MAIS RECENTE" in N
    assert "data de hoje" in P and "data no card" in P


def test_arroba_no_topo_usa_x_y():
    for t in (P, PR):
        assert '"x": 0.5, "y": 0.10' in t


def test_entrega_diz_o_que_nao_deu():
    assert "o que não deu" in P and "o que não deu" in PR


def test_regras_antigas_continuam():
    assert "kit do VOX" in P and "motion-lote" in P
    assert "correcoes" in P and "cumprimento" in P
    assert "PRIMEIRO PLANO" in P and "Nada em segundo plano" in P


def test_nada_cita_claude_code():
    for f in [AG / "PROMPT-EDITOR.md", *SK.rglob("*.md")]:
        assert "Claude Code" not in f.read_text(encoding="utf-8"), f


def test_sistema_traz_a_data_de_hoje(tmp_path):
    from agente import sessao
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "projeto.json").write_text(
        json.dumps({"fonte": "entrada/video.mov", "duracao": 30, "largura": 1080, "altura": 1920}),
        encoding="utf-8")
    s = sessao.sistema(tmp_path)
    assert "## Pedidos grandes" in s
    assert "data de hoje: " + datetime.now().strftime("%d/%m/%Y") in s


def test_padroes_nao_limitam_e_plano_nao_espera():
    """Pedido da dona do produto (12/10/2026): regras de cards/noticia sao
    padrao de qualidade; o pedido explicito passa por cima; o plano so mostra."""
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    p = (raiz / "_agente" / "PROMPT-EDITOR.md").read_text(encoding="utf-8")
    g = (raiz / "_agente" / ".claude" / "skills" / "guia-edicao-vox" / "SKILL.md").read_text(encoding="utf-8")
    p, g = " ".join(p.split()), " ".join(g.split())     # frases quebram de linha no markdown
    assert "Padrões, não limites" in p and "passa por cima" in p and "4 cards juntos" in p
    assert "não para pedir permissão" in p and "sem esperar resposta" in p
    assert "Padrões, não limites" in g and "passa por cima" in g
