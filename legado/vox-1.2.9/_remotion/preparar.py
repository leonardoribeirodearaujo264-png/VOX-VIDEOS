"""Desenvolvimento: deixa _remotion/ pronto para `npx remotion studio`.

    _python\\python.exe _remotion\\preparar.py

Instala as dependencias de desenvolvimento (npm install) e compila o site
uma vez. NADA disto viaja no instalador: o VOX nao distribui o Remotion. No
computador do cliente e backend/remotion.py que baixa Node, pacotes e Chrome
quando a pessoa ativa o motion graphics e aceita a licenca.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _run(cmd):
    print("  $", " ".join(cmd))
    r = subprocess.run(cmd, cwd=str(AQUI), shell=(os.name == "nt"))
    if r.returncode != 0:
        raise SystemExit("falhou: %s" % " ".join(cmd))


def main() -> int:
    if not (AQUI / "node_modules" / "@remotion" / "bundler").exists():
        _run(["npm", "install", "--no-audit", "--no-fund"])
    _run(["node", "bundle.mjs"])
    print("pronto: npx remotion studio  (em _remotion/)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
