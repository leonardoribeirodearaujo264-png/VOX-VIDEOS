"""VOX Videos — API local.

Expoe o pipeline do motor, em motor/ (transcricao
palavra a palavra, presets de legenda, rastreio de rosto, marca d'agua, QC)
em vez de reimplementar. Tudo roda nesta maquina; nenhuma chamada sai daqui.

Regra nao negociavel: o video de origem nunca e alterado. Toda edicao vive no
project.json e so se materializa em renders/.
"""

from __future__ import annotations

import json
import asyncio
import math
import logging
import threading
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402
LOG = logging.getLogger("vox")
import cofre  # noqa: E402
import composicao  # noqa: E402
import elementos  # noqa: E402
import ferramentas  # noqa: E402
import grafo  # noqa: E402
import ia  # noqa: E402
import ia_edicao  # noqa: E402
import remotion  # noqa: E402
import selos  # noqa: E402
import partes  # noqa: E402
import layout  # noqa: E402
import legenda_premium  # noqa: E402
import locais  # noqa: E402
import copia_edicao  # noqa: E402
import mestre  # noqa: E402
import pasta_cliente  # noqa: E402
import migracao  # noqa: E402
import diario  # noqa: E402
import licenca as lic  # noqa: E402
import licenca_online as lic_online  # noqa: E402
import ativacao  # noqa: E402
import matte  # noqa: E402
import emendas  # noqa: E402
import motor  # noqa: E402
import cenarios  # noqa: E402
import profundidade  # noqa: E402
import prompt as interpretador  # noqa: E402
import tarefas  # noqa: E402
import atualizacao  # noqa: E402
import versao  # noqa: E402
import tempo  # noqa: E402
import versoes  # noqa: E402

# Formatos de saida. O vertical e o padrao (Reels, TikTok, Shorts); o 16:9
# e o YouTube normal. Tudo que posiciona legenda, marca e elemento calcula em
# PORCENTAGEM destes numeros, entao trocar o formato reposiciona a edicao
# inteira sem mexer em preset nenhum.
FORMATOS = {
    "9:16": {"larg": 1080, "alt": 1920, "nome": "Vertical",
             "onde": "Reels, TikTok, Shorts"},
    "16:9": {"larg": 1920, "alt": 1080, "nome": "YouTube",
             "onde": "YouTube, apresentacao, TV"},
    "1:1": {"larg": 1080, "alt": 1080, "nome": "Quadrado",
            "onde": "feed do Instagram, LinkedIn"},
}


def dimensoes(formato: str | None) -> tuple[int, int]:
    f = FORMATOS.get(formato or "9:16", FORMATOS["9:16"])
    return f["larg"], f["alt"]


RAIZ = caminhos.RAIZ

# Os projetos saem da pasta do programa e vao para a do usuario: uma
# atualizacao nao pode levar o trabalho do cliente junto, e `Documentos` e
# onde ele consegue achar. Ver motor/locais.py.
PROJETOS = locais.PROJETOS
PRESETS_APP = caminhos.PRESETS_APP
PRESETS_LEG = motor.PRESETS_LEG
ENV = motor.ENV

caminhos.garantir_pastas()

# Fontes servidas ao navegador: o preview ao vivo precisa desenhar com a MESMA
# familia que o libass usa no render, senao o usuario escolhe uma coisa e
# recebe outra.
FONTES_DIR = caminhos.FONTES

# Familias oferecidas no editor. A chave e o nome da FAMILIA como o libass
# resolve (Fontname no ASS) e como o CSS pede no preview -- precisam bater
# nos dois, senao o usuario escolhe uma fonte e recebe outra.
#
# As de _fontes/ viajam com o produto. As do sistema sao um bonus: entram
# quando existem e somem quando nao -- e por isso que nenhum preset padrao
# depende delas.
_PROPRIAS = {
    "Anton": "Anton.ttf", "Bangers": "Bangers.ttf",
    "Bebas Neue": "BebasNeue.ttf", "Inter": "Inter.ttf",
    "Inter Tight": "InterTight.ttf", "JetBrains Mono": "JetBrainsMono.ttf",
    "Luckiest Guy": "LuckiestGuy.ttf", "Oswald": "Oswald.ttf",
    "Poppins": "Poppins-Bold.ttf", "Poppins Black": "Poppins-Black.ttf",
    "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
    "Instrument Serif": "InstrumentSerif.ttf",
    # a italica de verdade (o libass acha pela familia + \i1; o CSS pela
    # regra font-style abaixo)
    "Instrument Serif Italic": "InstrumentSerif-Italic.ttf",
    "Montserrat ExtraBold": "Montserrat-ExtraBold.ttf",
    # legendas premium (presets 27-29): fontes VARIAVEIS do Google Fonts (OFL,
    # licencas em _fontes/licencas). A Playfair so existe em italico aqui.
    "Playfair Display": "PlayfairDisplay-Italic.ttf",
    "Inter Tight Italic": "InterTight-Italic.ttf",
}
# @font-face das fontes variaveis: a faixa de pesos que o arquivo cobre (sem
# ela o navegador trata o arquivo como 400 e INVENTA o negrito do 800) e o
# estilo quando o nome nao termina em " Italic".
_FACE_CSS = {
    "Inter Tight": {"peso": "100 900"},
    "Inter Tight Italic": {"peso": "100 900"},
    "Playfair Display": {"peso": "400 900", "estilo": "italic"},
}
_DO_SISTEMA = {
    "Impact": "impact.ttf", "Segoe UI Black": "seguibl.ttf",
    "Segoe UI Semibold": "seguisb.ttf", "Segoe UI": "segoeui.ttf",
    "Segoe UI Emoji": "seguiemj.ttf", "Segoe Script": "segoesc.ttf",
    "Segoe Print": "segoepr.ttf", "Ink Free": "Inkfree.ttf",
    "Arial": "arialbd.ttf", "Bahnschrift": "bahnschrift.ttf",
}
FONTES = {n: FONTES_DIR / a for n, a in _PROPRIAS.items()}
for _n, _a in _DO_SISTEMA.items():
    _achada = caminhos.fonte_do_sistema(_a)
    if _achada:
        FONTES[_n] = _achada

app = FastAPI(title="VOX Videos")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])


@app.on_event("startup")
def _preparar() -> None:
    """Liga o log e traz os projetos antigos, uma vez.

    A migracao roda aqui e nao no instalador de proposito: o instalador
    corre como processo separado e pode nem ter acesso as pastas do
    usuario; o app roda como o usuario e sabe onde as pastas dele estao.

    E ela nao apaga a origem. Se algo der errado, a copia antiga continua
    em `projects/`, dentro da pasta do programa, e o cliente nao perde nada.
    """
    diario.iniciar()
    locais.garantir()
    try:
        orfas = copia_edicao.descartar_orfas(
            x.parent for x in Path(locais.CACHE).glob("projetos/*/proxy/*.parte.*"))
        if orfas:
            logging.getLogger("vox").info("copias pela metade descartadas: %d", orfas)
    except OSError:
        pass
    registro = logging.getLogger("vox")
    registro.info("pastas: %s", locais.resumo())
    # o tamanho da pasta do Remotion e medido ja, em segundo plano, para a
    # Configuracao abrir com o numero pronto (remotion.tamanho_mb_em_cache)
    remotion.tamanho_mb_em_cache()

    # Licenca: confere no site de novo a cada 7 dias (ou se ficou pendente
    # por falta de internet). Em segundo plano e sem nunca levantar: site
    # fora do ar nao pode atrasar nem impedir a abertura do editor. Fica
    # antes do `return` abaixo -- vale mesmo sem pasta de projetos escolhida.
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        def _revalidar_licenca() -> None:
            r = lic_online.revalidar_se_preciso()
            if r.get("feito") not in ("nada", None):
                registro.info("licenca no site: %s", r)

        threading.Thread(target=_revalidar_licenca, daemon=True,
                         name="licenca-site").start()

        # Ativacao por e-mail: confere o status no servidor uma vez por dia
        # (o laco acorda de hora em hora; checar_se_preciso decide). Nunca
        # levanta: sem internet a licenca vale ate 7 dias.
        def _checar_ativacao() -> None:
            while True:
                r = ativacao.checar_se_preciso()
                if r.get("feito") != "nada":
                    registro.info("ativacao: %s", r)
                time.sleep(3600)

        threading.Thread(target=_checar_ativacao, daemon=True,
                         name="ativacao").start()

    # A migracao NAO roda aqui dentro. Medido em 09/10/2026: copiando os
    # projetos de verdade ela segurou o `startup` por minutos e o editor
    # ficou pendurado sem abrir. E ela so faz sentido depois que o cliente
    # escolheu a pasta -- antes disso nao ha para onde copiar.
    if not locais.configurado():
        registro.info("pasta de projetos ainda nao escolhida; sem migrar")
        return

    def _migrar_ao_fundo() -> None:
        try:
            antiga = caminhos.RAIZ / "projects"
            if migracao.precisa(antiga, locais.PROJETOS, locais.MIGRACAO):
                registro.info("migrando projetos de %s", antiga)
                r = migracao.migrar(antiga, locais.PROJETOS, locais.MIGRACAO)
                registro.info("migracao: %d copiados, %d conflitos, %d erros",
                              len(r["copiados"]), len(r["conflitos"]),
                              len(r["erros"]))
        except Exception:
            # Uma falha aqui nao pode impedir o editor de abrir: o cliente
            # ainda trabalha com o que ja estiver no lugar novo, e o log
            # guarda o motivo.
            registro.exception("migracao falhou")

    threading.Thread(target=_migrar_ao_fundo, daemon=True,
                     name="migracao").start()


# ----------------------------------------------------------------- infra ----
def ff(args: list[str], timeout: int = 1800) -> subprocess.CompletedProcess:
    return motor.ff(args, timeout)


def ffprobe_json(path: Path) -> dict:
    r = motor.rodar([caminhos.ffprobe_exe(), "-v", "error", "-show_format", "-show_streams",
                     "-of", "json", str(path)])
    return json.loads(r.stdout or "{}")


def proj_dir(pid: str) -> Path:
    d = PROJETOS / pid
    if not d.exists():
        raise HTTPException(404, "projeto nao encontrado: %s" % pid)
    return d


def derivados(d: Path) -> Path:
    """Proxy, miniaturas e previas desse projeto -- no cache, nao com ele.

    Sao arquivos que se refazem a partir do video original. Mante-los na
    pasta de projetos faria o cliente carregar centenas de MB de derivado
    no backup e na sincronizacao da nuvem sem nenhum ganho.

    REGRESSAO CORRIGIDA (09/10/2026): quando os derivados mudaram de lugar,
    a migracao levou as pastas dos projetos e DEIXOU proxy e miniaturas
    para tras. O app passou a procurar no cache, nao achava, e o preview
    ficava sem video -- com isso a legenda travava na primeira frase e a
    galeria de estilos ficava vazia. Tres projetos reais nesse estado.

    `mudar_derivados_de_lugar` resolve de vez, trazendo o que ficou. Aqui
    fica so a chamada, barata e idempotente: depois da primeira vez ela
    apenas confere que a marca existe.
    """
    alvo = locais.cache_do_projeto(d.name)
    _trazer_derivados(d, alvo)
    return alvo


def _trazer_derivados(projeto: Path, cache: Path) -> None:
    """Move proxy/thumbnails que ficaram na pasta do projeto, uma vez."""
    marca = cache / ".movido"
    if marca.exists():
        return
    try:
        for sub in ("proxy", "thumbnails", "previas"):
            velho = projeto / sub
            if not velho.is_dir():
                continue
            novo = cache / sub
            novo.mkdir(parents=True, exist_ok=True)
            for f in velho.iterdir():
                destino = novo / f.name
                if destino.exists():
                    continue
                shutil.move(str(f), str(destino))
            try:
                velho.rmdir()        # so sai se ficou vazia
            except OSError:
                pass
        marca.write_text("ok", encoding="utf-8")
    except Exception:
        logging.getLogger("vox").exception(
            "nao consegui trazer os derivados de %s", projeto)


def ler(pid: str) -> dict:
    return json.loads((proj_dir(pid) / "project.json").read_text(encoding="utf-8"))


def parametros_de_corte(a: dict) -> dict:
    """Os numeros que `emendas.ajustar` usa, a partir de `auto`: a folga e o
    silencio minimo sao os do projeto (a pessoa pode ter mexido nos
    sliders); o respiro dentro da frase vem da intensidade."""
    inten = emendas.parametros((a or {}).get("corte_intensidade"))
    return {"margem": float((a or {}).get("silencio_margem", inten["silencio_margem"])),
            "fim_frase": float((a or {}).get("silencio_minimo", inten["silencio_minimo"])),
            "pausa_frase": float(inten["pausa_frase"])}


def cortes_limpos(blocos, palavras, dur: float, a: dict, prefixo: str = "auto") -> list[dict]:
    """Blocos mantidos -> `cortes` do projeto com as emendas entre palavras,
    com folga, e sem engolir respiro de frase (motor/emendas.py)."""
    k = parametros_de_corte(a)
    fica = emendas.ajustar(blocos, palavras, dur, k["margem"], k["pausa_frase"], k["fim_frase"])
    return [{"id": "%s%d" % (prefixo, i), "inicio": float(x), "fim": float(y), "ativo": True}
            for i, (x, y) in enumerate(fica)]


def alinhar_cortes(p: dict) -> dict:
    """Prende os cortes na grade de quadros do projeto, uma vez so.

    FONTE UNICA. Toda rota que mexe em corte -- o PATCH do editor, a remocao
    de silencios, a edicao automatica, o chat -- termina aqui, em gravar().
    Alinhar neste ponto significa que o valor alinhado e o unico que existe:
    o que esta em disco, o que o ffmpeg le e o que o navegador desenha sao o
    mesmo numero. O frontend nao recalcula nada.

    Alem do instante, guardamos o INDICE DO QUADRO. Um inteiro nao tem erro
    de representacao: 14.1 em float e 14.099999999999999, e somar isso em
    varios lugares acumula. `quadro_inicio: 423` nao tem para onde deslizar,
    e deixa obvio, lendo o project.json, que o corte esta na grade.
    """
    fps = float(((p.get("video") or {}).get("fps")) or 0)
    cortes = p.get("cortes")
    if not cortes or fps <= 0:
        return p
    fora = []
    for c in cortes:
        if not isinstance(c, dict):
            c = {"inicio": float(c[0]), "fim": float(c[1])}
        d = dict(c)
        d["inicio"] = tempo.quantizar(d.get("inicio", 0), fps)
        d["fim"] = tempo.quantizar(d.get("fim", 0), fps)
        d["quadro_inicio"] = int(round(d["inicio"] * fps))
        d["quadro_fim"] = int(round(d["fim"] * fps))
        fora.append(d)
    p["cortes"] = fora
    return p


def encaixe_padrao(p: dict) -> dict:
    """Garante o campo `encaixe` em cada midia, sem mudar projeto antigo.

    Item que JA EXISTE e nao tem o campo recebe "cover" -- era o que o
    preview fazia com object-cover fixo, e abrir um projeto de ontem nao pode
    reposicionar nada. Item NOVO (imagem) recebe "contain", porque manchete
    cortada nao serve para nada.

    A diferenca entre os dois casos e o campo `_novo`, que a rota de upload
    marca e esta funcao consome.
    """
    def ajustar(item, tipo):
        if not isinstance(item, dict):
            return item
        if item.pop("_novo", False) and "encaixe" not in item:
            item["encaixe"] = layout.PADRAO_NOVO.get(tipo, "contain")
        elif "encaixe" not in item:
            item["encaixe"] = layout.PADRAO_ANTIGO
        elif item["encaixe"] not in layout.MODOS:
            item["encaixe"] = layout.PADRAO_ANTIGO
        return item

    fundo = p.get("fundo")
    if isinstance(fundo, dict) and fundo.get("arquivo"):
        ajustar(fundo, "imagem" if fundo.get("modo") == "imagem" else "video")
    p["cenas"] = [ajustar(c, "cena") for c in (p.get("cenas") or [])]
    return p


_FORA_DA_REVISAO = ("revisao", "atualizado_em", "etapas")


def _conteudo_editavel(p: dict) -> str:
    """O projeto sem o que e so registro (versao, data, etapas), para saber
    se uma gravacao mudou alguma coisa que a pessoa edita."""
    return json.dumps({k: v for k, v in p.items() if k not in _FORA_DA_REVISAO},
                      sort_keys=True, ensure_ascii=False)


def gravar(pid: str, p: dict) -> dict:
    """Unica porta de gravacao do project.json.

    `revisao` e um inteiro que sobe a cada gravacao que MUDA o conteudo
    editavel (nao sobe por etapas/atualizado_em). (`versao` ja existia:
    e o NOME da edicao escolhida em "tres versoes", texto.) O PATCH da
    tela manda a revisao que conhece; se for mais antiga que a do disco, o servidor
    recusa (409) e a tela recarrega -- e assim uma aba velha, um estado
    atrasado ou um render que gravou no meio nao apagam o trabalho novo.
    """
    alinhar_cortes(p)
    encaixe_padrao(p)
    arq = PROJETOS / pid / "project.json"
    antigo = None
    if arq.exists():
        try:
            antigo = json.loads(arq.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            antigo = None
    v_disco = int((antigo or {}).get("revisao") or 0)
    if antigo is None or _conteudo_editavel(antigo) != _conteudo_editavel(p):
        p["revisao"] = v_disco + 1
    else:
        p["revisao"] = v_disco
    p["atualizado_em"] = datetime.now().isoformat(timespec="seconds")
    (proj_dir(pid) / "project.json").write_text(
        json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def dados_video(path: Path) -> dict:
    d = ffprobe_json(path)
    fmt = d.get("format") or {}
    st = d.get("streams") or []
    v = next((s for s in st if s.get("codec_type") == "video"), {})
    a = next((s for s in st if s.get("codec_type") == "audio"), None)
    rot = 0
    for sd in v.get("side_data_list") or []:
        if sd.get("rotation") is not None:
            rot = int(sd["rotation"])
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    if rot in (90, -90, 270, -270):
        w, h = h, w
    fr = (v.get("r_frame_rate") or "0/1").split("/")
    fps = round(float(fr[0]) / float(fr[1]), 3) if len(fr) == 2 and float(fr[1]) else 0
    return {"duracao": round(float(fmt.get("duration", 0) or 0), 3),
            "largura": w, "altura": h, "fps": fps, "rotacao": rot,
            "codec": v.get("codec_name"), "tem_audio": bool(a),
            # Atraso da trilha de audio em relacao ao video, como o arquivo
            # declara. Gravacao de celular costuma ter 100-200ms: o microfone
            # comeca depois da camera. Sem repor isso no corte, a fala sai
            # adiantada em relacao a imagem no arquivo final.
            "audio_inicio": round(float((a or {}).get("start_time") or 0), 6),
            "hdr": v.get("color_transfer") in ("arib-std-b67", "smpte2084"),
            # HLG (iPhone) ou PQ: a exportacao usa a LUT so no HLG (grafo.py)
            "transferencia": v.get("color_transfer"),
            "tamanho_mb": round(int(fmt.get("size", 0) or 0) / 1048576, 1)}


PROJETO_BASE = {
    "revisao": 0,
    "serie": {},             # partes do video: {pontos:[tempo da fonte], selo:{formato,continua}}
    "divisoes": [],          # tela dividida (motor/divisao.py): [{id, t0, t1, altura, cor, oy, cenario?}]
    "tela_dividida": {"cor": "0B0B0F", "altura": 0.4, "usa_cenario": False},   # como o modelo divide a tela
    "formato": "9:16",
    "etapas": {"proxy": False, "transcricao": False, "galeria": False,
               "render": False},
    "legenda": {"estilo": None, "ajustes": {}, "ativa": True},
    "marca": {"ativa": False, "arroba": "", "pos": "sup-esq",
              "tamanho": 34, "opacidade": 0.78, "estilo": "pilula",
              "cor": "FFFFFF", "cor_fundo": "000000",
              "fonte": "Montserrat ExtraBold", "sublinha": "", "logo": None,
              "x": None, "y": None},
    # remover_silencios nasce LIGADO: o produto se vende como edicao
    # automatica, e "Fazer tudo" num projeto novo com ele desligado termina
    # sem cortar nada -- o cliente ve a barra completar e o video intacto, e
    # conclui que o app nao funciona. Medido em 08/10/2026 num projeto novo:
    # 0 silencios, 0 cortes, 1 bloco de 35,36s. Projeto ja existente mantem o
    # que tiver gravado; isto so vale para os criados daqui em diante.
    "auto": {"remover_silencios": True, "silencio_limiar": -32,
             "silencio_minimo": 0.8, "silencio_margem": 0.15,
             "normalizar": True, "reduzir_ruido": False,
             "melhorar_voz": False, "zoom_dinamico": False,
             "zoom_intensidade": 1.06, "cortar_pontas": False,
             # cortes invisiveis (motor/emendas.py): a intensidade escolhe o
             # silencio minimo, a folga e o respiro que fica dentro da frase;
             # o zoom alternado disfarca a emenda trocando o enquadramento
             "corte_intensidade": "normal",
             "zoom_alternado": True, "zoom_alternado_intensidade": 1.07},
    # trilhas da timeline (redesenho de 12/10/2026): travar impede mover na
    # tela/timeline; ocultar tira a trilha do preview E da exportacao; mudo
    # silencia o audio nos dois
    "trilhas": {"V1": {"travada": False}, "A1": {"muda": False},
                "EL": {"oculta": False, "travada": False}, "CC": {"oculta": False}},
    "cortes": [],
    "preview": {"qualidade": "equilibrada"},
    "fundo": dict(composicao.FUNDO_PADRAO),
    "cenas": [],
    "elementos": [],
    "render": {"qualidade": "alta", "fps": None, "hardware": "auto"},
}


# Tarefas que NAO disputam arquivo com as outras: proxy e analise de
# silencio so escrevem em derivados (cache), e o resultado delas nao
# depende de nada que a transcricao ou o render mude.
#
# A distincao passou a importar quando as duas viraram tarefa de verdade.
# Antes elas eram chamadas sincronas, nao apareciam em `do_projeto` e por
# isso nunca bloquearam nada. Se entrassem na mesma conta das pesadas,
# abrir um projeto de 30 minutos (que gera proxy sozinho) passaria a
# recusar "Transcrever" por 4 minutos, com um 409 que o cliente nao tem
# como entender.
# "rosto" desde 12/10/2026: a tela dispara a trilha ao abrir o projeto, e
# "Fazer tudo" logo depois recebia 409. A trilha so grava o proprio cache.
TAREFAS_LEVES = ("proxy", "silencios", "rosto")


def exigir_livre(pid: str) -> None:
    """Uma tarefa pesada por projeto.

    Duas exportacoes do mesmo projeto escrevem no MESMO renders/final.mp4 ao
    mesmo tempo: a segunda corrompe o arquivo que a primeira esta fechando, e
    quem clicou recebe um MP4 sem moov atom. Mesmo motivo vale para
    transcricao e edicao automatica, que disputam captions/.
    """
    ativas = [x for x in tarefas.do_projeto(pid)
              if x["tipo"] not in TAREFAS_LEVES]
    if ativas:
        raise HTTPException(
            409, "ja existe uma tarefa deste projeto em andamento: %s"
                 % ativas[0]["tipo"])


def exigir_livre_do_tipo(pid: str, tipo: str) -> None:
    """Duas tarefas leves IGUAIS no mesmo projeto, isso sim colide.

    Dois proxies escrevem no mesmo preview.mp4; duas analises de silencio
    gastam os 4 nucleos para chegar ao mesmo numero.
    """
    if any(x["tipo"] == tipo for x in tarefas.do_projeto(pid)):
        raise HTTPException(409, "ja existe %s em andamento neste projeto"
                                 % tipo)


def _mmss(segundos: float) -> str:
    s = max(0, int(round(segundos)))
    return "%d:%02d" % (s // 60, s % 60)


def cancelador(t):
    """O `cancelado()` que as funcoes do motor esperam, ligado a esta tarefa.

    O registro do pedido mora em tarefas.py (e o mesmo que o chat usa para
    parar uma rodada): um lugar so para "quem cancela escreve, quem
    trabalha le", com a chave sendo o id da tarefa.
    """
    return lambda: tarefas.cancelado(t.id)


def esperar_tarefa(inicio: dict, limite: float = 7200) -> dict:
    """Roda uma tarefa e espera por ela, devolvendo o `resultado`.

    Serve os endpoints que ja existiam SINCRONOS e cuja resposta a
    interface usa direto -- proxy e silencios. Eles continuam devolvendo o
    mesmo JSON de antes; o que muda e que por baixo agora ha uma tarefa, e
    com ela progresso observavel em /api/tarefas/<id> e cancelamento.
    Trocar a forma da resposta exigiria mexer no frontend, que e de outra
    frente de trabalho.
    """
    tid = inicio["id"]
    fim = time.time() + limite
    while time.time() < fim:
        t = tarefas.ver(tid)
        if t is None:
            raise HTTPException(500, "a tarefa %s desapareceu" % tid)
        if t["estado"] == "ok":
            return t.get("resultado") or {}
        if t["estado"] == "erro":
            raise HTTPException(500, t.get("erro") or "a tarefa falhou")
        time.sleep(0.3)
    raise HTTPException(504, "a tarefa %s passou de %ds" % (tid, limite))


@app.post("/api/tarefas/{tid}/cancelar")
def cancelar_tarefa(tid: str):
    """Pede para a tarefa parar. Nao mata nada.

    Quem esta trabalhando ve o pedido, termina o bloco em que esta, grava o
    que ja fez e sai. Por isso cancelar uma transcricao de 30 minutos no
    minuto 20 nao joga 20 minutos fora: eles ficam no disco e a proxima
    tentativa retoma deles.
    """
    t = tarefas.ver(tid)
    if t is None:
        raise HTTPException(404, "tarefa nao encontrada: %s" % tid)
    if t["estado"] != "rodando":
        return {"ok": True, "estado": t["estado"], "ja_terminou": True}
    tarefas.pedir_cancelamento(tid)
    return {"ok": True, "estado": "rodando", "cancelando": True}


def com_padroes(p: dict) -> dict:
    """Projetos criados antes de um campo existir continuam abrindo."""
    for k, v in PROJETO_BASE.items():
        if k not in p:
            p[k] = json.loads(json.dumps(v))
        elif isinstance(v, dict) and isinstance(p[k], dict):
            for k2, v2 in v.items():
                p[k].setdefault(k2, v2)
    return p


def conferir_etapas(p: dict) -> dict:
    """O disco manda, nao o flag.

    `etapas` e so um resumo para a interface. Se ele divergir do que existe em
    disco — arquivo gerado por fora, pasta limpa na mao, render apagado — quem
    vale e o arquivo. Sem isto a galeria dizia "gere o frame" com os PNGs ja
    prontos ao lado.
    """
    d = PROJETOS / p["id"]
    p["etapas"] = {
        **p.get("etapas", {}),
        # video compativel: o proprio original e a copia de edicao
        "proxy": ((derivados(d) / "proxy" / "preview.mp4").exists()
                  or (p.get("video") or {}).get("copia_edicao") == "original"),
        "transcricao": (d / "captions" / "transcript.json").exists(),
        "galeria": (derivados(d) / "thumbnails" / "frame_base.png").exists(),
        "render": (d / "renders" / "final.mp4").exists(),
    }
    return p


# ------------------------------------------------------------- endpoints ----
@app.get("/api/saude")
def saude():
    r = motor.rodar([caminhos.ffmpeg_exe(), "-version"])
    caps = motor.capacidades()
    return {"ok": True,
            "ffmpeg": (r.stdout or "").splitlines()[0] if r.returncode == 0 else None,
            "python": sys.version.split()[0],
            "projetos": PROJETOS.exists(),
            "encoder": caps["nome"], "aviso": caps["aviso"]}


@app.get("/api/capacidades")
def capacidades(encoder: str | None = None):
    # Os formatos vao junto para a interface nao manter uma segunda lista
    # que envelhece em separado da daqui.
    caps = motor.capacidades()
    # tempo_por_segundo: segundos de exportacao por segundo de video, do
    # encoder escolhido (ou do pedido em ?encoder=)
    esc = caps["escolhido"] if encoder in (None, "", "auto") else encoder
    return {**caps, "tempo_por_segundo": motor.tempo_por_segundo(esc),
            "formatos": [{"id": k, **v} for k, v in FORMATOS.items()]}


@app.get("/api/fontes.css")
def fontes_css():
    regras = []
    for nome, caminho in FONTES.items():
        if caminho.exists():
            familia, estilo = (nome[:-7], "italic") if nome.endswith(" Italic") else (nome, "normal")
            face = _FACE_CSS.get(nome, {})
            estilo = face.get("estilo", estilo)
            peso = ("font-weight:%s;" % face["peso"]) if face.get("peso") else ""
            regras.append(
                "@font-face{font-family:'%s';font-style:%s;%ssrc:url('/api/fonte/%s') "
                "format('truetype');font-display:swap;}"
                % (familia, estilo, peso, nome.replace(" ", "%20")))
    return Response("\n".join(regras), media_type="text/css")


@app.get("/api/fonte/{nome}")
def fonte(nome: str):
    f = FONTES.get(nome)
    if not f or not f.exists():
        raise HTTPException(404, "fonte indisponivel: %s" % nome)
    return FileResponse(f, media_type="font/ttf")


@app.get("/api/projetos/{pid}/legenda/premium")
def legenda_premium_blocos(pid: str):
    """Blocos da legenda premium para o PREVIEW, em ms da fonte: a mesma
    montagem (plano da IA ou automatico) que a exportacao manda ao Remotion."""
    q = com_padroes(ler(pid))
    if not legenda_premium.eh_premium(q):
        return {"ativo": False}
    tr = proj_dir(pid) / "captions" / "transcript.json"
    return {"ativo": True, "fps": legenda_premium.FPS,
            "blocos": legenda_premium.blocos_preview(q, tr)}


@app.get("/api/estilos")
def estilos():
    out = []
    for f in sorted(PRESETS_LEG.glob("*.json")):
        p = json.loads(f.read_text(encoding="utf-8"))
        # o padrao salvo herda o id do preset de origem; sem isto ele
        # aparecia duplicado na galeria
        padrao = f.stem == "_meu_padrao"
        out.append({"id": "_meu_padrao" if padrao else p.get("id", f.stem),
                    "nome": ("MEU PADRAO (%s)" % p.get("nome", "")) if padrao
                            else p.get("nome", f.stem),
                    "descricao": ("Sua configuracao salva, derivada de %s."
                                  % p.get("derivado_de", "?")) if padrao
                                 else p.get("descricao", ""),
                    "arquivo": f.name, "padrao": padrao, "params": p})
    return out


@app.get("/api/projetos")
def listar():
    out = []
    for d in sorted(PROJETOS.iterdir(), reverse=True):
        f = d / "project.json"
        if d.is_dir() and f.exists():
            p = conferir_etapas(com_padroes(json.loads(f.read_text(encoding="utf-8"))))
            out.append({k: p.get(k) for k in
                        ("id", "nome", "criado_em", "atualizado_em", "video",
                         "etapas")})
    return out


@app.post("/api/projetos")
async def criar(file: UploadFile = File(...)):
    pid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    d = PROJETOS / pid
    for sub in ("source", "captions", "renders", "midia"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    # proxy e miniaturas sao derivados: vao para o cache
    for sub in ("proxy", "thumbnails"):
        (locais.cache_do_projeto(pid) / sub).mkdir(parents=True,
                                                   exist_ok=True)

    # O iPhone manda o nome em NFC decomposto ("i" + acento combinante) e as
    # vezes com espaco antes da extensao. Normalizar aqui evita um caminho que
    # casa na listagem mas nao abre no ffmpeg.
    nome = unicodedata.normalize("NFC", Path(file.filename or "video.mp4").name)
    raiz, ext = os.path.splitext(nome)
    nome = (raiz.strip().rstrip(".") or "video") + ext
    dst = d / "source" / nome
    with dst.open("wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)

    info = dados_video(dst)
    if not info["largura"]:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, "arquivo sem stream de video")

    p = {"id": pid, "nome": Path(nome).stem,
         "criado_em": datetime.now().isoformat(timespec="seconds"),
         "video": {"arquivo": nome, **info},
         **json.loads(json.dumps(PROJETO_BASE))}
    # Sem conversao em qualidade cheia na importacao (37 min para 9:30 de
    # iPhone nesta CPU). O original E o video do projeto -- a exportacao le
    # dele. A unica copia e a leve de edicao (o proxy), feita quando a tela
    # abre o projeto e pede /proxy. Video que o navegador ja toca nem isso.
    if copia_edicao.compativel(copia_edicao.sondar(dst)):
        p["video"]["copia_edicao"] = "original"
        p["etapas"]["proxy"] = True
    (d / "project.json").write_text(json.dumps(p, indent=2, ensure_ascii=False),
                                    encoding="utf-8")
    extra = {}
    if _video_pesado(info) and not _dica_vista():
        extra["dica_gravacao"] = DICA_GRAVACAO
        _marcar_dica_vista()
    if str(info.get("codec") or "").lower() == "hevc":
        return {**p, "aviso_iphone": AVISO_IPHONE, **extra}
    return {**p, **extra}


# Dica mostrada UMA vez (por base) ao importar video pesado: 4K, acima de
# 30 fps ou HDR. Ok.MOV (4K 120 fps HDR, 13/10/2026): ~14 s de CPU so para
# ler cada segundo de video nesta maquina; 1080p 30 fps SDR e ~8x mais leve.
DICA_GRAVACAO = ("Para editar mais rápido, grave no iPhone em 1080p a 30 qps, com Vídeo HDR desligado "
                 "e formato Mais Compatível (Ajustes > Câmera).")


def _video_pesado(info: dict) -> bool:
    w, h = int(info.get("largura") or 0), int(info.get("altura") or 0)
    return w * h > 1920 * 1080 * 1.1 or float(info.get("fps") or 0) > 30.5 or bool(info.get("hdr"))


def _arq_dicas() -> Path:
    return Path(locais.DADOS) / "dicas.json"


def _dica_vista() -> bool:
    try:
        return bool(json.loads(_arq_dicas().read_text(encoding="utf-8")).get("gravacao"))
    except (OSError, ValueError):
        return False


def _marcar_dica_vista() -> None:
    try:
        f = _arq_dicas()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"gravacao": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
    except OSError:
        pass


AVISO_IPHONE = "Preparando o vídeo para edição. Você já pode começar."


def fonte_da_fala(src: Path) -> Path:
    """O que a transcricao le: o audio ja extraido pela copia de edicao
    (segundos, sem decodificar o video HEVC) ou, sem ele, o proprio video."""
    audio = derivados(src.parent.parent) / "proxy" / copia_edicao.NOME_AUDIO
    return audio if audio.exists() else src


def iniciar_conversao_hevc(pid: str) -> dict:
    """NAO e mais chamada na importacao (12/10/2026): fica para quem ainda
    chama de fora. Cria source/<nome>-h264.mp4 a partir do original HEVC e troca
    `video.arquivo` para a copia (o original continua em source/).

    O proxy le `video.arquivo` na hora em que roda: gerado depois da troca,
    sai da copia; gerado antes, sai do original (o ffmpeg le HEVC) -- os
    dois funcionam.
    """
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    original = p["video"]["arquivo"]
    src = d / "source" / original
    copia = d / "source" / (Path(original).stem + "-h264.mp4")
    dur = float(p["video"].get("duracao") or 0)

    def trabalho(t):
        t.etapa(0, "convertendo o vídeo do iPhone")
        parte = copia.with_suffix(".parte.mp4")
        parte.unlink(missing_ok=True)
        r = motor.ff_ao_vivo(
            ["-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
             "-movflags", "+faststart", str(parte)],
            duracao=dur,
            aofracao=lambda f: t.progresso_na_etapa(
                f, "convertendo: %s de %s" % (_mmss(f * dur), _mmss(dur))),
            cancelado=cancelador(t), timeout=3600)
        if r.returncode != 0 or not parte.exists():
            parte.unlink(missing_ok=True)
            raise RuntimeError("conversão falhou: " + (r.stderr or "")[-600:])
        os.replace(parte, copia)
        t.etapa(1, "atualizando o projeto")
        info = dados_video(copia)
        q = com_padroes(ler(pid))
        q["video"] = {**q["video"], **info, "arquivo": copia.name,
                      "original": original, "convertido_de": "hevc"}
        return gravar(pid, q)

    return tarefas.iniciar("converter", ["Convertendo o vídeo do iPhone",
                                         "Atualizando o projeto"], trabalho, pid)


TEXTO_PROJETO_ANTIGO_MAO = ("Projeto antigo: a legenda já está no vídeo. "
                            "Para editar tudo, abra a versão no projeto original.")


def _marcar_projeto_antigo_mao(pid: str, p: dict) -> dict:
    """Projeto antigo "(a mao)": o V1 e o MP4 da versao, com a legenda ja
    queimada; a trilha CC por cima saia como legenda DUPLICADA na exportacao.

    Na primeira abertura oculta a CC e marca `legenda_no_video` -- uma vez
    so: se a pessoa religar a CC depois, a escolha dela fica. Nada mais e
    apagado nem convertido.
    """
    if "legenda_no_video" in p:
        return p
    q = com_padroes(ler(pid))
    q.setdefault("trilhas", {}).setdefault("CC", {})["oculta"] = True
    q["legenda_no_video"] = True
    gravar(pid, q)
    return conferir_etapas(com_padroes(ler(pid)))


@app.get("/api/projetos/{pid}")
def obter(pid: str):
    """O projeto, mais o que sobrou de uma transcricao interrompida.

    Sem este campo o cliente nao tem como saber que 40% do trabalho de
    meia hora esta guardado no disco esperando por ele: a tela ofereceria
    "Transcrever" como se fosse do zero. Fica so aqui, e nao na listagem,
    porque custa uma olhada no disco por projeto.
    """
    p = conferir_etapas(com_padroes(ler(pid)))
    d = proj_dir(pid)
    origem = p.get("origem_agente") or {}
    if origem:
        p = _marcar_projeto_antigo_mao(pid, p)
        p["projeto_antigo_mao"] = {
            "projeto": origem.get("projeto"), "versao": origem.get("versao"),
            "texto": TEXTO_PROJETO_ANTIGO_MAO}
    try:
        pend = motor.transcricao_pendente(
            d / "captions" / "transcript.json",
            fonte_da_fala(d / "source" / p["video"]["arquivo"]))
    except (KeyError, TypeError, OSError):
        pend = None
    p["transcricao_pendente"] = pend
    return p


MOTION_DO_SERVIDOR = ("estado", "arquivo", "erro", "props", "props_pendentes", "arquivo_novo", "render_s")


@app.patch("/api/projetos/{pid}")
async def atualizar(pid: str, patch: dict):
    p = com_padroes(ler(pid))
    # A tela manda a versao que ela tinha quando fez a mudanca. Mais antiga
    # que a do disco = alguem gravou no meio (chat, agente, outra aba): o
    # patch e recusado inteiro e a tela recarrega o estado atual. Sem o
    # campo (cliente antigo, scripts) continua aceitando.
    v = patch.pop("revisao", None)
    if v is not None:
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = None
    if v is not None and v < int(p.get("revisao") or 0):
        raise HTTPException(409, {
            "motivo": "revisao_antiga", "revisao_enviada": v, "revisao_gravada": int(p.get("revisao") or 0),
            "mensagem": "o projeto foi gravado por outra parte (chat, agente ou outra aba) depois "
                        "da sua ultima leitura; a tela recarrega o estado atual"})

    def funde(dst: dict, src: dict):
        for k, v in src.items():
            # Convencao: dicionario VAZIO no patch significa "limpe isto".
            # Sem ela nao havia como zerar legenda.ajustes: a fusao recursiva
            # mantinha os ajustes do estilo anterior, e trocar de estilo
            # arrastava tamanho e cor do estilo antigo para o novo. Mandar {}
            # nao tinha outro significado possivel (era um no-op), entao nada
            # se perde.
            if isinstance(v, dict) and isinstance(dst.get(k), dict) and v:
                funde(dst[k], v)
            else:
                dst[k] = v
    # O que e da fila de render do motion (estado, arquivo, props gravadas,
    # pendencias) e do SERVIDOR: a tela manda a lista inteira de motion, mas
    # nunca muda isso de proposito -- e um estado velho na tela nao pode
    # desfazer um render que terminou ou esta na fila.
    de_disco = {m.get("id"): m for m in (p.get("motion") or []) if isinstance(m, dict)}
    funde(p, patch)
    if isinstance(patch.get("motion"), list):
        for m in p.get("motion") or []:
            velho = de_disco.get(m.get("id")) if isinstance(m, dict) else None
            if not velho:
                continue
            for k in MOTION_DO_SERVIDOR:
                if k in velho:
                    m[k] = velho[k]
                else:
                    m.pop(k, None)
    return conferir_etapas(gravar(pid, p))


@app.delete("/api/projetos/{pid}")
def remover(pid: str):
    """Apaga o projeto E os derivados dele.

    REGRESSAO CORRIGIDA (09/10/2026): isto fazia so
    `shutil.rmtree(proj_dir(pid), ignore_errors=True)`. Funcionava enquanto
    proxy e miniaturas moravam dentro da pasta do projeto; depois que
    passaram para o cache, apagar um projeto deixava o cache para tras.
    Medido na maquina da cliente: 14 pastas orfas, 36 MB.

    O `ignore_errors=True` piorava: a rota respondia `{"ok": true}` mesmo
    sem ter apagado nada. Agora confere o disco e diz a verdade -- arquivo
    preso por outro programa e o caso comum, e o cliente precisa saber.
    """
    d = proj_dir(pid)
    cache = locais.cache_do_projeto(pid)
    faltou = []
    for alvo in (d, cache):
        shutil.rmtree(alvo, ignore_errors=True)
        if alvo.exists():
            faltou.append(str(alvo))

    if faltou:
        logging.getLogger("vox").error("nao apaguei tudo de %s: %s",
                                       pid, faltou)
        raise HTTPException(
            409,
            "Não consegui apagar tudo do projeto. Normalmente é porque "
            "algum arquivo está aberto em outro programa.\n\nFicou para "
            "trás:\n" + "\n".join(faltou))
    logging.getLogger("vox").info("projeto %s apagado (projeto + cache)", pid)
    return {"ok": True, "apagados": [str(d), str(cache)]}


@app.post("/api/projetos/{pid}/proxy")
def gerar_proxy(pid: str, refazer: bool = False):
    """Espera o proxy ficar pronto e devolve o projeto, como sempre fez."""
    return esperar_tarefa(iniciar_proxy(pid, refazer), limite=3600)


@app.post("/api/projetos/{pid}/proxy/tarefa")
def gerar_proxy_tarefa(pid: str, refazer: bool = False):
    """O mesmo proxy, devolvendo a TAREFA em vez de esperar por ela.

    Existe para a interface poder mostrar a barra do proxy e um botao de
    cancelar. Num video de 30 minutos a copia de edicao leva minutos; hoje
    a tela so diz "ocupado" e nao ha como desistir.

    O endpoint antigo continua devolvendo o projeto pronto, porque e isso
    que a tela usa hoje -- e o arquivo da tela e de outra frente.
    """
    return iniciar_proxy(pid, refazer)


def iniciar_proxy(pid: str, refazer: bool = False) -> dict:
    """Copia leve de edicao (copia_edicao.py): o que a tela reproduz.

    Uma passada so, a partir do ORIGINAL: audio primeiro (segundos, para a
    transcricao nao esperar), depois o video em MP4 fragmentado que a tela
    ja toca enquanto cresce (`pronto_ate`, `eta_s` na tarefa), e no fim um
    remux para preview.mp4. O original fica intacto e a exportacao le dele.

    Pedido repetido com a copia em andamento DEVOLVE a mesma tarefa -- nunca
    409. Era o "proxy falhou: ja existe proxy em andamento" de 12/10/2026.
    """
    viva = tarefas.rodando_do_tipo(pid, "proxy")
    if viva is not None:
        return viva

    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    src = d / "source" / p["video"]["arquivo"]
    pasta = derivados(d) / "proxy"
    dst = pasta / copia_edicao.NOME
    parte = pasta / copia_edicao.NOME_PARTE
    # Sem tarefa viva, qualquer copia pela metade e sobra de um app fechado
    # no meio (o registro de tarefas e so memoria): descarta e recomeca.
    copia_edicao.descartar_orfas([pasta])
    original_serve = p["video"].get("copia_edicao") == "original"
    ja_pronto = (dst.exists() or original_serve) and not refazer

    # Lado curto da copia; "equilibrada" (720) e o padrao.
    NIVEIS = {"rapida": 480, "equilibrada": 720, "alta": 1080}
    nivel = (p.get("preview") or {}).get("qualidade") or "equilibrada"
    lado = NIVEIS.get(nivel, copia_edicao.LADO_CURTO)

    def trabalho(t):
        if ja_pronto:
            q = com_padroes(ler(pid))
            q["etapas"]["proxy"] = True
            _tira_ao_fundo(pid)
            return gravar(pid, q)
        t.etapa(0, "preparando o vídeo para edição")
        t0 = time.time()
        pasta.mkdir(parents=True, exist_ok=True)
        ok = False
        hw = None
        dur = float(p["video"].get("duracao") or 0)
        try:
            info = copia_edicao.sondar(src)
            dur = float(info.get("duracao") or dur)
            t.publicar(pronto_ate=0.0, eta_s=None, duracao=dur)
            if info.get("tem_audio"):
                copia_edicao.extrair_audio(src, pasta / copia_edicao.NOME_AUDIO)
            hw = copia_edicao.decodificador(src, info["codec"], info["bits"])
            t_video = time.time()

            def andou(f):
                pronto = f * dur
                gasto = time.time() - t_video
                vel = pronto / gasto if gasto > 1 and pronto > 0 else 0
                eta = round((dur - pronto) / vel) if vel else None
                t.publicar(pronto_ate=round(pronto, 2), eta_s=eta)
                t.progresso_na_etapa(f, "preparando: %s de %s"
                                     % (_mmss(pronto), _mmss(dur)))

            r = motor.ff_ao_vivo(copia_edicao.comando(src, parte, info, hw, lado),
                                 duracao=dur, aofracao=andou,
                                 cancelado=cancelador(t), timeout=7200)
            if r.returncode != 0 or not parte.exists():
                raise RuntimeError("cópia de edição falhou: "
                                   + (r.stderr or "")[-600:])
            copia_edicao.finalizar(parte, dst)
            ok = True
        finally:
            # erro, cancelamento ou app fechando: nada pela metade fica
            # parecendo pronto, e a tarefa termina (libera o proximo pedido)
            if not ok:
                copia_edicao.descartar_orfas([pasta])
        t.publicar(pronto_ate=dur, eta_s=0)
        info = dados_video(dst)
        _tira_ao_fundo(pid)
        q = com_padroes(ler(pid))
        q["etapas"]["proxy"] = True
        q["proxy"] = {"arquivo": "preview.mp4",
                      "segundos": round(time.time() - t0, 1),
                      "decodificacao": hw or "cpu",
                      "largura": info["largura"], "altura": info["altura"],
                      "tamanho_mb": info["tamanho_mb"]}
        return gravar(pid, q)

    return tarefas.iniciar("proxy", ["Preparando o vídeo para edição"],
                           trabalho, pid)


@app.post("/api/projetos/{pid}/proxy/cancelar")
def cancelar_proxy(pid: str):
    """Para a copia de edicao em andamento e apaga o pedaco ja feito."""
    d = proj_dir(pid)
    viva = tarefas.rodando_do_tipo(pid, "proxy")
    if viva is not None:
        tarefas.pedir_cancelamento(viva["id"])
        # o ffmpeg morre pelo cancelador; espera a tarefa fechar (o finally
        # dela apaga o pedaco) por alguns segundos
        fim = time.time() + 15
        while time.time() < fim:
            t = tarefas.ver(viva["id"])
            if not t or t["estado"] != "rodando":
                break
            time.sleep(0.2)
    else:
        copia_edicao.descartar_orfas([derivados(d) / "proxy"])
    return {"ok": True, "tarefa": viva["id"] if viva else None}


@app.get("/api/projetos/{pid}/midia/{tipo}")
def midia(pid: str, tipo: str, parte: int | None = None):
    p = ler(pid)
    d = proj_dir(pid)
    cabecalhos = {}
    if tipo == "proxy":
        pasta = derivados(d) / "proxy"
        f = pasta / copia_edicao.NOME
        if not f.exists() and (p.get("video") or {}).get("copia_edicao") == "original":
            f = d / "source" / p["video"]["arquivo"]
        elif not f.exists() and (pasta / copia_edicao.NOME_PARTE).exists():
            # copia ainda crescendo: a tela ja toca o que esta pronto
            f = pasta / copia_edicao.NOME_PARTE
            viva = tarefas.rodando_do_tipo(pid, "proxy")
            cabecalhos["X-Pronto-Ate"] = str((viva or {}).get("pronto_ate") or 0)
            cabecalhos["Cache-Control"] = "no-store"
    elif tipo == "original":
        f = d / "source" / p["video"]["arquivo"]
    elif tipo == "render":
        # ?parte=N: o arquivo da parte N (<projeto>-parte-N.mp4); sem ele, o final.mp4
        f = d / "renders" / (partes.nome_arquivo(com_padroes(p), parte) if parte else "final.mp4")
    else:
        raise HTTPException(404, "tipo invalido")
    if not f.exists():
        raise HTTPException(404, "midia ausente: %s" % tipo)
    return FileResponse(f, media_type="video/mp4", headers=cabecalhos or None)


@app.get("/api/projetos/{pid}/cartao")
def cartao(pid: str):
    """Versao pequena do frame base, para os cards da galeria.

    Os cards mostravam o PNG original de 1080x1920: 14 copias na tela davam
    ~111 MB de bitmap decodificado e a interface inteira engasgava. Um JPEG de
    220px resolve em ~15 KB, e o card nunca precisou de mais que isso.
    """
    d = proj_dir(pid)
    pequeno = derivados(d) / "thumbnails" / "frame_card.jpg"
    if not pequeno.exists():
        base = derivados(d) / "thumbnails" / "frame_base.png"
        if base.exists():
            # ja houve a escolha caprichada de frame (rosto + luz)
            r = ff(["-y", "-i", str(base), "-vf", "scale=220:-2",
                    "-q:v", "4", str(pequeno)], timeout=120)
        else:
            # Sem o frame caprichado, tira um do proxy na hora. Antes os cards
            # apareciam como retangulos cinza com texto de exemplo e pareciam
            # quebrados; com um quadro real do proprio video eles ja servem
            # para escolher, e o passo "Gerar" vira opcional.
            p = com_padroes(ler(pid))
            fonte = derivados(d) / "proxy" / "preview.mp4"
            if not fonte.exists():
                fonte = d / "source" / p["video"]["arquivo"]
            if not fonte.exists():
                raise HTTPException(404, "sem video para gerar o cartao")
            t = max(0.5, float(p["video"].get("duracao") or 2) * 0.3)
            r = ff(["-y", "-ss", "%.2f" % t, "-i", str(fonte), "-frames:v", "1",
                    "-vf", "scale=220:-2", "-q:v", "4", str(pequeno)], timeout=180)
        if r.returncode != 0 or not pequeno.exists():
            raise HTTPException(500, "nao consegui gerar o cartao")
    return FileResponse(pequeno, media_type="image/jpeg")


@app.get("/api/projetos/{pid}/arquivo/{sub}/{nome}")
def arquivo(pid: str, sub: str, nome: str):
    if sub not in ("thumbnails", "renders", "captions", "midia"):
        raise HTTPException(404, "pasta invalida")
    d = proj_dir(pid)
    base = derivados(d) if sub == "thumbnails" else d
    f = base / sub / nome
    if not f.exists():
        raise HTTPException(404, nome)
    return FileResponse(f)


# ---------------------------------------------------- tira e onda (timeline) ----
TIRA_LARG, TIRA_ALT = 54, 96          # uma miniatura por segundo, vertical
_TRAVA_TIRA = threading.Lock()


def _pasta_tira(pid: str) -> Path:
    return derivados(proj_dir(pid)) / "tira"


def gerar_tira(pid: str) -> dict | None:
    """Miniaturas do video, uma por segundo, num JPEG so (tile), a partir do
    proxy. E o que a timeline desenha dentro do clipe. Cache em
    derivados/tira; refeito quando o proxy muda (impressao do arquivo)."""
    d = proj_dir(pid)
    p = com_padroes(ler(pid))
    fonte = derivados(d) / "proxy" / "preview.mp4"
    if not fonte.exists():
        fonte = d / "source" / p["video"]["arquivo"]
    if not fonte.exists():
        return None
    dur = float(p["video"].get("duracao") or 0)
    n = max(1, int(math.ceil(dur)))
    f16 = (p.get("formato") or "9:16") == "16:9"
    larg, alt = (TIRA_ALT, TIRA_LARG) if f16 else (TIRA_LARG, TIRA_ALT)
    pasta = _pasta_tira(pid)
    pasta.mkdir(parents=True, exist_ok=True)
    chave = {"impressao": motor._impressao_arquivo(fonte), "n": n, "larg": larg, "alt": alt, "v": 1}
    info_arq = pasta / "tira.json"
    with _TRAVA_TIRA:
        try:
            info = json.loads(info_arq.read_text(encoding="utf-8"))
            if info.get("chave") == chave and (pasta / "tira.jpg").exists():
                return info
        except (OSError, ValueError):
            pass
        tmp = pasta / "tira.parte.jpg"
        r = motor.rodar([caminhos.ffmpeg_exe(), "-v", "error", "-y", "-i", str(fonte),
                         "-vf", "fps=1,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,tile=%dx1"
                         % (larg, alt, larg, alt, n),
                         "-frames:v", "1", "-q:v", "5", str(tmp)], timeout=600)
        if r.returncode != 0 or not tmp.exists():
            logging.getLogger("vox").warning("tira de %s falhou: %s", pid, (r.stderr or "")[-300:])
            return None
        os.replace(tmp, pasta / "tira.jpg")
        info = {"chave": chave, "n": n, "larg": larg, "alt": alt, "passo": 1.0}
        info_arq.write_text(json.dumps(info), encoding="utf-8")
        return info


def _tira_ao_fundo(pid: str) -> None:
    def _t():
        try:
            gerar_tira(pid)
        except Exception as e:  # noqa: BLE001 -- a tira e conveniencia; fica no log
            logging.getLogger("vox").warning("tira de %s: %s", pid, e)
    threading.Thread(target=_t, daemon=True, name="tira-" + pid).start()


@app.get("/api/projetos/{pid}/tira")
def tira(pid: str):
    """{pronta, n, larg, alt, passo, url}; gera na hora se nao existir."""
    info = gerar_tira(pid)
    if not info:
        return {"pronta": False}
    return {"pronta": True, "n": info["n"], "larg": info["larg"], "alt": info["alt"], "passo": info["passo"],
            # versao curta e so de digitos: o dicionario cru da impressao
            # (com aspas e espacos) quebrava o url() do CSS na timeline
            "url": "/api/projetos/%s/tira.jpg?v=%s" % (pid, _versao_tira(info))}


def _versao_tira(info: dict) -> str:
    import hashlib
    return hashlib.sha1(json.dumps(info.get("chave"), sort_keys=True).encode("utf-8")).hexdigest()[:12]


@app.get("/api/projetos/{pid}/tira.jpg")
def tira_jpg(pid: str):
    f = _pasta_tira(pid) / "tira.jpg"
    if not f.exists():
        raise HTTPException(404, "tira ainda nao gerada")
    return FileResponse(f, media_type="image/jpeg")


ONDA_PASSO_S = 0.05


@app.get("/api/projetos/{pid}/onda")
def onda(pid: str):
    """Picos do audio (0..1) a cada 50 ms, do MESMO envelope de 10 ms que a
    deteccao de silencio usa (cache por arquivo). A timeline desenha a onda."""
    d = proj_dir(pid)
    p = com_padroes(ler(pid))
    if not (p.get("video") or {}).get("tem_audio", True):
        return {"passo": ONDA_PASSO_S, "picos": []}
    src = d / "source" / p["video"]["arquivo"]
    dur = float(p["video"].get("duracao") or 0)
    db = motor._envelope_audio(src, dur, cache_analise(pid).parent)
    import numpy as np
    arr = np.asarray(db, dtype=float)
    k = max(1, int(round(ONDA_PASSO_S / 0.010)))
    n = (len(arr) // k) * k
    if n == 0:
        return {"passo": ONDA_PASSO_S, "picos": []}
    blocos = arr[:n].reshape(-1, k).max(axis=1)
    lin = np.clip(np.power(10.0, blocos / 20.0), 0.0, 1.0)
    return {"passo": ONDA_PASSO_S, "picos": [round(float(x), 3) for x in lin]}


# rotas que a tela chama direto (biblioteca de motion): a MESMA ferramenta
# que o chat e o agente usam, com a mesma validacao e a mesma pilha de desfazer
FERRAMENTAS_DA_TELA = frozenset(("adicionar_motion", "adicionar_elemento", "ajustar_camada",
                                 "apagar_camada", "duplicar_camada"))


@app.post("/api/projetos/{pid}/ferramenta/{nome}")
def ferramenta_da_tela(pid: str, nome: str, args: dict | None = None):
    if nome not in FERRAMENTAS_DA_TELA:
        raise HTTPException(404, "ferramenta nao exposta a tela: %s" % nome)
    if nome == "adicionar_motion":
        _exigir_remotion()
    d, ctx = _ctx_chat(pid)
    with _TRAVA_MOTION:
        try:
            resumo, patch = ferramentas.executar(nome, args or {}, ctx)
        except ferramentas.ErroFerramenta as e:
            raise HTTPException(400, str(e))
    return {"resumo": resumo, "patch": patch, "projeto": ctx["projeto"]()}


@app.patch("/api/projetos/{pid}/nome")
def renomear(pid: str, corpo: dict):
    nome = str(corpo.get("nome") or "").strip()[:120]
    if not nome:
        raise HTTPException(400, "nome vazio")
    p = com_padroes(ler(pid))
    p["nome"] = nome
    return conferir_etapas(gravar(pid, p))


# ------------------------------------------------------------ transcricao ----
def progresso_da_fala(t):
    """Traduz o progresso por BLOCO da transcricao para a barra da tarefa.

    O numero que interessa a quem espera nao e "bloco 7 de 15": e quanto do
    audio ja foi reconhecido e quanto falta. Por isso a mensagem traz os
    dois tempos. Antes a barra ficava em 20% por 28 minutos.
    """
    def andar(d: dict) -> None:
        if d.get("fase") == "audio":
            t.progresso_na_etapa(0.0, "extraindo o audio do video")
            return
        total = float(d.get("total_s") or 0)
        feito = float(d.get("feito_s") or 0)
        if total <= 0:
            return
        msg = "fala reconhecida: %s de %s" % (_mmss(feito), _mmss(total))
        if d.get("blocos"):
            msg += "  (bloco %d de %d)" % (d.get("bloco") or 0, d["blocos"])
        t.progresso_na_etapa(min(0.999, feito / total), msg)
    return andar


@app.post("/api/projetos/{pid}/transcrever")
def transcrever(pid: str, opcoes: dict | None = None):
    exigir_livre(pid)
    opcoes = opcoes or {}
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    src = fonte_da_fala(d / "source" / p["video"]["arquivo"])
    destino = d / "captions" / "transcript.json"

    pendente = motor.transcricao_pendente(destino, src)

    def trabalho(t):
        t.etapa(0, "extraindo audio e reconhecendo a fala")
        if pendente:
            t.etapa(0, "retomando de %d%%: %d de %d blocos ja estavam prontos"
                       % (round(100 * pendente["fracao"]),
                          pendente["prontos"], pendente["blocos"]))
        dados = motor.transcrever(src, destino,
                                  opcoes.get("idioma", "pt"),
                                  opcoes.get("modelo", "small"),
                                  aoandar=progresso_da_fala(t),
                                  cancelado=cancelador(t))
        t.etapa(1, "gravando no projeto")
        q = com_padroes(ler(pid))
        q["etapas"]["transcricao"] = True
        q["transcricao"] = {"palavras": len(dados["words"]),
                            "idioma": dados["idioma"], "modelo": dados["modelo"]}
        gravar(pid, q)
        return {"palavras": len(dados["words"])}

    return tarefas.iniciar("transcrever",
                           ["Reconhecendo a fala", "Gravando no projeto"],
                           trabalho, pid)


@app.get("/api/projetos/{pid}/transcricao")
def ver_transcricao(pid: str):
    f = proj_dir(pid) / "captions" / "transcript.json"
    if not f.exists():
        return {"words": []}
    return json.loads(f.read_text(encoding="utf-8"))


@app.put("/api/projetos/{pid}/transcricao")
def editar_transcricao(pid: str, corpo: dict):
    """O usuario corrige o texto; os tempos continuam sendo os do Whisper.
    Palavra apagada some da legenda, mas o audio nao e alterado."""
    f = proj_dir(pid) / "captions" / "transcript.json"
    atual = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    palavras = []
    for w in corpo.get("words") or []:
        texto = (w.get("text") or "").strip()
        if not texto:
            continue
        palavras.append({"type": "word", "text": texto,
                         "start": float(w["start"]), "end": float(w["end"])})
    atual["words"] = palavras
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(atual, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "palavras": len(palavras)}


# ---------------------------------------------------------------- galeria ----
@app.post("/api/projetos/{pid}/galeria")
def galeria(pid: str):
    """Cards de estilo queimados pelo mesmo libass do render, sobre um frame
    real deste video. O card nao e aproximacao: e o motor final num frame."""
    exigir_livre(pid)
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    src = d / "source" / p["video"]["arquivo"]
    tr = d / "captions" / "transcript.json"

    def trabalho(t):
        t.etapa(0, "escolhendo o melhor frame do seu video")
        args = [str(src), "--out-dir", str(derivados(d) / "thumbnails")]
        if tr.exists():
            args += ["--transcript", str(tr)]
        r = motor.ferramenta("caption_preview", *args)
        if r.returncode != 0:
            raise RuntimeError("galeria falhou: " + (r.stderr or "")[-700:])
        t.etapa(1, "queimando os estilos no frame")
        # o cartao pode ter sido tirado do proxy antes deste frame existir
        (derivados(d) / "thumbnails" / "frame_card.jpg").unlink(missing_ok=True)
        q = com_padroes(ler(pid))
        q["etapas"]["galeria"] = True
        gravar(pid, q)
        return {"cards": sorted(x.name for x in
                                (derivados(d) / "thumbnails").glob("preview_*.png"))}

    return tarefas.iniciar("galeria",
                           ["Escolhendo o frame", "Queimando os estilos"],
                           trabalho, pid)


# --------------------------------------------------------------- silencio ----
def cache_rosto(pid: str) -> Path:
    return derivados(proj_dir(pid)) / "analise" / "rosto.json"


def trilha_rosto(pid: str, t=None) -> dict | None:
    """A trilha de rosto do projeto (motor/rosto.py), com cache. None quando
    o detector nao pode rodar -- o layout entao supoe a pessoa no meio e
    diz isso no resultado (`rosto_suposto`)."""
    import rosto
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    v = p.get("video") or {}
    src = d / "source" / (v.get("arquivo") or "")
    if not src.exists():
        return None
    try:
        return rosto.trilha(src, int(v.get("largura") or 1080), int(v.get("altura") or 1920),
                            float(v.get("duracao") or 0), cache=cache_rosto(pid),
                            aofracao=(lambda f: t.progresso_na_etapa(f, "procurando o rosto")) if t else None,
                            cancelado=cancelador(t) if t is not None else None)
    except rosto.RostoIndisponivel as e:
        logging.getLogger("vox").warning("trilha de rosto indisponivel: %s", e)
        return None


def _rosto_ou_nada(pid: str):
    """A trilha de rosto, ou None se nao der (o selo fica na posicao padrao e a exportacao segue)."""
    try:
        return trilha_rosto(pid)
    except Exception as e:  # noqa: BLE001 - posicionar o selo nunca derruba a exportacao
        logging.getLogger("vox").warning("selo sem trilha de rosto: %s", e)
        return None


@app.get("/api/projetos/{pid}/selos")
def selos_da_previa(pid: str):
    """Os selos da serie (PARTE n / Continua) para a previa do player: o MESMO WebM do
    export, renderizado pela fila do Remotion (e pelo cache) na primeira vez. A tela pergunta de
    novo enquanto algum estiver em `fila`/`renderizando`. Janelas pelos cortes do projeto."""
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    ativos = sorted([float(c["inicio"]), float(c["fim"])] for c in (p.get("cortes") or []) if c.get("ativo", True))
    if not (p.get("serie") or {}).get("pontos"):
        return {"selos": [], "rosto_pendente": False}
    # a trilha de rosto so entra se ja estiver calculada (a tela a pede ao abrir o projeto);
    # calcular aqui poderia segurar esta resposta por minutos num video longo
    pronta = cache_rosto(pid).exists()
    try:
        itens_ = selos.itens(p, cortes=ativos, rosto=_rosto_ou_nada(pid) if pronta else None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    licenca = None
    try:
        licenca = cofre.chave_remotion()
    except Exception:  # noqa: BLE001 - sem chave o Remotion renderiza igual
        pass

    def enfileirar(mid, it, destino):
        remotion.FILA.enfileirar(pid, mid, "titulo", it["props"], destino, licenca)

    saida = selos.para_previa(itens_, d, pid, nome_do_arquivo=lambda pr: remotion.novo_nome("titulo", pr),
                              situacao=remotion.FILA.situacao, enfileirar=enfileirar,
                              disponivel=remotion.disponivel())
    return {"selos": saida, "rosto_pendente": not pronta}


@app.get("/api/projetos/{pid}/rosto")
def rosto_do_projeto(pid: str):
    """A trilha de rosto (5 amostras/s). Calcula na primeira vez (35 s de
    video: ~3 s; 30 min: ~2 min) e guarda no derivado. A tela chama ao abrir
    o projeto, para o layout inteligente e para a conferencia."""
    exigir_livre_do_tipo(pid, "rosto")
    cache = cache_rosto(pid)
    if cache.exists():
        t = trilha_rosto(pid)
        return {"trilha": t, "pronto": t is not None}

    def trabalho(t):
        t.etapa(0, "procurando o rosto")
        tr = trilha_rosto(pid, t)
        return {"pronto": tr is not None, "cobertura": (tr or {}).get("cobertura")}
    return esperar_tarefa(tarefas.iniciar("rosto", ["Detectando o rosto"], trabalho, pid), limite=900) | \
        {"trilha": trilha_rosto(pid)}


def cache_analise(pid: str) -> Path:
    """Onde a analise de silencio deste projeto fica guardada.

    No cache, e nao no projeto: e derivado do video e se refaz em um
    comando. Mas guardado, porque num .mp4 de 30 min e 2 GB a analise leva
    93 segundos -- e "Analisar silencios" seguido de "Fazer tudo" pagava
    isso duas vezes.
    """
    return derivados(proj_dir(pid)) / "analise" / "silencios.json"


def medir_silencios(pid: str, t=None) -> dict:
    """Silencios e blocos que ficam. O mesmo calculo para os dois caminhos."""
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    src = d / "source" / p["video"]["arquivo"]
    a = p["auto"]
    dur = float(p["video"]["duracao"])
    trechos = motor.silencios(
        src, float(a["silencio_limiar"]), float(a["silencio_minimo"]),
        duracao=dur, cache=cache_analise(pid),
        aofracao=(lambda f: t.progresso_na_etapa(
            f, "audio analisado: %s de %s" % (_mmss(f * dur), _mmss(dur))))
        if t is not None else None,
        cancelado=cancelador(t) if t is not None else None)
    fica = motor.manter(dur, trechos, float(a["silencio_margem"]))
    nova = sum(b - x for x, b in fica)
    return {"silencios": trechos, "blocos": fica,
            "duracao_atual": round(dur, 2), "duracao_nova": round(nova, 2),
            "economia": round(dur - nova, 2)}


@app.post("/api/projetos/{pid}/silencios")
def analisar_silencios(pid: str):
    """Mesma resposta de sempre; por baixo, uma tarefa que da progresso.

    Num video de 30 minutos isto levava 93 segundos sem nenhum sinal de
    vida e sem como desistir. Agora anda e aceita cancelamento, e o
    resultado fica em cache para a proxima vez.
    """
    exigir_livre_do_tipo(pid, "silencios")
    proj_dir(pid)

    def trabalho(t):
        t.etapa(0, "medindo os silencios")
        return medir_silencios(pid, t)

    return esperar_tarefa(
        tarefas.iniciar("silencios", ["Analisando o audio"], trabalho, pid),
        limite=3600)


@app.post("/api/projetos/{pid}/silencios/tarefa")
def analisar_silencios_tarefa(pid: str):
    """A mesma analise, devolvendo a TAREFA em vez de esperar por ela.

    Par do /proxy/tarefa, e pelo mesmo motivo: num video de 30 minutos
    isto leva minutos e a tela precisa poder mostrar barra e cancelar. O
    endpoint sem /tarefa continua devolvendo o resultado pronto, que e o
    que a tela usa hoje.
    """
    exigir_livre_do_tipo(pid, "silencios")
    proj_dir(pid)

    def trabalho(t):
        t.etapa(0, "medindo os silencios")
        return medir_silencios(pid, t)

    return tarefas.iniciar("silencios", ["Analisando o audio"], trabalho, pid)


# ------------------------------------------------------- edicao automatica ----
@app.post("/api/projetos/{pid}/auto")
def edicao_automatica(pid: str):
    """Faz tudo que da para fazer ANTES de renderizar, para o usuario revisar.
    Nenhum pixel e escrito aqui: so analise e configuracao do projeto."""
    _exigir_remotion()
    exigir_livre(pid)
    d = proj_dir(pid)
    p = com_padroes(ler(pid))
    src = d / "source" / p["video"]["arquivo"]
    tr = d / "captions" / "transcript.json"

    etapas = ["Analisando o audio", "Transcrevendo", "Montando os blocos",
              "Aplicando o estilo", "Preparando os cards"]

    def trabalho(t):
        q = com_padroes(ler(pid))
        t.etapa(0, "medindo silencios e nivel do audio")
        a = q["auto"]
        dur = float(q["video"]["duracao"])
        # medir_silencios: o mesmo calculo, com cache, barra e cancelamento
        # -- num .mp4 de 30 min isto levava 93s parado em 0%.
        medida = medir_silencios(pid, t)
        trechos, fica = medida["silencios"], medida["blocos"]
        q["analise"] = {"silencios": trechos, "blocos": fica}

        # APLICA o corte, nao so mede.
        #
        # Ate 09/10/2026 esta rota guardava os blocos em `analise` e ia
        # embora. `cortes` continuava vazio, entao a timeline mostrava um
        # clipe inteirico, o preview tocava os 23,23s e o contador dizia
        # 23,23s -- e a exportacao, que remede o silencio por conta propria,
        # entregava 15,66s. Do lado do cliente "Fazer tudo" completava a
        # barra e nao mudava nada na tela: era o "edicao automatica nao
        # funciona".
        #
        # Pior que a aparencia: elemento e cena sao posicionados contra essa
        # timeline falsa. O usuario punha um icone aos 17,5s porque e o que
        # o preview mostrava, e o arquivo final tinha 15,66s -- o icone nao
        # entrava. Gravar o corte aqui faz preview, timeline e arquivo
        # usarem UMA regua so, que e a premissa de motor/tempo.py.
        #
        # Nao mexe em projeto que ja tem corte: ali quem mandou foi o
        # usuario (ou uma passada anterior), e a exportacao ja prefere
        # `cortes` ao silencio remedido -- o arquivo sai igual ao de antes.
        cortes_desta_rodada = False
        if a.get("remover_silencios") and not q.get("cortes") and fica:
            q["cortes"] = [{"id": "auto%d" % i, "inicio": float(x),
                            "fim": float(y), "ativo": True}
                           for i, (x, y) in enumerate(fica)]
            cortes_desta_rodada = True
        elif a.get("remover_silencios") and not q.get("cortes"):
            cortes_desta_rodada = True       # sem silencio no audio: a transcricao decide

        t.etapa(1, "reconhecendo a fala")
        pend = motor.transcricao_pendente(tr, src)
        if pend:
            t.etapa(1, "retomando a fala de %d%%"
                       % round(100 * pend["fracao"]))
        if not tr.exists():
            dados = motor.transcrever(src, tr,
                                      aoandar=progresso_da_fala(t),
                                      cancelado=cancelador(t))
            q["etapas"]["transcricao"] = True
            q["transcricao"] = {"palavras": len(dados["words"]),
                                "idioma": dados["idioma"],
                                "modelo": dados["modelo"]}

        # Cortes invisiveis: com a fala reconhecida, cada emenda vai para
        # entre duas palavras, com folga, e o respiro dentro da frase fica
        # (motor/emendas.py). So os cortes que ESTA rodada criou: os da
        # pessoa ou de uma rodada anterior ficam como estao.
        if cortes_desta_rodada and tr.exists():
            palavras = json.loads(tr.read_text(encoding="utf-8")).get("words") or []
            # audio + pausas da transcricao (gravacao com ruido nao tem
            # silencio para o detector, mas a fala para do mesmo jeito)
            trechos2 = emendas.silencios_com_transcricao(trechos, palavras, float(a["silencio_minimo"]))
            fica2 = motor.manter(dur, trechos2, float(a["silencio_margem"]))
            q["cortes"] = cortes_limpos(fica2, palavras, dur, a)
            q["analise"]["silencios"] = trechos2
            q["analise"]["blocos"] = [[c["inicio"], c["fim"]] for c in q["cortes"]]

        t.etapa(2, "agrupando as palavras em blocos de legenda")
        if not q["legenda"].get("estilo"):
            q["legenda"]["estilo"] = "01-reels-impacto"

        t.etapa(3, "gerando a legenda no estilo escolhido")
        # Mesma regra do export: corte existente (do usuario ou o que esta
        # rota acabou de gravar) manda; os blocos medidos so valem quando
        # nao ha corte nenhum. Sem isto, num projeto com cortes manuais os
        # cards de estilo sairiam com a legenda na regua errada.
        ativos = [[float(c["inicio"]), float(c["fim"])]
                  for c in (q.get("cortes") or []) if c.get("ativo", True)]
        if ativos:
            blocos_leg = sorted(ativos)
        elif a.get("remover_silencios"):
            blocos_leg = q["analise"]["blocos"]
        else:
            blocos_leg = None
        motor.ass_do_projeto(q, tr, d / "captions" / "legenda.ass",
                             *dimensoes(q.get("formato")), blocos=blocos_leg)

        t.etapa(4, "preparando os cards de estilo")
        if not (derivados(d) / "thumbnails" / "frame_base.png").exists():
            # Conferir o retorno: sem isto a galeria falhava CALADA. O
            # caption_preview estourava (faltava um import, e depois o
            # OpenCV 5 removeu o CascadeClassifier) e o "Fazer tudo"
            # terminava dizendo "ok" com a galeria vazia -- o cliente via a
            # aba de estilos em branco sem nenhuma mensagem.
            #
            # A galeria nao e essencial para exportar, entao uma falha aqui
            # nao derruba o "Fazer tudo": ela fica registrada no log e a
            # etapa continua marcada como nao feita, que e a verdade.
            r = motor.ferramenta("caption_preview", str(src), "--out-dir",
                                 str(derivados(d) / "thumbnails"),
                                 "--transcript", str(tr))
            feita = (derivados(d) / "thumbnails" / "frame_base.png").exists()
            q["etapas"]["galeria"] = feita
            if not feita:
                logging.getLogger("vox").error(
                    "galeria nao foi gerada (codigo %s): %s",
                    r.returncode, (r.stderr or r.stdout or "")[-500:])
        gravar(pid, q)
        return {"estilo": q["legenda"]["estilo"],
                "silencios": len(q["analise"]["silencios"]),
                "cortes": len(q.get("cortes") or []),
                "duracao_antes": round(dur, 2),
                "duracao_depois": round(
                    tempo.duracao_saida(q.get("cortes"), dur), 2)}

    return tarefas.iniciar("auto", etapas, trabalho, pid)


# ----------------------------------------------------------------- export ----
def pngs_dos_elementos(q: dict, d: Path) -> dict:
    """Um PNG por elemento (icone recolorido com cache compartilhado, ou a
    imagem de midia/), na chave que grafo.py procura (`id`).

    O "id" vem da interface, mas um elemento pode chegar sem ele: de um
    project.json antigo, de um preset ou do interpretador de prompt. Antes
    isso estourava KeyError aos 57% do render; a posicao na lista serve de id.
    Um elemento com icone errado, ou sem icone, levanta erro com a explicacao
    (antes era descartado calado). Ver testes/test_elementos_no_video.py.
    """
    pngs_el = {}
    for i_el, el in enumerate(q.get("elementos") or []):
        if not el.get("id"):
            el["id"] = "el%d" % i_el
        if el.get("arquivo"):
            f = d / "midia" / el["arquivo"]
            if not f.exists():
                raise RuntimeError(
                    "o elemento %d aponta para a imagem \"%s\", que nao esta "
                    "mais na pasta do projeto. Remova-o na aba Elementos."
                    % (i_el + 1, el["arquivo"]))
            pngs_el[el["id"]] = f
            continue
        if el.get("icone") not in elementos.disponiveis():
            raise RuntimeError(
                "o elemento %d do projeto %s. Remova-o e escolha de novo "
                "na aba Elementos."
                % (i_el + 1,
                   "pede o desenho \"%s\", que nao existe no catalogo"
                   % el["icone"] if el.get("icone")
                   else "nao diz qual desenho usar"))
        cache = locais.CACHE_ELEMENTOS   # na base da pessoa, nao na pasta do programa
        cache.mkdir(parents=True, exist_ok=True)
        nome = "%s_%s_%d_%.1f_%.2f.png" % (
            el["icone"], str(el.get("cor", "FFFFFF")).lstrip("#").upper(),
            int(el.get("tamanho", 180)), float(el.get("espessura", 2.2)),
            float(el.get("sombra", 0.45)))
        f = cache / nome
        if not f.exists():
            r = motor.ferramenta(
                "elemento", "--icone", el["icone"], "--out", str(f),
                "--tamanho", str(int(el.get("tamanho", 180))),
                "--cor", str(el.get("cor", "FFFFFF")),
                "--espessura", str(float(el.get("espessura", 2.2))),
                "--sombra", str(float(el.get("sombra", 0.45))))
            if r.returncode != 0 or not f.exists():
                raise RuntimeError("elemento %s falhou: %s"
                                   % (el["icone"], (r.stderr or "")[-300:]))
        pngs_el[el["id"]] = f
    return pngs_el


def _marca_png(q: dict, d: Path, larg: int, alt: int, nome: str) -> Path | None:
    """O PNG do @ para um render (export, previa, quadro)."""
    m = q.get("marca") or {}
    tem_logo = m.get("estilo") == "logo" and m.get("logo") and (d / "midia" / m["logo"]).exists()
    if not (m.get("ativa") and ((m.get("arroba") or "").strip() or tem_logo)):
        return None
    marca_png = d / "captions" / nome
    args_m = ["--out", str(marca_png), "--arroba", m.get("arroba") or "",
              "--estilo", m.get("estilo") or "pilula", "--pos", m.get("pos") or "sup-esq",
              "--tamanho", str(int(m.get("tamanho") or 34)), "--opacidade", str(float(m.get("opacidade") or 0.78)),
              "--cor", m.get("cor") or "FFFFFF", "--cor-fundo", m.get("cor_fundo") or "000000",
              "--fonte", m.get("fonte") or "Montserrat ExtraBold", "--largura", str(larg), "--altura", str(alt)]
    if m.get("sublinha"):
        args_m += ["--sublinha", m["sublinha"]]
    if m.get("instagram"):
        args_m += ["--instagram"]
    if m.get("x") is not None and m.get("y") is not None:
        args_m += ["--x", str(float(m["x"])), "--y", str(float(m["y"]))]
    if m.get("rot"):
        args_m += ["--rot", str(float(m["rot"]))]
    if tem_logo:
        args_m += ["--logo", str(d / "midia" / m["logo"])]
    motor.ferramenta("watermark", *args_m)
    return marca_png if marca_png.exists() else None


QUADRO_LARGURA = 540


def _caminho_fundo(fundo: dict, d: Path) -> Path | None:
    """Arquivo do fundo trocado: imagem/video de midia/ ou cenario (biblioteca
    ou proprio). Cenario escolhido que sumiu e erro com o que fazer."""
    if fundo["modo"] == "cenario":
        cam = cenarios.resolver(fundo, d)
        if cam is None:
            raise RuntimeError("o cenário escolhido não está mais disponível. Escolha outro na aba Fundo.")
        return cam
    if fundo["modo"] in ("imagem", "video") and fundo.get("arquivo"):
        cand = d / "midia" / fundo["arquivo"]
        if cand.exists():
            return cand
    return None


@app.get("/api/cenarios")
def listar_cenarios():
    """Biblioteca de cenarios licenciados (_cenarios/LICENCAS.md): so o que
    tem licenca aceita E arquivo presente."""
    return {"cenarios": [{**c, "miniatura": "/api/cenarios/%s/miniatura" % c["id"],
                          "arquivo": "/api/cenarios/%s/arquivo" % c["id"]} for c in cenarios.listar()]}


@app.get("/api/cenarios/{cid}/miniatura")
def miniatura_cenario(cid: str):
    if cenarios.caminho(cid) is None:
        raise HTTPException(404, "cenário não está na biblioteca: %s" % cid)
    return FileResponse(str(cenarios.miniatura(cid, 240)), media_type="image/jpeg")


@app.get("/api/cenarios/{cid}/arquivo")
def arquivo_cenario(cid: str):
    cam = cenarios.caminho(cid)
    if cam is None:
        raise HTTPException(404, "cenário não está na biblioteca: %s" % cid)
    return FileResponse(str(cam))


def quadro_composto(pid: str, t: float, largura: int = QUADRO_LARGURA) -> Path:
    """UM quadro do video no instante t (tempo da FONTE), composto como o
    MP4 final: legenda, @, icones, imagens, 3D e motion prontos -- em
    resolucao de conferencia, sem recorte de fundo nem cenas (sao material,
    e custariam minutos). E a autoconferencia visual do agente: o PNG fica
    em <projeto>/_agente/quadros/, que a cerca deixa o modelo ler.

    Como: o grafo e montado com UM bloco [t-0.3, t+0.3] (os `select` por
    quadro so deixam passar esse trecho, mas o decode vem do inicio -- no
    proxy sao poucos segundos) e o quadro sai em `-ss 0.3` da saida.

    A composicao e feita no TAMANHO DE SAIDA do projeto (1080x1920 no 9:16),
    como o export: ASS, PNG do @, icones (px a 1080) e WebM do motion
    (quadro inteiro) sao todos dessa regua -- compor a 540 deixava a legenda
    e o @ com o dobro do tamanho (medido em 11/10/2026: legenda cortada nas
    laterais). So o PNG final e reduzido para `largura`.
    """
    d = proj_dir(pid)
    q = com_padroes(ler(pid))
    dur = float(q["video"]["duracao"])
    t = max(0.0, min(dur - 0.05, float(t)))
    proxy = derivados(d) / "proxy" / "preview.mp4"
    src = proxy if proxy.exists() else d / "source" / q["video"]["arquivo"]
    larg, alt = dimensoes(q.get("formato"))
    pasta_q = d / "_agente" / "quadros"
    pasta_q.mkdir(parents=True, exist_ok=True)
    # JPEG, nao PNG: um quadro de video em PNG passa de 1 MB e estoura o
    # buffer de mensagem do SDK quando o agente le a imagem (medido em
    # 11/10/2026: "JSON message exceeded maximum buffer size"); em JPEG q3
    # fica em ~80 kB e o modelo enxerga igual
    saida = pasta_q / ("q_%05.2f.jpg" % t)
    # O bloco comeca no t0 da camada mais antiga que esta na tela em t (ate
    # 8 s antes): com [t-0.3, t+0.3] cada camada entrava no quadro no COMECO
    # da propria animacao (mascara pela metade, card ainda inclinado) e o
    # agente julgava um estado que nao existe no video. Medido em 11/10/2026
    # nas folhas lado a lado. Custa alguns segundos a mais de filtro.
    inicio_camadas = [float(e.get("t0") or 0) for lista in ("elementos", "elementos3d", "motion")
                      for e in (q.get(lista) or [])
                      if float(e.get("t0") or 0) <= t <= float(e.get("t1") or 0)]
    a = max(0.0, min([t - 0.3] + inicio_camadas), t - 8.0)
    b = min(dur, t + 0.3)
    blocos = [[a, b]]
    tr = d / "captions" / "transcript.json"
    ass = motor.ass_do_projeto(q, tr, d / "captions" / "_quadro.ass", larg, alt, blocos=blocos) if tr.exists() else None
    marca_png = _marca_png(q, d, larg, alt, "_quadro_marca.png")
    q2 = json.loads(json.dumps(q))
    # so o que existe neste instante: o grafo recusa (com razao, no export)
    # um elemento sem nenhum quadro dentro dos blocos mantidos
    for lista in ("elementos", "elementos3d", "motion"):
        q2[lista] = [e for e in (q2.get(lista) or [])
                     if float(e.get("t0") or 0) < b and float(e.get("t1") or 0) > a]
    q2["cenas"] = [c for c in (q2.get("cenas") or [])
                   if c.get("arquivo") and (d / "midia" / c["arquivo"]).exists()
                   and float(c.get("t0") or 0) < b and float(c.get("t1") or 0) > a]
    cenas_ok = {c["id"]: d / "midia" / c["arquivo"] for c in q2["cenas"] if c.get("id")}
    fundo = {**composicao.FUNDO_PADRAO, **(q2.get("fundo") or {})}
    # Etapa 4: fundo/cenario e camadas atras da pessoa entram no quadro de
    # conferencia com o alfa de UM quadro (~1 s), para o agente ver a pessoa
    # na frente do titulo. Sem o modelo de recorte, compoe sem recorte e as
    # camadas de tras aparecem na frente (nada some; o relatorio avisa).
    caminho_matte = None
    if profundidade.precisa_recorte(q2) and matte.disponivel():
        try:
            caminho_matte = matte.alfa_de_quadro(src, ENV, t, pasta_q / ("alfa_%05.2f.png" % t),
                                                 float(fundo["contencao"]), float(fundo["borda"]),
                                                 largura_tela=larg)
        except RuntimeError as e:
            logging.getLogger("vox").warning("quadro %.2f sem recorte: %s", t, e)
            caminho_matte = None
    caminho_fundo = _caminho_fundo(fundo, d) if caminho_matte is not None else None
    if caminho_matte is None:
        q2["fundo"] = dict(composicao.FUNDO_PADRAO)
        q2["cenas"] = []; cenas_ok = {}
    pngs_el = pngs_dos_elementos(q2, d)
    caminhos_motion, _avisos = arquivos_motion(q2, d)
    entradas, vf, _ = grafo.montar(q2, ass, marca_png, blocos, larg, alt, caminho_matte, caminho_fundo, cenas_ok, None,
                                   fontsdir=FONTES_DIR, pngs_elementos=pngs_el, caminhos_motion=caminhos_motion)
    args = ["-y", "-i", str(src)]
    for e in entradas:
        args += e
    vf = vf + ";[v]scale=%d:-2[vq]" % int(largura)
    args += ["-filter_complex", vf, "-map", "[vq]", "-ss", "%.3f" % (t - a), "-frames:v", "1",
             "-q:v", "3", str(saida)]
    r = subprocess.run([caminhos.ffmpeg_exe(), "-hide_banner", "-nostats", "-loglevel", "error", *args],
                       capture_output=True, text=True, env=ENV, cwd=str(d / "captions"),
                       creationflags=caminhos.SEM_JANELA)
    if r.returncode != 0 or not saida.exists():
        raise RuntimeError("nao consegui compor o quadro em %.2fs: %s" % (t, (r.stderr or "")[-400:]))
    # a pasta nao cresce sem limite: ficam os 40 quadros mais recentes
    velhos = sorted(pasta_q.glob("q_*.*"), key=lambda f: f.stat().st_mtime)
    for f in velhos[:-40]:
        try:
            f.unlink()
        except OSError:
            pass
    return saida


@app.get("/api/projetos/{pid}/quadro")
def quadro(pid: str, t: float):
    """O quadro composto em t (JPEG), para a tela e para testes."""
    from fastapi.responses import FileResponse
    try:
        f = quadro_composto(pid, t)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return FileResponse(str(f), media_type="image/jpeg")


ETAPAS_EXPORTAR = ["Salvando o projeto", "Conferindo as configurações",
                   "Transcrevendo", "Sincronizando a legenda",
                   "Recortando e montando as camadas",
                   "Renderizando", "Conferindo o arquivo"]


def aplicar_trilhas_na_exportacao(q: dict) -> dict:
    """Trilhas ocultas/mudas da timeline valem na exportacao, como no preview.

    CC oculta desliga a legenda: sem ela nao ha ASS nem filtro de legenda.
    """
    tril = q.get("trilhas") or {}
    if (tril.get("EL") or {}).get("oculta"):
        q["elementos"], q["motion"], q["elementos3d"], q["cenas"] = [], [], [], []
        q["divisoes"] = []
    if (tril.get("CC") or {}).get("oculta"):
        q.setdefault("legenda", {})["ativa"] = False
    return q


@app.post("/api/projetos/{pid}/exportar")
def exportar(pid: str, opcoes: dict | None = None):
    if not _licenciado():
        raise HTTPException(402, _MSG_SEM_LICENCA)
    exigir_livre(pid)
    opcoes = opcoes or {}
    d = proj_dir(pid)
    p = com_padroes(ler(pid))
    src = d / "source" / p["video"]["arquivo"]
    tr = d / "captions" / "transcript.json"
    # "parte": exporta so a parte N da serie como <projeto>-parte-N.mp4 (o final.mp4 nao muda)
    parte = opcoes.get("parte")
    if parte is not None:
        try:
            parte = partes.validar(p, parte)
        except ValueError as e:
            raise HTTPException(400, str(e))
    saida = d / "renders" / (partes.nome_arquivo(p, parte) if parte else "final.mp4")
    saida.parent.mkdir(parents=True, exist_ok=True)

    etapas = ETAPAS_EXPORTAR

    def trabalho(t):
        q = com_padroes(ler(pid))
        t.etapa(0, "gravando o estado do projeto")
        q["render"].update({k: v for k, v in opcoes.items()
                            if k in ("qualidade", "fps", "hardware")})
        gravar(pid, q)

        # Exportar de novo SEM ter mudado nada recomecava do zero (13/10/2026,
        # 4 min num iPhone 4K): mesma edicao, mesmas opcoes e mesmos arquivos
        # = o final.mp4 que ja existe, na hora.
        chave = _chave_exportacao(com_padroes(ler(pid)), d, src, tr, opcoes)
        guardado = saida.with_suffix(".exportacao.json")
        try:
            antes = json.loads(guardado.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            antes = {}
        if antes.get("chave") == chave and saida.is_file() and not motor.problemas_mp4(saida):
            t.etapa(6, "nada mudou desde a última exportação: usando o vídeo pronto")
            r_antes = {**(antes.get("resultado") or {"arquivo": saida.name, "pasta": str(saida.parent)}),
                       "reaproveitado": True}
            # a copia da Area de Trabalho pode ter sido apagada ou movida: sem ela, copia de novo
            if not (r_antes.get("copia_cliente") and Path(r_antes["copia_cliente"]).is_file()):
                r_antes.pop("copia_cliente", None)
                nova = pasta_cliente.copiar(saida, p.get("nome") or pid, opcoes.get("_versao"))
                if nova:
                    r_antes["copia_cliente"] = str(nova)
            return r_antes
        guardado.unlink(missing_ok=True)

        t.etapa(1, "conferindo o encoder e o destino")
        caps = motor.capacidades()
        alvo = q["render"].get("hardware", "auto")
        escolhido = caps["escolhido"] if alvo == "auto" else alvo
        larg, alt = dimensoes(q.get("formato"))

        t.etapa(2, "garantindo a transcrição")
        aplicar_trilhas_na_exportacao(q)
        quer_legenda = q["legenda"].get("ativa", True) and q["legenda"].get("estilo")
        if quer_legenda and not tr.exists():
            dados = motor.transcrever(src, tr,
                                      aoandar=progresso_da_fala(t),
                                      cancelado=cancelador(t))
            q["etapas"]["transcricao"] = True
            q["transcricao"] = {"palavras": len(dados["words"]),
                                "idioma": dados["idioma"],
                                "modelo": dados["modelo"]}
            gravar(pid, q)

        # Os trechos mantidos sao decididos AQUI, antes da legenda, porque a
        # legenda e queimada depois do corte e precisa da mesma lista que o
        # `select` vai receber. Corte feito pela pessoa (ou pelo "Fazer
        # tudo") manda; so sem nenhum corte e que o silencio e medido agora
        # -- medir e depois descartar era uma passada de audio jogada fora.
        blocos = None
        ativos = [[float(c["inicio"]), float(c["fim"])]
                  for c in (q.get("cortes") or []) if c.get("ativo", True)]
        if ativos:
            blocos = sorted(ativos)
        elif q["auto"].get("remover_silencios"):
            a = q["auto"]
            trechos = motor.silencios(src, float(a["silencio_limiar"]),
                                      float(a["silencio_minimo"]))
            blocos = motor.manter(float(q["video"]["duracao"]), trechos,
                                  float(a["silencio_margem"]))

        # exportar so uma parte: o motor recebe apenas os trechos dela e as camadas
        # que ficam inteiras em outra parte saem da conta. `q_cru` e o projeto de
        # verdade: o que for gravado daqui para a frente nunca pode ser o filtrado.
        q_cru, blocos_cheio = q, blocos
        if parte:
            blocos = partes.blocos_da_parte(blocos_cheio, q.get("serie"), float(q["video"]["duracao"]), parte)
            q = partes.so_da_parte(q_cru, blocos)

        t.etapa(3, "escrevendo a legenda palavra a palavra")
        ass = motor.ass_do_projeto(q, tr, d / "captions" / "legenda.ass",
                                   larg, alt, blocos=blocos,
                                   na_grade=True) if quer_legenda else None

        t.etapa(4, "montando a marca d'água e o tratamento de áudio")
        marca_png = None
        m = q.get("marca") or {}
        tem_logo = m.get("estilo") == "logo" and m.get("logo")             and (d / "midia" / m["logo"]).exists()
        if m.get("ativa") and ((m.get("arroba") or "").strip() or tem_logo):
            marca_png = d / "captions" / "marca.png"
            args_m = ["--out", str(marca_png),
                      "--arroba", m.get("arroba") or "",
                      "--estilo", m.get("estilo") or "pilula",
                      "--pos", m["pos"],
                      "--tamanho", str(int(m["tamanho"])),
                      "--opacidade", str(float(m["opacidade"])),
                      "--cor", m.get("cor") or "FFFFFF",
                      "--cor-fundo", m.get("cor_fundo") or "000000",
                      "--fonte", m.get("fonte") or "Montserrat ExtraBold",
                      "--largura", str(larg), "--altura", str(alt)]
            if m.get("sublinha"):
                args_m += ["--sublinha", m["sublinha"]]
            if m.get("instagram"):
                args_m += ["--instagram"]
            if m.get("x") is not None and m.get("y") is not None:
                args_m += ["--x", str(float(m["x"])), "--y", str(float(m["y"]))]
            if m.get("rot"):
                args_m += ["--rot", str(float(m["rot"]))]
            if tem_logo:
                args_m += ["--logo", str(d / "midia" / m["logo"])]
            r = motor.ferramenta("watermark", *args_m)
            if r.returncode != 0 or not marca_png.exists():
                raise RuntimeError("marca falhou: " + (r.stderr or "")[-500:])

        # ---- recorte da pessoa, so quando ha fundo ou cena ----
        fundo = {**composicao.FUNDO_PADRAO, **(q.get("fundo") or {})}
        cenas_ok = {c["id"]: d / "midia" / c["arquivo"]
                    for c in (q.get("cenas") or [])
                    if c.get("arquivo") and (d / "midia" / c["arquivo"]).exists()}
        # B-roll cobre a tela: nao precisa recortar ninguem. So a cena que
        # fica ATRAS da pessoa exige o alfa -- e o recorte leva minutos.
        # Etapa 4: tambem qualquer camada com profundidade atras/fundo
        precisa_recorte = profundidade.precisa_recorte(
            {**q, "cenas": [c for c in (q.get("cenas") or []) if c.get("id") in cenas_ok or not c.get("arquivo")]})

        caminho_matte = None
        ganho_cm = None
        if precisa_recorte:
            if not matte.disponivel():
                raise RuntimeError(
                    "modelo de recorte ausente em _modelos/. Sem ele não dá "
                    "para trocar o fundo nem pôr cena atrás da pessoa.")
            t.etapa(4, "recortando a pessoa (sem GPU, leva alguns minutos)")
            caminho_matte = d / "midia" / "_alfa.mp4"
            matte.gerar(src, caminho_matte, ENV,
                        float(q["video"]["duracao"]),
                        float(q["video"].get("fps") or 30),
                        float(fundo["contencao"]), float(fundo["borda"]),
                        passo=int((q.get("fundo") or {}).get("passo_recorte", 3)),
                        suavizar=int((q.get("fundo") or {}).get("suavizar", 3)),
                        largura_tela=larg,
                        progresso=lambda f: t.progresso_na_etapa(
                            f, "recorte %d%%" % round(f * 100)))

            if float(fundo["color_match"]) > 0 and fundo["modo"] != "nenhum":
                # amostra poucos quadros: a media de cor de uma cena nao muda
                # o bastante para justificar ler o video inteiro
                dur = float(q["video"]["duracao"])
                inst = [dur * k for k in (0.15, 0.35, 0.55, 0.75)]
                media_pessoa = matte.medias_de_cor(src, ENV, inst)
                if fundo["modo"] == "cor":
                    media_fundo = composicao.hex_para_rgb(fundo["cor"])
                elif fundo["modo"] == "desfoque":
                    media_fundo = media_pessoa
                elif fundo["modo"] == "cenario":
                    cam = cenarios.resolver(fundo, d)
                    media_fundo = (matte.medias_de_cor(cam, ENV, [0.0])
                                   if cam is not None and cam.exists() else media_pessoa)
                else:
                    cam = d / "midia" / (fundo.get("arquivo") or "")
                    media_fundo = (matte.medias_de_cor(cam, ENV, [0.0])
                                   if cam.exists() else media_pessoa)
                ganho_cm = composicao.ganho_color_match(
                    media_pessoa, media_fundo, float(fundo["color_match"]))

        caminho_fundo = _caminho_fundo(fundo, d)

        # cada elemento vira um PNG recolorido, com cache compartilhado
        #
        # O "id" vem da interface, mas um elemento pode chegar sem ele: de um
        # project.json antigo, de um preset ou do interpretador de prompt.
        # Antes isso estourava KeyError aos 57% do render -- depois do recorte
        # e da transcricao, o trabalho caro ja feito e jogado fora por uma
        # chave que da para preencher. Agora a posicao na lista serve de id, e
        # e a MESMA chave que grafo.py procura.
        pngs_el = pngs_dos_elementos(q, d)

        q["motion"] = _esperar_motion(pid, q, t)
        caminhos_motion, avisos = arquivos_motion(q, d)
        # selos da serie (PARTE n / Continua): saem da serie e dos trechos mantidos
        # desta exportacao; nao ficam no project.json. Sem Remotion, avisa e segue.
        q_grafo = q
        if (q.get("serie") or {}).get("pontos"):
            t.etapa(4, "desenhando os selos das partes")
            selos_prontos, selos_cam, selos_av = selos.preparar(
                q, d, remotion.renderizar, licenca=cofre.chave_remotion(),
                cortes=blocos_cheio or [], parte=parte, rosto=_rosto_ou_nada(pid))
            caminhos_motion.update(selos_cam)
            avisos = [*avisos, *selos_av]
            q_grafo = {**q, "motion": [*(q.get("motion") or []), *selos_prontos]}
        for av in avisos:
            t.etapa(4, av)
        # legenda premium: camada do Remotion no lugar do ASS (que o
        # ass_do_projeto nao gera para esses presets)
        legenda_cam = None
        if quer_legenda and tr.exists() and legenda_premium.eh_premium(q):
            t.etapa(4, "desenhando a legenda premium")
            import tempo as _tempo
            dur_f = float(q["video"]["duracao"])
            seg_saida = _tempo.duracao_saida(blocos, dur_f) if blocos else dur_f
            legenda_cam = legenda_premium.camada(
                q, tr, d / "captions" / "legenda_premium.webm", larg, alt, blocos, seg_saida,
                licenca=cofre.chave_remotion(),
                progresso=lambda f: t.progresso_na_etapa(f, "legenda premium %d%%" % round(f * 100)))
        if q["video"].get("hdr") and not q["video"].get("transferencia"):
            q["video"]["transferencia"] = motor.transferencia(src)   # projeto de antes do campo
        entradas, vf, _compondo = grafo.montar(
            q_grafo, ass, marca_png, blocos, larg, alt, caminho_matte,
            caminho_fundo, cenas_ok, ganho_cm,
            fontsdir=FONTES_DIR,
            pngs_elementos=pngs_el,
            caminhos_motion=caminhos_motion,
            legenda_camada=legenda_cam)
        # Projeto importado antes de o campo existir nao tem audio_inicio.
        # Descobrir agora e guardar: sem ele o corte ignora o atraso da
        # trilha e a fala sai adiantada em relacao a imagem.
        if q["video"].get("audio_inicio") is None:
            try:
                q["video"]["audio_inicio"] = dados_video(src).get(
                    "audio_inicio", 0.0)
                gravar(pid, q_cru)      # `video` e o mesmo dicionario nos dois
            except Exception:
                q["video"]["audio_inicio"] = 0.0
        af = motor.filtro_audio(
            q, blocos, float((q["video"] or {}).get("fps") or 0))

        t.etapa(5, "renderizando")
        # as entradas extras (alfa, cenario, cenas, marca) vem do grafo, na
        # ordem exata em que ele numerou os filtros
        args = ["-y", "-i", str(src)]
        for e in entradas:
            args += e
        filtros = vf + (";" + af if q["video"].get("tem_audio") else "")
        args += ["-filter_complex", filtros, "-map", "[v]"]
        if q["video"].get("tem_audio"):
            args += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", *motor.AUDIO_SAIDA]
        else:
            args += ["-an"]
        args += motor.params_encoder(q["render"].get("qualidade", "alta"),
                                     escolhido)
        if q["render"].get("fps"):
            args += ["-r", str(q["render"]["fps"])]
        # -shortest: com cenario em video e -stream_loop -1 a entrada e
        # infinita, e sem isto o render nunca terminaria
        # -t: limite duro no planejado (+0,1 s). Um video que nao encerra (overlay + fps no fim da
        # cadeia) saiu com 1802 s em vez de 54 s no export da versao (28/10/2026); aqui e a mesma rede
        # (em quadros, como o `select` do grafo: a soma de tempos erra 2-3 quadros com muitos cortes)
        _fps_t = float(q["video"].get("fps") or 30)
        _dur_t = float(q["video"]["duracao"])
        _plano_t = (tempo.duracao_saida_em_quadros(blocos, _dur_t, _fps_t) / _fps_t) if blocos else _dur_t
        args += ["-t", "%.3f" % (_plano_t + 0.25),
                 "-shortest",
                 "-colorspace", "bt709", "-color_primaries", "bt709",
                 "-color_trc", "bt709", "-color_range", "tv",
                 "-movflags", "+faststart", "-progress", "pipe:1", "-nostats",
                 str(saida)]

        total = sum(b - a for a, b in blocos) if blocos \
            else float(q["video"]["duracao"])
        # cwd na pasta das legendas: o filtro `ass=` recebe so o nome do
        # arquivo, sem caminho para escapar no filtergraph
        # stderr vai para ARQUIVO, nunca para um pipe: lendo so o stdout
        # atras do progresso, o buffer do stderr enchia com os avisos do
        # libass (um por dialogo) e o ffmpeg travava no fim do render, sem
        # erro nenhum, esperando alguem esvaziar o cano.
        log = d / "renders" / "ffmpeg.log"
        with log.open("w", encoding="utf-8", errors="replace") as ferr:
            proc = subprocess.Popen([caminhos.ffmpeg_exe(), "-hide_banner", *args],
                                    stdout=subprocess.PIPE, stderr=ferr,
                                    text=True, env=ENV, cwd=str(d / "captions"),
        creationflags=caminhos.SEM_JANELA)
            pedido_em = None
            # contador da tela: segundos ja renderizados, total e o que falta
            # (pela velocidade medida neste render). Antes a tela ficava em
            # "renderizando" sem nada mudar ate o 1o quadro sair (12/10/2026).
            t0_render = time.time()
            t.publicar(render_inicio=t0_render, render_total_s=round(total, 1), render_feito_s=0.0, eta_s=None)
            for linha in proc.stdout:
                m2 = re.match(r"out_time_us=(\d+)", linha.strip())
                if m2 and total > 0:
                    seg = int(m2.group(1)) / 1e6
                    gasto = time.time() - t0_render
                    eta = (gasto / seg) * (total - seg) if seg > 0.5 else None
                    t.publicar(render_feito_s=round(seg, 1), eta_s=None if eta is None else round(eta))
                    t.progresso_na_etapa(seg / total,
                                         "%.1fs de %.1fs" % (seg, total))
                # Cancelar um render de 30 minutos no meio: pede ao ffmpeg
                # para terminar e, se ele nao sair, mata. Diferente da
                # transcricao, aqui nao ha o que aproveitar do arquivo pela
                # metade -- ele e apagado logo abaixo.
                if tarefas.cancelado(t.id) and pedido_em is None:
                    pedido_em = time.time()
                    proc.terminate()
                if pedido_em and time.time() - pedido_em > 10:
                    proc.kill()
                    break
            proc.wait()
        if tarefas.cancelado(t.id):
            saida.unlink(missing_ok=True)
            raise motor.Cancelado("exportação cancelada; o arquivo pela "
                                  "metade foi apagado")
        if proc.returncode != 0:
            cauda = log.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(
                "render falhou:\n"
                + "\n".join(cauda.strip().splitlines()[-12:]))

        t.etapa(6, "conferindo o arquivo gerado")
        info = dados_video(saida)
        if not info["largura"] or info["duracao"] < 0.3:
            raise RuntimeError("o arquivo final saiu inválido")
        motor.exigir_mp4_compativel(saida)
        # a duracao planejada: os quadros que o select mantem, no fps da fonte
        # (sem corte, a duracao da fonte). Fora da tolerancia vira aviso escrito.
        fps_plano = float(q["video"].get("fps") or 30)
        dur_plano = float(q["video"]["duracao"])
        esperado_s = (tempo.duracao_saida_em_quadros(blocos, dur_plano, fps_plano) / fps_plano
                      if blocos else dur_plano)
        conferencia = motor.conferir_duracao_saida(saida, esperado_s, fps_plano)
        for c in conferencia:
            print("[exportar] conferencia: %s" % c, file=sys.stderr, flush=True)
        q = com_padroes(ler(pid))
        copia = pasta_cliente.copiar(
            saida, q.get("nome") or pid,
            opcoes.get("_versao") or ("parte-%d" % parte if parte else None))
        feito = {"arquivo": saida.name, **info, "encoder": escolhido,
                 "em": datetime.now().isoformat(timespec="seconds"),
                 **({"pasta_cliente": str(copia.parent)} if copia else {})}
        if parte:
            # uma parte nao e "o render do projeto": final.mp4 e etapas.render ficam como estao
            q["ultimo_render_partes"] = {**(q.get("ultimo_render_partes") or {}), str(parte): feito}
        else:
            q["etapas"]["render"] = True
            q["ultimo_render"] = feito
        gravar(pid, q)
        if q.get("modo_mao") and not parte:
            # versao a mao: o render vira o final.mp4 da versao salva
            # (CONTRATO-VERSAO-MAO.md). Falhar aqui nao desfaz a exportacao.
            try:
                if opcoes.get("_versao"):
                    # exportar-versao de uma versao a mao: o render e DELA
                    agente_versao_mao.ligar_render_em(d, saida, opcoes["_versao"])
                else:
                    agente_versao_mao.ligar_render(d, saida)
            except Exception as e:  # noqa: BLE001 -- o arquivo exportado ja esta pronto
                avisos.append("a versão à mão não recebeu o render: %s" % e)
        r = {"arquivo": saida.name, **info, "encoder": escolhido,
             "pasta": str(saida.parent), "avisos": avisos, "conferencia": conferencia,
             **({"copia_cliente": str(copia)} if copia else {})}
        if opcoes.get("_versao"):
            r["versao"] = opcoes["_versao"]
            r["exportado"] = True
        if parte:
            r["parte"] = parte
        if not avisos and not conferencia:
            # so guarda para reaproveitar quando saiu completo (sem motion faltando)
            # e conferido: arquivo com ressalva nao e devolvido "na hora" da proxima vez
            guardado.write_text(json.dumps({"chave": chave, "resultado": r}, ensure_ascii=False), encoding="utf-8")
        return r

    return tarefas.iniciar("exportar", etapas, trabalho, pid)


# o que NAO muda o video exportado (contadores, estado de tela, cache)
_EXPORT_IGNORAR = {"revisao", "atualizado_em", "criado_em", "etapas", "proxy", "preview", "transcricao",
                   "ultimo_render", "ultimo_render_partes", "nome", "id", "analise", "galeria"}
_MOTION_VOLATIL = {"estado", "progresso", "render_s", "erro", "fila_em", "situacao"}


def _chave_exportacao(q: dict, d: Path, src: Path, tr: Path, opcoes: dict) -> str:
    """Impressao digital de tudo o que entra no video exportado: o projeto
    (sem os campos que nao mudam a imagem), as opcoes, os arquivos usados
    (tamanho e data) e o codigo do render. Igual = o mesmo video."""
    import hashlib
    h = hashlib.sha256()
    limpo = {k: v for k, v in q.items() if k not in _EXPORT_IGNORAR}
    limpo["motion"] = [{k: v for k, v in m.items() if k not in _MOTION_VOLATIL}
                       for m in (q.get("motion") or []) if isinstance(m, dict)]
    limpo["_opcoes"] = {k: v for k, v in (opcoes or {}).items() if k in ("qualidade", "fps", "hardware", "_versao", "parte")}
    h.update(json.dumps(limpo, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8"))
    arquivos = [src, tr]
    if (d / "midia").is_dir():
        arquivos += sorted(f for f in (d / "midia").rglob("*") if f.is_file())
    aqui = Path(__file__).resolve().parent
    arquivos += [aqui / "grafo.py", aqui / "motor.py", aqui / "legenda_premium.py", aqui / "app.py"]
    for f in arquivos:
        try:
            st = f.stat()
            h.update(("%s|%d|%d;" % (f.name, st.st_size, int(st.st_mtime))).encode("utf-8"))
        except OSError:
            h.update(("%s|-;" % f.name).encode("utf-8"))
    return h.hexdigest()


ESPERA_MOTION_S = 300


def _esperar_motion(pid: str, q: dict, t, limite_s: int = ESPERA_MOTION_S) -> list:
    """A exportacao espera os motion deste projeto que ainda estao na fila ou
    renderizando (ate `limite_s`), para o video final ter o que o preview
    mostra. Devolve a lista `motion` relida do disco."""
    fim = time.time() + limite_s
    while True:
        pend = [m for m in (q.get("motion") or []) if m.get("estado") in ("fila", "renderizando")
                and remotion.FILA.situacao(m.get("id")) is not None
                and (remotion.FILA.situacao(m.get("id")) or {}).get("estado") in ("fila", "renderizando")]
        if not pend or time.time() > fim or tarefas.cancelado(t.id):
            break
        t.etapa(4, "esperando o motion %s terminar na fila" % (pend[0].get("tipo") or pend[0].get("id")))
        time.sleep(1.0)
        try:
            q["motion"] = (ler(pid).get("motion") or [])
        except Exception:
            break
    return q.get("motion") or []


def arquivos_motion(q: dict, d: Path) -> tuple[dict, list[str]]:
    """Os WebM dos motion graphics que EXISTEM, e um aviso para cada um que
    nao existe (render falhou, Remotion ausente, arquivo apagado).

    A regra e a condicao 3 do pedido: se o Node/Chromium do Remotion falhar
    no computador do cliente, o VOX nao trava -- avisa e exporta sem esses
    efeitos. Por isso aqui nada levanta erro; quem falta vira texto na barra
    e no resultado da exportacao.
    """
    caminhos_motion: dict = {}
    avisos: list[str] = []
    for n, mo in enumerate(q.get("motion") or []):
        mid = mo.get("id") or ("motion %d" % (n + 1))
        f = d / "midia" / (mo.get("arquivo") or "")
        if mo.get("arquivo") and f.exists() and mo.get("estado", "ok") == "ok":
            caminhos_motion[mo.get("id")] = f
        else:
            if mo.get("estado") in ("fila", "renderizando"):
                motivo = "ainda esta na fila de render; exporte de novo quando terminar"
            else:
                motivo = mo.get("erro") or "o render do Remotion nao existe"
            avisos.append("motion %s (%s, %.1f-%.1fs) ficou de fora: %s"
                          % (mid, mo.get("tipo") or "?", float(mo.get("t0") or 0),
                             float(mo.get("t1") or 0), motivo))
    return caminhos_motion, avisos


def aplicar_rotacao_exif(caminho: Path) -> bool:
    """Gira a imagem de acordo com o EXIF e apaga a marca.

    Foto de celular vem quase sempre na horizontal, com uma etiqueta EXIF
    dizendo "gire isto". O navegador obedece a etiqueta ao exibir; o ffmpeg
    NAO obedece ao compor. O resultado era uma foto certa no preview e
    deitada no MP4 -- sem nada no projeto que explicasse a diferenca.

    Girar de verdade no momento da importacao resolve dos dois lados: o
    arquivo em disco passa a estar na orientacao em que sera usado, e nao
    sobra etiqueta para alguem interpretar de um jeito diferente.
    """
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return False
    try:
        with Image.open(caminho) as im:
            exif = im.getexif()
            orient = exif.get(274) if exif else None
            if not orient or orient == 1:
                return False
            corrigida = ImageOps.exif_transpose(im)
            dados = corrigida.info
            dados.pop("exif", None)
            corrigida.save(caminho, **{k: v for k, v in dados.items()
                                       if k in ("quality", "icc_profile")})
        return True
    except Exception as e:              # imagem quebrada nao derruba o upload
        print("rotacao EXIF ignorada em %s: %s" % (caminho.name, e),
              file=sys.stderr, flush=True)
        return False


@app.post("/api/projetos/{pid}/midia")
async def enviar_midia(pid: str, alvo: str = "fundo", file: UploadFile = File(...)):
    """Cenario de fundo ou cena de um trecho.

    Fica em midia/ do projeto, ao lado do original -- nunca sobrescreve o
    source. `alvo` e "fundo" ou "cena:<id>"; o que muda e so onde o caminho
    vai parar no project.json.
    """
    d = proj_dir(pid)
    nome = Path(file.filename or "midia.bin").name
    seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", nome)[:80] or "midia.bin"
    dst = d / "midia" / seguro
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)

    ext = dst.suffix.lower()
    tipo = "video" if ext in (".mp4", ".mov", ".webm", ".mkv", ".m4v") else "imagem"
    if tipo == "imagem":
        aplicar_rotacao_exif(dst)
    if alvo == "agente":
        # imagem arrastada para o chat do Editar com IA: fica em midia/ e no
        # manifesto; o que fazer com ela e o agente que decide, a pedido
        import noticia
        noticia.registrar(d, {"arquivo": seguro, "tipo": "enviada", "origem": "arrastada para o chat",
                              "enviado_em": datetime.now().isoformat(timespec="seconds")})
        return {"arquivo": seguro, "tipo": tipo}
    p = com_padroes(ler(pid))
    if alvo == "fundo":
        p["fundo"]["arquivo"] = seguro
        p["fundo"]["_novo"] = True       # gravar() troca por `encaixe`
        p["fundo"].pop("encaixe", None)
        if p["fundo"].get("modo") not in ("imagem", "video"):
            p["fundo"]["modo"] = tipo
    elif alvo == "logo":
        p["marca"]["logo"] = seguro
        p["marca"]["estilo"] = "logo"
    elif alvo.startswith("cena:"):
        cid = alvo[5:]
        for c in p.get("cenas") or []:
            if c.get("id") == cid:
                c["arquivo"] = seguro
                c["tipo"] = tipo
    return conferir_etapas(gravar(pid, p))


@app.get("/api/projetos/{pid}/versoes")
def listar_versoes(pid: str):
    """Tres edicoes diferentes do mesmo material, para comparar e escolher."""
    return versoes.montar(com_padroes(ler(pid)))


@app.post("/api/projetos/{pid}/versoes/{vid}")
def aplicar_versao(pid: str, vid: str):
    p = com_padroes(ler(pid))
    alvo = next((v for v in versoes.montar(p) if v["id"] == vid), None)
    if alvo is None:
        raise HTTPException(404, "versao desconhecida: %s" % vid)
    return conferir_etapas(gravar(pid, versoes.aplicar(p, alvo)))


@app.get("/api/motion/tipos")
def motion_tipos():
    """Catalogo da biblioteca de motion para a tela (tipos, descricao,
    tamanho, y padrao, args) e se o Remotion esta pronto."""
    import motion_lib
    return {"tipos": motion_lib.para_api(), "disponivel": remotion.disponivel(),
            "bloqueio": getattr(remotion, "bloqueio", lambda: None)()}


def _exigir_remotion() -> None:
    """Edicao automatica, tres versoes e modelos precisam do Remotion (decisao
    da cliente, 2026-10-11): sem ele a rota recusa com o motivo e o caminho
    (instalar na primeira abertura / Configuracao). `remotion.bloqueio` vem
    do modulo; se ainda nao existir, nada e bloqueado."""
    bloq = getattr(remotion, "bloqueio", lambda: None)()
    if bloq:
        raise HTTPException(409, bloq)


@app.post("/api/projetos/{pid}/previas")
def previas_versoes(pid: str):
    """Renderiza um trecho curto de CADA uma das tres edicoes.

    Tres descricoes de texto nao fazem ninguem decidir; tres videos fazem.
    Sao ~6 s em 540x960 -- resolucao de comparacao, nao de entrega -- com a
    legenda queimada e o ritmo de cada versao. Cada um sai em segundos em vez
    dos minutos de um render inteiro.
    """
    _exigir_remotion()
    exigir_livre(pid)
    d = proj_dir(pid)
    p = com_padroes(ler(pid))
    src = d / "source" / p["video"]["arquivo"]
    tr = d / "captions" / "transcript.json"
    saidas = derivados(d) / "thumbnails"

    etapas = ["Garantindo a transcricao"] +              ["Montando: %s" % v["nome"] for v in versoes.montar(p)]

    def trabalho(t):
        q = com_padroes(ler(pid))

        t.etapa(0, "sem transcricao a legenda nao tem o que escrever")
        if not tr.exists():
            dados = motor.transcrever(src, tr)
            q["etapas"]["transcricao"] = True
            q["transcricao"] = {"palavras": len(dados["words"]),
                                "idioma": dados["idioma"],
                                "modelo": dados["modelo"]}
            gravar(pid, q)

        # comeca num ponto com fala, nao no silencio da abertura
        inicio = 0.0
        try:
            ws = json.loads(tr.read_text(encoding="utf-8")).get("words") or []
            if ws:
                inicio = max(0.0, float(ws[min(6, len(ws) - 1)]["start"]) - 0.3)
        except Exception:
            inicio = float(q["video"]["duracao"]) * 0.2
        dur = min(6.0, max(2.0, float(q["video"]["duracao"]) - inicio))

        feitos = []
        for i, v in enumerate(versoes.montar(q)):
            t.etapa(1 + i, v["nome"])
            qv = versoes.aplicar(json.loads(json.dumps(q)), v)
            lv, av = dimensoes(qv.get("formato"))
            # `-ss inicio -t dur` zera o relogio do clipe: para a legenda
            # isso e o mesmo que manter so o trecho [inicio, inicio+dur].
            ass = motor.ass_do_projeto(
                qv, tr, d / "captions" / ("_previa_%s.ass" % v["id"]), lv, av,
                blocos=[[inicio, inicio + dur]])

            marca_png = None
            m = qv.get("marca") or {}
            if m.get("ativa") and (m.get("arroba") or "").strip():
                marca_png = d / "captions" / ("_previa_marca_%s.png" % v["id"])
                motor.ferramenta("watermark", "--out", str(marca_png),
                                 "--arroba", m["arroba"],
                                 "--estilo", m.get("estilo") or "pilula",
                                 "--pos", m["pos"],
                                 "--tamanho", str(int(m["tamanho"])),
                                 "--opacidade", str(float(m["opacidade"])),
                                 "--largura", str(lv), "--altura", str(av),
                                 *(["--instagram"] if m.get("instagram") else []))
                if not marca_png.exists():
                    marca_png = None

            # fundo, cena e elemento ficam de fora: sao material, nao edicao,
            # e o recorte custaria minutos que a comparacao nao precisa.
            # `elementos` tem de ser zerado EXPLICITAMENTE: a previa nao gera
            # os PNGs, e grafo.montar agora recusa um elemento sem desenho em
            # vez de descarta-lo calado.
            qv["fundo"] = dict(composicao.FUNDO_PADRAO)
            qv["cenas"] = []
            qv["elementos"] = []
            entradas, vf, _ = grafo.montar(
                qv, ass, marca_png, None, 540, 960, None, None, {}, None,
                fontsdir=FONTES_DIR)

            dst = saidas / ("previa_%s.mp4" % v["id"])
            args = ["-y", "-ss", "%.2f" % inicio, "-t", "%.2f" % dur,
                    "-i", str(src)]
            for e in entradas:
                args += e
            af = motor.filtro_audio(qv, None)
            filtros = vf + (";" + af if q["video"].get("tem_audio") else "")
            args += ["-filter_complex", filtros, "-map", "[v]"]
            if q["video"].get("tem_audio"):
                args += ["-map", "[a]", "-c:a", "aac", "-b:a", "128k"]
            else:
                args += ["-an"]
            args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                     "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                     "-shortest", str(dst)]
            r = subprocess.run([caminhos.ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
                                *args], capture_output=True, text=True,
                               env=ENV, cwd=str(d / "captions"), timeout=1800,
        creationflags=caminhos.SEM_JANELA)
            if r.returncode != 0:
                raise RuntimeError("previa %s falhou: %s"
                                   % (v["nome"], (r.stderr or "")[-400:]))
            feitos.append({"id": v["id"], "arquivo": dst.name})

        q = com_padroes(ler(pid))
        q["previas"] = {"em": datetime.now().isoformat(timespec="seconds"),
                        "inicio": round(inicio, 2), "duracao": round(dur, 2),
                        "itens": feitos}
        gravar(pid, q)
        return {"previas": feitos}

    return tarefas.iniciar("previas", etapas, trabalho, pid)


@app.get("/api/elementos")
def listar_elementos():
    """Catalogo em categorias, so com o que existe em disco."""
    return {"categorias": elementos.catalogo(),
            "padrao": elementos.ELEMENTO_PADRAO}


@app.get("/api/elemento.png")
def elemento_png(icone: str, cor: str = "FFFFFF", tamanho: int = 180,
                 espessura: float = 2.2, sombra: float = 0.45):
    """Rasteriza um icone recolorido, com cache em disco.

    O preview pede o mesmo PNG que o render usa -- um so desenho, duas pontas,
    como ja e feito com legenda e marca.
    """
    # O nome do icone vira parte de um caminho de arquivo: so passa o que
    # existe no catalogo. Sem isto, "../../algo" sairia da pasta.
    if icone not in elementos.disponiveis():
        raise HTTPException(404, "icone desconhecido: %s" % icone)
    cor = cor.lstrip("#").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", cor):
        raise HTTPException(422, "cor invalida: use RRGGBB em hexadecimal")
    tamanho = max(16, min(1024, int(tamanho)))
    espessura = max(0.5, min(8.0, float(espessura)))
    sombra = max(0.0, min(1.0, float(sombra)))

    cache = locais.CACHE_ELEMENTOS   # na base da pessoa, nao na pasta do programa
    cache.mkdir(parents=True, exist_ok=True)
    chave = "%s_%s_%d_%.1f_%.2f.png" % (icone, cor, tamanho, espessura, sombra)
    f = cache / chave
    if not f.exists():
        r = motor.ferramenta("elemento", "--icone", icone, "--out", str(f),
                             "--tamanho", str(tamanho), "--cor", cor,
                             "--espessura", str(espessura),
                             "--sombra", str(sombra))
        if r.returncode != 0 or not f.exists():
            # O stack trace do Python NAO vai para a interface: ele apareceu
            # na tela do usuario como "RenderPMError: cannot import desired
            # renderPM backend rlPyCairo", que nao diz a ninguem o que fazer.
            # Aqui fica o diagnostico; o detalhe tecnico vai para o log.
            bruto = (r.stderr or "")
            print("elemento.png falhou (%s): %s" % (icone, bruto[-1500:]),
                  file=sys.stderr, flush=True)
            if "rlPyCairo" in bruto or "renderPM" in bruto:
                raise HTTPException(
                    503, "O componente que desenha os ícones não está "
                         "instalado. Feche o editor e rode INSTALAR.bat uma "
                         "vez para completar a instalação.")
            raise HTTPException(500, "Não consegui desenhar o ícone '%s'. "
                                     "O detalhe técnico está no log do "
                                     "servidor." % icone)
    return FileResponse(f, media_type="image/png")


# ===========================================================================
# Configuracao da IA.
#
# A chave do cliente NUNCA passa por aqui de volta: o GET devolve apenas se
# existe uma chave e o disfarce ("sk-ant-...4Xy2"). Chave inteira voltando
# para o navegador acaba em log, captura de tela ou historico do DevTools.
# ===========================================================================
# ===========================================================================
# Licenca.
#
# Conferida offline (ver licenca.py) e, depois, no site (licenca_online.py):
# offline primeiro, porque o editor tem de funcionar sem internet; o site so
# recusa chave revogada, inexistente ou acima do limite de maquinas. O ponto
# de controle e a EXPORTACAO, nao a abertura: assim a pessoa consegue abrir,
# importar e ver o editor funcionando antes de ativar -- e quem nao tem
# licenca nao produz arquivo. Bloquear a abertura so geraria "nao abre" como
# primeiro contato.
# ===========================================================================
def _estado_licenca() -> dict:
    """lic.estado() + o que a tela de ativacao precisa (preco, validacao)."""
    return {**lic.estado(), "validacao": lic_online.resumo_validacao(),
            "preco": lic_online.PRECO, "url_comprar": lic_online.url_comprar()}


_MSG_SEM_LICENCA = ("Para exportar é preciso ativar o VOX. Abra a engrenagem "
                    "e ative com o seu e-mail ou com a sua chave de licença.")


def _licenciado() -> bool:
    """Chave antiga VOX-... valida OU licenca por e-mail valida."""
    return lic.ativa() or ativacao.ativa()


def _estado_ativacao() -> dict:
    via = "chave" if lic.ativa() else ("email" if ativacao.ativa() else None)
    return {**ativacao.estado(), "licenciado": via is not None, "via": via}


def _falha_ativacao(e: "ativacao.Falha"):
    raise HTTPException(e.http, str(e))


@app.get("/api/ativacao")
def ver_ativacao():
    return _estado_ativacao()


@app.post("/api/ativacao/codigo")
def ativacao_codigo(corpo: dict):
    try:
        return ativacao.pedir_codigo((corpo or {}).get("email") or "")
    except ativacao.Falha as e:
        _falha_ativacao(e)


@app.post("/api/ativacao/confirmar")
def ativacao_confirmar(corpo: dict):
    corpo = corpo or {}
    try:
        r = ativacao.confirmar(corpo.get("email") or "", str(corpo.get("codigo") or ""))
    except ativacao.Falha as e:
        _falha_ativacao(e)
    return {**_estado_ativacao(), "mensagem": r.get("mensagem")}


@app.post("/api/ativacao/verificar")
def ativacao_verificar():
    try:
        r = ativacao.consultar()
    except ativacao.Falha as e:
        _falha_ativacao(e)
    return {**_estado_ativacao(), "mensagem": r.get("mensagem")}


@app.post("/api/ativacao/sair")
def ativacao_sair():
    return ativacao.sair()


@app.get("/api/ativacao/admin/usuarios")
def ativacao_admin_usuarios(busca: str = "", status: str = ""):
    try:
        d = ativacao.admin("admin_listar", busca=busca, status=status)
    except ativacao.Falha as e:
        _falha_ativacao(e)
    return {"usuarios": d.get("usuarios") or [], "aprovacao": d.get("aprovacao") or "manual"}


@app.post("/api/ativacao/admin/acao")
def ativacao_admin_acao(corpo: dict):
    corpo = corpo or {}
    try:
        d = ativacao.admin("admin_acao", operacao=corpo.get("acao"), email=corpo.get("email"))
    except ativacao.Falha as e:
        _falha_ativacao(e)
    return {"ok": True, "mensagem": d.get("mensagem")}


@app.post("/api/ativacao/admin/liberar")
def ativacao_admin_liberar(corpo: dict):
    try:
        d = ativacao.admin("admin_liberar", email=(corpo or {}).get("email"))
    except ativacao.Falha as e:
        _falha_ativacao(e)
    return {"ok": True, "mensagem": d.get("mensagem")}


@app.post("/api/ativacao/admin/aprovacao")
def ativacao_admin_aprovacao(corpo: dict):
    try:
        d = ativacao.admin("admin_aprovacao", modo=(corpo or {}).get("modo"))
    except ativacao.Falha as e:
        _falha_ativacao(e)
    return {"ok": True, "aprovacao": d.get("aprovacao")}


@app.get("/api/licenca")
def ver_licenca():
    return _estado_licenca()


@app.post("/api/licenca")
def ativar_licenca(corpo: dict):
    try:
        return {"ok": True, **lic_online.ativar((corpo or {}).get("chave") or "")}
    except lic.LicencaInvalida as e:
        raise HTTPException(400, "%s %s" % (e, e.acao))
    except lic_online.Recusada as e:
        raise HTTPException(403, {"mensagem": str(e), "motivo": e.motivo})
    except cofre.CofreIndisponivel as e:
        raise HTTPException(500, str(e))


@app.post("/api/licenca/gerar")
def gerar_licenca(corpo: dict):
    """Gera uma chave VOX-... para um cliente novo. So no computador de quem
    vende (lic.gerador_disponivel); no do cliente responde 403."""
    if not lic.gerador_disponivel():
        raise HTTPException(403, "Este computador não pode gerar chaves.")
    corpo = corpo or {}
    cliente = " ".join(str(corpo.get("cliente") or "").split())[:120]
    if not cliente:
        raise HTTPException(400, "Digite o e-mail ou o nome do cliente.")
    try:
        maquinas = max(1, min(10, int(corpo.get("maquinas") or 2)))
    except (TypeError, ValueError):
        maquinas = 2
    chave = lic.emitir(cliente, maquinas)
    LOG.info("chave gerada para %s (%d computadores)", cliente, maquinas)
    return {"chave": chave, "cliente": cliente, "maquinas": maquinas}


@app.post("/api/licenca/reenviar")
def reenviar_licenca(corpo: dict):
    """Pede ao site que mande a chave de novo para o e-mail da compra.

    A resposta e a mesma exista ou nao a compra: a tela nao pode virar um
    jeito de descobrir quem comprou o VOX."""
    r = lic_online.reenviar((corpo or {}).get("email") or "")
    if not r["ok"]:
        raise HTTPException(r["http"], r["mensagem"])
    return {"ok": True, "mensagem": r["mensagem"]}


@app.post("/api/licenca/comprar")
def comprar_licenca(corpo: dict | None = None):
    """Abre a pagina de compra no navegador do sistema.

    Pelo backend, e nao com <a target=_blank>: dentro da janela do app um
    link externo abriria dentro da propria janela (ou em lugar nenhum). A
    URL volta para a tela mostrar caso o navegador nao abra."""
    r = lic_online.comprar((corpo or {}).get("email"))
    if r.get("http") != 200:
        raise HTTPException(r["http"], r["mensagem"])
    return {"aberto": r["ok"], "url": r["url"], "preco": lic_online.PRECO}


@app.get("/api/config")
def config():
    e = cofre.estado()
    return {**e, "modelo": ia.MODELO_PADRAO, "provedor": ia.Anthropic.nome,
            "consumo": ia.consumo(), "licenca": _estado_licenca(),
            "gerador_chaves": lic.gerador_disponivel(),
            "remotion": remotion.estado(),
            "versao": versao.VERSAO}


# ------------------------------------------------------------ atualizacao ----
def _encerrar_para_instalar(atraso: float = 1.5) -> None:
    """Fecha o app INTEIRO (janela e servidor) para o instalador trocar os
    arquivos: ele nao consegue substituir o que o proprio app esta usando.

    `os._exit` derruba o processo onde a janela do pywebview vive junto com
    o uvicorn. O atraso e para a resposta HTTP chegar ao navegador antes.
    Funcao separada para o teste trocar por um registro -- senao o pytest
    morreria junto.
    """
    def _sair():
        logging.getLogger("vox").info(
            "encerrando para o instalador trocar os arquivos")
        os._exit(0)
    t = threading.Timer(atraso, _sair)
    t.daemon = True
    t.start()


@app.get("/api/atualizacao")
def ver_atualizacao():
    """O que esta publicado, comparado com a versao que esta rodando.

    Sem internet (ou sem nada publicado) NAO e erro: a tela diz isso e o
    editor segue funcionando offline.
    """
    info = atualizacao.ultima()
    if not info:
        return {"atual": versao.VERSAO, "disponivel": False, "offline": True}
    exe = info.get("instalador") or {}
    completa = bool(exe.get("url") and info.get("soma_url"))
    return {"atual": versao.VERSAO, "offline": False,
            "disponivel": bool(info["nova"] and completa),
            # publicada sem .exe ou sem .sha256: existe, mas nao se baixa
            "incompleta": bool(info["nova"] and not completa),
            "versao": info["versao"], "novidades": info["novidades"],
            "publicada_em": info["publicada_em"],
            "bytes": int(exe.get("bytes") or 0), "pagina": info["pagina"]}


@app.post("/api/atualizacao/instalar")
def instalar_atualizacao():
    """Baixa, confere a SHA-256 e abre o instalador; depois fecha o app.

    Cada passo aparece na tela pela tarefa. Qualquer falha vira mensagem em
    portugues -- e, se a soma nao bater, `atualizacao.baixar` ja apagou o
    arquivo antes de avisar: nada e instalado.
    """
    etapas = ["Conferindo a versão publicada", "Baixando o instalador",
              "Conferindo a assinatura", "Abrindo o instalador"]

    def trabalho(t):
        try:
            t.etapa(0, "consultando as versões publicadas")
            info = atualizacao.ultima()
            if not info:
                raise atualizacao.FalhaNaAtualizacao(
                    "Não consegui consultar as versões publicadas. Confira "
                    "a internet e tente de novo.")
            if not info["nova"]:
                raise atualizacao.FalhaNaAtualizacao(
                    "Você já está na versão mais recente (%s)." % versao.VERSAO)
            exe = info.get("instalador") or {}
            t.etapa(1, "baixando %s" % (exe.get("nome") or "o instalador"))
            # fora do C: e do TEMP do sistema, como todo o resto dos dados
            destino = locais.CACHE / "atualizacao" / (exe.get("nome") or "setup.exe")
            caminho = atualizacao.baixar(
                info, destino=destino,
                progresso=lambda f: t.progresso_na_etapa(
                    f, "baixando %d%%" % round(f * 100)))
            t.etapa(2, "soma SHA-256 conferida")      # baixar() so volta se bateu
            t.etapa(3, "abrindo o instalador; o VOX Videos vai fechar")
            atualizacao.instalar(caminho)
            _encerrar_para_instalar()
            return {"versao": info["versao"], "instalador": str(caminho)}
        except atualizacao.FalhaNaAtualizacao as e:
            t.falhar(str(e))
        except OSError as e:
            t.falhar("Falha ao baixar ou gravar o instalador: %s" % e)

    return tarefas.iniciar("atualizacao", etapas, trabalho)


@app.post("/api/config/chave")
def salvar_chave(corpo: dict):
    """Testa a chave contra a API de verdade e so entao guarda.

    Testar antes e o que evita o pior caso: a pessoa cola a chave errada,
    a tela diz "salvo", e o erro so aparece dez minutos depois, no meio de
    uma edicao. O teste gasta poucos tokens (max_tokens=1).
    """
    valor = ia.limpar_chave((corpo or {}).get("chave") or "")
    if not valor:
        raise HTTPException(400, "Cole a chave no campo antes de salvar.")
    try:
        ia.conferir_formato(valor)
        r = ia.testar(valor)
        cofre.guardar_chave(valor)
    except ia.ErroIA as e:
        raise HTTPException(400, "%s %s" % (e, e.acao))
    except cofre.CofreIndisponivel as e:
        raise HTTPException(500, str(e))
    except Exception as e:  # nunca "Internal Server Error" sem explicacao
        LOG.exception("salvar chave de API")
        raise HTTPException(500, "Nao consegui salvar a chave (%s). Feche e abra o VOX e tente de "
                                 "novo; se repetir, fale com o suporte." % type(e).__name__)
    return {"ok": True, "testado_com": r["modelo"],
            "segundos": r["segundos"], **cofre.estado()}


@app.delete("/api/config/chave")
def apagar_chave():
    cofre.remover_chave()
    return cofre.estado()


@app.post("/api/config/testar")
def testar_chave():
    """Testa a chave JA guardada -- o botao 'testar conexao' da tela."""
    try:
        return {"ok": True, **ia.testar()}
    except ia.ErroIA as e:
        raise HTTPException(400, "%s %s" % (e, e.acao))


# ------------------------------------------------- motion graphics (Remotion)
@app.get("/api/remotion/estado")
def remotion_estado():
    """Aceite, pecas, instalacao em curso, chave (disfarcada), contador e
    fila. Nunca renderiza nada: um render de teste contaria na licenca."""
    return remotion.estado()


@app.post("/api/remotion/ativar")
def remotion_ativar(corpo: dict):
    """Ativar = aceite registrado + download/instalacao como tarefa.

    O aceite vem do checkbox da tela ("li e aceito"); sem ele, 400. A tarefa
    da progresso por etapa e aceita cancelamento por /api/tarefas/{id}/cancelar
    como qualquer outra. Repetir depois de falha ou cancelamento reaproveita
    o que ja foi baixado.
    """
    try:
        return remotion.instalar(bool(corpo.get("aceito")))
    except remotion.ErroRemotion as e:
        raise HTTPException(409 if e.codigo == "em_curso" else 400, str(e))


@app.delete("/api/remotion")
def remotion_remover():
    """Desativar e remover: apaga tudo o que foi baixado e tira o aceite."""
    r = remotion.remover()
    if not r["ok"]:
        raise HTTPException(500, "nao consegui apagar a pasta do Remotion: %s" % r["erro"])
    return {**r, **remotion.estado()}


@app.get("/api/projetos/{pid}/motion")
def motion_estados(pid: str):
    """Estado de cada motion do projeto (fila/renderizando/ok/falhou) com o
    progresso do que esta renderizando. A tela consulta enquanto houver
    pendente; item em `fila` que a fila nao conhece ficou de uma sessao
    anterior e e marcado como falho, com o motivo."""
    p = com_padroes(ler(pid))
    fora = []
    mudou = False
    for m in p.get("motion") or []:
        sit = remotion.FILA.situacao(m.get("id"))
        if m.get("estado") in ("fila", "renderizando") and sit is None:
            m["estado"] = "falhou"
            m["erro"] = "o VOX foi fechado antes de o render terminar; peca o motion de novo"
            mudou = True
        # o project.json so muda no fim; "renderizando" (e o progresso) vem da fila
        estado_m = m.get("estado")
        if estado_m in ("fila", "renderizando") and sit and sit.get("estado") in ("fila", "renderizando"):
            estado_m = sit["estado"]
        fora.append({"id": m.get("id"), "tipo": m.get("tipo"), "t0": m.get("t0"), "t1": m.get("t1"),
                     "arquivo": m.get("arquivo"), "estado": estado_m, "erro": m.get("erro"),
                     "progresso": (sit or {}).get("progresso", 1.0 if m.get("estado") == "ok" else 0.0),
                     "posicao": (sit or {}).get("posicao", 0)})
    if mudou:
        gravar(pid, p)
    return {"motion": fora, "pendentes": sum(1 for m in fora if m["estado"] in ("fila", "renderizando")),
            "revisao": int(p.get("revisao") or 0)}


@app.post("/api/projetos/{pid}/motion/{mid}/render")
def motion_rerender(pid: str, mid: str, corpo: dict | None = None):
    """Renderiza de novo UM motion com a escala, rotacao e posicao atuais
    (as alcas da tela). Entra na fila em segundo plano; ate terminar, o
    preview mostra o WebM anterior com a diferenca aplicada em CSS e a
    exportacao espera a fila. O arquivo antigo so e trocado quando o novo
    fica pronto; se o render falhar, o antigo continua valendo."""
    import cofre
    corpo = corpo or {}
    with _TRAVA_MOTION:
        p = com_padroes(ler(pid))
        d = proj_dir(pid)
        m = next((x for x in p.get("motion") or [] if x.get("id") == mid), None)
        if not m:
            raise HTTPException(404, "motion %s nao existe neste projeto" % mid)
        if not remotion.disponivel():
            raise HTTPException(400, remotion.estado()["motivo"])
        props = dict(m.get("props") or {})
        for k in ("escala", "rot", "x", "y"):
            if corpo.get(k) is not None:
                m[k] = float(corpo[k])
            if m.get(k) is not None:
                props[k] = float(m[k])
        props["rot"] = max(-180.0, min(180.0, float(props.get("rot") or 0.0)))
        props["escala"] = max(0.2, min(3.0, float(props.get("escala") or 1.0)))
        if props == (m.get("props") or {}) and m.get("estado") == "ok" and (d / "midia" / (m.get("arquivo") or "")).exists():
            gravar(pid, p)
            return {"ok": True, "igual": True, "motion": m, "revisao": p["revisao"]}
        gravar(pid, p)
        _, ctx = _ctx_chat(pid)
        try:
            m2 = ferramentas.reenfileirar_motion(ctx, ctx["projeto"](), mid, props)
        except ferramentas.ErroFerramenta as e:
            raise HTTPException(400, str(e))
        return {"ok": True, "motion": m2, "revisao": ctx["projeto"]().get("revisao")}


@app.post("/api/projetos/{pid}/motion")
def motion_adicionar(pid: str, corpo: dict):
    """Mesma ferramenta do chat, pela API (tela e smoke test)."""
    d, ctx = _ctx_chat(pid)
    try:
        resumo, patch = ferramentas.executar("adicionar_motion", corpo or {}, ctx)
    except ferramentas.ErroFerramenta as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "resumo": resumo, "motion": patch.get("motion")}


def _motion_terminou(pid: str, mid: str, campos: dict) -> None:
    """Callback da fila: grava o resultado no project.json, relendo do disco
    para nao atropelar o que a pessoa editou enquanto o render rodava."""
    with _TRAVA_MOTION:
        try:
            p = com_padroes(ler(pid))
        except Exception:
            return
        for m in p.get("motion") or []:
            if m.get("id") == mid:
                antigo = m.get("arquivo")
                refazendo = bool(m.get("props_pendentes"))
                if campos.get("estado") == "ok":
                    m.update({k: v for k, v in campos.items() if k not in ("arquivo", "props")})
                    if campos.get("arquivo"):
                        m["arquivo"] = campos["arquivo"]
                    if campos.get("props"):
                        m["props"] = campos["props"]
                        # a posicao/escala/rotacao gravadas no WebM passam a ser as atuais
                        for k in ("x", "y", "escala", "rot"):
                            if k in m["props"]:
                                m[k] = m["props"][k]
                    if refazendo and antigo and antigo != m.get("arquivo"):
                        try:
                            (PROJETOS / pid / "midia" / antigo).unlink(missing_ok=True)
                        except OSError:
                            pass
                elif refazendo and antigo and (PROJETOS / pid / "midia" / antigo).exists():
                    # o re-render falhou: o anterior continua valendo
                    m["estado"] = "ok"
                    m["erro"] = (campos.get("erro") or "o re-render falhou") + " (mantido o render anterior)"
                else:
                    m.update({k: v for k, v in campos.items() if k not in ("arquivo", "props")})
                m.pop("props_pendentes", None)
                m.pop("arquivo_novo", None)
                break
        else:
            return
        gravar(pid, p)


_TRAVA_MOTION = threading.RLock()      # reentrante: a rota de re-render segura a trava e chama o contexto do chat, que a pega de novo
remotion.FILA.ao_terminar = _motion_terminou


@app.post("/api/config/remotion/chave")
def salvar_chave_remotion(corpo: dict):
    """Guarda a chave de licenca do Remotion (plano Automators).

    Nao ha como testar a chave sem gastar um render; o remotion.pro nao
    expoe validacao. Por isso guardamos e dizemos isso na tela: a prova e o
    render aparecer no painel do remotion.pro.
    """
    valor = (corpo.get("chave") or "").strip()
    if not valor:
        raise HTTPException(400, "Cole a chave de licenca do Remotion antes de salvar.")
    try:
        cofre.guardar_chave_remotion(valor)
    except cofre.CofreIndisponivel as e:
        raise HTTPException(500, str(e))
    return {"ok": True, **remotion.estado()}


@app.delete("/api/config/remotion/chave")
def apagar_chave_remotion():
    cofre.remover_chave_remotion()
    return remotion.estado()


# ===========================================================================
# Edicao automatica por IA.
#
# Duas chamadas de proposito: a primeira PROPOE, a segunda aplica. O plano
# mexe em corte, estilo e elementos de uma vez -- aplicar direto seria tirar
# da pessoa a decisao sobre o proprio video.
# ===========================================================================
@app.post("/api/projetos/{pid}/ia/editar")
def ia_editar(pid: str, corpo: dict | None = None):
    corpo = corpo or {}
    p = com_padroes(ler(pid))
    d = proj_dir(pid)

    tr = d / "captions" / "transcript.json"
    palavras = []
    if tr.exists():
        try:
            palavras = (json.loads(tr.read_text(encoding="utf-8"))
                        .get("words") or [])
        except (ValueError, OSError):
            palavras = []

    try:
        # cache por trecho: num video longo o plano sao 5 chamadas pagas;
        # se a conexao cair na terceira, a proxima tentativa paga so o que
        # falta. Fica no cache do projeto porque e derivado da transcricao.
        r = ia_edicao.planejar(p, palavras,
                               cache=derivados(d) / "analise" / "ia")
    except ia.ErroIA as e:
        raise HTTPException(400, "%s %s" % (e, e.acao))

    if not corpo.get("aplicar"):
        return {**r, "aplicado": False}

    patch = ia_edicao.plano_para_projeto(r["plano"], p)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k].update(v)
        else:
            p[k] = v
    return {**r, "aplicado": True,
            "projeto": conferir_etapas(gravar(pid, p))}


# ===========================================================================
# Chat de edicao.
#
# O laco de ferramentas vive em chat.py. Aqui montamos o `ctx`: as funcoes
# que o editor JA usa para ler e gravar. Nenhuma logica nova -- as
# ferramentas escrevem pelo mesmo caminho que os botoes.
# ===========================================================================
def _sincronizar_motion_do_disco(pid: str, p: dict) -> None:
    """Para cada motion de `p` que esta pendente (fila/renderizando) mas no
    disco ja terminou (ok/falhou) para a MESMA tarefa (mesmo arquivo_novo e
    props_pendentes), copia os campos da fila (MOTION_DO_SERVIDOR) do disco."""
    try:
        disco = {m.get("id"): m for m in (ler(pid).get("motion") or []) if isinstance(m, dict)}
    except Exception:
        return
    for m in p.get("motion") or []:
        if not isinstance(m, dict):
            continue
        velho = disco.get(m.get("id"))
        if not velho or m.get("estado") not in ("fila", "renderizando"):
            continue
        if velho.get("estado") not in ("ok", "falhou"):
            continue
        if m.get("arquivo_novo") != velho.get("arquivo_novo") and velho.get("estado") == "ok" and m.get("arquivo_novo"):
            # re-render novo pedido depois do que terminou: o pedido novo vale
            if velho.get("arquivo") != m.get("arquivo_novo"):
                continue
        for k in MOTION_DO_SERVIDOR:
            if k in velho:
                m[k] = velho[k]
            else:
                m.pop(k, None)
        for k in ("x", "y", "escala", "rot"):
            if isinstance(velho.get("props"), dict) and k in velho["props"] and m.get("estado") == "ok":
                m[k] = velho["props"][k]


def _ctx_chat(pid: str):
    d = proj_dir(pid)
    estado = {"projeto": com_padroes(ler(pid))}

    def projeto():
        # a fila grava o fim do render no disco; se algo aqui ainda esta
        # pendente, rele os campos da fila antes de entregar (o agente lia
        # `fila` para sempre e achava que o render tinha travado -- 12/10/2026)
        p = estado["projeto"]
        if any(isinstance(m, dict) and m.get("estado") in ("fila", "renderizando") for m in (p.get("motion") or [])):
            with _TRAVA_MOTION:
                _sincronizar_motion_do_disco(pid, p)
        return p

    def palavras():
        tr = d / "captions" / "transcript.json"
        if not tr.exists():
            return []
        try:
            return json.loads(tr.read_text(encoding="utf-8")).get("words") or []
        except (ValueError, OSError):
            return []

    def aplicar(patch):
        p = estado["projeto"]
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(p.get(k), dict):
                p[k].update(v)
            else:
                p[k] = v
        # A fila grava `ok` no disco por conta propria (ao_terminar, sob
        # _TRAVA_MOTION); um acerto de cache leva milissegundos e a copia em
        # memoria deste contexto ainda dizia `fila` -- a proxima insercao
        # reescrevia o disco com o estado velho e o motion nunca ficava pronto
        # (visto nas folhas de 11 e 12/10/2026). Os campos da fila vem SEMPRE
        # do disco quando la o render ja terminou, e a leitura+gravacao fica
        # sob a MESMA trava da fila, senao a fila escreve entre as duas.
        with _TRAVA_MOTION:
            if isinstance(p.get("motion"), list):
                _sincronizar_motion_do_disco(pid, p)
            estado["projeto"] = conferir_etapas(gravar(pid, p))
        return estado["projeto"]

    def gravar_palavra(i, texto):
        tr = d / "captions" / "transcript.json"
        dados = json.loads(tr.read_text(encoding="utf-8"))
        dados["words"][i]["text"] = texto
        tr.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    def marcar_palavra(i, ligado):
        """Destaque manual de UMA palavra, na propria transcricao.

        Fica na palavra, e nao no project.json, porque quem desenha a legenda
        e o `caption_styles` -- e ele le as palavras daqui. Guardar em outro
        lugar exigiria casar dois arquivos pelo indice, que muda quando a
        transcricao e refeita.
        """
        tr = d / "captions" / "transcript.json"
        dados = json.loads(tr.read_text(encoding="utf-8"))
        if ligado:
            dados["words"][i]["destaque"] = True
        else:
            dados["words"][i].pop("destaque", None)
        tr.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    def tarefa(nome, args):
        """Tarefas longas nao travam o chat: comecam e a barra mostra."""
        if nome == "exportar":
            r = exportar(pid, {k: v for k, v in (args or {}).items()
                               if v is not None})
            return "exportacao iniciada (tarefa %s)" % r.get("id")
        if nome == "gerar_tres_versoes":
            r = previas_versoes(pid)
            return "gerando as tres previas (tarefa %s)" % r.get("id")
        if nome == "escolher_versao":
            aplicar_versao(pid, args.get("id"))
            estado["projeto"] = com_padroes(ler(pid))
            return "versao %s aplicada" % args.get("id")
        if nome == "fazer_tudo":
            # "Edita no automatico" num video SEM transcricao: a IA nao pede
            # para a pessoa transcrever -- ela mesma dispara o Fazer tudo
            # (transcricao + cortes + legenda), como tarefa, para o chat nao
            # ficar travado minutos e a barra mostrar o andamento.
            r = edicao_automatica(pid)
            ctx["tarefa_iniciada"] = r.get("id")
            return ("edicao automatica completa iniciada (tarefa %s): "
                    "transcrevendo, cortando silencios e aplicando a legenda. "
                    "A barra na tela mostra o andamento; quando terminar, a "
                    "pessoa pode pedir ajustes." % r.get("id"))
        raise ferramentas.ErroFerramenta("tarefa desconhecida: %s" % nome)

    def rosto_():
        """Trilha de rosto para o layout inteligente (com cache)."""
        return trilha_rosto(pid)

    def preset_legenda():
        """Params do estilo de legenda atual, para estimar a caixa dela."""
        est = (estado["projeto"].get("legenda") or {}).get("estilo")
        if not est:
            return None
        f = PRESETS_LEG / (str(est) + ".json")
        if not f.exists():
            return None
        try:
            base = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        base = base.get("params") if isinstance(base.get("params"), dict) else base
        return {**base, **((estado["projeto"].get("legenda") or {}).get("ajustes") or {})}

    def recarregar():
        """Rele o project.json do disco. O agente usa ao cancelar: ele volta
        o arquivo guardado no comeco da rodada e precisa que o `ctx` enxergue
        o estado restaurado, nao o que ficou em memoria."""
        estado["projeto"] = com_padroes(ler(pid))
        return estado["projeto"]

    ctx = {"projeto": projeto, "palavras": palavras, "aplicar": aplicar,
           "gravar_palavra": gravar_palavra,
           "marcar_palavra": marcar_palavra, "tarefa": tarefa,
           "recarregar": recarregar,
           "rosto": rosto_, "preset_legenda": preset_legenda,
           # autoconferencia visual: o quadro composto num instante
           "quadro": lambda t: quadro_composto(pid, t),
           # a pasta do projeto: as ferramentas precisam dela para medir
           # o audio da fonte e para guardar a pilha de desfazer
           "pasta": d,
           # o id: os eventos do agente (miniaturas, quadros) montam URLs com ele
           "pid": pid}
    return d, ctx


# ===========================================================================
# Editar com IA (agente independente, 12/10/2026).
#
# O agente edita na pasta de trabalho do projeto (<projeto>/_agente/trabalho)
# com o kit `vox`, como um editor no terminal, e entrega versoes em
# versoes/vN/. O app NAO aplica nada no project.json: a tela toca a versao,
# mostra os cortes e camadas do edicao.json dela, e "Ajustar a mao" cria um
# projeto novo com o video da versao como base e a legenda como camada.
# Tudo roda no computador do cliente com a chave de API dele; nunca ha login.
# ===========================================================================
from agente import sessao as agente_sessao  # noqa: E402
from agente import custo as agente_custo  # noqa: E402
from agente import trabalho as agente_trabalho  # noqa: E402
from agente import versao_mao as agente_versao_mao  # noqa: E402


@app.get("/api/agente/estado")
def agente_estado():
    """Sem chave / sem motor: a tela mostra o motivo em vez de travar."""
    return agente_sessao.estado()


def _pid_agente(pid: str) -> str:
    """O projeto dono da conversa e das versoes do agente.

    "Ajustar a mao" cria um projeto NOVO (origem_agente = {projeto, versao}).
    A conversa e as versoes ficam no projeto de origem; sem isto, abrir o
    Editar com IA no projeto manual mostrava uma conversa vazia (12/10/2026).
    Todas as rotas do agente passam por aqui, entao conversa, versoes,
    rodadas e "Nova conversa" sao as mesmas nos dois projetos."""
    try:
        origem = (ler(pid).get("origem_agente") or {}).get("projeto")
    except Exception:  # projeto ilegivel: a rota segue com o pid pedido e responde o erro dela
        return pid
    if origem and origem != pid and (PROJETOS / origem / "project.json").exists():
        return origem
    return pid


@app.get("/api/projetos/{pid}/agente/estimativa")
def agente_estimativa(pid: str, pedido: str = ""):
    pid = _pid_agente(pid)
    d, ctx = _ctx_chat(pid)
    trab = agente_trabalho.pasta(d)
    tem_versao = bool(trab.exists() and agente_trabalho.versoes(trab))
    return agente_custo.estimar(ctx["palavras"](), pedido, tem_versao)


def _transcrever_para_agente(pid: str) -> None:
    """A rodada do agente precisa da transcricao: faz aqui, igual ao botao."""
    p = com_padroes(ler(pid))
    d = proj_dir(pid)
    src = d / "source" / p["video"]["arquivo"]
    destino = d / "captions" / "transcript.json"
    dados = motor.transcrever(src, destino, "pt", "small")
    q = com_padroes(ler(pid))
    q["etapas"]["transcricao"] = True
    q["transcricao"] = {"palavras": len(dados["words"]), "idioma": dados["idioma"], "modelo": dados["modelo"]}
    gravar(pid, q)


@app.post("/api/projetos/{pid}/agente")
async def agente_rodar(pid: str, corpo: dict):
    """Stream SSE de UMA rodada do agente."""
    pid = _pid_agente(pid)
    from fastapi.responses import StreamingResponse
    texto = (corpo.get("texto") or "").strip()
    if not texto:
        raise HTTPException(400, "sem texto")
    d = proj_dir(pid)
    if not (d / "project.json").exists():
        raise HTTPException(404, "projeto nao existe")
    teto = corpo.get("teto_usd")
    try:
        teto = float(teto) if teto is not None else None
    except (TypeError, ValueError):
        raise HTTPException(400, "teto_usd invalido")
    versao = corpo.get("versao")
    if versao is not None and not re.fullmatch(r"v\d{1,4}", str(versao)):
        raise HTTPException(400, "versao invalida")
    ctx = {"projeto": lambda: com_padroes(ler(pid)), "transcrever": lambda: _transcrever_para_agente(pid)}
    anexos = [str(a) for a in (corpo.get("anexos") or []) if isinstance(a, str) and a.strip()][:10]
    gerador = agente_sessao.correr(pid, d, ctx, texto, teto_usd=teto, modelo=corpo.get("modelo") or None,
                                   versao_atual=versao, anexos=anexos)
    return StreamingResponse(gerador, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/projetos/{pid}/agente/ao-vivo")
async def agente_ao_vivo(pid: str):
    """Reconecta a tela a uma rodada em andamento (gaveta reaberta, pagina
    recarregada): o que ja aconteceu e depois ao vivo ate o fim."""
    pid = _pid_agente(pid)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(agente_sessao.acompanhar(pid), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/ditado/preparar")
def ditado_preparar():
    """O microfone comecou a gravar: ja carrega o modelo de transcricao."""
    import ditado
    ditado.preparar()
    return {"ok": True}


@app.post("/api/ditado")
async def ditar(file: UploadFile = File(...)):
    """Pedido por audio (botao do microfone no Editar com IA): grava no
    navegador, transcreve aqui (local, sem internet) e devolve o texto para
    a caixa do pedido. A gravacao e apagada logo depois."""
    import tempfile
    import ditado
    pasta = Path(tempfile.mkdtemp(prefix="vox_ditado_"))
    dst = pasta / "fala.bin"
    total = 0
    with dst.open("wb") as f:
        while chunk := await file.read(1 << 20):
            total += len(chunk)
            if total > 40 * 1024 * 1024:
                raise HTTPException(413, "A gravação ficou grande demais. Mande o pedido em partes.")
            f.write(chunk)
    try:
        return await asyncio.to_thread(ditado.transcrever, dst)
    except ditado.ErroDitado as e:
        raise HTTPException(400, str(e))
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


@app.post("/api/projetos/{pid}/agente/mensagem")
def agente_mensagem(pid: str, corpo: dict):
    """Recado com a rodada rodando: entra no proximo passo do editor, sem
    parar o que ele esta fazendo. 409 = nao ha rodada (a tela manda como
    pedido normal)."""
    pid = _pid_agente(pid)
    texto = str((corpo or {}).get("texto") or "").strip()[:4000]
    if not texto:
        raise HTTPException(400, "sem texto")
    if not agente_sessao.mandar(pid, texto):
        raise HTTPException(409, "não há edição rodando agora")
    return {"ok": True, "mensagem": "Recado anotado: o editor lê assim que terminar o passo atual."}


@app.post("/api/projetos/{pid}/agente/cancelar")
async def agente_cancelar(pid: str):
    pid = _pid_agente(pid)
    return {"ok": await agente_sessao.cancelar(pid)}


@app.post("/api/projetos/{pid}/agente/responder")
def agente_responder(pid: str, corpo: dict):
    """A pessoa respondeu a pergunta do agente (AskUserQuestion)."""
    pid = _pid_agente(pid)
    r = corpo.get("respostas")
    if not isinstance(r, dict):
        raise HTTPException(400, "respostas tem de ser um objeto {pergunta: resposta}")
    if not agente_sessao.responder(pid, r):
        raise HTTPException(409, "nao ha pergunta aberta nesta rodada")
    return {"ok": True}


@app.get("/api/projetos/{pid}/agente")
def agente_historico(pid: str):
    pid = _pid_agente(pid)
    d = proj_dir(pid)
    trab = agente_trabalho.pasta(d)
    return {"mensagens": agente_sessao.historico(d), "ativa": agente_sessao.ativa(pid),
            "versoes": agente_trabalho.versoes(trab) if trab.exists() else [],
            # o projeto dono da conversa (o de origem, quando este veio do "Ajustar a mao")
            "projeto_agente": pid, "nome_projeto_agente": (ler(pid).get("nome") or "")}


@app.delete("/api/projetos/{pid}/agente")
def agente_limpar(pid: str):
    pid = _pid_agente(pid)
    agente_sessao.limpar(proj_dir(pid))
    return {"ok": True}


@app.get("/api/projetos/{pid}/agente/versoes")
def agente_versoes(pid: str):
    pid = _pid_agente(pid)
    trab = agente_trabalho.pasta(proj_dir(pid))
    return {"versoes": agente_trabalho.versoes(trab) if trab.exists() else []}


def _versao_dir(pid: str, v: str) -> Path:
    if not re.fullmatch(r"v\d{1,4}", v or ""):
        raise HTTPException(400, "versao invalida")
    p = agente_trabalho.pasta(proj_dir(pid)) / "versoes" / v
    if not (p / "final.mp4").exists() or not (p / "edicao.json").exists():
        raise HTTPException(404, "versao %s nao existe" % v)
    return p


@app.get("/api/projetos/{pid}/agente/versao/{v}")
def agente_versao(pid: str, v: str):
    """O edicao.json resolvido da versao: cortes (tempo da fonte) e camadas
    com o tempo na saida -- a timeline desenha a partir disto."""
    pid = _pid_agente(pid)
    p = _versao_dir(pid, v)
    return json.loads((p / "edicao.json").read_text(encoding="utf-8"))


# ------------------------------------------------------- meus estilos -----
import meus_estilos  # noqa: E402


@app.post("/api/projetos/{pid}/agente/salvar-estilo")
def agente_salvar_estilo(pid: str, corpo: dict):
    """Guarda o visual de uma versao (da IA ou a mao) como "meu estilo"."""
    v = str((corpo or {}).get("versao") or "")
    nome = str((corpo or {}).get("nome") or "").strip()
    if not re.fullmatch(r"v\d{1,4}", v):
        raise HTTPException(400, "versao invalida")
    if not nome:
        raise HTTPException(400, "de um nome ao estilo")
    trab = agente_trabalho.pasta(proj_dir(_pid_agente(pid)))
    p = trab / "versoes" / v
    if not (p / "edicao.json").exists():
        raise HTTPException(404, "versao %s nao existe" % v)
    ed = json.loads((p / "edicao.json").read_text(encoding="utf-8"))
    capa = p / "capa.jpg"
    return meus_estilos.salvar(nome, ed, capa if capa.exists() else None, trabalho=trab)


@app.get("/api/estilos-meus")
def estilos_meus():
    return {"estilos": meus_estilos.listar()}


@app.get("/api/estilos-meus/{eid}/miniatura")
def estilo_meu_miniatura(eid: str):
    try:
        f = meus_estilos.miniatura(eid)
    except KeyError:
        f = None
    if not f:
        raise HTTPException(404, "estilo sem miniatura")
    return FileResponse(f, media_type="image/jpeg")


@app.delete("/api/estilos-meus/{eid}")
def estilo_meu_apagar(eid: str):
    try:
        meus_estilos.apagar(eid)
    except KeyError:
        raise HTTPException(404, "estilo nao encontrado")
    return {"ok": True}


# so estes tipos, so estas subpastas: o resto da pasta de trabalho (scripts,
# entrada) nao sai pela rede
_AGENTE_SUBPASTAS = ("versoes", "previas", "assets", "agente")
_AGENTE_TIPOS = {".mp4": "video/mp4", ".webm": "video/webm", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png", ".webp": "image/webp", ".srt": "text/plain; charset=utf-8",
                 ".ass": "text/plain; charset=utf-8", ".json": "application/json"}


@app.get("/api/projetos/{pid}/agente/arquivo/{caminho:path}")
def agente_arquivo(pid: str, caminho: str):
    """Arquivos que o agente produziu (versoes, previas, quadros, assets),
    para o preview e o chat. Video com Range (o player pula no tempo)."""
    pid = _pid_agente(pid)
    trab = agente_trabalho.pasta(proj_dir(pid)).resolve()
    partes = Path(caminho).parts
    if not partes or partes[0] not in _AGENTE_SUBPASTAS or ".." in partes:
        raise HTTPException(400, "caminho invalido")
    f = (trab / caminho).resolve()
    try:
        f.relative_to(trab)
    except ValueError:
        raise HTTPException(400, "caminho invalido")
    tipo = _AGENTE_TIPOS.get(f.suffix.lower())
    if tipo is None:
        raise HTTPException(400, "tipo de arquivo nao servido")
    if not f.is_file():
        raise HTTPException(404, "nao encontrado")
    return FileResponse(str(f), media_type=tipo, headers={"Cache-Control": "no-cache"})


@app.get("/api/projetos/{pid}/agente/miniatura/{nome}")
def agente_miniatura(pid: str, nome: str):
    """Miniatura de um resultado de pesquisa (cards do chat)."""
    pid = _pid_agente(pid)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", nome) or ".." in nome:
        raise HTTPException(400, "nome invalido")
    for base in (agente_trabalho.pasta(proj_dir(pid)) / "agente" / "miniaturas",
                 proj_dir(pid) / "agente" / "miniaturas"):
        if (base / nome).exists():
            return FileResponse(str(base / nome))
    raise HTTPException(404, "nao encontrado")


@app.post("/api/projetos/{pid}/agente/ajustar-a-mao")
def agente_ajustar_a_mao(pid: str, corpo: dict):
    """Projeto NOVO a partir de uma versao do agente: o video sem legenda
    vira a base, a legenda volta a ser camada (estilo e ajustes da versao,
    palavras no tempo da saida). Cortes, zoom, fundo e cards ja estao no
    video; tudo o que o editor manual tem (modelos, paineis, layout) vale
    daqui em diante. O projeto do agente fica intacto."""
    pid = _pid_agente(pid)
    v = str(corpo.get("versao") or "")
    vdir = _versao_dir(pid, v)
    orig = com_padroes(ler(pid))
    ed = json.loads((vdir / "edicao.json").read_text(encoding="utf-8"))
    novo = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    d = PROJETOS / novo
    try:
        for sub in ("source", "captions", "renders", "midia"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        for sub in ("proxy", "thumbnails"):
            (locais.cache_do_projeto(novo) / sub).mkdir(parents=True, exist_ok=True)
        nome_arq = "%s-%s.mp4" % (re.sub(r"[^\w.-]+", "-", Path(orig["video"]["arquivo"]).stem)[:60] or "video", v)
        dst = d / "source" / nome_arq
        try:
            os.link(vdir / "sem_legenda.mp4", dst)
        except OSError:
            shutil.copy2(vdir / "sem_legenda.mp4", dst)
        if (vdir / "palavras.json").exists():
            pal = json.loads((vdir / "palavras.json").read_text(encoding="utf-8"))
            pal.setdefault("idioma", "pt")
            pal.setdefault("modelo", "agente %s" % v)
            (d / "captions" / "transcript.json").write_text(json.dumps(pal, ensure_ascii=False), encoding="utf-8")
        info = dados_video(dst)
        base = json.loads(json.dumps(PROJETO_BASE))
        leg = ed.get("legenda") or {}
        base["legenda"] = {"estilo": leg.get("estilo"), "ajustes": leg.get("ajustes") or {},
                           "ativa": bool(leg.get("estilo"))}
        # ja esta tudo no video: nada de cortar, normalizar ou dar zoom de novo
        base["auto"].update({"remover_silencios": False, "normalizar": False, "zoom_dinamico": False,
                             "zoom_alternado": False, "cortar_pontas": False})
        base["formato"] = ed.get("formato") or orig.get("formato") or "9:16"
        base["etapas"]["transcricao"] = (d / "captions" / "transcript.json").exists()
        p = {"id": novo, "nome": "%s · %s (à mão)" % (orig.get("nome") or "projeto", v),
             "criado_em": datetime.now().isoformat(timespec="seconds"),
             "video": {"arquivo": nome_arq, **info},
             **base,
             "tema": orig.get("tema") or {},
             "origem_agente": {"projeto": pid, "versao": v}}
        (d / "project.json").write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise
    return conferir_etapas(com_padroes(p))


@app.post("/api/projetos/{pid}/agente/modo-mao")
def agente_modo_mao(pid: str, corpo: dict):
    """"Ajustar a mao" no MESMO projeto (CONTRATO-VERSAO-MAO.md): o editor
    passa a mostrar a versao como camadas (cortes, cards, imagens, @,
    legenda, audio). O estado anterior do editor fica guardado em
    agente/editor_antes_modo_mao.json; nenhum projeto novo e criado."""
    if (ler(pid).get("origem_agente") or {}).get("projeto"):
        raise HTTPException(400, "este e um projeto \"(à mão)\" antigo: abra o projeto de origem "
                                 "para ajustar uma versao a mao")
    try:
        p = agente_versao_mao.entrar_modo_mao(proj_dir(pid), str(corpo.get("versao") or ""),
                                              gravar=lambda q: gravar(pid, com_padroes(q)))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    return conferir_etapas(com_padroes(p))


@app.post("/api/projetos/{pid}/agente/salvar-mao")
def agente_salvar_mao(pid: str):
    """O editor de agora vira a versao vN a mao (edicao.json, sem render ate
    exportar). Devolve {versao, rotulo, versoes}."""
    try:
        return agente_versao_mao.salvar_mao(proj_dir(pid), com_padroes(ler(pid)),
                                            gravar=lambda q: gravar(pid, q))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))


@app.post("/api/projetos/{pid}/agente/sair-modo-mao")
def agente_sair_modo_mao(pid: str):
    """Sai do modo a mao: o que mudou desde a versao base vira versao a mao
    (salvar_mao) e o editor de antes (agente/editor_antes_modo_mao.json) volta.
    Nada e apagado. Devolve {projeto, versoes, salvou}."""
    pid = _pid_agente(pid)
    try:
        r = agente_versao_mao.sair_modo_mao(proj_dir(pid), com_padroes(ler(pid)),
                                            gravar=lambda q: gravar(pid, com_padroes(q)))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    r["projeto"] = conferir_etapas(com_padroes(ler(pid)))
    return r


def _kit_montar():
    """O `montar` do kit do agente (_agente/kit/montar.py), o mesmo do chat."""
    kit = str(agente_sessao.KIT)
    if kit not in sys.path:
        sys.path.insert(0, kit)
    import montar
    return montar


@app.post("/api/projetos/{pid}/agente/exportar-versao")
def agente_exportar_versao(pid: str, corpo: dict):
    """Exporta a VERSAO escolhida na tela (antes o botao exportava o
    project.json -- o video limpo -- mesmo com a v3 da IA selecionada).

    - versao com final.mp4 compativel (H.264 yuv420p + AAC 48 kHz): copia
      para renders/final.mp4;
    - versao da IA sem final compativel: renderiza de novo da FONTE pelo
      `montar` do kit (uma codificacao, sem reaproveitar intermediario);
    - versao a mao sem render: a exportacao do projeto no modo a mao (o
      project.json com os campos da versao, da fonte, numa passada).
    Devolve a tarefa no MESMO formato da exportacao normal (+ "versao")."""
    if not _licenciado():
        raise HTTPException(402, _MSG_SEM_LICENCA)
    pid = _pid_agente(pid)
    versao = str((corpo or {}).get("versao") or "")
    if not re.fullmatch(r"v\d{1,4}", versao):
        raise HTTPException(400, "versão inválida")
    exigir_livre(pid)
    d = proj_dir(pid)
    trab = agente_trabalho.pasta(d)
    vdir = trab / "versoes" / versao
    if not (vdir / "edicao.json").is_file():
        raise HTTPException(404, "a versão %s não existe" % versao)
    ed = json.loads((vdir / "edicao.json").read_text(encoding="utf-8"))
    final_v = vdir / "final.mp4"
    # versao de conferencia feita da copia leve (720p SDR): a exportacao
    # renderiza de novo do ORIGINAL, nunca copia a versao leve
    da_leve = "video_leve" in str(ed.get("fonte") or "")
    pronto = final_v.is_file() and not da_leve and not motor.problemas_mp4(final_v)
    mao = ed.get("origem") == "mao"

    if mao and not pronto:
        p = ler(pid)
        if (p.get("modo_mao") or {}).get("base") != versao:
            # o editor passa a mostrar a versao (o de antes fica guardado)
            agente_versao_mao.entrar_modo_mao(d, versao,
                                              gravar=lambda q: gravar(pid, com_padroes(q)))
        return exportar(pid, {**{k: v for k, v in (corpo or {}).items()
                                 if k in ("qualidade", "fps", "hardware")}, "_versao": versao})

    # FPS/qualidade do modal (antes ignorados). A versao sai do kit com CRF 17
    # no FPS da fonte: "alta" (ou nada) e FPS original aceitam a copia rapida;
    # outra escolha renderiza de novo da FONTE (nunca recodifica o final.mp4,
    # que seria uma segunda geracao).
    try:
        fps = float((corpo or {}).get("fps") or 0) or None
    except (TypeError, ValueError):
        raise HTTPException(400, "FPS inválido")
    qualidade = (corpo or {}).get("qualidade") or None
    if qualidade is not None and qualidade not in motor.CRF_QUALIDADE:
        raise HTTPException(400, "qualidade inválida")
    hardware = (corpo or {}).get("hardware") or "auto"
    if fps is not None and pronto:
        fps_versao = float(dados_video(final_v).get("fps") or 0)
        if fps_versao and abs(fps - fps_versao) < 0.5:
            fps = None                      # o mesmo FPS da versao = original
    copiar = pronto and fps is None and qualidade in (None, "alta")

    saida = d / "renders" / "final.mp4"
    saida.parent.mkdir(parents=True, exist_ok=True)

    def trabalho(t):
        t.etapa(0, "abrindo a %s" % versao)
        t.etapa(1, "conferindo o arquivo da versão")
        origem = final_v
        if not copiar:
            t.etapa(5, "renderizando a %s da fonte" % versao)
            montar = _kit_montar()
            destino = trab / "_exportar" / versao
            destino.mkdir(parents=True, exist_ok=True)
            extra = {}
            if fps is not None or qualidade not in (None, "alta"):
                caps = motor.capacidades()
                enc = caps["escolhido"] if hardware == "auto" else hardware
                extra["codificacao"] = {"fps": fps,
                                        "video": motor.params_encoder(qualidade or "alta", enc)}

            # a barra da etapa: se a copia mestre foi feita agora, ela ocupa a 1a metade e o render a 2a
            faixa = [0.0, 1.0]

            def avisar(tipo, texto="", **k):
                # o progresso real do ffmpeg na barra (antes ela ficava parada em 71%)
                if tipo == "progresso":
                    t.progresso_na_etapa(faixa[0] + faixa[1] * float(k.get("pct") or 0) / 100.0, texto)
                elif tipo == "passo":
                    t.publicar(mensagem=texto)      # so o texto: a fracao nunca volta atras
            # fonte pesada (4K HDR): a cópia mestre 1080p, feita uma vez, em vez de
            # decodificar o original a cada exportação (25 min -> minutos)
            if not ed.get("fundo") and float(fps or 0) <= 30.5:
                try:
                    pj = json.loads((trab / "entrada" / "projeto.json").read_text(encoding="utf-8"))
                    larg, alt = dimensoes(ed.get("formato") or pj.get("formato"))
                    if mestre.garantir(trab, pj, larg, alt, cancelado=cancelador(t),
                                       progresso=lambda f, m: t.progresso_na_etapa(f * 0.5, m)):
                        faixa[:] = [0.5, 0.5]
                except motor.Cancelado:
                    raise
                except Exception as e:  # noqa: BLE001 -- sem mestre exporta do original, so mais lento
                    logging.getLogger("vox").warning("copia mestre nao saiu (%s): exportando do original", e)
            try:
                montar.montar(trab, vdir / "edicao.json", destino=destino, avisar=avisar, **extra)
            except montar.ErroMontar as e:
                raise RuntimeError(str(e))
            origem = destino / "final.mp4"
        t.etapa(6, "conferindo o arquivo gerado")
        motor.exigir_mp4_compativel(origem)
        tmp = saida.with_name("final.tmp.mp4")
        shutil.copy2(origem, tmp)
        os.replace(tmp, saida)
        # o render guardado do "Exportar" normal descreve OUTRO video: nao pode ser devolvido como "pronto"
        saida.with_suffix(".exportacao.json").unlink(missing_ok=True)
        info = dados_video(saida)
        if not info["largura"] or info["duracao"] < 0.3:
            raise RuntimeError("o arquivo final saiu inválido")
        q = com_padroes(ler(pid))
        copia = pasta_cliente.copiar(saida, q.get("nome") or pid, versao)
        q["ultimo_render"] = {"arquivo": "final.mp4", **info, "versao": versao,
                              "em": datetime.now().isoformat(timespec="seconds"),
                              **({"pasta_cliente": str(copia.parent)} if copia else {})}
        gravar(pid, q)
        return {"arquivo": "final.mp4", **info, "versao": versao, "exportado": True,
                "fps_pedido": fps, "qualidade": qualidade or "alta", "copiou": copiar,
                "pasta": str(saida.parent), "avisos": [],
                **({"copia_cliente": str(copia)} if copia else {})}

    return tarefas.iniciar("exportar", ETAPAS_EXPORTAR, trabalho, pid)


@app.get("/api/elementos-3d")
def elementos_3d():
    from agente import tres_d
    return {"elementos": tres_d.catalogo()}


@app.get("/api/elementos-3d/{nome}")
def elemento_3d_arquivo(nome: str):
    """Os .webm (com alfa) e o .json de um elemento 3D, para o preview tocar
    a animacao de verdade em vez do poster parado."""
    from agente import tres_d
    if "/" in nome or "\\" in nome or ".." in nome or not nome.endswith((".webm", ".json")):
        raise HTTPException(404, nome)
    f = tres_d.PASTA / nome
    if not f.exists():
        raise HTTPException(404, nome)
    return FileResponse(f)


@app.post("/api/projetos/{pid}/prompt")
def aplicar_prompt(pid: str, corpo: dict):
    """Le um pedido em portugues e devolve as mudancas que entendeu.

    Nao grava direto: devolve o patch e a lista do que entendeu, para a
    interface mostrar antes. `aplicar: true` confirma.
    """
    p = com_padroes(ler(pid))
    texto = (corpo.get("texto") or "").strip()
    if not texto:
        raise HTTPException(400, "sem texto")

    # Com chave configurada, quem le o pedido e o modelo. Sem chave, o
    # interpretador por regras -- o editor nunca fica sem a caixa de pedido,
    # so fica menos esperto. A interface recebe `motor` para poder dizer
    # QUAL dos dois respondeu: as regras acertam menos, e a pessoa tem de
    # saber que esta vendo o resultado delas, nao de uma IA que falhou.
    por = "regras"
    uso = None
    if ia.disponivel():
        try:
            r = ia_edicao.interpretar_pedido(texto, p)
            patch = ia_edicao.plano_para_projeto(r["plano"], p)
            diz, uso, por = r["entendido"], r["uso"], "ia"
        except ia.ErroIA as e:
            raise HTTPException(400, "%s %s" % (e, e.acao))
    else:
        patch, diz = interpretador.interpretar(texto, p)

    if not diz:
        return {"entendido": [], "patch": {}, "aplicado": False,
                "motor": por, "uso": uso}
    if corpo.get("aplicar"):
        def funde(dst, src):
            for k, v in src.items():
                if isinstance(v, dict) and isinstance(dst.get(k), dict) and v:
                    funde(dst[k], v)
                else:
                    dst[k] = v
        funde(p, patch)
        return {"entendido": diz, "patch": patch, "aplicado": True,
                "motor": por, "uso": uso,
                "projeto": conferir_etapas(gravar(pid, p))}
    return {"entendido": diz, "patch": patch, "aplicado": False,
            "motor": por, "uso": uso}


@app.post("/api/projetos/{pid}/abrir-pasta")
def abrir_pasta(pid: str):
    d = proj_dir(pid) / "renders"
    d.mkdir(exist_ok=True)
    # a pasta do cliente (Area de Trabalho\VOX Exportados) vale sobre a do projeto
    cliente = (com_padroes(ler(pid)).get("ultimo_render") or {}).get("pasta_cliente")
    if cliente and Path(cliente).is_dir():
        d = Path(cliente)
    subprocess.Popen(["explorer", str(d)],
        creationflags=caminhos.SEM_JANELA)
    return {"ok": True, "pasta": str(d)}


def _janela_salvar(nome: str) -> str | None:
    """A janela "Salvar como" do Windows. Na janela do VOX (pywebview) o
    "baixar" do navegador nao existe -- o botao Salvar como... nao fazia nada
    (13/10/2026). Fora dela (navegador), a do tkinter. None = cancelou."""
    filtro = ("Vídeo MP4 (*.mp4)",)
    try:
        import webview
        if webview.windows:
            tipo = getattr(getattr(webview, "FileDialog", None), "SAVE", None) or webview.SAVE_DIALOG
            r = webview.windows[0].create_file_dialog(tipo, save_filename=nome, file_types=filtro)
            if not r:
                return None
            return r if isinstance(r, str) else r[0]
    except Exception:  # noqa: BLE001 -- sem a janela do VOX: tkinter abaixo
        pass
    import tkinter as tk
    from tkinter import filedialog
    raiz = tk.Tk()
    raiz.withdraw()
    raiz.attributes("-topmost", True)
    try:
        r = filedialog.asksaveasfilename(parent=raiz, initialfile=nome, defaultextension=".mp4",
                                         filetypes=[("Vídeo MP4", "*.mp4")], title="Salvar vídeo")
    finally:
        raiz.destroy()
    return r or None


@app.post("/api/projetos/{pid}/salvar-como")
def salvar_como(pid: str, corpo: dict | None = None):
    """Copia o video exportado (ou o final.mp4 de uma versao do agente) para
    onde a pessoa escolher na janela "Salvar como"."""
    corpo = corpo or {}
    versao = str(corpo.get("versao") or "").strip()
    if versao:
        if not re.fullmatch(r"v\d{1,4}", versao):
            raise HTTPException(400, "versão inválida")
        origem = agente_trabalho.pasta(proj_dir(_pid_agente(pid))) / "versoes" / versao / "final.mp4"
        # O final.mp4 da versao e a conferencia (feita da copia leve de 720p). Se
        # esta versao foi exportada, o video bom e o render do projeto: era ele
        # que o cliente devia receber e nao recebia (28/10/2026, "imagens ruins").
        # (a exportacao da versao grava no projeto de ORIGEM do agente, nao no filho do "Ajustar a mao")
        pid_o = _pid_agente(pid)
        exportado = proj_dir(pid_o) / "renders" / "final.mp4"
        if (com_padroes(ler(pid_o)).get("ultimo_render") or {}).get("versao") == versao and exportado.is_file():
            origem = exportado
    elif corpo.get("parte") is not None:
        try:
            n = partes.validar(com_padroes(ler(pid)), corpo["parte"])
        except ValueError as e:
            raise HTTPException(400, str(e))
        origem = proj_dir(pid) / "renders" / partes.nome_arquivo(com_padroes(ler(pid)), n)
    else:
        origem = proj_dir(pid) / "renders" / "final.mp4"
    if not origem.is_file():
        raise HTTPException(404, "o vídeo exportado não foi encontrado")
    nome = re.sub(r'[\\/:*?"<>|]+', "", str(corpo.get("nome") or "video.mp4")).strip() or "video.mp4"
    if not nome.lower().endswith(".mp4"):
        nome += ".mp4"
    destino = _janela_salvar(nome)
    if not destino:
        return {"ok": False, "cancelado": True}
    destino = Path(destino)
    if destino.suffix.lower() != ".mp4":
        destino = destino.with_suffix(".mp4")
    if destino.resolve() != origem.resolve():
        shutil.copy2(origem, destino)
    return {"ok": True, "caminho": str(destino)}


# ---------------------------------------------------------------- tarefas ----
@app.get("/api/projetos/{pid}/tarefas")
def tarefas_do_projeto(pid: str):
    """As tarefas deste projeto (rodando ou recem-terminadas): a tela e o
    teste de uso real esperam por elas sem adivinhar ids."""
    proj_dir(pid)
    return {"tarefas": list(tarefas.do_projeto(pid))}


@app.get("/api/tarefas/{tid}")
def ver_tarefa(tid: str):
    t = tarefas.ver(tid)
    if not t:
        raise HTTPException(404, "tarefa nao encontrada")
    # LER antes de esquecer. Na primeira versao a ordem era o contrario: a
    # linha de baixo apagava o pedido e a de cima devolvia False -- entao a
    # tela nunca chegava a saber que a tarefa tinha sido CANCELADA, e
    # mostrava "erro" puro, que e outra coisa.
    pediram = tarefas.cancelado(tid)
    rodando = t["estado"] == "rodando"
    t["cancelando"] = pediram and rodando      # pedido aceito, parando
    t["cancelado"] = pediram and not rodando   # parou por causa do pedido
    if not rodando:
        # O pedido morre com a tarefa. Deixa-lo para tras faria o conjunto
        # crescer por toda a sessao sem dono.
        tarefas.esquecer_cancelamento(tid)
    return t


# ---------------------------------------------------------------- presets ----
@app.get("/api/presets")
def listar_presets():
    out = []
    for f in sorted(PRESETS_APP.glob("*.json")):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


@app.get("/api/modelos")
def modelos_listar():
    """Modelos de edicao: os do VOX (presets/modelos) e os da pessoa."""
    import modelos
    return {"modelos": modelos.listar()}


@app.post("/api/projetos/{pid}/modelos/aplicar")
def modelos_aplicar(pid: str, corpo: dict):
    """Aplica um modelo pelo nome/id -- a mesma ferramenta do chat. Devolve o
    projeto gravado (a tela adota inteiro, sem PATCH de volta)."""
    _exigir_remotion()
    d, ctx = _ctx_chat(pid)
    try:
        resumo, patch = ferramentas.executar("aplicar_modelo", {"nome": str((corpo or {}).get("nome") or "")}, ctx)
    except ferramentas.ErroFerramenta as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "resumo": resumo, "patch": patch, "projeto": conferir_etapas(ctx["projeto"]())}


@app.post("/api/modelos")
def modelos_salvar(corpo: dict):
    """Salva a edicao atual de um projeto como modelo da pessoa."""
    import modelos
    pid = str((corpo or {}).get("pid") or "")
    nome = str((corpo or {}).get("nome") or "").strip()
    if not pid or not nome:
        raise HTTPException(400, "informe pid e nome")
    p = com_padroes(ler(pid))
    try:
        d = modelos.salvar(p, nome, str((corpo or {}).get("descricao") or ""))
    except modelos.ErroModelo as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "id": d["id"], "nome": d["nome"]}


@app.delete("/api/modelos/{mid}")
def modelos_apagar(mid: str):
    import modelos
    try:
        md = modelos.achar(mid)
    except modelos.ErroModelo as e:
        raise HTTPException(404, str(e))
    if md.get("origem") != "meu":
        raise HTTPException(400, "modelo do VOX nao pode ser apagado")
    modelos.remover(md["id"])
    return {"ok": True}


@app.post("/api/presets")
def salvar_preset(corpo: dict):
    nome = (corpo.get("nome") or "").strip()
    if not nome:
        raise HTTPException(400, "preset sem nome")
    slug = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-") or "preset"
    d = {"id": slug, "nome": nome,
         "criado_em": datetime.now().isoformat(timespec="seconds"),
         "config": {k: corpo.get(k) for k in
                    ("formato", "legenda", "marca", "auto", "render")}}
    (PRESETS_APP / ("%s.json" % slug)).write_text(
        json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    return d


@app.delete("/api/presets/{slug}")
def apagar_preset(slug: str):
    f = PRESETS_APP / ("%s.json" % slug)
    if f.exists():
        f.unlink()
    return {"ok": True}


@app.post("/api/projetos/{pid}/aplicar-preset/{slug}")
def aplicar_preset(pid: str, slug: str):
    f = PRESETS_APP / ("%s.json" % slug)
    if not f.exists():
        raise HTTPException(404, "preset nao encontrado")
    cfg = json.loads(f.read_text(encoding="utf-8")).get("config") or {}
    p = com_padroes(ler(pid))
    for k, v in cfg.items():
        if v is None:
            continue
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k].update(v)
        else:
            p[k] = v
    return gravar(pid, p)


# o build do frontend e servido pela mesma porta quando existir
DIST = RAIZ / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=str(DIST), html=True), name="app")
else:
    # Sem o build, o backend subia normalmente e o navegador recebia um 404
    # cru do FastAPI: para quem instalou, o app simplesmente "nao abre", sem
    # nenhuma pista do motivo. A pagina abaixo diz o que falta e o que fazer.
    @app.get("/")
    def _sem_interface():
        return Response(
            """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>VOX Videos</title>
<style>
 body{background:#0d0d12;color:#e8e8ef;font:16px/1.6 system-ui,sans-serif;
      display:grid;place-items:center;min-height:100vh;margin:0;padding:24px}
 div{max-width:520px}
 h1{font-size:22px;margin:0 0 4px}
 p{color:#a0a0b0}
 code{background:#1b1b24;padding:2px 7px;border-radius:5px;color:#ffe600}
</style>
<div>
 <h1>Falta construir a interface</h1>
 <p>O motor do VOX Videos esta funcionando &mdash; so a tela do editor nao
    foi gerada nesta instalacao.</p>
 <p>Feche esta janela e rode <code>INSTALAR.bat</code> uma vez.
    Ele prepara o que falta e abre o editor sozinho.</p>
</div></html>""",
            media_type="text/html; charset=utf-8", status_code=503)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
