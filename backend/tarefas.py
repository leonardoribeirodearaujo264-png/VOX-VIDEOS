"""Tarefas longas com progresso observavel.

Transcrever e renderizar levam minutos. O HTTP nao pode ficar segurando a
conexao, entao cada operacao vira uma tarefa com id, lista de etapas e
percentual, que o frontend acompanha por polling.

Nada aqui e persistido: tarefa e estado de sessao. O resultado do trabalho
mora no projeto, no disco.

AQUI TAMBEM MORA O CANCELAMENTO DA RODADA DO CHAT. A rodada do chat nao e uma
Tarefa -- ela nao faz polling, empurra eventos por SSE -- mas precisa da mesma
coisa que uma tarefa precisaria: um lugar FORA da requisicao onde quem cancela
escreve e quem trabalha le. O pedido de cancelar chega por OUTRA conexao HTTP
enquanto o stream ainda esta aberto, entao nao ha como resolver isso dentro do
gerador. Mesma categoria: estado de sessao de trabalho em andamento.
"""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from datetime import datetime

_LOCK = threading.Lock()
_TAREFAS: dict[str, dict] = {}


class Tarefa:
    def __init__(self, tipo: str, etapas: list[str], pid: str | None = None):
        self.id = uuid.uuid4().hex[:12]
        self._d = {
            "id": self.id, "tipo": tipo, "projeto": pid,
            "estado": "rodando", "etapa": 0, "progresso": 0.0,
            "etapas": [{"nome": e, "estado": "pendente"} for e in etapas],
            "mensagem": "", "erro": None, "resultado": None,
            "inicio": datetime.now().isoformat(timespec="seconds"),
        }
        with _LOCK:
            _TAREFAS[self.id] = self._d

    # ---- escrita (chamada de dentro da thread de trabalho) ----
    def etapa(self, i: int, msg: str = "") -> None:
        with _LOCK:
            for j, e in enumerate(self._d["etapas"]):
                if j < i:
                    e["estado"] = "ok"
                elif j == i:
                    e["estado"] = "rodando"
            self._d["etapa"] = i
            self._d["mensagem"] = msg
            n = max(1, len(self._d["etapas"]))
            self._d["progresso"] = round(i / n, 3)

    def progresso_na_etapa(self, fracao: float, msg: str = "") -> None:
        """Progresso fino dentro da etapa corrente (o render usa isto)."""
        with _LOCK:
            n = max(1, len(self._d["etapas"]))
            base = self._d["etapa"] / n
            self._d["progresso"] = round(
                min(0.999, base + max(0.0, min(1.0, fracao)) / n), 3)
            if msg:
                self._d["mensagem"] = msg

    def publicar(self, **campos) -> None:
        """Campos extras que a tela le na tarefa (ex.: `pronto_ate`, `eta_s`
        da copia de edicao)."""
        with _LOCK:
            self._d.update(campos)

    def concluir(self, resultado: dict | None = None) -> None:
        with _LOCK:
            for e in self._d["etapas"]:
                e["estado"] = "ok"
            self._d.update(estado="ok", progresso=1.0, resultado=resultado,
                           mensagem="concluído",
                           fim=datetime.now().isoformat(timespec="seconds"))

    def falhar(self, erro: str) -> None:
        with _LOCK:
            i = self._d["etapa"]
            if 0 <= i < len(self._d["etapas"]):
                self._d["etapas"][i]["estado"] = "erro"
            self._d.update(estado="erro", erro=erro,
                           fim=datetime.now().isoformat(timespec="seconds"))


def iniciar(tipo: str, etapas: list[str], alvo, pid: str | None = None) -> dict:
    """Cria a tarefa e roda `alvo(tarefa)` numa thread."""
    t = Tarefa(tipo, etapas, pid)

    def envelope():
        try:
            r = alvo(t)
            if t._d["estado"] == "rodando":
                t.concluir(r if isinstance(r, dict) else None)
        except Exception as e:  # a mensagem vai inteira para a interface
            t.falhar("%s: %s" % (type(e).__name__, e))
            traceback.print_exc()

    threading.Thread(target=envelope, daemon=True).start()
    return ver(t.id)


def ver(tid: str) -> dict | None:
    with _LOCK:
        d = _TAREFAS.get(tid)
        return dict(d) if d else None


def rodando_do_tipo(pid: str, tipo: str) -> dict | None:
    """A tarefa desse tipo que ainda roda neste projeto, se houver."""
    with _LOCK:
        for d in _TAREFAS.values():
            if (d.get("projeto") == pid and d["tipo"] == tipo
                    and d["estado"] == "rodando"):
                return dict(d)
    return None


def do_projeto(pid: str) -> list[dict]:
    with _LOCK:
        return [dict(d) for d in _TAREFAS.values()
                if d.get("projeto") == pid and d["estado"] == "rodando"]


# ====================================================== cancelar rodada =====
# chave da rodada -> instante em que o cancelamento foi pedido
_CANCELADAS: dict[str, float] = {}
# Um cancelamento vive por pouco tempo de proposito. A rodada pode ter
# acabado ANTES do pedido chegar (a pessoa clica em Parar no instante em que
# a IA termina); se a marca ficasse para sempre, a rodada seguinte que
# reusasse a chave nasceria cancelada. Dez minutos cobrem a rodada mais longa
# que este editor consegue produzir e depois a marca some.
_VALIDADE_S = 600


def _podar(agora: float) -> None:
    for k, t in list(_CANCELADAS.items()):
        if agora - t > _VALIDADE_S:
            del _CANCELADAS[k]


def pedir_cancelamento(chave: str) -> bool:
    """Marca a rodada para parar. Devolve False se a chave for vazia.

    Nao verifica se a rodada existe: o pedido pode chegar antes do primeiro
    evento ser emitido, e nesse caso o gerador tem de ver a marca ja posta.
    """
    if not chave:
        return False
    agora = time.time()
    with _LOCK:
        _podar(agora)
        _CANCELADAS[chave] = agora
    return True


def cancelado(chave: str | None) -> bool:
    """Quem trabalha chama isto entre as etapas. Sem chave, nunca cancela."""
    if not chave:
        return False
    with _LOCK:
        return chave in _CANCELADAS


def esquecer_cancelamento(chave: str | None) -> None:
    """Fim da rodada: a marca sai para a chave poder ser reusada."""
    if not chave:
        return
    with _LOCK:
        _CANCELADAS.pop(chave, None)
