"""A IA editando o video sozinha.

Ela recebe a TRANSCRICAO com tempo palavra a palavra e devolve um plano de
edicao: o que cortar, qual estilo de legenda, onde entra cada icone, se liga
zoom, se tira silencio. Depois o plano passa por validacao e so entao vai
para a tela, para a pessoa aprovar.

Por que a transcricao e nao o video: o que decide uma edicao de corte falado
e o TEXTO e o TEMPO -- onde a frase forte comeca, onde a pessoa se enrolou,
quando ela fala de prazo (e cabe um relogio na tela). Mandar quadros exigiria
visao, custaria muito mais e nao responderia melhor essas perguntas.

=== NADA AQUI E APLICADO AS CEGAS ===

Tudo que o modelo devolve atravessa `validar_plano`. Nao e desconfianca
teatral: o custo do erro cai no arquivo final. Um "manter" invertido corta o
video inteiro; um "tamanho": 9000 quebra o render depois de 20 minutos de
recorte. As travas que importam:

  * trecho fora de [0, duracao] e descartado;
  * trecho com fim <= inicio e descartado;
  * trechos que se sobrepoem sao fundidos, senao o ffmpeg repetiria o pedaco
    comum;
  * se o plano mantiver menos de 25% do video, os cortes sao RECUSADOS
    inteiros -- modelo confuso costuma devolver um unico trecho minusculo, e
    isso apagaria a gravacao da pessoa;
  * icone que nao existe em disco e descartado;
  * numero fora de faixa e preso na faixa, nao rejeitado -- o pedido tinha
    sentido, so a escala estava errada.

Quem aprova e a pessoa: o endpoint devolve o plano e a explicacao; gravar e
outra chamada.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402

import elementos  # noqa: E402
import ia  # noqa: E402

MAX_ELEMENTOS = 8          # mais que isso polui a tela, nao ajuda
MIN_FRACAO_MANTIDA = 0.25  # o plano nao pode engolir o video


# ------------------------------------------------------------- catalogo ----
def estilos_validos() -> set[str]:
    """Lido do disco, nao de uma lista escrita a mao que envelhece."""
    try:
        return {p.stem for p in caminhos.PRESETS_LEGENDA.glob("*.json")
                if not p.stem.startswith("_")}
    except OSError:
        return set()


def _catalogo_icones() -> str:
    """Icone: termos-de-busca -- para o modelo escolher pelo significado."""
    linhas = []
    for cat in elementos.catalogo():
        itens = ", ".join("%s (%s)" % (i["id"], i["busca"])
                          for i in cat["itens"])
        linhas.append("%s: %s" % (cat["nome"], itens))
    return "\n".join(linhas)


def transcricao_compacta(palavras: list[dict], limite: int = 1500) -> str:
    """A fala com marca de tempo, enxuta.

    Uma linha por palavra gastaria tokens a toa. Agrupamos por frase, com o
    tempo de cada uma -- e o que o modelo precisa para dizer "corte de 12,4
    a 14,1".
    """
    frases: list[str] = []
    atual: list[str] = []
    t0 = None
    ultimo_fim = 0.0
    for p in palavras[:limite]:
        texto = (p.get("text") or "").strip()
        if not texto:
            continue
        if t0 is None:
            t0 = float(p.get("start") or 0.0)
        atual.append(texto)
        ultimo_fim = float(p.get("end") or t0)
        if texto.endswith((".", "!", "?")) or len(atual) >= 14:
            frases.append("[%.1f-%.1f] %s" % (t0, ultimo_fim, " ".join(atual)))
            atual, t0 = [], None
    if atual and t0 is not None:
        frases.append("[%.1f-%.1f] %s" % (t0, ultimo_fim, " ".join(atual)))
    return "\n".join(frases)


# -------------------------------------------------------------- sistema ----
_SISTEMA = """Você é editor de vídeo vertical para redes sociais (Reels, TikTok, Shorts).
Recebe a transcrição com tempos e devolve UM plano de edição em JSON.

Responda SOMENTE o JSON, sem explicação fora dele e sem cercas de código.

Formato:
{
  "estilo": "<id da lista de estilos>",
  "ajustes": {"cor_destaque": "RRGGBB", "y_pct": 0..100},
  "manter": [[inicio, fim], ...],
  "elementos": [{"icone": "<id>", "t0": seg, "t1": seg,
                 "x": 0.0..1.0, "y": 0.0..1.0, "motivo": "curto"}],
  "auto": {"remover_silencios": bool, "normalizar": bool,
           "reduzir_ruido": bool, "melhorar_voz": bool,
           "zoom_dinamico": bool, "zoom_intensidade": 1.0..1.3},
  "resumo": "duas frases dizendo o que você fez e por quê"
}

Regras:
- "manter" são os trechos que FICAM no vídeo, em ordem e sem sobrepor.
  Corte enrolação, repetição e começo arrastado. Nunca corte no meio de uma
  palavra: use os tempos da transcrição. Mantenha pelo menos metade do
  vídeo, a não ser que haja muita enrolação clara.
- Um elemento só entra quando a fala PEDE: relógio quando fala de prazo,
  balança quando fala de direito, fogo quando a frase é de impacto.
  No máximo {MAX} no vídeo inteiro. Menos é melhor.
- x e y são o centro do ícone, em fração da tela; y=0 é o topo.
  Não ponha ícone sobre o rosto (costuma ficar no meio) nem sobre a legenda
  (parte de baixo). Os cantos de cima são seguros.
- Escolha o estilo pelo assunto: jurídico e sério pedem estilo sóbrio;
  venda e impacto pedem estilo forte.
- y_pct conta do TOPO: 62 é mais alto, 82 é mais baixo.

Estilos disponíveis:
{ESTILOS}

Ícones disponíveis (id e para que servem):
{ICONES}"""


# ------------------------------------------------------------ validacao ----
def _num(v, lo, hi, tipo=float):
    """Preso na faixa. None quando nem numero era."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return tipo(max(lo, min(hi, v)))


_AUTO_BOOL = ("remover_silencios", "normalizar", "reduzir_ruido",
              "melhorar_voz", "zoom_dinamico", "cortar_pontas")

_AUTO_NOME = {
    "remover_silencios": "cortar os silêncios",
    "normalizar": "normalizar o volume",
    "reduzir_ruido": "reduzir ruído",
    "melhorar_voz": "melhorar a voz",
    "zoom_dinamico": "zoom dinâmico",
    "cortar_pontas": "aparar as pontas",
}


def validar_plano(bruto: dict, duracao: float) -> tuple[dict, list[str]]:
    """Filtra o plano do modelo. Devolve (plano limpo, o que foi aceito)."""
    plano: dict = {}
    diz: list[str] = []

    # ---- estilo ----
    est = bruto.get("estilo")
    if isinstance(est, str) and est in estilos_validos():
        plano["estilo"] = est
        diz.append("estilo de legenda: %s" % est)

    # ---- ajustes da legenda ----
    aj = bruto.get("ajustes")
    if isinstance(aj, dict):
        limpo = {}
        cor = aj.get("cor_destaque")
        if isinstance(cor, str):
            h = cor.lstrip("#").upper()
            if re.fullmatch(r"[0-9A-F]{6}", h):
                limpo["cor_destaque"] = h
                diz.append("palavra em destaque na cor #%s" % h)
        y = _num(aj.get("y_pct"), 0, 100, int)
        if y is not None:
            limpo["y_pct"] = y
            diz.append("legenda na altura %d%%" % y)
        if limpo:
            plano["ajustes"] = limpo

    # ---- cortes ----
    brutos: list[list[float]] = []
    for par in (bruto.get("manter") or []):
        if not (isinstance(par, (list, tuple)) and len(par) == 2):
            continue
        a = _num(par[0], 0.0, duracao)
        b = _num(par[1], 0.0, duracao)
        if a is None or b is None or b - a < 0.15:
            continue
        brutos.append([round(a, 3), round(b, 3)])
    brutos.sort()
    fundidos: list[list[float]] = []
    for a, b in brutos:
        if fundidos and a <= fundidos[-1][1]:
            fundidos[-1][1] = max(fundidos[-1][1], b)
        else:
            fundidos.append([a, b])
    total = sum(b - a for a, b in fundidos)
    if fundidos and duracao > 0 and total / duracao >= MIN_FRACAO_MANTIDA:
        plano["manter"] = fundidos
        cortado = duracao - total
        if cortado > 0.3:
            diz.append("corta %.1fs de %.1fs — fica %.1fs em %d trecho%s"
                       % (cortado, duracao, total, len(fundidos),
                          "s" if len(fundidos) > 1 else ""))
    elif fundidos:
        diz.append("ignorei os cortes propostos: sobrariam só %.0f%% do vídeo"
                   % (100 * total / max(duracao, 0.001)))

    # ---- elementos ----
    tem = elementos.disponiveis()
    lista: list[dict] = []
    for el in (bruto.get("elementos") or []):
        if len(lista) >= MAX_ELEMENTOS or not isinstance(el, dict):
            continue
        icone = el.get("icone")
        if not isinstance(icone, str) or icone not in tem:
            continue
        t0 = _num(el.get("t0"), 0.0, duracao)
        t1 = _num(el.get("t1"), 0.0, duracao)
        if t0 is None or t1 is None or t1 - t0 < 0.3:
            continue
        x = _num(el.get("x"), 0.05, 0.95)
        y = _num(el.get("y"), 0.05, 0.95)
        novo = {**elementos.ELEMENTO_PADRAO, "id": "ia%d" % len(lista),
                "icone": icone, "t0": round(t0, 2), "t1": round(t1, 2),
                "x": round(x if x is not None else 0.78, 3),
                "y": round(y if y is not None else 0.22, 3)}
        lista.append(novo)
        motivo = el.get("motivo")
        diz.append("ícone %s de %.1fs a %.1fs%s"
                   % (icone, novo["t0"], novo["t1"],
                      (" — %s" % str(motivo)[:60]) if motivo else ""))
    if lista:
        plano["elementos"] = lista

    # ---- ajustes automaticos ----
    au = bruto.get("auto")
    if isinstance(au, dict):
        limpo = {}
        for k in _AUTO_BOOL:
            if isinstance(au.get(k), bool):
                limpo[k] = au[k]
                diz.append("%s: %s" % (_AUTO_NOME[k],
                                       "sim" if au[k] else "não"))
        z = _num(au.get("zoom_intensidade"), 1.0, 1.3)
        if z is not None:
            limpo["zoom_intensidade"] = round(z, 3)
        s = _num(au.get("silencio_minimo"), 0.2, 3.0)
        if s is not None:
            limpo["silencio_minimo"] = round(s, 2)
        if limpo:
            plano["auto"] = limpo

    resumo = bruto.get("resumo")
    if isinstance(resumo, str) and resumo.strip():
        plano["resumo"] = resumo.strip()[:400]

    return plano, diz


# --------------------------------------------------------------- fachada ---
def _so_json(texto: str) -> dict:
    """O modelo as vezes cerca com ```json apesar da instrucao."""
    t = (texto or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-z]*\s*|\s*```$", "", t).strip()
    try:
        d = json.loads(t or "{}")
    except ValueError:
        raise ia.ErroIA(
            "A IA respondeu num formato que não consegui ler.",
            acao="Tente de novo. Se repetir, avise o suporte.",
            codigo="json_invalido")
    return d if isinstance(d, dict) else {}


def planejar(projeto: dict, palavras: list[dict]) -> dict:
    """Plano de edicao completo para este video.

    Devolve {plano, entendido, resumo, uso}. Nao grava nada.
    """
    duracao = float((projeto.get("video") or {}).get("duracao") or 0)
    if duracao <= 0:
        raise ia.ErroIA("Este projeto não tem duração conhecida.",
                        acao="Importe o vídeo de novo.", codigo="sem_duracao")
    if not palavras:
        raise ia.ErroIA("Ainda não há transcrição deste vídeo.",
                        acao="Rode a transcrição antes de pedir a edição "
                             "automática.", codigo="sem_transcricao")

    sistema = (_SISTEMA
               .replace("{MAX}", str(MAX_ELEMENTOS))
               .replace("{ESTILOS}", ", ".join(sorted(estilos_validos())))
               .replace("{ICONES}", _catalogo_icones()))

    pedido = ("Vídeo de %.1f segundos, formato %s.\n\nTranscrição:\n%s"
              % (duracao, projeto.get("formato") or "9:16",
                 transcricao_compacta(palavras)))

    r = ia.responder(pedido, sistema=sistema, max_tokens=3000)
    plano, diz = validar_plano(_so_json(r.texto), duracao)
    return {"plano": plano, "entendido": diz,
            "resumo": plano.pop("resumo", ""), "uso": r.resumo()}


def plano_para_projeto(plano: dict, projeto: dict) -> dict:
    """Traduz o plano validado para os campos que o projeto entende.

    `manter` vira a lista de `cortes` do projeto: trechos que FICAM, com id
    proprio, no mesmo formato que a timeline ja usa quando a pessoa corta na
    mao. Assim a edicao da IA fica visivel e editavel na timeline, em vez de
    ser uma caixa-preta que so o render conhece.
    """
    patch: dict = {}
    if "estilo" in plano:
        patch.setdefault("legenda", {})["estilo"] = plano["estilo"]
        patch["legenda"]["ajustes"] = plano.get("ajustes", {})
        patch["legenda"]["ativa"] = True
    elif "ajustes" in plano:
        patch.setdefault("legenda", {})["ajustes"] = plano["ajustes"]
    if "manter" in plano:
        patch["cortes"] = [
            {"id": "ia%d" % i, "inicio": a, "fim": b, "ativo": True}
            for i, (a, b) in enumerate(plano["manter"])]
    if "elementos" in plano:
        patch["elementos"] = plano["elementos"]
    if "auto" in plano:
        patch["auto"] = plano["auto"]
    return patch


# --------------------------------------- caixa de pedido em texto livre ----
_SISTEMA_PEDIDO = """Você converte um pedido de edição de vídeo, em português, num JSON.

Responda SOMENTE o JSON, sem explicação e sem cercas de código.
Inclua apenas os campos que o pedido realmente mencionou.

Mesmo formato do plano de edição:
{"estilo":..., "ajustes":{"cor_destaque":"RRGGBB","y_pct":0..100},
 "elementos":[...], "auto":{...}, "resumo":"o que você entendeu"}

Não invente cortes ("manter") a não ser que o pedido fale de cortar trechos.

Estilos disponíveis:
{ESTILOS}

Ícones disponíveis:
{ICONES}"""


def interpretar_pedido(texto: str, projeto: dict) -> dict:
    """A caixa de prompt, agora com modelo de verdade."""
    duracao = float((projeto.get("video") or {}).get("duracao") or 0)
    sistema = (_SISTEMA_PEDIDO
               .replace("{ESTILOS}", ", ".join(sorted(estilos_validos())))
               .replace("{ICONES}", _catalogo_icones()))
    atual = {"legenda": projeto.get("legenda") or {},
             "auto": projeto.get("auto") or {}}
    pedido = ("Configuração atual (não repita o que já está assim):\n"
              + json.dumps(atual, ensure_ascii=False)
              + "\n\nPedido: " + texto)
    r = ia.responder(pedido, sistema=sistema, max_tokens=1200)
    plano, diz = validar_plano(_so_json(r.texto), duracao or 1e6)
    return {"plano": plano, "entendido": diz,
            "resumo": plano.pop("resumo", ""), "uso": r.resumo()}
