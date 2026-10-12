"""Quanto uma rodada do agente custa: estimativa antes, medido depois.

Precos por milhao de tokens (dolar), da tabela publica da API em
out/2026. Se mudarem, muda aqui -- e a tela diz que e estimativa.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

PRECOS = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
MODELO_PRINCIPAL = "claude-opus-5-5"
MODELO_PESQUISA = "claude-sonnet-5-5"
TETO_PADRAO_USD = 3.00           # a edicao automatica medida custou ~0,76
DOLAR_EM_REAL = 5.5           # so para mostrar; a cobranca e em dolar


# Medido em 12/10/2026 (agente independente, claude-opus-5-5, i5-3470):
#   edicao automatica de 35 s ......... US$ 0,76 (33 turnos, 17 min)
#   edicao automatica de 5 min ........ US$ 0,75 (15 min; o agente escolheu 1 de 9 gravacoes)
#   ajustes pelo chat ................. US$ 0,41 a 0,49 (inclusive "volta para a anterior")
# O custo e dominado pelo contexto (skills, guia, conversa), nao pela duracao.
EDICAO_USD = (0.60, 1.20)
AJUSTE_USD = (0.30, 0.70)
PALAVRAS_AUTOMATICO = ("automatic", "edita esse", "edita o video", "edita o vídeo", "edicao completa",
                       "edição completa", "do zero")


def estimar(palavras: list[dict], pedido: str = "", tem_versao: bool = False) -> dict:
    """Faixa medida, declarada como estimativa. Primeira edicao (ou pedido de
    edicao completa) custa a faixa de edicao; com versao entregue, a de ajuste.
    Video longo (acima de 10 min) soma 15% a cada 10 min a mais de fala."""
    p = (pedido or "").lower()
    completa = (not tem_versao) or any(k in p for k in PALAVRAS_AUTOMATICO)
    lo, hi = EDICAO_USD if completa else AJUSTE_USD
    dur = max((float(w.get("end") or 0) for w in palavras), default=0.0)
    if dur > 600:
        fator = 1 + 0.15 * ((dur - 600) / 600.0)
        lo, hi = lo * fator, hi * fator
    lo, hi = round(lo, 2), round(hi, 2)
    return {"minimo_usd": lo, "maximo_usd": hi,
            "minimo_brl": round(lo * DOLAR_EM_REAL, 2), "maximo_brl": round(hi * DOLAR_EM_REAL, 2),
            "tipo": "edicao" if completa else "ajuste",
            "modelo": MODELO_PRINCIPAL, "teto_usd": TETO_PADRAO_USD,
            "aviso": "estimativa pelos custos medidos; o valor real aparece no fim da rodada e no "
                     "contador de Configuração"}


def registrar(arquivo: Path, resultado, custo: float | None = None) -> dict:
    """Grava o custo medido (ResultMessage do SDK) no mesmo registro do chat,
    para o contador de Configuracao somar tudo num lugar so."""
    uso = resultado.usage or {}
    linha = {
        "em": datetime.now().isoformat(timespec="seconds"),
        "modelo": "agente/" + MODELO_PRINCIPAL,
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
