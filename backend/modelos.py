"""Modelos de edicao: um conjunto de escolhas de estilo que se aplica a um
projeto sem mexer nos cortes, nas falas nem nos textos ja inseridos.

Um modelo e um JSON com:
  nome, descricao
  legenda   {estilo, ajustes}            -> p["legenda"] (cortes e transcricao ficam)
  marca     {estilo, cor, cor_fundo, fonte, instagram, opacidade, pos?}
            (o @ em si -- `arroba` -- e da pessoa, nao do modelo)
  tema      {cor, cor_destaque, fonte}   -> p["tema"]: cores padrao do que
            o agente insere depois (icones, manchetes, motion)
  fundo     {modo, cor...}               -> p["fundo"]
  auto      {zoom_dinamico, zoom_intensidade}
  animacao  {icone: {entrada, saida}, imagem: {...}} padrao das camadas novas
  recolorir true: icones ja na tela passam para a cor de destaque do tema

Os modelos do VOX ficam em presets/modelos/*.json (vao no instalador); os
da pessoa em <base>/Config/modelos/*.json ("salvar como meu modelo").
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import caminhos
import locais

PASTA_VOX = caminhos.RAIZ / "presets" / "modelos"
CAMPOS_MARCA = ("estilo", "cor", "cor_fundo", "fonte", "instagram", "opacidade", "pos", "tamanho")
CAMPOS_AUTO = ("zoom_dinamico", "zoom_intensidade")


class ErroModelo(ValueError):
    pass


def pasta_pessoa() -> Path:
    return locais.DADOS / "modelos"


def _slug(nome: str) -> str:
    s = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    if not s:
        raise ErroModelo("nome do modelo vazio")
    return s[:40]


def _ler(f: Path) -> dict | None:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not d.get("nome"):
        return None
    d["id"] = f.stem
    return d


def listar() -> list[dict]:
    fora = []
    for origem, pasta in (("vox", PASTA_VOX), ("meu", pasta_pessoa())):
        if not pasta.exists():
            continue
        for f in sorted(pasta.glob("*.json")):
            d = _ler(f)
            if d:
                fora.append({"id": d["id"], "nome": d["nome"], "descricao": d.get("descricao", ""),
                             "origem": origem, "legenda": (d.get("legenda") or {}).get("estilo"),
                             "referencia": d.get("referencia")})
    return fora


def achar(nome_ou_id: str) -> dict:
    """Pelo id (slug) ou pelo nome, sem acento e sem caixa."""
    alvo = _slug(nome_ou_id)
    cands = []
    for origem, pasta in (("meu", pasta_pessoa()), ("vox", PASTA_VOX)):   # o da pessoa ganha
        if pasta.exists():
            for f in sorted(pasta.glob("*.json")):
                d = _ler(f)
                if d:
                    d["origem"] = origem
                    cands.append(d)
    for d in cands:
        if d["id"] == alvo or _slug(d["nome"]) == alvo:
            return d
    for d in cands:
        if alvo in _slug(d["nome"]) or _slug(d["nome"]) in alvo:
            return d
    raise ErroModelo("nao ha modelo '%s'. Os que existem: %s" % (
        nome_ou_id, ", ".join("%s (%s)" % (c["nome"], c["origem"]) for c in cands) or "nenhum"))


def aplicar(p: dict, modelo: dict) -> tuple[str, dict]:
    """Patch para o projeto. Cortes, transcricao, textos e tempos das camadas
    nao mudam. Devolve (resumo, patch)."""
    patch: dict = {}
    feito = []
    leg = modelo.get("legenda") or {}
    if leg.get("estilo"):
        patch["legenda"] = {"estilo": leg["estilo"], "ajustes": dict(leg.get("ajustes") or {}),
                            "ativa": (p.get("legenda") or {}).get("ativa", True)}
        feito.append("legenda %s" % leg["estilo"])
    m = modelo.get("marca") or {}
    if m:
        atual = dict(p.get("marca") or {})
        novo = {k: v for k, v in m.items() if k in CAMPOS_MARCA}
        if novo:
            atual.update(novo)
            atual.setdefault("ativa", bool(atual.get("arroba")))
            patch["marca"] = atual
            feito.append("@ no estilo %s" % (novo.get("estilo") or atual.get("estilo")))
    if modelo.get("tema"):
        patch["tema"] = dict(modelo["tema"])
        feito.append("tema (cores e fonte)")
    if modelo.get("fundo"):
        patch["fundo"] = {**(p.get("fundo") or {}), **modelo["fundo"]}
        feito.append("fundo %s" % modelo["fundo"].get("modo", ""))
    if modelo.get("auto"):
        patch["auto"] = {**(p.get("auto") or {}), **{k: v for k, v in modelo["auto"].items() if k in CAMPOS_AUTO}}
        feito.append("zoom %s" % ("ligado" if modelo["auto"].get("zoom_dinamico") else "desligado"))
    if modelo.get("animacao"):
        patch["animacao_padrao"] = dict(modelo["animacao"])
    tema = modelo.get("tema") or {}
    if modelo.get("recolorir") and tema.get("cor_destaque") and p.get("elementos"):
        els = []
        n = 0
        for e in p["elementos"]:
            e2 = dict(e)
            if not e2.get("arquivo"):
                e2["cor"] = tema["cor_destaque"]; n += 1
            els.append(e2)
        if n:
            patch["elementos"] = els
            feito.append("%d icone(s) na cor do tema" % n)
    patch["modelo"] = modelo.get("id") or _slug(modelo.get("nome", "modelo"))
    return ("modelo %s aplicado: %s. Cortes, falas e textos ficaram como estavam."
            % (modelo.get("nome"), ", ".join(feito) or "nada a mudar"), patch)


def extrair(p: dict, nome: str, descricao: str = "") -> dict:
    """O modelo que o projeto atual define (o que se repete de um video para outro)."""
    leg = p.get("legenda") or {}
    m = p.get("marca") or {}
    tema = dict(p.get("tema") or {})
    if not tema:
        aj = leg.get("ajustes") or {}
        tema = {"cor": aj.get("cor", "FFFFFF"), "cor_destaque": aj.get("cor_destaque", "FFE600"),
                "fonte": aj.get("fonte") or m.get("fonte") or "Montserrat ExtraBold"}
    return {"nome": str(nome).strip()[:60], "descricao": (descricao or "").strip()[:200],
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "legenda": {"estilo": leg.get("estilo"), "ajustes": dict(leg.get("ajustes") or {})},
            "marca": {k: m[k] for k in CAMPOS_MARCA if k in m},
            "tema": tema,
            "fundo": {k: v for k, v in (p.get("fundo") or {}).items() if k in ("modo", "cor", "desfoque_real")},
            "auto": {k: v for k, v in (p.get("auto") or {}).items() if k in CAMPOS_AUTO},
            "animacao": dict(p.get("animacao_padrao") or {}),
            "recolorir": True}


def salvar(p: dict, nome: str, descricao: str = "") -> dict:
    d = extrair(p, nome, descricao)
    if not nome or not str(nome).strip():
        raise ErroModelo("de um nome ao modelo")
    pasta = pasta_pessoa()
    pasta.mkdir(parents=True, exist_ok=True)
    f = pasta / (_slug(nome) + ".json")
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    d["id"] = f.stem
    d["arquivo"] = str(f)
    return d


def remover(id_: str) -> bool:
    f = pasta_pessoa() / (_slug(id_) + ".json")
    if f.exists():
        f.unlink()
        return True
    return False
