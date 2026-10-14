"""Gera o par de chaves Ed25519 da ativacao por e-mail. Rode UMA vez:

    _python\\python.exe _ferramentas\\gerar_chave_ativacao.py

* PRIVADA: vai para um arquivo FORA do repositorio (padrao
  D:\\VOX-segredos\\ativacao-chave-privada.txt) e para a area de
  transferencia, para colar no segredo LICENCA_CHAVE_PRIVADA do Supabase.
  Nunca aparece na tela.
* PUBLICA: vai para backend/ativacao_chave_publica.txt (essa pode ir para o
  repositorio e para o instalador: so serve para CONFERIR licencas).

Gerar de novo invalida todas as licencas por e-mail ja emitidas (o app pede
o codigo de novo na proxima checagem). Por isso, se a privada ja existe, o
script para; use --substituir de proposito.
"""

from __future__ import annotations

import argparse
import base64
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

RAIZ = Path(__file__).resolve().parent.parent
PUBLICA = RAIZ / "backend" / "ativacao_chave_publica.txt"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--privada", default=r"D:\VOX-segredos\ativacao-chave-privada.txt")
    ap.add_argument("--substituir", action="store_true")
    a = ap.parse_args()
    arq = Path(a.privada)
    if RAIZ in arq.resolve().parents:
        print("A chave privada não pode ficar dentro do repositório.", file=sys.stderr)
        return 2
    if arq.exists() and not a.substituir:
        print(f"Já existe {arq}. Gerar de novo invalida as licenças já emitidas; "
              "use --substituir se for isso mesmo.", file=sys.stderr)
        return 1

    k = Ed25519PrivateKey.generate()
    privada = base64.b64encode(k.private_bytes(ser.Encoding.DER, ser.PrivateFormat.PKCS8,
                                               ser.NoEncryption())).decode()
    publica = base64.b64encode(k.public_key().public_bytes(ser.Encoding.Raw,
                                                           ser.PublicFormat.Raw)).decode()
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(privada + "\n", encoding="utf-8")
    PUBLICA.write_text(publica + "\n", encoding="utf-8")
    copiou = False
    if sys.platform == "win32":
        copiou = subprocess.run("clip", input=privada.encode("ascii"), shell=True).returncode == 0

    print("Chave PÚBLICA gravada em", PUBLICA)
    print("Chave PRIVADA gravada em", arq, "(não mostre para ninguém)")
    if copiou:
        print("A PRIVADA já está copiada: no Supabase, Edge Functions > Secrets > "
              "LICENCA_CHAVE_PRIVADA > Ctrl+V.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
