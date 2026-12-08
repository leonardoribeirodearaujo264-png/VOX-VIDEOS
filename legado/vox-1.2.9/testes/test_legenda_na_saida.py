"""A legenda e queimada no video JA CORTADO: o ASS tem de estar na regua
da SAIDA, nao na da FONTE.

Achado do Agente E em 09/10/2026, num video de 23,23 s cortado para
15,67 s: o ASS ia de 1,30 s a 19,72 s. Primeira legenda 1,15 s atrasada,
desvio crescendo a cada corte, e os ultimos ~4 s de fala sem legenda
nenhuma -- caiam depois do fim do arquivo. As previas (`-ss inicio`)
tinham o mesmo defeito, deslocadas pelo `inicio`.

    python -m pytest testes/test_legenda_na_saida.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import tempo  # noqa: E402

# (texto, inicio, fim) em tempo da FONTE. Trechos mantidos: [0,2] e [5,8].
PALAVRAS = [
    ("Oi", 0.5, 0.8), ("pessoal", 0.85, 1.3),          # dentro do 1o trecho
    ("silencio", 2.5, 3.0),                             # no buraco [2,5]
    ("hoje", 5.2, 5.6), ("eu", 5.65, 5.8), ("vou", 5.85, 6.1),
    ("mostrar", 7.8, 8.4),                              # atravessa o fim [8]
    ("fim", 9.0, 9.4),                                  # depois do ultimo
]
BLOCOS = [[0.0, 2.0], [5.0, 8.0]]
DUR = 10.0
SAIDA = 5.0                                             # 2 + 3


def palavras() -> list[dict]:
    return [{"type": "word", "text": t, "start": s, "end": e, "prob": 0.9}
            for t, s, e in PALAVRAS]


def por_texto(lista):
    return {w["text"]: (w["start"], w["end"]) for w in lista}


def test_palavra_no_buraco_some():
    assert "silencio" not in por_texto(
        tempo.remapear_palavras(palavras(), BLOCOS, DUR))


def test_deslocamento_acumula_a_cada_corte():
    m = por_texto(tempo.remapear_palavras(palavras(), BLOCOS, DUR))
    assert m["Oi"] == (0.5, 0.8)                 # antes do 1o corte: igual
    assert m["hoje"] == (2.2, 2.6)               # 5.2 - 3.0 de buraco


def test_palavra_cortada_ao_meio_fica_com_a_metade():
    m = por_texto(tempo.remapear_palavras(palavras(), BLOCOS, DUR))
    assert m["mostrar"] == (4.8, 5.0)


def test_palavra_depois_do_ultimo_trecho_some():
    assert "fim" not in por_texto(
        tempo.remapear_palavras(palavras(), BLOCOS, DUR))


def test_nada_termina_depois_da_saida():
    for w in tempo.remapear_palavras(palavras(), BLOCOS, DUR):
        assert w["end"] <= tempo.duracao_saida(BLOCOS, DUR) + 1e-6
        assert w["start"] <= w["end"]


def test_silencio_removido_encosta_as_palavras():
    """O agrupador de caption_styles decide quebra de linha pelo gap. Depois
    do corte o gap que ele ve tem de ser o REAL da saida."""
    antes = por_texto(palavras())
    depois = por_texto(tempo.remapear_palavras(palavras(), BLOCOS, DUR))
    gap_antes = antes["hoje"][0] - antes["pessoal"][1]
    gap_depois = depois["hoje"][0] - depois["pessoal"][1]
    assert round(gap_antes, 2) == 3.9
    assert round(gap_depois, 2) == 0.9


def test_sem_corte_nada_muda():
    assert tempo.remapear_palavras(palavras(), [], DUR) == palavras()


def test_outros_campos_sobrevivem():
    for w in tempo.remapear_palavras(palavras(), BLOCOS, DUR):
        assert w["type"] == "word" and w["prob"] == 0.9


def test_palavra_sem_duracao_dentro_do_trecho_nao_e_descartada():
    w = [{"type": "word", "text": "x", "start": 6.0, "end": 6.0}]
    assert por_texto(tempo.remapear_palavras(w, BLOCOS, DUR))["x"] == (3.0, 3.0)


def test_cortes_em_dicionario_tambem_servem():
    """O projeto guarda cortes como {inicio, fim, ativo}; o export passa
    pares. Os dois formatos dao o mesmo resultado."""
    d = [{"inicio": 0, "fim": 2, "ativo": True},
         {"inicio": 3, "fim": 4, "ativo": False},
         {"inicio": 5, "fim": 8}]
    assert (tempo.remapear_palavras(palavras(), d, DUR)
            == tempo.remapear_palavras(palavras(), BLOCOS, DUR))


# ------------------------------------------------- ASS de verdade -----------
DIALOGO = re.compile(r"^Dialogue: \d+,(\d+):(\d+):(\d+\.\d+),(\d+):(\d+):(\d+\.\d+)")


def tempos_do_ass(p: Path) -> list[tuple[float, float]]:
    fora = []
    for linha in p.read_text(encoding="utf-8").splitlines():
        m = DIALOGO.match(linha)
        if m:
            h1, m1, s1, h2, m2, s2 = m.groups()
            fora.append((int(h1) * 3600 + int(m1) * 60 + float(s1),
                         int(h2) * 3600 + int(m2) * 60 + float(s2)))
    return fora


def projeto() -> dict:
    return {"video": {"duracao": DUR},
            "legenda": {"estilo": "01-reels-impacto", "ajustes": {}}}


def transcript(tmp_path: Path) -> Path:
    p = tmp_path / "transcript.json"
    p.write_text(json.dumps({"words": palavras(), "idioma": "pt"}),
                 encoding="utf-8")
    return p


def test_ass_fica_dentro_da_duracao_da_saida(tmp_path):
    import motor
    ass = motor.ass_do_projeto(projeto(), transcript(tmp_path),
                               tmp_path / "legenda.ass", blocos=BLOCOS)
    t = tempos_do_ass(ass)
    assert t, "nenhum dialogo gerado"
    assert min(a for a, _ in t) < 1.0, "a primeira legenda nao comeca no 'Oi'"
    assert max(b for _, b in t) <= SAIDA + 0.3, (
        "a legenda vai alem do fim do arquivo: esta em tempo da fonte")
    assert max(b for _, b in t) >= 4.5, "o 'mostrar' (4.8-5.0) sumiu"
    # a transcricao original NAO e tocada
    assert json.loads((tmp_path / "transcript.json").read_text(
        encoding="utf-8"))["words"][2]["text"] == "silencio"


def test_sem_blocos_o_ass_continua_em_tempo_da_fonte(tmp_path):
    """Projeto sem corte: fonte == saida, e o transcript serve como esta."""
    import motor
    ass = motor.ass_do_projeto(projeto(), transcript(tmp_path),
                               tmp_path / "legenda.ass")
    assert max(b for _, b in tempos_do_ass(ass)) > 9.0


def test_previa_desloca_pelo_inicio_da_janela(tmp_path):
    """`-ss 5 -t 3` zera o relogio: 'hoje' (5.2) tem de aparecer em ~0.2."""
    import motor
    ass = motor.ass_do_projeto(projeto(), transcript(tmp_path),
                               tmp_path / "_previa.ass", blocos=[[5.0, 8.0]])
    t = tempos_do_ass(ass)
    assert abs(min(a for a, _ in t) - 0.2) < 0.15
    assert max(b for _, b in t) <= 3.3


def test_nenhuma_palavra_sobrando_nao_estoura(tmp_path):
    import motor
    assert motor.ass_do_projeto(projeto(), transcript(tmp_path),
                                tmp_path / "x.ass", blocos=[[3.5, 4.0]]) is None


# ------------------------------------------------- a rota de export ---------
def _corpo_export() -> str:
    fonte = (RAIZ / "backend" / "app.py").read_text(encoding="utf-8")
    i = fonte.index('@app.post("/api/projetos/{pid}/exportar")')
    j = fonte.index("@app.", i + 10)
    return fonte[i:j]


def test_export_decide_os_blocos_antes_da_legenda():
    c = _corpo_export()
    assert c.index("blocos = None") < c.index("escrevendo a legenda"), (
        "a legenda e gerada antes de saber quais trechos ficam")
    assert "blocos=blocos" in c, "o export nao passa os blocos para o ASS"


def test_export_nao_mede_silencio_quando_ja_ha_corte():
    c = _corpo_export()
    assert c.count("motor.silencios(") == 1
    antes = "\n".join(c[:c.index("motor.silencios(")].splitlines()[-3:])
    assert "elif" in antes, (
        "o silencio e medido mesmo quando os cortes vao mandar")


# ------------------------------------------- legenda na grade de quadros ----
def test_exportacao_poe_os_cortes_na_grade_de_quadros_como_o_select(tmp_path):
    """O video e cortado por NUMERO DE QUADRO (tempo.select_por_quadro), que
    arredonda cada borda para um quadro. A legenda era remapeada com a borda
    crua (ate meio quadro de erro por corte, acumulando nos videos longos).
    `na_grade=True` faz o ASS usar as mesmas bordas que o select."""
    import motor
    fps = 30.0
    fora_da_grade = [[0.013, 2.027], [5.021, 8.011]]          # 1/3 de quadro fora
    p = projeto()
    p["video"]["fps"] = fps

    cru = tempos_do_ass(motor.ass_do_projeto(
        p, transcript(tmp_path), tmp_path / "cru.ass", blocos=fora_da_grade))
    grade = tempos_do_ass(motor.ass_do_projeto(
        p, transcript(tmp_path), tmp_path / "grade.ass", blocos=fora_da_grade, na_grade=True))
    esperado = tempos_do_ass(motor.ass_do_projeto(
        p, transcript(tmp_path), tmp_path / "ref.ass",
        blocos=tempo.tempos_mantidos(fora_da_grade, DUR, fps)))

    assert grade == esperado                                   # = o que o select entrega
    assert grade != cru                                        # e a correcao muda alguma coisa


def test_na_grade_sem_fps_do_video_usa_30_como_o_grafo(tmp_path):
    """grafo.py usa `v.get("fps") or 30` para o select: a legenda tem de
    usar o mesmo padrao, senao as duas regras divergem."""
    import motor
    p = projeto()                                              # sem fps
    fora = [[0.013, 2.027], [5.021, 8.011]]
    a = tempos_do_ass(motor.ass_do_projeto(p, transcript(tmp_path), tmp_path / "a.ass",
                                           blocos=fora, na_grade=True))
    p["video"]["fps"] = 30
    b = tempos_do_ass(motor.ass_do_projeto(p, transcript(tmp_path), tmp_path / "b.ass",
                                           blocos=fora, na_grade=True))
    assert a == b


def test_a_rota_de_exportar_pede_a_legenda_na_grade():
    assert "na_grade=True" in _corpo_export()
