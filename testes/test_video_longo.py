"""Video longo: transcricao em blocos, retomada, cancelamento e analise por trecho.

    python -m pytest testes/test_video_longo.py -q

Estes testes existem por causa de um video de 30 minutos. O pipeline fazia
tudo numa tacada: uma chamada ao Whisper com o arquivo inteiro, uma chamada
ao modelo com (parte da) transcricao inteira, nenhum progresso, nenhuma
forma de desistir e nada aproveitavel se o app fechasse no meio.

Nenhum teste aqui carrega o Whisper nem fala com a API: o modelo e sempre
de mentira. O que esta sob teste e o CONTROLE -- onde cortar, o que gravar,
o que retomar, o que nunca pode acontecer.
"""

from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "backend"))


# ===================================================== blocos de audio =====
def test_blocos_cobrem_o_video_inteiro_sem_buraco_e_sem_sobra():
    """Buraco entre blocos = fala que desaparece. Sobra = palavra repetida."""
    import transcribe_local as tl

    sil = [(x * 1.0, x * 1.0 + 1.2) for x in range(17, 1800, 18)]
    blocos = tl.planejar_blocos(1800.0, 120.0, sil)

    assert blocos[0][0] == 0.0
    assert blocos[-1][1] == pytest.approx(1800.0)
    assert sum(b - a for a, b in blocos) == pytest.approx(1800.0)
    for i in range(len(blocos) - 1):
        assert blocos[i][1] == blocos[i + 1][0], "bloco %d nao emenda" % i


def test_bloco_emenda_dentro_do_silencio_e_nao_no_meio_da_palavra():
    """Cortar no tempo exato parte a palavra em duas e o Whisper inventa o resto."""
    import transcribe_local as tl

    # silencio de 118 a 121: o alvo de 120 cai dentro dele
    blocos = tl.planejar_blocos(300.0, 120.0, [(118.0, 121.0)])
    assert blocos[0][1] == pytest.approx(119.5), "nao emendou no meio do silencio"


def test_sem_silencio_por_perto_corta_no_alvo():
    import transcribe_local as tl

    blocos = tl.planejar_blocos(300.0, 120.0, [])
    assert [b[1] for b in blocos] == [120.0, 240.0, 300.0]


def test_audio_curto_e_um_bloco_so():
    """Reels de 35s nao pode pagar o custo de um plano de blocos."""
    import transcribe_local as tl

    assert tl.planejar_blocos(35.0, 120.0, []) == [[0.0, 35.0]]


def test_duracao_zero_nao_gera_bloco():
    import transcribe_local as tl

    assert tl.planejar_blocos(0.0) == []
    assert tl.planejar_blocos(-5.0) == []


# ================================================= palavras e emendas =====
class _Palavra:
    def __init__(self, word, start, end, probability=0.9):
        self.word, self.start, self.end = word, start, end
        self.probability = probability


class _Seg:
    def __init__(self, start, end, text, words=None):
        self.start, self.end, self.text, self.words = start, end, text, words


def test_tempo_do_bloco_volta_para_a_linha_do_tempo_do_video():
    """O modelo conta do zero dentro do bloco; a legenda precisa do tempo real."""
    import transcribe_local as tl

    segs = [_Seg(0.0, 2.0, "oi mundo",
                 [_Palavra("oi", 0.0, 0.8), _Palavra("mundo", 1.0, 2.0)])]
    palavras, _ = tl.palavras_do_bloco(segs, deslocamento=600.0, ate=120.0)
    assert [w["start"] for w in palavras] == [600.0, 601.0]
    assert [w["end"] for w in palavras] == [600.8, 602.0]


def test_palavra_que_escapa_do_bloco_e_descartada():
    """Whisper estende o ultimo segmento; sem o corte a palavra sai duas vezes."""
    import transcribe_local as tl

    segs = [_Seg(0.0, 130.0, "dentro fora",
                 [_Palavra("dentro", 118.0, 119.0),
                  _Palavra("fora", 121.0, 123.0)])]
    palavras, _ = tl.palavras_do_bloco(segs, deslocamento=0.0, ate=120.0)
    assert [w["text"] for w in palavras] == ["dentro"]


def test_juntar_recalcula_o_espacamento_na_emenda_dos_blocos():
    """O intervalo entre o fim de um bloco e o inicio do outro so existe
    depois de os dois estarem prontos: nao pode ser gravado por bloco."""
    import transcribe_local as tl

    b1 = {"words": [{"text": "um", "start": 0.0, "end": 1.0, "type": "word"}]}
    b2 = {"words": [{"text": "dois", "start": 3.0, "end": 4.0, "type": "word"}]}
    d = tl.juntar([b1, b2], "pt", 0.99)

    tipos = [w["type"] for w in d["words"]]
    assert tipos == ["word", "spacing", "word"]
    vao = d["words"][1]
    assert (vao["start"], vao["end"]) == (1.0, 3.0)
    assert d["text"] == "um dois"


def test_palavras_nao_se_sobrepoem_na_emenda_dos_blocos():
    """Duas palavras no mesmo instante fazem a legenda destacar as duas.

    Acontece na emenda: a ultima palavra de um bloco pode ter o `end`
    passando do fim do bloco, e a primeira do bloco seguinte comeca ali.
    """
    import transcribe_local as tl

    b1 = {"words": [{"text": "antes", "start": 118.0, "end": 120.4,
                     "type": "word"}]}
    b2 = {"words": [{"text": "depois", "start": 120.0, "end": 121.0,
                     "type": "word"}]}
    d = tl.juntar([b1, b2], "pt", 0.9)

    ws = [w for w in d["words"] if w["type"] == "word"]
    assert ws[1]["start"] >= ws[0]["end"], "palavras sobrepostas na emenda"
    assert ws[1]["end"] > ws[1]["start"]
    assert [w["text"] for w in ws] == ["antes", "depois"]


# ======================================================= retomada =========
def _impressao_falsa():
    return {"arquivo": "v.mp4", "tamanho": 1, "mtime": 2, "duracao": 240.0,
            "idioma": "pt", "modelo": "small", "trilha": 0, "vad": False,
            "bloco": 120.0, "formato": 1}


def test_bloco_pronto_do_mesmo_plano_e_reaproveitado(tmp_path):
    import transcribe_local as tl

    blocos = [[0.0, 120.0], [120.0, 240.0]]
    imp = _impressao_falsa()
    pasta = tmp_path / "p.parcial"
    assert tl._blocos_prontos(pasta, imp, blocos) == {}      # primeira vez: cria o plano

    (pasta / "bloco_0000.json").write_text(json.dumps(
        {"i": 0, "a": 0.0, "b": 120.0, "words": []}), encoding="utf-8")
    prontos = tl._blocos_prontos(pasta, imp, blocos)
    assert set(prontos) == {0}


def test_plano_diferente_joga_os_parciais_fora(tmp_path):
    """Parcial de OUTRO video ou de outro modelo daria transcricao misturada."""
    import transcribe_local as tl

    pasta = tmp_path / "p.parcial"
    tl._blocos_prontos(pasta, _impressao_falsa(), [[0.0, 120.0], [120.0, 240.0]])
    (pasta / "bloco_0000.json").write_text(json.dumps(
        {"i": 0, "a": 0.0, "b": 120.0, "words": []}), encoding="utf-8")

    outra = {**_impressao_falsa(), "modelo": "medium"}
    assert tl._blocos_prontos(pasta, outra, [[0.0, 120.0], [120.0, 240.0]]) == {}
    assert not (pasta / "bloco_0000.json").exists()


def test_bloco_truncado_por_queda_e_descartado_e_nao_lido_pela_metade(tmp_path):
    import transcribe_local as tl

    blocos = [[0.0, 120.0], [120.0, 240.0]]
    pasta = tmp_path / "p.parcial"
    tl._blocos_prontos(pasta, _impressao_falsa(), blocos)
    (pasta / "bloco_0001.json").write_text('{"i": 1, "a": 120.0, "wo',
                                           encoding="utf-8")
    assert tl._blocos_prontos(pasta, _impressao_falsa(), blocos) == {}
    assert not (pasta / "bloco_0001.json").exists()


# ================================ transcricao de verdade, modelo de mentira ==
def _wav_de_teste(destino: Path, segundos: float = 9.0) -> Path:
    """Um WAV real, para o ffmpeg e o leitor de blocos terem o que ler."""
    import struct

    sr = 16000
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        # fala de mentira: ruido baixo, com um silencio no meio
        quadros = bytearray()
        for i in range(int(sr * segundos)):
            t = i / sr
            v = 0 if (segundos / 3 < t < segundos / 3 + 1.0) else \
                int(3000 * ((i % 97) / 97.0 - 0.5))
            quadros += struct.pack("<h", v)
        w.writeframes(bytes(quadros))
    return destino


class _ModeloFalso:
    """Devolve uma palavra por segundo do bloco que recebeu."""

    def __init__(self):
        self.chamadas = 0

    def transcribe(self, audio, **kw):
        self.chamadas += 1
        n = max(1, int(len(audio) / 16000))
        palavras = [_Palavra("p%d" % i, float(i), float(i) + 0.5)
                    for i in range(n)]
        info = type("I", (), {"language": "pt", "language_probability": 0.99})()
        return [_Seg(0.0, float(n), " ".join(p.word for p in palavras),
                     palavras)], info


def test_transcricao_em_blocos_grava_cada_bloco_e_junta_no_fim(tmp_path, monkeypatch):
    import transcribe_local as tl

    src = _wav_de_teste(tmp_path / "v.wav", 9.0)
    modelo = _ModeloFalso()
    monkeypatch.setattr(tl, "_carregar_modelo", lambda *a, **k: modelo)

    andares = []
    saida = tl.transcribe_one(src, tmp_path / "edit", "pt", "small", 0,
                              force=True, verbose=False, vad=False,
                              bloco_s=3.0, aoandar=andares.append)

    d = json.loads(Path(saida).read_text(encoding="utf-8"))
    assert d["words"], "transcricao vazia"
    assert modelo.chamadas >= 3, "nao dividiu em blocos"
    # progresso de verdade: varias batidas, crescentes, chegando ao total
    feitos = [a["feito_s"] for a in andares if a.get("fase") == "blocos"]
    assert len(feitos) >= 3
    assert feitos == sorted(feitos)
    assert feitos[-1] == pytest.approx(andares[-1]["total_s"])
    # os tempos crescem pela linha do tempo inteira, nao reiniciam por bloco
    inicios = [w["start"] for w in d["words"] if w["type"] == "word"]
    assert inicios == sorted(inicios)
    assert max(inicios) > 3.0, "os blocos seguintes nao foram deslocados"


def test_parcial_e_apagado_so_depois_de_o_arquivo_final_existir(tmp_path, monkeypatch):
    import transcribe_local as tl

    src = _wav_de_teste(tmp_path / "v.wav", 9.0)
    monkeypatch.setattr(tl, "_carregar_modelo", lambda *a, **k: _ModeloFalso())
    saida = Path(tl.transcribe_one(src, tmp_path / "edit", "pt", "small", 0,
                                   force=True, verbose=False, vad=False,
                                   bloco_s=3.0))
    assert saida.exists()
    assert not tl.parciais_de(saida).exists(), "parcial ficou para tras"


def test_cancelar_no_meio_guarda_o_que_ja_foi_feito(tmp_path, monkeypatch):
    """O ponto todo do cancelamento: 20 minutos de trabalho nao se jogam fora."""
    import transcribe_local as tl

    src = _wav_de_teste(tmp_path / "v.wav", 12.0)
    monkeypatch.setattr(tl, "_carregar_modelo", lambda *a, **k: _ModeloFalso())

    estado = {"n": 0}

    def cancelado():
        # deixa dois blocos passarem, depois pede para parar
        return estado["n"] >= 2

    andares = []

    def andar(d):
        if d.get("fase") == "blocos" and d.get("bloco"):
            estado["n"] = d["bloco"]
        andares.append(d)

    with pytest.raises(tl.Cancelado):
        tl.transcribe_one(src, tmp_path / "edit", "pt", "small", 0,
                          force=True, verbose=False, vad=False,
                          bloco_s=3.0, aoandar=andar, cancelado=cancelado)

    saida = tl.transcript_path(tmp_path / "edit", src)
    assert not saida.exists(), "gravou transcricao incompleta como pronta"
    pasta = tl.parciais_de(saida)
    assert len(list(pasta.glob("bloco_*.json"))) >= 2, "perdeu o trabalho feito"


def test_retomar_nao_transcreve_de_novo_o_que_ja_estava_pronto(tmp_path, monkeypatch):
    import transcribe_local as tl

    src = _wav_de_teste(tmp_path / "v.wav", 12.0)
    edit = tmp_path / "edit"

    # 1a tentativa: cancela depois de dois blocos
    monkeypatch.setattr(tl, "_carregar_modelo", lambda *a, **k: _ModeloFalso())
    estado = {"n": 0}

    def andar(d):
        if d.get("bloco"):
            estado["n"] = d["bloco"]

    with pytest.raises(tl.Cancelado):
        tl.transcribe_one(src, edit, "pt", "small", 0, force=True,
                          verbose=False, vad=False, bloco_s=3.0,
                          aoandar=andar, cancelado=lambda: estado["n"] >= 2)
    feitos = len(list(tl.parciais_de(
        tl.transcript_path(edit, src)).glob("bloco_*.json")))

    # 2a tentativa: o modelo novo conta quantas vezes foi chamado
    segundo = _ModeloFalso()
    monkeypatch.setattr(tl, "_carregar_modelo", lambda *a, **k: segundo)
    saida = tl.transcribe_one(src, edit, "pt", "small", 0, force=True,
                              verbose=False, vad=False, bloco_s=3.0)

    total = len(tl.planejar_blocos(12.0, 3.0, tl.silencios_do_wav(src)))
    assert segundo.chamadas == total - feitos, (
        "retranscreveu bloco que ja estava pronto (%d chamadas, %d prontos de %d)"
        % (segundo.chamadas, feitos, total))
    d = json.loads(Path(saida).read_text(encoding="utf-8"))
    assert d["words"]


# ===================================================== motor: caminhos =====
def test_transcricao_crua_nao_pode_cair_num_bloco_parcial(tmp_path):
    """A busca por rglob("*.json") achava `bloco_0003.json`, que TAMBEM tem
    "words" -- e devolvia 2 minutos de fala em vez de 30."""
    import motor

    destino = tmp_path / "captions" / "transcript.json"
    src = tmp_path / "source" / "meu video.mp4"
    cru = motor.caminho_transcricao_crua(destino, src)
    assert cru == destino.parent / "transcripts" / "meu video.json"
    assert "parcial" not in cru.name
    assert motor.pasta_parcial(destino, src).name == "meu video.parcial"


def test_pendente_diz_quanto_falta(tmp_path):
    import motor

    destino = tmp_path / "captions" / "transcript.json"
    src = tmp_path / "source" / "v.mp4"
    assert motor.transcricao_pendente(destino, src) is None

    pasta = motor.pasta_parcial(destino, src)
    pasta.mkdir(parents=True)
    (pasta / "plano.json").write_text(json.dumps(
        {"impressao": {}, "blocos": [[0, 1], [1, 2], [2, 3], [3, 4]]}),
        encoding="utf-8")
    (pasta / "bloco_0000.json").write_text("{}", encoding="utf-8")
    p = motor.transcricao_pendente(destino, src)
    assert p["blocos"] == 4 and p["prontos"] == 1 and p["fracao"] == 0.25


def _sem_atraso_de_audio(monkeypatch):
    """O envelope le o atraso do audio com o ffprobe; estes testes trocam o
    Popen do processo inteiro e so querem provar o cache, nao o atraso (que
    tem testes proprios em test_envelope_atraso.py)."""
    import transcribe_local
    monkeypatch.setattr(transcribe_local, "audio_start_time", lambda *a, **k: 0.0)


class _PcmFalso:
    """Duble do Popen do ffmpeg: devolve PCM s16le mono 16 kHz com um
    silencio de 1,0 a 2,5 s dentro de 4 s de "som"."""

    def __init__(self, *a, **k):
        import numpy as np
        hz = 16000
        sinal = (np.ones(hz * 4) * 8000).astype(np.int16)
        sinal[int(1.0 * hz):int(2.5 * hz)] = 0
        self._dados = sinal.tobytes()
        self._pos = 0
        self.returncode = 0
        import io
        self.stdout = self

    def read(self, n):
        b = self._dados[self._pos:self._pos + n]; self._pos += n
        return b

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0

    def kill(self):
        pass


def test_silencios_usa_o_cache_e_nao_roda_o_ffmpeg_de_novo(tmp_path, monkeypatch):
    """O audio e decodificado UMA vez por arquivo (envelope de picos em
    cache); qualquer limiar ou minimo depois disso sai sem ffmpeg. Antes,
    cada combinacao de parametros era uma passada inteira pelo arquivo:
    8 a 13 min num video de 30 min, tres vezes numa rodada do agente."""
    import motor

    src = tmp_path / "v.mp4"
    src.write_bytes(b"nao e video, o ffmpeg nao vai ser chamado")
    cache = tmp_path / "analise" / "silencios.json"
    chamou = {"n": 0}

    def popen(*a, **k):
        chamou["n"] += 1
        return _PcmFalso()
    monkeypatch.setattr(motor.subprocess, "Popen", popen)
    _sem_atraso_de_audio(monkeypatch)
    primeiro = motor.silencios(src, -32.0, 0.8, duracao=4.0, cache=cache)
    segundo = motor.silencios(src, -32.0, 0.8, duracao=4.0, cache=cache)
    assert primeiro == segundo == [[1.0, 2.5]]
    assert chamou["n"] == 1, "nao aproveitou o cache"
    assert (cache.parent / "envelope.npz").exists()

    # parametro diferente: NAO decodifica de novo -- e a razao de existir o envelope
    assert motor.silencios(src, -40.0, 0.8, duracao=4.0, cache=cache) == [[1.0, 2.5]]
    assert motor.silencios(src, -32.0, 2.0, duracao=4.0, cache=cache) == []     # minimo maior que o silencio
    assert chamou["n"] == 1


def test_cache_de_silencio_morre_quando_o_arquivo_muda(tmp_path, monkeypatch):
    import motor

    src = tmp_path / "v.mp4"
    src.write_bytes(b"primeiro")
    cache = tmp_path / "analise" / "silencios.json"
    chamou = {"n": 0}

    def popen(*a, **k):
        chamou["n"] += 1
        return _PcmFalso()
    monkeypatch.setattr(motor.subprocess, "Popen", popen)
    _sem_atraso_de_audio(monkeypatch)
    motor.silencios(src, -32.0, 0.8, duracao=4.0, cache=cache)
    import os, time
    src.write_bytes(b"outro video completamente diferente, maior")
    os.utime(src, (time.time() + 5, time.time() + 5))
    motor.silencios(src, -32.0, 0.8, duracao=4.0, cache=cache)
    assert chamou["n"] == 2, "serviu cache de outro arquivo"


def test_tarefa_cancelada_se_distingue_de_tarefa_que_quebrou(monkeypatch):
    """Para a tela, "voce cancelou" e "deu erro" nao podem ser a mesma coisa.

    A tarefa em si so sabe dizer ok ou erro. O endpoint marca a diferenca
    com `cancelado`, lido ANTES de o pedido ser esquecido -- na primeira
    versao a ordem era o contrario e a tela nunca via a marca. O registro
    do pedido e o de tarefas.py, o mesmo que o chat usa.
    """
    import app as backend
    import tarefas

    t = tarefas.Tarefa("transcrever", ["a"], "proj")
    tarefas.pedir_cancelamento(t.id)
    visto = backend.ver_tarefa(t.id)
    assert visto["cancelando"] is True and visto["cancelado"] is False

    t.falhar("Cancelado: a pessoa desistiu")
    visto = backend.ver_tarefa(t.id)
    assert visto["cancelado"] is True, "a tela nao sabe que foi cancelamento"
    assert visto["cancelando"] is False
    # e o pedido some junto com a tarefa
    assert tarefas.cancelado(t.id) is False


# ============================================ analise da IA por trecho =====
def _fala(segundos: float, por_segundo: float = 2.2) -> list[dict]:
    ws, t, i = [], 0.0, 0
    while t < segundos:
        ws.append({"type": "word",
                   "text": "frase." if i % 12 == 11 else "palavra",
                   "start": round(t, 3), "end": round(t + 0.3, 3)})
        t += 1.0 / por_segundo
        i += 1
    return ws


def test_transcricao_compacta_nao_corta_mais_em_1500_palavras():
    """O corte silencioso: metade de um video de 30 min nunca chegava ao modelo."""
    import ia_edicao as ie

    ws = _fala(1800.0)
    assert len(ws) > 1500

    def ate_onde(texto: str) -> float:
        """O ultimo instante que aparece no prompt."""
        return float(texto.splitlines()[-1].split("-")[1].split("]")[0])

    assert ate_onde(ie.transcricao_compacta(ws, limite=1500)) < 900.0, (
        "o teste nao reproduz o truncamento antigo")
    assert ate_onde(ie.transcricao_compacta(ws)) > 1790.0, (
        "o fim do video nao chegou ao prompt")


def test_video_curto_continua_numa_chamada_so():
    """Reels de 35s nao pode ficar mais caro por causa de video longo."""
    import ia_edicao as ie

    assert len(ie.segmentar(_fala(35.0))) == 1


def test_video_longo_vira_varios_trechos_contiguos():
    import ia_edicao as ie

    trechos = ie.segmentar(_fala(1800.0))
    assert len(trechos) >= 4
    for a, b in zip(trechos, trechos[1:]):
        assert b["inicio"] >= a["fim"]
        assert b["inicio"] - a["fim"] < 1.0, "buraco grande entre trechos"


def test_trecho_nao_decide_fora_da_propria_janela():
    """Um trecho confuso devolvendo [0, duracao] apagaria todos os outros."""
    import ia_edicao as ie

    pares = ie._pares_no_trecho({"manter": [[0.0, 99999.0]]}, 420.0, 840.0)
    assert pares == [[420.0, 840.0]]


def test_emenda_de_trecho_nao_vira_corte_de_40ms():
    import ia_edicao as ie

    colado = ie._colar_quase_juntos([[0.0, 425.41], [425.45, 850.86]])
    assert colado == [[0.0, 850.86]]


class _RespostaFalsa:
    def __init__(self, texto):
        self.texto = texto

    def resumo(self):
        return {"modelo": "falso", "tokens_entrada": 100,
                "tokens_saida": 50, "segundos": 0.1, "custo": None}


def test_trecho_sem_corte_mantem_o_trecho_inteiro(monkeypatch):
    """O PIOR modo de falha da analise por trecho.

    `manter` e a lista do que FICA. Um trecho que volte vazio nao quer
    dizer "nao decidi": quer dizer "apague estes 7 minutos". Sem a guarda,
    um trecho em que o modelo se confunda desaparece do video final, e o
    plano chega coerente -- nada na validacao teria como perceber.
    """
    import ia
    import ia_edicao as ie

    chamadas = {"n": 0}

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        chamadas["n"] += 1
        if "fechando a edição" in sistema:
            return _RespostaFalsa(json.dumps({"estilo": None, "resumo": "ok"}))
        if "trecho 2 de" in pedido:
            return _RespostaFalsa('{"manter": [], "nota": "confuso"}')
        return _RespostaFalsa(json.dumps({"manter": [], "nota": "ok"}))

    monkeypatch.setattr(ia, "responder", responder)
    projeto = {"video": {"duracao": 1800.0}, "formato": "9:16"}
    r = ie.planejar(projeto, _fala(1800.0))

    mantido = sum(b - a for a, b in r["plano"].get("manter", []))
    assert mantido == pytest.approx(1800.0, abs=5.0), (
        "trecho sem corte sumiu do video: mantido %.1fs de 1800" % mantido)
    assert r["trechos_mantidos_inteiros"], "nao avisou que nada foi cortado"


def test_trecho_que_falha_na_api_nao_derruba_a_analise_inteira(monkeypatch):
    """As outras chamadas ja foram pagas; perder tudo por uma e caro."""
    import ia
    import ia_edicao as ie

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        if "fechando a edição" in sistema:
            return _RespostaFalsa('{"resumo": "ok"}')
        if "trecho 1 de" in pedido:
            raise ia.ErroIA("sobrecarregado", codigo="529")
        return _RespostaFalsa('{"manter": [], "nota": "ok"}')

    monkeypatch.setattr(ia, "responder", responder)
    r = ie.planejar({"video": {"duracao": 1800.0}, "formato": "9:16"},
                    _fala(1800.0))
    assert any("não respondeu" in x for x in r["entendido"]), (
        "nao disse na tela que um trecho nao foi analisado")
    mantido = sum(b - a for a, b in r["plano"].get("manter", []))
    assert mantido == pytest.approx(1800.0, abs=5.0)


def test_custo_somado_de_todas_as_chamadas_do_pedido(monkeypatch):
    """Com analise por trecho o plano deixa de ser UMA chamada."""
    import ia
    import ia_edicao as ie

    monkeypatch.setattr(ia, "responder",
                        lambda *a, **k: _RespostaFalsa('{"manter": [], "nota": "n"}'))
    r = ie.planejar({"video": {"duracao": 1800.0}, "formato": "9:16"},
                    _fala(1800.0))
    assert r["uso"]["chamadas"] == r["trechos"] + 1
    assert r["uso"]["tokens_entrada"] == 100 * r["uso"]["chamadas"]


def test_trecho_sai_do_cache_na_segunda_vez(monkeypatch, tmp_path):
    """Fechar o app na terceira de cinco chamadas nao pode custar as cinco."""
    import ia
    import ia_edicao as ie

    chamadas = {"n": 0}

    def responder(pedido, sistema="", modelo="", max_tokens=1024):
        chamadas["n"] += 1
        return _RespostaFalsa('{"manter": [], "nota": "n"}')

    monkeypatch.setattr(ia, "responder", responder)
    projeto = {"video": {"duracao": 1800.0}, "formato": "9:16"}
    ie.planejar(projeto, _fala(1800.0), cache=tmp_path)
    primeira = chamadas["n"]
    ie.planejar(projeto, _fala(1800.0), cache=tmp_path)
    # so a consolidacao e refeita: ela depende do conjunto, nao de um trecho
    assert chamadas["n"] == primeira + 1, (
        "pagou os trechos de novo (%d chamadas na 2a vez)"
        % (chamadas["n"] - primeira))
