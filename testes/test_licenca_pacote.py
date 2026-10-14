"""O segredo embutido no pacote ganha da variavel do Windows.

    python -m pytest testes/test_licenca_pacote.py -q

Medido em 14/10/2026: a VOX_SEGREDO_LICENCA do computador de quem vende era
DIFERENTE da do GitHub (a que vai no instalador). Sem esta regra, o VOX
instalado la gerava e aceitava chaves que nao valem nos clientes.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import empacotar  # noqa: E402


def _segredo_no_pacote(destino: Path, env_windows: str | None) -> str:
    codigo = ("import sys; sys.path.insert(0, r'%s'); import licenca; "
              "print(licenca.SEGREDO.decode())" % (destino / "backend"))
    env = {k: v for k, v in __import__("os").environ.items() if k != "VOX_SEGREDO_LICENCA"}
    if env_windows is not None:
        env["VOX_SEGREDO_LICENCA"] = env_windows
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                       env=env, cwd=str(destino), check=True)
    return r.stdout.strip()


def test_pacote_usa_o_segredo_embutido_mesmo_com_variavel_diferente(tmp_path, monkeypatch):
    (tmp_path / "backend").mkdir()
    shutil.copy(RAIZ / "backend" / "licenca.py", tmp_path / "backend" / "licenca.py")
    # licenca.py importa cofre/locais so dentro das funcoes? garante o minimo
    for nome in ("cofre.py",):
        shutil.copy(RAIZ / "backend" / nome, tmp_path / "backend" / nome)
    monkeypatch.setenv("VOX_SEGREDO_LICENCA", "segredo-do-github-48")
    empacotar.injetar_segredo(tmp_path, permitir_exemplo=False)
    texto = (tmp_path / "backend" / "licenca.py").read_text(encoding="utf-8")
    assert "troque-este-segredo" not in texto
    assert _segredo_no_pacote(tmp_path, None) == "segredo-do-github-48"
    assert _segredo_no_pacote(tmp_path, "outro-do-windows-44") == "segredo-do-github-48"
