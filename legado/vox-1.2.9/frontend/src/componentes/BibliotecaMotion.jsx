import { useEffect, useState } from "react";
import { Estado } from "../ui.jsx";

/** Bibliotecas Motion, Cards e Texto do trilho.
 *
 *  Motion e Cards são ferramentas para o que JÁ está no vídeo: listam os
 *  cards/motions (do projeto no modo à mão, ou das camadas da versão da IA
 *  escolhida), levam o cursor ao item com um clique e pedem um novo à IA.
 *  O texto de um motion/card só muda pela IA (o Remotion renderiza de novo),
 *  então modelos com texto de exemplo ("Manchete da notícia", "3000 presos")
 *  saíram daqui: entravam no vídeo com um texto que a pessoa não conseguia
 *  trocar. Ficam só os prontos que não têm texto.
 *
 *  Texto continua com o catálogo (título, lower third). Cada item entra no
 *  instante atual com um clique ou é arrastado para o preview / timeline;
 *  carrega `application/x-vox-item` com o pedido que `adicionar_motion` entende. */
const GRUPOS = {
  motion: ["destaque", "juridico", "transicao"],
  cards: [],
  texto: ["titulo", "lower_third"],
};

const EXEMPLOS = {
  titulo: { texto: "*Título* forte", entrada: "pop" },
  lower_third: { nome: "Seu nome", cargo: "Advogada" },
  contador: { de: 0, ate: 3000, sufixo: " presos" },
  checklist: { itens: ["Primeiro ponto", "Segundo ponto", "Terceiro"] },
  destaque: { forma: "sublinhado" },
  juridico: { icone: "balanca" },
  transicao: { efeito: "wipe" },
  card_noticia: { titulo: "Manchete da notícia", veiculo: "Veículo", data: "2026-10-12", variante: "manchete" },
};

/** Começo do pedido que a gaveta "Editar com IA" recebe. */
export const PEDIDO_IA = { cards: "Cria um card sobre ", motion: "Cria um motion de " };

export function pedidoDoItem(tipo, extra = {}, tempoAtual = 0, duracao = 0) {
  const dur = tipo === "transicao" ? 0.6 : 3.5;
  const t0 = Math.max(0, Math.min(tempoAtual, Math.max(0, (duracao || 1e9) - dur)));
  return { tipo, t0: +t0.toFixed(2), t1: +Math.min(t0 + dur, duracao || t0 + dur).toFixed(2), ...(EXEMPLOS[tipo] || {}), ...extra };
}

/** "5,8–10,8 s" */
export function faixaTempo(t0, t1) {
  const f = (n) => (+n || 0).toFixed(1).replace(".", ",");
  return `${f(t0)}–${f(t1)} s`;
}

const ehManchete = (arq) => /manchete/i.test(String(arq || ""));
const pareceCard = (txt) => /card|manchete|not[ií]cia/i.test(String(txt || ""));

/** Os cards/motions que estão no vídeo, em ordem de tempo.
 *  - versão da IA escolhida (`edicao`): das camadas (saida_t0/saida_t1), só leitura;
 *  - senão: de `projeto.motion` e `projeto.elementos`, com a chave de seleção
 *    da trilha EL da timeline ("motion:<id>" / "elemento:<id>"). */
export function itensNoVideo(grupo, { projeto, edicao } = {}) {
  const querCard = grupo === "cards";
  let itens = [];
  if (edicao) {
    (edicao.camadas || []).forEach((c, i) => {
      if (c?.saida_t0 == null || c?.saida_t1 == null) return;
      const card = c.modelo === "card_noticia" || ehManchete(c.arquivo) || pareceCard(c.rotulo);
      if (card !== querCard) return;
      itens.push({ id: c.id || `c${i}`, chave: null, rotulo: c.rotulo || c.modelo || c.tipo || "camada",
        t0: +c.saida_t0, t1: +c.saida_t1 });
    });
  } else {
    (projeto?.motion || []).forEach((m) => {
      const card = m.tipo === "card_noticia";
      if (card !== querCard) return;
      const p = m.props || {};
      itens.push({ id: m.id, chave: "motion:" + m.id, estado: m.estado,
        rotulo: m.rotulo || p.titulo || p.texto || p.nome || NOMES[m.tipo] || m.tipo || "motion",
        t0: +m.t0 || 0, t1: +m.t1 || 0 });
    });
    (projeto?.elementos || []).forEach((el) => {
      const card = ehManchete(el.arquivo);
      if (card !== querCard) return;
      itens.push({ id: el.id, chave: "elemento:" + el.id,
        rotulo: el.rotulo || (card ? "manchete" : el.icone || "imagem"), t0: +el.t0 || 0, t1: +el.t1 || 0 });
    });
  }
  return itens.sort((a, b) => a.t0 - b.t0);
}

/** Lista do que está no vídeo + botão "Pedir à IA". Sem hooks, de propósito:
 *  os testes chamam a função e clicam nos elementos devolvidos. */
export function NoVideo({ grupo, projeto, edicao, aoIr, aoIrVersao, aoPedirIA }) {
  const itens = itensNoVideo(grupo, { projeto, edicao });
  const nome = grupo === "cards" ? "card" : "motion";
  return (
    <div className="space-y-2" data-no-video={grupo}>
      <button onClick={() => aoPedirIA?.(PEDIDO_IA[grupo] || "")} data-acao="pedir-ia"
        className="w-full rounded-r1 bg-emerald-500 px-3 py-2 text-[12px] font-semibold text-zinc-950 hover:bg-emerald-400">
        Pedir à IA
      </button>
      <p className="text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
        {grupo === "cards" ? "Cards no vídeo" : "Motions no vídeo"}
      </p>
      {edicao && (
        <p className="text-[11px] text-zinc-500" data-dica-versao>
          Versão da IA: só para ver. Para editar, abra no modo à mão.
        </p>
      )}
      {!itens.length && (
        <p className="text-[11px] text-zinc-500" data-vazio>
          Nenhum {nome} no vídeo ainda. Peça à IA para criar um.
        </p>
      )}
      {itens.map((it) => (
        <button key={it.id} data-item-video={it.id}
          onClick={() => (edicao ? aoIrVersao?.(it.t0) : aoIr?.(it.t0, it.chave))}
          title={edicao ? "Leva o cursor até aqui" : "Leva o cursor até aqui e seleciona"}
          className="flex w-full items-center gap-2 rounded-r1 border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-left transition hover:border-zinc-600">
          <span className="min-w-0 flex-1 truncate text-[12px] text-zinc-100">{it.rotulo}</span>
          {it.estado === "falhou" && <span className="text-[11px] text-red-300">falhou</span>}
          <span className="shrink-0 text-[11px] tabular-nums text-zinc-400">{faixaTempo(it.t0, it.t1)}</span>
        </button>
      ))}
    </div>
  );
}

export default function BibliotecaMotion({ grupo, tempoAtual, duracao, aoAdicionar, ocupado, bloqueio, aoInstalar,
  aoPesquisarNoticia, catalogo, carregando, erro, aoTentarDeNovo,
  projeto, edicao, aoIr, aoIrVersao, aoPedirIA }) {
  const tipos = (catalogo || []).filter((t) => (GRUPOS[grupo] || []).includes(t.tipo));
  const ferramenta = grupo === "cards" || grupo === "motion";
  const arrastar = (e, pedido) => {
    e.dataTransfer.setData("application/x-vox-item", JSON.stringify(pedido));
    e.dataTransfer.effectAllowed = "copy";
  };
  return (
    <div className="space-y-3 p-3" data-biblioteca={grupo}>
      {ferramenta && (
        <NoVideo grupo={grupo} projeto={projeto} edicao={edicao} aoIr={aoIr} aoIrVersao={aoIrVersao} aoPedirIA={aoPedirIA} />
      )}

      {grupo === "cards" && aoPesquisarNoticia && (
        <button onClick={aoPesquisarNoticia} data-acao="pesquisar-noticia"
          className="w-full rounded-r1 border border-zinc-700 px-3 py-1.5 text-[12px] text-emerald-300 hover:border-emerald-600">
          Pesquisar notícia com a IA
        </button>
      )}

      {grupo !== "cards" && (
        <>
          {bloqueio && (
            <Estado tipo="erro" titulo="Motion graphics não instalado" acao="Instalar agora" aoAcao={aoInstalar}>
              {bloqueio}
            </Estado>
          )}
          {carregando && <Estado tipo="carregando" titulo="Carregando a biblioteca…" />}
          {erro && <Estado tipo="erro" titulo="Não consegui carregar a biblioteca" acao="Tentar de novo" aoAcao={aoTentarDeNovo}>{erro}</Estado>}
          {grupo === "motion" && !edicao && tipos.length > 0 && (
            <p className="pt-1 text-[11px] font-semibold uppercase tracking-wide text-zinc-500">Prontos, sem texto</p>
          )}
          {grupo === "texto" && !carregando && !erro && !tipos.length && (
            <Estado tipo="vazio" titulo="Nada aqui ainda">A biblioteca não devolveu itens deste grupo.</Estado>
          )}
          {!(grupo === "motion" && edicao) && tipos.map((t) => (
            <div key={t.tipo} draggable onDragStart={(e) => arrastar(e, pedidoDoItem(t.tipo, {}, tempoAtual, duracao))}
              className="cursor-grab rounded-r2 border border-zinc-800 bg-zinc-900 p-3 transition hover:border-zinc-600" data-item={t.tipo}>
              <div className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <p className="text-[12px] font-semibold text-zinc-100">{NOMES[t.tipo] || t.tipo}</p>
                  <p className="mt-0.5 text-[11px] leading-relaxed text-zinc-400">{t.descricao}</p>
                </div>
                <button disabled={!!ocupado || !!bloqueio} onClick={() => aoAdicionar(pedidoDoItem(t.tipo, {}, tempoAtual, duracao))}
                  title={`colocar em ${tempoAtual.toFixed(1)}s (ou arraste para o vídeo)`}
                  className="shrink-0 rounded-r1 border border-zinc-700 px-2 py-1 text-[11px] text-emerald-300 hover:border-emerald-600 disabled:opacity-40">
                  + {tempoAtual.toFixed(1)}s
                </button>
              </div>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

const NOMES = {
  titulo: "Título", lower_third: "Lower third (nome + cargo)", contador: "Contador", checklist: "Lista que acende",
  grafico: "Gráfico animado", comparacao: "Comparação (VS)", linha_tempo: "Linha do tempo",
  destaque: "Destaque (traço à mão)", juridico: "Ícone jurídico 2,5D", transicao: "Transição", card_noticia: "Card de notícia",
};

/** Carrega o catalogo uma vez por sessao; devolve {catalogo, bloqueio, carregando, erro, recarregar}. */
export function useCatalogoMotion(api) {
  const [estado, setEstado] = useState({ catalogo: null, bloqueio: null, carregando: true, erro: null });
  const carregar = () => {
    setEstado((e) => ({ ...e, carregando: true, erro: null }));
    api.motionTipos().then((d) => setEstado({ catalogo: d.tipos || [], bloqueio: d.bloqueio || null, carregando: false, erro: null }))
      .catch((e) => setEstado({ catalogo: [], bloqueio: null, carregando: false, erro: e.message }));
  };
  useEffect(carregar, [api]);
  return { ...estado, recarregar: carregar };
}
