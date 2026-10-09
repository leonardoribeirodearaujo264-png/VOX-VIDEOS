"""Confere se a instalacao realmente funciona.

Rodado pelo INSTALAR.bat no fim, e util tambem para o suporte:

    _python\\python.exe motor\\conferir.py

POR QUE EXISTE: importar um pacote nao prova que ele funciona. O `av` 19
importava sem reclamar e so estourava na hora de decodificar o audio -- ou
seja, no PRIMEIRO VIDEO DO CLIENTE, depois de ele ter instalado tudo, aberto
o editor e arrastado o arquivo. O erro aparecia como um TypeError no meio da
tela, sem nenhuma relacao aparente com a instalacao.

Cada conferencia aqui exercita o caminho de verdade, nao o import.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import caminhos  # noqa: E402

OK, FALHA = "  [ok]   ", "  [FALHA] "


def _av_aceita_metadata_errors() -> tuple[bool, str]:
    """O faster-whisper chama av.open(..., metadata_errors='ignore').

    Nao da para usar inspect: av.open e Cython e nao expoe assinatura. Entao
    chamamos de verdade, com um arquivo que nao existe. Se o parametro nao
    existir, vem TypeError ANTES de qualquer tentativa de abrir o arquivo.
    """
    try:
        import av
    except ImportError as e:
        return False, "av nao instalado (%s)" % e
    try:
        av.open("___arquivo_que_nao_existe___.wav", mode="r",
                metadata_errors="ignore")
    except TypeError as e:
        return False, ("av %s nao aceita 'metadata_errors' -- incompativel "
                       "com o faster-whisper. Esperado av 18.1.0. (%s)"
                       % (getattr(av, "__version__", "?"), e))
    except Exception:
        pass  # erro de arquivo: o parametro foi aceito, que e o que importa
    return True, "av %s" % getattr(av, "__version__", "?")


def _rasteriza_icone() -> tuple[bool, str]:
    """Desenha um icone de verdade, ignorando o cache.

    Importar svglib/reportlab nao prova nada: o backend do renderPM so e
    carregado na hora de desenhar. E o cache de _elementos/cache/ mascara a
    falha em qualquer maquina que ja tenha PNGs -- foi assim que este erro
    passou por um teste que dizia "HTTP 200".
    """
    import subprocess
    import tempfile
    icones = sorted(p.stem for p in caminhos.ICONES.glob("*.svg"))
    if not icones:
        return False, "nenhum icone em _elementos/icones"
    with tempfile.TemporaryDirectory() as d:
        alvo = Path(d) / "teste.png"
        r = subprocess.run(
            [caminhos.python_do_motor(), str(caminhos.MOTOR / "elemento.py"),
             "--icone", icones[0], "--out", str(alvo), "--tamanho", "120"],
            capture_output=True, text=True, env=caminhos.ambiente(), timeout=90)
        if r.returncode != 0 or not alvo.exists():
            erro = (r.stderr or "").strip().splitlines()
            pista = erro[-1] if erro else "sem detalhe"
            if "rlPyCairo" in (r.stderr or ""):
                pista = ("falta o backend de rasterizacao (rlPyCairo/pycairo) "
                         "-- rode o instalador de novo")
            return False, pista[:120]
    return True, "%d icones disponiveis" % len(icones)


def _modelos_carregam() -> tuple[bool, str]:
    """Confere o recorte abrindo o modelo de verdade, nao importando o rembg.

    Antes isto fazia `import rembg`, que nao provava nada do que importa: o
    recorte roda no onnxruntime, com o u2netp carregado direto. E o rembg
    deixou de vir no pacote -- ele so servia para BAIXAR os pesos, que agora
    sao entregues pelo instalador, e arrastava 335 MB de dependencia que o
    app nunca usa.

    Carregar a sessao pega o caso que o import jamais pegaria: pesos
    ausentes, truncados na copia, ou onnxruntime sem conseguir abrir o
    arquivo.
    """
    try:
        import onnxruntime as ort
    except Exception as e:
        return False, "onnxruntime: %s" % e

    modelo = (caminhos.MODELOS / "rembg" / "models" / "u2netp"
              / "u2netp.onnx")
    if not modelo.exists():
        return False, "faltam os pesos do recorte (%s)" % modelo.name
    try:
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        s = ort.InferenceSession(str(modelo), so,
                                 providers=["CPUExecutionProvider"])
        ent = s.get_inputs()[0]
        return True, "recorte pronto (entrada %s)" % (ent.shape,)
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, str(e)[:100])


def _ffmpeg() -> tuple[bool, str]:
    import subprocess
    if not caminhos.tem_ffmpeg():
        return False, "nao encontrado"
    try:
        r = subprocess.run([caminhos.ffmpeg_exe(), "-hide_banner", "-version"],
                           capture_output=True, text=True,
                           env=caminhos.ambiente(), timeout=20)
        if r.returncode != 0:
            return False, "nao executou"
        return True, r.stdout.splitlines()[0][:48]
    except Exception as e:
        return False, str(e)


def _arquivos() -> tuple[bool, str]:
    d = caminhos.diagnostico()
    faltas = []
    if d["fontes"] < 10:
        faltas.append("fontes (%d)" % d["fontes"])
    if d["icones"] < 50:
        faltas.append("icones (%d)" % d["icones"])
    if d["presets_legenda"] < 20:
        faltas.append("estilos (%d)" % d["presets_legenda"])
    if not (caminhos.RAIZ / "frontend" / "dist" / "index.html").exists():
        faltas.append("interface")
    if faltas:
        return False, "falta: " + ", ".join(faltas)
    return True, ("%d fontes, %d icones, %d estilos"
                  % (d["fontes"], d["icones"], d["presets_legenda"]))


def _cofre() -> tuple[bool, str]:
    sys.path.insert(0, str(caminhos.RAIZ / "backend"))
    try:
        import cofre
        e = cofre.estado()
        if not e.get("cofre"):
            return False, e.get("erro") or "indisponivel"
        return True, "cofre do sistema acessivel"
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


CONFERENCIAS = [
    ("arquivos do editor", _arquivos),
    ("FFmpeg", _ffmpeg),
    ("motor de transcricao", _av_aceita_metadata_errors),
    ("desenho dos icones", _rasteriza_icone),
    ("recorte da pessoa", _modelos_carregam),
    ("cofre de credenciais", _cofre),
]


def main() -> int:
    print()
    ruins = []
    for nome, fn in CONFERENCIAS:
        try:
            bom, detalhe = fn()
        except Exception as e:
            bom, detalhe = False, "%s: %s" % (type(e).__name__, e)
        print("%s%-22s %s" % (OK if bom else FALHA, nome, detalhe))
        if not bom:
            ruins.append(nome)
    print()
    if ruins:
        print("  %d conferencia(s) falharam: %s" % (len(ruins), ", ".join(ruins)))
        return 1
    print("  Tudo certo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
