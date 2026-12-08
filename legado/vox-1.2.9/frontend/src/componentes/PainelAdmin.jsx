import { useCallback, useEffect, useState } from "react";
import { Botao, Secao } from "../ui.jsx";

/**
 * Seção "Administrador" da Configuração: quem pediu acesso ao VOX, aprovar,
 * bloquear, liberar alguém novo e o modo de aprovação.
 *
 * Só aparece com `ativacao.admin === true`, mas esconder não é a proteção:
 * o servidor confere de novo cada chamada (403 "Só o administrador pode
 * fazer isso."), e esse erro aparece aqui como vier.
 *
 * Bloquear pede confirmação na própria linha: tira o acesso de alguém que
 * pode estar no meio de uma edição.
 *
 * `inicial` ({usuarios, aprovacao}) só existe para o teste renderizar a lista.
 */

export const ROTULO_STATUS = {
  pendente: "aguardando",
  ativo: "ativo",
  bloqueado: "bloqueado",
  codigo_enviado: "código enviado",
  sem: "sem pedido",
};

const COR_STATUS = {
  pendente: "border-amber-900/60 bg-amber-950/30 text-amber-200",
  ativo: "border-emerald-900/60 bg-emerald-950/30 text-emerald-300",
  bloqueado: "border-red-900/60 bg-red-950/30 text-red-300",
};

/** Botões de cada linha, pelo status. */
export function acoesDaLinha(status) {
  const a = [];
  if (status === "pendente") a.push("aprovar");
  if (status === "ativo" || status === "pendente") a.push("bloquear");
  if (status === "bloqueado") a.push("desbloquear");
  a.push("reenviar");
  return a;
}

const ROTULO_ACAO = {
  aprovar: "Aprovar",
  bloquear: "Bloquear",
  desbloquear: "Desbloquear",
  reenviar: "Reenviar e-mail",
};

/** ISO -> "13/10/2026 20:15" (horário deste computador); vazio vira "—". */
export function dataBR(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

/** Uma ação da linha -> recado pronto para a tela. */
export async function executarAcao(api, acao, email) {
  try {
    const d = await api.adminAcao(acao, email);
    return { tipo: "ok", texto: d.mensagem || "Feito." };
  } catch (e) {
    return { tipo: "erro", texto: e.message };
  }
}

const campo = `rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-[12px]
  text-zinc-200 outline-none placeholder:text-zinc-600 focus:border-emerald-700`;

export default function PainelAdmin({ api, ativacao, inicial }) {
  if (ativacao?.admin !== true) return null;
  return <Admin api={api} inicial={inicial} />;
}

function Admin({ api, inicial }) {
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState("");
  const [usuarios, setUsuarios] = useState(inicial?.usuarios ?? null);
  const [aprovacao, setAprovacao] = useState(inicial?.aprovacao ?? null);
  const [erro, setErro] = useState("");
  const [recado, setRecado] = useState(null);
  const [ocupado, setOcupado] = useState("");      // "acao:email" | "liberar" | "aprovacao"
  const [confirmar, setConfirmar] = useState(null); // e-mail a bloquear
  const [novo, setNovo] = useState("");

  const carregar = useCallback(async (b, s) => {
    try {
      const d = await api.adminUsuarios(b, s);
      setUsuarios(d.usuarios || []);
      if (d.aprovacao) setAprovacao(d.aprovacao);
      setErro("");
    } catch (e) {
      setErro(e.message);
    }
  }, [api]);

  // a busca espera a pessoa parar de digitar
  useEffect(() => {
    const h = setTimeout(() => carregar(busca.trim(), filtro), busca ? 300 : 0);
    return () => clearTimeout(h);
  }, [busca, filtro, carregar]);

  async function acao(nome, email) {
    setConfirmar(null);
    setOcupado(`${nome}:${email}`);
    setRecado(null);
    const r = await executarAcao(api, nome, email);
    setRecado(r);
    if (r.tipo === "ok") await carregar(busca.trim(), filtro);
    setOcupado("");
  }

  async function liberar() {
    const email = novo.trim();
    if (!email || ocupado) return;
    setOcupado("liberar");
    setRecado(null);
    try {
      const d = await api.adminLiberar(email);
      setNovo("");
      setRecado({ tipo: "ok", texto: d.mensagem || "Acesso liberado." });
      await carregar(busca.trim(), filtro);
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function mudarAprovacao(modo) {
    if (modo === aprovacao || ocupado) return;
    setOcupado("aprovacao");
    setRecado(null);
    try {
      const d = await api.adminAprovacao(modo);
      setAprovacao(d.aprovacao || modo);
      setRecado({ tipo: "ok", texto: (d.aprovacao || modo) === "automatica"
        ? "Aprovação automática: quem confirmar o e-mail já entra."
        : "Aprovação manual: cada pedido espera você aprovar." });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  return (
    <Secao titulo="Administrador">
      <div data-painel-admin>
        <div className="mb-3 flex items-center justify-between gap-2">
          <span className="text-[12px] text-zinc-400">Aprovação</span>
          <div className="flex overflow-hidden rounded-md border border-zinc-700" role="group"
            aria-label="Modo de aprovação">
            {[["manual", "manual"], ["automatica", "automática"]].map(([m, r]) => (
              <button key={m} type="button" onClick={() => mudarAprovacao(m)}
                aria-pressed={aprovacao === m}
                disabled={ocupado === "aprovacao"}
                className={`px-3 py-1 text-[12px] transition disabled:opacity-40 ${
                  aprovacao === m
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-zinc-900 text-zinc-400 hover:bg-zinc-800"}`}>
                {r}
              </button>
            ))}
          </div>
        </div>

        <div className="mb-3">
          <p className="mb-1.5 text-[12px] text-zinc-400">Liberar novo usuário</p>
          <div className="flex gap-2">
            <input type="email" value={novo} onChange={(e) => setNovo(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && liberar()}
              placeholder="e-mail da pessoa" aria-label="E-mail para liberar"
              autoComplete="off" spellCheck={false}
              className={`${campo} min-w-0 flex-1`} />
            <Botao variante="forte" onClick={liberar}
              disabled={!novo.trim() || ocupado === "liberar"}>
              {ocupado === "liberar" ? "liberando…" : "Liberar"}
            </Botao>
          </div>
        </div>

        <div className="mb-2 flex gap-2">
          <input value={busca} onChange={(e) => setBusca(e.target.value)}
            placeholder="buscar por e-mail" aria-label="Buscar por e-mail"
            spellCheck={false}
            className={`${campo} min-w-0 flex-1`} />
          <select value={filtro} onChange={(e) => setFiltro(e.target.value)}
            aria-label="Filtrar por status" className={campo}>
            <option value="">todos</option>
            <option value="pendente">aguardando</option>
            <option value="ativo">ativos</option>
            <option value="bloqueado">bloqueados</option>
          </select>
        </div>

        {recado && (
          <p className={`mb-2 rounded-lg border p-2.5 text-[12px] leading-relaxed ${
            recado.tipo === "ok"
              ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-300"
              : "border-red-900/60 bg-red-950/40 text-red-300"}`}>
            {recado.texto}
          </p>
        )}

        {erro ? (
          <p className="text-[12px] text-red-300">{erro}</p>
        ) : usuarios === null ? (
          <p className="text-[12px] text-zinc-500">carregando…</p>
        ) : usuarios.length === 0 ? (
          <p className="text-[12px] text-zinc-500">Nenhum usuário encontrado.</p>
        ) : (
          <ul className="divide-y divide-zinc-800 rounded-lg border border-zinc-800">
            {usuarios.map((u) => (
              <li key={u.email} className="p-2.5" data-usuario={u.email}>
                <div className="flex items-center gap-2">
                  <span className="min-w-0 flex-1 truncate text-[12px] text-zinc-200" title={u.email}>
                    {u.email}
                  </span>
                  <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] ${
                    COR_STATUS[u.status] || "border-zinc-700 text-zinc-400"}`}>
                    {ROTULO_STATUS[u.status] || u.status}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-zinc-500">
                  {`pedido em ${dataBR(u.criado_em)}`}
                  {u.versao_app ? ` · versão ${u.versao_app}` : ""}
                  {` · último acesso ${dataBR(u.ultimo_acesso)}`}
                </p>
                {u.observacao && <p className="mt-0.5 text-[11px] text-zinc-400">{u.observacao}</p>}

                {confirmar === u.email ? (
                  <div className="mt-2 flex flex-wrap items-center gap-2 rounded-md border
                    border-red-900/60 bg-red-950/30 p-2">
                    <span className="text-[12px] text-red-300">
                      Bloquear {u.email}? A pessoa perde o acesso ao VOX.
                    </span>
                    <Botao variante="perigo" onClick={() => acao("bloquear", u.email)}>
                      Sim, bloquear
                    </Botao>
                    <Botao variante="fantasma" onClick={() => setConfirmar(null)}>Cancelar</Botao>
                  </div>
                ) : (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {acoesDaLinha(u.status).map((a) => (
                      <Botao key={a}
                        variante={a === "aprovar" ? "forte" : a === "bloquear" ? "perigo" : "normal"}
                        disabled={!!ocupado}
                        onClick={() => (a === "bloquear" ? setConfirmar(u.email) : acao(a, u.email))}>
                        {ocupado === `${a}:${u.email}` ? "…" : ROTULO_ACAO[a]}
                      </Botao>
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Secao>
  );
}
