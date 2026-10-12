"""O pedido que chega ao agente: anexos arrastados, cursor, e o historico que
guarda cards de pesquisa e quadros (Parte 2, 12/10/2026).

    python -m pytest testes/test_agente_conversa.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

from agente import sessao  # noqa: E402


def _rodada(tmp_path, pedido="Coloca essa foto atrás de mim", tempo=4.0):
    (tmp_path / "midia").mkdir(exist_ok=True)
    ctx = {"projeto": lambda: {"video": {"duracao": 20}}, "palavras": lambda: []}
    return sessao.Rodada("p1", tmp_path, ctx, pedido, tempo, None, None)


def test_prompt_cita_os_anexos_que_existem_em_midia(tmp_path):
    r = _rodada(tmp_path)
    (tmp_path / "midia" / "foto.png").write_bytes(b"x")
    r.anexos = ["foto.png"]
    p = r._prompt()
    assert p.startswith("Coloca essa foto atrás de mim")
    assert "foto.png" in p and "midia/" in p and "trocar_cenario" in p
    assert "4.0s" in p


def test_prompt_sem_anexos_e_so_o_pedido(tmp_path):
    r = _rodada(tmp_path, tempo=0.0)
    assert r._prompt() == "Coloca essa foto atrás de mim"


def test_historico_guarda_resultados_e_quadros(tmp_path):
    sessao.historico_add(tmp_path, {"papel": "resultados", "consulta": "x",
                                    "itens": [{"n": 1, "titulo": "A", "url": "https://a"}]})
    sessao.historico_add(tmp_path, {"papel": "quadro", "url": "/api/projetos/p1/agente/quadro/q.jpg", "t": 2.0})
    h = sessao.historico(tmp_path)
    assert h[0]["papel"] == "resultados" and h[0]["itens"][0]["n"] == 1
    assert h[1]["papel"] == "quadro" and h[1]["t"] == 2.0
    assert json.loads((tmp_path / "agente" / "historico.json").read_text(encoding="utf-8"))[1]["url"].endswith("q.jpg")


def test_prompt_do_agente_nao_cita_claude_code():
    txt = (RAIZ / "_agente" / "PROMPT.md").read_text(encoding="utf-8")
    assert "Claude Code" not in txt
    for frase in ("Conversa e edição", "mostrar_resultados", "print_manchete", "ajustar_camada",
                  "Cortes invisíveis", "Leitura e escrita só na pasta deste projeto"
                  if "Leitura e escrita só na pasta deste projeto" in txt else "leitura e escrita só na pasta deste"):
        assert frase in txt, frase
