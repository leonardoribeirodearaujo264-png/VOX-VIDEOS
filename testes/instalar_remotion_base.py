"""Instalacao LIMPA do Remotion numa base de teste (aceitacao da Etapa 4).

    python testes/instalar_remotion_base.py [pasta_da_base]

Nao e coletado pelo pytest (baixa ~220 MB de verdade). Aponta VOX_DIR_BASE
para a base dada (padrao _tmp/base_etapa4), aceita os termos como a tela de
primeira abertura faz, roda a tarefa de instalacao ate o fim imprimindo as
etapas, e no fim imprime `remotion.estado()` e o tamanho em disco -- o
mesmo caminho que o cliente percorre no primeiro uso.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASE = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "_tmp" / "base_etapa4"


def tamanho_mb(p: Path) -> float:
    return round(sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1048576, 1) if p.exists() else 0.0


def main() -> None:
    (BASE / "Config").mkdir(parents=True, exist_ok=True)
    os.environ["VOX_DIR_BASE"] = str(BASE)
    sys.path.insert(0, str(RAIZ / "backend")); sys.path.insert(0, str(RAIZ / "motor"))
    import remotion  # noqa: E402
    import tarefas  # noqa: E402
    e0 = remotion.estado()
    print("antes: instalado=%s pronto=%s bloqueio=%r" % (e0["instalado"], e0["pronto"], e0.get("bloqueio")), flush=True)
    inicio = time.time()
    t = remotion.instalar(True)
    ultimo = None
    while True:
        v = tarefas.ver(t["id"]) or {}
        chave = (v.get("estado"), v.get("etapa"), v.get("mensagem"))
        if chave != ultimo:
            print("  %5.0fs  %-8s etapa %s  %s" % (time.time() - inicio, v.get("estado"), v.get("etapa"), v.get("mensagem") or ""), flush=True)
            ultimo = chave
        if v.get("estado") in ("ok", "erro", "cancelada"):
            break
        time.sleep(1.0)
    e1 = remotion.estado()
    print("depois: instalado=%s pronto=%s bloqueio=%r tempo=%.0fs" % (
        e1["instalado"], e1["pronto"], e1.get("bloqueio"), time.time() - inicio), flush=True)
    print("tamanho da pasta Remotion: %.0f MB" % tamanho_mb(remotion.pasta()), flush=True)
    print(json.dumps({k: e1.get(k) for k in ("faltam", "versao", "node", "tamanho_mb", "site_atualizado")}, ensure_ascii=False))
    if v.get("estado") != "ok":
        print("FALHOU:", json.dumps(v, ensure_ascii=False, default=str)[:800])
        sys.exit(1)


if __name__ == "__main__":
    main()
