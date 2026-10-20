"""Microfone na janela do VOX (pedido por audio no Editar com IA).

A janela e um WebView2. Sem tratar o pedido de permissao, ele abre uma
pergunta e o getUserMedia fica parado esperando (medido em 20/10/2026: 12 s
sem resposta). Aqui o VOX libera o MICROFONE -- e so ele -- para a propria
tela (http://127.0.0.1:<porta>); qualquer outra pagina ou permissao segue o
padrao do WebView2. A gravacao so comeca quando a pessoa clica no botao do
microfone, e o Windows mostra o icone de microfone em uso.
"""

from __future__ import annotations

import logging

LOG = logging.getLogger("vox")


def eh_nossa_tela(uri: str) -> bool:
    return str(uri or "").startswith(("http://127.0.0.1:", "http://localhost:"))


def liberar_na_janela() -> bool:
    """Chamar ANTES do webview.start(). False = nao deu (segue sem ditado)."""
    try:
        from webview.platforms import edgechromium as ec
    except Exception as e:  # noqa: BLE001 - sem WebView2/pythonnet: o resto do app segue
        LOG.info("microfone: sem edgechromium (%s)", type(e).__name__)
        return False
    if getattr(ec.EdgeChrome, "_vox_microfone", False):
        return True
    original = ec.EdgeChrome.on_webview_ready

    def pronto(self, sender, args):
        original(self, sender, args)
        try:
            from Microsoft.Web.WebView2.Core import (CoreWebView2PermissionKind,
                                                     CoreWebView2PermissionState)

            def pedido(_s, a):
                if a.PermissionKind == CoreWebView2PermissionKind.Microphone and eh_nossa_tela(a.Uri):
                    a.State = CoreWebView2PermissionState.Allow

            self._vox_pedido_permissao = pedido        # referencia viva (o .NET guarda so o delegate)
            self.webview.CoreWebView2.PermissionRequested += pedido
        except Exception as e:  # noqa: BLE001
            LOG.warning("microfone: nao liguei a permissao (%s: %s)", type(e).__name__, e)

    ec.EdgeChrome.on_webview_ready = pronto
    ec.EdgeChrome._vox_microfone = True
    return True
