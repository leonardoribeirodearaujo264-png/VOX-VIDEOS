"""Interpreta um pedido em portugues e devolve ajustes para o projeto.

ATENCAO AO QUE ISTO E: um interpretador por REGRAS, nao um modelo de
linguagem. Ele procura palavras e numeros conhecidos na frase e mapeia para
campos do projeto. Nao "entende" o pedido -- reconhece padroes.

A escolha e deliberada. Um modelo de linguagem de verdade exigiria uma API
externa, com chave e custo por chamada, e a regra deste projeto e nao ativar
servico pago sem autorizacao. O interpretador roda local, de graca, e cobre
as frases que aparecem de verdade ("corta os silencios", "legenda amarela
maior", "deixa estilo hormozi", "tira o zoom").

O que ele NAO faz: entender pedido aberto ("deixa mais emocionante"),
ordem temporal ("coloca fogo quando ela falar de prazo") ou negacao
complexa. Para isso seria preciso um modelo de verdade -- e esta escrito na
interface, para ninguem achar que e uma IA que falhou.
"""

from __future__ import annotations

import re
import unicodedata


def _limpa(t: str) -> str:
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


# nome do estilo -> pedacos que podem aparecer na frase
ESTILOS = {
    "14-hormozi-pro": ("hormozi",),
    "15-beasty": ("beast", "mrbeast", "bangers", "gorda", "gordo"),
    "16-box-destaque": ("caixa colorida", "box", "fundo na palavra"),
    "17-editorial": ("editorial", "serif", "elegante", "sofisticad"),
    "18-serif-emenda": ("emenda", "serif grande"),
    "19-minimal-clean": ("minimal", "clean", "limpo", "discreto", "educativ"),
    "20-luxo": ("luxo", "sofisticado", "premium", "sutil"),
    "21-neon": ("neon", "brilho", "glow"),
    "22-maquina": ("maquina de escrever", "typewriter", "digitando"),
    "23-palavra-gigante": ("palavra gigante", "gigante", "enorme"),
    "24-duas-cores": ("duas cores", "alternad"),
    "25-noticia": ("noticia", "telejornal", "faixa"),
    "26-escada": ("escada", "degrau"),
    "01-reels-impacto": ("impacto", "reels"),
    "05-karaoke": ("karaoke", "karaoke"),
}

CORES = {
    "amarel": "FFE600", "vermelh": "FF2B2B", "verde": "3CFF6B",
    "azul": "2B8BFF", "branc": "FFFFFF", "pret": "000000",
    "laranj": "FF6B2B", "rosa": "FF4FA3", "roxo": "7C3AED",
    "dourad": "C9A227", "ciano": "00E5FF", "coral": "C8735A",
}


def interpretar(texto: str, projeto: dict) -> tuple[dict, list[str]]:
    """Devolve (patch, explicacoes). O patch nunca e aplicado as cegas:
    a interface mostra a lista de mudancas antes de gravar."""
    t = _limpa(texto)
    patch: dict = {}
    diz: list[str] = []

    def leg(**kw):
        patch.setdefault("legenda", {}).setdefault("ajustes", {}).update(kw)

    def auto(**kw):
        patch.setdefault("auto", {}).update(kw)

    # ---- estilo de legenda ----
    for eid, chaves in ESTILOS.items():
        if any(k in t for k in chaves):
            patch.setdefault("legenda", {})["estilo"] = eid
            patch["legenda"]["ajustes"] = {}
            diz.append("estilo da legenda: %s" % eid)
            break

    # ---- cor ----
    if "cor" in t or "legenda" in t or any(c in t for c in CORES):
        for pedaco, hexa in CORES.items():
            if pedaco in t:
                # "fundo azul" e outra coisa que "legenda azul"
                if re.search(r"fundo\s+\w{0,6}\s*" + pedaco, t):
                    patch.setdefault("fundo", {}).update({"modo": "cor", "cor": hexa})
                    diz.append("fundo na cor #%s" % hexa)
                else:
                    leg(cor_destaque=hexa)
                    diz.append("palavra em destaque na cor #%s" % hexa)
                break

    # ---- tamanho ----
    if re.search(r"\b(maior|aument\w*|grande|gigante)\b", t):
        base = (projeto.get("legenda") or {}).get("ajustes", {}).get("tamanho")
        leg(tamanho=int((base or 76) * 1.25))
        diz.append("legenda maior")
    elif re.search(r"\b(menor|diminu\w*|pequen\w*)\b", t):
        base = (projeto.get("legenda") or {}).get("ajustes", {}).get("tamanho")
        leg(tamanho=int((base or 76) * 0.8))
        diz.append("legenda menor")

    # ---- posicao ----
    if re.search(r"(mais\s+)?(em\s*)?baix\w|abaixo|embaixo", t):
        leg(y_pct=82)
        diz.append("legenda mais embaixo")
    elif re.search(r"(mais\s+)?(em\s*)?cima|acima", t):
        leg(y_pct=62)
        diz.append("legenda mais em cima")

    # ---- caixa alta ----
    if "caixa alta" in t or "maiuscul" in t:
        leg(maiusculas=True)
        diz.append("legenda em CAIXA ALTA")
    if "minuscul" in t or "caixa baixa" in t:
        leg(maiusculas=False)
        diz.append("legenda em minúsculas")

    # ---- silencios ----
    if re.search(r"(cort\w*|tir\w*|remov\w*).{0,20}(silencio|pausa|parad)", t):
        auto(remover_silencios=True)
        diz.append("cortar os silêncios")
        m = re.search(r"(\d+[.,]?\d*)\s*(s|seg|segundo)", t)
        if m:
            v = float(m.group(1).replace(",", "."))
            auto(silencio_minimo=max(0.2, min(3.0, v)))
            diz.append("silêncio acima de %.1fs" % v)
    if re.search(r"(nao|sem|mant\w*).{0,15}(cort\w*|silencio)", t):
        auto(remover_silencios=False)
        diz.append("não cortar silêncios")

    # ---- zoom ----
    if "zoom" in t:
        if re.search(r"(sem|tir\w*|nao|deslig\w*)\s*\w*\s*zoom", t):
            auto(zoom_dinamico=False)
            diz.append("sem zoom")
        else:
            auto(zoom_dinamico=True)
            diz.append("zoom dinâmico ligado")

    # ---- audio ----
    if re.search(r"ruido|chiado|barulho", t):
        auto(reduzir_ruido=True)
        diz.append("reduzir ruído")
    if re.search(r"melhor\w*\s*(a\s*)?voz|voz\s*melhor|equaliz", t):
        auto(melhorar_voz=True)
        diz.append("melhorar a voz")
    if re.search(r"normaliz|volume", t):
        auto(normalizar=True)
        diz.append("normalizar o áudio")

    # ---- fundo ----
    if re.search(r"(desfoc\w*|borr\w*)\s*(o\s*)?fundo|fundo\s*desfoc\w*", t):
        patch.setdefault("fundo", {}).update({"modo": "desfoque"})
        diz.append("desfocar o fundo")
    if re.search(r"(tir\w*|sem|remov\w*)\s*(o\s*)?fundo", t):
        patch.setdefault("fundo", {}).update({"modo": "cor"})
        diz.append("trocar o fundo por cor sólida")

    # ---- marca ----
    m = re.search(r"@([a-z0-9._]{2,})", texto or "")
    if m:
        patch.setdefault("marca", {}).update({"ativa": True, "arroba": "@" + m.group(1)})
        diz.append("marca d'água @%s" % m.group(1))
    if re.search(r"(tir\w*|sem|remov\w*)\s*(a\s*)?(marca|arroba|@)", t):
        patch.setdefault("marca", {}).update({"ativa": False})
        diz.append("remover a marca d'água")

    return patch, diz
