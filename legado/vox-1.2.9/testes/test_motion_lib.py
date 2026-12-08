"""Catalogo da biblioteca de motion (backend/motion_lib.py) e sua coerencia
com as composicoes do Remotion (_remotion/src/Root.tsx).

    python -m pytest testes/test_motion_lib.py -q

Nada aqui renderiza. O que fica travado:
  * todo tipo do catalogo aponta para uma composicao REGISTRADA no Root.tsx,
    e toda composicao do Root.tsx (menos o `Card` antigo) tem um tipo;
  * cada tipo tem descricao, tam (fracoes 0-1), y_padrao, args (JSON Schema
    com t0/t1 obrigatorios) e props chamavel;
  * `props(args, p)` aplica o tema (cor, cor_destaque, fonte) e o
    `motion_padrao[tipo]` do modelo, e o pedido explicito vence os dois;
  * validacao: texto comprido, enum errado, numero fora da faixa, fonte
    inexistente, asterisco sem par e transicao fora de 0,4-0,7 s levantam
    ValueError em portugues;
  * `tam()` bate com o catalogo; `para_api()` tem os campos da tela;
  * a chave de cache e estavel (mesmas props, mesma chave; ordem das
    chaves do dict nao importa) e sensivel a qualquer prop e a composicao;
  * `novo_nome` com props e deterministico;
  * as props de cada tipo passam pelos limites do schema zod das
    composicoes (segundos >= 0,3, x/y em 0-1, escala 0,2-3).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import motion_lib  # noqa: E402
import remotion  # noqa: E402

ROOT = RAIZ / "_remotion" / "src" / "Root.tsx"


def projeto(**extra) -> dict:
    p = {"id": "t", "formato": "9:16",
         "video": {"arquivo": "t.mp4", "duracao": 30.0, "fps": 30, "largura": 1080, "altura": 1920},
         "tema": {"cor": "F5F0E6", "cor_destaque": "D4AF37", "fonte": "Poppins Black"},
         "motion_padrao": {}}
    p.update(extra)
    return p


# exemplo minimo valido de cada tipo (o que a ferramenta do chat mandaria)
EXEMPLOS = {
    "titulo": {"texto": "Você pode ser *preso*", "t0": 1, "t1": 4},
    "card_noticia": {"titulo": "STF decide sobre cobrança abusiva", "veiculo": "G1", "t0": 1, "t1": 5},
    "lower_third": {"nome": "Dra. Letícia", "cargo": "Advogada", "t0": 1, "t1": 5},
    "contador": {"ate": 3000, "sufixo": " processos", "t0": 1, "t1": 4},
    "checklist": {"itens": [{"texto": "um", "t": 0.5}, {"texto": "dois"}], "t0": 1, "t1": 6},
    "destaque": {"forma": "circulo", "x": 0.5, "y": 0.6, "largura": 0.3, "altura": 0.08, "t0": 1, "t1": 2.5},
    "juridico": {"item": "calendario", "texto": "15/03", "t0": 1, "t1": 4},
    "transicao": {"tipo": "wipe", "t0": 5, "t1": 5.5},
}


# ======================================================= coerencia Root =====
def composicoes_do_root() -> set[str]:
    txt = ROOT.read_text(encoding="utf-8")
    return set(re.findall(r'<Composition id="([A-Za-z]+)"', txt))


def test_catalogo_bate_com_o_root_tsx():
    no_root = composicoes_do_root()
    assert no_root, "nao achei <Composition id=...> em Root.tsx"
    do_catalogo = {d["composicao"] for d in motion_lib.TIPOS.values()}
    faltam_no_root = do_catalogo - no_root
    assert not faltam_no_root, "tipos apontando para composicao inexistente: %s" % faltam_no_root
    sobram_no_root = (no_root - do_catalogo - set(motion_lib.COMPATIBILIDADE.values())
                      - set(motion_lib.INTERNAS.values()))
    assert not sobram_no_root, "composicoes sem tipo no catalogo: %s" % sobram_no_root
    assert set(motion_lib.TIPOS) == {"titulo", "card_noticia", "lower_third", "contador", "checklist",
                                     "destaque", "juridico", "transicao", "grafico", "comparacao", "linha_tempo", "explicacao"}


def test_cada_tipo_tem_os_campos_declarados():
    for tipo, d in motion_lib.TIPOS.items():
        assert d["descricao"] and len(d["descricao"]) > 30, tipo
        w, h = d["tam"]
        assert 0 < w <= 1 and 0 < h <= 1, tipo
        assert 0 <= d["y_padrao"] <= 1, tipo
        assert d["args"]["type"] == "object" and "t0" in d["args"]["required"] and "t1" in d["args"]["required"], tipo
        assert callable(d["props"]), tipo
        assert motion_lib.tam(tipo) == tuple(d["tam"])
        assert motion_lib.composicao(tipo) == d["composicao"]
    assert motion_lib.tam("card") == (0.86, 0.22)          # antigo, so leitura
    with pytest.raises(ValueError):
        motion_lib.tam("holograma")


def test_para_api_tem_o_que_a_tela_precisa():
    lista = motion_lib.para_api()
    assert [d["tipo"] for d in lista] == list(motion_lib.TIPOS)
    for d in lista:
        assert set(d) >= {"tipo", "composicao", "descricao", "tam", "y_padrao", "args"}
        assert isinstance(d["tam"], list) and len(d["tam"]) == 2


# ============================================================ exemplos =====
@pytest.mark.parametrize("tipo", list(EXEMPLOS))
def test_exemplo_de_cada_tipo_vira_props_dentro_dos_limites_do_zod(tipo):
    pr = motion_lib.validar(tipo, dict(EXEMPLOS[tipo]), projeto())
    assert pr["largura"] == 1080 and pr["altura"] == 1920 and pr["fps"] == 30
    assert 0.3 <= pr["segundos"] <= 60 and 0 <= pr["x"] <= 1 and 0 <= pr["y"] <= 1
    assert 0.2 <= pr["escala"] <= 3 and pr["rot"] == 0
    assert pr["duracaoEntrada"] + pr["duracaoSaida"] <= pr["segundos"]
    # tema aplicado
    assert pr["cor"] == "F5F0E6" and pr["corDestaque"] == "D4AF37" and pr["fonte"] == "Poppins Black"
    # y padrao do tipo quando ninguem pediu
    if "y" not in EXEMPLOS[tipo] and tipo not in ("transicao",):
        assert pr["y"] == motion_lib.TIPOS[tipo]["y_padrao"]


def test_formato_do_projeto_define_o_quadro():
    pr = motion_lib.validar("titulo", EXEMPLOS["titulo"], projeto(formato="16:9", video={"fps": 60}))
    assert (pr["largura"], pr["altura"], pr["fps"]) == (1920, 1080, 60)
    pr = motion_lib.validar("titulo", EXEMPLOS["titulo"], projeto(formato="1:1", video={"fps": 23.976}))
    assert (pr["largura"], pr["altura"], pr["fps"]) == (1080, 1080, 24)


# ============================================================= padroes =====
def test_motion_padrao_do_modelo_entra_e_o_pedido_explicito_vence():
    p = projeto(motion_padrao={"titulo": {"estilo": "serif", "entrada": "digitar", "marcador": "pilula",
                                          "fonte": "Anton", "corCaixa": "101010", "kicker": "opinião"}})
    pr = motion_lib.validar("titulo", {"texto": "Justiça", "t0": 0, "t1": 3}, p)
    assert pr["estilo"] == "serif" and pr["entrada"] == "digitar" and pr["marcador"] == "pilula"
    assert pr["fonte"] == "Anton" and pr["corCaixa"] == "101010" and pr["kicker"] == "opinião"
    pr2 = motion_lib.validar("titulo", {"texto": "Justiça", "t0": 0, "t1": 3, "estilo": "palavra",
                                        "fonte": "Inter", "cor_destaque": "#ff0000", "kicker": ""}, p)
    assert pr2["estilo"] == "palavra" and pr2["fonte"] == "Inter" and pr2["corDestaque"] == "FF0000"
    assert pr2["kicker"] == ""


def test_sem_tema_os_padroes_do_catalogo_valem():
    pr = motion_lib.validar("contador", {"ate": 10, "t0": 0, "t1": 3}, {"formato": "9:16"})
    assert pr["cor"] == "FFFFFF" and pr["corDestaque"] == "FFD400" and pr["fonte"] == "Montserrat ExtraBold"
    assert pr["de"] == 0 and pr["decimais"] == 0 and 0.3 <= pr["duracaoContagem"] <= 3 * 0.7 + 1e-9


def test_lateral_e_tela_cheia_posicionam_sozinhos():
    base = {"titulo": "x", "t0": 0, "t1": 3}
    lat = motion_lib.validar("card_noticia", {**base, "variante": "lateral", "lado": "esquerda"}, projeto())
    assert lat["x"] == 0.25 and lat["largura_frac"] == 0.46
    cheia = motion_lib.validar("card_noticia", {**base, "variante": "tela_cheia"}, projeto())
    assert (cheia["x"], cheia["y"]) == (0.5, 0.5)
    tr = motion_lib.validar("transicao", {"tipo": "slide", "x": 0.1, "y": 0.9, "t0": 0, "t1": 0.6}, projeto())
    assert (tr["x"], tr["y"], tr["escala"]) == (0.5, 0.5, 1.0)


def test_checklist_distribui_t_quando_falta_e_nao_passa_do_fim():
    pr = motion_lib.validar("checklist", {"itens": ["a", "b", "c", {"texto": "d", "t": 99}], "t0": 0, "t1": 5}, projeto())
    ts = [i["t"] for i in pr["itens"]]
    assert ts == sorted(ts) and ts[0] >= pr["duracaoEntrada"]
    assert ts[-1] <= 5 - pr["duracaoSaida"] - 0.3 + 1e-9


# ============================================================ validacao =====
@pytest.mark.parametrize("tipo,args,trecho", [
    ("titulo", {"texto": "x" * 81, "t0": 0, "t1": 3}, "81 caracteres"),
    ("titulo", {"texto": "", "t0": 0, "t1": 3}, "precisa de `texto`"),
    ("titulo", {"texto": "um *dois", "t0": 0, "t1": 3}, "asterisco"),
    ("titulo", {"texto": "ok", "estilo": "neon", "t0": 0, "t1": 3}, "nao existe"),
    ("titulo", {"texto": "ok", "fonte": "Comic Sans", "t0": 0, "t1": 3}, "fonte"),
    ("titulo", {"texto": "ok", "escala": 9, "t0": 0, "t1": 3}, "fora da faixa"),
    ("titulo", {"texto": "ok", "t0": 0, "t1": 0.5}, "duracao"),
    ("titulo", {"texto": "ok", "t0": 0, "t1": 40}, "duracao"),
    ("card_noticia", {"titulo": "", "t0": 0, "t1": 3}, "precisa de `titulo`"),
    ("card_noticia", {"titulo": "ok", "variante": "neon", "t0": 0, "t1": 3}, "nao existe"),
    ("card_noticia", {"titulo": "ok", "imagem": "nao_existe.png", "t0": 0, "t1": 3}, "imagem nao encontrada"),
    ("lower_third", {"cargo": "x", "t0": 0, "t1": 3}, "precisa de `nome`"),
    ("contador", {"de": 1, "t0": 0, "t1": 3}, "precisa de `ate`"),
    ("contador", {"ate": "muito", "t0": 0, "t1": 3}, "numero"),
    ("checklist", {"itens": [], "t0": 0, "t1": 3}, "precisa de `itens`"),
    ("checklist", {"itens": [str(i) for i in range(9)], "t0": 0, "t1": 3}, "maximo e 8"),
    ("destaque", {"forma": "estrela", "t0": 0, "t1": 2}, "nao existe"),
    ("destaque", {"largura": 2, "t0": 0, "t1": 2}, "fora da faixa"),
    ("juridico", {"item": "tribunal", "t0": 0, "t1": 3}, "nao existe"),
    ("juridico", {"item": "calendario", "texto": "15/03/2026x", "t0": 0, "t1": 3}, "caracteres"),
    ("transicao", {"tipo": "wipe", "t0": 0, "t1": 1.5}, "0.4 a 0.7"),
    ("transicao", {"efeito": "fade", "t0": 0, "t1": 0.5}, "nao existe"),
    ("holograma", {"t0": 0, "t1": 3}, "nao existe"),
])
def test_validacao_levanta_value_error_em_portugues(tipo, args, trecho):
    with pytest.raises(ValueError) as ex:
        motion_lib.validar(tipo, args, projeto())
    assert trecho in str(ex.value)


def test_imagem_do_print_vira_data_url(tmp_path):
    png = tmp_path / "print.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    pr = motion_lib.validar("card_noticia", {"titulo": "x", "variante": "print", "imagem": str(png), "t0": 0, "t1": 3}, projeto())
    assert pr["imagem"].startswith("data:image/png;base64,")
    # data URL ja pronta passa direto
    pr2 = motion_lib.validar("card_noticia", {"titulo": "x", "imagem": pr["imagem"], "t0": 0, "t1": 3}, projeto())
    assert pr2["imagem"] == pr["imagem"]
    gif = tmp_path / "x.gif"; gif.write_bytes(b"GIF89a")
    with pytest.raises(ValueError) as ex:
        motion_lib.imagem_data_url(gif)
    assert "PNG, JPG ou WebP" in str(ex.value)


# ================================================================ cache =====
def test_chave_de_cache_estavel_e_sensivel_a_prop():
    a = motion_lib.validar("titulo", EXEMPLOS["titulo"], projeto())
    k1 = remotion.chave_cache("Titulo", a)
    k2 = remotion.chave_cache("Titulo", dict(reversed(list(a.items()))))      # ordem das chaves
    assert k1 == k2 and re.fullmatch(r"[0-9a-f]{64}", k1)
    b = dict(a); b["texto"] = a["texto"] + "!"
    assert remotion.chave_cache("Titulo", b) != k1
    c = dict(a); c["escala"] = 1.01
    assert remotion.chave_cache("Titulo", c) != k1
    assert remotion.chave_cache("CardNoticia", a) != k1                       # composicao
    # a assinatura do codigo das composicoes entra na chave
    assert remotion.assinatura_fonte() and remotion.chave_cache("Titulo", a) == k1


def test_novo_nome_com_props_e_deterministico():
    a = motion_lib.validar("juridico", EXEMPLOS["juridico"], projeto())
    assert remotion.novo_nome("juridico", a) == remotion.novo_nome("juridico", a)
    assert remotion.novo_nome("juridico", a).startswith("motion_juridico_") and remotion.novo_nome("juridico", a).endswith(".webm")
    assert remotion.novo_nome("juridico") != remotion.novo_nome("juridico")


# ------------------------------------------------ paineis explicativos (padrao da referencia) ----
P = {"formato": "9:16", "video": {"fps": 30}, "tema": {"cor": "FFFFFF", "cor_destaque": "FFD400"}}


def test_grafico_so_aceita_valores_numericos_e_limita_pontos():
    props = motion_lib.validar("grafico", {"t0": 0, "t1": 4, "formato": "barras", "prefixo": "R$ ",
                                           "pontos": [{"rotulo": "2023", "valor": 1320}, {"rotulo": "2024", "valor": 1412}]}, P)
    assert props["formato"] == "barras" and props["decimais"] == 0 and props["prefixo"] == "R$ "
    assert props["largura_frac"] == 0.9 and props["altura_frac"] == 0.3
    assert motion_lib.validar("grafico", {"t0": 0, "t1": 4, "pontos": [{"rotulo": "a", "valor": 1.5}, {"rotulo": "b", "valor": 2}]}, P)["decimais"] == 1
    with pytest.raises(ValueError, match="2 a 8"):
        motion_lib.validar("grafico", {"t0": 0, "t1": 4, "pontos": [{"rotulo": "a", "valor": 1}]}, P)
    with pytest.raises(ValueError, match="2 a 8"):
        motion_lib.validar("grafico", {"t0": 0, "t1": 4, "pontos": [{"rotulo": "a"}, {"rotulo": "b"}]}, P)   # sem valor: nao inventa
    with pytest.raises(ValueError, match="formato"):
        motion_lib.validar("grafico", {"t0": 0, "t1": 4, "formato": "pizza",
                                       "pontos": [{"rotulo": "a", "valor": 1}, {"rotulo": "b", "valor": 2}]}, P)


def test_comparacao_e_linha_tempo_validam_lados_e_marcos():
    props = motion_lib.validar("comparacao", {"t0": 0, "t1": 4, "a_titulo": "Antes", "b_titulo": "Depois",
                                              "b_itens": ["Sem multa"]}, P)
    assert props["a_itens"] == [] and props["b_itens"] == ["Sem multa"]
    with pytest.raises(ValueError, match="maximo e 4"):
        motion_lib.validar("comparacao", {"t0": 0, "t1": 4, "a_titulo": "A", "b_titulo": "B", "a_itens": list("12345")}, P)
    with pytest.raises(ValueError, match="a_titulo"):
        motion_lib.validar("comparacao", {"t0": 0, "t1": 4, "b_titulo": "B"}, P)
    lt = motion_lib.validar("linha_tempo", {"t0": 0, "t1": 4, "marcos": ["Dia 1", {"rotulo": "30 dias", "texto": "prazo"}]}, P)
    assert [m["rotulo"] for m in lt["marcos"]] == ["Dia 1", "30 dias"] and lt["marcos"][0]["texto"] == ""
    with pytest.raises(ValueError, match="2 a 5"):
        motion_lib.validar("linha_tempo", {"t0": 0, "t1": 4, "marcos": ["so um"]}, P)


def test_paineis_cabem_na_faixa_da_tela_dividida():
    import divisao
    bx, by, bw, bh = divisao.caixa_elemento(0.40, None)
    for tipo, args in (("grafico", {"pontos": [{"rotulo": "a", "valor": 1}, {"rotulo": "b", "valor": 2}]}),
                       ("comparacao", {"a_titulo": "A", "b_titulo": "B"}),
                       ("linha_tempo", {"marcos": ["a", "b"]})):
        pr = motion_lib.validar(tipo, {"t0": 0, "t1": 4, **args}, P)
        assert pr["altura_frac"] <= bh + 1e-6, (tipo, pr["altura_frac"], bh)   # o padrao ja cabe no card da divisao de 40 %
