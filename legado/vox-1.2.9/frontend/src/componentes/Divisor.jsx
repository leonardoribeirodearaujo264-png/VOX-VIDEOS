import { useCallback, useEffect, useRef } from "react";

/** Barra que redimensiona a timeline arrastando.
 *
 *  A timeline tinha altura fixa de 190 px. Numa tela de notebook as tres
 *  trilhas ficavam espremidas e a de legenda encostava na borda da janela --
 *  dava para ver, mas nao para trabalhar. Agora o usuario decide.
 *
 *  A altura e guardada no navegador porque e preferencia de quem edita, nao
 *  do projeto: vale para todos os videos da mesma maquina.
 */
export default function Divisor({ altura, aoMudar, min = 150, max = 600 }) {
  const arrastando = useRef(false);

  const mover = useCallback((e) => {
    if (!arrastando.current) return;
    const nova = Math.round(window.innerHeight - e.clientY);
    aoMudar(Math.max(min, Math.min(max, nova)));
  }, [aoMudar, min, max]);

  useEffect(() => {
    const soltar = () => {
      if (!arrastando.current) return;
      arrastando.current = false;
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
    window.addEventListener("mousemove", mover);
    window.addEventListener("mouseup", soltar);
    return () => {
      window.removeEventListener("mousemove", mover);
      window.removeEventListener("mouseup", soltar);
    };
  }, [mover]);

  return (
    <div
      onMouseDown={() => {
        arrastando.current = true;
        document.body.style.cursor = "row-resize";
        document.body.style.userSelect = "none";
      }}
      onDoubleClick={() => aoMudar(altura > 300 ? 210 : 380)}
      title="Arraste para mudar a altura da timeline. Duplo clique alterna."
      className="group relative h-2 shrink-0 cursor-row-resize border-t
        border-zinc-800 bg-zinc-900/60 transition hover:bg-emerald-500/20">
      <span className="absolute left-1/2 top-1/2 h-0.5 w-10 -translate-x-1/2
        -translate-y-1/2 rounded-full bg-zinc-700 transition
        group-hover:bg-emerald-400" />
    </div>
  );
}
