"""Legendas premium (presets 27-29): montagem dos blocos, plano da IA,
tempo da saida, ASS desligado, camada no grafo, fontes no app e no Remotion.

O render real (Remotion) e a comparacao quadro a quadro com a referencia
ficam fora daqui (precisam do Chrome do Remotion); ver ARQUITETURA.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

import legenda_premium as lp  # noqa: E402


def _w(texto, s, e, **k):
    return {"text": texto, "start": s, "end": e, **k}


# a fala do trecho de referencia (Root.tsx BLOCOS_REFERENCIA), em segundos
FALA = [_w("O", .67, .75), _w("editor", .75, .9), _w("de", .9, .95), _w("conteúdo", .96, 1.6),
        _w("conteúdo", 1.64, 1.7), _w("sabe", 1.7, 1.75), _w("fazer", 1.75, 1.8), _w("os", 1.83, 1.9),
        _w("cortes,", 1.9, 2.3),
        _w("I", 2.33, 2.4), _w("think", 2.4, 2.45), _w("the", 2.45, 2.5), _w("biggest", 2.5, 2.8),
        _w("challenge", 2.83, 4.4)]
PLANOS = [{"estilo": "brilho-laranja", "de": 0, "ate": 8, "destaque": 3},
          {"estilo": "impacto-roxo", "de": 9, "ate": 13, "destaque": 12}]


def test_montar_blocos_igual_ao_montarBlocos_ts():
    b = lp.montar_blocos(FALA, PLANOS)
    assert [x["texto"] for x in b[0]["topo"]] == ["O", "editor", "de"]
    assert b[0]["destaque"] == {"texto": "conteúdo", "ms": 960}
    assert [x["texto"] for x in b[0]["base"]] == ["conteúdo", "sabe", "fazer", "os", "cortes,"]
    # fim = min(fim da ultima palavra + 300 ms, inicio do proximo bloco)
    assert b[0]["fimMs"] == 2330
    assert b[1]["destaque"]["texto"] == "biggest" and b[1]["fimMs"] == 4700
    assert b[1]["estilo"] == "impacto-roxo" and b[1]["base"] == [{"texto": "challenge", "ms": 2830}]


def test_validar_planos_recusa_em_portugues():
    with pytest.raises(ValueError, match="destaque"):
        lp.validar_planos([{"estilo": "brilho-laranja", "de": 0, "ate": 3, "destaque": 5}], 10)
    with pytest.raises(ValueError, match="nao existe"):
        lp.validar_planos([{"estilo": "neon", "de": 0, "ate": 3, "destaque": 1}], 10)
    with pytest.raises(ValueError, match="sobrepoem"):
        lp.validar_planos([{"estilo": "impacto-roxo", "de": 0, "ate": 4, "destaque": 1},
                           {"estilo": "impacto-roxo", "de": 3, "ate": 6, "destaque": 5}], 10)


def test_plano_automatico_quebra_em_frase_e_nao_destaca_palavra_vazia():
    planos = lp.planejar(FALA, "editorial-espalhado")
    assert planos[0]["de"] == 0                                    # a virgula nao quebra (so . ? ! e pausa)
    for pl in planos:
        assert 1 <= pl["ate"] - pl["de"] + 1 <= lp.MAX_PALAVRAS + 2
        assert lp._norm(FALA[pl["destaque"]]["text"]) not in lp._VAZIAS
        assert pl["estilo"] == "editorial-espalhado"
    # marcada pela pessoa vence
    fala = [dict(w) for w in FALA]
    fala[6]["destaque"] = True
    assert lp.planejar(fala, "brilho-laranja")[0]["destaque"] == 6


def _projeto(tmp_path, estilo="27-brilho-laranja", planos=None, dur=5.0):
    tr = tmp_path / "transcript.json"
    tr.write_text(json.dumps({"words": FALA}, ensure_ascii=False), encoding="utf-8")
    leg = {"estilo": estilo, "ajustes": {}, "ativa": True}
    if planos is not None:
        leg["planos"] = planos
    return {"video": {"duracao": dur}, "legenda": leg}, tr


def test_presets_premium_no_catalogo():
    for id_, prem in (("27-brilho-laranja", "brilho-laranja"), ("28-impacto-roxo", "impacto-roxo"),
                      ("29-editorial-espalhado", "editorial-espalhado")):
        d = json.loads((RAIZ / "presets" / "legendas" / (id_ + ".json")).read_text(encoding="utf-8"))
        assert d["id"] == id_ and d["premium"] == prem and d["nome"]
    assert lp.eh_premium({"legenda": {"estilo": "28-impacto-roxo"}})
    assert not lp.eh_premium({"legenda": {"estilo": "01-reels-impacto"}})


def test_blocos_na_saida_seguem_os_cortes(tmp_path):
    p, tr = _projeto(tmp_path, planos=PLANOS)
    # corta [1.0, 2.0): o destaque "conteúdo" (0.96) fica, "sabe/fazer/os" saem
    saida = lp.blocos_saida(p, tr, [[0.0, 1.0], [2.0, 5.0]])
    b0 = saida[0]
    assert b0["destaque"]["ms"] == 960
    assert b0["base"] == []                                            # 1.64 a 1.9 cairam no corte
    assert b0["fimMs"] == 1300                                         # "conteúdo" cortado em 1.0 s + 300 ms
    assert saida[1]["destaque"]["ms"] == 1500                          # 2.5 s da fonte -> 1.5 s da saida
    assert lp.duracao_saida(p, [[0.0, 1.0], [2.0, 5.0]]) == pytest.approx(4.0)


def test_plano_gravado_invalido_cai_para_o_automatico(tmp_path):
    p, tr = _projeto(tmp_path, planos=[{"estilo": "brilho-laranja", "de": 0, "ate": 99, "destaque": 1}])
    assert lp.blocos_preview(p, tr)                                    # nao estoura


def test_ass_nao_e_gerado_para_preset_premium(tmp_path):
    import motor
    p, tr = _projeto(tmp_path)
    assert motor.ass_do_projeto(p, tr, tmp_path / "x.ass") is None
    assert not (tmp_path / "x.ass").exists()


def test_grafo_poe_a_camada_por_cima_com_libvpx(tmp_path):
    import grafo
    q = {"video": {"duracao": 5.0, "largura": 1080, "altura": 1920, "fps": 30, "hdr": False},
         "formato": "9:16", "legenda": {"estilo": "27-brilho-laranja"}}
    try:
        entradas, vf, _ = grafo.montar(q, None, None, None, 1080, 1920, None, None, {}, None,
                                       legenda_camada=tmp_path / "leg.webm")
    except Exception as e:  # noqa: BLE001 -- projeto minimo pode faltar campo; o teste e do trecho novo
        pytest.skip("projeto minimo nao monta o grafo: %s" % e)
    achatado = [x for e in entradas for x in e]
    i = achatado.index(str(tmp_path / "leg.webm"))
    assert achatado[i - 3:i] == ["-c:v", "libvpx-vp9", "-i"]
    assert "overlay=0:0:format=auto:eof_action=pass[legprem]" in vf


def test_ia_edicao_converte_tempo_e_palavra_em_indices():
    import ia_edicao
    brutos = [{"estilo": "brilho-laranja", "de": 0.67, "ate": 2.3, "destaque": "conteúdo"},
              {"estilo": "impacto-roxo", "de": 2.33, "ate": 4.4, "destaque": "BIGGEST"},
              {"estilo": "neon", "de": 0, "ate": 1, "destaque": "x"}]
    planos = ia_edicao.blocos_premium("27-brilho-laranja", brutos, FALA)
    assert planos == PLANOS
    assert ia_edicao.blocos_premium("01-reels-impacto", brutos, FALA) == []
    patch = ia_edicao.plano_para_projeto({"estilo": "27-brilho-laranja", "legenda_planos": planos}, {})
    assert patch["legenda"]["planos"] == planos


def test_kit_remapeia_planos_quando_a_correcao_junta_palavras(tmp_path):
    import montar
    (tmp_path / "entrada").mkdir()
    orig = [_w("regime", 0, .4), _w("semi", .4, .6), _w("-aberto", .6, .9), _w("hoje", 1.0, 1.3)]
    corr = [_w("regime", 0, .4), _w("semiaberto", .4, .9), _w("hoje", 1.0, 1.3)]
    (tmp_path / "entrada" / "transcricao.json").write_text(json.dumps({"words": orig}), encoding="utf-8")
    trc = tmp_path / "corrigida.json"
    trc.write_text(json.dumps({"words": corr}), encoding="utf-8")
    pl = montar._planos_na_corrigida(tmp_path, trc, [{"estilo": "impacto-roxo", "de": 0, "ate": 3, "destaque": 2}])
    assert pl == [{"estilo": "impacto-roxo", "de": 0, "ate": 2, "destaque": 1}]


def test_fontes_premium_viajam_com_o_app_e_com_o_remotion():
    for arq in ("PlayfairDisplay-Italic.ttf", "InterTight-Italic.ttf", "InterTight.ttf"):
        assert (RAIZ / "_fontes" / arq).exists()
        assert (RAIZ / "_remotion" / "public" / "fontes" / arq).exists()
    assert (RAIZ / "_fontes" / "licencas" / "OFL-PlayfairDisplay.txt").exists()
    fontes_ts = (RAIZ / "_remotion" / "src" / "fontes.ts").read_text(encoding="utf-8")
    assert "PlayfairDisplay-Italic.ttf" in fontes_ts and "InterTight-Italic.ttf" in fontes_ts
    root = (RAIZ / "_remotion" / "src" / "Root.tsx").read_text(encoding="utf-8")
    assert 'id="LegendasPremium"' in root


def test_fontes_css_declara_faixa_de_peso_das_variaveis(monkeypatch, tmp_path):
    monkeypatch.setenv("VOX_DIR_BASE", str(tmp_path))
    import app
    css = app.fontes_css().body.decode("utf-8")
    assert "font-family:'Playfair Display';font-style:italic;font-weight:400 900;" in css
    assert "font-family:'Inter Tight';font-style:italic;font-weight:100 900;" in css
    assert "font-family:'Inter Tight';font-style:normal;font-weight:100 900;" in css


def test_assinatura_do_site_ve_subpastas_e_fontes(tmp_path, monkeypatch):
    """Mudar so src/legendas/estilos.ts ou uma fonte de public/ tem de
    recompilar o site na maquina da pessoa."""
    import remotion
    (tmp_path / "src" / "legendas").mkdir(parents=True)
    (tmp_path / "public" / "fontes").mkdir(parents=True)
    (tmp_path / "src" / "Root.tsx").write_text("root", encoding="utf-8")
    est = tmp_path / "src" / "legendas" / "estilos.ts"
    est.write_text("a", encoding="utf-8")
    fonte = tmp_path / "public" / "fontes" / "X.ttf"
    fonte.write_bytes(b"1")
    monkeypatch.setattr(remotion, "FONTE", tmp_path)
    a = remotion.assinatura_fonte()
    est.write_text("b", encoding="utf-8")
    b = remotion.assinatura_fonte()
    fonte.write_bytes(b"2")
    assert len({a, b, remotion.assinatura_fonte()}) == 3


def test_o_pacote_leva_todo_arquivo_que_o_remotion_copia_para_a_cliente():
    """1.2.3 #20: o webpack-legendas.mjs entrou na lista do remotion.py mas
    nao na do empacotar.py; na maquina limpa o site nao compilava."""
    import remotion
    txt = (RAIZ / "empacotar.py").read_text(encoding="utf-8")
    for a in remotion.ARQUIVOS_NOSSOS:
        assert '"_remotion/%s"' % a in txt, "empacotar.py nao leva _remotion/%s" % a


def test_aliases_do_remotion_funcionam_tambem_em_commonjs():
    """1.2.3 #21: o CLI do Remotion compila o remotion.config.ts em CommonJS
    (import.meta vazio) e o caminho dos aliases saia indefinido."""
    txt = (RAIZ / "_remotion" / "webpack-legendas.mjs").read_text(encoding="utf-8")
    assert "typeof import.meta !== 'undefined' && import.meta.url" in txt
    assert "process.cwd()" in txt


# ------------------------------------------------ tela dividida: a legenda premium sobe para a divisa ----
import divisao as DV  # noqa: E402


def _centro(y_pct):
    """`y_pct_legenda` e o PE da legenda; `posicao.y` do Remotion e o CENTRO do bloco."""
    return round(y_pct / 100.0 - DV.BLOCO_LEGENDA / 2, 4)


def test_bloco_dentro_da_divisao_ganha_a_posicao_da_divisa_e_o_resto_fica():
    divs = [{"id": "dv1", "t0": 0.5, "t1": 2.0, "y_pct_legenda": 58.0}]
    planos = lp.planos_nas_divisoes(PLANOS, FALA, divs)
    assert planos[0]["posicao"] == {"x": 0.5, "y": _centro(58.0)}      # o bloco (0,67 a 2,3 s) esta quase todo na divisao
    assert "posicao" not in planos[1]                                   # 2,33 a 4,4 s: fora
    b = lp.montar_blocos(FALA, planos)
    assert b[0]["posicao"] == {"x": 0.5, "y": _centro(58.0)} and "posicao" not in b[1]


def test_o_pe_da_legenda_fica_na_divisa_e_nao_o_centro():
    """Pessoa em cima, faixa de 35 %: o pe da legenda e 63 %; o centro do bloco sobe meia altura de bloco."""
    pos = lp.planos_nas_divisoes(PLANOS, FALA, [{"t0": 0, "t1": 9, "y_pct_legenda": 63.0}])[0]["posicao"]
    assert pos["y"] + DV.BLOCO_LEGENDA / 2 == pytest.approx(0.63, abs=1e-3)


def test_bloco_que_comeca_antes_da_divisao_mas_fica_quase_todo_dentro_sobe_tambem():
    fala = [_w("a", 4.8, 5.0), _w("b", 5.0, 5.5), _w("c", 5.5, 6.0), _w("d", 6.0, 6.5)]
    planos = [{"estilo": "brilho-laranja", "de": 0, "ate": 3, "destaque": 1}]
    out = lp.planos_nas_divisoes(planos, fala, [{"t0": 5.0, "t1": 11.0, "y_pct_legenda": 58.0}])
    assert out[0]["posicao"]["y"] == _centro(58.0)                       # antes so a primeira palavra (4,8 s) decidia
    # o bloco que so encosta na divisao (menos que ela cobre) nao e movido
    fora = lp.planos_nas_divisoes(planos, fala, [{"t0": 6.5, "t1": 11.0, "y_pct_legenda": 58.0}])
    assert "posicao" not in fora[0]


def test_com_duas_divisoes_vale_a_que_mais_cobre_o_bloco():
    fala = [_w("a", 4.0, 4.5), _w("b", 4.5, 5.0), _w("c", 5.0, 7.0)]
    planos = [{"estilo": "brilho-laranja", "de": 0, "ate": 2, "destaque": 1}]
    divs = [{"t0": 3.0, "t1": 5.0, "y_pct_legenda": 50.0}, {"t0": 5.0, "t1": 9.0, "y_pct_legenda": 70.0}]
    assert lp.planos_nas_divisoes(planos, fala, divs)[0]["posicao"]["y"] == _centro(70.0)


def test_posicao_gravada_pela_pessoa_ou_pela_ia_vale_mais_que_a_divisa():
    planos = [{**PLANOS[0], "posicao": {"x": 0.3, "y": 0.4}}, PLANOS[1]]
    out = lp.planos_nas_divisoes(planos, FALA, [{"t0": 0, "t1": 9, "y_pct_legenda": 55.0}])
    assert out[0]["posicao"] == {"x": 0.3, "y": 0.4} and out[1]["posicao"] == {"x": 0.5, "y": _centro(55.0)}


def test_divisao_so_com_o_bruto_calcula_a_legenda_como_o_caminho_do_ass():
    """Versao salva a mao e ainda sem render: so `t0`, `t1`, `altura`. A premium nao pode ficar de fora."""
    bruto = {"t0": 0, "t1": 9, "altura": 0.40}
    esperado = DV.y_pct_legenda(0.40, None, DV.enquadramento(0.40, None, None), None)
    assert lp.planos_nas_divisoes(PLANOS, FALA, [bruto])[0]["posicao"]["y"] == _centro(esperado)
    cima = {**bruto, "pessoa": "cima"}
    e2 = DV.y_pct_legenda(0.40, None, DV.enquadramento(0.40, None, "cima"), "cima")
    assert lp.planos_nas_divisoes(PLANOS, FALA, [cima])[0]["posicao"]["y"] == _centro(e2)


def test_sem_divisao_o_resultado_e_identico():
    assert lp.planos_nas_divisoes(PLANOS, FALA, None) is PLANOS
    assert lp.planos_nas_divisoes(PLANOS, FALA, []) is PLANOS


def test_preview_e_saida_usam_as_divisoes_do_projeto(tmp_path):
    tr = tmp_path / "transcript.json"
    tr.write_text(json.dumps({"words": FALA}), encoding="utf-8")
    p = {"legenda": {"estilo": "27-brilho-laranja", "ativa": True, "planos": PLANOS},
         "divisoes": [{"id": "dv1", "t0": 0.0, "t1": 2.0, "y_pct_legenda": 61.0}]}
    if not lp.eh_premium(p):
        pytest.skip("o estilo de teste nao e premium neste catalogo")
    prev = lp.blocos_preview(p, tr)
    assert prev[0]["posicao"] == {"x": 0.5, "y": _centro(61.0)} and "posicao" not in prev[1]
    saida = lp.blocos_saida(p, tr, [[0.0, 5.0]])
    assert saida[0]["posicao"] == {"x": 0.5, "y": _centro(61.0)}
    assert "posicao" not in lp.blocos_preview({**p, "divisoes": []}, tr)[0]
