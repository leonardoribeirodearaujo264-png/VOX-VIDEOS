"""Cada modelo aplicado numa copia do "Video saidinha", lado a lado com a
referencia (quando ha). Gasta so CPU (sem API).

    python testes/modelos_lado_a_lado.py [--so ref1-estudio-roxo,...]

Para cada modelo: copia o projeto para _tmp/base_modelos, aplica o modelo
(a mesma ferramenta do chat), poe um icone e uma manchete de exemplo na cor
do tema (o que o agente faria), compoe dois quadros (app.quadro_composto)
e monta uma folha PNG: [quadro da referencia] | [nosso em t1] | [nosso em t2].
Saida: _relatorios/modelos-<data>/<modelo>.png + index.html.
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
INSTANTES = (3.6, 7.2)
MANCHETE = ("'Saidinha de Dia das Crianças' libera presos no DF", "G1", "07/10/2026",
            "https://g1.globo.com/exemplo")


def preparar_base():
    if BASE.exists():
        shutil.rmtree(BASE)
    (BASE / "Projetos").mkdir(parents=True)
    (BASE / "Cache" / "projetos").mkdir(parents=True)
    (BASE / "Config").mkdir()
    shutil.copytree(BASE_REAL / "Projetos" / PID, BASE / "Projetos" / PID)
    if (BASE_REAL / "Cache" / "projetos" / PID).exists():
        shutil.copytree(BASE_REAL / "Cache" / "projetos" / PID, BASE / "Cache" / "projetos" / PID)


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
    import noticia  # noqa: E402
    from PIL import Image, ImageDraw, ImageFont  # noqa: E402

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
        p = ctx["projeto"]()
        cad = p.get("cadencia") or {}
        if (cad.get("max_simultaneos") or 1) > 0:
            # um icone e uma manchete, como o agente faria com este modelo
            ferramentas.executar("adicionar_elemento", {"icone": "gavel", "t0": 2.8, "t1": 5.0}, ctx)
            nome = noticia.desenhar_cartao(d, MANCHETE[0], MANCHETE[1], MANCHETE[2], MANCHETE[3], p.get("tema") or {})
            from agente import mcp_vox  # noqa: F401  (so para garantir o caminho de importacao)
            els = list(ctx["projeto"]().get("elementos") or [])
            arr = ferramentas.posicionar(ctx, ctx["projeto"](), 6.0, 9.5, 0.92, 0.92 * 0.36 * 1080 / 1920,
                                         preferido=(0.5, 0.18))
            anim = (p.get("animacao_padrao") or {}).get("imagem") or {}
            els.append({"id": "imlado", "tipo": "imagem", "arquivo": nome, "t0": 6.0, "t1": 9.5,
                        "escala": round(0.92 * arr["escala"], 4), "x": arr["x"], "y": arr["y"],
                        "entrada": anim.get("entrada") or {"tipo": "deslizar_cima", "dur": 0.4, "ease": "suave"},
                        "saida": anim.get("saida") or {"tipo": "aparecer", "dur": 0.3, "ease": "suave"}, "opacidade": 1.0})
            ctx["aplicar"]({"elementos": els})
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
        linhas_html.append('<h2>%s <small>%s</small></h2><p>%s</p><img src="%s" style="max-width:100%%">'
                           % (m["nome"], m.get("referencia") or "", m.get("descricao", ""), arq.name))
    (saida / "index.html").write_text("<!doctype html><meta charset=utf-8><title>Modelos lado a lado</title>"
                                      "<body style='background:#111;color:#eee;font-family:Inter,sans-serif;padding:16px'>"
                                      "<h1>Modelos do VOX aplicados ao Vídeo saidinha</h1>" + "\n".join(linhas_html),
                                      encoding="utf-8")
    (d / "project.json").write_text(original, encoding="utf-8")
    print("folhas em", saida)


if __name__ == "__main__":
    main()
