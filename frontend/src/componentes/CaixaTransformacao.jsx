import { useCallback, useEffect, useRef, useState } from "react";
import { modalAberto } from "../modalAberto.js";
import { MARGEM_LATERAL, SEGURA_BASE, SEGURA_TOPO } from "../arranjo.js";

/**
 * Caixa de transformação de uma camada no preview: mover, redimensionar
 * (alças; Shift mantém a proporção), girar (alça de cima), guias magnéticas
 * (centro, bordas, áreas seguras e as outras camadas; Alt desliga o ímã) e
 * setas do teclado (1 px, Shift = 10 px).
 *
 * Tudo em coordenadas NORMALIZADAS (0 a 1 do quadro de saída), as mesmas
 * que o project.json guarda e que o render usa — por isso o que se vê aqui
 * é o que sai no MP4.
 *
 * Props:
 *  - caixa: { x, y, w, h, rot } (centro e tamanho em fração; rot em graus)
 *  - palco: { l, a } tamanho do palco em px (para converter)
 *  - selecionada: bool; aoSelecionar()
 *  - aoMudar(patch): patch parcial { x, y, w, h, rot }
 *  - podeRedimensionar, podeGirar, travada
 *  - outras: lista de caixas das demais camadas (para as guias)
 *  - formato: "9:16" | "16:9" | "1:1"
 *  - anim: estado da animação (animacao.estado): o deslize dx/dy é aplicado
 *    AQUI, fora da rotação, porque no render o overlay desloca em
 *    coordenadas da tela (o rotate vem antes); opacidade/escala ficam no
 *    conteúdo
 *  - children: o conteúdo desenhado (img/video/div)
 */
const IMA = 0.012;             // distância (fração) para o ímã pegar
const MIN = 0.04;              // menor lado em fração

export default function CaixaTransformacao({
  caixa, palco, selecionada, aoSelecionar, aoMudar, aoFimDeArraste, podeRedimensionar = true,
  podeGirar = true, travada = false, outras = [], formato = "9:16", children, rotulo, anim = null,
}) {
  const [guias, setGuias] = useState([]);
  const ref = useRef(null);
  const arr = useRef(null);
  const { x, y, w, h, rot = 0 } = caixa;

  // ---- guias magnéticas ----
  const alvos = useCallback(() => {
    const vs = [0.5, MARGEM_LATERAL, 1 - MARGEM_LATERAL];
    const hs = [0.5, SEGURA_TOPO[formato] ?? 0.1, 1 - (SEGURA_BASE[formato] ?? 0.2)];
    for (const o of outras) {
      vs.push(o.x, o.x - o.w / 2, o.x + o.w / 2);
      hs.push(o.y, o.y - o.h / 2, o.y + o.h / 2);
    }
    return { vs, hs };
  }, [outras, formato]);

  const imantar = useCallback((nx, ny, nw, nh, alt) => {
    if (alt) return { x: nx, y: ny, guias: [] };
    const { vs, hs } = alvos();
    const g = [];
    let bx = nx, by = ny;
    for (const [borda, off] of [["c", 0], ["e", -nw / 2], ["d", nw / 2]]) {
      for (const v of vs) {
        if (Math.abs(nx + off - v) < IMA) { bx = v - off; g.push({ v }); break; }
      }
      if (g.length) break;
      void borda;
    }
    for (const off of [0, -nh / 2, nh / 2]) {
      let achou = false;
      for (const v of hs) {
        if (Math.abs(ny + off - v) < IMA) { by = v - off; g.push({ h: v }); achou = true; break; }
      }
      if (achou) break;
    }
    return { x: bx, y: by, guias: g };
  }, [alvos]);

  // ---- arraste (mover / redimensionar / girar) ----
  const comecar = useCallback((modo, e) => {
    if (travada) return;
    e.preventDefault(); e.stopPropagation();
    aoSelecionar?.();
    arr.current = { modo, x0: e.clientX, y0: e.clientY, c: { x, y, w, h, rot } };
  }, [travada, aoSelecionar, x, y, w, h, rot]);

  useEffect(() => {
    const mover = (e) => {
      const a = arr.current;
      if (!a) return;
      const dx = (e.clientX - a.x0) / palco.l;
      const dy = (e.clientY - a.y0) / palco.a;
      if (a.modo === "mover") {
        if (Math.abs(dx) > 0.001 || Math.abs(dy) > 0.001) a.moveu = true;
        const r = imantar(a.c.x + dx, a.c.y + dy, a.c.w, a.c.h, e.altKey);
        setGuias(r.guias);
        aoMudar({ x: clamp(r.x, 0.02, 0.98), y: clamp(r.y, 0.02, 0.98) });
      } else if (a.modo === "girar") {
        const r = ref.current?.getBoundingClientRect();
        if (!r) return;
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        let ang = Math.atan2(e.clientY - cy, e.clientX - cx) * 180 / Math.PI + 90;
        if (e.shiftKey) ang = Math.round(ang / 15) * 15;
        if (Math.abs(ang) < 3 && !e.altKey) ang = 0;
        aoMudar({ rot: Math.round(ang * 10) / 10 });
      } else {
        // redimensionar: a alça diz quais bordas se movem
        const { l, t, r: rr, b } = a.modo;
        let nw = a.c.w, nh = a.c.h, nx = a.c.x, ny = a.c.y;
        if (rr) { nw = a.c.w + dx; nx = a.c.x + dx / 2; }
        if (l) { nw = a.c.w - dx; nx = a.c.x + dx / 2; }
        if (b) { nh = a.c.h + dy; ny = a.c.y + dy / 2; }
        if (t) { nh = a.c.h - dy; ny = a.c.y + dy / 2; }
        const prop = a.c.w / Math.max(1e-6, a.c.h);
        if (e.shiftKey || (!podeRedimensionarLivre(a))) {
          // proporcional: a largura manda
          nh = nw / prop;
          if (b) ny = a.c.y - a.c.h / 2 + nh / 2;
          if (t) ny = a.c.y + a.c.h / 2 - nh / 2;
        }
        nw = Math.max(MIN, nw); nh = Math.max(MIN, nh);
        aoMudar({ x: nx, y: ny, w: nw, h: nh });
      }
    };
    const soltar = () => {
      if (!arr.current) return;
      const a = arr.current;
      arr.current = null; setGuias([]);
      // Mexeu a mao: a posicao fica TRAVADA (a IA e o layout nao movem de
      // novo). Destravar e pelo painel de propriedades.
      if (a.modo === "mover" && a.moveu && !travada) aoMudar({ travado: true });   // clique sem mover nao trava
      aoFimDeArraste?.();
    };
    window.addEventListener("mousemove", mover);
    window.addEventListener("mouseup", soltar);
    return () => { window.removeEventListener("mousemove", mover); window.removeEventListener("mouseup", soltar); };
  }, [palco, imantar, aoMudar, aoFimDeArraste, travada]);

  // ---- setas do teclado ----
  useEffect(() => {
    if (!selecionada || travada) return undefined;
    const tecla = (e) => {
      if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) return;
      if (digitando(e) || modalAberto()) return;
      e.preventDefault();
      const passo = (e.shiftKey ? 10 : 1) / (e.key === "ArrowLeft" || e.key === "ArrowRight" ? palco.l : palco.a);
      const d = { ArrowLeft: [-passo, 0], ArrowRight: [passo, 0], ArrowUp: [0, -passo], ArrowDown: [0, passo] }[e.key];
      aoMudar({ x: clamp(x + d[0], 0.02, 0.98), y: clamp(y + d[1], 0.02, 0.98), travado: true });
    };
    // Fase de CAPTURA: o atalho do App (setas = andar um quadro) roda na fase
    // de bolha e, ao mudar o tempo, re-renderiza o preview; a re-renderizacao
    // tiraria este ouvinte antes de ele receber a tecla. Na captura, a camada
    // selecionada recebe a seta primeiro, sempre.
    window.addEventListener("keydown", tecla, true);
    return () => window.removeEventListener("keydown", tecla, true);
  }, [selecionada, travada, x, y, palco, aoMudar]);

  const dxA = (anim?.dx || 0) * palco.l, dyA = (anim?.dy || 0) * palco.a;
  const estilo = {
    position: "absolute", left: `${x * 100}%`, top: `${y * 100}%`,
    width: `${w * 100}%`, height: `${h * 100}%`,
    transform: `translate(-50%, -50%) translate(${dxA}px, ${dyA}px) rotate(${rot}deg)`,
    cursor: travada ? "not-allowed" : "move",
  };
  const alcas = podeRedimensionar && !travada ? [
    ["nw", { l: 1, t: 1 }, "-top-1 -left-1 cursor-nwse-resize"],
    ["n", { t: 1 }, "-top-1 left-1/2 -translate-x-1/2 cursor-ns-resize"],
    ["ne", { r: 1, t: 1 }, "-top-1 -right-1 cursor-nesw-resize"],
    ["e", { r: 1 }, "top-1/2 -right-1 -translate-y-1/2 cursor-ew-resize"],
    ["se", { r: 1, b: 1 }, "-bottom-1 -right-1 cursor-nwse-resize"],
    ["s", { b: 1 }, "-bottom-1 left-1/2 -translate-x-1/2 cursor-ns-resize"],
    ["sw", { l: 1, b: 1 }, "-bottom-1 -left-1 cursor-nesw-resize"],
    ["w", { l: 1 }, "top-1/2 -left-1 -translate-y-1/2 cursor-ew-resize"],
  ] : [];

  return (
    <>
      <div ref={ref} style={estilo} onMouseDown={(e) => comecar("mover", e)}
        data-camada={rotulo}
        className={selecionada ? "outline outline-2 outline-emerald-400" : "hover:outline hover:outline-1 hover:outline-emerald-400/50"}>
        {children}
        {selecionada && (
          <>
            {alcas.map(([k, modo, cls]) => (
              <span key={k} onMouseDown={(e) => comecar(modo, e)}
                className={`absolute h-2.5 w-2.5 rounded-sm bg-emerald-400 ${cls}`} />
            ))}
            {podeGirar && !travada && (
              <span onMouseDown={(e) => comecar("girar", e)} title="girar (Shift: de 15 em 15°)"
                className="absolute -top-7 left-1/2 h-3 w-3 -translate-x-1/2 cursor-grab rounded-full border-2 border-emerald-400 bg-zinc-950" />
            )}
            <span className="absolute -top-6 right-0 rounded bg-emerald-400 px-1.5 py-0.5 text-[11px] font-semibold text-zinc-950">
              {travada ? "travado" : rotulo}
            </span>
          </>
        )}
      </div>
      {guias.map((g, i) => g.v != null
        ? <div key={i} className="pointer-events-none absolute top-0 h-full w-px bg-fuchsia-400/80" style={{ left: `${g.v * 100}%` }} />
        : <div key={i} className="pointer-events-none absolute left-0 h-px w-full bg-fuchsia-400/80" style={{ top: `${g.h * 100}%` }} />)}
    </>
  );
}

function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
function podeRedimensionarLivre(a) { return a.livre !== false; }
function digitando(e) {
  const alvo = (e.composedPath?.()[0]) || e.target;
  return alvo && alvo.nodeType === 1 && (["INPUT", "TEXTAREA", "SELECT"].includes(alvo.tagName) || alvo.isContentEditable);
}
