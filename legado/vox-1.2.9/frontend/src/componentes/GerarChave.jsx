import { useState } from "react";
import { Botao, Secao } from "../ui.jsx";

/**
 * "Gerar chave de acesso": cria uma chave VOX-... para um cliente novo,
 * enquanto a ativação por e-mail não está pronta (e depois, para quem
 * preferir chave). Só aparece no computador de quem vende: o PainelConfig
 * mostra quando /api/config traz gerador_chaves=true, e o backend recusa
 * (403) em qualquer outro computador.
 */
export default function GerarChave({ api }) {
  const [cliente, setCliente] = useState("");
  const [maquinas, setMaquinas] = useState(2);
  const [gerada, setGerada] = useState(null);
  const [erro, setErro] = useState("");
  const [copiou, setCopiou] = useState(false);
  const [ocupado, setOcupado] = useState(false);

  async function gerar() {
    setErro(""); setGerada(null); setCopiou(false); setOcupado(true);
    try {
      setGerada(await api.gerarChave(cliente.trim(), maquinas));
    } catch (e) {
      setErro(e.message);
    } finally {
      setOcupado(false);
    }
  }

  async function copiar() {
    try {
      await navigator.clipboard.writeText(gerada.chave);
      setCopiou(true);
    } catch {
      setErro("Não deu para copiar sozinho: selecione a chave e aperte Ctrl+C.");
    }
  }

  return (
    <Secao titulo="Gerar chave de acesso">
      <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
        Só aparece neste computador. Gere a chave, mande para o cliente e ele
        cola no VOX em <strong className="text-zinc-300">“Tenho uma chave de licença”</strong>.
        Funciona sem internet e não vence.
      </p>
      <div className="flex gap-2">
        <input value={cliente} onChange={(e) => setCliente(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && cliente.trim() && gerar()}
          placeholder="e-mail ou nome do cliente"
          className="min-w-0 flex-1 rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5
            text-[12px] text-zinc-100 outline-none focus:border-emerald-500" />
        <select value={maquinas} onChange={(e) => setMaquinas(Number(e.target.value))}
          title="Em quantos computadores a chave vale"
          className="rounded-md border border-zinc-700 bg-zinc-950 px-2 text-[12px] text-zinc-200">
          {[1, 2, 3, 5].map((n) => (
            <option key={n} value={n}>{n} {n === 1 ? "computador" : "computadores"}</option>
          ))}
        </select>
        <Botao variante="forte" disabled={!cliente.trim() || ocupado} onClick={gerar}>
          {ocupado ? "Gerando…" : "Gerar"}
        </Botao>
      </div>
      {erro && <p className="mt-2 text-[12px] text-red-300">{erro}</p>}
      {gerada && (
        <div className="mt-3 rounded-lg border border-emerald-900/60 bg-emerald-950/30 p-3">
          <p className="mb-1 text-[12px] text-emerald-300">
            Chave de {gerada.cliente} ({gerada.maquinas} {gerada.maquinas === 1 ? "computador" : "computadores"}):
          </p>
          <code className="block select-all break-all rounded bg-zinc-950 p-2 text-[12px] text-emerald-200">
            {gerada.chave}
          </code>
          <div className="mt-2">
            <Botao onClick={copiar}>{copiou ? "Copiada ✓" : "Copiar chave"}</Botao>
          </div>
        </div>
      )}
    </Secao>
  );
}
