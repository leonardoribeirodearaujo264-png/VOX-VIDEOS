import { useEffect, useRef, useState } from "react";

/**
 * Pedido por áudio: clica, fala, clica de novo. A gravação vai para
 * POST /api/ditado, que transcreve NESTE computador (o mesmo modelo das
 * legendas, sem internet) e o texto entra na caixa do pedido para a pessoa
 * conferir antes de mandar. Ao começar a gravar, /api/ditado/preparar já
 * carrega o modelo: quando a pessoa termina de falar, ele está pronto.
 */
export function mensagemMicrofone(erro) {
  const nome = erro?.name || "";
  if (nome === "NotAllowedError" || nome === "SecurityError")
    return "O Windows não deixou o VOX usar o microfone. Libere em Configurações do Windows > Privacidade > Microfone e tente de novo.";
  if (nome === "NotFoundError" || nome === "OverconstrainedError")
    return "Nenhum microfone encontrado. Conecte um microfone (ou fone com microfone) e tente de novo.";
  if (nome === "NotReadableError")
    return "O microfone está sendo usado por outro programa. Feche o outro programa e tente de novo.";
  return "Não consegui gravar: " + (erro?.message || "erro desconhecido");
}

export function relogio(s) {
  const m = Math.floor(s / 60);
  return `${m}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

export default function BotaoDitado({ aoTexto, aoErro, desligado }) {
  const [estado, setEstado] = useState("parado");   // parado | gravando | transcrevendo
  const [segundos, setSegundos] = useState(0);
  const grav = useRef(null);

  useEffect(() => () => {                         // fechou a gaveta gravando: solta o microfone
    const g = grav.current;
    if (g) { clearInterval(g.relogio); g.stream.getTracks().forEach((t) => t.stop()); }
  }, []);

  async function comecar() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      aoErro?.(mensagemMicrofone(e));
      return;
    }
    fetch("/api/ditado/preparar", { method: "POST" }).catch(() => {});
    const pedacos = [];
    const rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => { if (e.data.size) pedacos.push(e.data); };
    rec.onstop = () => enviar(new Blob(pedacos, { type: rec.mimeType || "audio/webm" }));
    const inicio = Date.now();
    grav.current = { rec, stream, relogio: setInterval(() => {
      const s = (Date.now() - inicio) / 1000;
      setSegundos(s);
      if (s >= 295) parar();                      // o servidor aceita até 5 min
    }, 250) };
    setSegundos(0);
    setEstado("gravando");
    rec.start();
  }

  function parar() {
    const g = grav.current;
    if (!g) return;
    grav.current = null;
    clearInterval(g.relogio);
    setEstado("transcrevendo");
    g.rec.stop();
    g.stream.getTracks().forEach((t) => t.stop());
  }

  async function enviar(blob) {
    try {
      const fd = new FormData();
      fd.append("file", blob, "fala.webm");
      const r = await fetch("/api/ditado", { method: "POST", body: fd });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `erro ${r.status}`);
      aoTexto?.(d.texto);
    } catch (e) {
      aoErro?.(e.message);
    } finally {
      setEstado("parado");
    }
  }

  const gravando = estado === "gravando";
  const titulo = gravando ? "Clique para parar e transcrever"
    : estado === "transcrevendo" ? "Transcrevendo neste computador…"
      : "Falar o pedido (clique, fale e clique de novo)";
  return (
    <button type="button" data-ditado={estado} title={titulo} aria-label={titulo}
      disabled={desligado || estado === "transcrevendo"}
      onClick={() => (gravando ? parar() : comecar())}
      className={`flex shrink-0 items-center gap-1 self-end rounded-lg border px-2 py-2 text-[11px] disabled:opacity-50 ${
        gravando ? "animate-pulse border-red-700 bg-red-950/60 text-red-200"
          : "border-zinc-700 text-zinc-400 hover:border-emerald-700 hover:text-emerald-200"}`}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="9" y="2" width="6" height="12" rx="3" />
        <path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8" />
      </svg>
      {gravando && <span className="tabular-nums">{relogio(segundos)}</span>}
      {estado === "transcrevendo" && <span>…</span>}
    </button>
  );
}
