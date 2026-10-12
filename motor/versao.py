"""A versao do produto, num lugar so.

Lida pelo instalador (nome do arquivo e metadados), pela tela de
configuracao e pela verificacao de atualizacao. Deixar a versao escrita em
tres lugares e como terminam os instaladores que dizem 1.0.2 e instalam
1.0.1.
"""

from __future__ import annotations

VERSAO = "1.2.2"

# Usado para comparar com a ultima release publicada. Segue
# MAIOR.MENOR.CORRECAO, sem sufixo: o comparador e numerico.
def como_tupla(v: str = VERSAO) -> tuple:
    partes = []
    for p in (v or "").strip().lstrip("vV").split("."):
        digitos = "".join(c for c in p if c.isdigit())
        partes.append(int(digitos) if digitos else 0)
    while len(partes) < 3:
        partes.append(0)
    return tuple(partes[:3])


def mais_nova(candidata: str, atual: str = VERSAO) -> bool:
    """`candidata` e posterior a `atual`?"""
    return como_tupla(candidata) > como_tupla(atual)
