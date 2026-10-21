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
export const FASES = ["conectando", "vazio", "ao-vivo", "terminou", "cancelado", "falhou", "caiu"];
const TERMINAIS = ["terminou", "cancelado", "falhou"];

export function estadoInicial() {
  return { fase: "conectando", rotulo: null, passos: [], versoes: 0, falhou: false };
}

const limpar = (t) => String(t ?? "").replace(/\s+/g, " ").trim().slice(0, 160);

// Passos que o servidor manda para o operador (comandos, arquivos, consultas, caminhos,
// recados, erros de ferramenta). O cliente não vê nenhum deles.
const INTERNO = /^(rodando|lendo|pesquisando|usando a skill|chamando|perguntando|corrigindo|ajudante|recado)\b|[A-Za-z]:\\|Traceback|sk-ant/i;

function comPasso(estado, texto) {
  const t = limpar(texto);
  if (!t || INTERNO.test(t) || estado.passos[estado.passos.length - 1] === t) return estado;
  return { ...estado, passos: [...estado.passos, t].slice(-MAX_PASSOS) };
}

/** Aplica um evento do /agente/ao-vivo ao estado. Evento desconhecido: estado igual.
 *  O rótulo de etapa do servidor NÃO é usado: ele descreve o trabalho do operador. */
export function aplicarEvento(estado, ev) {
  if (!ev || typeof ev !== "object") return estado;
  switch (ev.tipo) {
    case "reconectado":
      return { ...estadoInicial(), fase: "ao-vivo" };
    case "pensando":
    case "etapa":
      return TERMINAIS.includes(estado.fase) ? estado : { ...estado, fase: "ao-vivo" };
    case "passo":
      return comPasso({ ...estado, fase: "ao-vivo" }, ev.texto);
    case "versao": {
      const n = estado.versoes + 1;
      return comPasso({ ...estado, fase: "ao-vivo", versoes: n }, `Versão ${n} pronta`);
    }
    case "erro":
      return { ...estado, falhou: true };
    case "cancelado":
      return { ...estado, fase: "cancelado" };
    case "fim":
      // o "fim" vem logo depois de "cancelado"; e, ao sondar depois de terminar, "sem_rodada"
      // não pode apagar o resultado que o cliente está olhando
      if (TERMINAIS.includes(estado.fase)) return estado;
      if (ev.sem_rodada) return { ...estadoInicial(), fase: "vazio" };
      return { ...estado, fase: estado.falhou && estado.versoes === 0 ? "falhou" : "terminou" };
    default:
      return estado;
  }
}

/** A conexão acabou sem "fim"/"cancelado": cai e vai tentar de novo. Fim de verdade não muda. */
export function aoPerderConexao(estado) {
  return TERMINAIS.includes(estado.fase) || estado.fase === "vazio" ? estado : { ...estado, fase: "caiu" };
}

/** Deve abrir outra conexão? Sim, exceto no meio de uma edição que está chegando: depois de
 *  um fim a sondagem continua, para a tela trocar sozinha quando outra edição começar. */
export function deveReconectar(fase) {
  return fase === "vazio" || fase === "caiu" || TERMINAIS.includes(fase);
}

/** Título grande da tela, em uma frase que o cliente entende. */
export function tituloDaFase(estado) {
  switch (estado.fase) {
    case "ao-vivo": return "Editando o seu vídeo";
    case "terminou": return estado.versoes > 0 ? "Pronto: veja a proposta" : "Edição concluída";
    case "cancelado": return "Edição parada";
    case "falhou": return "A edição não terminou";
    case "caiu": return "Reconectando…";
    case "vazio": return "Aguardando a próxima edição";
    default: return "Conectando…";
  }
}
