import * as Ic from "../icones.jsx";

/** As bibliotecas do editor, na ordem do trilho da esquerda. */
export const BIBLIOTECAS = [
  { id: "midia", nome: "Mídia", icone: Ic.Midia, dica: "Vídeo, formato, edição automática e B-roll" },
  { id: "motion", nome: "Motion", icone: Ic.Motion, dica: "Títulos, contadores, listas, destaques e transições animados" },
  { id: "cards", nome: "Cards", icone: Ic.Cartao, dica: "Cards de notícia e manchete" },
  { id: "texto", nome: "Texto", icone: Ic.Texto, dica: "Título, lower third e o @ do perfil" },
  { id: "legendas", nome: "Legendas", icone: Ic.Legenda, dica: "Estilo da legenda e transcrição" },
  { id: "audio", nome: "Áudio", icone: Ic.Audio, dica: "Voz, silêncios e ritmo dos cortes" },
  { id: "fundo", nome: "Fundo", icone: Ic.Fundo, dica: "Cenários, desfoque e cor atrás de você" },
  { id: "modelos", nome: "Modelos", icone: Ic.Modelos, dica: "Modelos prontos e os seus" },
];

/** Coluna de icones da esquerda. Clicar abre a biblioteca; clicar de novo
 *  fecha. Embaixo: Projetos (volta ao inicio) e o chat da IA. */
export default function Trilho({ atual, aoEscolher, aoInicio, gaveta, aoGaveta, temProjeto }) {
  return (
    <nav className="flex w-14 shrink-0 flex-col items-center gap-0.5 border-r border-zinc-800 bg-zinc-900 py-2" data-trilho>
      {BIBLIOTECAS.map((b) => (
        <BotaoTrilho key={b.id} icone={b.icone} nome={b.nome} dica={b.dica} ativo={atual === b.id}
          disabled={!temProjeto} onClick={() => aoEscolher(atual === b.id ? null : b.id)} />
      ))}
      <span className="flex-1" />
      <BotaoTrilho icone={Ic.Faisca} nome="IA" dica="Editar com IA" ativo={!!gaveta}
        disabled={!temProjeto} onClick={() => aoGaveta(gaveta ? null : "agente")} />
      <BotaoTrilho icone={Ic.Casa} nome="Projetos" dica="Voltar aos projetos" onClick={aoInicio} />
    </nav>
  );
}

function BotaoTrilho({ icone: Ico, nome, dica, ativo, ...r }) {
  return (
    <button title={dica || nome} aria-label={nome} aria-pressed={!!ativo} {...r}
      className={`flex h-[52px] w-12 flex-col items-center justify-center gap-1 rounded-r1 text-[11px] transition disabled:opacity-30
        ${ativo ? "bg-zinc-800 text-emerald-300" : "text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-100"}`}>
      <Ico t={18} />
      <span>{nome}</span>
    </button>
  );
}
