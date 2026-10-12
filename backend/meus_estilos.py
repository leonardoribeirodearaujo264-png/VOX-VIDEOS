"""Meus estilos: o visual de uma versao guardado para reaplicar em outro video.

Fica FORA dos projetos (`locais.DADOS / "meus_estilos" / <id>/estilo.json`,
mais `miniatura.jpg`), para valer em qualquer projeto. Guarda so o visual:
legenda (estilo + ajustes), o estilo da marca (sem o texto do @ -- o @ e de
cada projeto), as props de estilo de cada motion (cores, fonte, variante,
escala; nunca os textos) e as fontes usadas.

Contrato (o kit do agente chama estes nomes):
  listar() -> [{"id","nome","criado_em","miniatura"}]   (mais novo primeiro)
  carregar(id_ou_nome) -> {"id","nome","criado_em","legenda","marca","elementos","fontes"}
  salvar(nome, edicao, miniatura=None, trabalho=None) -> dict
  apagar(id)
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

import locais

ARQUIVO = "estilo.json"
MINIATURA = "miniatura.jpg"

# o @ e o logo sao de cada projeto: da marca so sai o estilo
CAMPOS_MARCA = ("estilo", "cor", "cor_fundo", "fonte", "tamanho", "opacidade", "pos", "x", "y")
# props de estilo de um motion; textos (titulo, texto, itens...) nunca entram
CAMPOS_MOTION = {"variante", "escala", "x", "y", "tema", "estilo", "animacao", "raio", "opacidade",
                 "sombra", "tamanho", "alinhamento", "posicao"}
_ID_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")


def pasta() -> Path:
    return Path(locais.DADOS) / "meus_estilos"


def _slug(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return (s or "estilo")[:40]


def _id(nome: str) -> str:
    h = hashlib.sha1(nome.strip().lower().encode("utf-8")).hexdigest()[:6]
    return "%s-%s" % (_slug(nome), h)


def _ler(d: Path) -> dict | None:
    try:
        return json.loads((d / ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def listar() -> list[dict]:
    out = []
    base = pasta()
    if not base.exists():
        return out
    for d in base.iterdir():
        e = _ler(d) if d.is_dir() else None
        if not e:
            continue
        out.append({"id": e.get("id") or d.name, "nome": e.get("nome") or d.name,
                    "criado_em": e.get("criado_em"),
                    "miniatura": MINIATURA if (d / MINIATURA).exists() else None})
    out.sort(key=lambda e: e.get("criado_em") or "", reverse=True)
    return out


def _achar(id_ou_nome: str) -> Path:
    alvo = str(id_ou_nome or "").strip()
    if not alvo:
        raise KeyError(id_ou_nome)
    base = pasta()
    if _ID_OK.match(alvo) and (base / alvo / ARQUIVO).exists():
        return base / alvo
    for e in listar():
        if e["nome"].strip().lower() == alvo.lower():
            return base / e["id"]
    raise KeyError(id_ou_nome)


def carregar(id_ou_nome: str) -> dict:
    d = _achar(id_ou_nome)
    e = _ler(d)
    if e is None:
        raise KeyError(id_ou_nome)
    return e


def miniatura(id_: str) -> Path | None:
    f = _achar(id_) / MINIATURA
    return f if f.exists() else None


def _props_motion(trab: Path | None, arquivo: str | None) -> dict:
    if not trab or not arquivo:
        return {}
    f = Path(trab) / (arquivo + ".props.json")
    if not f.exists():
        f = (Path(trab) / arquivo).with_suffix(".props.json")
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _so_estilo(props: dict) -> dict:
    out = {}
    for k, v in (props or {}).items():
        if isinstance(v, (dict, list)):
            continue
        if k in CAMPOS_MOTION or k.startswith("cor") or k.startswith("fonte"):
            out[k] = v
    return out


def _fonte_do_preset(estilo: str | None) -> str | None:
    if not estilo:
        return None
    try:
        import motor  # noqa: PLC0415 -- so quando ha preset; o kit pode nao ter o backend inteiro
        for f in Path(motor.PRESETS_LEG).glob("*.json"):
            p = json.loads(f.read_text(encoding="utf-8"))
            if p.get("id", f.stem) == estilo or f.stem == estilo:
                return p.get("fonte")
    except Exception:  # noqa: BLE001 -- sem preset, a fonte so nao entra na lista
        return None
    return None


def extrair(edicao: dict, trabalho: Path | None = None) -> dict:
    """O visual de uma edicao.json (sem textos, sem o @)."""
    ed = edicao or {}
    leg = ed.get("legenda") if isinstance(ed.get("legenda"), dict) else None
    legenda = {"estilo": (leg or {}).get("estilo"), "ajustes": dict((leg or {}).get("ajustes") or {})}
    m = ed.get("marca") if isinstance(ed.get("marca"), dict) else None
    marca = {k: m[k] for k in CAMPOS_MARCA if k in m} if m else None
    elementos: dict = {}
    for c in ed.get("camadas") or []:
        if not isinstance(c, dict) or c.get("tipo") != "motion":
            continue
        pj = _props_motion(trabalho, c.get("arquivo"))
        tipo = pj.get("tipo") or "motion"
        props = pj.get("props") if isinstance(pj.get("props"), dict) else {}
        estilo = _so_estilo(props)
        if estilo and tipo not in elementos:
            elementos[tipo] = estilo
    fontes: list[str] = []
    for f in [legenda["ajustes"].get("fonte"), _fonte_do_preset(legenda["estilo"]), (marca or {}).get("fonte")] + \
             [v for e in elementos.values() for k, v in e.items() if k.startswith("fonte")]:
        if isinstance(f, str) and f.strip() and f not in fontes:
            fontes.append(f)
    return {"legenda": legenda, "marca": marca, "elementos": elementos, "fontes": fontes}


def salvar(nome: str, edicao: dict, miniatura: Path | None = None, trabalho: Path | None = None) -> dict:
    nome = (nome or "").strip()
    if not nome:
        raise ValueError("o estilo precisa de um nome")
    try:
        d = _achar(nome)                  # mesmo nome: sobrescreve
    except KeyError:
        d = pasta() / _id(nome)
    d.mkdir(parents=True, exist_ok=True)
    estilo = {"id": d.name, "nome": nome, "criado_em": datetime.now().isoformat(timespec="seconds"),
              **extrair(edicao, trabalho)}
    (d / ARQUIVO).write_text(json.dumps(estilo, ensure_ascii=False, indent=1), encoding="utf-8")
    if miniatura and Path(miniatura).is_file():
        shutil.copyfile(miniatura, d / MINIATURA)
    return estilo


def apagar(id_: str) -> None:
    d = _achar(id_)
    shutil.rmtree(d)
