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
    vox transcricao [--de S --ate S]  palavras com tempo (fonte), agrupadas em frases
    vox silencios [--minimo 0.4]    pausas (audio + transcricao)
    vox cortes MANTER.json [--intensidade normal|leve|agressiva]
                                    alinha cortes entre palavras, com folga
    vox quadro VIDEO T [-o previas/x.jpg]      um quadro, para olhar
    vox quadros VIDEO "T1,T2,..." [-o previas/folha.jpg]  folha de quadros
    vox rosto [--de S --ate S]      onde esta o rosto (caixa em fracao da tela)
    vox estilos                     estilos de legenda disponiveis
    vox modelos [NOME]              guias de estilo (cores, fontes, ritmo); com NOME, o guia inteiro
    vox motions                     catalogo de motion graphics do Remotion
    vox motion TIPO --props JSON -o assets/x.webm   renderiza um motion
    vox cenarios                    cenarios licenciados da biblioteca
    vox cenario ID                  copia o cenario para previas/ (para olhar)
    vox baixar URL --nome N --fonte F [--licenca L]   imagem -> assets/
    vox print URL                   print do titulo da noticia -> assets/
    vox resultados ARQ.json         mostra resultados de pesquisa como cards
    vox montar EDICAO.json [--previa]   renderiza a versao (final + sem legenda)
    vox voltar vN                   nova versao igual a vN (sem renderizar de novo)
    vox qc VIDEO [--duracao S]      confere o arquivo (codec, pretos, duracao)
    vox evento "texto"              conta na tela o que voce esta fazendo
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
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
    pj = projeto()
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
    for x in w:
        s, e = float(x["start"]), float(x["end"])
        if e < de or s > ate:
            continue
        t = str(x.get("text") or "").strip()
        if ant_fim is not None and s - ant_fim >= 0.45 and frase:
            linhas.append("[%6.2f-%6.2f] %s" % (ini, ant_fim, " ".join(frase)))
            frase, ini = [], None
        if ini is None:
            ini = s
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
    tempos = [float(x) for x in str(a.tempos).replace(";", ",").split(",") if x.strip()]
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


def c_motion(a):
    import motion_lib
    import remotion
    try:
        args = json.loads(a.props) if not os.path.exists(a.props) else json.loads(caminho(a.props, True).read_text(encoding="utf-8"))
    except ValueError as e:
        raise Erro("--props precisa ser JSON: %s" % e)
    pj = projeto()
    p = {"formato": pj.get("formato") or "9:16", "video": {"duracao": pj["duracao"]}, "tema": pj.get("tema") or {}}
    dur = float(args.pop("duracao", args.pop("segundos", 3.5)))
    args.setdefault("t0", 0.0)
    args.setdefault("t1", dur)
    if args.get("imagem") and not str(args["imagem"]).startswith("data:"):
        args["imagem"] = str(caminho(args["imagem"], True))
    props = motion_lib.validar(a.tipo, args, p)
    saida = caminho(a.saida)
    evento("passo", "renderizando %s no Remotion" % a.tipo)
    t0 = time.time()
    import cofre
    r = remotion.renderizar(a.tipo, props, saida, licenca=cofre.chave_remotion())
    json_props = saida.with_suffix(".props.json")
    json_props.write_text(json.dumps({"tipo": a.tipo, "props": props}, ensure_ascii=False, indent=1), encoding="utf-8")
    evento("motion", "%s pronto (%.0fs)" % (a.tipo, time.time() - t0), arquivo=rel(saida))
    print(json.dumps({"arquivo": rel(saida), "props": rel(json_props), "segundos": round(time.time() - t0, 1),
                      "cache": bool(r.get("cache")),
                      "como_usar": "WebM com alfa DO TAMANHO DA TELA, ja posicionado em props.x/props.y. No edicao.json: "
                                   "{\"tipo\":\"motion\",\"arquivo\":\"%s\",\"t0\":..,\"t1\":..} (tempos da fonte)" % rel(saida)},
                     ensure_ascii=False))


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
    s.add_argument("--palavras", action="store_true")
    s = sp.add_parser("silencios"); s.add_argument("--minimo", type=float, default=0.4)
    s = sp.add_parser("cortes"); s.add_argument("arquivo"); s.add_argument("--intensidade", default="normal")
    s = sp.add_parser("quadro"); s.add_argument("video"); s.add_argument("t", type=float); s.add_argument("-o", "--saida")
    s = sp.add_parser("quadros"); s.add_argument("video"); s.add_argument("tempos"); s.add_argument("-o", "--saida")
    s = sp.add_parser("rosto"); s.add_argument("--de", type=float); s.add_argument("--ate", type=float)
    sp.add_parser("estilos"); sp.add_parser("motions"); sp.add_parser("cenarios")
    s = sp.add_parser("modelos"); s.add_argument("nome", nargs="?")
    s = sp.add_parser("cenario"); s.add_argument("id")
    s = sp.add_parser("motion"); s.add_argument("tipo"); s.add_argument("--props", required=True)
    s.add_argument("-o", "--saida", required=True)
    s = sp.add_parser("baixar"); s.add_argument("url"); s.add_argument("--nome", required=True)
    s.add_argument("--fonte", default=""); s.add_argument("--licenca", default="")
    s = sp.add_parser("print"); s.add_argument("url"); s.add_argument("--largura", type=int, default=1200)
    s = sp.add_parser("resultados"); s.add_argument("arquivo")
    s = sp.add_parser("montar"); s.add_argument("arquivo"); s.add_argument("--previa", action="store_true")
    s = sp.add_parser("voltar"); s.add_argument("versao")
    s = sp.add_parser("qc"); s.add_argument("video"); s.add_argument("--duracao", type=float)
    s = sp.add_parser("evento"); s.add_argument("texto")
    a = ap.parse_args(argv)
    if not a.cmd or a.cmd == "ajuda":
        print(__doc__)
        return 0
    fn = globals()["c_" + a.cmd]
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
