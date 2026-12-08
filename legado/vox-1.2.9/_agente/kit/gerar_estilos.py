"""Gera _agente/estilos/<modelo>.md a partir de presets/modelos/*.json.

Os modelos prontos do app viram GUIAS DE ESTILO em texto para o agente:
cores, fontes, ritmo, legenda e regras -- referencia, nao automacao. O
agente le com `vox modelos NOME` e decide como aplicar com o kit.

    python _agente/kit/gerar_estilos.py      (roda no empacotamento e nos testes)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MODELOS = RAIZ / "presets" / "modelos"
DESTINO = RAIZ / "_agente" / "estilos"


def _cor(c) -> str:
    c = str(c or "").strip().lstrip("#")
    return "#" + c.upper() if c else "-"


def guia(nome: str, m: dict) -> str:
    leg = m.get("legenda") or {}
    aj = leg.get("ajustes") or {}
    tema = m.get("tema") or {}
    auto = m.get("auto") or {}
    cad = m.get("cadencia") or {}
    mp = m.get("motion_padrao") or {}
    fundo = m.get("fundo") or {}
    td = m.get("tela_dividida") or {}
    marca = m.get("marca") or {}
    L = ["# %s" % (m.get("nome") or nome), "", m.get("descricao") or "", "",
         "## Paleta e tipografia",
         "- texto: %s; destaque: %s; fonte: %s" % (_cor(tema.get("cor")), _cor(tema.get("cor_destaque")),
                                                  tema.get("fonte") or "-"),
         "- @ (marca): %s, %s, opacidade %s" % (marca.get("estilo") or "-", _cor(marca.get("cor")),
                                                marca.get("opacidade", "-")),
         "",
         "## Legenda",
         "- estilo `%s`%s" % (leg.get("estilo") or "-",
                               (" com ajustes %s" % json.dumps(aj, ensure_ascii=False)) if aj else ""),
         "- no edicao.json: `\"legenda\": {\"estilo\": \"%s\", \"ajustes\": %s}`"
         % (leg.get("estilo") or "", json.dumps(aj, ensure_ascii=False)),
         "",
         "## Ritmo",
         "- cortes: %s%s" % ("silencios a partir de %.1f s" % float(auto.get("silencio_minimo") or 0.8)
                             if auto.get("remover_silencios") else "so o que atrapalha",
                             "" if not auto.get("zoom_dinamico") else
                             "; zoom lento %.2fx no video inteiro (`zoom.lento`)" % float(auto.get("zoom_intensidade") or 1.04)),
         "- um elemento grafico a cada ~%s s, no maximo %s ao mesmo tempo"
         % (cad.get("elementos_a_cada_s", "-"), cad.get("max_simultaneos", "-")),
         ""]
    if mp:
        L.append("## Motion (vox motion)")
        for tipo, props in mp.items():
            L.append("- `%s`: %s" % (tipo, json.dumps(props, ensure_ascii=False)))
        L.append("")
    if fundo.get("modo") and fundo.get("modo") != "nenhum":
        L += ["## Fundo", "- %s" % json.dumps(fundo, ensure_ascii=False), ""]
    if td:
        L += ["## Quando o card nao cabe acima da cabeca",
              "- o modelo usava tela dividida (faixa %s, %d%% da altura). No kit: reduza o card, "
              "use a variante lateral, ponha o card de tela cheia por 2-3 s, ou use a TELA DIVIDIDA (`divisoes` no "
              "edicao.json e `vox divisao`: a pessoa fica embaixo)." % (_cor(td.get("cor")),
                                                                                   int(100 * float(td.get("altura") or 0.4))),
              ""]
    if m.get("regras"):
        L += ["## Regras do modelo", m["regras"].replace(" (a ferramenta faz sozinha)", ""), ""]
    L += ["_Guia gerado de presets/modelos/%s.json. Referencia de estilo: adapte ao video._" % nome, ""]
    return "\n".join(L)


def gerar() -> list[Path]:
    DESTINO.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(MODELOS.glob("*.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        d = DESTINO / (f.stem + ".md")
        d.write_text(guia(f.stem, m), encoding="utf-8")
        out.append(d)
    return out


if __name__ == "__main__":
    for p in gerar():
        print(p.relative_to(RAIZ))
    sys.exit(0)
