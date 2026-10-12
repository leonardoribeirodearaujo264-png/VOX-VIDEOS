"""Controle total por conversa (Etapa 2): as ferramentas que fazem por
pedido tudo o que a caixa de transformacao faz a mao, a autoconferencia
visual, a noticia conferida e os modelos.

    python -m pytest testes/test_controle_total.py -q

  * listar_camadas devolve ids, caixas, trava e, num instante, o que esta
    visivel, o rosto e os conflitos (icone cobrindo o rosto);
  * ajustar_camada muda @ (cor por nome, posicao por nome), icone (mover
    passa pelo layout: nao tapa o rosto; travado nao se move), legenda
    (posicao vira y_pct/desloc; tamanho), 3D (rot, texto), motion (escala/
    rot/texto -> re-render na fila com props novas);
  * apagar/duplicar/limpar_camadas;
  * conferir_quadro: PNG real do quadro composto (icone no lugar) + relatorio;
  * noticia.conferir aceita o titulo que esta na pagina e recusa o que nao esta;
  * modelos: Noticia Urgente aplica sem mexer em cortes/textos; salvar/achar;
  * todas as ferramentas novas chegam ao agente por MCP e ao chat Rapido.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import camadas  # noqa: E402
import ferramentas  # noqa: E402
import modelos  # noqa: E402
import noticia  # noqa: E402
import caminhos  # noqa: E402

DUR = 20.0
# rosto no centro-alto do quadro 9:16: x 0.3-0.7, y 0.15-0.45
ROSTO = {"amostras_por_s": 5, "caixas": [[0.3, 0.15, 0.4, 0.30]] * int(DUR * 5), "cobertura": 1.0}
PRESET = {"id": "01-reels-impacto", "tamanho": 82, "y_pct": 73.0, "margem_lateral_pct": 6.3,
          "max_palavras": 4, "cor": "FFFFFF", "cor_destaque": "FF2B2B", "contorno_px": 6, "fonte": "Montserrat ExtraBold"}


def projeto_base() -> dict:
    return {"id": "t", "formato": "9:16",
            "video": {"arquivo": "t.mp4", "duracao": DUR, "fps": 30, "largura": 1080, "altura": 1920},
            "legenda": {"estilo": "01-reels-impacto", "ajustes": {}, "ativa": True},
            "auto": {}, "cortes": [[0, 2.0]], "cenas": [], "fundo": {"modo": "nenhum"},
            "marca": {"ativa": True, "arroba": "@adv", "pos": "sup-esq", "tamanho": 34, "opacidade": 0.78,
                      "estilo": "pilula", "cor": "FFFFFF", "cor_fundo": "000000", "fonte": "Montserrat ExtraBold"},
            "elementos": [{"id": "ia1", "icone": "gavel", "t0": 3.0, "t1": 6.0, "x": 0.5, "y": 0.30,
                           "cor": "FFE600", "tamanho": 180}],
            "elementos3d": [{"id": "e3d1", "elemento": "calendario-azul", "texto": "15", "t0": 8.0, "t1": 12.0,
                             "x": 0.5, "y": 0.1, "escala": 0.42}],
            "motion": [{"id": "mo1", "tipo": "titulo", "t0": 1.0, "t1": 4.0, "estado": "ok", "arquivo": "m.webm",
                        "props": {"largura": 1080, "altura": 1920, "segundos": 3, "fps": 30, "x": 0.5, "y": 0.3,
                                  "escala": 1, "rot": 0, "texto": "OI", "cor": "FFFFFF", "corDestaque": "FFD400"},
                        "x": 0.5, "y": 0.3}]}


class Ctx:
    def __init__(self, pasta: Path, p=None, rosto=ROSTO, quadro=None):
        self.p = p or projeto_base(); self.pasta = pasta; self.rosto = rosto; self.quadro = quadro
        (pasta / "midia").mkdir(exist_ok=True)

    def aplicar(self, patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(self.p.get(k), dict):
                self.p[k].update(v)
            else:
                self.p[k] = v
        return self.p

    def d(self):
        c = {"projeto": lambda: self.p, "palavras": lambda: [], "aplicar": self.aplicar, "pasta": self.pasta,
             "rosto": lambda: self.rosto, "preset_legenda": lambda: {**PRESET, **(self.p["legenda"].get("ajustes") or {})},
             "rodada": "r1"}
        if self.quadro:
            c["quadro"] = self.quadro
        return c


def rodar(ctx, nome, args):
    return ferramentas.executar(nome, args, ctx.d())


# ============================================================ listar =======
def test_listar_camadas_mostra_tudo_e_os_conflitos_num_instante(tmp_path):
    ctx = Ctx(tmp_path)
    texto, patch = rodar(ctx, "listar_camadas", {"t": 4.5})
    d = json.loads(texto)
    ids = {c["id"] for c in d["camadas"]}
    assert {"marca", "legenda", "ia1", "e3d1", "mo1"} <= ids
    assert "ia1" in d["na_tela"] and "mo1" not in d["na_tela"] and "e3d1" not in d["na_tela"]
    assert d["rosto"] == [0.3, 0.15, 0.4, 0.30]
    # o icone em (0.5, 0.30) esta em cima do rosto
    assert any(c["tipo"] == "cobre_rosto" and c["id"] == "ia1" for c in d["conflitos"])
    assert patch == {}
    # sem instante: so o inventario
    d2 = json.loads(rodar(ctx, "listar_camadas", {})[0])
    assert "na_tela" not in d2 and len(d2["camadas"]) == 5


def test_trilha_rosto_resume_o_trecho(tmp_path):
    d = json.loads(rodar(Ctx(tmp_path), "trilha_rosto", {"t0": 2.0, "t1": 5.0})[0])
    assert d["tem_trilha"] and d["uniao"] == [0.3, 0.15, 0.4, 0.3]
    assert d["espaco_livre_acima_da_cabeca"] == pytest.approx(0.05, abs=1e-6)
    assert d["espaco_livre_nos_lados"]["esquerda"] == pytest.approx(0.26, abs=1e-6)
    d2 = json.loads(rodar(Ctx(tmp_path, rosto=None), "trilha_rosto", {})[0])
    assert d2["tem_trilha"] is False and "nao calculada" in d2["nota"]


# ============================================================ ajustar ======
def test_ajustar_marca_cor_por_nome_e_posicao_por_nome(tmp_path):
    ctx = Ctx(tmp_path)
    texto, patch = rodar(ctx, "ajustar_camada", {"id": "marca", "cor": "dourado", "posicao": "embaixo_centro"})
    m = ctx.p["marca"]
    assert m["cor"] == "FFD700" and m["x"] == pytest.approx(0.5, abs=0.02)
    # embaixo: acima da area segura de baixo (0.80) e sem cruzar a legenda (pe em 0.73)
    assert 0.55 <= m["y"] <= 0.80
    assert m["travado"] is True and "dourado" not in texto and "FFD700" in texto
    assert "marca" in patch


def test_ajustar_icone_mover_passa_pelo_layout_e_travado_nao_se_move(tmp_path):
    ctx = Ctx(tmp_path)
    # pedir o centro do rosto: o layout move para fora e avisa
    texto, _ = rodar(ctx, "ajustar_camada", {"id": "ia1", "x": 0.5, "y": 0.3})
    el = ctx.p["elementos"][0]
    assert not camadas.arranjo.cruza(camadas.caixa_de(ctx.p, ctx.d(), "elemento", el), ROSTO["caixas"][0])
    assert el["travado"] is True and "movi" in texto
    # travado: nao move de novo sem destravar
    with pytest.raises(ferramentas.ErroFerramenta, match="TRAVADA"):
        rodar(ctx, "ajustar_camada", {"id": "ia1", "posicao": "ao_lado_do_rosto"})
    texto, _ = rodar(ctx, "ajustar_camada", {"id": "ia1", "posicao": "acima_da_cabeca", "travado": False})
    el = ctx.p["elementos"][0]
    assert el["y"] < 0.15 and el["travado"] is False
    # forcar: vai para o rosto mesmo
    rodar(ctx, "ajustar_camada", {"id": "ia1", "x": 0.5, "y": 0.3, "forcar_posicao": True})
    assert ctx.p["elementos"][0]["y"] == pytest.approx(0.3, abs=0.01)


def test_ajustar_icone_cor_tamanho_rotacao_animacao_tempos(tmp_path):
    ctx = Ctx(tmp_path)
    texto, _ = rodar(ctx, "ajustar_camada", {
        "id": "ia1", "cor": "vermelho", "tamanho": 240, "rot": 20,
        "entrada": {"tipo": "deslizar_cima", "dur": 0.5, "ease": "rebote"}, "saida": "encolher",
        "t0": 5.0, "t1": 8.0})
    el = ctx.p["elementos"][0]
    assert el["cor"] == "FF2B2B" and el["tamanho"] == 240 and el["rot"] == 20
    assert el["entrada"] == {"tipo": "deslizar_cima", "dur": 0.5, "ease": "rebote"}
    assert el["saida"]["tipo"] == "encolher" and (el["t0"], el["t1"]) == (5.0, 8.0)
    assert "travado" not in el       # nao moveu: nao trava
    with pytest.raises(ferramentas.ErroFerramenta, match="cor"):
        rodar(ctx, "ajustar_camada", {"id": "ia1", "cor": "azulzinho"})
    with pytest.raises(ferramentas.ErroFerramenta, match="animacao"):
        rodar(ctx, "ajustar_camada", {"id": "ia1", "entrada": {"tipo": "explodir"}})
    with pytest.raises(ferramentas.ErroFerramenta, match="nao ha camada"):
        rodar(ctx, "ajustar_camada", {"id": "zz", "cor": "preto"})


def test_ajustar_legenda_posicao_tamanho_e_cor(tmp_path):
    ctx = Ctx(tmp_path)
    rodar(ctx, "ajustar_camada", {"id": "legenda", "posicao": "em_cima_centro", "tamanho": 70, "cor_destaque": "dourado"})
    aj = ctx.p["legenda"]["ajustes"]
    assert aj["tamanho"] == 70 and aj["cor_destaque"] == "FFD700"
    assert aj["y_pct"] < 30 and aj["desloc_x_pct"] == 0
    with pytest.raises(ferramentas.ErroFerramenta, match="nao gira"):
        rodar(ctx, "ajustar_camada", {"id": "legenda", "rot": 10})


def test_ajustar_3d_rotacao_e_texto(tmp_path):
    ctx = Ctx(tmp_path)
    rodar(ctx, "ajustar_camada", {"id": "e3d1", "rot": -15, "texto": "17/03", "largura": 0.5})
    e = ctx.p["elementos3d"][0]
    assert e["rot"] == -15 and e["texto"] == "17/03" and e["escala"] == 0.5


def test_ajustar_motion_escala_e_texto_reenfileira(tmp_path, monkeypatch):
    import remotion
    ctx = Ctx(tmp_path)
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    fila = []
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda pid, mid, tipo, props, destino, lic: fila.append((mid, props, destino)) or {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    texto, patch = rodar(ctx, "ajustar_camada", {"id": "mo1", "largura": 1.35, "rot": 10, "texto": "SAIDINHA"})
    m = ctx.p["motion"][0]
    assert m["estado"] == "fila" and m["arquivo"] == "m.webm"           # o antigo vale ate o novo chegar
    assert m["props_pendentes"]["escala"] == pytest.approx(1.5) and m["props_pendentes"]["rot"] == 10
    assert m["props_pendentes"]["texto"] == "SAIDINHA" and m["props"]["texto"] == "OI"
    assert fila and fila[0][0] == "mo1" and fila[0][1]["rot"] == 10
    assert "renderizado de novo" in texto and "motion" in patch
    # so mover: offset, sem re-render
    fila.clear()
    rodar(ctx, "ajustar_camada", {"id": "mo1", "posicao": "em_cima_centro", "travado": False})
    assert not fila and ctx.p["motion"][0]["y"] < 0.25


# ======================================================= apagar/duplicar ===
def test_apagar_duplicar_e_limpar(tmp_path):
    ctx = Ctx(tmp_path)
    texto, _ = rodar(ctx, "duplicar_camada", {"id": "ia1", "t0": 10.0, "t1": 12.0})
    assert len(ctx.p["elementos"]) == 2 and ctx.p["elementos"][1]["id"] == "ia2" and "ia2" in texto
    assert (ctx.p["elementos"][1]["t0"], ctx.p["elementos"][1]["t1"]) == (10.0, 12.0)
    rodar(ctx, "apagar_camada", {"id": "ia2"})
    assert [e["id"] for e in ctx.p["elementos"]] == ["ia1"]
    rodar(ctx, "apagar_camada", {"id": "marca"})
    assert ctx.p["marca"]["ativa"] is False
    texto, patch = rodar(ctx, "limpar_camadas", {"manter": ["legenda", "marca"]})
    assert ctx.p["elementos"] == [] and ctx.p["elementos3d"] == [] and ctx.p["motion"] == []
    assert ctx.p["legenda"]["ativa"] is True and "tirei" in texto
    with pytest.raises(ferramentas.ErroFerramenta):
        rodar(ctx, "duplicar_camada", {"id": "legenda"})


# ========================================================== quadro =========
def test_conferir_quadro_devolve_png_e_relatorio(tmp_path):
    png = tmp_path / "q.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    chamadas = []
    ctx = Ctx(tmp_path, quadro=lambda t: chamadas.append(t) or png)
    # icone em cima do rosto (projeto_base): o quadro e REPROVADO, com a imagem
    with pytest.raises(ferramentas.ErroFerramenta, match="REPROVADO.*gavel.*rosto") as ex:
        rodar(ctx, "conferir_quadro", {"t": 4.5})
    assert str(png) in str(ex.value) and chamadas == [4.5]
    # sem nada sobre o rosto, o relatorio sai aprovado
    ctx.p["elementos"][0]["y"] = 0.055            # acima da uniao do rosto (com a margem de 4%)
    texto, patch = rodar(ctx, "conferir_quadro", {"t": 4.5})
    d = json.loads(texto)
    assert d["png"] == str(png) and d["rosto"] and not any(c["tipo"] == "cobre_rosto" for c in d["conflitos"])
    assert ctx.d().get("anexo_imagem") is None        # o anexo fica no ctx que rodou
    sem = Ctx(tmp_path)
    with pytest.raises(ferramentas.ErroFerramenta, match="nao esta disponivel"):
        rodar(sem, "conferir_quadro", {"t": 1.0})


def test_quadro_composto_real_tem_o_icone_no_lugar(tmp_path, monkeypatch):
    """Um video sintetico azul de 6 s, um icone amarelo em (0.5, 0.2) de 1 a
    5 s: o quadro em 3 s tem amarelo la em cima e o de 0,3 s nao."""
    import app as backend
    import locais
    monkeypatch.setattr(locais, "CACHE_ELEMENTOS", tmp_path / "cache_el")
    projetos = tmp_path / "Projetos"; projetos.mkdir()
    monkeypatch.setattr(backend, "PROJETOS", projetos)
    monkeypatch.setattr(backend, "derivados", lambda d: tmp_path / "deriv")
    d = projetos / "p1"; (d / "source").mkdir(parents=True); (d / "captions").mkdir(); (d / "midia").mkdir()
    src = d / "source" / "v.mp4"
    r = subprocess.run([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x224466:s=540x960:r=25:d=6",
                        "-pix_fmt", "yuv420p", str(src)], capture_output=True, text=True, creationflags=caminhos.SEM_JANELA)
    assert r.returncode == 0, r.stderr
    p = {"id": "p1", "formato": "9:16", "video": {"arquivo": "v.mp4", "duracao": 6.0, "fps": 25, "largura": 540, "altura": 960, "tem_audio": False},
         "legenda": {"estilo": None, "ajustes": {}, "ativa": True}, "cortes": [], "cenas": [], "fundo": {"modo": "nenhum"},
         "marca": {"ativa": True, "arroba": "@vox", "pos": "sup-esq", "tamanho": 34, "opacidade": 0.9, "estilo": "pilula",
                   "x": 0.5, "y": 0.8},
         "elementos": [{"id": "ia1", "icone": "gavel", "t0": 1.0, "t1": 5.0, "x": 0.5, "y": 0.2, "cor": "FFE600", "tamanho": 220,
                        "entrada": "nenhuma", "saida": {"tipo": "nenhuma"}}],
         "render": {"qualidade": "alta"}}
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    from PIL import Image

    def amarelo(png, y0, y1):
        im = Image.open(png).convert("RGB"); w, h = im.size
        return sum(1 for x in range(int(w * 0.3), int(w * 0.7), 3) for y in range(int(h * y0), int(h * y1), 3)
                   if (lambda c: c[0] > 150 and c[1] > 120 and c[2] < 120)(im.getpixel((x, y))))
    q3 = backend.quadro_composto("p1", 3.0)
    assert q3.exists() and q3.parent == d / "_agente" / "quadros"
    assert amarelo(q3, 0.1, 0.3) > 40
    q0 = backend.quadro_composto("p1", 0.3)
    assert amarelo(q0, 0.1, 0.3) == 0
    # o @ (pilula escura com texto branco) esta em y 0.8
    im = Image.open(q3).convert("RGB"); w, h = im.size
    escuros = sum(1 for x in range(int(w * 0.35), int(w * 0.65), 2) for y in range(int(h * 0.77), int(h * 0.83), 2)
                  if sum(im.getpixel((x, y))) < 120)
    assert escuros > 20


# ========================================================= noticia =========
def test_noticia_conferir_aceita_titulo_da_pagina_e_recusa_inventado():
    pagina = "<html><head><title>G1 - Saidinha</title></head><body><script>x()</script>" \
             "<h1>STF mantém regra da saidinha temporária de presos em outubro</h1></body></html>"
    r = noticia.conferir("https://g1.globo.com/x", "STF mantem regra da saidinha temporaria de presos",
                         baixar=lambda u: (200, pagina))
    assert r["ok"] and r["dominio"] == "g1.globo.com" and r["fracao"] >= 0.8 and "Saidinha" in r["titulo_da_pagina"]
    with pytest.raises(noticia.NoticiaNaoConfere, match="nao contem"):
        noticia.conferir("https://g1.globo.com/x", "Prefeito inaugura ponte nova", baixar=lambda u: (200, pagina))
    with pytest.raises(noticia.NoticiaNaoConfere, match="respondeu 404"):
        noticia.conferir("https://g1.globo.com/x", "qualquer coisa aqui", baixar=lambda u: (404, ""))
    with pytest.raises(noticia.NoticiaNaoConfere, match="http"):
        noticia.conferir("ftp://x/y", "qualquer coisa aqui", baixar=noticia.baixar_pagina)
    assert noticia.validar_data("2026-10-07") == "07/10/2026" and noticia.validar_data("") == ""
    with pytest.raises(noticia.NoticiaNaoConfere):
        noticia.validar_data("ontem")


def test_cartao_mostra_veiculo_data_e_registra_no_manifesto(tmp_path):
    from PIL import Image
    nome = noticia.desenhar_cartao(tmp_path, "STF mantem regra da saidinha", "G1", "07/10/2026",
                                   "https://g1.globo.com/politica/x", {"cor_destaque": "FF2B2B"})
    im = Image.open(tmp_path / "midia" / nome)
    assert im.size == (1000, 360)
    # a faixa lateral tem a cor do tema (vermelho), nao o amarelo padrao
    assert im.getpixel((5, 180))[:3] == (255, 43, 43)
    man = json.loads((tmp_path / "midia" / "assets.json").read_text(encoding="utf-8"))
    assert man[-1]["veiculo"] == "G1" and man[-1]["data"] == "07/10/2026" and man[-1]["url"].startswith("https://g1")


# ========================================================== modelos ========
def test_modelo_noticia_urgente_aplica_sem_mexer_em_cortes_e_textos(tmp_path, monkeypatch):
    import locais
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    ctx = Ctx(tmp_path)
    ctx.p["elementos"].append({"id": "im1", "tipo": "imagem", "arquivo": "manchete_x.png", "t0": 7, "t1": 9,
                               "x": 0.5, "y": 0.2, "escala": 0.9})
    lista = json.loads(rodar(ctx, "listar_modelos", {})[0])
    assert any(m["id"] == "noticia-urgente" and m["origem"] == "vox" for m in lista)
    texto, patch = rodar(ctx, "aplicar_modelo", {"nome": "Notícia Urgente"})
    p = ctx.p
    assert p["legenda"]["estilo"] == "01-reels-impacto" and p["legenda"]["ajustes"]["cor_destaque"] == "FF2B2B"
    assert p["marca"]["estilo"] == "barra" and p["marca"]["arroba"] == "@adv"      # o @ da pessoa fica
    assert p["tema"]["cor_destaque"] == "FF2B2B" and p["auto"]["zoom_dinamico"] is True
    assert p["cortes"] == [[0, 2.0]] and p["elementos3d"][0]["texto"] == "15"
    assert p["elementos"][0]["cor"] == "FFE600"                 # Etapa 4: o modelo nao mexe em icone simples
    assert p["elementos"][1]["arquivo"] == "manchete_x.png"     # imagem intacta
    assert p["modelo"] == "noticia-urgente" and "Cortes, falas e textos ficaram" in texto
    # icone novo nasce na cor do tema e com a animacao padrao do modelo
    rodar(ctx, "adicionar_elemento", {"icone": "scale", "t0": 14, "t1": 16})
    novo = ctx.p["elementos"][-1]
    assert novo["cor"] == "FF2B2B" and novo["entrada"]["tipo"] == "crescer"
    # salvar como meu modelo e reaplicar
    texto, _ = rodar(ctx, "salvar_modelo", {"nome": "Escritório", "descricao": "meu padrao"})
    assert "escritorio" in texto
    f = tmp_path / "Config" / "modelos" / "escritorio.json"
    assert f.exists() and json.loads(f.read_text(encoding="utf-8"))["marca"]["estilo"] == "barra"
    md = modelos.achar("escritorio")
    assert md["origem"] == "meu" and md["nome"] == "Escritório"
    with pytest.raises(ferramentas.ErroFerramenta, match="nao ha modelo"):
        rodar(ctx, "aplicar_modelo", {"nome": "inexistente"})
    # apagar: so os da pessoa
    with pytest.raises(ferramentas.ErroFerramenta, match="do VOX"):
        rodar(ctx, "apagar_modelo", {"nome": "Notícia Urgente"})
    texto, _ = rodar(ctx, "apagar_modelo", {"nome": "Escritório"})
    assert "apagado" in texto and not f.exists()


# ============================================================= expostas =====
def test_ferramentas_novas_estao_no_catalogo(tmp_path):
    nomes = {f["nome"] for f in ferramentas.catalogo()}
    novas = {"listar_camadas", "trilha_rosto", "ajustar_camada", "apagar_camada", "duplicar_camada",
             "limpar_camadas", "conferir_quadro", "listar_modelos", "aplicar_modelo", "salvar_modelo",
             "apagar_modelo"}
    assert novas <= nomes
    assert {"ajustar_camada", "apagar_camada", "limpar_camadas", "aplicar_modelo"} <= ferramentas.MUTAM


# ============================================================ etapa 3 ======
def test_modelo_com_abertura_regras_e_padroes_do_motion(tmp_path, monkeypatch):
    import locais
    import remotion
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    fila = []
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda pid, mid, tipo, props, destino, lic: fila.append((tipo, props)) or {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    ctx = Ctx(tmp_path)
    rodar(ctx, "aplicar_modelo", {"nome": "Notícia Urgente"})
    p = ctx.p
    # Etapa 4: a abertura e um motion premium (titulo URGENTE em caixa), travado
    ab = [m for m in p["motion"] if m.get("origem") == "abertura"]
    assert len(ab) == 1 and ab[0]["t0"] == 0.0 and ab[0]["t1"] == 2.5 and ab[0]["travado"] is True
    assert ab[0]["tipo"] == "titulo" and ab[0]["props"]["texto"] == "*URGENTE*"
    # palavra gigante: atras da pessoa quando ha lugar; aqui o mo1 do projeto de
    # teste ocupa o trecho, entao ela vai para a faixa de cima (tela dividida)
    assert ab[0].get("profundidade") == "atras" or ab[0].get("divisao")
    assert ab[0]["props"]["escala"] >= 2.0
    assert fila[0][0] == "titulo" and fila[0][1]["corDestaque"] == "FF2B2B"
    assert not [e for e in p["elementos"] if e.get("origem") == "abertura"]      # nada de PNG chapado
    assert "URGENTE" in p["regras_modelo"] and p["cadencia"]["max_simultaneos"] == 2
    assert p["motion_padrao"]["titulo"]["fonte"] == "Anton"
    # aplicar de novo nao duplica a abertura
    rodar(ctx, "aplicar_modelo", {"nome": "noticia-urgente"})
    assert len([m for m in ctx.p["motion"] if m.get("origem") == "abertura"]) == 1
    # ler_timeline leva o modelo e as regras para o agente
    tl = json.loads(rodar(ctx, "ler_timeline", {})[0])
    assert tl["modelo"] == "noticia-urgente" and "URGENTE" in tl["regras_modelo"]
    # motion novo nasce com as cores do tema e a fonte/estilo/entrada do modelo
    n0 = len(fila)
    rodar(ctx, "adicionar_motion", {"tipo": "titulo", "texto": "SAIDINHA", "t0": 10, "t1": 13})
    assert fila[n0][1]["corDestaque"] == "FF2B2B" and fila[n0][1]["fonte"] == "Anton"
    assert fila[n0][1]["estilo"] == "destaque" and fila[n0][1]["maiusculas"] is True and fila[n0][1]["entrada"] == "pop"
    rodar(ctx, "adicionar_motion", {"tipo": "checklist", "t0": 14, "t1": 18, "titulo": "O que fiz",
                                    "itens": [{"texto": "zoom", "t": 0.3}, {"texto": "legenda", "t": 1.2}]})
    assert fila[n0 + 1][1]["itens"] == [{"texto": "zoom", "t": 0.3}, {"texto": "legenda", "t": 1.2}]
    # card da noticia sai na variante do modelo (urgente) com titulo >= 48 px
    rodar(ctx, "adicionar_motion", {"tipo": "card_noticia", "titulo": "Saidinha: STF decide", "veiculo": "G1",
                                    "data": "2026-10-10", "t0": 5, "t1": 9})
    assert fila[n0 + 2][0] == "card_noticia" and fila[n0 + 2][1]["variante"] == "urgente"
    # minimalista: sem elementos (cadencia 0) e sem abertura; o modelo anterior sai
    rodar(ctx, "aplicar_modelo", {"nome": "minimalista"})
    assert not [m for m in ctx.p["motion"] if m.get("origem") == "abertura"]
    assert ctx.p["cadencia"]["max_simultaneos"] == 0


def test_todos_os_modelos_do_vox_carregam_e_apontam_para_estilos_existentes():
    import caminhos
    lista = modelos.listar()
    ids = {m["id"] for m in lista}
    assert {"juridico-premium", "noticia-urgente", "reels-dinamico", "minimalista", "explicativo",
            "ref1-estudio-roxo", "ref2-cartao-bege", "ref3-serif-editorial", "ref4-painel-terracota"} <= ids
    for m in lista:
        assert (caminhos.PRESETS_LEGENDA / (m["legenda"] + ".json")).exists(), m["id"]
        assert m["tema"].get("cor_destaque") and m["regras"]


def test_acima_da_cabeca_sem_espaco_icone_vai_para_o_lado_e_motion_para_a_tela_dividida(tmp_path):
    ctx = Ctx(tmp_path)
    # rosto alto demais para caber algo em cima: icone (pequeno) vai para o lado
    ctx.rosto = {"amostras_por_s": 5, "caixas": [[0.3, 0.05, 0.4, 0.30]] * 100, "cobertura": 1.0}
    texto, _ = rodar(ctx, "ajustar_camada", {"id": "ia1", "posicao": "acima_da_cabeca"})
    el = ctx.p["elementos"][0]
    assert "lado" in texto
    assert el["x"] < 0.3 - 0.04 or el["x"] > 0.7 + 0.04
    assert 0.10 <= el["y"] <= 0.45
    # o motion (largo) pedido acima da cabeca vira tela dividida, com a divisao ligada a ele
    texto, patch = rodar(ctx, "ajustar_camada", {"id": "mo1", "posicao": "acima_da_cabeca"})
    mo = ctx.p["motion"][0]
    assert "TELA DIVIDIDA" in texto and mo["divisao"] == "dv1" and "divisoes" in patch
    assert mo["y"] < 0.3


def test_rotas_de_modelos(tmp_path, monkeypatch):
    import app as backend
    import locais
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    projetos = tmp_path / "Projetos"; projetos.mkdir()
    monkeypatch.setattr(backend, "PROJETOS", projetos)
    d = projetos / "p1"; (d / "midia").mkdir(parents=True); (d / "captions").mkdir(); (d / "source").mkdir()
    p = projeto_base(); p["id"] = "p1"
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    from starlette.testclient import TestClient
    c = TestClient(backend.app, raise_server_exceptions=False)
    r = c.get("/api/modelos")
    assert r.status_code == 200 and any(m["id"] == "noticia-urgente" for m in r.json()["modelos"])
    r = c.post("/api/projetos/p1/modelos/aplicar", json={"nome": "Reels Dinâmico"})
    assert r.status_code == 200 and r.json()["projeto"]["modelo"] == "reels-dinamico"
    assert r.json()["projeto"]["legenda"]["estilo"] == "04-pop"
    r = c.post("/api/modelos", json={"pid": "p1", "nome": "Meu teste"})
    assert r.status_code == 200 and r.json()["id"] == "meu-teste"
    assert any(m["id"] == "meu-teste" and m["origem"] == "meu" for m in c.get("/api/modelos").json()["modelos"])
    assert c.delete("/api/modelos/noticia-urgente").status_code == 400
    assert c.delete("/api/modelos/meu-teste").status_code == 200
    assert not any(m["id"] == "meu-teste" for m in c.get("/api/modelos").json()["modelos"])
    assert c.post("/api/projetos/p1/modelos/aplicar", json={"nome": "nao-existe"}).status_code == 400


def test_modelo_tira_o_arroba_da_area_da_legenda(tmp_path, monkeypatch):
    import locais
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    ctx = Ctx(tmp_path)
    # @ colado na legenda (y 0.72, a legenda do Cartao Bege fica em y_pct 80 -> topo ~0.73)
    ctx.p["marca"].update({"x": 0.5, "y": 0.76})
    texto, _ = rodar(ctx, "aplicar_modelo", {"nome": "Cartão Bege"})
    m = ctx.p["marca"]
    assert "fora da legenda" in texto
    assert m["y"] < 0.70 or m["y"] > 0.84         # acima ou abaixo da caixa, nunca dentro
    # ja fora: nao mexe
    ctx.p["marca"].update({"x": 0.2, "y": 0.12})
    texto, _ = rodar(ctx, "aplicar_modelo", {"nome": "Cartão Bege"})
    assert "fora da legenda" not in texto and ctx.p["marca"]["y"] == 0.12


# ===================================================== etapa 4: profundidade
def test_profundidade_atras_so_para_a_palavra_gigante(tmp_path, monkeypatch):
    """Decisao da cliente (2026-10-11): atras da pessoa so um titulo de UMA
    palavra, maior que a cabeca. Icone, cartao, checklist e @ sao recusados
    com motivo e seguem na frente."""
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    fila = []
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda pid, mid, tipo, props, destino, lic: fila.append((tipo, props)) or {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    ctx = Ctx(tmp_path)
    # icone nao tem mais `profundidade` na ferramenta de insercao; ajustar recusa
    with pytest.raises(ferramentas.ErroFerramenta, match="UMA palavra gigante"):
        rodar(ctx, "ajustar_camada", {"id": "ia1", "profundidade": "atras"})
    with pytest.raises(ferramentas.ErroFerramenta, match="nao existe"):
        rodar(ctx, "ajustar_camada", {"id": "ia1", "profundidade": "fundo"})
    with pytest.raises(ferramentas.ErroFerramenta, match="UMA palavra gigante"):
        rodar(ctx, "ajustar_camada", {"id": "marca", "profundidade": "atras"})
    # titulo de duas palavras pedindo atras: recusado com motivo, entra na frente
    texto, _ = rodar(ctx, "adicionar_motion", {"tipo": "titulo", "texto": "DUAS PALAVRAS", "t0": 14, "t1": 17,
                                               "profundidade": "atras"})
    mo = ctx.p["motion"][-1]
    assert mo.get("profundidade", "frente") == "frente" and "recusada" in texto and "UMA palavra" in texto
    # palavra gigante: aceita, com escala de palavra gigante (rosto medio: a palavra sobra dos lados)
    texto, _ = rodar(ctx, "adicionar_motion", {"tipo": "titulo", "texto": "*URGENTE*", "t0": 17.5, "t1": 19.5,
                                               "profundidade": "atras"})
    mo = ctx.p["motion"][-1]
    assert mo["profundidade"] == "atras" and mo["props"]["escala"] >= ferramentas.ESCALA_PALAVRA_GIGANTE
    # enquadramento fechado (a cabeca cobriria a palavra inteira): recusa e vai para a tela dividida
    ctx2 = Ctx(tmp_path, rosto={"amostras_por_s": 5, "caixas": [[0.04, 0.05, 0.92, 0.6]] * int(DUR * 5), "cobertura": 1.0})
    texto, _ = rodar(ctx2, "adicionar_motion", {"tipo": "titulo", "texto": "*URGENTE*", "t0": 1, "t1": 3,
                                                "profundidade": "atras"})
    mo = ctx2.p["motion"][-1]
    assert mo.get("profundidade", "frente") == "frente" and "TELA DIVIDIDA" in texto
    # a ficha mostra a profundidade
    texto, _ = rodar(ctx, "listar_camadas", {"t": 18.0})
    assert '"profundidade": "atras"' in texto


def test_remotion_obrigatorio_bloqueia_automatico_e_modelos(tmp_path, monkeypatch):
    """Sem Remotion instalado, edicao automatica, tres versoes e modelos
    recusam com o motivo (decisao da cliente); o resto segue funcionando."""
    import remotion
    monkeypatch.setattr(remotion, "bloqueio", lambda: "O Remotion ainda nao foi instalado. Instale na tela de abertura.", raising=False)
    ctx = Ctx(tmp_path)
    for nome, args in (("editar_automaticamente", {}), ("aplicar_modelo", {"nome": "Reels Dinâmico"}),
                       ("gerar_tres_versoes", {})):
        with pytest.raises(ferramentas.ErroFerramenta, match="Remotion"):
            rodar(ctx, nome, args)
    # o resto funciona: um icone entra normalmente
    rodar(ctx, "adicionar_elemento", {"icone": "gavel", "t0": 14.0, "t1": 17.0})
    assert len(ctx.p["elementos"]) == 2
    # com o Remotion liberado, o modelo aplica
    monkeypatch.setattr(remotion, "bloqueio", lambda: None, raising=False)
    rodar(ctx, "aplicar_modelo", {"nome": "Reels Dinâmico"})
    assert ctx.p["modelo"] == "reels-dinamico"


def test_rotas_recusam_sem_remotion_com_409(tmp_path, monkeypatch):
    import app as backend
    import locais
    import remotion
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    projetos = tmp_path / "Projetos"; projetos.mkdir()
    monkeypatch.setattr(backend, "PROJETOS", projetos)
    d = projetos / "p1"; (d / "midia").mkdir(parents=True); (d / "captions").mkdir(); (d / "source").mkdir()
    p = projeto_base(); p["id"] = "p1"
    (d / "project.json").write_text(json.dumps(p), encoding="utf-8")
    monkeypatch.setattr(remotion, "bloqueio", lambda: "O Remotion ainda nao foi instalado.", raising=False)
    from starlette.testclient import TestClient
    c = TestClient(backend.app, raise_server_exceptions=False)
    r = c.post("/api/projetos/p1/modelos/aplicar", json={"nome": "Reels Dinâmico"})
    assert r.status_code == 409 and "Remotion" in r.json()["detail"]
    r = c.post("/api/projetos/p1/auto", json={})
    assert r.status_code == 409, r.text
    r = c.post("/api/projetos/p1/previas", json={})
    assert r.status_code == 409, r.text
    assert c.get("/api/modelos").status_code == 200       # listar continua livre


def test_os_nove_modelos_tem_identidades_distintas_e_so_biblioteca_premium():
    """Etapa 4: cada modelo com cara propria (estilo de titulo, variante do
    cartao, forma do destaque, transicao) e regras que nao mandam inserir
    icones chapados; motion_padrao so usa tipos e campos que o catalogo aceita."""
    import motion_lib
    lista = modelos.listar()
    vox = [m for m in lista if m["origem"] == "vox"]
    assert len(vox) == 9
    assinaturas = set()
    for m in vox:
        mp = m["motion_padrao"]
        assert set(mp) <= set(motion_lib.TIPOS), (m["id"], set(mp) - set(motion_lib.TIPOS))
        assert "titulo" in mp and "transicao" in mp, m["id"]
        assert "adicionar_elemento" not in m["regras"] and "Nunca ícones simples" in m["regras"] or m["id"] == "minimalista"
        # o motion_padrao e aceito pelo catalogo: um titulo e uma transicao de exemplo validam
        p = {"formato": "9:16", "video": {"fps": 30}, "tema": m["tema"], "motion_padrao": mp}
        t = motion_lib.validar("titulo", {"t0": 0, "t1": 3, "texto": "*Teste* premium"}, p)
        tr = motion_lib.validar("transicao", {"t0": 0, "t1": 0.5}, p)
        for tipo in mp:
            if tipo in ("titulo", "transicao"):
                continue
            exemplo = {"card_noticia": {"titulo": "Manchete de teste"}, "destaque": {}, "juridico": {},
                       "contador": {"ate": 10}, "checklist": {"itens": [{"texto": "a"}]},
                       "lower_third": {"nome": "Nome"}}[tipo]
            motion_lib.validar(tipo, {"t0": 0, "t1": 3, **exemplo}, p)
        assinaturas.add((t["fonte"], t["estilo"], t.get("marcador"), tr["tipo"], (mp.get("card_noticia") or {}).get("variante"),
                         (mp.get("destaque") or {}).get("forma")))
        assert not m.get("recolorir")
    assert len(assinaturas) == 9, assinaturas          # nenhum par igual


def test_sem_espaco_na_frente_vira_tela_dividida(tmp_path, monkeypatch):
    """Enquadramento fechado (rosto ocupa quase tudo): titulo e cartao nao
    encolhem para a testa nem vao para tras -- a composicao vira TELA
    DIVIDIDA (motor/divisao.py): a pessoa na faixa de baixo, o elemento na de
    cima, a divisao gravada no projeto e ligada a camada."""
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    fila = []
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda pid, mid, tipo, props, destino, lic: fila.append((tipo, props)) or {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    rosto_grande = {"amostras_por_s": 5, "caixas": [[0.08, 0.08, 0.84, 0.55]] * int(DUR * 5), "cobertura": 1.0}
    ctx = Ctx(tmp_path, rosto=rosto_grande)
    texto, patch = rodar(ctx, "adicionar_motion", {"tipo": "titulo", "texto": "*7* DE OUTUBRO", "t0": 14, "t1": 17})
    mo = ctx.p["motion"][-1]
    assert mo.get("profundidade", "frente") == "frente" and "TELA DIVIDIDA" in texto
    assert mo["divisao"] == "dv1" and ctx.p["divisoes"][0]["t0"] == 14.0 and ctx.p["divisoes"][0]["t1"] == 17.0
    d = ctx.p["divisoes"][0]
    assert 0.35 <= d["altura"] <= 0.5 and mo["y"] == pytest.approx(d["altura"] / 2, abs=0.01)
    assert "divisoes" in patch and "oy" in d and "y_pct_legenda" in d
    # a legenda vai para a divisa, acima da testa reenquadrada
    import divisao
    enq = divisao.enquadramento(d["altura"], [0.08, 0.08, 0.84, 0.55])
    r = divisao.rosto_na_tela([0.08, 0.08, 0.84, 0.55], d["altura"], enq)
    assert d["y_pct_legenda"] / 100 <= r[1] and d["y_pct_legenda"] / 100 > d["altura"]
    # o cartao no mesmo trecho reaproveita a divisao (alarga se precisar)
    texto, _ = rodar(ctx, "adicionar_motion", {"tipo": "card_noticia", "titulo": "Manchete", "t0": 15, "t1": 18})
    mo = ctx.p["motion"][-1]
    assert mo["divisao"] == "dv1" and ctx.p["divisoes"][0]["t1"] == 18.0 and len(ctx.p["divisoes"]) == 1
    # apagar as camadas apaga a divisao orfa
    rodar(ctx, "apagar_camada", {"id": ctx.p["motion"][-1]["id"]})
    rodar(ctx, "apagar_camada", {"id": ctx.p["motion"][-1]["id"]})
    assert ctx.p["divisoes"] == []
    # cobrir a pedido: faixa de 100%, a pessoa some
    texto, _ = rodar(ctx, "adicionar_motion", {"tipo": "card_noticia", "titulo": "Manchete", "t0": 7, "t1": 10, "cobrir": True})
    assert ctx.p["divisoes"][0]["altura"] == 1.0 and "COBRE" in texto
    # contador mantem o espaco do sufixo; transicao aceita `efeito`
    rodar(ctx, "adicionar_motion", {"tipo": "contador", "t0": 17.5, "t1": 19.5, "de": 0, "ate": 3000, "sufixo": " presos"})
    assert fila[-1][1]["sufixo"] == " presos"
    rodar(ctx, "adicionar_motion", {"tipo": "transicao", "t0": 12, "t1": 12.5, "efeito": "flash"})
    assert fila[-1][0] == "transicao" and fila[-1][1]["tipo"] == "flash"


def test_noticia_cache_por_url_e_cadeia_de_certificados(monkeypatch):
    """Rodada real de 11/10/2026: (1) a segunda baixada da mesma pagina veio
    vazia e a manchete que tinha passado foi recusada -> cache por URL;
    (2) 'self-signed certificate in certificate chain' (antivirus) derrubava
    a conferencia -> tenta os outros contextos SSL antes de desistir."""
    import ssl
    import urllib.error
    noticia._PAGINAS.clear()
    html = "<html><title>Saidinha libera presos no DF</title><body>Saidinha libera presos no DF hoje</body></html>"
    chamadas = []

    def falso_urlopen(req, timeout=None, context=None):
        chamadas.append(context)
        if context is None:
            raise urllib.error.URLError(ssl.SSLError(1, "certificate verify failed: self-signed certificate in certificate chain"))

        class R:
            status = 200

            def read(self, n):
                return html.encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return R()
    monkeypatch.setattr(noticia.urllib.request, "urlopen", falso_urlopen)
    r = noticia.conferir("https://exemplo.com/noticia", "Saidinha libera presos no DF")
    assert r["ok"] and len(chamadas) >= 2 and chamadas[0] is None and chamadas[1] is not None
    n = len(chamadas)
    # mesma URL de novo: nao baixa (cache), mesmo resultado
    r2 = noticia.conferir("https://exemplo.com/noticia", "Saidinha libera presos no DF")
    assert r2["ok"] and len(chamadas) == n
    noticia._PAGINAS.clear()


def test_tela_dividida_com_camada_atras_compoe_sobre_a_pessoa_reenquadrada(tmp_path):
    """Rodada real de 12/10/2026: titulo atras da pessoa + tela dividida no
    mesmo trecho -> o fundo era o quadro CHEIO e a pessoa saia duplicada. Com
    fundo "nenhum" e composicao, o fundo tem de ser a pessoa JA reenquadrada."""
    import grafo
    w = tmp_path / "m.webm"; w.write_bytes(b"w")
    q = {"video": {"duracao": 20.0, "fps": 30, "largura": 1080, "altura": 1920}, "auto": {}, "fundo": {"modo": "nenhum"},
         "cortes": [], "elementos": [],
         "divisoes": [{"id": "dv1", "t0": 4.0, "t1": 7.0, "altura": 0.4, "cor": "112233", "oy": 0.05}],
         "motion": [{"id": "mo1", "tipo": "titulo", "arquivo": "m.webm", "t0": 4.0, "t1": 7.0, "divisao": "dv1",
                     "props": {"x": 0.5, "y": 0.2}},
                    {"id": "mo2", "tipo": "titulo", "arquivo": "m.webm", "t0": 10.0, "t1": 12.0, "profundidade": "atras",
                     "props": {"x": 0.5, "y": 0.25}}]}
    alfa = tmp_path / "alfa.png"; alfa.write_bytes(b"p")
    _, vf, compondo = grafo.montar(q, None, None, None, 1080, 1920, alfa, None, {}, None,
                                   pngs_elementos={}, caminhos_motion={"mo1": w, "mo2": w})
    assert compondo
    partes = vf.split(";")
    i_div = next(i for i, x in enumerate(partes) if "[dvp_b1]crop=" in x)          # reenquadramento
    i_split = next(i for i, x in enumerate(partes) if x.startswith("[pessoa_div]split=2[pessoa0][bg0]"))
    assert i_div < i_split, "o fundo tem de nascer da pessoa ja reenquadrada"
    assert "color=c=0x112233" in vf and "color=c=black" not in vf.split("[bg0]")[0]
    assert "[dva_b1]crop=" in vf                                                      # o alfa acompanha


def test_na_tela_dividida_o_card_vai_para_o_lado_pedido(tmp_path, monkeypatch):
    """Teste de uso real de 12/10/2026: "joga para o lado direito" com o card
    na faixa de cima da tela dividida. O layout devolvia sempre o centro da
    faixa; o agente forcava a posicao, a divisao caia e o card ia para cima do
    rosto (conferencia reprovava). Na faixa de cima nao ha rosto: o x pedido
    vale, preso as margens."""
    import remotion
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda *a, **k: {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    rosto_grande = {"amostras_por_s": 5, "caixas": [[0.08, 0.08, 0.84, 0.55]] * int(DUR * 5), "cobertura": 1.0}
    ctx = Ctx(tmp_path, rosto=rosto_grande)
    rodar(ctx, "adicionar_motion", {"tipo": "card_noticia", "titulo": "Manchete", "t0": 14, "t1": 17})
    mo = ctx.p["motion"][-1]
    assert mo["divisao"] == "dv1" and mo["x"] == pytest.approx(0.5, abs=0.01)
    texto, _ = rodar(ctx, "ajustar_camada", {"id": mo["id"], "largura": 0.5, "x": 0.8})
    mo = ctx.p["motion"][-1]
    assert mo["divisao"] == "dv1", "continua na tela dividida"
    w = 0.5
    assert mo["x"] > 0.6 and mo["x"] + w / 2 <= 0.96 + 0.005, mo["x"]    # a direita, dentro da margem (escala arredondada)
    assert ctx.p["divisoes"] and ctx.p["divisoes"][0]["id"] == "dv1"


def test_largura_do_card_usa_o_catalogo(tmp_path):
    """"largura 0,5" num card_noticia vira escala 0,5/0,9, nao 0,5/0,6 (a
    tabela velha nao conhecia "card_noticia" e o card ficava em 75 %)."""
    import camadas
    cam = {"tipo": "card_noticia", "props": {"variante": "manchete"}}
    assert camadas.tam_motion(cam) == (0.9, 0.26)
    assert camadas.tam_motion({"tipo": "card_noticia", "props": {"variante": "print"}}) == (0.9, 0.42)
    ctx = Ctx(tmp_path)
    ctx.p["motion"] = [{"id": "mo1", "tipo": "card_noticia", "t0": 2, "t1": 5, "x": 0.5, "y": 0.2, "escala": 1.0,
                        "estado": "ok", "arquivo": "x.webm", "props": {"x": 0.5, "y": 0.2, "escala": 1.0, "variante": "manchete"}}]
    rodar(ctx, "ajustar_camada", {"id": "mo1", "largura": 0.45})
    assert ctx.p["motion"][0]["escala"] == pytest.approx(0.5, abs=0.001)
    assert camadas.caixa_de(ctx.p, ctx.ctx if hasattr(ctx, "ctx") else {}, "motion", ctx.p["motion"][0])[2] == pytest.approx(0.45, abs=0.01)
