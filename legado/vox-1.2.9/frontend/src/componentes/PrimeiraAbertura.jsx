import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Botao } from "../ui.jsx";

/**
 * Primeira abertura: o Remotion (motion graphics) é obrigatório para a
 * edição automática e para os modelos, e NÃO vem com o VOX. Este modal
 * mostra os termos, pede o aceite e instala com progresso por etapas.
 *
 * Props: `estado` (o GET /api/remotion/estado), `aoFechar` ("Instalar
 * depois" ou fechar), `aoInstalado(estadoNovo)` quando a tarefa terminou
 * bem. O App decide quando abrir (estado.pronto === false e não aceito) e
 * guarda o estado global; aqui só a conversa com /api/remotion.
 *
 * Nada é escondido: falha mostra o motivo que veio da tarefa e um botão
 * "Tentar de novo"; cancelar mata o download na hora e o que já baixou é
 * reaproveitado na próxima tentativa.
 */

const TEXTO_PADRAO = {
  aviso_licenca: "O Remotion é um software de terceiros, da Remotion AG, com licença própria. "
    + "É gratuito para pessoa física e para empresas de até 3 pessoas. Empresas maiores "
    + "precisam comprar a licença diretamente da Remotion. O VOX Videos não distribui o "
    + "Remotion nem paga essa licença: ao instalar, o VOX baixa o Node.js, os pacotes do "
    + "Remotion e o Chrome Headless Shell para o seu computador.",
  link_licenca: "https://www.remotion.pro/license",
  download_estimado_mb: 220,
};

/** Barra de progresso de uma tarefa com etapas. A mesma daqui é usada em
 *  Configuração → Motion graphics (PainelConfig), para a instalação ter uma
 *  cara só. */
export function ProgressoInstalacao({ tarefa, downloadMb, aoCancelar }) {
  if (!tarefa) return null;
  const etapa = tarefa.etapas?.[tarefa.etapa];
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
      <p className="text-[12px] text-zinc-200">
        {etapa?.nome || "instalando"}{tarefa.mensagem ? ` — ${tarefa.mensagem}` : ""}
      </p>
      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
        <div className="h-full bg-emerald-400 transition-all"
          style={{ width: `${Math.round((tarefa.progresso || 0) * 100)}%` }} />
      </div>
      <div className="mt-2 flex items-center gap-2">
        <span className="text-[11px] text-zinc-500">
          etapa {(tarefa.etapa ?? 0) + 1} de {tarefa.etapas?.length ?? "?"}
          {downloadMb ? ` · download total ≈ ${downloadMb} MB` : ""}
        </span>
        <span className="flex-1" />
        {aoCancelar && <Botao variante="perigo" onClick={aoCancelar}>Cancelar</Botao>}
      </div>
    </div>
  );
}

/** Os termos, o aceite e os botões. Sem estado próprio de propósito: o
 *  teste renderiza estático e confere que "Instalar agora" só habilita com
 *  o aceite marcado. */
export function TermosRemotion({ estado, aceitei, aoAceitar, aoInstalar, aoDepois, ocupado }) {
  const e = { ...TEXTO_PADRAO, ...(estado || {}) };
  return (
    <div>
      <p className="text-[12px] leading-relaxed text-zinc-300">
        A <strong className="text-zinc-100">edição automática</strong> e os{" "}
        <strong className="text-zinc-100">modelos</strong> do VOX usam o Remotion para os
        gráficos animados (títulos, lower thirds, contadores, cards). Ele não vem com o
        VOX: é instalado agora, no seu computador, se você aceitar os termos abaixo. O
        restante do editor (corte, legenda, zoom, ícones simples, exportação) funciona
        sem ele.
      </p>

      <div className="mt-3 rounded-lg border border-amber-900/60 bg-amber-950/30 p-3">
        <p className="text-[12px] font-semibold text-amber-200">Termos do Remotion (software de terceiros)</p>
        <p className="mt-1 text-[12px] leading-relaxed text-amber-100/90">{e.aviso_licenca}</p>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-[12px] leading-relaxed text-amber-100/90">
          <li>Gratuito para pessoa física e para empresas de até 3 pessoas.</li>
          <li>
            Empresas maiores precisam comprar a licença na Remotion:{" "}
            <a href={e.link_licenca} target="_blank" rel="noreferrer"
              className="text-amber-300 underline">{e.link_licenca}</a>
          </li>
          <li>
            O VOX baixa o Node.js (nodejs.org), os pacotes do Remotion (npm) e o Chrome
            Headless Shell para este computador (≈ {e.download_estimado_mb} MB). Nada do
            seu vídeo é enviado a ninguém.
          </li>
        </ul>
        <label className="mt-3 flex items-start gap-2 text-[12px] text-amber-100">
          <input type="checkbox" checked={!!aceitei}
            onChange={(ev) => aoAceitar?.(ev.target.checked)} className="mt-0.5" />
          Li e aceito: a licença do Remotion é minha responsabilidade, e o VOX vai baixar e
          instalar esses componentes neste computador.
        </label>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <Botao variante="forte" onClick={aoInstalar} disabled={!aceitei || !!ocupado}>
          {ocupado ? "começando…" : "Instalar agora"}
        </Botao>
        <Botao onClick={aoDepois}>Instalar depois</Botao>
      </div>
      <p className="mt-2 text-[11px] text-zinc-500">
        Se instalar depois, a edição automática e os modelos ficam bloqueados até você
        instalar em Configuração → Motion graphics.
      </p>
    </div>
  );
}

export default function PrimeiraAbertura({ estado, aoFechar, aoInstalado }) {
  const [aceitei, setAceitei] = useState(false);
  const [tarefa, setTarefa] = useState(null);
  const [erro, setErro] = useState(null);
  const [ocupado, setOcupado] = useState(false);

  // instalação já em curso (a pessoa fechou e reabriu o VOX): só acompanha
  useEffect(() => {
    if (estado?.instalando && !tarefa) {
      api.tarefa(estado.instalando).then(setTarefa).catch(() => {});
    }
  }, [estado?.instalando, tarefa]);

  // acompanha a tarefa até terminar
  useEffect(() => {
    if (!tarefa || tarefa.estado !== "rodando") return undefined;
    let vivo = true;
    const tick = async () => {
      try {
        const t = await api.tarefa(tarefa.id);
        if (!vivo) return;
        setTarefa(t);
        if (t.estado === "ok") {
          let novo = null;
          try { novo = await api.remotionEstado(); } catch { /* a tela segue com o que tem */ }
          aoInstalado?.(novo || { ...estado, aceito: true, pronto: true, instalando: null });
        } else if (t.estado !== "rodando") {
          setErro(t.erro || "a instalação não terminou");
        }
      } catch (e) {
        if (vivo) setErro(e.message);
      }
    };
    const h = setInterval(tick, 1500);
    return () => { vivo = false; clearInterval(h); };
  }, [tarefa, estado, aoInstalado]);

  async function instalar() {
    setErro(null);
    setOcupado(true);
    try {
      setTarefa(await api.remotionAtivar());
    } catch (e) {
      setErro(e.message);
    } finally {
      setOcupado(false);
    }
  }

  async function cancelar() {
    if (!tarefa) return;
    try { await api.cancelarTarefa(tarefa.id); } catch (e) { setErro(e.message); }
  }

  const instalando = tarefa?.estado === "rodando";

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4"
      role="dialog" aria-modal="true" aria-labelledby="primeira-abertura-titulo">
      <div className="w-full max-w-lg rounded-xl border border-zinc-800 bg-zinc-900 p-5 shadow-2xl">
        <h2 id="primeira-abertura-titulo" className="text-[15px] font-semibold text-zinc-100">
          Antes de começar: motion graphics (Remotion)
        </h2>

        {instalando ? (
          <div className="mt-3">
            <ProgressoInstalacao tarefa={tarefa} downloadMb={estado?.download_estimado_mb}
              aoCancelar={cancelar} />
            <p className="mt-2 text-[11px] text-zinc-500">
              Você pode fechar esta janela: a instalação continua e a Configuração mostra o
              andamento.
            </p>
            <div className="mt-2">
              <Botao onClick={aoFechar}>Fechar e continuar instalando</Botao>
            </div>
          </div>
        ) : erro ? (
          <div className="mt-3">
            <p className="rounded-lg border border-red-900/60 bg-red-950/30 p-3 text-[12px]
              leading-relaxed text-red-200">
              <strong>A instalação não terminou.</strong> {erro}
            </p>
            <p className="mt-2 text-[11px] text-zinc-500">
              O que já foi baixado fica guardado e é reaproveitado ao tentar de novo. Se
              repetir, confira a internet e o espaço em disco (≈ {estado?.download_estimado_mb
                || TEXTO_PADRAO.download_estimado_mb} MB).
            </p>
            <div className="mt-3 flex gap-2">
              <Botao variante="forte" onClick={instalar} disabled={ocupado}>
                {ocupado ? "começando…" : "Tentar de novo"}
              </Botao>
              <Botao onClick={aoFechar}>Instalar depois</Botao>
            </div>
          </div>
        ) : (
          <div className="mt-3">
            <TermosRemotion estado={estado} aceitei={aceitei} aoAceitar={setAceitei}
              aoInstalar={instalar} aoDepois={aoFechar} ocupado={ocupado} />
          </div>
        )}
      </div>
    </div>
  );
}
