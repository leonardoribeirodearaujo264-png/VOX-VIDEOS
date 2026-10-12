"""Os 10 comandos de teste da spec "Edicao profissional" com a API REAL.

    python testes/comandos_reais.py            # todos
    python testes/comandos_reais.py --so 1,3   # alguns

Nao e coletado pelo pytest (gasta dinheiro de verdade). Copia o projeto
"Video saidinha" da base real para _tmp/base_comandos (a base real nao e
tocada), roda cada comando pelo Editar com IA (backend/agente/sessao.py,
a mesma rodada que a tela usa), e grava em _tmp/base_comandos/relatorio:
  * project.json antes e depois de cada comando e os campos que mudaram;
  * um quadro composto (app.quadro_composto) antes e depois, nos instantes
    das camadas mexidas;
  * as acoes, avisos, erros, a resposta final e o custo de cada rodada;
  * relatorio.md com tudo isso.
Perguntas do agente (AskUserQuestion) sao respondidas com a primeira opcao.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASE_REAL = Path(r"D:\VOX Videos")
PID = "20261010-193731-9d87"
BASE = RAIZ / "_tmp" / "base_comandos"
REL = BASE / "relatorio"

COMANDOS = [
    "Muda a cor do @ para dourado e coloca ele embaixo, no centro",
    "Coloca o título em cima da minha cabeça, não no meu rosto",
    "A manchete está em cima da legenda, sobe ela",
    "Faz a manchete entrar deslizando de cima e sair depois de 3 segundos",
    "Aplica o modelo Notícia Urgente",
    "Pesquisa uma notícia real sobre a saidinha de outubro de 2026 e coloca quando eu falar disso",
    "Coloca 3 ícones jurídicos onde fizer sentido, sem tapar meu rosto",
    "Deixa só a legenda e o @, tira o resto",
    "Salva essa edição como meu modelo 'Escritório'",
    "Desfaz o último",
]

# Aceitacao da Etapa 4 (Remotion obrigatorio, elementos premium, texto atras
# da pessoa, troca de cenario): `--lista etapa4`. Roda noutra base
# (_tmp/base_etapa4) para nao misturar com os 10 comandos.
COMANDOS_ETAPA4 = [
    "Aplica o modelo Notícia Urgente e edita no automático",
    "Aplica o modelo Reels Dinâmico e edita no automático",
    "Aplica o modelo Estúdio Roxo e edita no automático",
    "Pesquisa uma notícia real sobre a saidinha de outubro de 2026 e coloca o card da notícia quando eu falar disso",
    "Coloca o título atrás da minha cabeça",
    "Coloca um escritório atrás de mim",
]
LISTAS = {"dez": COMANDOS, "etapa4": COMANDOS_ETAPA4}


def preparar_base(limpar: bool) -> None:
    if limpar and BASE.exists():
        shutil.rmtree(BASE)
    (BASE / "Projetos").mkdir(parents=True, exist_ok=True)
    (BASE / "Cache" / "projetos").mkdir(parents=True, exist_ok=True)
    (BASE / "Config").mkdir(parents=True, exist_ok=True)
    dst = BASE / "Projetos" / PID
    if not dst.exists():
        shutil.copytree(BASE_REAL / "Projetos" / PID, dst)
    cache = BASE / "Cache" / "projetos" / PID
    if not cache.exists() and (BASE_REAL / "Cache" / "projetos" / PID).exists():
        shutil.copytree(BASE_REAL / "Cache" / "projetos" / PID, cache)
    REL.mkdir(parents=True, exist_ok=True)


def esperar_fila(limite_s: int = 600) -> float:
    """Os motion renderizam em segundo plano: espera a fila esvaziar antes de
    compor os quadros, senao o quadro sai sem o que o agente inseriu."""
    import remotion
    t0 = time.time()
    while time.time() - t0 < limite_s:
        r = remotion.FILA.resumo()
        if not r["na_fila"] and not r["renderizando"]:
            return time.time() - t0
        time.sleep(1.0)
    print("   AVISO: fila de motion nao esvaziou em %d s" % limite_s, flush=True)
    return time.time() - t0


def instantes_mexidos(antes: dict, depois: dict) -> list[float]:
    """Meio de cada camada que apareceu ou mudou (ate 4), para os quadros."""
    def mapa(p):
        m = {}
        for lista in ("elementos", "elementos3d", "motion"):
            for e in p.get(lista) or []:
                m[(lista, str(e.get("id")))] = e
        return m
    a, b = mapa(antes), mapa(depois)
    ts = []
    for k, e in b.items():
        if json.dumps(a.get(k), sort_keys=True) != json.dumps(e, sort_keys=True):
            ts.append((float(e.get("t0") or 0) + float(e.get("t1") or 0)) / 2)
    for k, e in a.items():
        if k not in b:
            ts.append((float(e.get("t0") or 0) + float(e.get("t1") or 0)) / 2)
    if json.dumps(antes.get("marca"), sort_keys=True) != json.dumps(depois.get("marca"), sort_keys=True):
        tr = (depois.get("marca") or {}).get("trechos") or []
        ts.append((float(tr[0][0]) + float(tr[0][1])) / 2 if tr else 3.0)
    if json.dumps(antes.get("legenda"), sort_keys=True) != json.dumps(depois.get("legenda"), sort_keys=True):
        ts.append(3.0)
    for campo in ("fundo", "cenario", "auto"):
        if json.dumps(antes.get(campo), sort_keys=True) != json.dumps(depois.get(campo), sort_keys=True):
            dur = float((depois.get("video") or {}).get("duracao") or 10)
            ts += [3.0, round(dur * 0.5, 2)]
    fora = []
    for t in sorted(ts):
        if not fora or abs(t - fora[-1]) > 0.5:
            fora.append(round(t, 2))
    return fora[:4]


async def rodar_comando(app, sessao, ferramentas, i: int, cmd: str) -> dict:
    d, ctx = app._ctx_chat(PID)
    pj = d / "project.json"
    antes = json.loads(pj.read_text(encoding="utf-8"))
    (REL / ("c%02d_antes.json" % i)).write_text(json.dumps(antes, ensure_ascii=False, indent=1), encoding="utf-8")
    eventos, texto = [], ""
    t0 = time.time()
    loop = asyncio.get_running_loop()
    async for linha in sessao.correr(PID, d, ctx, cmd, 0.0, teto_usd=3.0):
        try:
            ev = json.loads(linha[len("data: "):].strip())
        except ValueError:
            continue
        eventos.append(ev)
        if ev.get("tipo") == "texto":
            texto += ev.get("delta", "")
        elif ev.get("tipo") == "pergunta":
            respostas = {}
            for q in ev.get("perguntas") or []:
                ops = q.get("options") or []
                respostas[q.get("question", "?")] = (ops[0].get("label") if ops else "sim")
            loop.call_later(0.5, sessao.responder, PID, respostas)
    seg = time.time() - t0
    seg_fila = esperar_fila()
    depois = json.loads(pj.read_text(encoding="utf-8"))
    (REL / ("c%02d_depois.json" % i)).write_text(json.dumps(depois, ensure_ascii=False, indent=1), encoding="utf-8")
    mudou = ferramentas._mudou(ferramentas._estado(antes), ferramentas._estado(depois))
    # quadros: o estado de antes e reescrito por um instante so para compor
    ts = instantes_mexidos(antes, depois)
    quadros = []
    for t in ts:
        par = {"t": t}
        try:
            pj.write_text(json.dumps(antes, ensure_ascii=False), encoding="utf-8")
            q = app.quadro_composto(PID, t)
            par["antes"] = shutil.copy(q, REL / ("c%02d_antes_%05.2f%s" % (i, t, q.suffix)))
        except Exception as e:
            par["antes_erro"] = str(e)[:200]
        finally:
            pj.write_text(json.dumps(depois, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            q = app.quadro_composto(PID, t)
            par["depois"] = shutil.copy(q, REL / ("c%02d_depois_%05.2f%s" % (i, t, q.suffix)))
        except Exception as e:
            par["depois_erro"] = str(e)[:200]
        quadros.append(par)
    fim = next((e for e in eventos if e.get("tipo") == "fim"), {})
    return {
        "n": i, "comando": cmd, "segundos": round(seg, 1), "segundos_fila_motion": round(seg_fila, 1),
        "motion_nao_pronto": [{"id": m.get("id"), "tipo": m.get("tipo"), "estado": m.get("estado"), "erro": m.get("erro")}
                              for m in (depois.get("motion") or []) if m.get("estado") != "ok"],
        "texto": texto.strip(),
        "acoes": [{"ferramenta": e.get("ferramenta"), "args": e.get("args"), "resumo": e.get("resumo")}
                  for e in eventos if e.get("tipo") == "acao"],
        "avisos": [e.get("texto") for e in eventos if e.get("tipo") == "aviso"],
        "erros": [e.get("texto") for e in eventos if e.get("tipo") == "erro"],
        "perguntas": [e.get("perguntas") for e in eventos if e.get("tipo") == "pergunta"],
        "uso": fim.get("uso"), "mudou": mudou, "quadros": quadros,
    }


def rodar_comando_chat(app, chat_ia, ferramentas, i: int, cmd: str) -> dict:
    """O mesmo comando pelo chat RAPIDO (Messages API direta), para comparar
    com o Editar com IA. Ferramentas 'do navegador' nao sao executadas aqui
    (o runner nao e o navegador): ficam registradas como pendentes."""
    d, ctx = app._ctx_chat(PID)
    pj = d / "project.json"
    antes = json.loads(pj.read_text(encoding="utf-8"))
    (REL / ("chat_c%02d_antes.json" % i)).write_text(json.dumps(antes, ensure_ascii=False, indent=1), encoding="utf-8")
    eventos, texto = [], ""
    t0 = time.time()
    for linha in chat_ia.conversar(pasta=d, projeto_fn=ctx["projeto"], palavras_fn=ctx["palavras"], tempo=0.0,
                                   texto=cmd, resultados=None, ctx=ctx, rodada="chat-%d-%d" % (i, int(t0))):
        try:
            ev = json.loads(linha[len("data: "):].strip())
        except ValueError:
            continue
        eventos.append(ev)
        if ev.get("tipo") == "texto":
            texto += ev.get("delta", "")
    seg = time.time() - t0
    seg_fila = esperar_fila()
    depois = json.loads(pj.read_text(encoding="utf-8"))
    (REL / ("chat_c%02d_depois.json" % i)).write_text(json.dumps(depois, ensure_ascii=False, indent=1), encoding="utf-8")
    mudou = ferramentas._mudou(ferramentas._estado(antes), ferramentas._estado(depois))
    quadros = []
    for t in instantes_mexidos(antes, depois):
        par = {"t": t}
        try:
            pj.write_text(json.dumps(antes, ensure_ascii=False), encoding="utf-8")
            q = app.quadro_composto(PID, t)
            par["antes"] = shutil.copy(q, REL / ("chat_c%02d_antes_%05.2f%s" % (i, t, q.suffix)))
        except Exception as e:
            par["antes_erro"] = str(e)[:200]
        finally:
            pj.write_text(json.dumps(depois, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            q = app.quadro_composto(PID, t)
            par["depois"] = shutil.copy(q, REL / ("chat_c%02d_depois_%05.2f%s" % (i, t, q.suffix)))
        except Exception as e:
            par["depois_erro"] = str(e)[:200]
        quadros.append(par)
    fim = next((e for e in eventos if e.get("tipo") == "fim"), {})
    return {
        "n": i, "comando": cmd, "modo": "chat", "segundos": round(seg, 1), "segundos_fila_motion": round(seg_fila, 1),
        "texto": texto.strip(),
        "acoes": [{"ferramenta": e.get("ferramenta"), "args": e.get("args"), "resumo": e.get("resumo")}
                  for e in eventos if e.get("tipo") == "acao"],
        "avisos": [e.get("texto") for e in eventos if e.get("tipo") == "aviso"],
        "erros": [e.get("texto") for e in eventos if e.get("tipo") == "erro"],
        "perguntas": [e.get("pedidos") for e in eventos if e.get("tipo") == "aguardando_navegador"],
        "uso": fim.get("uso"), "mudou": mudou, "quadros": quadros,
    }


def escrever_relatorio(resultados: list[dict], arquivo: str = "relatorio.md",
                       titulo: str = "Os 10 comandos com a API real") -> None:
    linhas = ["# %s — %s\n" % (titulo, time.strftime("%Y-%m-%d %H:%M")),
              "Projeto: copia de `%s` (Video saidinha) em `%s`.\n" % (PID, BASE)]
    # o SDK devolve o custo ACUMULADO da conversa retomada: o total e o
    # ultimo valor, e o custo de cada comando e a diferenca para o anterior
    total = 0.0
    anterior = 0.0
    for r in resultados:
        uso = r.get("uso") or {}
        acum = float(uso.get("custo_usd") or 0)
        custo = acum - anterior if acum >= anterior else acum
        anterior = acum if acum >= anterior else anterior + acum
        total = anterior
        linhas.append("\n## %d. %s\n" % (r["n"], r["comando"]))
        linhas.append("- tempo: %.0f s (+ %.0f s de fila de render) · custo: US$ %.2f (acumulado %.2f) · turnos: %s · ações: %d" % (
            r["segundos"], r.get("segundos_fila_motion") or 0, custo, acum, uso.get("turnos"), len(r["acoes"])))
        for m in r.get("motion_nao_pronto") or []:
            linhas.append("- MOTION NÃO FICOU PRONTO: %s %s (%s) %s" % (m["id"], m["tipo"], m["estado"], m.get("erro") or ""))
        for a in r["acoes"]:
            linhas.append("- `%s` %s → %s" % (a["ferramenta"], json.dumps(a["args"], ensure_ascii=False)[:160],
                                             (a.get("resumo") or "")[:200]))
        for av in r["avisos"]:
            linhas.append("- aviso: %s" % av)
        for er in r["erros"]:
            linhas.append("- ERRO: %s" % er)
        if r["perguntas"]:
            linhas.append("- perguntou: %s" % json.dumps(r["perguntas"], ensure_ascii=False)[:300])
        linhas.append("- campos do project.json que mudaram: %s" % (", ".join(r["mudou"]) or "nenhum"))
        for q in r["quadros"]:
            linhas.append("- quadro em %.2f s: antes `%s` · depois `%s`" % (
                q["t"], Path(q.get("antes", q.get("antes_erro", "?"))).name, Path(q.get("depois", q.get("depois_erro", "?"))).name))
        linhas.append("- resposta: %s" % (r["texto"] or "(sem texto)"))
    linhas.append("\n**Custo total: US$ %.2f**\n" % total)
    (REL / arquivo).write_text("\n".join(linhas), encoding="utf-8")
    (REL / arquivo.replace(".md", ".json")).write_text(json.dumps(resultados, ensure_ascii=False, indent=1, default=str),
                                                        encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--so", default="", help="numeros dos comandos, ex.: 1,2,5")
    ap.add_argument("--continuar", action="store_true", help="nao recria a base")
    ap.add_argument("--relatorio", action="store_true", help="so reescreve o relatorio a partir de resultados.json")
    ap.add_argument("--chat", action="store_true", help="roda pelo chat Rapido em vez do Editar com IA")
    ap.add_argument("--lista", default="dez", choices=sorted(LISTAS), help="qual lista de comandos")
    a = ap.parse_args()
    global BASE, REL, COMANDOS
    COMANDOS = LISTAS[a.lista]
    if a.lista != "dez":
        BASE = RAIZ / "_tmp" / ("base_" + a.lista)
        REL = BASE / "relatorio"
    if a.relatorio:
        escrever_relatorio(json.loads((REL / "relatorio.json").read_text(encoding="utf-8")))
        print("relatorio reescrito")
        return
    preparar_base(limpar=not a.continuar)
    os.environ["VOX_DIR_BASE"] = str(BASE)
    sys.path.insert(0, str(RAIZ / "backend")); sys.path.insert(0, str(RAIZ / "motor"))
    import app  # noqa: E402
    import chat as chat_ia  # noqa: E402
    import ferramentas  # noqa: E402
    from agente import sessao  # noqa: E402
    quais = [int(x) for x in a.so.split(",") if x.strip()] or list(range(1, len(COMANDOS) + 1))
    resultados = []
    arquivo = "chat_relatorio.md" if a.chat else "relatorio.md"
    titulo = "Os comandos pelo chat Rapido com a API real" if a.chat else "Os 10 comandos com a API real"
    if a.lista == "etapa4":
        titulo = "Aceitacao da Etapa 4 com a API real" + (" (chat Rapido)" if a.chat else " (Editar com IA)")
    if (REL / arquivo.replace(".md", ".json")).exists() and a.continuar:
        resultados = json.loads((REL / arquivo.replace(".md", ".json")).read_text(encoding="utf-8"))
        resultados = [r for r in resultados if r["n"] not in quais]
    for i in quais:
        cmd = COMANDOS[i - 1]
        print("\n=== %d. %s" % (i, cmd), flush=True)
        r = rodar_comando_chat(app, chat_ia, ferramentas, i, cmd) if a.chat else \
            asyncio.run(rodar_comando(app, sessao, ferramentas, i, cmd))
        print("   %.0f s | US$ %.2f | acoes %d | mudou %s" % (r["segundos"], float((r.get("uso") or {}).get("custo_usd") or 0),
                                                         len(r["acoes"]), ", ".join(r["mudou"]) or "nada"), flush=True)
        print("   resposta: %s" % r["texto"][:300], flush=True)
        for er in r["erros"]:
            print("   ERRO:", er, flush=True)
        resultados.append(r)
        resultados.sort(key=lambda x: x["n"])
        escrever_relatorio(resultados, arquivo, titulo)
    print("\nrelatorio em", REL / arquivo)


if __name__ == "__main__":
    main()
