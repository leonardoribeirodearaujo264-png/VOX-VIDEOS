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
TETO_PADRAO_USD = 2.00
DOLAR_EM_REAL = 5.5           # so para mostrar; a cobranca e em dolar


def tokens_aprox(texto: str) -> int:
    # ~3,5 caracteres por token em portugues; medido com count_tokens em
    # transcricoes do proprio produto (D-longo: 22 254 chars -> 6,2-7,9k)
    return max(1, int(len(texto or "") / 3.5))


def estimar(palavras: list[dict], pedido: str = "", turnos: int = 8) -> dict:
    """Estimativa GROSSEIRA e declarada como tal.

    Cada turno reenvia o contexto inteiro (sistema + catalogo + transcricao
    + historico), entao a entrada cresce com o numero de turnos. O cache de
    prompt costuma cortar isso por 3-5x, mas a estimativa nao conta com
    ele: melhor errar para cima.
    """
    base = 9000                                # sistema + catalogo de ferramentas
    transcricao = tokens_aprox(" ".join(w.get("text") or "" for w in palavras))
    # Video longo: o agente chama um ajudante por trecho de ~7 min e da mais
    # voltas. Medido em 10/10/2026 num video de 30 min: 30 turnos e
    # US$ 2,14 contra 8 turnos previstos (US$ 0,66). Acima de 10 min a
    # conta cresce 6 turnos por trecho de 7 min.
    dur = max((float(w.get("end") or 0) for w in palavras), default=0.0)
    if dur > 600:
        turnos = turnos + 6 * int((dur - 600) // 420 + 1)
    entrada_por_turno = base + transcricao + tokens_aprox(pedido) + 1500
    saida_por_turno = 700
    pi, po = PRECOS[MODELO_PRINCIPAL]
    sem_cache = round((entrada_por_turno * turnos * pi + saida_por_turno * turnos * po) / 1e6, 3)
    com_cache = round(sem_cache / 4.0, 3)
    return {"minimo_usd": com_cache, "maximo_usd": sem_cache,
            "minimo_brl": round(com_cache * DOLAR_EM_REAL, 2),
            "maximo_brl": round(sem_cache * DOLAR_EM_REAL, 2),
            "tokens_transcricao": transcricao, "turnos": turnos,
            "modelo": MODELO_PRINCIPAL, "teto_usd": TETO_PADRAO_USD,
            "aviso": "estimativa; o valor real aparece no fim da rodada e no "
                     "contador de Configuracao"}


def registrar(arquivo: Path, resultado) -> dict:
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
        "custo": resultado.total_cost_usd,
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
