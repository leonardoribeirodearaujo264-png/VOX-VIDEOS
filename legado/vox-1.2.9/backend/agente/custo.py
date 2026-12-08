"""Quanto uma rodada do agente custa: estimativa antes, medido depois.

Precos por milhao de tokens (dolar), da tabela publica da API em
out/2026. Se mudarem, muda aqui -- e a tela diz que e estimativa.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

PRECOS = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
MODELO_PRINCIPAL = "claude-opus-5-5"
MODELO_PESQUISA = "claude-sonnet-5-5"
MODELO_AJUSTE = "claude-sonnet-5-5"   # ajuste simples (ver rotear)
TETO_PADRAO_USD = 3.00           # a edicao automatica medida custou ~0,76
DOLAR_EM_REAL = 5.5           # so para mostrar; a cobranca e em dolar


# Medido em 12/10/2026 (agente independente, claude-opus-5-5, i5-3470):
#   edicao automatica de 35 s ......... US$ 0,76 (33 turnos, 17 min)
#   edicao automatica de 5 min ........ US$ 0,75 (15 min; o agente escolheu 1 de 9 gravacoes)
#   ajustes pelo chat ................. US$ 0,41 a 0,49 (inclusive "volta para a anterior")
# O custo e dominado pelo contexto (skills, guia, conversa), nao pela duracao:
# cada ajuste retomava a conversa inteira (~150 mil tokens) no Opus e, com
# mais de 5 min entre rodadas, o cache ja tinha expirado (+70-85 mil escritos
# e +250-320 mil lidos por rodada). Por isso o roteamento abaixo.
EDICAO_USD = (0.60, 1.20)
CONVERSA_USD = (0.30, 0.70)      # pedido retomando a conversa inteira no Opus
# Ajuste simples (12/10/2026, conta feita com os tokens medidos): sessao NOVA
# com resumo (sem os ~150 mil tokens da conversa) e Sonnet. Sessao nova medida
# no Opus: 6 turnos, ~63-74 mil lidos do cache, ~15-25 mil escritos, ~1,6 mil
# de saida = US$ 0,12-0,17. No Sonnet (metade do preco): 74k x 0,20 + 25k x
# 2,50 + 1,6k x 10 (por milhao) = 0,015 + 0,063 + 0,016 = ~US$ 0,09.
AJUSTE_USD = (0.05, 0.15)
PALAVRAS_AUTOMATICO = ("automatic", "edita esse", "edita o video", "edita o vídeo", "edicao completa",
                       "edição completa", "do zero")


# ============================================================ roteamento ===
# O que PESA (fica no Opus, conversa retomada): edicao do zero, pesquisa,
# noticia, internet, fundo/cenario, cortes, perguntas e qualquer coisa que
# nao seja claramente um ajuste de aparencia.
_PESADO = ("automatic", "do zero", "edita esse", "edita o video", "edicao completa", "refaz", "refazer",
           "pesquis", "noticia", "manchete", "internet", "site", "link", "fonte da", "fundo", "cenario",
           "background", "corta", "cortar", "corte", "tira o trecho", "tirar o trecho", "remove o trecho",
           "nova versao do zero", "roteiro", "gancho", "musica", "trilha", "imagem", "foto", "logo",
           "por que", "porque", "o que voce", "voce sugeriu", "outra opcao", "explica")
# Ajuste simples: (alvo, acao). Precisa casar um alvo E uma acao.
_ALVOS = ("legenda", "card", "titulo", "texto", "letra", "fonte", "estilo", "versao", "posicao", "tarja")
_ACOES = ("sobe", "subir", "suba", "desce", "descer", "desca", "mais para cima", "mais pra cima",
          "mais para baixo", "mais pra baixo", "aumenta", "aumentar", "aumente", "diminui", "diminuir",
          "diminua", "maior", "menor", "tamanho", "cor", "amarel", "branc", "pret", "vermelh", "azul",
          "verde", "negrito", "troca", "trocar", "troque", "muda", "mudar", "mude", "posicao", "centraliz",
          "volta", "voltar", "volte", "desfaz", "desfazer", "anterior")


# Mudanca de ESTILO (legenda palavra por palavra, destaque, "usa o modelo X",
# "aplica o estilo X", "deixa a legenda igual a essa" com print) e ajuste
# barato: so a legenda/elementos mudam e o montar reaproveita o video sem
# legenda. Vai para a rota leve, a menos que o mesmo pedido peca pesquisa,
# noticia, internet, fundo ou cortes novos.
_ESTILO_SINAIS = ("palavra por palavra", "destaque", "modelo", "estilo", "igual a essa", "igual essa",
                  "igual a esta", "igual esta", "igual a da", "igual ao da", "igual da", "igual a imagem",
                  "igual ao print", "igual a foto", "igual na imagem", "parecida com", "parecido com",
                  "mesma legenda", "mesma fonte", "contorno", "maiuscul", "caixa alta")
_ESTILO_PESADO = ("pesquis", "noticia", "manchete", "internet", "site", "link", "http", "www", "fundo", "cenario",
                  "background", "corta", "cortar", "corte", "trecho", "do zero", "automatic", "edita esse",
                  "edita o video", "edicao completa", "roteiro", "gancho", "musica", "trilha", "por que",
                  "porque", "explica", "o que voce", "outra opcao")
# o NOME do modelo/estilo nao conta como pedido (ex.: "usa o modelo Noticia Urgente")
_NOME_DO_ESTILO = re.compile(r"\b(modelo|estilo)\s+(?:d[aoe]s?\s+)?[\"'“]?((?:(?!\b(?:e|com|mas|pesquis\w*)\b)\S+\s*){1,3})")


def _so_estilo(p: str) -> bool:
    if not any(k in p for k in _ESTILO_SINAIS):
        return False
    resto = _NOME_DO_ESTILO.sub(" ", p)
    return not any(k in resto for k in _ESTILO_PESADO)


def _normal(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def rotear(pedido: str, tem_versao: bool, modelo: str | None = None) -> dict:
    """Qual modelo e qual contexto uma rodada usa.

    `leve` = ajuste simples de aparencia ou voltar versao, com versao ja
    entregue: Sonnet e sessao NOVA com resumo (sem retomar a conversa longa).
    Haiku fica de fora: e 20x mais barato, mas o ajuste ainda edita JSON/
    scripts, renderiza e confere quadros -- um erro dele custa outra rodada.
    Todo o resto (primeira edicao, pesquisa, fundo, cortes, perguntas,
    pedido ambiguo ou longo) fica no Opus, retomando a conversa.
    Se a tela mandar `modelo`, ele vale (o contexto continua pela regra)."""
    p = _normal(pedido)
    leve, motivo = False, "edicao ou pedido aberto"
    if not tem_versao:
        motivo = "primeira edicao"
    elif len(p) > 160 or p.count(".") + p.count("?") + p.count(" e depois ") > 2:
        motivo = "pedido longo"
    elif _so_estilo(p):
        leve, motivo = True, "mudanca de estilo"
    elif any(k in p for k in _PESADO) or "?" in p:
        motivo = "pedido que pede raciocinio ou pesquisa"
    elif re.search(r"\b(volta|voltar|volte|desfaz|desfazer)\b", p) and (
            "versao" in p or "anterior" in p or "como estava" in p or re.search(r"\bv\d+\b", p)):
        leve, motivo = True, "voltar versao"
    elif any(a in p for a in _ALVOS) and any(a in p for a in _ACOES):
        leve, motivo = True, "ajuste simples"
    escolhido = modelo or (MODELO_AJUSTE if leve else MODELO_PRINCIPAL)
    return {"modelo": escolhido, "leve": leve, "motivo": motivo}


def estimar(palavras: list[dict], pedido: str = "", tem_versao: bool = False) -> dict:
    """Faixa medida, declarada como estimativa. Primeira edicao (ou pedido de
    edicao completa) custa a faixa de edicao; ajuste simples (rotear -> leve),
    a de ajuste no Sonnet; o resto, a de conversa no Opus.
    Video longo (acima de 10 min) soma 15% a cada 10 min a mais de fala."""
    p = (pedido or "").lower()
    completa = (not tem_versao) or any(k in p for k in PALAVRAS_AUTOMATICO)
    rota = rotear(pedido, tem_versao)
    if completa:
        (lo, hi), tipo, modelo = EDICAO_USD, "edicao", MODELO_PRINCIPAL
    elif rota["leve"]:
        (lo, hi), tipo, modelo = AJUSTE_USD, "ajuste", rota["modelo"]
    else:
        (lo, hi), tipo, modelo = CONVERSA_USD, "conversa", rota["modelo"]
    dur = max((float(w.get("end") or 0) for w in palavras), default=0.0)
    if dur > 600:
        fator = 1 + 0.15 * ((dur - 600) / 600.0)
        lo, hi = lo * fator, hi * fator
    lo, hi = round(lo, 2), round(hi, 2)
    return {"minimo_usd": lo, "maximo_usd": hi,
            "minimo_brl": round(lo * DOLAR_EM_REAL, 2), "maximo_brl": round(hi * DOLAR_EM_REAL, 2),
            "tipo": tipo, "modelo": modelo, "teto_usd": TETO_PADRAO_USD,
            "aviso": "estimativa pelos custos medidos; o valor real aparece no fim da rodada e no "
                     "contador de Configuração"}


def registrar(arquivo: Path, resultado, custo: float | None = None, modelo: str | None = None) -> dict:
    """Grava o custo medido (ResultMessage do SDK) no mesmo registro do chat,
    para o contador de Configuracao somar tudo num lugar so."""
    uso = resultado.usage or {}
    linha = {
        "em": datetime.now().isoformat(timespec="seconds"),
        "modelo": "agente/" + (modelo or MODELO_PRINCIPAL),
        "tokens_entrada": int(uso.get("input_tokens") or 0)
                          + int(uso.get("cache_read_input_tokens") or 0)
                          + int(uso.get("cache_creation_input_tokens") or 0),
        "tokens_saida": int(uso.get("output_tokens") or 0),
        "segundos": round((resultado.duration_ms or 0) / 1000.0, 1),
        # `custo` = so desta rodada (o SDK acumula na conversa retomada)
        "custo": resultado.total_cost_usd if custo is None else custo,
        "custo_acumulado_conversa": resultado.total_cost_usd,
        "turnos": resultado.num_turns,
        "por_modelo": resultado.model_usage or {},
    }
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        with arquivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass
    return linha
