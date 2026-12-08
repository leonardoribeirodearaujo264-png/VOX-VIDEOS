"""VOX Videos -- janela do aplicativo.

Rodar com pythonw.exe (sem console):

    _python\\pythonw.exe vox.pyw

O que este arquivo resolve, e que o atalho antigo nao resolvia:

- Nao abre terminal. O `.pyw` com `pythonw.exe` nao cria console, e o
  uvicorn sobe numa thread deste mesmo processo, nao num `cmd` separado.
- Nao abre o navegador do cliente. A interface aparece numa janela propria,
  via WebView2, e parece um programa em vez de um site.
- Nao disputa a porta 8000. Ele pede uma porta livre ao sistema, entao duas
  copias abertas nao brigam e um servidor alheio na 8000 nao atrapalha.
- Fechar a janela derruba o backend. Antes o `cmd` minimizado continuava
  rodando depois de o cliente fechar a aba, segurando o arquivo de video e
  consumindo CPU.
- Se o backend nao subir, mostra o motivo em portugues com um botao que
  copia o diagnostico, em vez de uma janela branca sem explicacao.
"""

from __future__ import annotations

import ctypes
import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "backend"))
sys.path.insert(0, str(RAIZ / "motor"))
os.chdir(RAIZ)

TITULO = "VOX Videos"
LARG, ALT = 1400, 900
LARG_MIN, ALT_MIN = 1280, 720
ESPERA_BACKEND = 40.0     # segundos ate desistir de esperar o servidor


# ------------------------------------------------------------------ porta ---
def porta_livre() -> int:
    """Pede uma porta ao sistema em vez de torcer para a 8000 estar livre.

    Porta 0 faz o sistema escolher uma que esta de fato disponivel; lemos
    qual foi e fechamos. Ha uma janela minuscula entre fechar e o uvicorn
    abrir, mas e muito menor que o risco de fixar 8000 numa maquina onde o
    cliente ja tem outra coisa ali.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def responde(porta: int, prazo: float) -> bool:
    fim = time.time() + prazo
    while time.time() < fim:
        if _erro_backend:
            return False
        try:
            with socket.create_connection(("127.0.0.1", porta), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.15)
    return False


# ---------------------------------------------------------------- backend ---
_erro_backend: str = ""
_servidor = None


def subir_backend(porta: int) -> None:
    global _erro_backend, _servidor
    try:
        import uvicorn
        from app import app as aplicacao
        config = uvicorn.Config(aplicacao, host="127.0.0.1", port=porta,
                                log_level="warning", access_log=False)
        _servidor = uvicorn.Server(config)
        _servidor.run()
    except BaseException:
        _erro_backend = traceback.format_exc()


def parar_backend() -> None:
    """Pede ao uvicorn para sair quando a janela fecha.

    `should_exit` faz o laco do servidor terminar sozinho; sem isto o
    processo ficaria vivo sem janela nenhuma, invisivel para o cliente.
    """
    if _servidor is not None:
        _servidor.should_exit = True


# -------------------------------------------------------------- diagnostico ---
def copiar_texto(txt: str) -> bool:
    """Poe texto na area de transferencia pela API do Windows.

    Sem depender do `navigator.clipboard` do WebView: numa pagina servida de
    string ele nao esta em contexto seguro e falha calado, que e justamente
    o que nao se quer numa tela de erro.
    """
    CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    # Sem declarar os tipos, o ctypes assume retorno `int` de 32 bits: num
    # Python de 64 bits o HANDLE do GlobalAlloc chega truncado, o
    # SetClipboardData recebe lixo e a copia falha calada. Foi exatamente o
    # que aconteceu no primeiro teste.
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.SetClipboardData.restype = ctypes.c_void_p
    u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u32.OpenClipboard.argtypes = [ctypes.c_void_p]

    dados = txt.encode("utf-16-le") + b"\x00\x00"
    try:
        if not u32.OpenClipboard(None):
            return False
        try:
            u32.EmptyClipboard()
            h = k32.GlobalAlloc(GMEM_MOVEABLE, len(dados))
            if not h:
                return False
            p = k32.GlobalLock(h)
            if not p:
                return False
            ctypes.memmove(p, dados, len(dados))
            k32.GlobalUnlock(h)
            # Depois do SetClipboardData o bloco pertence ao sistema: nao
            # liberar aqui, sob pena de a area de transferencia ler memoria
            # ja devolvida.
            return bool(u32.SetClipboardData(CF_UNICODETEXT, h))
        finally:
            u32.CloseClipboard()
    except Exception:
        return False


def diagnostico(detalhe: str) -> str:
    """O texto que o cliente copia e manda para o suporte.

    Traz as pastas e o fim do log porque, sem console, o log em arquivo e o
    unico rastro de uma falha na maquina dele.
    """
    import platform
    linhas = [
        "VOX Videos -- diagnostico",
        "data      : %s" % time.strftime("%d/%m/%Y %H:%M:%S"),
        "sistema   : %s %s" % (platform.system(), platform.release()),
        "python    : %s" % sys.version.split()[0],
        "programa  : %s" % RAIZ,
    ]
    fim_log = ""
    try:
        import locais
        import diario
        for rot, cam in (("projetos", locais.PROJETOS),
                         ("dados", locais.DADOS),
                         ("cache", locais.CACHE),
                         ("log", locais.LOG)):
            linhas.append("%-10s: %s" % (rot, cam))
        fim_log = diario.ler_fim(40)
    except Exception as e:
        linhas.append("pastas   : nao deu para ler (%s)" % e)

    linhas += ["", detalhe.strip() or "(sem detalhe)"]
    if fim_log:
        linhas += ["", "--- fim do log ---", fim_log]
    return "\n".join(linhas)


class Ponte:
    """O que a tela de erro pode chamar do lado Python."""

    def __init__(self, texto: str):
        self.texto = texto

    def copiar(self) -> bool:
        return copiar_texto(self.texto)

    def fechar(self) -> None:
        import webview
        for j in webview.windows:
            j.destroy()


TELA_ERRO = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>VOX Videos</title>
<style>
 :root{color-scheme:dark}
 *{box-sizing:border-box}
 body{background:#0d0d12;color:#e8e8ef;margin:0;min-height:100vh;
      font:15px/1.65 "Segoe UI",system-ui,sans-serif;
      display:grid;place-items:center;padding:32px}
 .c{max-width:620px}
 h1{font-size:21px;margin:0 0 6px}
 p{color:#a4a4b4;margin:0 0 14px}
 pre{background:#15151d;border:1px solid #26262f;border-radius:10px;
     padding:12px 14px;font:12px/1.5 Consolas,monospace;color:#c8c8d4;
     max-height:240px;overflow:auto;white-space:pre-wrap}
 .b{display:flex;gap:10px;margin-top:18px}
 button{font:600 14px "Segoe UI",system-ui,sans-serif;border-radius:9px;
        padding:10px 18px;border:1px solid #2e2e3a;background:#1c1c25;
        color:#e8e8ef;cursor:pointer}
 button.p{background:#1f7a52;border-color:#1f7a52}
 button:hover{filter:brightness(1.15)}
 #ok{color:#4ade80;margin-left:4px;opacity:0;transition:opacity .2s}
</style>
<div class="c">
 <h1>O VOX Videos não conseguiu abrir</h1>
 <p>O motor do editor não subiu nesta máquina. O texto abaixo diz o
    motivo &mdash; copie e mande para o suporte.</p>
 <pre id="d">__DETALHE__</pre>
 <div class="b">
  <button class="p" onclick="copiar()">Copiar diagnóstico</button>
  <button onclick="pywebview.api.fechar()">Fechar</button>
  <span id="ok">copiado</span>
 </div>
</div>
<script>
async function copiar(){
  const r = await pywebview.api.copiar();
  const ok = document.getElementById('ok');
  ok.textContent = r ? 'copiado' : 'não deu para copiar';
  ok.style.opacity = 1;
  setTimeout(() => ok.style.opacity = 0, 2200);
}
</script></html>"""


# ------------------------------------------------------- instancia unica ---
_MUTEX = "Global\\VOXVideos_InstanciaUnica_v1"
_mutex_handle = None


def ja_rodando() -> bool:
    """Ja ha uma copia aberta? Segura o mutex se nao houver.

    Sem isto, clicar duas vezes no atalho sobe dois backends, dois
    processos de render disputando os mesmos arquivos do projeto, e o
    cliente vendo duas janelas iguais sem entender qual vale.

    O handle fica guardado numa global de proposito: se o objeto fosse
    coletado, o Windows liberaria o mutex e a protecao sumiria no meio da
    execucao.
    """
    global _mutex_handle
    ERROR_ALREADY_EXISTS = 183
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool,
                                 ctypes.c_wchar_p]
    _mutex_handle = k32.CreateMutexW(None, False, _MUTEX)
    return ctypes.get_last_error() == ERROR_ALREADY_EXISTS


def trazer_para_frente(titulo: str = TITULO) -> bool:
    """Acha a janela da copia que ja estava aberta e a poe na frente."""
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.FindWindowW.restype = ctypes.c_void_p
    u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    h = u32.FindWindowW(None, titulo)
    if not h:
        return False
    SW_RESTORE = 9
    u32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    u32.ShowWindow(h, SW_RESTORE)
    u32.SetForegroundWindow(h)
    return True


# ------------------------------------------------------------- WebView2 ---
_CLIENTE_WV2 = r"SOFTWARE\Microsoft\EdgeUpdate\Clients" \
               r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def tem_webview2() -> bool:
    """O runtime do WebView2 existe nesta maquina?

    Ele vem junto com o Edge em Windows 10 e 11 atualizados, mas nao esta
    garantido: uma imagem corporativa antiga ou um LTSC podem nao te-lo. Em
    vez de abrir uma janela branca sem explicacao, o app detecta e cai para
    o navegador padrao.
    """
    if sys.platform != "win32":
        return True
    import winreg
    for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for vista in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(raiz, _CLIENTE_WV2, 0,
                                    winreg.KEY_READ | vista) as k:
                    v, _ = winreg.QueryValueEx(k, "pv")
                    if v and v != "0.0.0.0":
                        return True
            except OSError:
                continue
    return False


def abrir_no_navegador(porta: int) -> int:
    """Plano B: sem WebView2, o editor abre no navegador padrao.

    A caixa de mensagem nao e enfeite: ela e o que mantem o processo vivo e
    da ao cliente um jeito obvio de encerrar o backend. Sem janela nenhuma,
    o servidor ficaria rodando invisivel depois que ele fechasse a aba.
    """
    import webbrowser
    url = "http://127.0.0.1:%d" % porta
    webbrowser.open(url)
    ctypes.windll.user32.MessageBoxW(
        None,
        "O seu Windows não tem o componente de janela (WebView2), então o "
        "VOX Videos abriu no seu navegador.\n\n"
        "Endereço: %s\n\n"
        "Tudo funciona igual. Quando terminar, clique em OK aqui para "
        "encerrar o programa." % url,
        TITULO, 0x40)          # MB_ICONINFORMATION
    parar_backend()
    return 0


# ------------------------------------------- primeira abertura: a pasta ---
def _pedir_pasta(inicial: Path) -> Path | None:
    """Abre o seletor de pasta do proprio Windows. None se cancelar."""
    import ctypes.wintypes as w
    BIF_RETURNONLYFSDIRS = 0x0001
    BIF_NEWDIALOGSTYLE = 0x0040
    MAX_PATH = 260
    sh = ctypes.WinDLL("shell32", use_last_error=True)
    ole = ctypes.WinDLL("ole32", use_last_error=True)

    class BROWSEINFO(ctypes.Structure):
        _fields_ = [("hwndOwner", ctypes.c_void_p),
                    ("pidlRoot", ctypes.c_void_p),
                    ("pszDisplayName", ctypes.c_wchar_p),
                    ("lpszTitle", ctypes.c_wchar_p),
                    ("ulFlags", ctypes.c_uint),
                    ("lpfn", ctypes.c_void_p),
                    ("lParam", ctypes.c_void_p),
                    ("iImage", ctypes.c_int)]

    PROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint,
                              ctypes.c_void_p, ctypes.c_void_p)
    BFFM_INITIALIZED, BFFM_SETSELECTIONW = 1, 0x0467

    def _aviso(hwnd, msg, lp, data):
        # Sem isto o seletor abre em "Este computador" e o cliente tem de
        # navegar ate a pasta sozinho.
        if msg == BFFM_INITIALIZED:
            ctypes.windll.user32.SendMessageW(
                hwnd, BFFM_SETSELECTIONW, 1, ctypes.c_wchar_p(str(inicial)))
        return 0

    cb = PROC(_aviso)
    nome = ctypes.create_unicode_buffer(MAX_PATH)
    bi = BROWSEINFO()
    bi.hwndOwner = None
    bi.pszDisplayName = ctypes.cast(nome, ctypes.c_wchar_p)
    bi.lpszTitle = "Onde o VOX Videos deve guardar os seus projetos?"
    bi.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE
    bi.lpfn = ctypes.cast(cb, ctypes.c_void_p)

    sh.SHBrowseForFolderW.restype = ctypes.c_void_p
    sh.SHBrowseForFolderW.argtypes = [ctypes.POINTER(BROWSEINFO)]
    pidl = sh.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        return None
    try:
        buf = ctypes.create_unicode_buffer(MAX_PATH)
        sh.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, w.LPWSTR]
        if not sh.SHGetPathFromIDListW(ctypes.c_void_p(pidl), buf):
            return None
        return Path(buf.value)
    finally:
        ole.CoTaskMemFree(ctypes.c_void_p(pidl))


def escolher_base() -> Path | None:
    """Pergunta onde guardar TUDO, uma vez, na primeira abertura.

    A sugestao fica FORA do OneDrive de proposito. Nesta maquina a pasta
    Documentos esta redirecionada para dentro dele; deixar os projetos ali
    faria cada exportacao de dezenas de MB virar upload, sem o cliente ter
    pedido nada. Ele pode escolher o OneDrive, mas escolhendo.
    """
    import locais
    u32 = ctypes.windll.user32
    sugestao = locais.sugestao_base()

    r = u32.MessageBoxW(
        None,
        "Onde o VOX Videos deve guardar os seus projetos?\n\n"
        "Sugestão:\n%s\n\n"
        "Sim — usar essa pasta\n"
        "Não — escolher outra" % sugestao,
        TITULO, 0x04 | 0x20)              # MB_YESNO | MB_ICONQUESTION
    escolhida = sugestao if r == 6 else _pedir_pasta(sugestao.parent)
    if escolhida is None:
        return None

    if locais.dentro_do_onedrive(escolhida):
        r = u32.MessageBoxW(
            None,
            "A pasta que você escolheu fica dentro do OneDrive:\n\n%s\n\n"
            "Vídeos são arquivos grandes, e aqui ficam também as prévias "
            "e miniaturas. Tudo isso vai ser "
            "enviado para a nuvem e pode encher o seu espaço.\n\n"
            "Sim — usar assim mesmo\n"
            "Não — escolher outra pasta" % escolhida,
            TITULO, 0x04 | 0x30)          # MB_YESNO | MB_ICONWARNING
        if r != 6:
            return escolher_base()
    return escolhida


# -------------------------------------------------------------------- main ---
def main() -> int:
    import webview

    # Uma copia ja aberta: trazer a janela dela para a frente e sair, em
    # vez de subir um segundo backend.
    if ja_rodando():
        trazer_para_frente()
        return 0

    # Primeira abertura: perguntar onde guardar, ANTES de subir o backend.
    # Depois que ele sobe, a migracao ja quer saber para onde copiar.
    import locais
    if not locais.configurado():
        escolhida = escolher_base()
        if escolhida is None:
            return 0          # cancelou: nao abre, nao grava nada
        locais.definir_base(escolhida)

    porta = porta_livre()
    t = threading.Thread(target=subir_backend, args=(porta,), daemon=True)
    t.start()

    if responde(porta, ESPERA_BACKEND):
        if not tem_webview2():
            return abrir_no_navegador(porta)
        janela = webview.create_window(
            TITULO, "http://127.0.0.1:%d" % porta,
            width=LARG, height=ALT,
            min_size=(LARG_MIN, ALT_MIN), background_color="#0d0d12")
        janela.events.closing += lambda: parar_backend()
        # pedido por audio: libera SO o microfone para a tela do VOX (sem
        # isto o WebView2 pergunta e a gravacao fica parada esperando)
        try:
            import microfone
            microfone.liberar_na_janela()
        except Exception:  # noqa: BLE001 - sem microfone o resto do app segue
            pass
        webview.start()
        parar_backend()
        return 0

    detalhe = _erro_backend or (
        "O servidor não respondeu na porta %d em %.0f segundos.\n"
        "Nenhum erro foi registrado, o que costuma significar que algo "
        "externo bloqueou a porta: antivírus ou firewall."
        % (porta, ESPERA_BACKEND))
    texto = diagnostico(detalhe)
    html = TELA_ERRO.replace(
        "__DETALHE__",
        detalhe.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    webview.create_window(TITULO, html=html, width=760, height=560,
                          background_color="#0d0d12", js_api=Ponte(texto))
    webview.start()
    return 1


if __name__ == "__main__":
    sys.exit(main())
