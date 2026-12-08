"""Versao a mao (CONTRATO-VERSAO-MAO.md): edicao.json <-> editor, no MESMO projeto.

    python -m pytest testes/test_versao_mao.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

from agente import sessao, trabalho, versao_mao  # noqa: E402


def _base(tmp_path):
    d = tmp_path / "Projetos" / "p1"
    (d / "source").mkdir(parents=True)
    (d / "captions").mkdir()
    (d / "source" / "bruto.MOV").write_bytes(b"x" * 1000)
    p = {"id": "p1", "nome": "teste", "formato": "9:16",
         "video": {"arquivo": "bruto.MOV", "duracao": 35.4, "largura": 1080, "altura": 1920, "fps": 30}}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    trab = trabalho.preparar(d, p)
    (trab / "assets" / "card.webm").write_bytes(b"webm" * 50)
    (trab / "assets" / "card.webm.props.json").write_text(json.dumps(
        {"tipo": "card_noticia", "props": {"titulo": "Oi", "x": 0.5, "y": 0.3, "escala": 0.9}}), encoding="utf-8")
    (trab / "assets" / "forum.jpg").write_bytes(b"jpg" * 30)
    v = trab / "versoes" / "v3"
    v.mkdir(parents=True)
    (v / "final.mp4").write_bytes(b"mp4")
    ed = {"versao": "v3", "pedido": "edita", "manter": [[0.0, 1.46], [2.18, 35.3]],
          "legenda": {"estilo": "08-juridico-premium", "ajustes": {"y_pct": 74}},
          "camadas": [{"tipo": "motion", "arquivo": "assets/card.webm", "t0": 5.8, "t1": 10.8,
                       "rotulo": "card da notícia"},
                      {"tipo": "imagem", "arquivo": "assets/forum.jpg", "t0": 14.0, "t1": 17.0,
                       "x": 0.5, "y": 0.2, "largura": 0.6, "entrada": {"tipo": "deslizar_cima", "dur": 0.4}}],
          "fundo": {"cenario": "escritorio-lounge", "desfoque": 4},
          "zoom": {"alternado": True, "intensidade": 1.06, "lento": False, "trechos": []},
          "audio": {"normalizar": True, "reduzir_ruido": False, "melhorar_voz": True},
          "marca": {"arroba": "@perfil", "pos": "sup-esq", "x": 0.1, "y": 0.05}}
    (v / "edicao.json").write_text(json.dumps(ed, ensure_ascii=False), encoding="utf-8")
    return d, p, trab, ed


def test_ida_e_volta_mantem_camadas_posicoes_e_tempos(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    patch = versao_mao.edicao_para_editor(trab, d, ed, p)
    assert patch["cortes"][1] == {"id": "m1", "inicio": 2.18, "fim": 35.3, "ativo": True}
    mo = patch["motion"][0]
    assert mo["id"] == "k0" and mo["tipo"] == "card_noticia" and mo["props"]["titulo"] == "Oi"
    assert mo["estado"] == "ok" and (d / "midia" / mo["arquivo"]).exists() and mo["y"] == 0.3
    el = patch["elementos"][0]
    assert el["id"] == "k1" and el["escala"] == 0.6 and (d / "midia" / el["arquivo"]).exists()
    assert patch["marca"]["ativa"] and patch["marca"]["id"] == "marca"
    assert patch["auto"]["remover_silencios"] is False and patch["fundo"]["modo"] == "cenario"
    proj = {**p, **patch}
    volta = versao_mao.editor_para_edicao(proj, ed, trab, d)
    assert volta["manter"] == ed["manter"] and volta["origem"] == "mao" and volta["base"] == "v3"
    assert [c["id"] for c in volta["camadas"]] == ["k0", "k1"]
    assert volta["camadas"][0]["arquivo"] == "assets/card.webm"          # mesmo arquivo: mesmo caminho
    assert (volta["camadas"][1]["x"], volta["camadas"][1]["y"], volta["camadas"][1]["largura"]) == (0.5, 0.2, 0.6)
    assert (volta["camadas"][1]["t0"], volta["camadas"][1]["t1"]) == (14.0, 17.0)
    assert volta["fundo"]["cenario"] == "escritorio-lounge" and volta["legenda"]["estilo"] == "08-juridico-premium"
    assert volta["notas"].startswith("sem mudanças")


def test_apagar_card_e_mover_marca_aparecem_nas_notas(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    proj = {**p, **versao_mao.edicao_para_editor(trab, d, ed, p)}
    proj["motion"] = []
    proj["marca"].update({"x": 0.8, "y": 0.12})
    proj["trilhas"]["A1"]["desvinculada"] = True
    proj["audio_trechos"] = [{"id": "a0", "t0": 0.0, "t1": 1.46, "em": 0.0},
                             {"id": "a1", "t0": 2.18, "t1": 12.0, "em": 1.46},
                             {"id": "a2", "t0": 14.5, "t1": 35.3, "em": 11.28}]
    n = versao_mao.editor_para_edicao(proj, ed, trab, d)["notas"]
    assert "card da notícia apagado" in n
    assert "@ movido para x=0,8 y=0,12" in n
    assert "áudio cortado 12,0–14,5 s" in n


def test_salvar_mao_cria_vn_listada_sem_render_e_ligar_render(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    versao_mao.entrar_modo_mao(d, "v3")
    r = versao_mao.salvar_mao(d)
    assert r["versao"] == "v4" and r["rotulo"] == "v4 à mão"
    v4 = [v for v in r["versoes"] if v["versao"] == "v4"][0]
    assert v4["sem_render"] is True and v4["origem"] == "mao" and v4["rotulo"] == "v4 à mão"
    h = sessao.historico(d)
    assert h[-1]["papel"] == "versao" and h[-1]["versao"] == "v4"
    assert sessao.versao_mao_mais_nova(trab) == "v4"
    assert "versoes/v4/edicao.json" in sessao.resumo_sessao_nova(trab, d)
    (d / "renders").mkdir()
    (d / "renders" / "final.mp4").write_bytes(b"render")
    assert versao_mao.ligar_render(d, d / "renders" / "final.mp4") == "v4"
    v4 = [v for v in trabalho.versoes(trab) if v["versao"] == "v4"][0]
    assert v4["sem_render"] is False


def _cliente(tmp_path, monkeypatch):
    import app as backend
    import locais
    from starlette.testclient import TestClient
    monkeypatch.setattr(backend, "PROJETOS", tmp_path / "Projetos")
    monkeypatch.setattr(locais, "cache_do_projeto", lambda pid: tmp_path / "Cache" / pid)
    return TestClient(backend.app, raise_server_exceptions=False)


def test_rota_modo_mao_nao_cria_projeto_novo(tmp_path, monkeypatch):
    d, p, trab, ed = _base(tmp_path)
    c = _cliente(tmp_path, monkeypatch)
    antes = sorted(x.name for x in (tmp_path / "Projetos").iterdir())
    r = c.post("/api/projetos/p1/agente/modo-mao", json={"versao": "v3"})
    assert r.status_code == 200, r.text
    q = r.json()
    print("MODO-MAO", json.dumps({k: q[k] for k in ("id", "modo_mao", "cortes", "motion", "elementos", "marca")},
                                 ensure_ascii=False))
    assert q["id"] == "p1" and q["modo_mao"]["base"] == "v3"
    assert sorted(x.name for x in (tmp_path / "Projetos").iterdir()) == antes
    assert (d / "agente" / "editor_antes_modo_mao.json").exists()
    r2 = c.post("/api/projetos/p1/agente/salvar-mao")
    assert r2.status_code == 200, r2.text
    print("SALVAR-MAO", json.dumps(r2.json(), ensure_ascii=False))
    assert r2.json()["versao"] == "v4" and r2.json()["rotulo"] == "v4 à mão"
    assert c.post("/api/projetos/p1/agente/modo-mao", json={"versao": "../x"}).status_code == 400
    assert c.post("/api/projetos/p1/agente/modo-mao", json={"versao": "v9"}).status_code == 404


def test_projeto_antigo_a_mao_continua_abrindo(tmp_path, monkeypatch):
    d, p, trab, ed = _base(tmp_path)
    velho = tmp_path / "Projetos" / "p2"
    (velho / "source").mkdir(parents=True)
    (velho / "project.json").write_text(json.dumps({**p, "id": "p2", "nome": "teste · v3 (à mão)",
                                                    "origem_agente": {"projeto": "p1", "versao": "v3"}}),
                                        encoding="utf-8")
    c = _cliente(tmp_path, monkeypatch)
    r = c.get("/api/projetos/p2")
    assert r.status_code == 200, r.text
    assert r.json()["origem_agente"] == {"projeto": "p1", "versao": "v3"}
    assert c.post("/api/projetos/p2/agente/modo-mao", json={"versao": "v3"}).status_code == 400


# ------------------------------------------------ tela dividida: chat -> editor -> chat ----
DIVS = [{"id": "dv1", "t0": 5.0, "t1": 11.0, "altura": 0.4, "cor": "0B0B0F", "oy": 0.12, "y_pct_legenda": 58.0},
        {"id": "dv2", "t0": 14.0, "t1": 18.0, "altura": 0.35, "cor": "0B0B0F", "oy": 0.1, "y_pct_legenda": 55.0, "pessoa": "cima"}]


def _com_divisoes(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    ed = {**ed, "divisoes": [{k: v for k, v in x.items() if k not in ("id", "oy", "y_pct_legenda")} for x in DIVS],
          "divisoes_resolvidas": DIVS}
    return d, p, trab, ed


def test_divisoes_da_versao_chegam_ao_editor_com_o_que_o_player_precisa(tmp_path):
    d, p, trab, ed = _com_divisoes(tmp_path)
    patch = versao_mao.edicao_para_editor(trab, d, ed, p)
    assert [x["id"] for x in patch["divisoes"]] == ["dv1", "dv2"]
    assert patch["divisoes"][0]["oy"] == 0.12 and patch["divisoes"][0]["y_pct_legenda"] == 58.0   # o preview usa estes dois
    assert patch["divisoes"][1]["pessoa"] == "cima" and "pessoa" not in patch["divisoes"][0]
    # a camada que cruza a divisao fica ligada a ela (o editor poda a divisao sem camada)
    assert patch["motion"][0]["divisao"] == "dv1"                      # card de 5,8 a 10,8 s
    assert patch["elementos"][0]["divisao"] == "dv2"                   # imagem de 14 a 17 s: cruza a dv2


def test_versao_sem_divisao_limpa_as_divisoes_antigas_do_projeto(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    p = {**p, "divisoes": [dict(DIVS[0])]}
    assert versao_mao.edicao_para_editor(trab, d, ed, p)["divisoes"] == []


def test_ida_e_volta_preserva_as_divisoes_e_as_edicoes_da_pessoa(tmp_path):
    d, p, trab, ed = _com_divisoes(tmp_path)
    proj = {**p, **versao_mao.edicao_para_editor(trab, d, ed, p)}
    volta = versao_mao.editor_para_edicao(proj, ed, trab, d)
    assert volta["divisoes"] == [{"t0": 5.0, "t1": 11.0, "altura": 0.4, "cor": "0B0B0F"},
                                 {"t0": 14.0, "t1": 18.0, "altura": 0.35, "cor": "0B0B0F", "pessoa": "cima"}]
    assert "divisoes_resolvidas" not in volta                          # recalculado pelo `vox montar`, nao herdado
    assert volta["notas"].startswith("sem mudanças")
    # a pessoa alarga a primeira e apaga a segunda no editor: a versao nova reflete o que ela ve
    proj["divisoes"] = [{**proj["divisoes"][0], "t1": 12.5}]
    nova = versao_mao.editor_para_edicao(proj, ed, trab, d)
    assert nova["divisoes"] == [{"t0": 5.0, "t1": 12.5, "altura": 0.4, "cor": "0B0B0F"}]
    assert "tela dividida mudada (1 trecho)" in nova["notas"]
    proj["divisoes"] = []
    assert "divisoes" not in versao_mao.editor_para_edicao(proj, ed, trab, d)


def test_versao_sem_divisao_nao_ganha_a_chave(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    proj = {**p, **versao_mao.edicao_para_editor(trab, d, ed, p)}
    volta = versao_mao.editor_para_edicao(proj, ed, trab, d)
    assert "divisoes" not in volta and "divisoes_resolvidas" not in volta


# ------------------------------------------------ achados da revisao da integracao ----
def test_divisao_da_versao_e_fixa_e_o_podar_do_chat_nao_a_apaga():
    import divisao
    d = {"divisoes": [{"id": "dv1", "t0": 5, "t1": 9, "fixa": True},          # so cor, nenhuma camada
                      {"id": "dv2", "t0": 12, "t1": 15},                       # solta: o podar apaga
                      {"id": "dv3", "t0": 20, "t1": 24}],
         "motion": [{"id": "m1", "t0": 20, "t1": 24, "divisao": "dv3"}]}
    assert [x["id"] for x in divisao.podar(d)] == ["dv1", "dv3"]


def test_divisao_de_so_cor_chega_fixa_e_sobrevive(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    ed = {**ed, "camadas": [], "divisoes": [{"t0": 5.0, "t1": 9.0, "altura": 0.4}]}
    patch = versao_mao.edicao_para_editor(trab, d, ed, p)
    assert patch["divisoes"][0]["fixa"] is True and patch["divisoes"][0]["id"] == "dv1"


def test_valores_ruins_da_edicao_nao_entram_no_projeto(tmp_path):
    d, p, trab, ed = _base(tmp_path)
    ed = {**ed, "divisoes": [{"t0": "x", "t1": 3},                                     # tempo que nao e numero
                             {"t0": 8, "t1": 4},                                       # fim antes do inicio
                             {"t0": 5, "t1": 9, "altura": "alta"},                     # altura que nao e numero
                             {"t0": 12, "t1": 15, "cor": "000000,drawtext=text=x"},    # cor que iria para o filtro do ffmpeg
                             {"t0": 20, "t1": 24, "cor": "#0b0b0f"}]}
    divs = versao_mao.edicao_para_editor(trab, d, ed, p)["divisoes"]
    assert [x["t0"] for x in divs] == [12.0, 20.0]
    assert "cor" not in divs[0] and divs[1]["cor"] == "0B0B0F"
    assert all(x["altura"] == 0.4 for x in divs)


def test_comparacao_de_notas_ignora_altura_omitida_pessoa_baixo_e_ordem():
    base = {"divisoes": [{"t0": 20, "t1": 24, "pessoa": "baixo"}, {"t0": 5, "t1": 9}]}
    volta = {"divisoes": [{"t0": 5.0, "t1": 9.0, "altura": 0.4}, {"t0": 20.0, "t1": 24.0, "altura": 0.4}]}
    assert versao_mao.diferencas(base, volta, "v3").startswith("sem mudanças")
    mudou = {"divisoes": [{"t0": 5.0, "t1": 9.0, "altura": 0.45}, {"t0": 20.0, "t1": 24.0, "altura": 0.4}]}
    assert "tela dividida mudada (2 trechos)" in versao_mao.diferencas(base, mudou, "v3")


def test_volta_nao_grava_divisao_que_o_montar_recusa_e_avisa_nas_notas(tmp_path):
    d, p, trab, ed = _com_divisoes(tmp_path)
    proj = {**p, **versao_mao.edicao_para_editor(trab, d, ed, p)}
    proj["divisoes"] = [{"id": "a", "t0": 5.0, "t1": 11.0, "altura": 0.4},
                        {"id": "b", "t0": 12.0, "t1": 12.5, "altura": 0.4},          # menos de 1 s
                        {"id": "c", "t0": 14.0, "t1": 18.0, "altura": 1.0},          # cobrir a tela inteira
                        {"id": "d", "t0": 20.0, "t1": 24.0, "altura": 0.6}]          # fora da faixa: limita a 0,50
    volta = versao_mao.editor_para_edicao(proj, ed, trab, d)
    assert [(x["t0"], x["altura"]) for x in volta["divisoes"]] == [(5.0, 0.4), (20.0, 0.5)]
    assert "menos de 1 s" in volta["notas"] and "cobrindo a tela inteira" in volta["notas"]
