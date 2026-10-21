/** Vazio, carregando e erro no tema claro da tela de inicio. Mesmo contrato do
 *  `Estado` de ui.jsx (tipo, titulo, acao, aoAcao, data-estado), com as cores
 *  do Estúdio: o `Estado` escuro usa texto quase branco e some no fundo creme. */
export default function EstadoClaro({ tipo = "vazio", titulo, children, acao, aoAcao, className = "" }) {
  const cor = tipo === "erro"
    ? "e-borda-perigo bg-[var(--e-perigo-tinta)] text-[var(--e-perigo)]"
    : tipo === "carregando"
      ? "border-[var(--e-linha)] bg-[var(--e-papel)] text-[var(--e-tinta-2)]"
      : "border-dashed border-[var(--e-linha-forte)] bg-transparent text-[var(--e-mudo)]";
  return (
    <div className={`rounded-r2 border p-3 text-[12px] leading-relaxed ${cor} ${className}`}
      data-estado={tipo} role={tipo === "erro" ? "alert" : tipo === "carregando" ? "status" : undefined}>
      {titulo && <p className="mb-0.5 text-[13px] font-semibold text-[var(--e-tinta)]">{titulo}</p>}
      {children && <div>{children}</div>}
      {acao && (
        <button onClick={aoAcao}
          className="mt-2 rounded-full border border-[var(--e-linha-forte)] px-3 py-1 text-[12px] font-semibold text-[var(--e-tinta)] hover:bg-[var(--e-papel-2)]">
          {acao}
        </button>
      )}
    </div>
  );
}
