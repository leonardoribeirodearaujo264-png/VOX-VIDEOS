"""Depois de cada mudanca visual, um quadro do video no chat.

A pessoa pediu "aumenta o card" e precisa VER o resultado sem rolar o
preview ate o instante certo. Aqui, depois de cada ferramenta que muda o
que aparece na tela, um quadro composto (o mesmo compositor da exportacao,
`app.quadro_composto`) e gerado no instante da camada mexida, guardado em
<projeto>/agente/quadros/ e emitido como evento `quadro` para o chat.

Roda numa thread, DEPOIS de a ferramenta responder: o agente nao espera.
Motion que ainda esta na fila do Remotion e esperado (ate `ESPERA_MOTION_S`)
antes de compor, senao o quadro sairia sem o elemento que a pessoa pediu.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

VISUAIS = frozenset((
    "adicionar_motion", "ajustar_camada", "apagar_camada", "duplicar_camada", "limpar_camadas",
    "trocar_cenario", "trocar_fundo", "aplicar_marca_dagua", "aplicar_estilo_legenda",
    "editar_texto_legenda", "destacar_palavra", "adicionar_elemento", "remover_elemento",
    "remover_motion", "aplicar_modelo", "definir_formato", "zoom_em_trecho", "trecho_preto_e_branco",
    "inserir_imagem", "cartao_manchete", "inserir_elemento_3d", "editar_automaticamente",
))
ESPERA_MOTION_S = 90.0
LARGURA = 540
registro = logging.getLogger("vox.agente.quadro")
_contador = {"n": 0}


def instante(nome: str, args: dict, patch: dict, projeto: dict, cursor: float) -> float:
    """Onde olhar: o meio da camada mexida; senao o instante pedido; senao o cursor."""
    dur = float(((projeto or {}).get("video") or {}).get("duracao") or 0)
    a = args or {}
    for chave in ("motion", "elementos", "elementos3d"):
        lista = (patch or {}).get(chave)
        if isinstance(lista, list) and lista:
            alvo = None
            if a.get("id"):
                alvo = next((x for x in lista if isinstance(x, dict) and x.get("id") == a["id"]), None)
            alvo = alvo or lista[-1]
            if isinstance(alvo, dict) and alvo.get("t1") is not None:
                return (float(alvo.get("t0") or 0) + float(alvo["t1"])) / 2.0
    if isinstance(a.get("t"), (int, float)):
        return float(a["t"])
    if isinstance(a.get("t0"), (int, float)) and isinstance(a.get("t1"), (int, float)):
        return (float(a["t0"]) + float(a["t1"])) / 2.0
    t = float(cursor or 0)
    if dur and t >= dur:
        t = max(0.0, dur / 2.0)
    return t


def _esperar_motion(ctx: dict, t: float) -> None:
    import ferramentas
    fim = time.time() + ESPERA_MOTION_S
    while time.time() < fim:
        pend = ferramentas._esperar_motion_em(ctx["projeto"](), t, ctx, limite_s=min(30.0, fim - time.time()))
        if not pend:
            return
    registro.info("quadro em %.1fs: motion ainda na fila, compondo sem ele", t)


def gerar(ctx: dict, pasta: Path, nome: str, args: dict, patch: dict, cursor: float, emitir) -> None:
    """Em thread: compoe o quadro e emite {tipo: quadro, url, t, ferramenta}."""
    if nome not in VISUAIS or not ctx.get("quadro") or not ctx.get("pid"):
        return
    t = instante(nome, args, patch, ctx["projeto"](), cursor)

    def trabalho():
        try:
            if nome in ("adicionar_motion", "ajustar_camada", "duplicar_camada", "cartao_manchete",
                        "aplicar_modelo", "editar_automaticamente"):
                _esperar_motion(ctx, t)
            png = Path(ctx["quadro"](t))
            from PIL import Image
            pasta_q = Path(pasta) / "agente" / "quadros"
            pasta_q.mkdir(parents=True, exist_ok=True)
            _contador["n"] += 1
            saida = pasta_q / ("q_%s_%03d.jpg" % (time.strftime("%H%M%S"), _contador["n"]))
            with Image.open(png) as im:
                im = im.convert("RGB")
                if im.width > LARGURA:
                    im = im.resize((LARGURA, max(1, round(im.height * LARGURA / im.width))))
                im.save(saida, "JPEG", quality=82)
            emitir({"tipo": "quadro", "ferramenta": nome, "t": round(t, 2),
                    "url": "/api/projetos/%s/agente/quadro/%s" % (ctx["pid"], saida.name)})
        except Exception as e:  # noqa: BLE001 -- a miniatura nunca derruba a rodada; fica no log
            registro.warning("quadro depois de %s em %.1fs falhou: %s", nome, t, e)

    threading.Thread(target=trabalho, daemon=True, name="agente-quadro").start()
