"""Cortes invisiveis: onde a emenda pode cair e onde nao pode.

Gemeo de frontend/src/emendas.js. Os dois leem casos/emendas.json nos
testes; este modulo GERA o arquivo (`python motor/emendas.py`).

O que se via antes (projeto "Video saidinha", 12/10/2026): seis emendas em
35 s, todas em pausas de 0,17 a 0,40 s DENTRO da frase ("Voce, [0,36 s] que
tem direito", "nesse regime, [0,40 s] veja se"), com 0,09 s de folga em volta
da palavra e o enquadramento identico dos dois lados. Cada uma e um pulo
visivel e uma respirada engolida: a fala fica ofegante e o olho pega o
salto.

Tres regras, todas em tempo da FONTE (antes do corte):

1. NUNCA DENTRO DE UMA PALAVRA. A emenda cai entre duas palavras, com uma
   folga (`margem`) depois da ultima palavra mantida e antes da primeira
   seguinte -- o ataque e a cauda da silaba ficam inteiros. Um corte que
   caia no meio de uma palavra e deslocado para o limite dela.

2. RESPIRO DENTRO DA FRASE FICA. Uma pausa so e cortada se for maior que o
   limiar da sua classe: depois de ponto final (fim de frase) vale
   `fim_frase`; no meio da frase (virgula ou nada) vale `pausa_frase`, que e
   maior. A respirada de 0,4 s entre "regime," e "veja" nao e silencio: e
   ritmo.

3. REMOCAO DELIBERADA E RESPEITADA. Um trecho COM fala dentro (a pessoa
   pediu "tira a parte em que eu gaguejo") sai, so com as bordas ajustadas
   pelas regras acima.

As pontas do video (antes da primeira palavra, depois da ultima) sao
silencio sem frase em volta: so a regra 1 vale nelas.

A intensidade escolhe os numeros (INTENSIDADES). "normal" e o padrao.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

INTENSIDADES = {
    "leve":      {"silencio_minimo": 1.2, "silencio_margem": 0.25, "pausa_frase": 1.5},
    "normal":    {"silencio_minimo": 0.8, "silencio_margem": 0.15, "pausa_frase": 1.0},
    "agressiva": {"silencio_minimo": 0.45, "silencio_margem": 0.08, "pausa_frase": 0.5},
}
PADRAO = "normal"

FIM_DE_FRASE = ".!?…"
EPS = 0.001
MIN_REMOCAO = 0.05      # abaixo disto nao vale a pena emendar
MIN_BLOCO = 0.08        # mesmo numero de motor.manter
MIN_BLOCO_SEM_FALA = 0.5  # pedaco mudo menor que isto entre duas remocoes some


def parametros(intensidade: str | None) -> dict:
    """Os numeros de uma intensidade; desconhecida vira a padrao."""
    return dict(INTENSIDADES.get(str(intensidade or "").lower(), INTENSIDADES[PADRAO]))


def termina_frase(texto: str) -> bool:
    t = (texto or "").strip()
    return bool(t) and t[-1] in FIM_DE_FRASE


def _palavras(palavras) -> list[tuple[float, float, str]]:
    fora = []
    for w in palavras or []:
        try:
            s = float(w.get("start"))
            e = float(w.get("end", s))
        except (TypeError, ValueError, AttributeError):
            continue
        if e < s:
            s, e = e, s
        if e - s < EPS:
            continue
        fora.append((s, e, str(w.get("text") or w.get("word") or "")))
    fora.sort()
    return fora


def _anterior(P, t):
    """Ultima palavra que termina ate t (fora da remocao)."""
    ult = None
    for w in P:
        if w[1] <= t + EPS:
            ult = w
        else:
            break
    return ult


def _seguinte(P, t):
    """Primeira palavra que comeca em t ou depois."""
    for w in P:
        if w[0] >= t - EPS:
            return w
    return None


def _pausa(r0, r1, P, margem, pausa_frase, fim_frase, ponta):
    """Remocao SEM fala dentro: respiro de frase fica; o resto encolhe
    pela folga."""
    A, B = _anterior(P, r0), _seguinte(P, r1)
    if not ponta and A is not None and B is not None:
        pausa = B[0] - A[1]
        limiar = fim_frase if termina_frase(A[2]) else pausa_frase
        if pausa < limiar - EPS:
            return None                      # respiro: fica
    # a remocao so ENCOLHE (folga), nunca cresce
    n0 = max(r0, A[1] + margem) if A is not None else r0
    n1 = min(r1, B[0] - margem) if B is not None else r1
    if n1 - n0 < MIN_REMOCAO:
        return None
    return (n0, n1)


def _ajustar_remocao(r0, r1, P, margem, pausa_frase, fim_frase, ponta):
    """Uma faixa removida [r0, r1] -> a faixa que de fato sai, ou None
    (nao corta)."""
    dentro = [w for w in P if w[0] < r1 - EPS and w[1] > r0 + EPS]
    if not dentro:
        return _pausa(r0, r1, P, margem, pausa_frase, fim_frase, ponta)
    # ha fala dentro: remocao deliberada; so as bordas mudam
    parcial_ini = [w for w in dentro if w[0] < r0 - EPS]
    parcial_fim = [w for w in dentro if w[1] > r1 + EPS]
    if parcial_ini and parcial_fim and parcial_ini[0] == parcial_fim[-1]:
        return None                              # corte dentro de UMA palavra
    if parcial_ini:
        w = parcial_ini[0]
        # a palavra cortada fica inteira de um lado so: do lado maior
        r0 = w[1] if (r0 - w[0]) > (w[1] - r0) else w[0]
    if parcial_fim:
        w = parcial_fim[-1]
        r1 = w[0] if (w[1] - r1) > (r1 - w[0]) else w[1]
    if r1 - r0 < MIN_REMOCAO:
        return None
    removidas = [w for w in P if w[0] >= r0 - EPS and w[1] <= r1 + EPS]
    if not removidas:
        # o detector de silencio encostou na borda de uma palavra: nao e
        # remocao deliberada, e uma pausa -- e a regra do respiro vale
        return _pausa(r0, r1, P, margem, pausa_frase, fim_frase, ponta)
    A, B = _anterior(P, r0), _seguinte(P, r1)
    n0 = max(r0, A[1] + margem) if A is not None else r0
    n1 = min(r1, B[0] - margem) if B is not None else r1
    if removidas:
        n0 = min(n0, removidas[0][0])
        n1 = max(n1, removidas[-1][1])
    else:
        n0, n1 = min(n0, r1), max(n1, r0)
    if n1 - n0 < MIN_REMOCAO:
        return None
    return (n0, n1)


def _normalizar(blocos, duracao):
    dur = max(0.0, float(duracao or 0))
    if not blocos:
        return [[0.0, dur]] if dur > 0 else []
    crus = []
    for b in blocos:
        if isinstance(b, dict):
            if b.get("ativo") is False:
                continue
            a, c = float(b.get("inicio") or 0), float(b.get("fim") or 0)
        else:
            a, c = float(b[0]), float(b[1])
        a, c = max(0.0, min(a, dur)), max(0.0, min(c, dur))
        if c - a > EPS:
            crus.append([a, c])
    crus.sort()
    fora: list[list[float]] = []
    for a, c in crus:
        if fora and a <= fora[-1][1] + EPS:
            fora[-1][1] = max(fora[-1][1], c)
        else:
            fora.append([a, c])
    return fora


def pausas(palavras, minimo: float) -> list[list[float]]:
    """Pausas entre palavras consecutivas com pelo menos `minimo` segundos.

    O silencedetect nao acha nada em gravacao com ruido de fundo alto (o
    "Video saidinha": nada a -25 dB, embora a fala pare por 0,9 s). A
    transcricao sabe onde a fala para; estas pausas entram como candidatas
    a corte junto com as do audio, e as regras de `ajustar` decidem."""
    P = _palavras(palavras)
    fora = []
    for i in range(len(P) - 1):
        a, b = P[i][1], P[i + 1][0]
        if b - a >= minimo - EPS:
            fora.append([round(a, 3), round(b, 3)])
    return fora


def silencios_com_transcricao(silencios, palavras, minimo: float) -> list[list[float]]:
    """Uniao dos silencios do audio com as pausas da transcricao, sem
    sobreposicao, ordenada."""
    crus = [[float(a), float(b)] for a, b in (silencios or []) if float(b) > float(a)]
    crus += pausas(palavras, minimo)
    crus.sort()
    fora: list[list[float]] = []
    for a, b in crus:
        if fora and a <= fora[-1][1] + EPS:
            fora[-1][1] = max(fora[-1][1], b)
        else:
            fora.append([a, b])
    return fora


def ajustar(blocos, palavras, duracao: float, margem: float = 0.15,
            pausa_frase: float = 1.0, fim_frase: float = 0.8) -> list[list[float]]:
    """Blocos MANTIDOS (tempo da fonte) -> blocos com as emendas no lugar
    certo. Sem palavras, so normaliza (nao ha a que se alinhar)."""
    dur = max(0.0, float(duracao or 0))
    base = _normalizar(blocos, dur)
    if not base or dur <= 0:
        return base
    P = _palavras(palavras)
    if not P:
        return [list(b) for b in base]

    remocoes = []
    if base[0][0] > EPS:
        remocoes.append((0.0, base[0][0], True))
    for i in range(len(base) - 1):
        remocoes.append((base[i][1], base[i + 1][0], False))
    if dur - base[-1][1] > EPS:
        remocoes.append((base[-1][1], dur, True))

    ajustadas = []
    for r0, r1, ponta in remocoes:
        r = _ajustar_remocao(r0, r1, P, margem, pausa_frase, fim_frase, ponta)
        if r is None:
            continue
        n0, n1 = max(0.0, r[0]), min(dur, r[1])
        if ajustadas and n0 < ajustadas[-1][1]:
            n0 = ajustadas[-1][1]            # remocoes nao se cruzam
        if n1 - n0 >= MIN_REMOCAO:
            ajustadas.append([n0, n1])

    fora = []
    t = 0.0
    for n0, n1 in ajustadas:
        if n0 - t > MIN_BLOCO:
            fora.append([round(t, 3), round(n0, 3)])
        t = n1
    if dur - t > MIN_BLOCO:
        fora.append([round(t, 3), round(dur, 3)])
    # 4. um pedaco MUDO e curto que sobrou entre duas remocoes (o toco de
    # 0,15 s que a folga do silencedetect deixa no comeco do video, por
    # exemplo) nao e material: some junto com o silencio em volta
    return [b for b in fora
            if (b[1] - b[0]) >= MIN_BLOCO_SEM_FALA
            or any(w[0] < b[1] - EPS and w[1] > b[0] + EPS for w in P)]


# ------------------------------------------------------------------ casos ---
def _p(s, e, t):
    return {"start": s, "end": e, "text": t}


# a fala do "Video saidinha" (12/10/2026), onde os cortes se viam
SAIDINHA = [_p(0.0, 1.0, "Oi"), _p(1.0, 1.38, "pessoal,"), _p(2.26, 2.7, "hoje,"),
            _p(3.2, 3.54, "7"), _p(3.54, 3.78, "de"), _p(3.78, 4.16, "outubro"),
            _p(4.16, 4.32, "de"), _p(4.32, 5.3, "2026,"), _p(5.78, 6.36, "começa"),
            _p(6.36, 6.64, "o"), _p(6.64, 7.2, "período"), _p(13.24, 13.66, "semi"),
            _p(13.66, 14.36, "-aberto."), _p(14.74, 15.3, "Você,"), _p(15.66, 15.84, "que"),
            _p(15.84, 16.0, "tem"), _p(16.92, 17.16, "nesse"), _p(17.16, 17.68, "regime,"),
            _p(18.08, 18.6, "veja"), _p(18.6, 18.74, "se")]


def casos() -> list[dict]:
    N = INTENSIDADES["normal"]
    A = INTENSIDADES["agressiva"]
    L = INTENSIDADES["leve"]

    def caso(nome, blocos, palavras, dur, inten, esperado=None):
        c = {"nome": nome, "blocos": blocos, "palavras": palavras, "duracao": dur,
             "margem": inten["silencio_margem"], "pausa_frase": inten["pausa_frase"],
             "fim_frase": inten["silencio_minimo"]}
        c["esperado"] = ajustar(blocos, palavras, dur, c["margem"], c["pausa_frase"], c["fim_frase"])
        if esperado is not None:
            assert c["esperado"] == esperado, (nome, c["esperado"], esperado)
        return c

    # os seis cortes do agente em 12/10: pausas de 0,17-0,40 s dentro da frase
    agente = [[0, 1.466667], [2.166667, 2.8], [3.1, 5.4], [5.666667, 14.466667],
              [14.633333, 15.4], [15.566667, 17.766667], [17.966667, 35.3]]
    return [
        caso("sem palavras: so normaliza", [[0, 2], [1.5, 4]], [], 10, N, [[0, 4]]),
        caso("respiro de 0,36 s dentro da frase fica (normal)",
             [[0, 15.35], [15.6, 20]], SAIDINHA, 20, N, [[0, 20]]),
        # (a ponta final de 0,06 s que o agente tirou fica tirada: e silencio)
        caso("os 6 cortes do agente no normal: nenhum sobrevive",
             agente, SAIDINHA, 35.36, N, [[0, 35.3]]),
        caso("os 6 cortes do agente no agressivo: ficam as pausas de 0,88 e 0,5 s; a remocao so encolhe",
             agente, SAIDINHA, 35.36, A, [[0, 1.467], [2.167, 2.8], [3.1, 35.3]]),
        caso("pausa de 0,88 s depois de virgula: normal mantem, agressivo corta",
             [[0, 1.5], [2.2, 10]], SAIDINHA, 10, A, [[0, 1.5], [2.18, 10]]),
        caso("remocao com uma palavra inteira dentro sai, com folga de 0,15 dos dois lados",
             [[0, 14.4], [15.5, 20]], SAIDINHA + [_p(15.6, 16.0, "x")], 20, N,
             None),
        caso("corte no meio de uma palavra e empurrado para o limite dela",
             [[0, 4.0], [4.1, 10]], SAIDINHA, 10, N, [[0, 10]]),
        caso("remocao deliberada com fala dentro sai, bordas com folga",
             [[0, 3.3], [6.5, 10]], SAIDINHA, 10, N, None),
        caso("remocao deliberada que comeca no meio de palavra: a palavra fica inteira de um lado",
             [[0, 3.7], [6.5, 10]], SAIDINHA, 10, N, None),
        caso("ponta inicial: silencio antes da primeira palavra sai como pedido (so encolhe)",
             [[0.8, 10]], [_p(1.5, 2.0, "Oi"), _p(2.1, 2.5, "gente.")], 10, N, [[0.8, 10]]),
        caso("ponta inicial colada na palavra: ganha a folga",
             [[1.45, 10]], [_p(1.5, 2.0, "Oi"), _p(2.1, 2.5, "gente.")], 10, N, [[1.35, 10]]),
        caso("ponta final: silencio depois da ultima palavra sai",
             [[0, 2.6]], [_p(0.0, 2.0, "Oi"), _p(2.1, 2.5, "gente.")], 10, N, [[0, 2.65]]),
        caso("leve: a mesma remocao com folga de 0,25",
             [[0, 14.4], [15.5, 20]], SAIDINHA + [_p(15.6, 16.0, "x")], 20, L, None),
        caso("remocao dentro da pausa ganha a folga dos dois lados (agressivo)",
             [[0, 2.72], [3.18, 10]], SAIDINHA, 10, A, [[0, 2.78], [3.12, 10]]),
        caso("toco mudo de 0,15 s entre o comeco e o silencio inicial some",
             [[0, 0.15], [1.25, 10]], [_p(1.5, 2.0, "Oi"), _p(2.1, 2.5, "gente.")], 10, N, [[1.25, 10]]),
        caso("pedaco mudo curto entre duas remocoes deliberadas some; com fala, fica",
             [[0, 2.0], [2.6, 2.9], [3.5, 10]], [_p(0.5, 1.9, "Oi"), _p(2.0, 2.5, "x"), _p(3.0, 3.4, "y"), _p(3.6, 9, "fim.")],
             10, N, None),
        caso("silencio do detector que encosta na palavra '2026,' e respiro de 0,48 s: fica (agressivo, limiar 0,5)",
             [[0, 5.25], [5.85, 10]], SAIDINHA, 10, A, [[0, 10]]),
        caso("blocos em dicionario (cortes do projeto) sao aceitos",
             [{"inicio": 0, "fim": 1.5, "ativo": True}, {"inicio": 2.2, "fim": 10, "ativo": True},
              {"inicio": 5, "fim": 6, "ativo": False}], SAIDINHA, 10, A, [[0, 1.5], [2.18, 10]]),
    ]


if __name__ == "__main__":
    destino = Path(__file__).resolve().parent.parent / "casos" / "emendas.json"
    dados = {"_comentario": [
        "Casos compartilhados entre motor/emendas.py e frontend/src/emendas.js.",
        "Gerado por `python motor/emendas.py`; os dois lados leem ESTE arquivo nos testes.",
        "Convencao: 'blocos' e 'esperado' sao trechos MANTIDOS, em tempo da FONTE."],
        "intensidades": INTENSIDADES, "casos": casos()}
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    print("%d casos -> %s" % (len(dados["casos"]), destino))
    sys.exit(0)
