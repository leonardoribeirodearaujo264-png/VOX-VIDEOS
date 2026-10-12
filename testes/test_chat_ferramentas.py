"""As ferramentas do chat: efeito REAL, erro visivel, desfazer que desfaz.

    python -m pytest testes/test_chat_ferramentas.py -q

PARA QUE ESTE ARQUIVO EXISTE. Tres defeitos medidos em 09/10/2026 tinham a
mesma forma: a IA dizia que havia editado e o project.json (ou o arquivo
exportado) saia igual. Nenhum teste pegava, porque nenhum teste conferia o
EFEITO -- conferiam o retorno da funcao.

Entao aqui toda afirmacao e sobre o estado depois:

  * `cortar_silencios` mexe em `cortes`, e nao so num flag que a exportacao
    ignora quando ja existem cortes;
  * `remover_trecho` tira o pedaco pedido e fecha o buraco;
  * `zoom_em_trecho` vira expressao de ffmpeg no tempo da SAIDA, nao no
    tempo da fonte;
  * `destacar_palavra` chega ao ASS;
  * `desfazer` volta um estado, inclusive quando a ultima mudanca veio do
    navegador;
  * corte que apagaria o video e RECUSADO, com mensagem que diz o porque.

O que NAO esta aqui: a conversa com a API. Isso custa dinheiro e depende de
rede, e o que precisa ficar travado e o efeito das ferramentas. A conversa
foi testada a mao, com os 7 pedidos, e esta no relatorio.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))

import caption_styles  # noqa: E402
import ferramentas  # noqa: E402
import motor  # noqa: E402

DUR = 23.0


# =========================================================== andaimes ======
def projeto_base() -> dict:
    return {
        "id": "teste",
        "formato": "9:16",
        "video": {"arquivo": "teste.mp4", "duracao": DUR, "fps": 30,
                  "largura": 1080, "altura": 1920},
        "legenda": {"estilo": None, "ajustes": {}, "ativa": True},
        "auto": {"remover_silencios": True, "silencio_limiar": -32,
                 "silencio_minimo": 0.8, "silencio_margem": 0.15,
                 "normalizar": True, "zoom_dinamico": False,
                 "zoom_intensidade": 1.06},
        "cortes": [],
        "elementos": [],
        "marca": {"ativa": False},
        "fundo": {"modo": "nenhum"},
    }


PALAVRAS = [
    {"text": "Hoje", "start": 0.0, "end": 0.44},
    {"text": "o", "start": 0.44, "end": 0.6},
    {"text": "prazo", "start": 0.6, "end": 1.2},
    {"text": "e,", "start": 8.7, "end": 9.2},
    {"text": "e,", "start": 9.6, "end": 9.7},
    {"text": "arquivado.", "start": 11.9, "end": 12.7},
    {"text": "importante", "start": 16.08, "end": 16.86},
    {"text": "termina.", "start": 21.2, "end": 22.06},
]


class Contexto:
    """O `ctx` que app.py injeta, em memoria.

    Repete a fusao de `aplicar` de app.py de proposito: se ela mudar la, o
    teste tem de divergir e falhar, em vez de concordar com uma copia velha.
    """

    def __init__(self, pasta: Path, p: dict | None = None):
        self.p = p or projeto_base()
        self.palavras = [dict(w) for w in PALAVRAS]
        self.pasta = pasta
        self.tarefas: list[tuple] = []

    def como_dict(self) -> dict:
        return {"projeto": lambda: self.p, "palavras": lambda: self.palavras,
                "aplicar": self._aplicar, "gravar_palavra": self._texto,
                "marcar_palavra": self._marcar, "tarefa": self._tarefa,
                "pasta": self.pasta}

    def _aplicar(self, patch):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(self.p.get(k), dict):
                self.p[k].update(v)
            else:
                self.p[k] = v
        return self.p

    def _texto(self, i, texto):
        self.palavras[i]["text"] = texto

    def _marcar(self, i, ligado):
        if ligado:
            self.palavras[i]["destaque"] = True
        else:
            self.palavras[i].pop("destaque", None)

    def _tarefa(self, nome, args):
        self.tarefas.append((nome, args))
        return "tarefa %s" % nome


@pytest.fixture
def ctx(tmp_path):
    (tmp_path / "source").mkdir()
    (tmp_path / "source" / "teste.mp4").write_bytes(b"nao e video de verdade")
    return Contexto(tmp_path)


def rodar(nome, args, ctx):
    return ferramentas.executar(nome, args, ctx.como_dict())


# ======================================================= contas de corte ===
def test_subtrair_abre_buraco_no_meio():
    assert ferramentas._subtrair([[0, 23]], 8.6, 11.0) == [[0, 8.6], [11.0, 23]]


def test_subtrair_nao_encosta_em_trecho_de_fora():
    assert ferramentas._subtrair([[0, 5], [10, 15]], 6.0, 9.0) \
        == [[0, 5], [10, 15]]


def test_subtrair_come_trecho_inteiro():
    assert ferramentas._subtrair([[0, 5], [10, 15]], 9.0, 16.0) == [[0, 5]]


def test_intersecao_nunca_ressuscita_material():
    """O corte novo so pode TIRAR.

    Sem intersecao, "corta os silencios" num projeto onde a pessoa ja havia
    tirado o comeco devolveria o comeco: o video CRESCERIA com um pedido de
    corte.
    """
    ja_cortado = [[10.0, 23.0]]            # a pessoa jogou fora os 10s iniciais
    silencio_quer = [[0.0, 8.0], [12.0, 23.0]]
    assert ferramentas._intersecao(ja_cortado, silencio_quer) == [[12.0, 23.0]]


def test_mmss_le_como_a_pessoa_le():
    assert ferramentas.mmss(0) == "0:00"
    assert ferramentas.mmss(12.4) == "0:12"
    assert ferramentas.mmss(95) == "1:35"


# ============================================= cortar_silencios: efeito ====
def test_cortar_silencios_grava_cortes_e_nao_so_o_flag(ctx, monkeypatch):
    """O defeito de 09/10/2026.

    `exportar()` faz `if ativos: blocos = sorted(ativos)` -- os `cortes`
    ganham de `auto.remover_silencios`. Ligar o flag num projeto que ja tinha
    cortes nao mudava um quadro, e a IA dizia que tinha cortado.
    """
    monkeypatch.setattr(motor, "silencios",
                        lambda src, db, s: [[3.0, 5.2], [12.8, 14.9]])
    # 12/10/2026: as pausas da transcricao tambem entram; aqui o que se mede
    # e o silencio do audio, entao a transcricao fica fora
    ctx.palavras = []
    resumo, patch = rodar("cortar_silencios", {"minimo_s": 0.5}, ctx)

    assert "cortes" in patch, "o patch tem de mexer na timeline, nao so em auto"
    assert len(ctx.p["cortes"]) == 3
    assert ctx.p["cortes"][0]["fim"] == pytest.approx(3.15, abs=0.01)
    assert ctx.p["cortes"][1]["inicio"] == pytest.approx(5.05, abs=0.01)
    # e o flag continua coerente, para quando os cortes forem apagados
    assert ctx.p["auto"]["silencio_minimo"] == 0.5
    assert ctx.p["auto"]["remover_silencios"] is True
    # a frase traz numero e tempo, que e o que o prompt exige
    assert "2 silencios" in resumo and "0:03 a 0:05" in resumo


def test_cortar_silencios_sem_silencio_nenhum_da_erro_claro(ctx, monkeypatch):
    monkeypatch.setattr(motor, "silencios", lambda src, db, s: [])
    ctx.palavras = []           # sem transcricao: nem audio nem pausas
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("cortar_silencios", {"minimo_s": 0.5}, ctx)
    assert "0.50s" in str(e.value) and "agressiva" in str(e.value)
    assert ctx.p["cortes"] == [], "erro nao pode deixar meia mudanca gravada"


def test_cortar_silencios_recusa_apagar_o_video(ctx, monkeypatch):
    """Silencio em quase tudo: cortar deixaria 2s de 23s."""
    monkeypatch.setattr(motor, "silencios",
                        lambda src, db, s: [[0.0, 10.0], [12.0, 23.0]])
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("cortar_silencios", {"minimo_s": 0.3}, ctx)
    assert "recusei" in str(e.value) and "25%" in str(e.value)
    assert ctx.p["cortes"] == []


def test_cortar_silencios_duas_vezes_nao_cresce(ctx, monkeypatch):
    monkeypatch.setattr(motor, "silencios",
                        lambda src, db, s: [[3.0, 5.2], [12.8, 14.9]])
    rodar("cortar_silencios", {"minimo_s": 0.5}, ctx)
    quantos = len(ctx.p["cortes"])
    sobra = sum(c["fim"] - c["inicio"] for c in ctx.p["cortes"])
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("cortar_silencios", {"minimo_s": 0.5}, ctx)
    assert "ja estao fora do video" in str(e.value)
    assert len(ctx.p["cortes"]) == quantos
    assert sum(c["fim"] - c["inicio"] for c in ctx.p["cortes"]) == sobra


def test_cortar_silencios_sem_arquivo_diz_o_que_fazer(ctx, monkeypatch):
    (ctx.pasta / "source" / "teste.mp4").unlink()
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("cortar_silencios", {}, ctx)
    assert "Importe o video de novo" in str(e.value)


# ================================================ remover_trecho: efeito ===
def test_remover_trecho_tira_o_pedaco_e_fecha_o_buraco(ctx):
    resumo, patch = rodar("remover_trecho",
                          {"t0": 8.6, "t1": 11.0, "motivo": "gaguejo"}, ctx)
    assert [[c["inicio"], c["fim"]] for c in ctx.p["cortes"]] \
        == [[0.0, 8.6], [11.0, 23.0]]
    assert "0:09 a 0:11" in resumo
    assert "0:23" in resumo and "0:21" in resumo       # antes -> depois
    assert "gaguejo" in resumo


def test_remover_trecho_em_cima_de_corte_existente_avisa(ctx):
    rodar("remover_trecho", {"t0": 8.6, "t1": 11.0}, ctx)
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("remover_trecho", {"t0": 9.0, "t1": 10.0}, ctx)
    assert "ja esta fora do video" in str(e.value)


def test_remover_trecho_recusa_engolir_o_video(ctx):
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("remover_trecho", {"t0": 1.0, "t1": 22.0}, ctx)
    assert "recusei" in str(e.value)
    assert ctx.p["cortes"] == []


def test_remover_trecho_com_tempo_invertido_explica(ctx):
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("remover_trecho", {"t0": 12.0, "t1": 8.0}, ctx)
    assert "tempos invalidos" in str(e.value)


# =================================================== zoom_em_trecho ========
def test_zoom_em_trecho_grava_e_acumula(ctx):
    resumo, _ = rodar("zoom_em_trecho",
                      {"t0": 16.08, "t1": 16.86, "intensidade": 1.15}, ctx)
    assert ctx.p["auto"]["zoom_trechos"] == [
        {"t0": 16.08, "t1": 16.86, "intensidade": 1.15}]
    assert "0:16" in resumo and "15%" in resumo
    rodar("zoom_em_trecho", {"t0": 1.0, "t1": 2.0}, ctx)
    assert len(ctx.p["auto"]["zoom_trechos"]) == 2
    # ordenados pelo tempo, para a expressao do ffmpeg sair estavel
    assert [z["t0"] for z in ctx.p["auto"]["zoom_trechos"]] == [1.0, 16.08]


def test_zoom_em_trecho_recusa_sobreposicao(ctx):
    rodar("zoom_em_trecho", {"t0": 5.0, "t1": 8.0}, ctx)
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("zoom_em_trecho", {"t0": 7.0, "t1": 9.0}, ctx)
    assert "0:05 a 0:08" in str(e.value)
    assert len(ctx.p["auto"]["zoom_trechos"]) == 1


def test_zoom_em_trecho_curto_demais_da_erro(ctx):
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("zoom_em_trecho", {"t0": 5.0, "t1": 5.1}, ctx)
    assert "0,3s" in str(e.value)


def test_zoom_em_trecho_limpar(ctx):
    rodar("zoom_em_trecho", {"t0": 5.0, "t1": 8.0}, ctx)
    resumo, _ = rodar("zoom_em_trecho", {"limpar": True}, ctx)
    assert ctx.p["auto"]["zoom_trechos"] == []
    assert "1 zoom" in resumo


# ============================== zoom_em_trecho: chega ao ffmpeg, no tempo ==
def test_expressao_zoom_vazia_quando_nao_ha_zoom():
    assert motor.expressao_zoom(projeto_base(), None) == ""


def test_expressao_zoom_usa_o_tempo_da_saida_e_nao_o_da_fonte():
    """O erro que isto trava.

    O `select`/`setpts` do corte roda ANTES do zoompan, entao o `it` que o
    filtro ve e o tempo do video JA CORTADO. Um zoom pedido para 16,08s da
    fonte, com os primeiros 14s em grande parte cortados, cai em outro lugar
    se ninguem converter.
    """
    p = projeto_base()
    p["auto"]["zoom_trechos"] = [{"t0": 16.0, "t1": 17.0,
                                  "intensidade": 1.12}]
    blocos = [[0.0, 3.0], [14.0, 20.0]]      # 16.0 da fonte = 5.0 da saida
    e = motor.expressao_zoom(p, blocos)
    assert "between(it,5.000,6.000)" in e
    assert "16.000" not in e


def test_expressao_zoom_sem_corte_e_identidade_no_tempo():
    p = projeto_base()
    p["auto"]["zoom_trechos"] = [{"t0": 16.0, "t1": 17.0, "intensidade": 1.12}]
    assert "between(it,16.000,17.000)" in motor.expressao_zoom(p, None)


def test_expressao_zoom_recorta_trecho_que_caiu_no_corte():
    """Metade do trecho foi cortada: a enfase vale na metade que sobrou."""
    p = projeto_base()
    p["auto"]["zoom_trechos"] = [{"t0": 10.0, "t1": 16.0, "intensidade": 1.2}]
    e = motor.expressao_zoom(p, [[0.0, 12.0]])
    assert "between(it,10.000,12.000)" in e


def test_expressao_zoom_soma_global_e_trecho_com_teto():
    p = projeto_base()
    p["auto"]["zoom_dinamico"] = True
    p["auto"]["zoom_intensidade"] = 1.3
    p["auto"]["zoom_trechos"] = [{"t0": 2.0, "t1": 4.0, "intensidade": 1.3}]
    e = motor.expressao_zoom(p, None)
    assert e.startswith("min(1+") and e.endswith(",1.45)")
    assert "between(it,2.000,4.000)" in e


def test_expressao_zoom_ignora_lixo_sem_derrubar():
    p = projeto_base()
    p["auto"]["zoom_trechos"] = [
        "nao sou dicionario",
        {"t0": None, "t1": 3.0},
        {"t0": 1.0, "t1": 1.01},             # curto demais
        {"t0": 1.0, "t1": 3.0, "intensidade": 1.0},   # zoom de zero
        {"t0": 5.0, "t1": 7.0, "intensidade": 1.1},   # este vale
    ]
    e = motor.expressao_zoom(p, None)
    assert e.count("between(") == 1 and "between(it,5.000,7.000)" in e


def test_filtro_do_render_leva_o_zoom_por_trecho():
    """A expressao tem de chegar ao filter_complex, nao parar no caminho."""
    p = projeto_base()
    p["auto"]["zoom_trechos"] = [{"t0": 2.0, "t1": 4.0, "intensidade": 1.12}]
    vf, _ = motor.construir_filtros(p, {}, None, None, None, 1080, 1920)
    assert "zoompan" in vf and "between(it,2.000,4.000)" in vf


# ================================================== destacar_palavra =======
def test_destacar_palavra_marca_a_palavra(ctx):
    resumo, _ = rodar("destacar_palavra", {"indice": 6}, ctx)
    assert ctx.palavras[6]["destaque"] is True
    assert "importante" in resumo and "0:16" in resumo


def test_destacar_palavra_desliga(ctx):
    rodar("destacar_palavra", {"indice": 6}, ctx)
    rodar("destacar_palavra", {"indice": 6, "ligado": False}, ctx)
    assert "destaque" not in ctx.palavras[6]


def test_destacar_palavra_fora_da_transcricao_explica(ctx):
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("destacar_palavra", {"indice": 999}, ctx)
    assert "ler_transcricao" in str(e.value)


def test_ler_transcricao_mostra_a_marca_para_a_ia(ctx):
    rodar("destacar_palavra", {"indice": 6}, ctx)
    lista = json.loads(rodar("ler_transcricao", {}, ctx)[0])
    assert lista[6]["destacada"] is True
    assert "destacada" not in lista[0], "palavra sem marca nao gasta token"


def test_destaque_manual_vale_sozinho_no_ass():
    """Sem isto o chat gravava a marca e a tela nao mudava nada.

    O destaque automatico depende de `destaque_chave`; o manual nao pode
    depender dele, senao a ferramenta seria um botao falso.
    """
    assert caption_styles.reforco_destaque(
        {"text": "importante", "destaque": True}, {"destaque_chave": False}) == 12
    assert caption_styles.reforco_destaque(
        {"text": "prazo"}, {"destaque_chave": True}) == 4
    assert caption_styles.reforco_destaque(
        {"text": "prazo"}, {"destaque_chave": False}) == 0
    assert caption_styles.reforco_destaque(
        {"text": "batata"}, {"destaque_chave": True}) == 0


# ========================================================= desfazer ========
def test_desfazer_volta_o_corte(ctx):
    rodar("remover_trecho", {"t0": 8.6, "t1": 11.0}, ctx)
    assert len(ctx.p["cortes"]) == 2
    resumo, _ = rodar("desfazer", {}, ctx)
    assert ctx.p["cortes"] == []
    assert "cortes" in resumo and "0:23" in resumo


def test_desfazer_volta_um_passo_por_chamada(ctx):
    rodar("aplicar_estilo_legenda", {"estilo": sorted(
        __import__("ia_edicao").estilos_validos())[0]}, ctx)
    rodar("remover_trecho", {"t0": 8.6, "t1": 11.0}, ctx)
    estilo = ctx.p["legenda"]["estilo"]

    rodar("desfazer", {}, ctx)
    assert ctx.p["cortes"] == []
    assert ctx.p["legenda"]["estilo"] == estilo, "desfez dois de uma vez"

    rodar("desfazer", {}, ctx)
    assert ctx.p["legenda"]["estilo"] is None


def test_desfazer_sem_nada_guardado_explica(ctx):
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("desfazer", {}, ctx)
    assert "Ctrl+Z" in str(e.value)


def test_desfazer_no_fim_da_pilha_explica(ctx):
    rodar("remover_trecho", {"t0": 8.6, "t1": 11.0}, ctx)
    rodar("desfazer", {}, ctx)
    with pytest.raises(ferramentas.ErroFerramenta) as e:
        rodar("desfazer", {}, ctx)
    assert "mais antigo" in str(e.value)


def test_desfazer_alcanca_mudanca_feita_no_navegador(ctx):
    """manter_trechos roda no navegador e grava sem passar por aqui.

    O topo da pilha ja e o estado anterior a ela, entao desfazer para ali --
    e NAO volta dois passos, desfazendo tambem o que o chat fez antes.
    """
    rodar("aplicar_estilo_legenda", {"estilo": sorted(
        __import__("ia_edicao").estilos_validos())[0]}, ctx)
    estilo = ctx.p["legenda"]["estilo"]
    ctx.p["cortes"] = [{"id": "nav0", "inicio": 0.0, "fim": 9.0,
                        "ativo": True}]          # o navegador cortou

    rodar("desfazer", {}, ctx)
    assert ctx.p["cortes"] == []
    assert ctx.p["legenda"]["estilo"] == estilo


def test_leitura_nao_empilha_estado(ctx):
    """Se `ler_timeline` empilhasse, o desfazer pularia a mudanca do
    navegador e voltaria dois passos."""
    rodar("remover_trecho", {"t0": 8.6, "t1": 11.0}, ctx)
    antes = len(ferramentas._ler_pilha(ctx.como_dict()))
    rodar("ler_timeline", {}, ctx)
    rodar("ler_transcricao", {}, ctx)
    assert len(ferramentas._ler_pilha(ctx.como_dict())) == antes


def test_pilha_nao_cresce_sem_limite(ctx):
    for i in range(ferramentas.PILHA_DESFAZER + 10):
        rodar("configurar_zoom", {"ligado": bool(i % 2)}, ctx)
    assert len(ferramentas._ler_pilha(ctx.como_dict())) \
        <= ferramentas.PILHA_DESFAZER


def test_sem_pasta_no_contexto_o_desfazer_nao_derruba_a_edicao(ctx):
    """Contexto antigo, sem `pasta`: editar continua funcionando."""
    c = ctx.como_dict()
    c.pop("pasta")
    ferramentas.executar("configurar_zoom", {"ligado": True}, c)
    assert ctx.p["auto"]["zoom_dinamico"] is True
    with pytest.raises(ferramentas.ErroFerramenta):
        ferramentas.executar("desfazer", {}, c)


# ======================================================= catalogo ==========
def test_catalogo_nao_promete_o_que_nao_existe():
    nomes = {f["nome"] for f in ferramentas.catalogo()}
    assert {"zoom_em_trecho", "remover_trecho", "destacar_palavra",
            "desfazer"} <= nomes
    for proibido in ("iluminacao", "musica", "kit_marca", "trilha"):
        assert proibido not in nomes


def test_toda_ferramenta_do_catalogo_tem_execucao():
    """Ferramenta declarada e ferramenta que o modelo CHAMA.

    Uma entrada no catalogo sem braco no `executar` devolve
    "nao e executada no backend" -- a IA diz que editou e nada acontece.
    """
    import inspect
    corpo = inspect.getsource(ferramentas._executar)
    for f in ferramentas.catalogo():
        if f["onde"] != "backend":
            continue
        assert ('"%s"' % f["nome"]) in corpo, f["nome"]


def test_prompt_do_chat_manda_perguntar_e_dar_os_tempos():
    import prompt
    s = prompt.SISTEMA_CHAT
    # 12/10/2026: pergunta so quando for ambiguo de verdade; "corta os
    # silencios" e intensidade normal sem perguntar (cortes invisiveis)
    assert "PERGUNTE SÓ QUANDO FOR AMBÍGUO" in s
    assert "intensidade normal" in s and "sem perguntar" in s
    assert "CONVERSA E EDIÇÃO SÃO COISAS DIFERENTES" in s
    assert 'ajustar_camada(id="marca"' in s, "o @ muda de estilo e cor pelo chat"
    assert "m:ss" in s
    for proibido in ("iluminação", "música de fundo", "kit da marca"):
        assert proibido in s, "o prompt tem de continuar negando %s" % proibido
    assert "zoom em um trecho" not in s, \
        "zoom por trecho existe agora; o prompt nao pode negar"


def test_aplicar_estilo_legenda_aceita_tamanho(ctx):
    """'deixa a legenda amarela e MAIOR': a IA respondia que nao havia ajuste
    de tamanho. Havia -- faltava a ferramenta expor."""
    resumo, patch = rodar(
        "aplicar_estilo_legenda",
        {"estilo": "02-reels-amarelo", "cor_destaque": "FFD400", "tamanho": 104},
        ctx)
    assert patch["legenda"]["ajustes"]["tamanho"] == 104
    assert ctx.p["legenda"]["ajustes"]["tamanho"] == 104
    assert "104 px" in resumo
    # fora da faixa nao passa calado nem estoura: cai no limite
    _, patch = rodar("aplicar_estilo_legenda",
                     {"estilo": "02-reels-amarelo", "tamanho": 999}, ctx)
    assert patch["legenda"]["ajustes"]["tamanho"] == 200


def test_desfazer_volta_a_rodada_inteira(ctx):
    """'faz um zoom na palavra importante' virou 4 zoom_em_trecho numa
    rodada. 'desfaz o ultimo' desfazia so o quarto; o Ctrl+Z da tela
    desfazia os quatro. Visto na passada manual de 09/10/2026."""
    d = ctx.como_dict()
    d["rodada"] = "r1"
    for t0 in (2.0, 6.0, 10.0, 14.0):
        ferramentas.executar("zoom_em_trecho",
                             {"t0": t0, "t1": t0 + 0.8, "intensidade": 1.18}, d)
    assert len(ctx.p["auto"]["zoom_trechos"]) == 4
    d["rodada"] = "r2"
    resumo, patch = ferramentas.executar("desfazer", {}, d)
    assert not (ctx.p.get("auto") or {}).get("zoom_trechos"), (
        "desfez so a ultima ferramenta, nao a rodada")
    assert "auto" in resumo


def test_desfazer_duas_rodadas_e_dois_passos(ctx):
    d = ctx.como_dict()
    d["rodada"] = "r1"
    ferramentas.executar("definir_formato", {"formato": "1:1"}, d)
    d["rodada"] = "r2"
    ferramentas.executar("zoom_em_trecho", {"t0": 2.0, "t1": 3.0}, d)
    ferramentas.executar("zoom_em_trecho", {"t0": 5.0, "t1": 6.0}, d)
    d["rodada"] = "r3"
    ferramentas.executar("desfazer", {}, d)
    assert ctx.p["formato"] == "1:1"               # r1 ficou
    assert not ctx.p["auto"].get("zoom_trechos")   # r2 saiu inteira
    ferramentas.executar("desfazer", {}, d)
    assert ctx.p["formato"] == "9:16"              # agora r1 saiu


def test_pilha_antiga_sem_rodada_continua_funcionando(ctx):
    """chat_desfazer.json dos projetos ja existentes guarda estados crus."""
    import json as _json
    d = ctx.como_dict()
    antes = ferramentas._estado(ctx.p)
    (ctx.pasta / "chat_desfazer.json").write_text(
        _json.dumps({"estados": [antes]}), encoding="utf-8")
    ctx.p["formato"] = "1:1"
    ferramentas.executar("desfazer", {}, d)
    assert ctx.p["formato"] == "9:16"


def test_desfazer_rodada_que_comecou_no_fim_da_anterior(ctx):
    """O 'antes' da rodada 2 e igual ao 'depois' da rodada 1 e nao entra de
    novo na pilha. Mesmo assim, desfazer a rodada 2 tem de voltar ao que
    havia ANTES dela, nao ao estado depois da primeira ferramenta dela."""
    d = ctx.como_dict()
    d["rodada"] = "r1"
    ferramentas.executar("definir_formato", {"formato": "1:1"}, d)
    d["rodada"] = "r2"
    for t0 in (2.0, 6.0, 10.0):
        ferramentas.executar("zoom_em_trecho", {"t0": t0, "t1": t0 + 0.8}, d)
    d["rodada"] = "r3"
    ferramentas.executar("desfazer", {}, d)
    assert not ctx.p["auto"].get("zoom_trechos")
    assert ctx.p["formato"] == "1:1"


def test_exportar_entre_a_rodada_e_o_desfazer_nao_atrapalha(ctx):
    """Visto ao vivo: export grava `ultimo_render`; o desfazer achava que a
    ultima mudanca viera de fora e desfazia o registro do render."""
    d = ctx.como_dict()
    d["rodada"] = "r1"
    ferramentas.executar("zoom_em_trecho", {"t0": 2.0, "t1": 3.0}, d)
    ferramentas.executar("zoom_em_trecho", {"t0": 5.0, "t1": 6.0}, d)
    ctx.p["ultimo_render"] = {"em": "2026-10-09T20:01:00", "arquivo": "final.mp4"}
    ctx.p["render"] = {"qualidade": "media", "fps": None, "hardware": "auto"}
    d["rodada"] = "r2"
    resumo, _ = ferramentas.executar("desfazer", {}, d)
    assert not ctx.p["auto"].get("zoom_trechos"), resumo
    assert ctx.p["ultimo_render"]["arquivo"] == "final.mp4"   # nao e edicao


def test_desfazer_sobrevive_a_regravacao_da_tela(ctx):
    """Ao vivo: a tela regrava o projeto depois da rodada e o JSON deixa de
    bater com o topo da pilha. O desfazer concluia "mudanca de fora",
    devolvia o topo e nao desfazia nada. Visto em 09/10/2026."""
    d = ctx.como_dict()
    d["rodada"] = "r1"
    ferramentas.executar("zoom_em_trecho", {"t0": 2.0, "t1": 3.0}, d)
    ferramentas.executar("adicionar_elemento",
                         {"icone": "clock", "t0": 2.0, "t1": 3.0}, d)
    # a tela regrava: normaliza um campo do elemento e muda o formato
    ctx.p["elementos"][-1]["x"] = 0.5001
    ctx.p["formato"] = "1:1"
    d["rodada"] = "r2"
    resumo, _ = ferramentas.executar("desfazer", {}, d)
    assert not ctx.p["auto"].get("zoom_trechos"), resumo
    assert not ctx.p["elementos"], resumo
    assert ctx.p["formato"] == "1:1", "edicao do mouse em campo nao tocado sumiu"


def test_editar_automaticamente_sem_transcricao_dispara_o_fazer_tudo(ctx):
    """Na instalacao da cliente (10/10/2026): "Ainda nao ha transcricao deste
    video. Rode a transcricao antes" -- contra a definicao do produto. Agora a
    propria ferramenta dispara a transcricao + edicao como tarefa."""
    ctx.palavras = []
    resumo, patch = rodar("editar_automaticamente", {}, ctx)
    assert ctx.tarefas == [("fazer_tudo", {})]
    assert "fazer_tudo" in resumo and patch == {}
