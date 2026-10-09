"""Gemeo em Python de frontend/src/composicao.js.

As duas implementacoes precisam dar o MESMO numero: uma desenha o preview, a
outra manda no FFmpeg que gera o arquivo. Se divergirem, o usuario posiciona o
cenario na tela e recebe outro no MP4. Quando mexer numa, mexa na outra.
"""

from __future__ import annotations

LARG, ALT = 1080, 1920

FUNDO_PADRAO = {
    "modo": "nenhum",          # nenhum | cor | imagem | video | desfoque
    "cor": "101014",
    "arquivo": None,
    "desfoque_real": 26,
    "escala": 1.0,
    "pos_x": 0.0,
    "pos_y": 0.0,
    "profundidade": 6,
    "color_match": 0.45,
    "sombra": 0.4,
    "borda": 2.0,
    "contencao": 0.55,
}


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
    FFmpeg aplica o mesmo numero com colorchannelmixer.
    """
    k = max(0.0, min(1.0, intensidade or 0.0))
    out = []
    for i in range(3):
        p = max(8.0, float(media_pessoa[i]))
        f = max(8.0, float(media_fundo[i]))
        out.append(max(0.6, min(1.6, 1 + k * (f / p - 1))))
    return out


def hex_para_rgb(c: str):
    h = str(c or "000000").lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    n = int(h, 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
