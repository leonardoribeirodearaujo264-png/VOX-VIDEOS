"""Gemeo em Python de frontend/src/composicao.js.

As duas implementacoes precisam dar o MESMO numero: uma desenha o preview, a
outra manda no FFmpeg que gera o arquivo. Se divergirem, o usuario posiciona o
cenario na tela e recebe outro no MP4. Quando mexer numa, mexa na outra.
"""

from __future__ import annotations

LARG, ALT = 1080, 1920

FUNDO_PADRAO = {
    "modo": "nenhum",          # nenhum | cor | imagem | video | desfoque | cenario
    "cor": "101014",
    "arquivo": None,           # midia/<arquivo> (imagem/video proprio ou cenario proprio)
    "cenario_id": None,        # id da biblioteca (_cenarios/) no modo cenario
    "tipo": None,              # "imagem" | "video" do cenario (video toca em loop)
    "desfoque_real": 26,
    "escala": 1.0,
    "pos_x": 0.0,
    "pos_y": 0.0,
    "profundidade": 6,         # desfoque dos modos antigos imagem/video (px)
    "desfoque": 4,             # desfoque do CENARIO, em px da tela de 1080
    "color_match": 0.45,
    "sombra": 0.4,
    "borda": 2.0,
    "contencao": 0.55,
}

# Sombra de contato: o proprio alfa da pessoa, borrado e deslocado, pintado
# de preto atras dela. Os numeros valem para render E preview (Palco.jsx usa
# os mesmos, convertidos pela largura da tela). `sigma` e o desvio-padrao do
# gaussiano em px da tela de 1080; CSS `blur(px)` tambem e o desvio-padrao,
# entao o preview usa sigma * W/1080 direto.
SOMBRA = {
    "sigma_1080": 11.8,        # era 26/2.2 no grafo: mantido para o MP4 nao mudar
    "dx": -0.012,              # fracao da largura (para a esquerda)
    "dy": 0.016,               # fracao da altura (para baixo)
    "ganho": 0.8,              # opacidade = sombra * ganho (teto 1)
}


def parametros_sombra(sombra: float, larg: int, alt: int) -> dict | None:
    """sigma (px), dx, dy (px) e opacidade da sombra para um canvas larg x
    alt; None quando a sombra esta desligada."""
    s = max(0.0, min(1.0, float(sombra or 0)))
    if s <= 0:
        return None
    return {"sigma": max(2.0, SOMBRA["sigma_1080"] * larg / 1080.0),
            "dx": int(round(SOMBRA["dx"] * larg)), "dy": int(round(SOMBRA["dy"] * alt)),
            "opacidade": min(1.0, s * SOMBRA["ganho"])}


def sigma_desfoque(desfoque_px: float, larg: int) -> float:
    """Desvio-padrao do desfoque do cenario para um canvas de largura `larg`,
    a partir de px da tela de 1080. 1:1 com o `blur(px)` do preview."""
    return max(0.0, float(desfoque_px or 0)) * larg / 1080.0


def cobrir(sw: int, sh: int, escala: float = 1.0, pos_x: float = 0.0,
           pos_y: float = 0.0, W: int = LARG, H: int = ALT) -> dict:
    """Enquadra sw x sh cobrindo o canvas, com zoom e deslocamento."""
    if not sw or not sh:
        return {"x": 0, "y": 0, "w": W, "h": H}
    r = max(W / sw, H / sh) * (escala or 1.0)
    w, h = sw * r, sh * r
    return {"x": (W - w) / 2 + pos_x * W,
            "y": (H - h) / 2 + pos_y * H,
            "w": w, "h": h}


def _suave(x: float) -> float:
    c = max(0.0, min(1.0, x))
    return c * c * (3 - 2 * c)


def opacidade_cena(t: float, cena: dict) -> float:
    d = max(0.01, float(cena.get("transicao", 0.4)))
    t0, t1 = float(cena["t0"]), float(cena["t1"])
    if t < t0 - d or t > t1 + d:
        return 0.0
    sobe = _suave((t - (t0 - d)) / d)
    desce = 1 - _suave((t - t1) / d)
    return max(0.0, min(1.0, min(sobe, desce)))


def ganho_color_match(media_pessoa, media_fundo, intensidade: float):
    """Ganho por canal que aproxima a pessoa da luz do cenario.

    Nao e um grade completo: e um empurrao na direcao certa, que resolve o
    "recorte colado" sem inventar correcao que o render nao reproduza. O
    FFmpeg aplica o mesmo numero com colorchannelmixer; o preview multiplica
    a pessoa por uma cor solida com o mesmo ganho (composicao.js).

    Dois cuidados que faltavam e que o cenario de biblioteca expos:
      * o ganho e separado em LUZ (media dos tres canais) e TOM (desvio de
        cada canal em relacao a media). A luz so acompanha METADE do caminho
        -- um cenario escuro escurecia a pessoa junto, e a pessoa e quem fala;
        o tom acompanha inteiro, que e o que "cola" o recorte;
      * o teto do tom e 1,35 por canal (era 1,6): acima disso a pele ficava
        laranja num cenario de madeira.
    Mesma conta em frontend/src/composicao.js (ganhoColorMatch).
    """
    k = max(0.0, min(1.0, intensidade or 0.0))
    p = [max(8.0, float(media_pessoa[i])) for i in range(3)]
    f = [max(8.0, float(media_fundo[i])) for i in range(3)]
    luz_p, luz_f = sum(p) / 3.0, sum(f) / 3.0
    ganho_luz = 1 + 0.5 * k * (luz_f / luz_p - 1)
    out = []
    for i in range(3):
        tom = (f[i] / luz_f) / (p[i] / luz_p)      # desvio de tom relativo a luz
        g = ganho_luz * (1 + k * (tom - 1))
        out.append(max(0.7, min(1.35, g)))
    return out


def hex_para_rgb(c: str):
    h = str(c or "000000").lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    n = int(h, 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
