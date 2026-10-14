import { useState } from "react";
import { Botao } from "../ui.jsx";
import * as Ic from "../icones.jsx";

const PRECO_PADRAO = "R$ 470,00";

/** Data ISO ("2026-10-13T20:15:00") -> "13/10/2026". */
function dataCurta(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
}

/** Linha de estado da confirmação no site, para a licença já ativa. */
export function EstadoValidacao({ validacao }) {
  const st = validacao?.status;
  if (st === "ok") {
    return (
      <p className="text-[11px] text-zinc-500">
        {`Confirmada no site do VOX em ${dataCurta(validacao.em)}.`}
      </p>
    );
  }
  if (st === "pendente") {
    return (
      <p className="text-[11px] text-amber-300/90">
        Ativada sem internet: confirmamos no site quando houver conexão. Você
        pode exportar normalmente enquanto isso.
      </p>
    );
  }
  return null;
}

/**
 * Seção "Licença" da Configuração: ativar a chave, comprar e pedir a chave
 * de novo por e-mail.
 *
 * - Ativar confere a chave aqui (offline) e depois no site. Sem internet a
 *   licença ativa assim mesmo, com "validação pendente".
 * - "Comprar" abre a página de compra no navegador do sistema PELO BACKEND:
 *   dentro da janela do app um link externo não abriria fora dela.
 * - "Reenviar" responde igual exista ou não a compra: a tela não pode servir
 *   para descobrir quem comprou o VOX.
 *
 * `reenvioAberto` só existe para o teste renderizar o formulário de reenvio.
 *
 * `naAtivacao`: usada dentro da tela "Ativar o VOX" (ativação por e-mail).
 * Lá só cabe colar a chave: sem o texto de "não exporta", sem o aviso
 * vermelho e sem botão de comprar (o pagamento está desligado).
 */
export default function AtivarLicenca({ api, lic, aoAtivar, reenvioAberto = false, naAtivacao = false }) {
  const [chave, setChave] = useState("");
  const [email, setEmail] = useState("");
  const [ocupado, setOcupado] = useState("");
  const [recado, setRecado] = useState(null);
  const [reenvio, setReenvio] = useState(reenvioAberto);
  const [urlCompra, setUrlCompra] = useState("");
  const preco = lic?.preco || PRECO_PADRAO;

  async function ativar() {
    if (!chave.trim() || ocupado) return;
    setOcupado("ativar");
    setRecado(null);
    try {
      const d = await api.ativarLicenca(chave.trim());
      setChave("");
      await aoAtivar?.(d);
      const pendente = d.validacao?.status === "pendente";
      setRecado({
        tipo: pendente ? "aviso" : "ok",
        texto: `Licença ativada para ${d.cliente}`
          + (d.vence_em ? `, válida até ${d.vence_em}.` : ", sem prazo de validade.")
          + (pendente ? ` ${d.mensagem}` : ""),
      });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function comprar() {
    setOcupado("comprar");
    setRecado(null);
    try {
      const d = await api.comprarLicenca();
      // navegador nao abriu: mostra o endereco para copiar
      setUrlCompra(d.aberto ? "" : d.url);
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function reenviar() {
    if (!email.trim() || ocupado) return;
    setOcupado("reenviar");
    setRecado(null);
    try {
      const d = await api.reenviarLicenca(email.trim());
      setRecado({ tipo: "ok", texto: d.mensagem });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  const recusa = !lic?.ativa && lic?.validacao?.mensagem
    && ["revogada", "inexistente", "limite_maquinas"].includes(lic.validacao.status);

  return (
    <>
      {naAtivacao ? (
        <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
          Cole a chave de licença que você recebeu (começa com VOX-).
        </p>
      ) : (
        <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
          Cole a chave que você recebeu na compra. Sem ela o editor abre e
          edita normalmente, mas <strong className="text-zinc-300">não
          exporta</strong>. A chave é conferida neste computador e no site do
          VOX; sem internet ela ativa assim mesmo e a confirmação fica para
          depois.
        </p>
      )}

      {lic?.ativa ? (
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 rounded-lg border border-emerald-900/60
            bg-emerald-950/30 px-3 py-2">
            <Ic.Ok className="h-4 w-4 shrink-0 text-emerald-400" />
            <span className="text-[12px] text-emerald-300">
              Licenciado para <strong>{lic.cliente}</strong>
              {lic.vence_em ? ` · até ${lic.vence_em}` : " · sem prazo"}
            </span>
          </div>
          <EstadoValidacao validacao={lic.validacao} />
        </div>
      ) : (
        <>
          {!naAtivacao && (
            <div className="mb-2 flex items-center gap-2 rounded-lg border
              border-red-900/60 bg-red-950/30 px-3 py-2">
              <Ic.Erro className="h-4 w-4 shrink-0 text-red-400" />
              <span className="text-[12px] text-red-300">
                {recusa ? lic.validacao.mensagem : "Sem licença — a exportação está bloqueada."}
              </span>
            </div>
          )}
          {naAtivacao && recusa && (
            <p className="mb-2 text-[12px] text-red-300">{lic.validacao.mensagem}</p>
          )}
          <div className="flex gap-2">
            <input
              value={chave}
              onChange={(e) => setChave(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && ativar()}
              placeholder="VOX-..."
              aria-label="Chave de licença"
              spellCheck={false}
              autoComplete="off"
              className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950
                px-3 py-2 font-mono text-[12px] uppercase text-zinc-200
                outline-none placeholder:text-zinc-600 focus:border-emerald-700"
            />
            <Botao variante="forte" onClick={ativar}
              disabled={!chave.trim() || ocupado === "ativar"}>
              {ocupado === "ativar" ? "conferindo…" : "Ativar"}
            </Botao>
          </div>

          {!naAtivacao && lic?.url_comprar && (
            <div className="mt-3 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
              <p className="mb-2 text-[12px] text-zinc-400">Ainda não tem a chave?</p>
              <Botao variante="normal" onClick={comprar}
                disabled={ocupado === "comprar"}
                className="w-full justify-center py-2 text-[13px]">
                {`Comprar Vox — ${preco}`}
              </Botao>
              {urlCompra && (
                <p className="mt-2 break-all text-[11px] text-zinc-500">
                  Não conseguimos abrir o navegador. Acesse: <span
                    className="select-all text-zinc-300">{urlCompra}</span>
                </p>
              )}
              <p className="mt-2 text-[11px] text-zinc-500">
                A chave chega no e-mail usado na compra.
              </p>
            </div>
          )}

          {!lic?.url_comprar ? null : reenvio ? (
            <div className="mt-3">
              <p className="mb-1.5 text-[12px] text-zinc-400">
                Comprou e não achou a chave? Mandamos de novo para o e-mail da compra.
              </p>
              <div className="flex gap-2">
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && reenviar()}
                  placeholder="e-mail usado na compra"
                  aria-label="E-mail da compra"
                  autoComplete="email"
                  className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950
                    px-3 py-2 text-[12px] text-zinc-200 outline-none
                    placeholder:text-zinc-600 focus:border-emerald-700"
                />
                <Botao onClick={reenviar}
                  disabled={!email.trim() || ocupado === "reenviar"}>
                  {ocupado === "reenviar" ? "enviando…" : "Reenviar chave"}
                </Botao>
              </div>
            </div>
          ) : (
            <button onClick={() => setReenvio(true)}
              className="mt-3 text-[12px] text-zinc-400 underline hover:text-zinc-200">
              Já comprei e perdi a chave
            </button>
          )}
        </>
      )}

      {recado && (
        <p className={`mt-3 rounded-lg border p-3 text-[12px] leading-relaxed ${
          recado.tipo === "ok"
            ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-300"
            : recado.tipo === "aviso"
              ? "border-amber-900/60 bg-amber-950/30 text-amber-200"
              : "border-red-900/60 bg-red-950/40 text-red-300"}`}>
          {recado.texto}
        </p>
      )}
    </>
  );
}
