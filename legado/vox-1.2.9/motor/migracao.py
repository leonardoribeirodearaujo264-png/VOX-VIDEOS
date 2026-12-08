"""Leva os projetos da pasta do programa para a pasta do usuario.

Roda sozinha na primeira abertura depois da atualizacao. Tres regras:

1. **Nao apaga a origem.** A copia antiga fica onde esta. Se algo der
   errado, o trabalho do cliente continua existindo em dois lugares, e
   perder dado e pior do que gastar disco.
2. **E idempotente.** Cada projeto migrado fica anotado em migracao.json,
   com data e tamanho. Rodar de novo nao recopia nada nem sobrescreve o que
   o cliente ja editou no lugar novo.
3. **Anota antes de copiar.** O registro e gravado a cada projeto, nao no
   fim. Se faltar energia no meio, a proxima abertura retoma de onde parou
   em vez de recomecar.

Conflito (ja existe projeto com o mesmo id no destino) nao e sobrescrito:
fica registrado e o projeto antigo continua so na origem, para o cliente
decidir.
"""

from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path

log = logging.getLogger("vox.migracao")

VERSAO = 1


def _ler_registro(arq: Path) -> dict:
    try:
        d = json.loads(arq.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("versao") == VERSAO:
            return d
    except (OSError, ValueError):
        pass
    return {"versao": VERSAO, "feitos": {}, "conflitos": {}, "inicio": None}


def _gravar_registro(arq: Path, d: dict) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(arq)


def _tamanho(p: Path) -> int:
    try:
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    except OSError:
        return 0


def precisa(origem: Path, destino: Path, registro: Path) -> bool:
    if not origem.exists() or origem.resolve() == destino.resolve():
        return False
    reg = _ler_registro(registro)
    for p in origem.iterdir():
        if p.is_dir() and (p / "project.json").exists():
            if p.name not in reg["feitos"] and p.name not in reg["conflitos"]:
                return True
    return False


def migrar(origem: Path, destino: Path, registro: Path,
           progresso=None) -> dict:
    """Copia o que ainda nao foi copiado. Devolve o resumo do que fez."""
    resumo = {"copiados": [], "pulados": [], "conflitos": [], "erros": [],
              "bytes": 0}
    if not origem.exists():
        log.info("nada a migrar: %s nao existe", origem)
        return resumo
    if origem.resolve() == destino.resolve():
        log.info("origem e destino sao a mesma pasta; nada a fazer")
        return resumo

    destino.mkdir(parents=True, exist_ok=True)

    # Conferir o espaco ANTES. Sem isto a copia vai ate o meio e estoura
    # com `WinError 112`, deixando pasta `.copiando` para tras e o cliente
    # sem ideia do que aconteceu. Medido em 09/10/2026: 6 de 8 projetos
    # falharam assim. Com folga de 10%, porque o destino pode ter outras
    # coisas chegando enquanto copiamos.
    import shutil as _sh
    preciso = _tamanho(origem)
    try:
        livre = _sh.disk_usage(destino).free
    except OSError:
        livre = preciso * 10
    if preciso and livre < preciso * 1.1:
        aviso = ("espaco insuficiente em %s: %.1f GB livres, precisa de "
                 "%.1f GB" % (destino, livre / 1024 ** 3,
                              preciso * 1.1 / 1024 ** 3))
        log.error("migracao nao comecou -- %s", aviso)
        resumo["erros"].append({"projeto": "(todos)", "erro": aviso})
        return resumo

    reg = _ler_registro(registro)
    reg["inicio"] = reg.get("inicio") or time.strftime("%Y-%m-%dT%H:%M:%S")

    candidatos = sorted(p for p in origem.iterdir()
                        if p.is_dir() and (p / "project.json").exists())
    log.info("migracao: %d projetos em %s -> %s",
             len(candidatos), origem, destino)

    for i, p in enumerate(candidatos, 1):
        nome = p.name
        if progresso:
            progresso(i / max(1, len(candidatos)), nome)

        if nome in reg["feitos"]:
            resumo["pulados"].append(nome)
            continue

        alvo = destino / nome
        if alvo.exists():
            # Nao sobrescrever: o que esta no destino pode ser mais novo.
            reg["conflitos"][nome] = {
                "quando": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "motivo": "ja existe no destino",
            }
            resumo["conflitos"].append(nome)
            _gravar_registro(registro, reg)
            log.warning("conflito: %s ja existe no destino", nome)
            continue

        parcial = destino / (nome + ".copiando")
        try:
            if parcial.exists():
                shutil.rmtree(parcial, ignore_errors=True)
            # Copia para um nome provisorio e so depois renomeia: uma queda
            # no meio deixa `.copiando` para tras, nunca um projeto pela
            # metade com o nome definitivo.
            shutil.copytree(p, parcial)
            parcial.rename(alvo)
            n = _tamanho(alvo)
            reg["feitos"][nome] = {
                "quando": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "bytes": n, "origem": str(p),
            }
            resumo["copiados"].append(nome)
            resumo["bytes"] += n
            _gravar_registro(registro, reg)
            log.info("migrado %s (%.1f MB)", nome, n / 1048576)
        except Exception as e:
            shutil.rmtree(parcial, ignore_errors=True)
            resumo["erros"].append({"projeto": nome, "erro": str(e)})
            log.exception("falhou ao migrar %s", nome)

    _gravar_registro(registro, reg)
    log.info("migracao terminou: %d copiados, %d pulados, %d conflitos, "
             "%d erros", len(resumo["copiados"]), len(resumo["pulados"]),
             len(resumo["conflitos"]), len(resumo["erros"]))
    return resumo
