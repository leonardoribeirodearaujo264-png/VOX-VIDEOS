"""Tres edicoes diferentes do mesmo video bruto.

A ideia: em vez de o usuario testar estilo por estilo, o app monta tres
edicoes COMPLETAS e distintas -- estilo de legenda, ritmo, zoom, tratamento de
audio e marca -- para ele ver as tres e escolher.

Uma decisao que importa: as versoes NAO renderizam tres MP4. Renderizar e a
parte cara (minutos por video nesta maquina) e seria desperdicio para duas das
tres. Cada versao e so um conjunto de ajustes; o preview mostra qualquer uma
instantaneamente, porque ele le o projeto, e so a escolhida vira arquivo.

As tres sao propositalmente opostas entre si. Tres variacoes do mesmo visual
nao ajudariam ninguem a decidir.
"""

from __future__ import annotations


def montar(projeto: dict) -> list[dict]:
    """Devolve tres configuracoes, cada uma com nome, descricao e ajustes."""
    tem_audio = bool((projeto.get("video") or {}).get("tem_audio"))
    arroba = ((projeto.get("marca") or {}).get("arroba") or "").strip()

    def marca(estilo: str, pos: str, tam: int):
        # so liga a marca se o usuario ja tiver posto o @ dele
        return {"ativa": bool(arroba), "arroba": arroba, "estilo": estilo,
                "pos": pos, "tamanho": tam, "opacidade": 0.8}

    return [
        {
            "id": "impacto",
            "nome": "Impacto",
            "descricao": "Ritmo rápido, legenda grande em caixa alta, zoom "
                         "contínuo e silêncios cortados. Para prender nos "
                         "primeiros segundos.",
            "ajustes": {
                "legenda": {"estilo": "14-hormozi-pro", "ajustes": {}, "ativa": True},
                "auto": {"remover_silencios": tem_audio, "silencio_minimo": 0.45,
                         "silencio_margem": 0.10, "normalizar": tem_audio,
                         "reduzir_ruido": False, "melhorar_voz": tem_audio,
                         "zoom_dinamico": True, "zoom_intensidade": 1.09},
                "marca": marca("contorno", "sup-dir", 30),
            },
        },
        {
            "id": "editorial",
            "nome": "Editorial",
            "descricao": "Sem cortes, legenda discreta com a palavra-chave em "
                         "serif itálico. Plano parado. Para explicar com calma "
                         "e passar autoridade.",
            "ajustes": {
                "legenda": {"estilo": "17-editorial", "ajustes": {}, "ativa": True},
                "auto": {"remover_silencios": False, "normalizar": tem_audio,
                         "reduzir_ruido": tem_audio, "melhorar_voz": False,
                         "zoom_dinamico": False},
                "marca": marca("minimal", "sup-esq", 26),
            },
        },
        {
            "id": "social",
            "nome": "Social",
            "descricao": "Legenda gorda com bounce, pausas curtas cortadas e "
                         "zoom leve. O visual de Reels que mais circula.",
            "ajustes": {
                "legenda": {"estilo": "15-beasty", "ajustes": {}, "ativa": True},
                "auto": {"remover_silencios": tem_audio, "silencio_minimo": 0.7,
                         "silencio_margem": 0.18, "normalizar": tem_audio,
                         "reduzir_ruido": False, "melhorar_voz": tem_audio,
                         "zoom_dinamico": True, "zoom_intensidade": 1.05},
                "marca": marca("pilula", "sup-esq", 32),
            },
        },
    ]


def aplicar(projeto: dict, versao: dict) -> dict:
    """Funde os ajustes da versao no projeto, sem tocar no resto.

    Cortes, fundo, cenas e o arquivo de origem ficam como estao: a versao
    muda a EDICAO, nao o material.
    """
    for chave, valor in (versao.get("ajustes") or {}).items():
        if isinstance(valor, dict) and isinstance(projeto.get(chave), dict):
            projeto[chave].update(valor)
        else:
            projeto[chave] = valor
    projeto["versao"] = versao["id"]
    return projeto
