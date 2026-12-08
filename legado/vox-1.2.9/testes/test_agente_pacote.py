"""O que viaja no instalador por causa do "Editar com IA" -- e o que nao pode.

    python -m pytest testes/test_agente_pacote.py -q

  * skill sem licenca, ou com licenca que nao permite redistribuir, FALHA o
    pacote (e o pedido: "confira a licenca de cada uma antes de incluir");
  * as skills que estao hoje em _agente/ passam;
  * nada que o cliente ve diz "Claude Code" (a marca permitida e
    "powered by Claude");
  * o SDK do agente esta instalado com o motor dentro (claude.exe) e o
    empacotador nao corta as dependencias dele;
  * o render do elemento 3D entra no filtergraph: tres entradas com alfa e
    o texto desenhado so durante o `parado`.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import empacotar  # noqa: E402
import grafo  # noqa: E402
from agente import tres_d  # noqa: E402


# ============================================================== skills ======
def _skill(pasta: Path, nome: str, cabecalho: str, licenca_arquivo: str | None = None):
    d = pasta / ".claude" / "skills" / nome
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text("---\nname: %s\n%s---\n\n# x\n" % (nome, cabecalho), encoding="utf-8")
    if licenca_arquivo is not None:
        (d / "LICENSE").write_text(licenca_arquivo, encoding="utf-8")
    return d


def test_skill_sem_licenca_falha_o_pacote(tmp_path):
    _skill(tmp_path, "do-github", "description: x\n")
    erros = empacotar.conferir_skills(tmp_path)
    assert len(erros) == 1 and "SEM licenca" in erros[0] and "do-github" in erros[0]


def test_skill_gpl_falha_o_pacote(tmp_path):
    _skill(tmp_path, "copyleft", "description: x\nlicense: GPL-3.0\n")
    erros = empacotar.conferir_skills(tmp_path)
    assert erros and "GPL-3.0" in erros[0] and "nao permite" in erros[0]


def test_skill_mit_por_arquivo_license_passa(tmp_path):
    _skill(tmp_path, "boa", "description: x\n",
           "MIT License\n\nCopyright (c) 2026 Alguem\n\nPermission is hereby granted...")
    assert empacotar.conferir_skills(tmp_path) == []


def test_skill_apache_no_cabecalho_passa(tmp_path):
    _skill(tmp_path, "boa2", "description: x\nlicense: Apache-2.0\n")
    assert empacotar.conferir_skills(tmp_path) == []


def test_skills_que_viajam_hoje_estao_em_ordem():
    erros = empacotar.conferir_skills(RAIZ / "_agente")
    assert erros == [], erros
    # e cada uma esta na tabela de LICENCAS.md
    tabela = (RAIZ / "_agente" / "LICENCAS.md").read_text(encoding="utf-8")
    for d in (RAIZ / "_agente" / ".claude" / "skills").iterdir():
        if d.is_dir():
            assert d.name in tabela, "skill %s fora de _agente/LICENCAS.md" % d.name


# ================================================================ marca ======
def test_nada_que_o_cliente_ve_diz_claude_code():
    # o fonte da interface, o backend e a pasta do agente: tudo o que vira
    # texto na tela ou documentacao do cliente
    alvos = [RAIZ / "frontend" / "src", RAIZ / "backend", RAIZ / "_agente",
             RAIZ / "README.md", RAIZ / "TERMOS.md"]
    achados = []
    for raiz in alvos:
        arquivos = [raiz] if raiz.is_file() else [
            f for f in raiz.rglob("*") if f.suffix in (".jsx", ".js", ".py", ".md")]
        for f in arquivos:
            if "node_modules" in f.parts or "_app_v1" in f.name.lower():
                continue
            if "Claude Code" in f.read_text(encoding="utf-8", errors="ignore"):
                achados.append(str(f.relative_to(RAIZ)))
    assert achados == [], achados
    assert "powered by Claude" in (RAIZ / "frontend" / "src" / "componentes" / "EditarComIA.jsx").read_text(encoding="utf-8")


def test_empacotador_inclui_o_agente_e_nao_corta_as_dependencias():
    assert "_agente" in empacotar.INCLUIR and "_elementos/3d" in empacotar.INCLUIR
    assert "jsonschema" not in empacotar.SEM_USO
    for dep in ("claude_agent_sdk", "mcp", "anyio"):
        assert dep not in empacotar.SEM_USO
    # o motor esta instalado AQUI (e o que o CI copia para o pacote)
    exe = RAIZ / "_python" / "Lib" / "site-packages" / "claude_agent_sdk" / "_bundled" / "claude.exe"
    if (RAIZ / "_python").exists():
        assert exe.exists(), "o SDK foi instalado sem o motor embutido"
        assert exe.stat().st_size > 50 * 1024 * 1024


# ============================================================== render 3D ====
def test_elemento_3d_entra_no_filtergraph():
    q = {"video": {"duracao": 20.0, "fps": 30}, "auto": {}, "fundo": {"modo": "nenhum"},
         "cortes": [], "elementos": [],
         "elementos3d": [{"id": "e3d1", "elemento": "calendario-dourado", "t0": 4.0, "t1": 8.0,
                          "texto": "15/03", "x": 0.5, "y": 0.32, "escala": 0.42}]}
    entradas, vf, _ = grafo.montar(q, None, None, None, 1080, 1920, None, None, {}, None,
                                   pngs_elementos={})
    planas = [" ".join(e) for e in entradas]
    assert sum("libvpx-vp9" in e for e in planas) == 3
    # loop FINITO: janela de 4 s = 1,7 s de parado -> 2 voltas (-stream_loop 1).
    # Infinito (-1) nao pode voltar: a exportacao nao terminava.
    assert any("-stream_loop 1 " in e and "parado.webm" in e for e in planas)
    assert not any("-stream_loop -1" in e for e in planas)
    assert "drawtext" in vf and "text='15/03'" in vf
    # o texto so durante o parado: [t0+entrada, t1-saida] = [5.5, 7.2]
    assert "enable='between(t,5.500,7.200)'" in vf
    assert "[comf]" in vf and "e3d0" in vf          # compor_camadas (Etapa 4): a frente termina em [comf]
    # sem texto: sem drawtext
    q["elementos3d"][0]["texto"] = ""
    _, vf2, _ = grafo.montar(q, None, None, None, 1080, 1920, None, None, {}, None, pngs_elementos={})
    assert "drawtext" not in vf2


def test_catalogo_3d_e_a_pasta_do_instalador():
    ids = {e["id"] for e in tres_d.catalogo()}
    assert "calendario-dourado" in ids
    # o instalador entrega em _elementos/3d: tem de existir com os 3 webm + json
    p = RAIZ / "_elementos" / "3d"
    for suf in ("entrada", "parado", "saida"):
        assert (p / ("calendario-dourado-%s.webm" % suf)).exists()
    assert (p / "calendario-dourado.json").exists()


def test_elemento_de_imagem_entra_por_cima_com_escala(tmp_path):
    """Manchete/foto baixada: elemento (sobre a pessoa), redimensionado pela
    `escala` da largura. A primeira exportacao real saiu com a manchete como
    B-roll esticada sobre fundo preto -- isto trava o caminho certo."""
    png = tmp_path / "manchete_x.png"; png.write_bytes(b"png")
    q = {"video": {"duracao": 20.0, "fps": 30}, "auto": {}, "fundo": {"modo": "nenhum"},
         "cortes": [], "cenas": [],
         "elementos": [{"id": "im1", "tipo": "imagem", "arquivo": "manchete_x.png",
                        "t0": 6.6, "t1": 14.4, "x": 0.5, "y": 0.78, "escala": 0.92,
                        "transicao": 0.3, "entrada": "pop"}]}
    entradas, vf, _ = grafo.montar(q, None, None, None, 1080, 1920, None, None, {}, None,
                                   pngs_elementos={"im1": png})
    assert any("manchete_x.png" in " ".join(e) and "-loop 1" in " ".join(e) for e in entradas)
    assert "scale=994:-1" in vf                      # 0.92 * 1080
    assert "enable='between(t,6.600,14.400)'" in vf
    # centro em px menos metade da largura, mais o deslize da entrada/saida
    assert "overlay=x='540.000-w/2+(" in vf and ":y='1497.600-h/2+(" in vf
