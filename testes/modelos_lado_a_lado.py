"""Cada modelo aplicado numa copia do "Video saidinha", lado a lado com a
referencia (quando ha). Gasta so CPU (sem API).

    python testes/modelos_lado_a_lado.py [--so ref1-estudio-roxo,...]

Para cada modelo: copia o projeto para _tmp/base_modelos (com o Remotion
INSTALADO copiado de _tmp/base_etapa4 -- rode antes
`testes/instalar_remotion_base.py`), aplica o modelo (a mesma ferramenta do
chat), poe os elementos da biblioteca premium que o modelo usa (titulo,
cartao da noticia, destaque, juridico/contador, checklist, transicao -- os
mesmos que o agente escolheria, nos padroes do modelo), espera a fila de
render, compoe os quadros (app.quadro_composto) e monta uma folha PNG:
[quadro da referencia] | [nosso em t1] | ... Saida:
_relatorios/modelos-<data>/<modelo>.png + index.html.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASE_REAL = Path(r"D:\VOX Videos")
PID = "20261010-193731-9d87"
BASE = RAIZ / "_tmp" / "base_modelos"
REFS = RAIZ / "_referencias" / "analise"
# quadro da referencia com legenda e elemento, escolhido olhando as folhas
QUADRO_REF = {"ref1": "ref1/exemplos/21.50s.png", "ref2": "ref2/exemplos/07.50s.png",
              "ref3": "ref3/exemplos/09.00s.png", "ref4": "ref4/exemplos/01.00s.png"}
BASE_REMOTION = RAIZ / "_tmp" / "base_etapa4"
INSTANTES = (1.2, 4.0, 7.6, 11.6, 16.0)
MANCHETE = ("'Saidinha de Dia das Crianças' libera presos no DF", "G1", "07/10/2026",
            "https://g1.globo.com/exemplo")
ESPERA_FILA_S = 420


def esperar_fila(remotion, limite_s: int = ESPERA_FILA_S) -> float:
    """Espera a fila do Remotion esvaziar (render em segundo plano); devolve
    os segundos esperados."""
    t0 = time.time()
    while time.time() - t0 < limite_s:
        r = remotion.FILA.resumo()
        if not r["na_fila"] and not r["renderizando"]:
            return time.time() - t0
        time.sleep(1.0)
    raise RuntimeError("a fila de motion nao esvaziou em %d s" % limite_s)


def elementos_premium(ferramentas, ctx, modelo: dict) -> list[str]:
    """Insere, pelos padroes do modelo, o que o agente inseriria: um elemento
    de cada tipo que o modelo declara em motion_padrao, em instantes fixos
    (os INSTANTES das folhas). Devolve o que entrou/falhou."""
    mp = modelo.get("motion_padrao") or {}
    cad = modelo.get("cadencia") or {}
    saiu = []
    if (cad.get("max_simultaneos") or 1) <= 0:
        return ["(modelo sem elementos)"]
    pedidos = [("titulo", {"t0": 2.6, "t1": 5.6, "texto": "Saidinha de *outubro*: o que muda",
                           "kicker": "ENTENDA" if (mp.get("titulo") or {}).get("estilo") == "serif" else
                           ((mp.get("titulo") or {}).get("kicker") and "1") or ""})]
    if "destaque" in mp:
        # na caixa da legenda DESTE modelo NO INSTANTE (na tela dividida a
        # legenda esta na divisa): e o que camadas.caixa_de calcula
        pedidos.append(("destaque", {"t0": 3.2, "t1": 4.8, "_na_legenda": 3.5,
                                     "largura": 0.34, "forcar_posicao": True}))
    if "card_noticia" in mp:
        pedidos.append(("card_noticia", {"t0": 6.0, "t1": 9.5, "titulo": MANCHETE[0], "veiculo": MANCHETE[1],
                                         "data": MANCHETE[2], "dominio": "g1.globo.com"}))
    if "transicao" in mp:
        pedidos.append(("transicao", {"t0": 9.5, "t1": 10.0}))
    if "juridico" in mp:
        pedidos.append(("juridico", {"t0": 10.2, "t1": 13.4, "item": "balanca"}))
    elif "contador" in mp:
        pedidos.append(("contador", {"t0": 10.2, "t1": 13.4, "de": 0, "ate": 3000, "sufixo": " presos",
                                     "legenda": "saíram na saidinha"}))
    if "checklist" in mp:
        pedidos.append(("checklist", {"t0": 14.4, "t1": 18.4, "titulo": "O que fazer",
                                      "itens": [{"texto": "Conferir o alvará", "t": 0.3},
                                                {"texto": "Avisar a família", "t": 1.4},
                                                {"texto": "Voltar no prazo", "t": 2.5}]}))
    elif "lower_third" in mp:
        pedidos.append(("lower_third", {"t0": 14.4, "t1": 18.4, "nome": "Dra. Letícia Matias", "cargo": "Advogada · OAB/DF"}))
    import camadas
    for tipo, args in pedidos:
        if args.get("_na_legenda") is not None:
            t_ = args.pop("_na_legenda")
            cl = camadas.caixa_de(ctx["projeto"](), {**ctx, "_instante": t_}, "legenda", {}) or [0.06, 0.70, 0.88, 0.09]
            args.update(x=0.5, y=round(cl[1] + cl[3] * 0.55, 3), altura=round(max(0.04, cl[3] * 0.7), 3))
        try:
            r, _ = ferramentas.executar("adicionar_motion", {"tipo": tipo, **args}, ctx)
            saiu.append("%s: %s" % (tipo, r[:70]))
        except ferramentas.ErroFerramenta as e:
            saiu.append("%s FALHOU: %s" % (tipo, e))
    return saiu


def preparar_base():
    """Base propria: projeto copiado da base real (sempre fresco) e o Remotion
    instalado copiado da base_etapa4 (uma vez; 454 MB)."""
    if not (BASE_REMOTION / "Remotion").exists():
        raise SystemExit("instale o Remotion na base de teste antes: python testes/instalar_remotion_base.py")
    if (BASE / "Projetos" / PID).exists():
        shutil.rmtree(BASE / "Projetos" / PID)
    (BASE / "Projetos").mkdir(parents=True, exist_ok=True)
    (BASE / "Cache" / "projetos").mkdir(parents=True, exist_ok=True)
    (BASE / "Config").mkdir(exist_ok=True)
    shutil.copytree(BASE_REAL / "Projetos" / PID, BASE / "Projetos" / PID)
    if (BASE_REAL / "Cache" / "projetos" / PID).exists() and not (BASE / "Cache" / "projetos" / PID).exists():
        shutil.copytree(BASE_REAL / "Cache" / "projetos" / PID, BASE / "Cache" / "projetos" / PID)
    if not (BASE / "Remotion").exists():
        shutil.copytree(BASE_REMOTION / "Remotion", BASE / "Remotion")
    cfg = BASE_REMOTION / "Config" / "config.json"
    if cfg.exists() and not (BASE / "Config" / "config.json").exists():
        shutil.copy(cfg, BASE / "Config" / "config.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--so", default="")
    a = ap.parse_args()
    preparar_base()
    os.environ["VOX_DIR_BASE"] = str(BASE)
    sys.path.insert(0, str(RAIZ / "backend")); sys.path.insert(0, str(RAIZ / "motor"))
    import app  # noqa: E402
    import ferramentas  # noqa: E402
    import modelos  # noqa: E402
    import remotion  # noqa: E402
    from PIL import Image, ImageDraw, ImageFont  # noqa: E402
    if not remotion.disponivel():
        raise SystemExit("Remotion nao esta pronto nesta base: %s" % remotion.estado()["motivo"])

    saida = RAIZ / "_relatorios" / ("modelos-" + time.strftime("%Y-%m-%d"))
    saida.mkdir(parents=True, exist_ok=True)
    d = BASE / "Projetos" / PID
    original = (d / "project.json").read_text(encoding="utf-8")
    fonte = ImageFont.truetype(str(RAIZ / "_fontes" / "Inter.ttf"), 22)
    quais = [x for x in a.so.split(",") if x.strip()]
    linhas_html = []
    for m in modelos.listar():
        if quais and m["id"] not in quais:
            continue
        (d / "project.json").write_text(original, encoding="utf-8")
        _, ctx = app._ctx_chat(PID)
        p = ctx["projeto"]()
        # limpa o que ja havia de camadas do projeto copiado
        ferramentas.executar("limpar_camadas", {"manter": ["legenda", "marca"]}, ctx)
        resumo, _ = ferramentas.executar("aplicar_modelo", {"nome": m["id"]}, ctx)
        t_ini = time.time()
        entrou = elementos_premium(ferramentas, ctx, m)
        esperou = esperar_fila(remotion)
        print("  %s: %d motion em %.0f s (fila %.0f s)" % (m["id"], len(entrou), time.time() - t_ini, esperou))
        for e in entrou:
            print("    -", e)
        # o estado final (ok/falhou + arquivo) e gravado no project.json pela fila
        _, ctx = app._ctx_chat(PID)
        falhas = [x for x in (ctx["projeto"]().get("motion") or []) if x.get("estado") != "ok"]
        for x in falhas:
            print("    MOTION NAO FICOU PRONTO:", x.get("id"), x.get("tipo"), x.get("estado"), x.get("erro"))
        nossos = []
        for t in INSTANTES:
            try:
                nossos.append(Image.open(app.quadro_composto(PID, t)).convert("RGB"))
            except Exception as e:
                print("quadro falhou", m["id"], t, e)
        ref = None
        if m.get("referencia") and (REFS / QUADRO_REF[m["referencia"]]).exists():
            ref = Image.open(REFS / QUADRO_REF[m["referencia"]]).convert("RGB")
        H = 960
        paineis = ([ref] if ref else []) + nossos
        larguras = [int(im.width * H / im.height) for im in paineis]
        folha = Image.new("RGB", (sum(larguras) + 12 * (len(paineis) + 1), H + 70), (18, 18, 20))
        dr = ImageDraw.Draw(folha)
        x = 12
        rotulos = (["referência %s" % m["referencia"]] if ref else []) + ["VOX · %s · %.1f s" % (m["nome"], t) for t in INSTANTES[:len(nossos)]]
        for im, w, rot in zip(paineis, larguras, rotulos):
            folha.paste(im.resize((w, H)), (x, 50))
            dr.text((x, 14), rot, font=fonte, fill=(230, 230, 230))
            x += w + 12
        arq = saida / (m["id"] + ".png")
        folha.save(arq)
        print("ok", m["id"], "->", arq.name, "|", resumo[:90])
        linhas_html.append('<h2>%s <small>%s</small></h2><p>%s</p><p><small>%s</small></p><img src="%s" style="max-width:100%%">'
                           % (m["nome"], m.get("referencia") or "", m.get("descricao", ""),
                              " · ".join(e.split(":")[0] for e in entrou), arq.name))
    (saida / "index.html").write_text("<!doctype html><meta charset=utf-8><title>Modelos lado a lado</title>"
                                      "<body style='background:#111;color:#eee;font-family:Inter,sans-serif;padding:16px'>"
                                      "<h1>Modelos do VOX aplicados ao Vídeo saidinha</h1>" + "\n".join(linhas_html),
                                      encoding="utf-8")
    (d / "project.json").write_text(original, encoding="utf-8")
    print("folhas em", saida)


if __name__ == "__main__":
    main()
