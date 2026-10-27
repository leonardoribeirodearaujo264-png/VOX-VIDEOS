"""vox: as ferramentas do VOX para o agente de edicao, pelo terminal.

O agente trabalha como um editor no computador: le a transcricao, escreve
scripts, renderiza, olha os quadros e corrige. Este comando da a ele as
pecas que o VOX ja tem (FFmpeg, transcricao, legenda no estilo dos modelos,
motion graphics do Remotion do usuario, recorte da pessoa, print de
manchete, download seguro) sem precisar de nada instalado no computador.

Tudo le e grava DENTRO da pasta de trabalho do projeto (variavel
VOX_TRABALHO). Caminhos relativos sao relativos a ela.

    vox ajuda                       lista os comandos
    vox info                        o video de entrada, a transcricao, o formato
    vox transcricao [--de S --ate S] [--palavras] [--indices]  frases com tempo (fonte); --indices numera as palavras (legenda.planos)
    vox corrigir                    sugere correcoes de erros da transcricao (nao aplica)
    vox silencios [--minimo 0.4]    pausas (audio + transcricao)
    vox cortes MANTER.json [--intensidade normal|leve|agressiva]
                                    alinha cortes entre palavras, com folga
    vox quadro VIDEO T [-o previas/x.jpg]      um quadro, para olhar
    vox quadros VIDEO "T1,T2,..." [-o previas/folha.jpg]  folha de quadros
    vox rosto [--de S --ate S]      onde esta o rosto (caixa em fracao da tela)
    vox divisao --de S --ate S [--altura 0.40] [--pessoa cima]
                                    tela dividida: onde fica a faixa do elemento, o centro e o tamanho maximo do
                                    card, onde a legenda cai e onde o rosto fica. A pessoa fica EMBAIXO;
                                    --pessoa cima so quando a pessoa pedir
    vox analisar [--de S --ate S]   trechos da fala que pedem explicacao visual (numero, lista, passos,
                                    comparacao, prazo, citacao) com o layout sugerido; so o que foi DITO
    vox explicacao SPEC.json -o assets/x.webm [--so-conferir] [--edicao scripts/edicao.json]
                                    painel explicativo de varias batidas (titulo, icones, app com cursor, numero, campo
                                    digitando) com os elementos entrando NAS PALAVRAS (SPEC usa indices de
                                    `vox transcricao --indices`); recusa texto que a pessoa nao disse
    vox estilos                     estilos de legenda disponiveis
    vox modelos [NOME]              guias de estilo (cores, fontes, ritmo); com NOME, o guia inteiro
    vox motions                     catalogo de motion graphics do Remotion
    vox motion TIPO --props JSON -o assets/x.webm   renderiza um motion
    vox motion-lote LOTE.json [--paralelos 3]   VARIOS motions de uma vez, em paralelo
                                    LOTE.json: [{"tipo":"titulo","props":{...},"saida":"assets/t.webm"}, ...]
                                    (valida todos antes; 3 motions ~1x o tempo do mais lento, nao a soma)
    vox cenarios                    cenarios licenciados da biblioteca
    vox cenario ID                  copia o cenario para previas/ (para olhar)
    vox baixar URL --nome N --fonte F [--licenca L]   imagem -> assets/
    vox print URL                   print do titulo da noticia -> assets/
    vox resultados ARQ.json         mostra resultados de pesquisa como cards
    vox fonte "Nome" [--pesos 400,700,800]   fonte do Google Fonts -> assets/fontes/ (o montar ja usa)
    vox comparar REF.png VIDEO T [-o previas/comparar.jpg]   referencia x sua versao, lado a lado
    vox estilos-meus                os estilos salvos pela pessoa ("Meus estilos")
    vox estilo-meu NOME             o estilo salvo (legenda, marca, elementos, fontes) em JSON
    vox montar EDICAO.json [--previa]   renderiza a versao (final + sem legenda)
                                    --previa: 540 px, legenda no mesmo passo, ~1/4 do tempo; confira
                                    a previa com vox quadros ANTES da versao final
    vox voltar vN                   nova versao igual a vN (sem renderizar de novo)
    vox qc VIDEO [--duracao S]      confere o arquivo (codec, pretos, duracao)
    vox plano "passo 1" "passo 2"   mostra o plano no chat (antes do primeiro passo)
    vox passo N ["texto"]           anuncia "Passo N/M" com o texto do plano
    vox evento "texto"              conta na tela o que voce esta fazendo
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(os.environ.get("VOX_RAIZ") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(Path(__file__).resolve().parent))   # Python embutido nao poe a pasta do script no caminho
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))
os.environ.setdefault("PYTHONUTF8", "1")

TRABALHO = Path(os.environ.get("VOX_TRABALHO") or os.getcwd()).resolve()


class Erro(RuntimeError):
    pass


_TRAVA_EVENTOS = threading.Lock()   # o motion-lote escreve eventos de varias threads


# ------------------------------------------------------------------ base ----
def caminho(p: str | os.PathLike, deve_existir: bool = False) -> Path:
    """Resolve dentro da pasta de trabalho; recusa sair dela."""
    q = Path(p)
    if not q.is_absolute():
        q = TRABALHO / q
    q = q.resolve()
    try:
        q.relative_to(TRABALHO)
    except ValueError:
        raise Erro("o caminho %s fica fora da pasta de trabalho (%s)" % (q, TRABALHO))
    if deve_existir and not q.exists():
        raise Erro("arquivo nao encontrado: %s" % q.relative_to(TRABALHO))
    return q


def rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(TRABALHO)).replace("\\", "/")
    except ValueError:
        return str(p)


def evento(tipo: str, texto: str = "", **extra) -> None:
    """Uma linha em eventos.jsonl: a tela le e mostra ao vivo."""
    linha = {"em": datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "texto": texto, **extra}
    with open(TRABALHO / "eventos.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def projeto() -> dict:
    p = TRABALHO / "entrada" / "projeto.json"
    if not p.exists():
        raise Erro("entrada/projeto.json nao existe: a pasta de trabalho nao foi preparada pelo VOX")
    return json.loads(p.read_text(encoding="utf-8"))


def fonte() -> Path:
    """O video para ANALISE (silencios, rosto): a copia leve de edicao quando
    existe (720p SDR, ja na orientacao certa; o original 4K HDR leva minutos
    so para decodificar). Mesmo relogio do original."""
    pj = projeto()
    if pj.get("fonte_leve") and (TRABALHO / pj["fonte_leve"]).exists():
        return caminho(pj["fonte_leve"], deve_existir=True)
    return caminho(pj["fonte"], deve_existir=True)


def palavras() -> list[dict]:
    t = TRABALHO / "entrada" / "transcricao.json"
    if not t.exists():
        return []
    return json.loads(t.read_text(encoding="utf-8")).get("words") or []


def tela() -> tuple[int, int]:
    return {"16:9": (1920, 1080), "1:1": (1080, 1080)}.get(projeto().get("formato") or "9:16", (1080, 1920))


def ffmpeg() -> str:
    import caminhos
    return caminhos.ffmpeg_exe()


def rodar(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    import caminhos
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=caminhos.SEM_JANELA)


# --------------------------------------------------------------- comandos ----
def c_info(a):
    pj = projeto()
    w = palavras()
    print(json.dumps({**pj, "palavras": len(w), "pasta_de_trabalho": str(TRABALHO),
                      "transcricao": "entrada/transcricao.json" if w else None,
                      "versoes": sorted(p.name for p in (TRABALHO / "versoes").glob("v*") if p.is_dir())},
                     ensure_ascii=False, indent=1))


def c_transcricao(a):
    w = palavras()
    if not w:
        raise Erro("o video ainda nao foi transcrito (entrada/transcricao.json nao existe)")
    de, ate = a.de or 0.0, a.ate if a.ate is not None else 1e9
    frase, ini, linhas = [], None, []
    ant_fim = None
    for n, x in enumerate(w):
        s, e = float(x["start"]), float(x["end"])
        if e < de or s > ate:
            continue
        t = str(x.get("text") or "").strip()
        if ant_fim is not None and s - ant_fim >= 0.45 and frase:
            linhas.append("[%6.2f-%6.2f] %s" % (ini, ant_fim, " ".join(frase)))
            frase, ini = [], None
        if ini is None:
            ini = s
        if getattr(a, "indices", False):
            # o numero da palavra: e o que legenda.planos (legenda premium) usa
            t = "%d:%s" % (n, t)
        frase.append("%s{%.2f}" % (t, s) if a.palavras else t)
        ant_fim = e
        if t[-1:] in ".!?":
            linhas.append("[%6.2f-%6.2f] %s" % (ini, e, " ".join(frase)))
            frase, ini = [], None
    if frase:
        linhas.append("[%6.2f-%6.2f] %s" % (ini, ant_fim, " ".join(frase)))
    print("\n".join(linhas))
    print("\n(%d palavras; tempos em segundos do video ORIGINAL; use --palavras para o tempo de cada palavra)" % len(w))


def c_silencios(a):
    import emendas
    import motor
    pj = projeto()
    src = fonte()
    dur = float(pj["duracao"])
    try:
        aud = motor.silencios(src, -32.0, a.minimo, duracao=dur)
    except Exception as e:  # noqa: BLE001 -- o audio pode nao ter trilha; a transcricao ainda serve
        print("(audio: %s)" % e)
        aud = []
    todos = emendas.silencios_com_transcricao(aud, palavras(), a.minimo)
    for s, e in todos:
        print("%.2f-%.2f (%.2f s)" % (s, e, e - s))
    print("(%d pausas de pelo menos %.2f s; audio + transcricao)" % (len(todos), a.minimo))


def c_cortes(a):
    import emendas
    pj = projeto()
    dados = json.loads(caminho(a.arquivo, True).read_text(encoding="utf-8"))
    manter = dados.get("manter") if isinstance(dados, dict) else dados
    k = emendas.parametros(a.intensidade)
    fica = emendas.ajustar(manter, palavras(), float(pj["duracao"]), k["silencio_margem"], k["pausa_frase"],
                           k["silencio_minimo"])
    total = sum(b - x for x, b in fica)
    print(json.dumps({"manter": fica, "duracao_saida": round(total, 3)}, ensure_ascii=False))
    print("(cada emenda caiu entre palavras, com folga; respiro curto dentro da frase ficou. "
          "Use este 'manter' no edicao.json)", file=sys.stderr)


def _quadro(video: Path, t: float, saida: Path, largura: int = 540) -> Path:
    saida.parent.mkdir(parents=True, exist_ok=True)
    r = rodar([ffmpeg(), "-v", "error", "-y", "-ss", "%.3f" % max(0.0, t), "-i", str(video), "-frames:v", "1",
               "-vf", "scale=%d:-2" % largura, "-q:v", "3", str(saida)], timeout=120)
    if r.returncode != 0 or not saida.exists():
        raise Erro("nao consegui extrair o quadro em %.2fs de %s: %s" % (t, rel(video), (r.stderr or "")[-300:]))
    return saida


def c_quadro(a):
    v = caminho(a.video, True)
    saida = caminho(a.saida or ("previas/quadro_%s_%06.2f.jpg" % (v.stem, a.t)))
    _quadro(v, a.t, saida)
    evento("quadro", "quadro de %s em %.2fs" % (v.name, a.t), arquivo=rel(saida), t=a.t)
    print(rel(saida))


def c_quadros(a):
    from PIL import Image, ImageDraw
    v = caminho(a.video, True)
    # "2,5,12" ou "2 5 12" (visto em 12/10/2026: o agente mandou com espaco)
    tempos = [float(x) for x in str(a.tempos).replace(";", ",").replace(" ", ",").split(",") if x.strip()]
    if not tempos:
        raise Erro("diga os tempos, ex.: \"1,5.5,9\"")
    tmp = TRABALHO / "previas" / "_tmp"
    ims = []
    for i, t in enumerate(tempos):
        ims.append((t, Image.open(_quadro(v, t, tmp / ("q%d.jpg" % i), 360)).convert("RGB")))
    w, h = ims[0][1].size
    folha = Image.new("RGB", (w * len(ims) + 8 * (len(ims) - 1), h + 30), (12, 12, 16))
    d = ImageDraw.Draw(folha)
    for i, (t, im) in enumerate(ims):
        folha.paste(im, (i * (w + 8), 30))
        d.text((i * (w + 8) + 6, 8), "%.2fs" % t, fill=(235, 235, 245))
    saida = caminho(a.saida or ("previas/folha_%s.jpg" % v.stem))
    folha.save(saida, quality=85)
    for f in tmp.glob("q*.jpg"):
        f.unlink(missing_ok=True)
    evento("quadro", "folha de %d quadros de %s" % (len(ims), v.name), arquivo=rel(saida))
    print(rel(saida))


def c_rosto(a):
    import rosto
    pj = projeto()
    larg, alt = int(pj.get("largura") or 1080), int(pj.get("altura") or 1920)
    cache = TRABALHO / "entrada" / "rosto.json"
    tr = rosto.trilha(fonte(), larg, alt, float(pj["duracao"]), cache=cache)
    de, ate = a.de or 0.0, a.ate if a.ate is not None else float(pj["duracao"])
    u = rosto.uniao(tr, de, ate, margem=0.04)
    print(json.dumps({"de": de, "ate": ate, "caixa_do_rosto": u, "cobertura": tr.get("cobertura"),
                      "explicacao": "caixa [x, y, largura, altura] em fracao do quadro ORIGINAL (0,0 = canto de cima a "
                                    "esquerda), uniao do rosto no trecho com 4% de margem. Depois de cortar/enquadrar "
                                    "para 9:16 o rosto fica no mesmo lugar relativo. Nada de texto ou card aqui."},
                     ensure_ascii=False))


def c_divisao(a):
    """Onde cada coisa fica numa tela dividida de `--de` a `--ate` (tempo da fonte). Nao grava nada."""
    import divisao as D
    import rosto
    pj = projeto()
    dur = float(pj["duracao"])
    if a.de is None or a.ate is None or not (0.0 <= a.de < a.ate <= dur + 1e-6):
        raise Erro("informe --de e --ate dentro do video (0 a %.2f s)" % dur)
    if a.ate - a.de < 1.0:
        raise Erro("a tela dividida precisa durar pelo menos 1 s (o `vox montar` recusa menos que isso)")
    altura = 0.40 if a.altura is None else float(a.altura)
    if not (D.ALTURA_MIN - 1e-9 <= altura <= D.ALTURA_MAX + 1e-9):
        raise Erro("--altura entre %.2f e %.2f (fracao da tela ocupada pela faixa do elemento)" % (D.ALTURA_MIN, D.ALTURA_MAX))
    pes = "cima" if a.pessoa == "cima" else None
    larg, alt = int(pj.get("largura") or 1080), int(pj.get("altura") or 1920)
    try:
        tr = rosto.trilha(fonte(), larg, alt, dur, cache=TRABALHO / "entrada" / "rosto.json")
    except rosto.RostoIndisponivel:
        tr = None
    r = rosto.uniao(tr, a.de, a.ate, margem=0.04) if tr else None
    enq = D.enquadramento(altura, r, pes)
    bx, by, bw, bh = D.caixa_elemento(altura, pes)
    cx, cy = D.centro_elemento(altura, pes)
    ypct = D.y_pct_legenda(altura, r, enq, pes)
    saida = {
        "de": a.de, "ate": a.ate, "altura": altura, "pessoa": "cima" if pes else "baixo",
        "faixa_do_elemento": [round(by - D.FOLGA_ELEMENTO, 4), round(by + bh + D.FOLGA_ELEMENTO, 4)] if not pes else
                             [round(1.0 - altura, 4), 1.0],
        "caixa_do_card": [bx, by, bw, bh],
        "centro_do_card": {"x": cx, "y": cy},
        "altura_maxima_do_card": bh,
        "legenda_y_pct": ypct,
        "legenda_sob_o_card": bool(pes and abs(ypct - D.LEGENDA_SOB_O_CARD * 100.0) < 1e-6),
        "rosto_na_tela": D.rosto_na_tela(r, altura, enq, pes) if r else None,
        "rosto_suposto": r is None,
        "edicao_json": {"divisoes": [{"t0": a.de, "t1": a.ate, "altura": altura, **({"pessoa": "cima"} if pes else {})}]},
        "explicacao": "tudo em fracao da tela de SAIDA. Renderize o card com props x,y = centro_do_card e com altura "
                      "ate altura_maxima_do_card; o `vox montar` recusa card fora da faixa. A pessoa foi "
                      "reenquadrada na outra faixa e a legenda comum vai para legenda_y_pct sozinha."
                      + (" Rosto grande: a legenda desce para baixo do card (area que a interface do app cobre)."
                         if pes and abs(ypct - D.LEGENDA_SOB_O_CARD * 100.0) < 1e-6 else ""),
    }
    print(json.dumps(saida, ensure_ascii=False))


def c_analisar(a):
    """Momentos da fala que pedem um card, com tipo, janela, layout sugerido e o trecho literal.
    Determinista e local (nao usa API). Guarda em entrada/analise.json; a sugestao e do agente decidir."""
    import analise_fala as AF
    w = palavras()
    if not w:
        raise Erro("o video ainda nao foi transcrito (entrada/transcricao.json nao existe)")
    dur = float(projeto()["duracao"])
    cache = TRABALHO / "entrada" / "analise.json"
    chave = AF.chave(w, dur)
    res = None
    if cache.exists():
        try:
            c = json.loads(cache.read_text(encoding="utf-8"))
            if c.get("chave") == chave:
                res = c["analise"]
        except (ValueError, KeyError, AttributeError, TypeError):
            res = None
    if res is None:
        res = AF.analisar(w, dur)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"chave": chave, "analise": res}, ensure_ascii=False), encoding="utf-8")
    de, ate = a.de or 0.0, a.ate if a.ate is not None else 1e9
    res = {**res, "momentos": [m for m in res["momentos"] if m["t1"] > de and m["t0"] < ate]}
    res["aviso"] = ("sugestao automatica pelo texto: confira no quadro e na fala. Use so os valores de `literal`/`valores`; "
                    "nao complete lei, prazo, valor ou decisao que a pessoa nao disse. Tempos da FONTE.")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def c_estilos(a):
    import ia_edicao
    pres = RAIZ / "presets" / "legendas"
    for e in sorted(ia_edicao.estilos_validos()):
        f = pres / ("%s.json" % e)
        desc = ""
        if f.exists():
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                desc = d.get("descricao") or d.get("nome") or ""
            except ValueError:
                pass
        print("%-26s %s" % (e, desc))


def c_modelos(a):
    pasta = RAIZ / "_agente" / "estilos"
    if getattr(a, "nome", None):
        f = pasta / ("%s.md" % a.nome)
        if not f.exists():
            raise Erro("guia '%s' nao existe; veja `vox modelos`" % a.nome)
        print(f.read_text(encoding="utf-8"))
        return
    for f in sorted(pasta.glob("*.md")):
        primeira = next((l.strip("# ").strip() for l in f.read_text(encoding="utf-8").splitlines() if l.strip()), "")
        print("%-24s %s" % (f.stem, primeira))
    print("(vox modelos NOME mostra o guia; e referencia, nao regra: adapte ao video)")


def c_motions(a):
    import motion_lib
    import remotion
    if not remotion.disponivel():
        print("ATENCAO: o motion graphics (Remotion) nao esta instalado neste computador: %s"
              % (remotion.estado().get("motivo") or ""))
    for t in motion_lib.para_api():
        print("== %s  (tamanho a escala 1: %.0f%% x %.0f%% da tela)\n   %s\n   args: %s"
              % (t["tipo"], t["tam"][0] * 100, t["tam"][1] * 100, t["descricao"],
                 json.dumps(t["args"], ensure_ascii=False)[:600]))


def _preparar_motion(tipo: str, props_arg, saida_arg: str) -> tuple[str, dict, Path]:
    """Valida UM motion (props JSON inline, arquivo .json ou dict) sem renderizar."""
    import motion_lib
    if isinstance(props_arg, dict):
        args = dict(props_arg)
    else:
        try:
            # arquivo e relativo a pasta de trabalho (nao ao diretorio atual)
            texto = str(props_arg)
            if not texto.lstrip().startswith("{") and caminho(texto).exists():
                texto = caminho(texto, True).read_text(encoding="utf-8")
            args = json.loads(texto)
        except ValueError as e:
            raise Erro("--props precisa ser JSON: %s" % e)
    pj = projeto()
    p = {"formato": pj.get("formato") or "9:16", "video": {"duracao": pj["duracao"]}, "tema": pj.get("tema") or {}}
    dur = float(args.pop("duracao", args.pop("segundos", 3.5)))
    args.setdefault("t0", 0.0)
    args.setdefault("t1", dur)
    if args.get("imagem") and not str(args["imagem"]).startswith("data:"):
        args["imagem"] = str(caminho(args["imagem"], True))
    props = motion_lib.validar(tipo, args, p)
    return tipo, props, caminho(saida_arg)


def _renderizar_motion(tipo: str, props: dict, saida: Path, licenca) -> dict:
    """Renderiza um motion ja validado; grava o .props.json ao lado e conta na tela."""
    import remotion
    # o site compilado pode estar velho (o VOX atualizou as composicoes): so a fila do app conferia; sem isto o
    # render saia com a composicao ANTIGA (visto em 23/10/2026: o painel novo saiu com o modelo provisorio)
    try:
        if remotion.garantir_site():
            evento("passo", "atualizei as composicoes do Remotion (so quando o VOX muda; leva alguns minutos)")
    except remotion.ErroRemotion as e:
        raise Erro("nao consegui atualizar o Remotion: %s" % e)
    evento("passo", "renderizando %s no Remotion" % tipo)
    t0 = time.time()
    r = remotion.renderizar(tipo, props, saida, licenca=licenca)
    json_props = saida.with_suffix(".props.json")
    json_props.write_text(json.dumps({"tipo": tipo, "props": props}, ensure_ascii=False, indent=1), encoding="utf-8")
    evento("motion", "%s pronto (%.0fs)" % (tipo, time.time() - t0), arquivo=rel(saida))
    return {"arquivo": rel(saida), "props": rel(json_props), "segundos": round(time.time() - t0, 1),
            "cache": bool((r or {}).get("cache")),
            "como_usar": "WebM com alfa DO TAMANHO DA TELA, ja posicionado em props.x/props.y. No edicao.json: "
                         "{\"tipo\":\"motion\",\"arquivo\":\"%s\",\"t0\":..,\"t1\":..} (tempos da fonte)" % rel(saida)}


def c_motion(a):
    import cofre
    tipo, props, saida = _preparar_motion(a.tipo, a.props, a.saida)
    print(json.dumps(_renderizar_motion(tipo, props, saida, cofre.chave_remotion()), ensure_ascii=False))


# Medido em 12/10/2026 (edicao automatica de 35 s): 3 motions um depois do
# outro custaram 52 + 86 + 101 = 239 s, quase um quarto da edicao. Cada
# render e um Node + Chrome proprio, com arquivo de pedido proprio e cache
# gravado de forma atomica (tmp + os.replace): da para rodar lado a lado.
PARALELOS_PADRAO = 3


def _manter_do_trabalho(edicao_arg: str | None) -> list:
    """Os trechos que ficam (tempo da fonte): do edicao.json indicado, de scripts/edicao.json ou de scripts/manter.json."""
    for nome in ([edicao_arg] if edicao_arg else []) + ["scripts/edicao.json", "scripts/manter.json"]:
        arq = caminho(nome)
        if arq.exists():
            try:
                dado = json.loads(arq.read_text(encoding="utf-8"))
            except ValueError:
                continue
            m = dado.get("manter") if isinstance(dado, dict) else dado
            if isinstance(m, list) and m:
                return m
    return []


def c_explicacao(a):
    """Painel explicativo: resolve os indices de palavra em segundos da SAIDA, confere o literal e renderiza."""
    import cofre
    import explicacao_lib as E
    w = palavras()
    if not w:
        raise Erro("o video ainda nao foi transcrito (entrada/transcricao.json nao existe)")
    try:
        spec = json.loads(caminho(a.spec, True).read_text(encoding="utf-8"))
    except ValueError as e:
        raise Erro("o SPEC precisa ser JSON: %s" % e)
    dur = float(projeto()["duracao"])
    try:
        res = E.resolver(spec, w, _manter_do_trabalho(a.edicao), dur)
        fala = res.pop("fala")
        E.conferir_literal(res["batidas"], fala)
    except ValueError as e:
        raise Erro(str(e))
    pj = projeto()
    p = {"formato": pj.get("formato") or "9:16", "video": {"duracao": dur}, "tema": pj.get("tema") or {}}
    import motion_lib
    try:
        props = motion_lib.validar("explicacao", res, p)
    except ValueError as e:
        raise Erro(str(e))
    resumo = {"t0": res["t0"], "t1": res["t1"], "segundos": props["segundos"], "lugar": props["lugar"], "fundo": props["fundo"],
              "y": props["y"], "altura_frac": props["altura_frac"],
              "batidas": [{"modelo": b["modelo"], "t": b["t"]} for b in props["batidas"]],
              "no_edicao_json": {"tipo": "motion", "arquivo": a.saida, "t0": res["t0"], "t1": res["t1"]}}
    if a.so_conferir:
        print(json.dumps({"ok": True, "conferido": resumo}, ensure_ascii=False))
        return
    tipo, props, saida = "explicacao", props, caminho(a.saida)
    r = _renderizar_motion(tipo, props, saida, cofre.chave_remotion())
    print(json.dumps({**r, "conferido": resumo}, ensure_ascii=False))


def c_motion_lote(a):
    """Varios motions de uma vez, em paralelo. ARQ.json:
    [{"tipo": "titulo", "props": {...} ou "scripts/t.json", "saida": "assets/t.webm"}, ...]
    (ou {"motions": [...]}). Valida TODOS antes de renderizar o primeiro."""
    from concurrent.futures import ThreadPoolExecutor
    import cofre
    dados = json.loads(caminho(a.arquivo, True).read_text(encoding="utf-8"))
    itens = dados.get("motions") if isinstance(dados, dict) else dados
    if not isinstance(itens, list) or not itens:
        raise Erro("o lote precisa ser uma lista de {\"tipo\", \"props\", \"saida\"}")
    pedidos, saidas = [], set()
    for i, it in enumerate(itens):
        if not isinstance(it, dict) or not it.get("tipo") or not it.get("saida") or it.get("props") is None:
            raise Erro("item %d do lote: precisa de \"tipo\", \"props\" e \"saida\"" % (i + 1))
        try:
            pedido = _preparar_motion(str(it["tipo"]), it["props"], str(it["saida"]))
        except (Erro, ValueError) as e:
            raise Erro("item %d do lote (%s): %s" % (i + 1, it["tipo"], e))
        if pedido[2] in saidas:
            raise Erro("item %d do lote: a saida %s se repete" % (i + 1, rel(pedido[2])))
        saidas.add(pedido[2])
        pedidos.append(pedido)
    licenca = cofre.chave_remotion()
    paralelos = max(1, min(int(a.paralelos or PARALELOS_PADRAO), len(pedidos)))
    t0 = time.time()

    def um(pedido):
        tipo, props, saida = pedido
        try:
            return {"tipo": tipo, "ok": True, **_renderizar_motion(tipo, props, saida, licenca)}
        except Exception as e:  # noqa: BLE001 -- um motion que falha nao derruba os outros
            return {"tipo": tipo, "ok": False, "arquivo": rel(saida), "erro": "%s: %s" % (type(e).__name__, e)}
    with ThreadPoolExecutor(max_workers=paralelos) as ex:
        resultados = list(ex.map(um, pedidos))
    print(json.dumps({"motions": resultados, "paralelos": paralelos, "segundos": round(time.time() - t0, 1)},
                     ensure_ascii=False, indent=1))
    falhas = [r for r in resultados if not r["ok"]]
    if falhas:
        raise Erro("%d de %d motions falharam (os outros ficaram prontos): %s"
                   % (len(falhas), len(resultados), "; ".join("%s: %s" % (r["tipo"], r["erro"]) for r in falhas)))


def c_cenarios(a):
    import cenarios
    for c in cenarios.listar():
        print("%-22s %-28s %s %s" % (c["id"], c["nome"], c["tipo"], c.get("orientacao") or ""))
    print('(no edicao.json: "fundo": {"cenario": "<id>"}; para OLHAR um: vox cenario <id>)')


def c_cenario(a):
    """Copia um cenario da biblioteca para previas/, para o agente olhar."""
    import cenarios
    cam = cenarios.caminho(a.id)
    if cam is None:
        raise Erro("cenario '%s' nao existe; veja `vox cenarios`" % a.id)
    destino = caminho("previas/cenario_%s.jpg" % a.id)
    rodar([ffmpeg(), "-v", "error", "-y", "-i", str(cam), "-frames:v", "1", "-vf", "scale=720:-2", str(destino)],
          timeout=120)
    print(rel(destino))


def c_baixar(a):
    from agente import baixar
    dados, final = baixar._baixar_bytes(a.url)
    ext, larg, alt = baixar._validar_imagem(dados)
    destino = caminho("assets/%s.%s" % (baixar._nome_seguro(a.nome), ext))
    destino.parent.mkdir(parents=True, exist_ok=True)
    k = 2
    while destino.exists():
        destino = caminho("assets/%s-%d.%s" % (baixar._nome_seguro(a.nome), k, ext)); k += 1
    destino.write_bytes(dados)
    registrar_fonte({"arquivo": rel(destino), "tipo": "imagem", "url": a.url, "url_final": final,
                     "fonte": a.fonte or "", "licenca": a.licenca or "nao informada", "largura": larg, "altura": alt})
    evento("asset", "imagem baixada de %s" % (a.fonte or final), arquivo=rel(destino))
    print(json.dumps({"arquivo": rel(destino), "largura": larg, "altura": alt}, ensure_ascii=False))


def registrar_fonte(entrada: dict) -> None:
    f = TRABALHO / "assets" / "fontes.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        lista = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    except ValueError:
        lista = []
    lista.append({**entrada, "em": datetime.now().isoformat(timespec="seconds")})
    f.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")


def c_print(a):
    import hashlib
    import remotion
    from agente import baixar, print_pagina
    u = baixar.conferir_url(a.url)
    node, chrome = remotion._node(), remotion._chrome()
    if not node or not chrome:
        raise Erro("o print precisa do motion graphics (Remotion) instalado")
    destino = caminho("assets/print_%s.png" % hashlib.sha1(a.url.encode()).hexdigest()[:8])
    destino.parent.mkdir(parents=True, exist_ok=True)
    r = print_pagina._executar_node([str(node), str(print_pagina.SCRIPT), str(chrome), a.url, str(destino),
                                     str(int(a.largura))], timeout=print_pagina.TEMPO_S)
    linha = (r.stdout or "").strip().splitlines()
    info = json.loads(linha[-1]) if linha else {}
    if r.returncode != 0 or info.get("erro") or not destino.exists():
        raise Erro("print de %s falhou: %s" % (u.hostname, info.get("erro") or (r.stderr or "")[-200:]))
    try:
        baixar._validar_imagem(destino.read_bytes())
    except Exception:
        destino.unlink()                                # print que nao e imagem nao fica em assets/
        raise
    registrar_fonte({"arquivo": rel(destino), "tipo": "print", "url": a.url,
                     "fonte": (u.hostname or "").replace("www.", ""), "titulo": info.get("titulo")})
    evento("asset", "print da manchete de %s" % u.hostname, arquivo=rel(destino))
    print(json.dumps({"arquivo": rel(destino), "titulo": info.get("titulo"), "largura": info.get("largura"),
                      "altura": info.get("altura")}, ensure_ascii=False))


def c_resultados(a):
    from agente import pesquisa
    d = json.loads(caminho(a.arquivo, True).read_text(encoding="utf-8"))
    itens = d.get("itens") if isinstance(d, dict) else d
    consulta = d.get("consulta", "") if isinstance(d, dict) else ""
    r = pesquisa.montar(TRABALHO, consulta, itens)       # miniaturas em <trabalho>/agente/miniaturas
    evento("resultados", consulta, consulta=consulta, itens=r["itens"])
    print(pesquisa.texto_para_o_modelo(r))


def c_fonte(a):
    """Baixa uma familia do Google Fonts para assets/fontes/ (so Google Fonts)."""
    import fontes_google
    try:
        feitos = fontes_google.baixar_familia(a.nome, a.pesos, caminho("assets/fontes"))
    except fontes_google.FonteRecusada:
        # "Montserrat Bold" (nome com peso, como fica no estilo salvo): o
        # Google quer a familia e o peso a parte. "Archivo Black" e familia
        # de verdade, por isso o nome inteiro vai primeiro.
        familia, pesos = _familia_e_peso(a.nome)
        if familia == a.nome:
            raise
        feitos = fontes_google.baixar_familia(familia, ",".join(str(x) for x in sorted(pesos)),
                                              caminho("assets/fontes"))
    for f in feitos:
        registrar_fonte({"arquivo": rel(f["arquivo"]), "tipo": "fonte", "familia": f["familia"], "peso": f["peso"],
                         "url": f["url"], "fonte": "Google Fonts", "licenca": fontes_google.LICENCA})
    evento("asset", "fonte %s (%s) do Google Fonts" % (feitos[0]["familia"], ",".join(str(f["peso"]) for f in feitos)))
    print(json.dumps({"familia": feitos[0]["familia"], "arquivos": [rel(f["arquivo"]) for f in feitos],
                      "pesos": [f["peso"] for f in feitos],
                      "como_usar": "na legenda: \"ajustes\": {\"fonte\": \"%s\"} (peso 700+ sai com negrito; "
                                   "para um peso exato use o nome completo, ex. \"%s ExtraBold\"). "
                                   "O vox montar ja junta assets/fontes com as fontes do VOX."
                                   % (feitos[0]["familia"], feitos[0]["familia"])}, ensure_ascii=False))


def comparar_imagens(ref: Path, quadro: Path, saida: Path, largura: int = 405) -> Path:
    """Referencia a esquerda, quadro a direita, na MESMA LARGURA (o tamanho
    da letra se compara pela largura do quadro), com rotulos e marcas de 10%
    da altura na lateral. Visto em 12/10/2026: com a mesma altura, o print
    de celular (mais estreito) fazia a legenda da referencia parecer do
    tamanho certo e a versao saiu com metade do tamanho."""
    from PIL import Image, ImageDraw, ImageFont
    lados = []
    for f in (ref, quadro):
        im = Image.open(f).convert("RGB")
        lados.append(im.resize((largura, max(1, round(im.height * largura / im.width)))))
    altura = max(im.height for im in lados)
    faixa, vao = 34, 12
    folha = Image.new("RGB", (2 * largura + vao, altura + faixa), (12, 12, 16))
    d = ImageDraw.Draw(folha)
    try:                                 # fonte com acento (a padrao do Pillow nao tem "ê")
        fonte = ImageFont.truetype(str(RAIZ / "_fontes" / "Inter.ttf"), 18)
    except OSError:
        fonte = ImageFont.load_default()
    x = 0
    for im, rotulo in zip(lados, ("referência", "sua versão")):
        folha.paste(im, (x, faixa))
        d.text((x + 8, 7), rotulo, fill=(235, 235, 245), font=fonte)
        for i in range(1, 10):           # marcas de 10% da altura de cada lado
            y = faixa + round(im.height * i / 10)
            d.line([(x, y), (x + 10, y)], fill=(255, 210, 0), width=2)
        x += largura + vao
    saida.parent.mkdir(parents=True, exist_ok=True)
    folha.save(saida, quality=88)
    return saida


def c_comparar(a):
    ref = caminho(a.referencia, True)
    v = caminho(a.video, True)
    saida = caminho(a.saida or "previas/comparar.jpg")
    tmp = _quadro(v, a.t, TRABALHO / "previas" / "_tmp" / "comparar_quadro.jpg", 720)
    comparar_imagens(ref, tmp, saida)
    tmp.unlink(missing_ok=True)
    evento("quadro", "referência x sua versão (%s em %.2fs)" % (v.name, a.t), arquivo=rel(saida), t=a.t)
    print(rel(saida))


def _meus_estilos():
    import meus_estilos          # backend/meus_estilos.py (os estilos salvos pela pessoa)
    return meus_estilos


def c_estilos_meus(a):
    lista = _meus_estilos().listar()
    if not lista:
        print("(nenhum estilo salvo ainda; a pessoa salva em \"Meus estilos\")")
        return
    for e in lista:
        print("%-24s %-28s %s" % (e.get("id") or "", e.get("nome") or "", e.get("criado_em") or ""))
    print("(vox estilo-meu NOME mostra o estilo; fontes que faltarem: vox fonte \"Nome\")")


def c_estilo_meu(a):
    try:
        est = _meus_estilos().carregar(a.nome)
    except KeyError:
        raise Erro("estilo '%s' nao existe; veja `vox estilos-meus`" % a.nome)
    faltam = []
    pasta = TRABALHO / "assets" / "fontes"
    raiz = RAIZ / "_fontes"
    for f in est.get("fontes") or []:
        nome = (f.get("familia") if isinstance(f, dict) else str(f)) or ""
        chave = nome.replace(" ", "").lower()
        tem = any(chave and x.name.replace(" ", "").lower().startswith(chave)
                  for d in (pasta, raiz) if d.is_dir() for x in d.iterdir())
        if nome and not tem:
            faltam.append(nome)
    print(json.dumps(est, ensure_ascii=False, indent=1))
    if faltam:
        print("ANTES DE APLICAR: baixe as fontes que faltam: %s"
              % "; ".join('vox fonte "%s"' % n for n in faltam))


PESOS_NOME = {"thin": 100, "extralight": 200, "light": 300, "regular": 400, "medium": 500, "semibold": 600,
              "bold": 700, "extrabold": 800, "black": 900, "heavy": 900}


def _familia_e_peso(nome: str) -> tuple[str, set]:
    """"Montserrat ExtraBold" -> ("Montserrat", {800}); sem peso no nome: 400 e 700."""
    partes = nome.split()
    if len(partes) > 1 and partes[-1].lower().replace("-", "") in PESOS_NOME:
        return " ".join(partes[:-1]), {PESOS_NOME[partes[-1].lower().replace("-", "")]}
    return nome, {400, 700}


def c_qc(a):
    v = caminho(a.video, True)
    r = rodar([_ffprobe(), "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,pix_fmt:format=duration",
               "-of", "json", str(v)], timeout=120)
    info = json.loads(r.stdout or "{}")
    pretos = rodar([ffmpeg(), "-v", "info", "-i", str(v), "-vf", "blackdetect=d=0.25:pix_th=0.08", "-an", "-f", "null", "-"],
                   timeout=1800)
    blocos = [l for l in (pretos.stderr or "").splitlines() if "black_start" in l]
    dur = float((info.get("format") or {}).get("duration") or 0)
    ok = True
    problemas = []
    if a.duracao and abs(dur - a.duracao) > 0.2:
        ok = False
        problemas.append("duracao %.2fs, esperada %.2fs" % (dur, a.duracao))
    if blocos:
        ok = False
        problemas.append("%d trecho(s) preto(s): %s" % (len(blocos), "; ".join(b.split("]")[-1].strip() for b in blocos[:4])))
    print(json.dumps({"ok": ok, "duracao": round(dur, 3), "streams": info.get("streams"), "problemas": problemas},
                     ensure_ascii=False, indent=1))


def _ffprobe() -> str:
    import caminhos
    return caminhos.ffprobe_exe()


def c_evento(a):
    evento("passo", a.texto)
    print("ok")


def c_plano(a):
    """O plano do pedido, como MENSAGEM no chat (antes do passo 1). Visto em
    12/10/2026: pedido so no prompt, o modelo ia direto aos comandos e o
    plano nunca aparecia. Grava scripts/plano.json para o `vox passo`."""
    passos = [s.strip() for s in a.passos if s.strip()]
    if not passos:
        raise Erro("passe os passos: vox plano \"cortar silencios\" \"legenda\" ...")
    f = caminho("scripts/plano.json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"passos": passos, "anunciados": []}, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = "\n".join("%d. %s" % (i + 1, s) for i, s in enumerate(passos))
    evento("plano", texto, passos=passos)
    print(texto)


def c_passo(a):
    """Anuncia "Passo N/M: <texto do plano>" e avisa passo pulado."""
    f = caminho("scripts/plano.json")
    if not f.exists():
        raise Erro("rode `vox plano ...` antes do primeiro passo")
    d = json.loads(f.read_text(encoding="utf-8"))
    passos, feitos = d.get("passos") or [], d.get("anunciados") or []
    if not 1 <= a.n <= len(passos):
        raise Erro("o plano tem %d passos" % len(passos))
    pulados = [i for i in range(1, a.n) if i not in feitos]
    feitos = sorted(set(feitos) | {a.n})
    d["anunciados"] = feitos
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = "Passo %d/%d: %s" % (a.n, len(passos), a.texto or passos[a.n - 1])
    evento("passo", texto, n=a.n, total=len(passos))
    print(texto)
    if pulados:
        print("ATENCAO: passo(s) %s nao anunciado(s); anuncie antes ou explique na entrega"
              % ", ".join(str(i) for i in pulados))


def c_corrigir(a):
    """Sugestoes de correcao do texto da legenda (erros tipicos do Whisper).
    Nao aplica nada: o agente confere e poe em `correcoes` no edicao.json."""
    import legenda_texto
    print(legenda_texto.texto_sugestoes(legenda_texto.sugerir_correcoes(palavras())))


def c_montar(a):
    import montar
    try:
        r = montar.montar(TRABALHO, caminho(a.arquivo, True), previa=a.previa, avisar=evento)
    except montar.ErroMontar as e:
        raise Erro(str(e))
    print(json.dumps(r, ensure_ascii=False, indent=1))


def c_voltar(a):
    import montar
    try:
        r = montar.voltar(TRABALHO, a.versao, avisar=evento)
    except montar.ErroMontar as e:
        raise Erro(str(e))
    print(json.dumps(r, ensure_ascii=False, indent=1))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="vox", description="ferramentas do VOX para o agente", add_help=True)
    sp = ap.add_subparsers(dest="cmd")
    sp.add_parser("ajuda")
    sp.add_parser("info")
    s = sp.add_parser("transcricao"); s.add_argument("--de", type=float); s.add_argument("--ate", type=float)
    s.add_argument("--palavras", action="store_true"); s.add_argument("--indices", action="store_true")
    sp.add_parser("corrigir")
    s = sp.add_parser("silencios"); s.add_argument("--minimo", type=float, default=0.4)
    s = sp.add_parser("cortes"); s.add_argument("arquivo"); s.add_argument("--intensidade", default="normal")
    s = sp.add_parser("quadro"); s.add_argument("video"); s.add_argument("t", type=float); s.add_argument("-o", "--saida")
    s = sp.add_parser("quadros"); s.add_argument("video"); s.add_argument("tempos"); s.add_argument("-o", "--saida")
    s = sp.add_parser("rosto"); s.add_argument("--de", type=float); s.add_argument("--ate", type=float)
    s = sp.add_parser("divisao"); s.add_argument("--de", type=float); s.add_argument("--ate", type=float)
    s.add_argument("--altura", type=float); s.add_argument("--pessoa", choices=["baixo", "cima"], default="baixo")
    s = sp.add_parser("explicacao"); s.add_argument("spec"); s.add_argument("-o", "--saida", required=True)
    s.add_argument("--edicao"); s.add_argument("--so-conferir", action="store_true")
    s = sp.add_parser("analisar"); s.add_argument("--de", type=float); s.add_argument("--ate", type=float)
    sp.add_parser("estilos"); sp.add_parser("motions"); sp.add_parser("cenarios")
    s = sp.add_parser("modelos"); s.add_argument("nome", nargs="?")
    s = sp.add_parser("cenario"); s.add_argument("id")
    s = sp.add_parser("motion"); s.add_argument("tipo"); s.add_argument("--props", required=True)
    s.add_argument("-o", "--saida", required=True)
    s = sp.add_parser("motion-lote"); s.add_argument("arquivo"); s.add_argument("--paralelos", type=int)
    s = sp.add_parser("baixar"); s.add_argument("url"); s.add_argument("--nome", required=True)
    s.add_argument("--fonte", default=""); s.add_argument("--licenca", default="")
    s = sp.add_parser("print"); s.add_argument("url"); s.add_argument("--largura", type=int, default=1200)
    s = sp.add_parser("resultados"); s.add_argument("arquivo")
    s = sp.add_parser("fonte"); s.add_argument("nome"); s.add_argument("--pesos", default="400,700")
    s = sp.add_parser("comparar"); s.add_argument("referencia"); s.add_argument("video"); s.add_argument("t", type=float)
    s.add_argument("-o", "--saida")
    sp.add_parser("estilos-meus")
    s = sp.add_parser("estilo-meu"); s.add_argument("nome")
    s = sp.add_parser("montar"); s.add_argument("arquivo"); s.add_argument("--previa", action="store_true")
    s = sp.add_parser("voltar"); s.add_argument("versao")
    s = sp.add_parser("qc"); s.add_argument("video"); s.add_argument("--duracao", type=float)
    s = sp.add_parser("evento"); s.add_argument("texto")
    s = sp.add_parser("plano"); s.add_argument("passos", nargs="+")
    s = sp.add_parser("passo"); s.add_argument("n", type=int); s.add_argument("texto", nargs="?", default="")
    a = ap.parse_args(argv)
    if not a.cmd or a.cmd == "ajuda":
        print(__doc__)
        return 0
    fn = globals()["c_" + a.cmd.replace("-", "_")]
    try:
        fn(a)
        return 0
    except Erro as e:
        print("ERRO: %s" % e, file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001 -- o agente precisa ler o motivo para corrigir
        if isinstance(e, ValueError) or type(e).__name__.endswith(("Recusado", "Recusada")):
            print("ERRO: %s" % e, file=sys.stderr)        # recusa esperada (URL interna, item invalido)
            return 2
        print("ERRO inesperado em vox %s: %s: %s" % (a.cmd, type(e).__name__, e), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
