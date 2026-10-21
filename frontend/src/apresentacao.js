// Tela de apresentação ao cliente: o que ele vê enquanto a IA edita. Funções
// puras (sem React, sem rede). O estado nasce dos MESMOS eventos que o painel
// "Editar com IA" lê em /agente/ao-vivo; aqui só entra o que é seguro mostrar
// a quem está olhando: etapa atual, passos e versões entregues. Nada de quadros
// de conferência internos, texto corrido do modelo, custos ou erros técnicos.

export const AVISO_PREVIA = "Prévia: ainda não é a versão final";
export const MAX_PASSOS = 6;
export const ESPERA_RECONEXAO_MS = 3000;

// conectando: pedido feito, nada chegou | vazio: nenhuma edição rodando agora
// ao-vivo: editando | terminou | cancelado | caiu: a conexão caiu (tenta de novo)
export const FASES = ["conectando", "vazio", "ao-vivo", "terminou", "cancelado", "caiu"];

export function estadoInicial() {
  return { fase: "conectando", pedido: null, rotulo: null, passos: [], versoes: 0 };
}

const limpar = (t) => String(t ?? "").replace(/\s+/g, " ").trim().slice(0, 160);

function comPasso(estado, texto) {
  const t = limpar(texto);
  if (!t || estado.passos[estado.passos.length - 1] === t) return estado;
  return { ...estado, passos: [...estado.passos, t].slice(-MAX_PASSOS) };
}

/** Aplica um evento do /agente/ao-vivo ao estado. Evento desconhecido: estado igual. */
export function aplicarEvento(estado, ev) {
  if (!ev || typeof ev !== "object") return estado;
  switch (ev.tipo) {
    case "reconectado":
      return { ...estadoInicial(), fase: "ao-vivo", pedido: limpar(ev.pedido) || null, rotulo: "Editando…" };
    case "pensando":
    case "etapa":
      return { ...estado, fase: "ao-vivo", rotulo: limpar(ev.rotulo) || estado.rotulo };
    case "passo":
      return comPasso({ ...estado, fase: "ao-vivo" }, ev.texto);
    case "versao":
      return comPasso({ ...estado, fase: "ao-vivo", versoes: estado.versoes + 1 }, ev.texto);
    case "cancelado":
      return { ...estado, fase: "cancelado", rotulo: null };
    case "fim":
      if (ev.sem_rodada) return { ...estadoInicial(), fase: "vazio" };
      return { ...estado, fase: "terminou", rotulo: null };
    default:
      return estado;
  }
}

/** A conexão acabou sem "fim"/"cancelado": cai e vai tentar de novo. Fim de verdade não muda. */
export function aoPerderConexao(estado) {
  return estado.fase === "terminou" || estado.fase === "cancelado" || estado.fase === "vazio"
    ? estado : { ...estado, fase: "caiu", rotulo: null };
}

/** Deve abrir outra conexão? Sim quando não há edição rodando ou a conexão caiu;
 *  não depois de um fim de verdade (o cliente vê o resultado, sem piscar de novo). */
export function deveReconectar(fase) {
  return fase === "vazio" || fase === "caiu";
}

/** Título grande da tela, em uma frase que o cliente entende. */
export function tituloDaFase(estado) {
  switch (estado.fase) {
    case "ao-vivo": return estado.rotulo || "Editando o seu vídeo";
    case "terminou": return estado.versoes > 0 ? "Pronto: veja a proposta" : "Edição concluída";
    case "cancelado": return "Edição parada";
    case "caiu": return "Reconectando…";
    case "vazio": return "Aguardando a próxima edição";
    default: return "Conectando…";
  }
}
