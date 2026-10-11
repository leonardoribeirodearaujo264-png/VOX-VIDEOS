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
    texto, patch = rodar(ctx, "conferir_quadro", {"t": 4.5})
    d = json.loads(texto)
    assert chamadas == [4.5] and d["png"] == str(png)
    assert d["rosto"] and any(c["tipo"] == "cobre_rosto" for c in d["conflitos"])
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
    assert p["elementos"][0]["cor"] == "FF2B2B"                 # icone recolorido pelo tema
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
def test_ferramentas_novas_estao_no_catalogo_e_no_mcp(tmp_path):
    nomes = {f["nome"] for f in ferramentas.catalogo()}
    novas = {"listar_camadas", "trilha_rosto", "ajustar_camada", "apagar_camada", "duplicar_camada",
             "limpar_camadas", "conferir_quadro", "listar_modelos", "aplicar_modelo", "salvar_modelo",
             "apagar_modelo"}
    assert novas <= nomes
    assert {"ajustar_camada", "apagar_camada", "limpar_camadas", "aplicar_modelo"} <= ferramentas.MUTAM
    from agente import mcp_vox
    (tmp_path / "midia").mkdir()
    _, mcp_nomes = mcp_vox.montar(Ctx(tmp_path).d(), tmp_path, lambda e: None, "ffmpeg")
    assert {"mcp__vox__" + n for n in novas} <= set(mcp_nomes)
    import chat
    assert chat.rotulo_de("ajustar_camada") == "ajustando uma camada"
    c = chat.conteudo_resultado("ok", None)
    assert c == "ok"
    png = tmp_path / "x.png"; png.write_bytes(b"\x89PNG\r\n\x1a\n")
    c = chat.conteudo_resultado("ok", str(png))
    assert c[0]["type"] == "text" and c[1]["type"] == "image" and c[1]["source"]["media_type"] == "image/png"


# ============================================================ etapa 3 ======
def test_modelo_com_abertura_regras_e_padroes_do_motion(tmp_path, monkeypatch):
    import locais
    import remotion
    monkeypatch.setattr(locais, "DADOS", tmp_path / "Config")
    ctx = Ctx(tmp_path)
    rodar(ctx, "aplicar_modelo", {"nome": "Notícia Urgente"})
    p = ctx.p
    ab = [e for e in p["elementos"] if e.get("origem") == "abertura"]
    assert len(ab) == 1 and ab[0]["t0"] == 0.0 and ab[0]["t1"] == 2.5 and ab[0]["travado"] is True
    assert (tmp_path / "midia" / ab[0]["arquivo"]).exists()
    assert "URGENTE" in p["regras_modelo"] and p["cadencia"]["max_simultaneos"] == 2
    assert p["motion_padrao"]["titulo"]["fonte"] == "Anton"
    # aplicar de novo nao duplica a faixa
    rodar(ctx, "aplicar_modelo", {"nome": "noticia-urgente"})
    assert len([e for e in ctx.p["elementos"] if e.get("origem") == "abertura"]) == 1
    # ler_timeline leva o modelo e as regras para o agente
    tl = json.loads(rodar(ctx, "ler_timeline", {})[0])
    assert tl["modelo"] == "noticia-urgente" and "faixa URGENTE" in tl["regras_modelo"]
    # motion novo nasce com as cores do tema e a fonte/entrada do modelo
    monkeypatch.setattr(remotion, "disponivel", lambda: True)
    fila = []
    monkeypatch.setattr(remotion.FILA, "enfileirar", lambda pid, mid, tipo, props, destino, lic: fila.append(props) or {"posicao": 1})
    import cofre
    monkeypatch.setattr(cofre, "chave_remotion", lambda: None)
    rodar(ctx, "adicionar_motion", {"tipo": "titulo", "texto": "SAIDINHA", "t0": 10, "t1": 13})
    assert fila[0]["corDestaque"] == "FF2B2B" and fila[0]["fonte"] == "Anton" and fila[0]["entrada"] == "pop"
    rodar(ctx, "adicionar_motion", {"tipo": "checklist", "t0": 14, "t1": 18, "titulo": "O que fiz",
                                    "itens": [{"texto": "zoom", "t": 0.3}, {"texto": "legenda", "t": 1.2}]})
    assert fila[1]["itens"] == [{"texto": "zoom", "t": 0.3}, {"texto": "legenda", "t": 1.2}]
    # minimalista: sem elementos (cadencia 0) e sem abertura; o modelo anterior sai
    rodar(ctx, "aplicar_modelo", {"nome": "minimalista"})
    assert not [e for e in ctx.p["elementos"] if e.get("origem") == "abertura"]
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


def test_acima_da_cabeca_sem_espaco_vai_para_o_lado(tmp_path):
    ctx = Ctx(tmp_path)
    # rosto alto demais para caber algo em cima: so sobra o lado
    ctx.rosto = {"amostras_por_s": 5, "caixas": [[0.3, 0.05, 0.4, 0.30]] * 100, "cobertura": 1.0}
    texto, _ = rodar(ctx, "ajustar_camada", {"id": "ia1", "posicao": "acima_da_cabeca"})
    el = ctx.p["elementos"][0]
    assert "lado" in texto          # o layout ja prefere o lado (ou a regra de fallback levou para la)
    assert el["x"] < 0.3 - 0.04 or el["x"] > 0.7 + 0.04
    assert 0.10 <= el["y"] <= 0.45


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
