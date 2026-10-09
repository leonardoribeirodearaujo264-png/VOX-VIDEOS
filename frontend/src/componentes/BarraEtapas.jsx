import * as Ic from "../icones.jsx";
import { Botao } from "../ui.jsx";

/** Barra de estado e proximo passo.
 *
 *  Existe porque abrir um projeto deixava o usuario diante de cinco abas sem
 *  dizer o que fazer primeiro: a galeria mostrava cards vazios, a timeline
 *  dizia "transcreva para ver os blocos" e nada indicava por onde comecar.
 *  Aqui o estado fica a vista e sempre ha UM botao obvio.
 */
export default function BarraEtapas({ projeto, ocupado, aoIrPara, aoTranscrever,
  aoAuto, aoExportar }) {
  if (!projeto) return null;
  const e = projeto.etapas || {};
  const temEstilo = !!projeto.legenda?.estilo;

  const passos = [
    { k: "proxy", nome: "Pré-visualização", ok: !!e.proxy, aba: null },
    { k: "transcricao", nome: "Transcrição", ok: !!e.transcricao, aba: "legendas" },
    { k: "estilo", nome: "Estilo", ok: temEstilo, aba: "estilos" },
    { k: "render", nome: "Vídeo final", ok: !!e.render, aba: null },
  ];

  // um unico proximo passo, na ordem em que faz sentido
  let acao;
  if (!e.proxy) {
    acao = { rotulo: "preparando o vídeo…", travado: true, icone: Ic.Filme };
  } else if (!e.transcricao) {
    acao = { rotulo: "Transcrever", icone: Ic.Onda, fn: aoTranscrever,
             dica: "Reconhece a fala nesta máquina. É o que libera as legendas." };
  } else if (!temEstilo) {
    acao = { rotulo: "Escolher estilo", icone: Ic.Camada,
             fn: () => aoIrPara("estilos"),
             dica: "Passe o mouse nos cards para ver cada um no seu vídeo." };
  } else {
    acao = { rotulo: "Exportar vídeo", icone: Ic.Exportar, fn: aoExportar,
             dica: "Gera o MP4 final em 1080x1920." };
  }

  const rodando = !!ocupado && ocupado !== "proxy";

  return (
    <div className="flex shrink-0 items-center gap-3 border-b border-zinc-800
      bg-zinc-900/50 px-3 py-1.5">
      <div className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto">
        {passos.map((p, i) => (
          <div key={p.k} className="flex shrink-0 items-center gap-1">
            {i > 0 && <span className="mx-0.5 text-zinc-700">›</span>}
            <button disabled={!p.aba} onClick={() => p.aba && aoIrPara(p.aba)}
              className={`flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px]
                transition ${p.aba ? "hover:bg-zinc-800" : "cursor-default"}`}>
              <span className={`grid h-4 w-4 shrink-0 place-items-center rounded-full
                ${p.ok ? "bg-emerald-500 text-zinc-950" : "bg-zinc-800 text-zinc-600"}`}>
                {p.ok ? <Ic.Ok t={10} /> : <span className="h-1 w-1 rounded-full bg-current" />}
              </span>
              <span className={p.ok ? "text-zinc-300" : "text-zinc-500"}>{p.nome}</span>
            </button>
          </div>
        ))}
      </div>

      <Botao variante="fantasma" icone={Ic.Faisca} onClick={aoAuto}
        disabled={rodando || !projeto.etapas?.proxy}
        dica="Analisa o áudio, transcreve, monta os blocos e aplica um estilo — tudo de uma vez, para você revisar depois.">
        Fazer tudo
      </Botao>
      <Botao variante="forte" icone={acao.icone} onClick={acao.fn} dica={acao.dica}
        disabled={acao.travado || rodando}>
        {acao.rotulo}
      </Botao>
    </div>
  );
}
