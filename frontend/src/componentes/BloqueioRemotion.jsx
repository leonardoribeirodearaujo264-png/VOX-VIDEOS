import { Botao } from "../ui.jsx";

/**
 * Aviso pequeno, reutilizável, para onde uma função está bloqueada por
 * falta do Remotion (edição automática, modelos, três versões).
 *
 * `estado` é o GET /api/remotion/estado (opcional: com `instalando`, o
 * texto vira "instalando" e o botão abre o progresso); `aoInstalar` abre o
 * modal PrimeiraAbertura, que é quem de fato instala.
 */
export default function BloqueioRemotion({ estado, aoInstalar, className = "" }) {
  const instalando = !!estado?.instalando;
  return (
    <div role="status"
      className={`rounded-md border border-amber-500/30 bg-amber-500/5 p-2.5 text-[10px]
        leading-relaxed text-amber-200/90 ${className}`}>
      {instalando ? (
        <p>
          <strong className="text-amber-200">Motion graphics está sendo instalado.</strong>{" "}
          A edição automática e os modelos ficam disponíveis quando terminar.
        </p>
      ) : (
        <p>
          <strong className="text-amber-200">Motion graphics não instalado.</strong>{" "}
          Edição automática e modelos precisam dele.
        </p>
      )}
      {aoInstalar && (
        <Botao variante="forte" onClick={aoInstalar} className="mt-2">
          {instalando ? "Ver progresso" : "Instalar agora"}
        </Botao>
      )}
    </div>
  );
}
