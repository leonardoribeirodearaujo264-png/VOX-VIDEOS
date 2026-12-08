"""Analise da fala: quais trechos da transcricao pedem uma explicacao visual, e de que tipo.

Determinista e local (sem API, sem modelo): le as palavras com tempo que o faster-whisper
gravou e devolve MOMENTOS candidatos. Quem decide o que entra no video continua sendo o
agente (ou a pessoa); aqui sai so o que foi DITO, com o tempo exato, para que o card ilustre
a fala e nunca invente nada.

Cada momento traz:
  * t0/t1: janela no tempo da FONTE, comecando na palavra que ilustra, 2 a 6 s;
  * tipo: numero | lista | passos | comparacao | prazo | conceito | citacao | gancho | chamada;
  * layout sugerido: tela_dividida | sobreposicao | tela_cheia | so_apresentador;
  * literal: o trecho falado e os valores citados (numeros, artigos, leis) -- o card so pode
    usar ESTES; nada de lei, valor ou decisao que a pessoa nao tenha dito;
  * motivo e confianca (0 a 1).

O lexico e pt-BR, vale para qualquer nicho; a camada juridica so ACRESCENTA o que a pessoa
citou (artigo, lei, sumula, tribunal), nunca completa. Frases curtas e vagas ficam de fora:
na duvida, o apresentador sozinho e a melhor tela.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata

VERSAO = 3                      # sobe quando o lexico ou as regras mudam (invalida o cache)

PAUSA_FRASE = 0.45              # igual ao `vox transcricao`
JANELA_MIN = 2.0
JANELA_MAX = 6.0
JANELA_LISTA_MAX = 12.0          # uma enumeracao falada (primeiro... segundo... terceiro...) fica na tela ate o fim dela
FOLGA_FIM = 0.4                 # o card sai um pouco depois da ultima palavra do trecho
DIVISAO_MIN = 3.0               # abaixo disto a tela dividida nao compensa (entrada e saida de 0,3 s)
INTERVALO_MIN = 1.0             # respiro entre dois momentos
FRACAO_MAX = 0.45               # no maximo 45 % do video com algo na tela
GANCHO_ATE = 3.0                # os primeiros segundos ficam com a pessoa

_TIPOS = ("numero", "lista", "passos", "comparacao", "prazo", "conceito", "citacao", "gancho", "chamada")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


_NUM_EXT = r"(?:dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|quinze|vinte|trinta|quarenta|cinquenta|cem|cento)"
_SUBST = (r"(?:dias?|meses|mes|anos?|semanas?|horas?|reais|real|vezes|passos?|etapas?|pontos?|motivos?|razoes|erros?|"
          r"dicas?|direitos?|documentos?|requisitos?|formas?|maneiras?|tipos?|coisas|fases?|pilares|segredos?|mitos?|"
          r"verdades|opcoes|caminhos?|regras?|perguntas?|habitos?|ferramentas?|sinais|beneficios?)")

# gatilhos (texto ja normalizado: minusculo, sem acento)
_R_NUMERO = re.compile(
    r"(?:r\$\s*)?\d[\d.,]*\s*(?:%|por cento\b|mil\b|milhoes?\b|bilhoes?\b|reais\b|real\b)?|"
    r"\b" + _NUM_EXT + r"\s+(?:mil|milhoes?|bilhoes?)\b")
_R_NUM_EXT = re.compile(r"\b" + _NUM_EXT + r"\s+" + _SUBST + r"\b")
_R_LISTA = re.compile(
    r"\b(?:tres|quatro|cinco|seis|sete|oito|nove|dez|\d+)\s+(?:dicas?|motivos?|razoes|erros?|formas?|maneiras?|"
    r"tipos?|coisas|pilares|segredos?|mitos?|verdades|opcoes|caminhos?|regras?|sinais|beneficios?|direitos?|"
    r"documentos?|requisitos?|habitos?|ferramentas?|perguntas?)\b|\b(?:lista|checklist|topicos?)\b")
# "Primeiro," enumera; "segundo o STF" / "na segunda-feira" nao: o ordinal vale no inicio da frase ou antes de virgula
_R_ORDINAL = re.compile(r"(?:^|(?<=[.!?] ))(?:primeiro|primeira|segundo|segunda|terceiro|terceira|quarto|quarta|quinto|quinta)\b(?!\s+(?:o|a|os|as)\b)|"
                        r"\b(?:primeiro|primeira|segundo|segunda|terceiro|terceira|quarto|quarta|quinto|quinta)(?=,)|"
                        r"\b(?:por fim|por ultimo|em primeiro lugar|em segundo lugar|em terceiro lugar)\b")
_R_PASSOS = re.compile(r"\b(?:passo|passos|etapa|etapas|como fazer|como funciona|em seguida|depois disso|logo depois)\b")
_R_COMPARA = re.compile(r"\b(?:diferenca|diferencas|versus|vs|ao contrario|em vez de|ao inves de|"
                        r"melhor que|pior que|comparado|comparacao|antes e depois|de um lado|"
                        r"do outro lado|por outro lado)\b")
_R_PRAZO = re.compile(r"\b(?:prazo|prazos|vence|vencimento|decadencia|prescricao|prescreve|ate o dia|data limite|"
                      r"(?:dentro de|em ate|a partir de|ate)\s+(?:\d+|" + _NUM_EXT + r"))\b")
_R_PRAZO_UNID = re.compile(r"\b(?:\d+|" + _NUM_EXT + r")\s+(?:dias?|meses|mes|anos?|semanas?|horas?)\b")
_R_CONCEITO = re.compile(r"\b(?:significa|chama-se|chamado de|e quando|ou seja|conceito|definicao|o que e|"
                         r"quer dizer|nada mais e)\b")
_R_CITACAO = re.compile(r"\b(?:artigo|art\.?|lei|decreto|sumula|clt|cpc|cpp|cdc|constituicao|stf|stj|tst|trf|trt|"
                        r"inss|fgts|oab|codigo civil|codigo penal|medida provisoria|resolucao|portaria|cnh|cpf|cnpj)\b")
_R_CHAMADA = re.compile(r"\b(?:link na bio|link|comente|compartilhe|siga|me segue|inscreva|se inscreva|clique|"
                        r"chama no|fale comigo|entre em contato|agende|manda mensagem|whatsapp)\b")
CHAMADA_APOS = 0.75             # a chamada para acao so vale no fim do video

# gatilhos que sozinhos NAO bastam (muito comuns na fala): precisam de um segundo sinal ou de numero
_FRACOS = {"conceito"}


def _frases(palavras: list[dict]) -> list[dict]:
    """Frases por pontuacao final ou pausa >= PAUSA_FRASE. Cada uma guarda os indices das palavras."""
    out, atual, ant_fim = [], [], None
    for n, w in enumerate(palavras):
        if w.get("type") == "spacing":
            continue
        t = str(w.get("text") or "").strip()
        if not t:
            continue
        s, e = float(w["start"]), float(w["end"])
        if atual and ant_fim is not None and s - ant_fim >= PAUSA_FRASE:
            out.append(atual)
            atual = []
        atual.append((n, t, s, e))
        ant_fim = e
        if t[-1:] in ".!?":
            out.append(atual)
            atual = []
    if atual:
        out.append(atual)
    return [{"i0": f[0][0], "i1": f[-1][0], "t0": f[0][2], "t1": f[-1][3],
             "texto": " ".join(x[1] for x in f), "palavras": f} for f in out]


def _gatilhos(texto: str) -> list[tuple[str, str, int]]:
    """(tipo, trecho que disparou, posicao na frase normalizada)."""
    n = _norm(texto)
    achados: list[tuple[str, str, int]] = []
    for tipo, rx in (("numero", _R_NUMERO), ("numero", _R_NUM_EXT), ("lista", _R_LISTA), ("passos", _R_ORDINAL),
                     ("passos", _R_PASSOS), ("comparacao", _R_COMPARA), ("prazo", _R_PRAZO),
                     ("prazo", _R_PRAZO_UNID), ("conceito", _R_CONCEITO), ("citacao", _R_CITACAO),
                     ("chamada", _R_CHAMADA)):
        for m in rx.finditer(n):
            trecho = m.group(0).strip(" .,;:!?")
            if trecho:
                achados.append((tipo, trecho, m.start()))
    return achados


def _indice_da_palavra(f: dict, pos: int, norm_texto: str) -> int:
    """Indice (na transcricao) da palavra em que `pos` (posicao na frase normalizada) cai."""
    acum = 0
    for n, t, _s, _e in f["palavras"]:
        tam = len(_norm(t))
        if pos < acum + tam + 1:
            return n
        acum += tam + 1
    return f["palavras"][-1][0]


def _tempo_da_palavra(palavras: list[dict], i: int) -> float:
    return float(palavras[i]["start"])


def _valores_citados(texto: str) -> list[str]:
    """Os valores que a pessoa disse, na grafia dela: numeros, percentuais, moeda, artigos, leis."""
    vals, ocupado = [], []
    for m in re.finditer(r"\(?\d{2}\)?\s?\d{4,5}[-\s]?\d{4}\b", texto):             # telefone nao e valor
        ocupado.append(m.span())
    # a norma primeiro ("artigo 477", "lei 8.213"): o numero dela nao e um valor a parte
    for m in re.finditer(r"(?i)\b(?:art(?:igo|\.)?\s*\d+[\w\-ºª.]*|lei\s*(?:n[ºo°.]?\s*)?\d[\d.]*(?:/\d+)?|"
                         r"s[úu]mula\s*(?:n[ºo°.]?\s*)?\d+|decreto\s*(?:n[ºo°.]?\s*)?\d[\d.]*(?:/\d+)?)", texto):
        ocupado.append(m.span())
        v = m.group(0).strip(" .,")
        if v and v not in vals:
            vals.append(v)
    for m in re.finditer(r"(?:R\$\s*)?\d[\d.,]*\s*(?:%|por cento\b|mil\b|milh(?:ão|ões)\b|bilh(?:ão|ões)\b|reais\b|"
                         r"(?:dias?|meses|mês|anos?|semanas?|horas?)\b)?", texto):
        if any(a <= m.start() < b for a, b in ocupado):
            continue
        v = m.group(0).strip(" .,")
        if v and v not in vals:
            vals.append(v)
    return vals


_NORMAS = {"artigo", "art", "lei", "decreto", "sumula", "resolucao", "portaria", "medida"}


def _tipo_e_layout(tipos: list[str], dur: float, tem_numero: bool, norma: bool = False) -> tuple[str, str]:
    """Regra de decisao, na ordem. A mais especifica vence."""
    c = set(tipos)
    if norma and not ({"lista", "passos", "comparacao", "prazo"} & c):
        return "citacao", "sobreposicao"         # "artigo 477": o numero faz parte da norma, nao e um valor
    if "lista" in c or "passos" in c:
        return ("lista" if "lista" in c else "passos"), ("tela_dividida" if dur >= DIVISAO_MIN else "sobreposicao")
    if "comparacao" in c:
        return "comparacao", ("tela_dividida" if dur >= DIVISAO_MIN else "sobreposicao")
    if "prazo" in c:
        return "prazo", "sobreposicao"
    if "numero" in c:
        # numero com contexto (e uma segunda ideia) ganha espaco; numero solto e um card pequeno
        return "numero", ("tela_dividida" if (dur >= DIVISAO_MIN and len(c) > 1) else "sobreposicao")
    if "citacao" in c:
        return "citacao", "sobreposicao"
    if "conceito" in c:
        return "conceito", ("tela_dividida" if dur >= DIVISAO_MIN else "sobreposicao")
    return sorted(c)[0], "so_apresentador"


def _confianca(tipos: list[str], qtd: int, dur: float) -> float:
    base = {"lista": 0.8, "passos": 0.75, "comparacao": 0.75, "prazo": 0.7, "numero": 0.65, "citacao": 0.6,
            "conceito": 0.5}.get(tipos[0], 0.5)
    base += 0.08 * (len(set(tipos)) - 1) + 0.04 * (qtd - 1)
    if dur < 1.5:
        base -= 0.1
    return round(max(0.2, min(0.95, base)), 2)


def analisar(palavras: list[dict], duracao: float | None = None) -> dict:
    """Momentos que pedem explicacao visual. `palavras`: lista de `words` do transcricao.json (tempo da fonte)."""
    frases = _frases(palavras)
    if duracao is None:
        duracao = max((float(w["end"]) for w in palavras if "end" in w), default=0.0)
    bruto = []
    for k, f in enumerate(frases):
        n = _norm(f["texto"])
        achados = _gatilhos(f["texto"])
        if k == 0 and f["t0"] < GANCHO_ATE:
            # a primeira frase e o gancho: fica com a pessoa so ate GANCHO_ATE (o resto da frase segue a analise normal)
            g = {**f, "t1": min(f["t1"], GANCHO_ATE)}
            bruto.append(dict(tipo="gancho", layout="so_apresentador", f=g, achados=[], i=f["i0"], tipos=["gancho"]))
        # gatilho dito nos primeiros segundos fica com a pessoa
        achados = [a for a in achados if _tempo_da_palavra(palavras, _indice_da_palavra(f, a[2], n)) >= GANCHO_ATE]
        if not achados:
            continue
        tipos = [a[0] for a in achados]
        if "chamada" in tipos and f["t0"] < CHAMADA_APOS * duracao:
            achados = [a for a in achados if a[0] != "chamada"]            # "link"/"agende" no meio nao e chamada final
            tipos = [a[0] for a in achados]
            if not achados:
                continue
        eh_chamada = "chamada" in tipos
        visuais = [a for a in achados if a[0] not in ("chamada",)]
        # conceito sozinho e fraco: so vale se vier com outro sinal
        if visuais and set(a[0] for a in visuais) <= _FRACOS and len(visuais) < 2:
            visuais = []
        if eh_chamada and not visuais:
            bruto.append(dict(tipo="chamada", layout="so_apresentador", f=f, achados=achados, i=f["i0"],
                              tipos=["chamada"]))
            continue
        if not visuais:
            continue
        primeiro = min(visuais, key=lambda a: a[2])
        bruto.append(dict(tipo=None, layout=None, f=f, achados=visuais, tipos=[a[0] for a in visuais],
                          i=_indice_da_palavra(f, primeiro[2], n)))

    # enumeracoes (primeiro... segundo...) em frases vizinhas viram UM momento
    momentos, atual = [], None
    for b in bruto:
        if b["layout"] == "so_apresentador":
            if atual:
                momentos.append(atual)
                atual = None
            momentos.append(b | {"fim": b["f"]["t1"], "ini": b["f"]["t0"], "frases": [b["f"]]})
            continue
        ini = _tempo_da_palavra(palavras, b["i"])
        if (atual is not None and ini - atual["fim"] <= 1.5 and
                b["f"]["t1"] + FOLGA_FIM - atual["ini"] <= JANELA_LISTA_MAX and
                ({"passos", "lista"} & set(atual["tipos"])) and ({"passos", "lista"} & set(b["tipos"]))):
            atual["tipos"] += b["tipos"]
            atual["achados"] += b["achados"]
            atual["frases"].append(b["f"])
            atual["fim"] = b["f"]["t1"]
            continue
        if atual:
            momentos.append(atual)
        atual = b | {"ini": ini, "fim": b["f"]["t1"], "frases": [b["f"]]}
    if atual:
        momentos.append(atual)

    saida = []
    for m in momentos:
        if m["layout"] == "so_apresentador":
            saida.append({"tipo": m["tipo"], "layout": "so_apresentador", "t0": round(m["ini"], 2), "t1": round(m["fim"], 2),
                          "literal": " ".join(f["texto"] for f in m["frases"]), "valores": [],
                          "motivo": "gancho: os primeiros segundos ficam com a pessoa" if m["tipo"] == "gancho"
                                    else "chamada para acao: a pessoa fala direto para a camera",
                          "confianca": 0.7})
            continue
        t0 = m["ini"]
        t1 = max(m["fim"] + FOLGA_FIM, t0 + JANELA_MIN)
        enumeracao = len(m["frases"]) > 1 and bool({"lista", "passos"} & set(m["tipos"]))
        t1 = min(t1, t0 + (JANELA_LISTA_MAX if enumeracao else JANELA_MAX), duracao or t1)
        dur = t1 - t0
        if dur < 1.0:
            continue
        norma = any(a[0] == "citacao" and a[1].split()[0].rstrip(".") in _NORMAS for a in m["achados"])
        tipo, layout = _tipo_e_layout(m["tipos"], dur, "numero" in m["tipos"], norma)
        literal = " ".join(f["texto"] for f in m["frases"])
        gat = []
        for a in m["achados"]:
            if a[1] not in gat:
                gat.append(a[1])
        valores = _valores_citados(literal)
        item = {"tipo": tipo, "layout": layout, "t0": round(t0, 2), "t1": round(t1, 2),
                "literal": literal, "valores": valores, "gatilhos": gat,
                "motivo": _motivo(tipo, layout, gat),
                "confianca": _confianca(m["tipos"], len(m["achados"]), dur)}
        # os valores a mais de um numero soltos pedem um grafico, mas o agente rotula (nao ha como saber o que cada um mede)
        sug = sugerir_motion(tipo, valores, m["frases"], round(t0, 2))
        if sug:
            item["motion"] = sug
        saida.append(item)

    saida = _limitar(saida, duracao)
    return {"versao": VERSAO, "duracao": round(float(duracao or 0.0), 2), "momentos": saida,
            "resumo": _resumo(saida, duracao)}


def _numero_falado(valor: str) -> dict | None:
    """"40 por cento" -> {ate: 40, sufixo: "%"}; "R$ 5 mil" -> {ate: 5, prefixo: "R$ ", sufixo: " mil"};
    "30 dias" -> {ate: 30, sufixo: " dias"}. So devolve o que esta escrito: nada de conta nem arredondamento."""
    m = re.fullmatch(r"(?i)(R\$\s*)?(\d[\d.,]*)\s*(%|por cento|mil|milh(?:ão|ões)|bilh(?:ão|ões)|reais|"
                     r"dias?|meses|mês|anos?|semanas?|horas?)?", valor.strip())
    if not m:
        return None
    bruto = m.group(2)
    try:
        # "1.412" e "1,5": o ponto e milhar quando vem seguido de 3 digitos; a virgula e decimal
        num = float(bruto.replace(".", "").replace(",", ".")) if re.search(r"\.\d{3}\b", bruto) else float(bruto.replace(",", "."))
    except ValueError:
        return None
    un = (m.group(3) or "").lower()
    sufixo = {"%": "%", "por cento": "%"}.get(un, (" " + un) if un else "")
    out = {"ate": int(num) if num.is_integer() else num}
    if m.group(1):
        out["prefixo"] = "R$ "
    if sufixo:
        out["sufixo"] = sufixo
    return out


def _itens_da_enumeracao(frases: list[dict], t0: float) -> list[dict]:
    """Um item por frase falada, com o texto da propria fala (sem a palavra ordinal) e o instante em que
    foi dito, relativo ao inicio do motion: o item acende na hora certa."""
    itens = []
    for f in frases:
        txt = re.sub(r"(?i)^(?:primeiro|primeira|segundo|segunda|terceiro|terceira|quarto|quarta|quinto|quinta)\s*,?\s*", "",
                     f["texto"]).strip(" .,;!")
        if not txt:
            continue
        if len(txt) > 40:
            txt = txt[:40].rsplit(" ", 1)[0]
        itens.append({"texto": txt[:1].upper() + txt[1:], "t": round(max(0.0, f["t0"] - t0), 2)})
    return itens


def sugerir_motion(tipo: str, valores: list[str], frases: list[dict], t0: float) -> dict | None:
    """Qual motion da biblioteca ilustra o momento e com que props, usando SO o que foi dito.
    `faltam` lista o que o agente precisa preencher a partir do `literal` (nunca inventar)."""
    if tipo in ("numero", "prazo"):
        for v in valores:
            n = _numero_falado(v)
            if n and not re.match(r"(?i)^(art|lei|s[úu]mula|decreto)", v):
                return {"tipo": "contador", "args": {"de": 0, **n}, "faltam": ["legenda (o que o numero mede, em poucas palavras)"]}
        return None
    if tipo in ("lista", "passos"):
        itens = _itens_da_enumeracao(frases, t0)
        if len(itens) >= 2:
            return {"tipo": "checklist", "args": {"itens": itens[:8]}, "faltam": ["titulo (opcional)"]}
        return None
    if tipo == "comparacao":
        return {"tipo": "comparacao", "args": {}, "faltam": ["a_titulo", "a_itens", "b_titulo", "b_itens (do que foi dito)"]}
    if tipo == "citacao":
        return {"tipo": "card_noticia", "args": {"variante": "manchete"},
                "faltam": ["titulo (a norma exatamente como falada)", "veiculo (o orgao citado, se houve)"]}
    return None


def _motivo(tipo: str, layout: str, gat: list[str]) -> str:
    ex = ", ".join('"%s"' % g for g in gat[:3])
    txt = {"lista": "enumeracao falada", "passos": "sequencia de passos", "comparacao": "comparacao entre dois lados",
           "prazo": "prazo ou tempo citado", "numero": "numero ou valor citado", "citacao": "norma ou orgao citado",
           "conceito": "definicao de um conceito"}.get(tipo, tipo)
    cab = {"tela_dividida": "cabe a tela dividida", "sobreposicao": "card pequeno acima da cabeca"}.get(layout, "")
    return "%s (%s)%s" % (txt, ex, "; " + cab if cab else "")


def _limitar(momentos: list[dict], duracao: float) -> list[dict]:
    """Sem sobreposicao, com respiro entre eles e com no maximo FRACAO_MAX do video ocupado."""
    elem = sorted((m for m in momentos if m["layout"] != "so_apresentador"), key=lambda m: m["t0"])
    pessoa = [m for m in momentos if m["layout"] == "so_apresentador"]
    mantidos: list[dict] = []
    for m in elem:
        if mantidos and m["t0"] < mantidos[-1]["t1"] + INTERVALO_MIN:
            ult = mantidos[-1]
            # o mais confiavel fica; o outro e descartado (o agente ainda ve a fala no transcricao)
            if m["confianca"] > ult["confianca"]:
                mantidos[-1] = m
            continue
        mantidos.append(m)
    if duracao:
        teto = FRACAO_MAX * duracao
        while len(mantidos) > 1 and sum(m["t1"] - m["t0"] for m in mantidos) > teto:
            mantidos.remove(min(mantidos, key=lambda m: m["confianca"]))
        if mantidos and mantidos[0]["t1"] - mantidos[0]["t0"] > max(teto, JANELA_MIN):
            # video curto: o unico momento fica, com a janela proporcional (nunca menor que JANELA_MIN)
            m = mantidos[0]
            m["t1"] = round(m["t0"] + max(teto, JANELA_MIN), 2)
            if m["layout"] == "tela_dividida" and m["t1"] - m["t0"] < DIVISAO_MIN:
                m["layout"] = "sobreposicao"
                m["motivo"] = m["motivo"].replace("cabe a tela dividida", "card pequeno acima da cabeca")
    return sorted(mantidos + pessoa, key=lambda m: m["t0"])


def _resumo(momentos: list[dict], duracao: float) -> dict:
    com = [m for m in momentos if m["layout"] != "so_apresentador"]
    ocup = sum(m["t1"] - m["t0"] for m in com)
    por = {}
    for m in com:
        por[m["layout"]] = por.get(m["layout"], 0) + 1
    return {"momentos_com_elemento": len(com), "por_layout": por,
            "segundos_com_elemento": round(ocup, 1),
            "fracao_do_video": round(ocup / duracao, 2) if duracao else 0.0}


def chave(palavras: list[dict], duracao: float = 0.0) -> str:
    """Identifica a transcricao, a duracao e as regras (cache da analise)."""
    h = hashlib.sha256()
    h.update(repr((VERSAO, round(float(duracao or 0.0), 2), JANELA_MIN, JANELA_MAX, JANELA_LISTA_MAX, FOLGA_FIM, DIVISAO_MIN,
                   INTERVALO_MIN, FRACAO_MAX, GANCHO_ATE, CHAMADA_APOS)).encode())
    h.update(json.dumps([(w.get("text"), w.get("start"), w.get("end")) for w in palavras],
                        ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()[:16]
