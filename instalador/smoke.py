"""Teste de fumaca do VOX Videos instalado.

Faz pela API o que o cliente faz pela tela: importa um video, manda editar,
exporta, e confere o resultado. Serve aqui e no CI.

    python instalador\\smoke.py --app "D:\\Programas\\VOX Videos"

O video de teste e gerado na hora, com o AUDIO DEFASADO de proposito: e o
caso que ja quebrou este projeto duas vezes (o `.mov` de celular comeca o
audio em 0,18s) e o unico jeito de provar que a correcao de sincronia
continua de pe.
"""

from __future__ import annotations

import argparse
import os
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFASAGEM = 0.18        # segundos de atraso no audio, como num .mov de celular
DUR = 6.0


FALHAS = []


# console do Windows (cp1252): um caractere fora dele no erro de outro
# programa derrubava o proprio teste ao imprimir (1.2.3 #20)
try:
    sys.stdout.reconfigure(errors="replace")
except (AttributeError, ValueError):
    pass


def diz(texto: str, ok: bool | None = None) -> None:
    """Imprime e GUARDA a falha.

    A primeira versao imprimia [RUIM] e seguia, e no fim dizia "PASSOU".
    Num CI isso e pior do que nao ter teste: a esteira fica verde com o
    produto quebrado.
    """
    marca = "    " if ok is None else ("[ok]  " if ok else "[RUIM]")
    if ok is False:
        FALHAS.append(texto)
    print("  %s %s" % (marca, texto), flush=True)


def porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def pedir(url: str, dados=None, metodo=None, timeout=120):
    req = urllib.request.Request(url, method=metodo)
    corpo = None
    if dados is not None:
        corpo = json.dumps(dados).encode("utf-8")
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, corpo, timeout=timeout) as r:
        bruto = r.read()
        try:
            return r.status, json.loads(bruto)
        except ValueError:
            return r.status, bruto


def enviar_arquivo(url: str, caminho: Path, timeout=600):
    """multipart/form-data na mao: sem dependencia extra no runner."""
    limite = "----voxsmoke%d" % int(time.time())
    corpo = bytearray()
    corpo += ("--%s\r\n" % limite).encode()
    corpo += ('Content-Disposition: form-data; name="file"; filename="%s"\r\n'
              % caminho.name).encode("utf-8")
    corpo += b"Content-Type: video/mp4\r\n\r\n"
    corpo += caminho.read_bytes()
    corpo += ("\r\n--%s--\r\n" % limite).encode()
    req = urllib.request.Request(url, data=bytes(corpo), method="POST")
    req.add_header("Content-Type", "multipart/form-data; boundary=" + limite)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read())


def esperar_tarefa(base: str, tid: str, limite=1800) -> dict:
    fim = time.time() + limite
    ultimo = ""
    while time.time() < fim:
        _, t = pedir("%s/api/tarefas/%s" % (base, tid))
        estado = t.get("estado")
        etapa = ""
        try:
            etapa = t["etapas"][min(t.get("etapa", 0),
                                    len(t["etapas"]) - 1)]["nome"]
        except Exception:
            pass
        marca = "%s %.0f%% %s" % (estado, 100 * t.get("progresso", 0), etapa)
        if marca != ultimo:
            diz(marca)
            ultimo = marca
        if estado in ("ok", "concluida", "erro", "falhou"):
            return t
        time.sleep(5)
    return {"estado": "tempo esgotado"}


FALA = ("Hoje eu vou explicar o prazo do processo. "
        "São sete dias para apresentar o documento. "
        "Depois disso o pedido é arquivado.")


def gerar_fala(destino: Path) -> bool:
    """Gera fala com o sintetizador do proprio Windows (SAPI).

    O editor corta e legenda com base em FALA. Um tom de 600 Hz faz o
    Whisper devolver zero palavras e o teste falha por motivo errado --
    aconteceu aqui. O SAPI existe em qualquer Windows, inclusive nos
    runners do GitHub, e nao traz dependencia nova.
    """
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 0; "
        "$s.SetOutputToWaveFile('%s'); "
        "$s.Speak('%s'); "
        "$s.Dispose()" % (str(destino).replace("'", "''"),
                          FALA.replace("'", "''"))
    )
    # Caminho absoluto: o CI roda o smoke com o PATH quase vazio (so
    # system32), de proposito, e o powershell.exe mora em
    # System32\WindowsPowerShell1.0 -- "powershell" pelo nome dava
    # FileNotFoundError na execucao #6 da v1.0.5.
    raiz = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    powershell = raiz / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    r = subprocess.run([str(powershell), "-NoProfile", "-Command", ps],
                       capture_output=True, text=True)
    return r.returncode == 0 and destino.exists() and destino.stat().st_size > 1000


def gerar_video(ff: str, destino: Path) -> float:
    """Video com fala e audio ATRASADO: o caso que ja quebrou este projeto.

    Devolve a duracao real, que depende de quanto o sintetizador falou.
    """
    wav = destino.with_suffix(".fala.wav")
    if not gerar_fala(wav):
        raise RuntimeError("o sintetizador do Windows nao gerou a fala")

    dur_fala = float(subprocess.run(
        [ff.replace("ffmpeg.exe", "ffprobe.exe"), "-v", "error",
         "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
         str(wav)], capture_output=True, text=True).stdout.strip() or 0)
    total = round(dur_fala + DEFASAGEM + 0.4, 2)

    subprocess.run(
        [ff, "-y", "-v", "error",
         "-f", "lavfi", "-i",
         "testsrc2=size=1080x1920:rate=30:duration=%.2f" % total,
         "-i", str(wav),
         "-filter_complex",
         "[1:a]adelay=%d:all=1,aresample=48000,apad[a]" % int(DEFASAGEM * 1000),
         "-map", "0:v", "-map", "[a]",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-t", "%.2f" % total, str(destino)], check=True)
    wav.unlink(missing_ok=True)
    return total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True, type=Path,
                    help="pasta onde o VOX Videos esta instalado")
    ap.add_argument("--chave", default="", help="chave de licenca para exportar")
    ap.add_argument("--manter", action="store_true",
                    help="nao apagar o projeto de teste no fim")
    ap.add_argument("--remotion", action="store_true",
                    help="tambem: ativar o Remotion (download real), renderizar um "
                         "titulo, exportar com ele e desativar")
    a = ap.parse_args()

    app = a.app.resolve()
    py = app / "_python" / "python.exe"
    ff = app / "_ffmpeg" / "bin" / "ffmpeg.exe"
    ffp = app / "_ffmpeg" / "bin" / "ffprobe.exe"
    for n, p in (("python", py), ("ffmpeg", ff), ("vox.pyw", app / "vox.pyw")):
        if not p.exists():
            diz("falta %s em %s" % (n, p), False)
            return 1
    diz("instalacao encontrada em %s" % app, True)

    # --- sobe o backend como o app sobe ---
    porta = porta_livre()
    base = "http://127.0.0.1:%d" % porta
    env_py = subprocess.Popen(
        [str(py), "-c",
         "import sys,os;"
         "sys.path.insert(0,r'%s');sys.path.insert(0,r'%s');"
         "os.chdir(r'%s');"
         "import uvicorn;from app import app as a;"
         "uvicorn.run(a,host='127.0.0.1',port=%d,log_level='warning')"
         % (app / "backend", app / "motor", app, porta)],
        cwd=str(app),
        # a chave de teste do CI nao existe no site de vendas: aponta a
        # validacao online para um endereco morto, e a ativacao entra como
        # "pendente" (o caminho sem internet), sem depender do site no ar
        env={**os.environ,
             "VOX_SITE_URL": os.environ.get("VOX_SITE_URL") or "http://127.0.0.1:9"})
    try:
        fim = time.time() + 90
        vivo = False
        while time.time() < fim:
            try:
                with socket.create_connection(("127.0.0.1", porta), timeout=1):
                    vivo = True
                    break
            except OSError:
                time.sleep(0.5)
        if not vivo:
            diz("o backend nao subiu em 90s", False)
            return 1
        diz("backend no ar na porta %d" % porta, True)

        # --- importa ---
        tmp = Path(app).parent / "_smoke_tmp"
        tmp.mkdir(exist_ok=True)
        video = tmp / "teste.mp4"
        dur_real = gerar_video(str(ff), video)
        diz("video de teste: %.1fs com fala, audio atrasado %.0fms"
            % (dur_real, DEFASAGEM * 1000), True)

        st, proj = enviar_arquivo(base + "/api/projetos", video)
        pid = proj["id"]
        diz("importado: projeto %s (HTTP %d)" % (pid, st), st == 200)

        # --- Remotion e OBRIGATORIO para a edicao automatica (decisao da
        # cliente, Etapa 4): numa instalacao limpa o /auto recusa com 409 e
        # o motivo. So depois de ativar e que a edicao automatica roda.
        try:
            pedir("%s/api/projetos/%s/auto" % (base, pid), {}, metodo="POST")
            diz("sem Remotion a edicao automatica deveria recusar (409) e nao recusou", False)
            return 1
        except urllib.error.HTTPError as ex:
            motivo = ""
            try:
                motivo = json.loads(ex.read().decode("utf-8", "replace")).get("detail", "")
            except Exception:
                pass
            diz("sem Remotion a edicao automatica recusa (HTTP %d): %s" % (ex.code, str(motivo)[:70]),
                ex.code == 409 and "Remotion" in str(motivo))

        remotion_ok = False
        # --- motion graphics (Remotion): instala ANTES da edicao automatica ---
        if a.remotion:
            # O instalador NAO traz o Remotion. Aqui se prova o caminho
            # inteiro que o cliente percorre: sem ativar nada existe; ativar
            # baixa e instala (download real, ~220 MB, podado para ~450 MB).
            _, e = pedir(base + "/api/remotion/estado")
            diz("Remotion antes de ativar: pronto=%s faltam=%s" % (e["pronto"], e["faltam"]),
                e["pronto"] is False and "node" in e["faltam"])
            # o chat "Rapido" saiu com o agente independente: quem diz se o
            # motion existe e o catalogo da biblioteca
            _, cat = pedir(base + "/api/motion/tipos")
            diz("sem Remotion, a biblioteca de motion diz indisponivel",
                cat.get("disponivel") is False)
            try:
                pedir(base + "/api/remotion/ativar", {"aceito": False}, metodo="POST")
                diz("ativar sem aceite foi aceito (nao devia)", False)
            except urllib.error.HTTPError as ex:
                diz("ativar sem aceite e recusado (HTTP %d)" % ex.code, ex.code == 400)
            st, t = pedir(base + "/api/remotion/ativar", {"aceito": True}, metodo="POST")
            t0 = time.time()
            r = esperar_tarefa(base, t["id"], limite=1800)
            diz("instalacao do Remotion: %s em %.0fs (%s)"
                % (r.get("estado"), time.time() - t0,
                   (r.get("resultado") or {}).get("tamanho_mb", "?") if r.get("estado") == "ok" else r.get("erro")),
                r.get("estado") == "ok")
            if r.get("estado") == "ok":
                _, e = pedir(base + "/api/remotion/estado")
                diz("Remotion pronto (Node %s)" % e.get("node"), e["pronto"] is True)
                remotion_ok = bool(e["pronto"])

        # --- edita: legenda e um elemento ---
        if remotion_ok:
            st, t = pedir("%s/api/projetos/%s/auto" % (base, pid), {},
                          metodo="POST")
            r = esperar_tarefa(base, t["id"])
            if r.get("estado") not in ("ok", "concluida"):
                diz("a edicao automatica falhou: %s" % r.get("erro"), False)
                return 1
            diz("edicao automatica concluida (com Remotion)", True)
        else:
            # sem --remotion (ou instalacao falhou): a legenda entra a mao,
            # como a pessoa faria pela aba Legenda; o resto do teste segue
            pedir("%s/api/projetos/%s" % (base, pid),
                  {"legenda": {"estilo": "01-reels-impacto", "ajustes": {}, "ativa": True}}, metodo="PATCH")
            diz("edicao automatica pulada (sem Remotion); legenda aplicada a mao", True)

        _, p = pedir("%s/api/projetos/%s" % (base, pid))
        # ESQUEMA DO ELEMENTO. As chaves sao `icone`, `t0` e `t1` -- e o que
        # a interface grava e o que app.py e grafo.py leem (veja
        # elementos.ELEMENTO_PADRAO). Ate 09/10/2026 este teste mandava
        # `nome`, `inicio` e `fim`: o elemento era descartado em silencio na
        # exportacao e o smoke dizia "[ok] elemento aplicado" porque so
        # conferia o HTTP do PATCH. Um elemento que nao entra no video
        # passava batido pelo CI -- foi exatamente o defeito que a cliente
        # relatou. Agora o esquema esta certo e o resultado e conferido
        # abaixo, no arquivo.
        p["elementos"] = [{"id": "e1", "icone": "calendar", "t0": 1.0,
                           "t1": 4.0, "x": 0.5, "y": 0.25, "tamanho": 120,
                           "cor": "FFE600"}]
        p["formato"] = "16:9"
        # Sem remover silencio: o teste mede SINCRONIA, e cortar silencio
        # desloca o inicio do som de proposito. Com o corte ligado o som
        # comecava em 292ms contra os 180ms da entrada, e o teste acusava
        # um erro que era dele, nao do app.
        p.setdefault("auto", {})["remover_silencios"] = False
        # ...e tambem zera os cortes: desde 09/10/2026 o "Fazer tudo" APLICA
        # o corte em vez de so medi-lo, entao desligar o flag sozinho nao
        # basta -- a exportacao prefere `cortes` ao silencio remedido. Sem
        # isto o teste de sincronia voltaria a medir um arquivo cortado.
        p["cortes"] = []
        pedir("%s/api/projetos/%s" % (base, pid), p, metodo="PATCH")
        _, p = pedir("%s/api/projetos/%s" % (base, pid))
        el = (p.get("elementos") or [{}])[0]
        diz("elemento gravado com icone=%s t0=%s t1=%s"
            % (el.get("icone"), el.get("t0"), el.get("t1")),
            el.get("icone") == "calendar" and el.get("t0") == 1.0)
        diz("formato 16:9 aplicado", p.get("formato") == "16:9")

        # --- motion graphics (Remotion): um titulo entra na fila e sai renderizado ---
        if a.remotion and remotion_ok:
            _, cat = pedir(base + "/api/motion/tipos")
            diz("com Remotion, a biblioteca de motion fica disponivel", cat.get("disponivel") is True)
            st, m = pedir(base + "/api/projetos/%s/motion" % pid,
                          {"tipo": "titulo", "texto": "TESTE DE FUMACA", "subtexto": "VOX",
                           "t0": 0.5, "t1": 3.5, "entrada": "pop"}, metodo="POST")
            diz("titulo entrou na fila: %s" % m.get("resumo"), st == 200)
            t0 = time.time()
            fim_fila = time.time() + 600
            estado_m = None
            while time.time() < fim_fila:
                _, lista = pedir(base + "/api/projetos/%s/motion" % pid)
                estado_m = (lista["motion"] or [{}])[-1]
                if estado_m.get("estado") in ("ok", "falhou"):
                    break
                time.sleep(2)
            diz("render do titulo de 3 s: %s em %.0fs %s"
                % (estado_m.get("estado"), time.time() - t0, estado_m.get("erro") or ""),
                estado_m.get("estado") == "ok")
            _, p = pedir("%s/api/projetos/%s" % (base, pid))
            arq = (p.get("motion") or [{}])[-1].get("arquivo")
            diz("webm do motion gravado no projeto: %s" % arq, bool(arq))


        # --- exporta ---
        if a.chave:
            st, _ = pedir(base + "/api/licenca", {"chave": a.chave},
                          metodo="POST")
            diz("licenca ativada (HTTP %d)" % st, st == 200)
        try:
            st, t = pedir("%s/api/projetos/%s/exportar" % (base, pid), {},
                          metodo="POST")
        except urllib.error.HTTPError as e:
            if e.code == 402:
                diz("exportacao bloqueada por licenca (HTTP 402) -- "
                    "passe --chave para testar o render", False)
                return 2
            raise
        r = esperar_tarefa(base, t["id"])
        if r.get("estado") not in ("ok", "concluida"):
            diz("a exportacao falhou: %s" % r.get("erro"), False)
            return 1

        # --- confere o arquivo gerado ---
        # Pergunta ao PROPRIO app onde ele guarda as coisas, em vez de
        # adivinhar o caminho: o layout ja mudou uma vez (de %APPDATA% para
        # uma base unica no disco escolhido) e o teste quebrou junto.
        import importlib.util
        esp = importlib.util.spec_from_file_location(
            "locais_app", Path(app) / "motor" / "locais.py")
        locais_app = importlib.util.module_from_spec(esp)
        esp.loader.exec_module(locais_app)
        raiz_proj = Path(locais_app.PROJETOS)
        # O que se garante: projetos FORA da pasta do programa (o
        # desinstalador nao pode leva-los) e exatamente onde o app foi
        # mandado guardar (VOX_DIR_BASE, quando definido). "Nunca no C:" era
        # a escolha de uma instalacao especifica, nao uma regra do produto:
        # numa maquina limpa, sem pasta escolhida, a base cai na pasta do
        # usuario, que e no C:, e isso e correto.
        fora_do_programa = Path(app).resolve() not in raiz_proj.resolve().parents
        base_pedida = os.environ.get("VOX_DIR_BASE")
        onde_mandaram = (not base_pedida
                         or raiz_proj.resolve().parent == Path(base_pedida).resolve())
        diz("pasta de projetos: %s" % raiz_proj, fora_do_programa and onde_mandaram)
        render = raiz_proj / pid / "renders" / "final.mp4"
        if not render.exists():
            diz("o arquivo exportado nao existe: %s" % render, False)
            return 1
        mb = render.stat().st_size / 1048576
        diz("exportado: %s (%.1f MB)" % (render.name, mb), mb > 0.05)

        def sondar(campos, stream=None):
            cmd = [str(ffp), "-v", "error"]
            if stream:
                cmd += ["-select_streams", stream]
            cmd += ["-show_entries", campos, "-of", "default=nw=1:nk=1",
                    str(render)]
            return subprocess.run(cmd, capture_output=True,
                                  text=True).stdout.split()

        dur = float((sondar("format=duration") or ["0"])[0])
        v = sondar("stream=width,height", "v:0")
        larg, alt = (int(v[0]), int(v[1])) if len(v) > 1 else (0, 0)
        diz("duracao: %.2fs (entrada tinha %.2fs)" % (dur, dur_real),
            dur > 1.0 and dur <= dur_real + 1.0)
        diz("dimensao: %dx%d (16:9 pedido)" % (larg, alt),
            larg > alt)                       # 16:9 = deitado

        # --- o elemento cabe dentro do arquivo? ---
        # A falha que este teste nao via: o elemento e guardado em tempo da
        # FONTE e o arquivo exportado e mais curto (corte de silencio). Se a
        # janela do elemento cair depois do fim, ele simplesmente nao entra.
        # Aqui o corte esta desligado, entao o arquivo tem a duracao da
        # fonte e a janela TEM de caber -- se um dia nao couber, alguem
        # mexeu no mapa de tempo. Ver testes/test_elementos_no_video.py.
        _, p = pedir("%s/api/projetos/%s" % (base, pid))
        el = (p.get("elementos") or [{}])[0]
        diz("elemento sobreviveu ao render: icone=%s janela %s-%ss num "
            "arquivo de %.2fs" % (el.get("icone"), el.get("t0"), el.get("t1"),
                                  dur),
            bool(el.get("icone")) and el.get("t1") is not None
            and float(el["t1"]) <= dur + 0.5)

        # --- sincronia ---
        # Comparar o render com a DEFASAGEM NOMINAL da entrada nao serve:
        # o limiar de deteccao, o loudnorm e o atraso de codificacao do AAC
        # deslocam o inicio aparente do som. Media em 09/10/2026: 292ms no
        # render contra 180ms nominais -- e o mesmo deslocamento aparece na
        # ENTRADA, medida do mesmo jeito.
        #
        # A regua certa e a propria entrada, medida com o mesmo criterio.
        # O que o teste tem de provar e que a exportacao NAO move o som,
        # nao que ela conserta o limiar de um detector.
        def inicio_do_som(arq: Path, limiar: float = 0.02) -> float | None:
            bruto = subprocess.run(
                [str(ff), "-v", "error", "-i", str(arq), "-ac", "1",
                 "-ar", "48000", "-t", "2.0", "-f", "f32le", "-"],
                capture_output=True).stdout
            import array
            am = array.array("f")
            am.frombytes(bruto[:len(bruto) // 4 * 4])
            for i, x in enumerate(am):
                if abs(x) > limiar:
                    return i / 48000.0
            return None

        t_ent = inicio_do_som(video)
        t_sai = inicio_do_som(render)
        if t_ent is None or t_sai is None:
            diz("nao achei o som (entrada=%s saida=%s)" % (t_ent, t_sai), False)
        else:
            desloc = abs(t_sai - t_ent) * 1000
            diz("som: entrada %.0fms, saida %.0fms, deslocamento %.0fms"
                % (t_ent * 1000, t_sai * 1000, desloc), desloc < 40)

        if a.remotion:
            _, tar = pedir("%s/api/tarefas/%s" % (base, t["id"]))
            avisos = (tar.get("resultado") or {}).get("avisos") or []
            diz("exportacao com o motion incluido (avisos: %s)" % (avisos or "nenhum"),
                not avisos)
            st, e = pedir(base + "/api/remotion", metodo="DELETE")
            diz("Remotion desativado e removido: removido=%s pronto=%s"
                % (e.get("removido"), e.get("pronto")),
                e.get("removido") is True and e.get("pronto") is False)
            _, cat = pedir(base + "/api/motion/tipos")
            diz("depois de remover, a biblioteca de motion volta a indisponivel",
                cat.get("disponivel") is False)

        if not a.manter:
            import shutil
            shutil.rmtree(raiz_proj / pid, ignore_errors=True)
            shutil.rmtree(tmp, ignore_errors=True)
            diz("projeto de teste removido", True)

        print()
        if FALHAS:
            print("  -> teste de fumaca FALHOU em %d ponto(s):" % len(FALHAS))
            for f in FALHAS:
                print("     - " + f)
            return 1
        print("  -> teste de fumaca PASSOU")
        return 0
    finally:
        env_py.terminate()


if __name__ == "__main__":
    sys.exit(main())
