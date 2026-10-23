"""Analise da fala (motor/analise_fala.py + `vox analisar`): deterministica, local, sem API.

A transcricao de exemplo e escrita a mao (nao e de cliente) e rotulada frase a frase: o teste mede
acerto e cobertura do lexico, e prova que o card so recebe o que foi dito."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))

import analise_fala as AF  # noqa: E402


def falar(frases: list[str], ritmo: float = 0.34, pausa: float = 0.6, inicio: float = 0.0) -> list[dict]:
    """Frases -> palavras com tempo no formato do transcricao.json (uma pausa depois de cada frase)."""
    out, t = [], inicio
    for fr in frases:
        for tok in fr.split():
            out.append({"text": tok, "start": round(t, 2), "end": round(t + ritmo, 2), "type": "word"})
            t += ritmo
        t += pausa
    return out


# frase, tipo esperado (None = nao pede elemento)
JURIDICO = [
    ("Oi, pessoal, hoje eu vou falar sobre demissao sem justa causa.", None),                    # gancho
    ("Muita gente perde dinheiro porque nao conhece os proprios direitos.", None),
    ("Voce tem 30 dias para contestar a rescisao no sindicato.", "prazo"),
    ("A multa do FGTS e de 40 por cento sobre o saldo.", "numero"),
    ("Eu atendo muita gente com essa duvida.", None),
    ("Primeiro, junte o contrato de trabalho e os holerites.", "passos"),
    ("Segundo, reuna os comprovantes de deposito.", "passos"),
    ("Terceiro, procure um advogado de confianca.", "passos"),
    ("Isso e muito importante para o seu caso.", None),
    ("A diferenca entre demissao e pedido de demissao muda tudo.", "comparacao"),
    ("Isso causa muita confusao na hora de receber.", None),
    ("O artigo 477 da CLT trata do pagamento das verbas.", "citacao"),
    ("E uma situacao que ninguem merece passar.", None),
    ("Se isso aconteceu com voce, nao fique parado esperando.", None),
    ("Cada dia que passa pode custar caro no final.", None),
    ("Comente aqui embaixo e siga o perfil.", "chamada"),
]


def _tipos(res):
    return [(m["tipo"], m["layout"]) for m in res["momentos"]]


def test_gancho_e_chamada_ficam_com_a_pessoa():
    w = falar([f for f, _ in JURIDICO])
    res = AF.analisar(w)
    pessoa = [m for m in res["momentos"] if m["layout"] == "so_apresentador"]
    assert [m["tipo"] for m in pessoa] == ["gancho", "chamada"]
    assert pessoa[0]["t0"] < AF.GANCHO_ATE


def test_acerto_e_cobertura_na_transcricao_rotulada():
    w = falar([f for f, _ in JURIDICO])
    res = AF.analisar(w)
    achados = [m for m in res["momentos"] if m["layout"] != "so_apresentador"]
    esperados = {"prazo", "numero", "passos", "comparacao", "citacao"}
    tipos = {m["tipo"] for m in achados}
    assert esperados <= tipos, tipos                                    # cobertura: nenhum dos tipos escapa
    # acerto: nenhum momento cai numa frase que nao pede elemento
    for m in achados:
        dentro = [rot for (fr, rot), ini in zip(JURIDICO, _inicios(w)) if ini - 0.05 <= m["t0"] <= ini + 6.0]
        assert any(r for r in dentro), m
    assert "Primeiro" in " ".join(m["literal"] for m in achados if m["tipo"] == "passos")


def _inicios(w):
    """Inicio de cada frase de JURIDICO na transcricao falada."""
    out, i = [], 0
    for fr, _ in JURIDICO:
        out.append(w[i]["start"])
        i += len(fr.split())
    return out


def test_enumeracao_em_frases_vizinhas_vira_um_so_momento():
    w = falar(["Primeiro, junte os documentos.", "Segundo, procure um advogado.", "Terceiro, entre com o pedido."],
              pausa=0.5, inicio=4.0)
    res = AF.analisar(w, duracao=30.0)
    ms = [m for m in res["momentos"] if m["layout"] != "so_apresentador"]
    assert len(ms) == 1 and ms[0]["tipo"] in ("passos", "lista")
    assert "Segundo" in ms[0]["literal"] and "Terceiro" in ms[0]["literal"]
    assert ms[0]["t1"] - ms[0]["t0"] <= AF.JANELA_LISTA_MAX + 1e-6
    assert ms[0]["t1"] >= w[-1]["end"]                                   # a lista fica ate o ultimo item ser dito


def test_valores_so_o_que_a_pessoa_disse():
    w = falar(["Hoje eu falo de outra coisa.", "O prazo e de 30 dias e a multa e de R$ 5 mil, conforme o artigo 477 da lei 8.213."],
              inicio=4.0)
    res = AF.analisar(w, duracao=30.0)
    vals = [v for m in res["momentos"] for v in m["valores"]]
    assert "30 dias" in vals and any("5 mil" in v for v in vals) and any(v.lower().startswith("artigo 477") for v in vals)
    assert any(v.lower().startswith("lei 8.213") for v in vals)
    assert not any("40" in v for v in vals)                              # nada que nao foi dito


def test_fala_vaga_nao_gera_elemento():
    w = falar(["Entao pessoal, e isso que eu queria dizer.", "Vale a pena pensar nisso com calma.", "Voce sabe como e."],
              inicio=4.0)
    assert AF.analisar(w, duracao=30.0)["momentos"] == []


def test_conceito_sozinho_e_fraco_mas_com_outro_sinal_vale():
    fraco = AF.analisar(falar(["Isso significa que voce precisa esperar."], inicio=4.0), duracao=30.0)
    assert fraco["momentos"] == []
    forte = AF.analisar(falar(["Isso significa que o prazo e de 15 dias."], inicio=4.0), duracao=30.0)
    assert [m["tipo"] for m in forte["momentos"]] == ["prazo"]


def test_janela_comeca_na_palavra_que_ilustra_e_respeita_os_limites():
    w = falar(["Entao, depois de tudo isso que a gente conversou aqui hoje, a multa e de 40 por cento do saldo."],
              inicio=4.0)
    m = AF.analisar(w, duracao=40.0)["momentos"][0]
    palavra = next(x for x in w if x["text"] == "40")
    assert m["t0"] == pytest.approx(palavra["start"], abs=1.8)         # perto da palavra, nao do inicio da frase
    assert m["t0"] > w[0]["start"] + 1.0
    assert AF.JANELA_MIN - 1e-6 <= m["t1"] - m["t0"] <= AF.JANELA_MAX + 1e-6


def test_nao_ocupa_mais_que_o_teto_do_video_e_deixa_respiro(monkeypatch):
    frases = []
    for i in range(12):
        frases += ["Voce tem %d dias para pedir isso." % (10 + i), "Frase de apoio sem dado."]
    w = falar(frases, pausa=0.2, inicio=4.0)
    dur = w[-1]["end"] + 1

    def ocupado():
        ms = [m for m in AF.analisar(w, duracao=dur)["momentos"] if m["layout"] != "so_apresentador"]
        return ms, sum(m["t1"] - m["t0"] for m in ms)

    monkeypatch.setattr(AF, "FRACAO_MAX", 5.0)
    ms, sem_teto = ocupado()
    for a, b in zip(ms, ms[1:]):
        assert b["t0"] >= a["t1"] + AF.INTERVALO_MIN - 1e-6              # respiro entre cards
    monkeypatch.setattr(AF, "FRACAO_MAX", 0.2)
    ms2, com_teto = ocupado()
    assert len(ms2) >= 2 and com_teto <= 0.2 * dur + 1e-6 and com_teto < sem_teto   # o teto mordeu e sobrou o mais confiavel


def test_layout_tela_dividida_so_quando_a_janela_comporta():
    assert AF._tipo_e_layout(["lista"], 4.0, False)[1] == "tela_dividida"
    assert AF._tipo_e_layout(["lista"], 2.0, False)[1] == "sobreposicao"
    assert AF._tipo_e_layout(["numero"], 4.0, True)[1] == "sobreposicao"          # numero solto: card pequeno
    assert AF._tipo_e_layout(["numero", "prazo"], 4.0, True)[1] == "sobreposicao"
    assert AF._tipo_e_layout(["numero", "comparacao"], 4.0, True)[1] == "tela_dividida"


def test_cache_muda_com_a_transcricao_e_com_a_versao():
    a = falar(["Voce tem 30 dias."])
    b = falar(["Voce tem 31 dias."])
    assert AF.chave(a) == AF.chave(a) and AF.chave(a) != AF.chave(b)


def test_resultado_e_deterministico_e_serializavel():
    w = falar([f for f, _ in JURIDICO])
    r1, r2 = AF.analisar(w), AF.analisar(w)
    assert r1 == r2 and json.loads(json.dumps(r1, ensure_ascii=False)) == r1


def test_vazio_e_sem_palavras():
    assert AF.analisar([], 10.0)["momentos"] == []
    assert AF.analisar([{"text": " ", "start": 0, "end": 1, "type": "spacing"}], 10.0)["momentos"] == []


# ------------------------------------------------------------ comando do kit ----
@pytest.fixture
def kit(tmp_path, monkeypatch):
    sys.path.insert(0, str(RAIZ / "_agente" / "kit"))
    spec = importlib.util.spec_from_file_location("vox_kit_analise", RAIZ / "_agente" / "kit" / "vox.py")
    vox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vox)
    (tmp_path / "entrada").mkdir()
    (tmp_path / "projeto.json").write_text(json.dumps({"duracao": 40.0}), encoding="utf-8")
    w = falar([f for f, _ in JURIDICO])
    (tmp_path / "entrada" / "transcricao.json").write_text(json.dumps({"words": w}), encoding="utf-8")
    monkeypatch.setattr(vox, "TRABALHO", tmp_path)
    monkeypatch.setattr(vox, "projeto", lambda: {"duracao": 40.0})
    return vox, tmp_path


class _A:
    de = None
    ate = None


def test_vox_analisar_grava_cache_e_o_reaproveita(kit, capsys):
    vox, trab = kit
    vox.c_analisar(_A())
    saida = json.loads(capsys.readouterr().out)
    assert saida["momentos"] and "nao complete lei" in saida["aviso"]
    cache = trab / "entrada" / "analise.json"
    assert cache.exists()
    antes = cache.stat().st_mtime_ns
    vox.c_analisar(_A())
    assert cache.stat().st_mtime_ns == antes                            # nao recalculou
    assert json.loads(capsys.readouterr().out)["momentos"] == saida["momentos"]


def test_vox_analisar_filtra_por_intervalo_e_recusa_sem_transcricao(kit, capsys):
    vox, trab = kit
    a = _A()
    a.de, a.ate = 0.0, 3.0
    vox.c_analisar(a)
    assert all(m["t0"] < 3.0 for m in json.loads(capsys.readouterr().out)["momentos"])
    (trab / "entrada" / "transcricao.json").unlink()
    with pytest.raises(vox.Erro):
        vox.c_analisar(_A())


def test_o_modelo_le_a_regra_de_nao_inventar():
    p = (RAIZ / "_agente" / "PROMPT-EDITOR.md").read_text(encoding="utf-8")
    assert "vox analisar" in p and "Nunca invente" in p and "so_apresentador" in p
    import re
    doc = re.search(r'"""(.*?)"""', (RAIZ / "_agente" / "kit" / "vox.py").read_text(encoding="utf-8"), re.S).group(1)
    assert "vox analisar" in doc


def test_orgao_citado_nao_vira_norma_mas_artigo_sim():
    fgts = AF.analisar(falar(["A multa do FGTS e de 40 por cento sobre o saldo."], inicio=4.0), 30.0)["momentos"][0]
    assert fgts["tipo"] == "numero" and "40 por cento" in fgts["valores"][0]
    art = AF.analisar(falar(["O artigo 477 da CLT trata das verbas."], inicio=4.0), 30.0)["momentos"][0]
    assert art["tipo"] == "citacao" and art["valores"][0].lower() == "artigo 477"


def _mom(t0, t1, conf):
    return {"tipo": "numero", "layout": "sobreposicao", "t0": t0, "t1": t1, "confianca": conf}


def test_dois_momentos_colados_ficam_com_o_mais_confiavel():
    ms = AF._limitar([_mom(0.0, 3.0, 0.6), _mom(3.4, 6.0, 0.8)], 100.0)
    assert [m["confianca"] for m in ms] == [0.8]
    ms = AF._limitar([_mom(0.0, 3.0, 0.8), _mom(3.4, 6.0, 0.6)], 100.0)
    assert [m["confianca"] for m in ms] == [0.8]
    assert len(AF._limitar([_mom(0.0, 3.0, 0.6), _mom(4.0, 6.0, 0.8)], 100.0)) == 2     # respiro de 1 s: ficam os dois


def test_fala_curta_ainda_ganha_a_janela_minima():
    w = falar(["30 dias."], inicio=5.0)                                 # a frase dura menos de 1 s
    m = AF.analisar(w, duracao=40.0)["momentos"][0]
    assert m["t1"] - m["t0"] >= AF.JANELA_MIN - 1e-6


# ------------------------------------------------ achados da revisao (cada um falhava) ----
def _elem(frases, dur=60.0, **kw):
    return [m for m in AF.analisar(falar(frases, **kw), duracao=dur)["momentos"] if m["layout"] != "so_apresentador"]


def test_video_curto_nao_perde_o_unico_momento_importante():
    w = falar(["Oi.", "Existem tres dicas para voce hoje, primeiro estude, segundo pratique, terceiro revise tudo."],
              inicio=3.0)                                                    # video curto (~8 s) que comeca depois do gancho
    res = AF.analisar(w)
    ms = [m for m in res["momentos"] if m["layout"] != "so_apresentador"]
    assert len(ms) == 1 and ms[0]["tipo"] in ("lista", "passos")
    assert ms[0]["t1"] - ms[0]["t0"] >= AF.JANELA_MIN - 1e-6
    assert ms[0]["t1"] - ms[0]["t0"] <= max(AF.FRACAO_MAX * res["duracao"], AF.JANELA_MIN) + 1e-6


def test_gancho_nao_engole_a_frase_longa_nem_deixa_card_nos_primeiros_segundos():
    longa = ("Oi pessoal hoje eu quero falar sobre uma coisa muito importante que acontece com muita gente "
             "e o prazo de 30 dias para contestar e a multa de 40 por cento do FGTS.")
    res = AF.analisar(falar([longa]), duracao=40.0)
    g = [m for m in res["momentos"] if m["tipo"] == "gancho"][0]
    assert g["t1"] <= AF.GANCHO_ATE + 1e-6
    assert {"prazo", "numero"} & {m["tipo"] for m in res["momentos"]}      # o resto da frase segue a analise
    for m in res["momentos"]:
        if m["layout"] != "so_apresentador":
            assert m["t0"] >= AF.GANCHO_ATE - 1e-6
    ms = _elem(["Oi.", "Sao 5 erros que voce comete."], dur=40.0)
    assert all(m["t0"] >= AF.GANCHO_ATE - 1e-6 for m in ms)


def test_enumeracao_longa_nunca_traz_no_literal_o_que_foi_dito_depois_da_janela():
    w = falar(["Primeiro, junte o contrato de trabalho e todos os holerites dos ultimos meses antes de ir ao sindicato.",
               "Segundo, reuna os comprovantes de deposito do banco e tambem as guias pagas durante todo o periodo.",
               "Terceiro, procure um advogado de confianca hoje mesmo para analisar o seu caso com calma."],
              pausa=0.5, inicio=4.0)
    ms = [m for m in AF.analisar(w, duracao=90.0)["momentos"] if m["layout"] != "so_apresentador"]
    assert ms
    for m in ms:
        ultimo = m["literal"].split()[-1]
        fim = max(x["end"] for x in w if x["text"] == ultimo)
        assert fim <= m["t1"] + 1e-6, (m["literal"], m["t1"], fim)


def test_valores_nao_inventam_unidade_nem_palavra_solta():
    v = lambda t: [x for m in _elem([t], inicio=4.0) for x in m["valores"]]       # noqa: E731
    assert "2 mil" not in v("Voce tem 2 militares e 3 milagres no processo, em 5 dias.")
    assert not any(x.lower() in ("lei", "decreto") for x in v("Isso esta na lei. Depois do decreto. Sao 5 vezes."))
    assert "30 dias" in v("Voce tem 30 dias para pedir.")
    telefone = v("Em 30 dias ligue 11 99999-8888 para saber mais.")
    assert not any("99999" in x or "8888" in x for x in telefone)


def test_palavras_comuns_do_portugues_nao_viram_gatilho():
    for frase in ("Segundo o juiz o processo trabalhista segue na terceira vara na segunda-feira.",
                  "A partir de agora eu fico dentro de casa.", "Eu enquanto advogado digo isso com mais que carinho.",
                  "Ficou mil vezes mais feliz com isso.", "Mandei um link, ate a clinica."):
        assert _elem([frase], inicio=4.0) == [], frase
    assert _elem(["Segundo o STF o prazo e de 30 dias."], inicio=4.0)[0]["tipo"] == "prazo"
    assert _elem(["Primeiro, junte os documentos."], inicio=4.0)[0]["tipo"] in ("passos", "lista")


def test_chamada_so_no_fim_do_video():
    meio = AF.analisar(falar(["Entao veja o link abaixo de novo.", "Mais uma frase.", "E outra ainda aqui.", "Fim do video."],
                             inicio=4.0), duracao=40.0)
    assert not [m for m in meio["momentos"] if m["tipo"] == "chamada"]
    fim = AF.analisar(falar(["Tudo isso e muito claro.", "Comente aqui embaixo."], inicio=30.0), duracao=40.0)
    assert [m["tipo"] for m in fim["momentos"] if m["layout"] == "so_apresentador"] == ["chamada"]


def test_norma_nao_engole_o_prazo():
    m = _elem(["Voce tem 30 dias conforme a lei para contestar."], inicio=4.0)[0]
    assert m["tipo"] == "prazo" and "30 dias" in m["valores"]


def test_cache_tambem_depende_da_duracao_e_aguenta_json_estranho(kit):
    w = falar(["Voce tem 30 dias."])
    assert AF.chave(w, 30.0) != AF.chave(w, 31.0)
    vox, trab = kit
    (trab / "entrada" / "analise.json").write_text("[1, 2]", encoding="utf-8")
    vox.c_analisar(_A())                                                 # nao quebra: recalcula


# ------------------------------------------------ do que foi dito para a animacao da biblioteca ----
def test_numero_falado_so_converte_o_que_esta_escrito():
    f = AF._numero_falado
    assert f("40 por cento") == {"ate": 40, "sufixo": "%"}
    assert f("R$ 5 mil") == {"ate": 5, "prefixo": "R$ ", "sufixo": " mil"}
    assert f("30 dias") == {"ate": 30, "sufixo": " dias"}
    assert f("1.412") == {"ate": 1412}
    assert f("1,5") == {"ate": 1.5}
    assert f("artigo 477") is None


def test_prazo_e_numero_viram_contador_com_a_unidade_dita():
    m = _elem(["Voce tem 30 dias para contestar."], inicio=4.0)[0]
    assert m["motion"]["tipo"] == "contador" and m["motion"]["args"] == {"de": 0, "ate": 30, "sufixo": " dias"}
    m = _elem(["A multa do FGTS e de 40 por cento sobre o saldo."], inicio=4.0)[0]
    assert m["motion"]["args"]["ate"] == 40 and m["motion"]["args"]["sufixo"] == "%"
    assert "legenda" in m["motion"]["faltam"][0]                          # o que o numero mede e do agente, com a fala na mao


def test_enumeracao_vira_checklist_com_o_instante_de_cada_item():
    w = falar(["Primeiro, junte o contrato de trabalho.", "Segundo, reuna os holerites.", "Terceiro, procure um advogado."],
              pausa=0.5, inicio=4.0)
    m = [x for x in AF.analisar(w, duracao=60.0)["momentos"] if x["layout"] != "so_apresentador"][0]
    itens = m["motion"]["args"]["itens"]
    assert m["motion"]["tipo"] == "checklist" and [i["texto"] for i in itens] == [
        "Junte o contrato de trabalho", "Reuna os holerites", "Procure um advogado"]
    assert itens[0]["t"] == 0.0 and itens[1]["t"] > itens[0]["t"] and itens[2]["t"] > itens[1]["t"]
    # cada item acende quando a frase comeca de verdade
    inicio_f2 = next(x["start"] for x in w if x["text"] == "Segundo,")
    assert itens[1]["t"] == pytest.approx(inicio_f2 - m["t0"], abs=0.02)


def test_sugestao_nunca_inventa_texto_e_cabe_na_biblioteca():
    """O que sai em `motion.args` passa pela validacao do catalogo (mesma que o `vox motion` usa)."""
    sys.path.insert(0, str(RAIZ / "backend"))
    import motion_lib
    p = {"formato": "9:16", "video": {"fps": 30}, "tema": {}}
    w = falar(["Hoje vamos falar de outra coisa.", "Voce tem 30 dias.", "Primeiro, junte o contrato.", "Segundo, procure um advogado."],
              inicio=4.0)
    for m in AF.analisar(w, duracao=60.0)["momentos"]:
        sug = m.get("motion")
        if not sug or sug["tipo"] not in ("contador", "checklist"):
            continue
        props = motion_lib.validar(sug["tipo"], {**sug["args"], "t0": m["t0"], "t1": m["t1"]}, p)
        assert props["segundos"] == pytest.approx(m["t1"] - m["t0"], abs=0.01)
        falado = m["literal"].lower()
        for it in sug["args"].get("itens", []):
            assert it["texto"].lower().rstrip(".,") in falado             # texto do item vem da fala


def test_comparacao_e_citacao_pedem_que_o_agente_preencha():
    m = _elem(["A diferenca entre demissao e pedido de demissao muda tudo."], inicio=4.0)[0]
    assert m["motion"]["tipo"] == "comparacao" and m["motion"]["args"] == {} and "a_titulo" in m["motion"]["faltam"]
    m = _elem(["O artigo 477 da CLT trata das verbas."], inicio=4.0)[0]
    assert m["motion"]["tipo"] == "card_noticia" and "titulo" in m["motion"]["faltam"][0]
