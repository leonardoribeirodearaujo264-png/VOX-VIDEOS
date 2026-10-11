// A lógica de "ver a IA editando", sem React.
//
// Mesma convenção de cortes.js, legenda.js e tempo.js: a matemática e as
// decisões ficam num módulo puro, e o componente só desenha. Aqui isso importa
// mais do que o normal porque estas quatro peças são as que quebram CALADAS —
// um quadro de SSE partido pelo TCP não dá erro, só desaparece, e com ele a
// ação que a timeline deveria mostrar.

/** Rótulo das ferramentas que SÓ o navegador executa. As do backend já vêm
 *  com `rotulo` pronto no evento `acao`; estas não passam por lá. */
export function rotuloLocal(nome, args = {}) {
  if (nome === "manter_trechos") {
    const n = (args.trechos || []).length;
    return `aplicando ${n} corte${n === 1 ? "" : "s"} na timeline`;
  }
  if (nome === "dividir_em") {
    const t = Number(args.tempo);
    return Number.isFinite(t)
      ? `dividindo a timeline em ${t.toFixed(1)}s` : "dividindo a timeline";
  }
  if (nome === "excluir_trecho") return "removendo um trecho";
  return (nome || "").replace(/_/g, " ");
}

/** Corta o buffer do SSE nos quadros completos. Devolve os eventos já
 *  decodificados e o resto, que ainda não fechou.
 *
 *  O leitor entrega o que o TCP trouxe, não quadros inteiros: sem guardar o
 *  resto, a ação que caiu na fronteira de dois pedaços desaparece sem erro. */
export function fatiarSSE(buf) {
  const partes = buf.split("\n\n");
  const resto = partes.pop() || "";
  const eventos = [];
  for (const bruto of partes) {
    const linha = bruto.split("\n").find((l) => l.startsWith("data:"));
    if (!linha) continue;
    try { eventos.push(JSON.parse(linha.slice(5))); } catch { /* quadro ruim */ }
  }
  return { eventos, resto };
}

/** Funde o patch de uma ação no acumulado da rodada.
 *
 *  Mesma convenção do backend e do App: dicionário VAZIO quer dizer "limpe
 *  isto", então ele SUBSTITUI em vez de fundir. Sem isso, duas ações que
 *  mexem na legenda deixariam no acumulado os ajustes da primeira — e o passo
 *  de desfazer da rodada guardaria um estado que nunca esteve na tela. */
export function fundirPatch(acumulado, patch) {
  const fora = { ...acumulado };
  for (const [k, v] of Object.entries(patch || {})) {
    const objeto = v && typeof v === "object" && !Array.isArray(v);
    const fundir = objeto && Object.keys(v).length > 0
      && fora[k] && typeof fora[k] === "object" && !Array.isArray(fora[k]);
    fora[k] = fundir ? fundirPatch(fora[k], v) : v;
  }
  return fora;
}

/** Texto da linha de status. A contagem só aparece quando ela existe de
 *  verdade: inventar "1/1" em toda etapa seria só ruído. */
export function linhaDeStatus(st) {
  if (!st?.rotulo) return "";
  const conta = st.n > 1 ? ` ${st.i}/${st.n}` : "";
  return `${st.rotulo}${conta}…`;
}

/**
 * Assinatura de cada item que a timeline desenha: id -> como ele está agora.
 *
 * Comparar assinaturas é o que permite ACENDER o que mudou sem a timeline
 * precisar saber de onde veio a mudança. Ela não recebe prop nenhuma do chat
 * — e não deve receber: corte que a IA fez e corte que a pessoa fez são a
 * mesma coisa na tela, e os dois merecem o mesmo destaque.
 */
export function assinaturas(projeto, faixas, blocos) {
  const s = {};
  for (const c of faixas || []) {
    s[`corte:${c.id}`] = `${c.inicio}|${c.fim}`;
  }
  for (const el of projeto?.elementos || []) {
    s[`el:${el.id}`] = `${el.icone || el.arquivo}|${el.t0}|${el.t1}`;
  }
  for (const c of projeto?.cenas || []) {
    s[`cena:${c.id}`] = `${c.arquivo || ""}|${c.modo}|${c.t0}|${c.t1}`;
  }
  for (const m of projeto?.motion || []) {
    s[`motion:${m.id}`] = `${m.tipo}|${m.arquivo || ""}|${m.t0}|${m.t1}`;
  }
  for (const e of projeto?.elementos3d || []) {
    s[`3d:${e.id}`] = `${e.elemento}|${e.texto || ""}|${e.t0}|${e.t1}`;
  }
  // A legenda é UMA assinatura, não uma por bloco: o que muda é o estilo, e os
  // blocos mudam todos juntos. Acender os quarenta de uma vez seria só
  // barulho; acender a trilha diz a mesma coisa e se lê num relance.
  const lg = projeto?.legenda || {};
  s.legenda = `${lg.estilo || ""}|${lg.ativa ? 1 : 0}|${(blocos || []).length}`;
  return s;
}

/** Chaves que entraram agora ou mudaram de valor. Sumir não conta: não há o
 *  que acender num item que saiu da tela. */
export function novidades(antes, agora) {
  if (!antes) return [];
  return Object.keys(agora).filter((k) => antes[k] !== agora[k]);
}
