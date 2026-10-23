import { descreverJob, resumirFila } from "../../estudio.js";

/** "Acontecendo agora": o que a fila central de encodes esta fazendo. Mostra
 *  quem roda, quem espera (e por que) e em qual projeto o agente de IA esta
 *  editando. Falha de leitura aparece escrita, nunca some calada. */
export default function FeedFila({ fila, erro, indisponivel, nomeProjeto }) {
  const r = resumirFila(fila);

  return (
    <section aria-labelledby="e-feed" data-feed
      className="rounded-r3 border border-[var(--e-linha)] bg-[var(--e-papel)] p-4 e-sombra">
      <div className="mb-3 flex items-center gap-2">
        <span aria-hidden="true"
          className={`h-2 w-2 rounded-full ${r.ocupada ? "e-pulso bg-[var(--e-verde)]" : "bg-[var(--e-linha-forte)]"}`} />
        <h2 id="e-feed" className="e-titulo text-[16px] font-semibold">Acontecendo agora</h2>
      </div>

      {erro && (
        <p role="alert" className="mb-3 rounded-r1 border e-borda-perigo bg-[var(--e-perigo-tinta)] p-2 text-[12px] text-[var(--e-perigo)]">
          Não consegui ler a fila: {erro}
        </p>
      )}

      {indisponivel && (
        <p className="text-[12px] text-[var(--e-mudo)]">
          Esta versão do VOX ainda não tem a fila central. Quando tiver, o que estiver sendo renderizado aparece aqui.
        </p>
      )}

      {!indisponivel && !fila && !erro && (
        <p className="text-[12px] text-[var(--e-mudo)]" role="status">Lendo a fila…</p>
      )}

      {!indisponivel && fila && !r.ocupada && (
        <p className="text-[12px] text-[var(--e-mudo)]">
          Nada rodando. Quando o VOX começar uma cópia de edição, prévia ou exportação, ela aparece aqui.
        </p>
      )}

      {r.presencas.length > 0 && (
        <ul className="mb-2 space-y-1.5">
          {r.presencas.map((p) => (
            <li key={`${p.tipo}-${p.projeto}`}
              className="rounded-r1 bg-[var(--e-verde-tinta)] px-2.5 py-1.5 text-[12px] text-[var(--e-verde)]">
              O {p.tipo} está editando <strong>{nomeProjeto(p.projeto)}</strong>
            </li>
          ))}
        </ul>
      )}

      {r.rodando.length > 0 && (
        <ul className="space-y-1.5" aria-label="Rodando">
          {r.rodando.map((j) => (
            <li key={j.id} className="flex items-start gap-2 text-[12px]">
              <span aria-hidden="true" className="e-pulso mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--e-verde)]" />
              <span><strong className="font-semibold">Rodando</strong> · {descreverJob(j, nomeProjeto)}</span>
            </li>
          ))}
        </ul>
      )}

      {r.esperando.length > 0 && (
        <ul className="mt-2 space-y-1.5" aria-label="Esperando">
          {r.esperando.map((j) => (
            <li key={j.id} className="text-[12px] text-[var(--e-tinta-2)]">
              <span className="font-semibold">Na fila</span> · {descreverJob(j, nomeProjeto)}
              {j.motivo && <span className="block text-[11px] text-[var(--e-mudo)]">{j.motivo}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
