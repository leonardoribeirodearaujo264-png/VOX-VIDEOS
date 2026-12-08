"""Tela dividida no chat (kit `vox`): `divisoes` no edicao.json, `vox divisao` e a montagem real.

Sem rede e sem gastar API: o ffmpeg roda de verdade numa fonte sintetica."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "_agente" / "kit"))

import divisao  # noqa: E402
import montar  # noqa: E402

DUR = 8.0
ROSTO = [0.30, 0.20, 0.40, 0.30]


def trilha(caixa=ROSTO, n=200):
    return {"amostras_por_s": 5.0, "caixas": [list(caixa)] * n, "cobertura": 1.0}


# --------------------------------------------------------------- _divisoes ----
def test_sem_divisoes_nada_muda():
    assert montar._divisoes({}, DUR, None) == []
    assert montar._divisoes({"divisoes": []}, DUR, trilha()) == []


def test_padrao_a_pessoa_fica_embaixo_e_o_campo_nem_aparece():
    d = montar._divisoes({"divisoes": [{"t0": 2, "t1": 5}]}, DUR, trilha())[0]
    assert "pessoa" not in d and d["altura"] == 0.40 and d["id"] == "dv1"
    esperado = divisao.enquadramento(0.40, [0.26, 0.16, 0.48, 0.38])           # rosto + 4% de margem
    assert d["oy"] == pytest.approx(esperado["oy"], abs=0.01)
    d2 = montar._divisoes({"divisoes": [{"t0": 2, "t1": 5, "pessoa": "baixo"}]}, DUR, trilha())[0]
    assert "pessoa" not in d2


def test_pessoa_em_cima_so_quando_pedida_e_a_legenda_acompanha():
    d = montar._divisoes({"divisoes": [{"t0": 2, "t1": 5, "pessoa": "cima", "altura": 0.45}]}, DUR, trilha())[0]
    assert d["pessoa"] == "cima"
    assert d["y_pct_legenda"] == divisao.y_pct_legenda(0.45, [0.26, 0.16, 0.48, 0.38],
                                                      divisao.enquadramento(0.45, [0.26, 0.16, 0.48, 0.38], "cima"), "cima") or d["y_pct_legenda"] == 88.0


def test_sem_trilha_de_rosto_supoe_o_meio_e_segue():
    d = montar._divisoes({"divisoes": [{"t0": 2, "t1": 5}]}, DUR, None)[0]
    assert d["oy"] == divisao.enquadramento(0.40, None)["oy"]


@pytest.mark.parametrize("ruim,trecho", [
    ({"t0": 2}, "precisa de"),
    ({"t0": "a", "t1": 5}, "numeros"),
    ({"t0": 5, "t1": 2}, "fora do video"),
    ({"t0": -1, "t1": 3}, "fora do video"),
    ({"t0": 2, "t1": 99}, "fora do video"),
    ({"t0": 2, "t1": 2.5}, "pelo menos 1 s"),
    ({"t0": 2, "t1": 5, "altura": 0.2}, "altura"),
    ({"t0": 2, "t1": 5, "altura": 0.9}, "altura"),
    ({"t0": 2, "t1": 5, "pessoa": "Cima"}, '"pessoa"'),
    ({"t0": 2, "t1": 5, "pessoa": True}, '"pessoa"'),
])
def test_divisao_invalida_vira_erro_claro(ruim, trecho):
    with pytest.raises(montar.ErroMontar, match=trecho):
        montar._divisoes({"divisoes": [ruim]}, DUR, None)


def test_divisoes_que_se_sobrepoem_sao_recusadas_e_as_vizinhas_nao():
    with pytest.raises(montar.ErroMontar, match="se sobrepoem"):
        montar._divisoes({"divisoes": [{"t0": 1, "t1": 4}, {"t0": 3, "t1": 6}]}, DUR, None)
    ok = montar._divisoes({"divisoes": [{"t0": 4, "t1": 6}, {"t0": 1, "t1": 4}]}, DUR, None)       # fora de ordem, encostando
    assert [d["id"] for d in ok] == ["dv1", "dv2"] and ok[0]["t0"] == 1.0


def test_lista_invalida():
    with pytest.raises(montar.ErroMontar, match="lista"):
        montar._divisoes({"divisoes": {"t0": 1}}, DUR, None)


# ------------------------------------------------ camadas dentro da divisao ----
def camada(x, y, t0=2.0, t1=5.0, alt=None, nome="card"):
    c = {"tipo": "motion", "arquivo": "assets/%s.webm" % nome, "t0": t0, "t1": t1, "x": x, "y": y, "rotulo": nome}
    if alt is not None:
        c["_alt"] = alt
    return c


def test_card_no_centro_da_faixa_passa_embaixo_e_em_cima():
    for pessoa in (None, "cima"):
        divs = montar._divisoes({"divisoes": [{"t0": 1, "t1": 6, **({"pessoa": pessoa} if pessoa else {})}]}, DUR, trilha())
        cx, cy = divisao.centro_elemento(0.40, pessoa)
        montar._conferir_camadas_nas_divisoes(divs, [camada(cx, cy)])


def test_card_fora_da_faixa_e_recusado_com_o_centro_certo_na_mensagem():
    divs = montar._divisoes({"divisoes": [{"t0": 1, "t1": 6}]}, DUR, trilha())
    with pytest.raises(montar.ErroMontar, match=r"centro certo e x=0\.50, y=0\.20") as e:
        montar._conferir_camadas_nas_divisoes(divs, [camada(0.5, 0.75)])                # o card no meio de baixo: em cima da pessoa
    assert "vox divisao" in str(e.value) and "card" in str(e.value)


def test_pessoa_em_cima_card_na_faixa_de_cima_da_tela_e_recusado():
    divs = montar._divisoes({"divisoes": [{"t0": 1, "t1": 6, "pessoa": "cima"}]}, DUR, trilha())
    with pytest.raises(montar.ErroMontar, match="pessoa em cima, elemento embaixo"):
        montar._conferir_camadas_nas_divisoes(divs, [camada(0.5, 0.15)])


def test_card_que_passa_da_area_segura_e_recusado_mesmo_com_o_centro_dentro():
    divs = montar._divisoes({"divisoes": [{"t0": 1, "t1": 6, "pessoa": "cima"}]}, DUR, trilha())
    cx, cy = divisao.centro_elemento(0.40, "cima")
    with pytest.raises(montar.ErroMontar, match="altura maxima do card"):
        montar._conferir_camadas_nas_divisoes(divs, [camada(cx, cy, alt=0.40)])           # 40% de altura: sai da faixa
    montar._conferir_camadas_nas_divisoes(divs, [camada(cx, cy, alt=0.10)])               # 10%: cabe


def test_camada_fora_do_tempo_da_divisao_nao_conta():
    divs = montar._divisoes({"divisoes": [{"t0": 3, "t1": 6}]}, DUR, trilha())
    montar._conferir_camadas_nas_divisoes(divs, [camada(0.5, 0.75, t0=0.0, t1=3.0)])       # termina onde a divisao comeca
    montar._conferir_camadas_nas_divisoes(divs, [camada(0.5, 0.75, t0=6.0, t1=8.0)])


def test_camada_sem_posicao_conhecida_nao_e_chutada():
    divs = montar._divisoes({"divisoes": [{"t0": 1, "t1": 6}]}, DUR, trilha())
    montar._conferir_camadas_nas_divisoes(divs, [{"tipo": "motion", "arquivo": "a.webm", "t0": 2, "t1": 3}])


# ----------------------------------------------------------- chave da imagem ----
def test_mudar_so_a_divisao_muda_a_chave_do_video_sem_legenda():
    q = {"auto": {}, "fundo": {"modo": "nenhum"}, "formato": "9:16", "motion": [], "elementos": [], "divisoes": []}
    a = montar._chave_imagem(q, None, {}, {}, None, None)
    q2 = {**q, "divisoes": [{"id": "dv1", "t0": 1, "t1": 4, "altura": 0.4, "oy": 0.1}]}
    q3 = {**q, "divisoes": [{"id": "dv1", "t0": 1, "t1": 4, "altura": 0.4, "oy": 0.1, "pessoa": "cima"}]}
    assert montar._chave_imagem(q2, None, {}, {}, None, None) != a
    assert montar._chave_imagem(q3, None, {}, {}, None, None) != montar._chave_imagem(q2, None, {}, {}, None, None)


# -------------------------------------------------------------- vox divisao ----
@pytest.fixture
def kit(tmp_path, monkeypatch):
    (tmp_path / "entrada").mkdir()
    (tmp_path / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/v.mp4", "duracao": DUR, "largura": 540, "altura": 960, "fps": 30}), encoding="utf-8")
    (tmp_path / "entrada" / "v.mp4").write_bytes(b"x")
    monkeypatch.setenv("VOX_TRABALHO", str(tmp_path))
    # o kit e carregado por CAMINHO, com nome proprio: `import vox` pode achar o vox.pyw da raiz (a janela do
    # app) e mexer em sys.modules["vox"] quebraria os outros testes do kit
    import importlib.util
    spec = importlib.util.spec_from_file_location("vox_kit_divisao", RAIZ / "_agente" / "kit" / "vox.py")
    vox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vox)
    import rosto
    monkeypatch.setattr(rosto, "trilha", lambda *a, **k: trilha())
    return vox


def saida_do_comando(vox, capsys, **kw):
    import argparse
    a = argparse.Namespace(de=kw.get("de", 2.0), ate=kw.get("ate", 5.0), altura=kw.get("altura"), pessoa=kw.get("pessoa", "baixo"))
    vox.c_divisao(a)
    return json.loads(capsys.readouterr().out)


def test_vox_divisao_padrao_pessoa_embaixo(kit, capsys):
    s = saida_do_comando(kit, capsys)
    assert s["pessoa"] == "baixo" and s["altura"] == 0.40
    assert s["centro_do_card"] == {"x": 0.5, "y": 0.2} and s["caixa_do_card"][1] == 0.05
    assert s["edicao_json"] == {"divisoes": [{"t0": 2.0, "t1": 5.0, "altura": 0.4}]}
    assert s["legenda_sob_o_card"] is False and s["rosto_na_tela"][1] >= 0.40         # o rosto esta na faixa de baixo


def test_vox_divisao_em_cima_centro_dentro_da_area_segura(kit, capsys):
    s = saida_do_comando(kit, capsys, pessoa="cima")
    assert s["pessoa"] == "cima" and s["edicao_json"]["divisoes"][0]["pessoa"] == "cima"
    x, y, w, h = s["caixa_do_card"]
    assert y >= 0.60 and y + h <= 0.80 + 1e-9 and s["altura_maxima_do_card"] == h
    assert s["rosto_na_tela"][1] + s["rosto_na_tela"][3] <= 0.60                          # rosto inteiro na faixa de cima


def test_vox_divisao_recusa_entrada_ruim(kit, capsys):
    import argparse
    for kw in ({"de": 5.0, "ate": 2.0}, {"de": 2.0, "ate": 99.0}, {"de": 2.0, "ate": 5.0, "altura": 0.9}):
        with pytest.raises(kit.Erro):
            kit.c_divisao(argparse.Namespace(de=kw.get("de"), ate=kw.get("ate"), altura=kw.get("altura"), pessoa="baixo"))


# ------------------------------------------------------------ montagem real ----
def _fonte_sintetica(destino: Path, larg=540, alt=960):
    import caminhos
    x, y, w, h = int(ROSTO[0] * larg), int(ROSTO[1] * alt), int(ROSTO[2] * larg), int(ROSTO[3] * alt)
    subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x404040:s=%dx%d:r=30:d=%d,drawbox=x=%d:y=%d:w=%d:h=%d:color=white:t=fill" % (larg, alt, int(DUR), x, y, w, h),
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", str(int(DUR)), "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(destino)],
                   check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)


def _quadro(video: Path, t: float):
    np = pytest.importorskip("numpy")
    import caminhos
    p = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    img = np.frombuffer(p.stdout, dtype=np.uint8)
    h = 960
    return img.reshape(h, -1, 3)


def _linhas(img, cor_vermelha=True):
    np = pytest.importorskip("numpy")
    col = img[:, img.shape[1] // 2, :]
    verm = np.where((col[:, 0] > 200) & (col[:, 1] < 60) & (col[:, 2] < 60))[0]
    branco = np.where(col.min(axis=1) > 235)[0]
    f = lambda a: (round(a.min() / len(col), 3), round((a.max() + 1) / len(col), 3)) if len(a) else None  # noqa: E731
    return f(verm), f(branco)


def test_montagem_real_pessoa_embaixo_padrao_e_pessoa_em_cima_so_se_pedida(tmp_path, monkeypatch):
    trab = tmp_path / "trab"
    (trab / "entrada").mkdir(parents=True)
    (trab / "versoes").mkdir()
    (trab / "previas").mkdir()
    _fonte_sintetica(trab / "entrada" / "v.mp4")
    (trab / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/v.mp4", "duracao": DUR, "largura": 540, "altura": 960, "fps": 30, "tem_audio": True}), encoding="utf-8")
    monkeypatch.setattr(montar, "_trilha_rosto", lambda *a, **k: trilha())
    resultados = {}
    for nome, divs in (("sem", []),
                       ("baixo", [{"t0": 2, "t1": 5, "altura": 0.40, "cor": "FF0000"}]),
                       ("cima", [{"t0": 2, "t1": 5, "altura": 0.40, "cor": "FF0000", "pessoa": "cima"}])):
        ed = trab / ("ed_%s.json" % nome)
        ed.write_text(json.dumps({"divisoes": divs, "legenda": None}), encoding="utf-8")
        r = montar.montar(trab, ed, previa=True)
        resultados[nome] = trab / r["arquivo"]
        # a previa tem o nome da proxima versao: renomeia para nao ser sobrescrita
        resultados[nome] = resultados[nome].rename(trab / "previas" / ("saida_%s.mp4" % nome))
    fora, dentro = 0.5, 3.5
    sem_f, baixo_f, cima_f = (_quadro(resultados[n], fora) for n in ("sem", "baixo", "cima"))
    np = pytest.importorskip("numpy")
    # fora da divisao os tres quadros sao iguais (a divisao so existe no trecho pedido)
    assert np.abs(sem_f.astype(int) - baixo_f.astype(int)).mean() < 1.0
    assert np.abs(sem_f.astype(int) - cima_f.astype(int)).mean() < 1.0
    assert _linhas(sem_f)[0] is None                                      # nenhuma faixa vermelha fora
    verm_b, branco_b = _linhas(_quadro(resultados["baixo"], dentro))
    verm_c, branco_c = _linhas(_quadro(resultados["cima"], dentro))
    assert verm_b == (0.0, 0.4) and branco_b[0] >= 0.40                  # padrao: faixa em cima, rosto embaixo
    assert verm_c == (0.6, 1.0) and branco_c[1] <= 0.60                  # em cima: faixa embaixo, rosto inteiro na de cima
    assert branco_c[1] - branco_c[0] == pytest.approx(branco_b[1] - branco_b[0], abs=0.01)   # o rosto nao muda de tamanho


def test_versao_final_guarda_as_divisoes_e_mudar_so_a_divisao_nao_reaproveita_o_video_antigo(tmp_path, monkeypatch):
    trab = tmp_path / "trab"
    (trab / "entrada").mkdir(parents=True)
    (trab / "versoes").mkdir()
    (trab / "previas").mkdir()
    _fonte_sintetica(trab / "entrada" / "v.mp4")
    (trab / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/v.mp4", "duracao": DUR, "largura": 540, "altura": 960, "fps": 30, "tem_audio": True}), encoding="utf-8")
    monkeypatch.setattr(montar, "_trilha_rosto", lambda *a, **k: trilha())
    versoes = []
    for pessoa in (None, "cima"):
        ed = trab / ("ed_%s.json" % (pessoa or "baixo"))
        ed.write_text(json.dumps({"divisoes": [{"t0": 2, "t1": 5, "cor": "FF0000", **({"pessoa": pessoa} if pessoa else {})}]}),
                      encoding="utf-8")
        r = montar.montar(trab, ed)
        versoes.append(json.loads((trab / "versoes" / r["versao"] / "edicao.json").read_text(encoding="utf-8")))
    v1, v2 = versoes
    assert "pessoa" not in v1["divisoes_resolvidas"][0] and v2["divisoes_resolvidas"][0]["pessoa"] == "cima"
    assert v2["divisoes_resolvidas"][0]["oy"] is not None and v2["divisoes_resolvidas"][0]["y_pct_legenda"] is not None
    assert v2["reaproveitou"] is None                       # a divisao mudou: o video sem legenda foi renderizado de novo


def test_o_modelo_le_as_regras_da_pessoa_embaixo_e_contra_os_icones_feios():
    prompt = (RAIZ / "_agente" / "PROMPT-EDITOR.md").read_text(encoding="utf-8")
    assert "SEMPRE na faixa de baixo" in prompt and '"pessoa": "cima"' in prompt and "vox divisao" in prompt
    assert "nunca por iniciativa própria" in prompt
    assert "Usar ícones soltos e simples" in prompt                      # o estilo feio de elemento: nunca
    skill = (RAIZ / "_agente" / ".claude" / "skills" / "video-editor-pro" / "referencias" / "criterios-editoriais.md").read_text(encoding="utf-8")
    assert "nunca ícone solto de contorno" in skill
    ferr = (RAIZ / "backend" / "prompt.py").read_text(encoding="utf-8")
    assert "ÍCONES SOLTOS: NÃO USE" in ferr
    for nome in ("ref1-estudio-roxo", "juridico-premium"):                # os guias de estilo oferecem a tela dividida
        assert "TELA DIVIDIDA" in (RAIZ / "_agente" / "estilos" / (nome + ".md")).read_text(encoding="utf-8")
    assert "vox divisao" in (RAIZ / "_agente" / "kit" / "vox.py").read_text(encoding="utf-8")


# ------------------------------------------------- achados da revisao do kit ----
def test_versao_sem_divisao_continua_com_a_mesma_chave_e_sem_campo_novo():
    q = {"auto": {}, "fundo": {"modo": "nenhum"}, "formato": "9:16", "motion": [], "elementos": []}
    a = montar._chave_imagem(q, None, {}, {}, None, None)
    assert montar._chave_imagem({**q, "divisoes": []}, None, {}, {}, None, None) == a       # [] = ausente: video antigo reaproveitado


def test_cor_da_divisao_so_hexadecimal_de_6_digitos():
    for ruim in ("azul", "0B0B0F:d=1", "12345", "#GGGGGG"):
        with pytest.raises(montar.ErroMontar, match='"cor"'):
            montar._divisoes({"divisoes": [{"t0": 1, "t1": 4, "cor": ruim}]}, DUR, None)
    assert montar._divisoes({"divisoes": [{"t0": 1, "t1": 4, "cor": "#1e3a5f"}]}, DUR, None)[0]["cor"] == "1E3A5F"


def test_tela_dividida_so_no_formato_vertical():
    with pytest.raises(montar.ErroMontar, match="9:16"):
        montar._divisoes({"divisoes": [{"t0": 1, "t1": 4}], "formato": "16:9"}, DUR, None)
    assert montar._divisoes({"divisoes": [{"t0": 1, "t1": 4}], "formato": "9:16"}, DUR, None)


def test_vox_divisao_recusa_menos_de_1_s(kit):
    import argparse
    with pytest.raises(kit.Erro, match="pelo menos 1 s"):
        kit.c_divisao(argparse.Namespace(de=2.0, ate=2.5, altura=None, pessoa="baixo"))


def _webm_com_alfa(destino: Path, larg=540, alt=960):
    import caminhos
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=red@0.0:s=%dx%d:r=30:d=4,format=yuva420p,drawbox=x=100:y=100:w=200:h=100:color=red@1.0:t=fill" % (larg, alt),
                        "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", str(destino)],
                       capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not destino.exists():
        pytest.skip("o ffmpeg desta maquina nao gera WebM com alfa")


def test_motion_real_dentro_da_divisao_monta_e_fora_dela_e_recusado_e_na_versao_a_mao_so_avisa(tmp_path, monkeypatch):
    trab = tmp_path / "trab"
    (trab / "entrada").mkdir(parents=True)
    (trab / "versoes").mkdir()
    (trab / "previas").mkdir()
    (trab / "assets").mkdir()
    _fonte_sintetica(trab / "entrada" / "v.mp4")
    _webm_com_alfa(trab / "assets" / "card.webm")
    (trab / "entrada" / "projeto.json").write_text(json.dumps(
        {"fonte": "entrada/v.mp4", "duracao": DUR, "largura": 540, "altura": 960, "fps": 30, "tem_audio": True}), encoding="utf-8")
    monkeypatch.setattr(montar, "_trilha_rosto", lambda *a, **k: trilha())
    cx, cy = divisao.centro_elemento(0.40, "cima")
    certo = {"tipo": "motion", "arquivo": "assets/card.webm", "t0": 2, "t1": 5, "x": cx, "y": cy, "rotulo": "card"}
    errado = {**certo, "x": 0.5, "y": 0.15}                                   # na faixa de CIMA, onde agora esta a pessoa
    avisos = []
    base = {"divisoes": [{"t0": 2, "t1": 5, "pessoa": "cima"}]}
    ok = trab / "ok.json"
    ok.write_text(json.dumps({**base, "camadas": [certo]}), encoding="utf-8")
    assert montar.montar(trab, ok, previa=True)["duracao"] > 0
    ruim = trab / "ruim.json"
    ruim.write_text(json.dumps({**base, "camadas": [errado]}), encoding="utf-8")
    with pytest.raises(montar.ErroMontar, match="fora da faixa do elemento"):
        montar.montar(trab, ruim, previa=True)
    mao = trab / "mao.json"
    mao.write_text(json.dumps({**base, "camadas": [errado], "origem": "mao"}), encoding="utf-8")
    montar.montar(trab, mao, previa=True, avisar=lambda tipo, texto, **k: avisos.append(texto))
    assert any("atencao" in a and "fora da faixa" in a for a in avisos)        # a versao a mao avisa e segue
