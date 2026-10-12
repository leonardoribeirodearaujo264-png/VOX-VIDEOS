"""Correcao do texto da legenda (erros de transcricao) - _agente/kit/legenda_texto.py.

Caso real do teste de aceite (saidinha, 35 s): o Whisper `small` ouviu
"saida temporaria" como "sai" "da" "temporarias" e a legenda queimou
"SAI DA TEMPORARIAS".
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

import legenda_texto as lt  # noqa: E402


def w(text, start, end, **extra):
    d = {"text": text, "start": start, "end": end}
    d.update(extra)
    return d


def caso_saidinha():
    return [
        w("hoje,", 2.20, 2.50),
        w("a", 8.50, 8.60),
        w("saí", 8.84, 9.04, destaque=True),
        w("da", 9.04, 9.20),
        w("temporárias,", 9.20, 10.00),
        w("acabou.", 10.10, 10.60),
    ]


# ---------------------------------------------------------------- aplicar

def test_caso_real_saida_temporaria():
    words = caso_saidinha()
    novas, notas = lt.aplicar_correcoes(
        words, [{"de": "saí da temporárias", "para": "saída temporária"}])
    textos = [x["text"] for x in novas]
    assert textos == ["hoje,", "a", "saída", "temporária,", "acabou."]
    assert len(notas) == 1 and "aplicada 1 vez" in notas[0] and "8,84 s" in notas[0]


def test_tempo_do_trecho_e_dividido_proporcional():
    novas, _ = lt.aplicar_correcoes(
        caso_saidinha(), [{"de": "saí da temporárias", "para": "saída temporária"}])
    saida, temp = novas[2], novas[3]
    # inicio e fim do trecho original ficam
    assert saida["start"] == pytest.approx(8.84)
    assert temp["end"] == pytest.approx(10.00)
    # emenda continua (sem buraco nem sobreposicao)
    assert saida["end"] == pytest.approx(temp["start"])
    # proporcional ao tamanho: "saida" (5) e "temporaria" (10) em 1,16 s
    assert saida["end"] - saida["start"] == pytest.approx(1.16 * 5 / 15, abs=1e-3)
    assert temp["end"] - temp["start"] == pytest.approx(1.16 * 10 / 15, abs=1e-3)
    # o resto nao mexeu
    assert novas[0] == {"text": "hoje,", "start": 2.20, "end": 2.50}
    assert novas[-1]["start"] == 10.10


def test_chaves_extras_da_primeira_palavra_ficam():
    novas, _ = lt.aplicar_correcoes(
        caso_saidinha(), [{"de": "saí da temporárias", "para": "saída temporária"}])
    assert novas[2].get("destaque") is True
    assert novas[3].get("destaque") is True


def test_nao_altera_a_lista_original():
    words = caso_saidinha()
    copia = [dict(x) for x in words]
    lt.aplicar_correcoes(words, [{"de": "saí da temporárias", "para": "saída temporária"}])
    assert words == copia


def test_busca_ignora_maiusculas_acentos_e_pontuacao():
    words = [w("SAI", 1.0, 1.2), w("Da,", 1.2, 1.4), w("temporarias!", 1.4, 2.0)]
    novas, notas = lt.aplicar_correcoes(words, [{"de": "saí da temporárias",
                                                 "para": "saída temporária"}])
    # maiuscula inicial e pontuacao final da ultima palavra continuam
    assert [x["text"] for x in novas] == ["Saída", "temporária!"]
    assert "aplicada" in notas[0]


def test_pontuacao_do_para_vence_a_original():
    words = [w("semi", 1.0, 1.3), w("-aberto.", 1.3, 1.8)]
    novas, _ = lt.aplicar_correcoes(words, [{"de": "semi -aberto", "para": "semiaberto;"}])
    assert [x["text"] for x in novas] == ["semiaberto;"]


def test_pontuacao_inicial_continua():
    words = [w("“saí", 1.0, 1.2), w("da", 1.2, 1.4), w("temporária”", 1.4, 2.0)]
    novas, _ = lt.aplicar_correcoes(words, [{"de": "saí da temporária",
                                             "para": "saída temporária"}])
    assert [x["text"] for x in novas] == ["“saída", "temporária”"]


def test_palavra_so_de_pontuacao_no_meio_e_engolida():
    words = [w("regime", 0.5, 1.0), w("semi", 1.0, 1.3), w("-", 1.3, 1.35),
             w("aberto", 1.35, 1.8)]
    novas, _ = lt.aplicar_correcoes(words, [{"de": "semi aberto", "para": "semiaberto"}])
    assert [x["text"] for x in novas] == ["regime", "semiaberto"]
    assert novas[1]["start"] == 1.0 and novas[1]["end"] == 1.8


def test_varias_ocorrencias_e_varias_correcoes():
    words = (caso_saidinha() + [w("saí", 20.0, 20.2), w("da", 20.2, 20.3),
                                w("temporárias", 20.3, 21.0), w("semi", 22.0, 22.3),
                                w("-aberto", 22.3, 22.9)])
    novas, notas = lt.aplicar_correcoes(words, [
        {"de": "saí da temporárias", "para": "saída temporária"},
        {"de": "semi -aberto", "para": "semiaberto"},
    ])
    textos = [x["text"] for x in novas]
    assert textos.count("saída") == 2 and "semiaberto" in textos
    assert "aplicada 2 vezes" in notas[0] and "20,00 s" in notas[0]
    assert "aplicada 1 vez" in notas[1]


def test_nao_troca_pedaco_de_palavra():
    words = [w("saída", 1.0, 1.4), w("temporárias", 1.4, 2.0)]
    # "saí da" nao bate com a palavra inteira "saída"
    novas, notas = lt.aplicar_correcoes(words, [{"de": "saí da", "para": "saída"}])
    assert [x["text"] for x in novas] == ["saída", "temporárias"]
    assert "NÃO encontrada" in notas[0]


def test_correcao_nao_encontrada_vira_nota():
    words = caso_saidinha()
    novas, notas = lt.aplicar_correcoes(words, [{"de": "progressão de regime",
                                                 "para": "progressão do regime"}])
    assert [x["text"] for x in novas] == [x["text"] for x in words]
    assert len(notas) == 1 and "NÃO encontrada" in notas[0]


def test_recusa_correcao_que_muda_numero():
    words = [w("artigo", 1.0, 1.4), w("51", 1.4, 1.7), w("do", 1.7, 1.8), w("CDC", 1.8, 2.2)]
    novas, notas = lt.aplicar_correcoes(words, [{"de": "artigo 51", "para": "artigo 52"}])
    assert [x["text"] for x in novas] == ["artigo", "51", "do", "CDC"]
    assert "recusada" in notas[0] and "número" in notas[0]


def test_recusa_numero_novo_no_para():
    words = [w("sete", 1.0, 1.3), w("de", 1.3, 1.4), w("outubro", 1.4, 2.0)]
    novas, notas = lt.aplicar_correcoes(words, [{"de": "sete de outubro",
                                                 "para": "7 de outubro"}])
    assert [x["text"] for x in novas] == ["sete", "de", "outubro"]
    assert "recusada" in notas[0]


def test_recusa_numero_que_sumiria():
    words = [w("lei", 1.0, 1.2), w("7210", 1.2, 1.9)]
    _, notas = lt.aplicar_correcoes(words, [{"de": "lei 7210", "para": "LEP"}])
    assert "recusada" in notas[0]


def test_numero_igual_dos_dois_lados_passa():
    words = [w("7", 1.0, 1.2), w("de", 1.2, 1.3), w("otubro,", 1.3, 1.9)]
    novas, notas = lt.aplicar_correcoes(words, [{"de": "7 de otubro", "para": "7 de outubro"}])
    assert [x["text"] for x in novas] == ["7", "de", "outubro,"]
    assert "aplicada" in notas[0]


def test_correcoes_mal_formadas_viram_nota():
    words = caso_saidinha()
    novas, notas = lt.aplicar_correcoes(words, [
        "saí da -> saída", {"de": "", "para": "x"}, {"de": "saí da temporárias"},
        {"de": "acabou", "para": "acabou"},
    ])
    assert [x["text"] for x in novas] == [x["text"] for x in words]
    assert len(notas) == 4
    assert all(("recusada" in n) or ("ignorada" in n) for n in notas)


def test_sem_correcoes_devolve_copia_sem_nota():
    words = caso_saidinha()
    for vazio in (None, []):
        novas, notas = lt.aplicar_correcoes(words, vazio)
        assert novas == words and novas is not words and notas == []
    _, notas = lt.aplicar_correcoes(words, {"de": "x", "para": "y"})
    assert len(notas) == 1


def test_para_com_mais_palavras_que_o_de():
    words = [w("habeascorpus", 2.0, 3.0)]
    novas, _ = lt.aplicar_correcoes(words, [{"de": "habeascorpus", "para": "habeas corpus"}])
    assert [x["text"] for x in novas] == ["habeas", "corpus"]
    assert novas[0]["start"] == 2.0 and novas[-1]["end"] == 3.0
    assert novas[0]["end"] == pytest.approx(novas[1]["start"])


# ---------------------------------------------------------------- sugerir

def test_sugere_saida_temporaria_sem_aplicar():
    words = caso_saidinha()
    sug = lt.sugerir_correcoes(words)
    assert len(sug) == 1
    s = sug[0]
    assert s["de"] == "saí da temporárias"
    assert s["para"] == "saídas temporárias"
    assert s["t"] == 8.84 and s["ocorrencias"] == 1 and s["motivo"]
    assert words == caso_saidinha()  # nao aplicou


def test_sugere_saida_temporaria_singular():
    words = [w("a", 1.0, 1.1), w("saí", 1.1, 1.3), w("da", 1.3, 1.4),
             w("temporária.", 1.4, 2.0)]
    sug = lt.sugerir_correcoes(words)
    assert [(s["de"], s["para"]) for s in sug] == [("saí da temporária", "saída temporária")]
    # a sugestao aplicada da certo
    novas, _ = lt.aplicar_correcoes(words, sug)
    assert [x["text"] for x in novas] == ["a", "saída", "temporária."]


@pytest.mark.parametrize("partes", [
    ["semi", "-aberto"], ["semi-", "aberto"], ["semi", "-", "aberto"], ["Semi", "aberto,"],
])
def test_sugere_semiaberto(partes):
    words = [w("regime", 0.0, 0.5)] + [w(p, 0.5 + i * 0.2, 0.7 + i * 0.2)
                                       for i, p in enumerate(partes)]
    sug = lt.sugerir_correcoes(words)
    assert len(sug) == 1 and sug[0]["para"] == "semiaberto"
    novas, notas = lt.aplicar_correcoes(words, sug)
    assert normal_texto(novas)[1] == "semiaberto"
    assert "aplicada" in notas[0]


def normal_texto(words):
    return [lt.normalizar(x["text"]) for x in words]


def test_sugestoes_repetidas_contam_ocorrencias():
    words = caso_saidinha() + [w("saí", 20.0, 20.2), w("da", 20.2, 20.3),
                               w("temporárias", 20.3, 21.0)]
    sug = lt.sugerir_correcoes(words)
    assert len(sug) == 1 and sug[0]["ocorrencias"] == 2 and sug[0]["t"] == 8.84


def test_nao_sugere_o_que_esta_certo():
    words = [w("ele", 0.0, 0.2), w("sai", 0.2, 0.4), w("da", 0.4, 0.5), w("prisão", 0.5, 1.0),
             w("no", 1.0, 1.1), w("semiaberto", 1.1, 1.8), w("saída", 2.0, 2.4),
             w("temporária", 2.4, 3.0), w("semi", 3.0, 3.2), w("final", 3.2, 3.6)]
    assert lt.sugerir_correcoes(words) == []
    assert lt.sugerir_correcoes([]) == []


def test_texto_sugestoes():
    assert "Nenhum" in lt.texto_sugestoes([])
    txt = lt.texto_sugestoes(lt.sugerir_correcoes(caso_saidinha()))
    assert "saí da temporárias" in txt and "8,84 s" in txt and "Números" in txt


def test_normalizar():
    assert lt.normalizar("Temporárias,") == "temporarias"
    assert lt.normalizar("-aberto") == "aberto"
    assert lt.normalizar("art. 51") == "art51"
    assert lt.normalizar("-") == ""


def test_montar_usa_as_correcoes_na_legenda(tmp_path):
    """Ligacao no montar: a legenda le a transcricao corrigida; a original fica."""
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "_agente" / "kit"))
    import montar
    trab = tmp_path / "t"
    (trab / "entrada").mkdir(parents=True)
    v = trab / "versoes" / "v1"
    v.mkdir(parents=True)
    orig = {"words": [{"text": "saí", "start": 8.84, "end": 9.04}, {"text": "da", "start": 9.04, "end": 9.14},
                      {"text": "temporárias", "start": 9.14, "end": 9.98}, {"text": "pra", "start": 9.98, "end": 10.4}]}
    (trab / "entrada" / "transcricao.json").write_text(json.dumps(orig, ensure_ascii=False), encoding="utf-8")
    notas = []
    tr = montar._transcricao_corrigida(trab, {"correcoes": [{"de": "saí da temporárias", "para": "saída temporária"}]},
                                       v, lambda tipo, texto, **k: notas.append(texto))
    textos = [w["text"] for w in json.loads(tr.read_text(encoding="utf-8"))["words"]]
    assert textos == ["saída", "temporária", "pra"]
    assert json.loads((trab / "entrada" / "transcricao.json").read_text(encoding="utf-8")) == orig
    assert notas and notas[0].startswith("legenda:")
    assert montar._transcricao_corrigida(trab, {}, v, None) == trab / "entrada" / "transcricao.json"
