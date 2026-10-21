/* Funcoes puras da tela de inicio "Estudio": formatar, ordenar e resumir.
   Sem React e sem rede, para testar sem navegador (estudio.test.js). */

export function formatarDuracao(s) {
  if (!Number.isFinite(s)) return "";
  const m = Math.floor(s / 60), seg = Math.floor(s % 60);
  return `${m}:${String(seg).padStart(2, "0")}`;
}

export function formatarBytes(n) {
  if (!Number.isFinite(n) || n < 0) return "";
  // a unidade sobe antes de arredondar: 1023,7 MB vira "1,00 GB", nunca "1024 MB"
  if (n / 1024 < 1023.5) return `${Math.max(1, Math.round(n / 1024))} KB`;
  if (n / 1024 ** 2 < 1023.5) return `${(n / 1024 ** 2).toFixed(n < 100 * 1024 ** 2 ? 1 : 0)} MB`.replace(".", ",");
  return `${(n / 1024 ** 3).toFixed(2)} GB`.replace(".", ",");
}

/** "hoje 14:05", "ontem", "12 de out." -- sempre em pt-BR. */
export function quando(iso, agora = new Date()) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  if (d.toDateString() === agora.toDateString()) {
    return "hoje " + d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  }
  const ontem = new Date(agora);
  ontem.setDate(ontem.getDate() - 1);
  if (d.toDateString() === ontem.toDateString()) return "ontem";
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
}

/** Mais recente primeiro; sem data vai para o fim. */
export function ordenarProjetos(lista) {
  const chave = (p) => p.atualizado_em || p.criado_em || "";
  return [...(lista || [])].sort((a, b) => (chave(a) < chave(b) ? 1 : chave(a) > chave(b) ? -1 : 0));
}

/** O que ja foi feito no projeto, para os selos do cartao. So o que o
 *  backend afirma em `etapas`; nada inventado. */
export function selosDoProjeto(p) {
  const e = p?.etapas || {};
  const selos = [];
  if (e.transcricao) selos.push("transcrito");
  if (e.proxy) selos.push("cópia de edição pronta");
  if (e.galeria) selos.push("estilos gerados");
  if (e.render) selos.push("exportado");
  return selos;
}

/** "impacto" -> "Impacto"; "tres_vozes" -> "Tres vozes". */
export function nomeDaVersao(id) {
  const t = String(id || "").replace(/[_-]+/g, " ").trim();
  return t ? t[0].toUpperCase() + t.slice(1) : "";
}

/** Resume o /api/fila: quem roda e quem espera (job `fim` nao entra em nenhum). */
export function resumirFila(estado) {
  const jobs = estado?.jobs || [];
  const rodando = jobs.filter((j) => j.estado === "rodando");
  const esperando = jobs.filter((j) => j.estado === "fila");
  const presencas = estado?.presencas || [];
  return { rodando, esperando, presencas, ocupada: rodando.length + esperando.length + presencas.length > 0 };
}

/** Uma frase humana para a linha do feed. `nomeProjeto(pid)` resolve o nome. */
export function descreverJob(j, nomeProjeto = (p) => p) {
  const onde = nomeProjeto(j.projeto) || j.projeto;
  if (j.estado === "rodando") return `${j.tipo} de ${onde}`;
  const espera = Number.isFinite(j.espera_s) ? ` · espera há ${Math.round(j.espera_s)} s` : "";
  return `${j.tipo} de ${onde}${espera}`;
}

/** Itens da limpeza que de fato sairiam, e o quanto liberariam. */
export function candidatosDaLimpeza(plano) {
  const itens = (plano?.itens || []).filter((i) => i.acao === "remover");
  return { itens, bytes: itens.reduce((s, i) => s + (i.tamanho || 0), 0) };
}
