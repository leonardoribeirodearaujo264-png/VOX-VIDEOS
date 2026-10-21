"""Bordas das palavras pela energia do audio.

O whisper estica o INICIO da palavra que vem depois de uma pausa (e o FIM da
que vem antes) para dentro do silencio, e as vezes faz o contrario: marca o
fim antes da cauda da palavra. Medido no mesmo arquivo do iPhone, comparando
com o envelope de energia (janelas de 10 ms): depois de uma pausa a palavra
comecava de 40 a 110 ms ANTES da voz (mediana 80 ms), e o "Oi" de abertura
saia em 0,00 s com a voz comecando em 0,50 s -- a legenda aparecia meio
segundo antes da fala.

Aqui as bordas vizinhas a pausas vao para onde a voz de fato comeca e termina:
encolhem quando estao no silencio, estendem quando a voz ainda soa.

Porte do `refinar_por_energia` do agente de edicao (agente-edicao, onde foi
medido: sem isso a 1a palavra depois de cada corte aparecia ~150 ms antes da
fala). Adaptado ao formato do VOX (`start`/`end`/`text`/`type`) e sem E/S: quem
chama entrega o envelope em dB. NAO usa VAD (o VOX mediu que o VAD comprime os
tempos; ver `motor.transcrever`).

So numpy; testes em testes/test_bordas.py.

Desligar (volta a transcricao crua do whisper): variavel de ambiente
VOX_BORDAS_ENERGIA=0, lida em `transcribe_local`.
"""

from __future__ import annotations

import re
import wave
from pathlib import Path

import numpy as np

PASSO_S = 0.01            # janela do envelope: 10 ms
_FRACAO_LIMIAR = 0.35     # entre o piso de ruido e o nivel tipico da fala


def envelope_rms_db(y: np.ndarray, sr: int) -> np.ndarray:
    """Envelope RMS em dB, janelas de 10 ms. `y` em float [-1, 1]."""
    hop = max(1, int(sr * PASSO_S))
    n = len(y) // hop
    if n == 0:
        return np.zeros(0, np.float32)
    quadrados = y[:n * hop].astype(np.float32).reshape(n, hop) ** 2
    return (20.0 * np.log10(np.sqrt(quadrados.mean(axis=1)) + 1e-9)).astype(np.float32)


def envelope_do_wav(wav: Path, janelas_por_lote: int = 6000) -> np.ndarray:
    """Envelope RMS (10 ms) de um WAV mono 16-bit, lido em lotes (memoria baixa)."""
    partes: list[np.ndarray] = []
    with wave.open(str(wav), "rb") as w:
        sr = w.getframerate()
        hop = max(1, int(sr * PASSO_S))
        while True:
            cru = w.readframes(hop * janelas_por_lote)
            if not cru:
                break
            y = np.frombuffer(cru, dtype=np.int16).astype(np.float32) / 32768.0
            partes.append(envelope_rms_db(y, sr))
    return np.concatenate(partes) if partes else np.zeros(0, np.float32)


def _limiar_voz_db(env_db: np.ndarray, nivel_fala_db: float) -> float:
    piso = float(np.percentile(env_db, 10))
    return piso + _FRACAO_LIMIAR * max(0.0, nivel_fala_db - piso)


def _acima_do_limiar(env: np.ndarray, nivel_fala: float) -> tuple[np.ndarray, float]:
    """Onde ha voz, por janela. Limiar LOCAL (piso medido em +-2 s): tomadas
    emendadas tem ruido de fundo diferente, e um limiar global achava "voz" no
    ruido da tomada mais barulhenta (visto no video do Leonardo)."""
    n = len(env)
    piso_local = np.array([np.percentile(env[max(0, k - 100):min(n, k + 100)], 30)
                           for k in range(0, n, 50)])
    limiar_k = np.repeat(piso_local + _FRACAO_LIMIAR * np.maximum(0.0, nivel_fala - piso_local), 50)[:n]
    # o numero que vai para o arquivo e o limiar que DECIDIU (mediana do local),
    # nao o piso global: quem depurar uma legenda ruim olha o valor certo
    return env > limiar_k, float(np.median(limiar_k)) if n else float(_limiar_voz_db(env, nivel_fala))


def refinar_por_energia(palavras: list[dict], env: np.ndarray, pausa_min_s: float = 0.1,
                        busca_s: float = 0.6) -> dict:
    """Ajusta, no proprio `palavras`, as bordas vizinhas a pausas.

    Devolve `{"bordas_ajustadas": n, "limiar_db": x}`. Cada borda mexida guarda
    o valor do whisper em `start_whisper` / `end_whisper` (so a primeira vez).
    Sem envelope ou sem palavras, nao faz nada.
    """
    ws = [w for w in palavras if w.get("type", "word") == "word"
          and w.get("start") is not None and w.get("end") is not None]
    if not ws or len(env) < 10:
        return {"bordas_ajustadas": 0, "limiar_db": None}
    n_env = len(env)

    def i10(t: float) -> int:
        return max(0, min(n_env - 1, int(t / PASSO_S)))

    def dentro(w: dict) -> bool:
        """A palavra cabe no envelope. O whisper as vezes passa do fim do audio:
        sem envelope ali, qualquer 'ajuste' seria inventado (o indice era preso
        ao fim e a borda ia parar perto do fim do audio)."""
        return w["end"] <= n_env * PASSO_S + 0.05

    fala = np.concatenate([env[i10(w["start"]):i10(w["end"]) + 1] for w in ws])
    nivel_fala = float(np.percentile(fala, 75))
    acima, limiar = _acima_do_limiar(env, nivel_fala)
    ajustes = 0

    # Palavra longa demais para o tamanho dela = o whisper engoliu a pausa
    # antes: o inicio vai para a ultima subida de voz (depois de >= 100 ms
    # quieto) dentro da palavra.
    for w in ws:
        if not dentro(w):
            continue
        letras = len(re.sub(r"\W", "", w.get("text", "")))
        if w["end"] - w["start"] > max(0.4, 0.07 * letras + 0.2):
            a, b = int(w["start"] / PASSO_S), int(w["end"] / PASSO_S)
            # a voz as vezes so comeca no FIM do intervalo do whisper (fala baixa)
            lim = min(n_env - 3, b + 6)
            subidas = [k for k in range(a + 10, lim)
                       if acima[k:k + 3].all() and acima[k - 10:k].sum() <= 1]   # tolera 1 estalo
            if subidas:
                novo = round(subidas[-1] * PASSO_S - 0.02, 3)
                # Uma pausa DENTRO da palavra (casa ... "sa") nao e a pausa
                # que o whisper engoliu: se o trecho que seria descartado tem
                # voz sustentada (>= 120 ms seguidos), e a 1a silaba, e ela fica.
                if _voz_sustentada(acima, a, int(novo / PASSO_S)):
                    continue
                if novo - w["start"] > 0.05:
                    w.setdefault("start_whisper", w["start"])
                    w["start"] = novo
                    if w["end"] - novo < 0.1:
                        w["end"] = round(novo + 0.12, 3)
                    ajustes += 1

    for i, w in enumerate(ws):
        if not dentro(w):
            continue
        antes = w["start"] - ws[i - 1]["end"] if i else 9.0
        depois = ws[i + 1]["start"] - w["end"] if i + 1 < len(ws) else 9.0
        ini = i10(w["start"]) if w["start"] > 0 else 0
        if antes >= pausa_min_s and acima[max(0, ini - 1)] and w["start"] > 0:
            # voz ja soando antes do inicio marcado: recua ate onde ela comeca
            # (sem invadir a palavra anterior)
            lim = max(int((ws[i - 1]["end"] if i else 0.0) / PASSO_S) + 2,
                      int((w["start"] - 0.3) / PASSO_S))
            k = ini - 1
            while k > lim and acima[k - 1]:
                k -= 1
            piso_ant = (ws[i - 1]["end"] + 0.02) if i else 0.0
            novo = round(max(k * PASSO_S - 0.02, piso_ant), 3)
            if w["start"] - novo > 0.02:
                w.setdefault("start_whisper", w["start"])
                w["start"] = novo
                ajustes += 1
        elif antes >= pausa_min_s:
            a, b = int(w["start"] / PASSO_S), int(min(w["end"], w["start"] + busca_s) / PASSO_S)
            for k in range(a, max(a, b - 2)):
                if k + 3 <= n_env and acima[k:k + 3].all():
                    novo = max(w["start"], k * PASSO_S - 0.02)
                    if novo - w["start"] > 0.02:
                        w.setdefault("start_whisper", w["start"])
                        w["start"] = round(novo, 3)
                        ajustes += 1
                    break
        fim = int(w["end"] / PASSO_S)
        if depois >= pausa_min_s and fim < n_env and acima[fim]:
            # voz continua depois do fim marcado (cauda da palavra): estende
            # para nao cortar a silaba
            lim = min(int((ws[i + 1]["start"] if i + 1 < len(ws) else w["end"] + 0.4) / PASSO_S) - 2,
                      int((w["end"] + 0.4) / PASSO_S))
            k = fim
            while k < lim and k + 1 < n_env and acima[k + 1]:
                k += 1
            novo = round(k * PASSO_S + 0.03, 3)
            if novo - w["end"] > 0.02:
                w.setdefault("end_whisper", w["end"])
                w["end"] = novo
                ajustes += 1
        elif depois >= pausa_min_s:
            a, b = int(max(w["start"], w["end"] - busca_s) / PASSO_S), min(fim, n_env)
            for k in range(b, a + 2, -1):
                if acima[k - 3:k].all():
                    novo = min(w["end"], k * PASSO_S + 0.03)
                    if w["end"] - novo > 0.02:
                        w.setdefault("end_whisper", w["end"])
                        w["end"] = round(novo, 3)
                        ajustes += 1
                    break
    _sem_sobreposicao(ws)
    return {"bordas_ajustadas": ajustes, "limiar_db": round(limiar, 1)}


def _voz_sustentada(acima: np.ndarray, a: int, b: int, minimo: int = 12) -> bool:
    """Ha uma sequencia de `minimo` janelas (10 ms) com voz entre a e b?"""
    corrida = 0
    for v in acima[max(0, a):max(0, b)]:
        corrida = corrida + 1 if v else 0
        if corrida >= minimo:
            return True
    return False


def _sem_sobreposicao(ws: list[dict]) -> None:
    """Uma palavra nunca comeca antes de a anterior terminar. O whisper ja
    entrega sobreposicao as vezes (medido: 2 em 79 palavras) e o ajuste das
    bordas nao pode deixar isso passar: a legenda destacaria as duas juntas."""
    for ant, w in zip(ws, ws[1:]):
        if w["start"] < ant["end"] - 1e-6:
            ant["end"] = max(round(ant["start"] + 0.02, 3), w["start"])
            if w["start"] < ant["end"]:
                w["start"] = ant["end"]
