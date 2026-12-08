const base = "";

async function j(url, opc) {
  const r = await fetch(base + url, opc);
  if (!r.ok) {
    let m = r.statusText;
    try { m = (await r.json()).detail || m; } catch { /* corpo nao-json */ }
    // o detail pode ser um objeto (409 de versao antiga): a mensagem vai no
    // texto e o objeto inteiro em `detail`, para quem souber tratar
    const e = new Error(typeof m === "string" ? m : (m?.mensagem || JSON.stringify(m)));
    e.status = r.status;
    e.detail = m;
    throw e;
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}

export const api = {
  saude: () => j("/api/saude"),
  capacidades: () => j("/api/capacidades"),
  estilos: () => j("/api/estilos"),
  elementos: () => j("/api/elementos"),
  iconePng: (icone, cor = "FFFFFF", tamanho = 180, espessura = 2.2, sombra = 0.45) =>
    `/api/elemento.png?icone=${encodeURIComponent(icone)}&cor=${String(cor).replace("#","")}`
    + `&tamanho=${Math.round(tamanho)}&espessura=${espessura}&sombra=${sombra}`,

  projetos: () => j("/api/projetos"),
  projeto: (id) => j(`/api/projetos/${id}`),
  criar: (arquivo) => {
    const fd = new FormData();
    fd.append("file", arquivo);
    return j("/api/projetos", { method: "POST", body: fd });
  },
  salvar: (id, patch) => j(`/api/projetos/${id}`, {
    method: "PATCH",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(patch),
  }),
  // a mesma gravacao, mas que sobrevive ao fechamento da pagina (keepalive):
  // usada quando a pessoa recarrega/fecha com uma gravacao pendente
  salvarKeepalive: (id, patch) => fetch(`${base}/api/projetos/${id}`, {
    method: "PATCH", keepalive: true,
    headers: { "content-type": "application/json" },
    body: JSON.stringify(patch),
  }).catch(() => {}),
  apagar: (id) => j(`/api/projetos/${id}`, { method: "DELETE" }),
  proxy: (id, refazer = false) =>
    j(`/api/projetos/${id}/proxy?refazer=${refazer}`, { method: "POST" }),
  // a mesma copia de edicao sem esperar: devolve a TAREFA (reaproveitada se
  // ja estiver rodando). A tarefa traz progresso, pronto_ate e eta_s.
  proxyTarefa: (id, refazer = false) =>
    j(`/api/projetos/${id}/proxy/tarefa?refazer=${refazer}`, { method: "POST" }),
  cancelarProxy: (id) => j(`/api/projetos/${id}/proxy/cancelar`, { method: "POST" }),
  enviarMidia: (id, alvo, arquivo) => {
    const fd = new FormData();
    fd.append("file", arquivo);
    return j(`/api/projetos/${id}/midia?alvo=${encodeURIComponent(alvo)}`,
      { method: "POST", body: fd });
  },

  transcricao: (id) => j(`/api/projetos/${id}/transcricao`),
  // blocos das legendas premium ({ativo:false} quando o estilo não é premium)
  legendaPremium: (id) => j(`/api/projetos/${id}/legenda/premium`),
  gravarTranscricao: (id, words) => j(`/api/projetos/${id}/transcricao`, {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ words }),
  }),
  transcrever: (id, opc = {}) => j(`/api/projetos/${id}/transcrever`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(opc),
  }),
  galeria: (id) => j(`/api/projetos/${id}/galeria`, { method: "POST" }),
  silencios: (id) => j(`/api/projetos/${id}/silencios`, { method: "POST" }),
  auto: (id) => j(`/api/projetos/${id}/auto`, { method: "POST" }),
  prompt: (id, texto, aplicar = false) => j(`/api/projetos/${id}/prompt`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ texto, aplicar }),
  }),
  // --- configuracao da IA ---
  // A chave so viaja do navegador para o backend, nunca de volta: o GET
  // devolve apenas se existe e o disfarce.
  config: () => j("/api/config"),
  atualizacao: () => j("/api/atualizacao"),
  atualizar: () => j("/api/atualizacao/instalar", { method: "POST" }),
  // fila central de encodes e limpeza do cache (tela de inicio)
  fila: () => j("/api/fila"),
  planoLimpeza: () => j("/api/cache/limpeza"),
  executarLimpeza: (confirmar) => j("/api/cache/limpeza", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirmar }),
  }),
  licenca: () => j("/api/licenca"),
  ativarLicenca: (chave) => j("/api/licenca", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ chave }),
  }),
  reenviarLicenca: (email) => j("/api/licenca/reenviar", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ email }),
  }),
  comprarLicenca: () => j("/api/licenca/comprar", { method: "POST" }),
  gerarChave: (cliente, maquinas) => j("/api/licenca/gerar", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ cliente, maquinas }),
  }),
  // --- ativação por e-mail ---
  // Os erros (e-mail inválido, código errado/expirado, muitos pedidos, sem
  // internet) chegam do backend com a mensagem pronta em `detail`.
  ativacao: () => j("/api/ativacao"),
  ativacaoCodigo: (email) => j("/api/ativacao/codigo", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ email }),
  }),
  ativacaoConfirmar: (email, codigo) => j("/api/ativacao/confirmar", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ email, codigo }),
  }),
  ativacaoVerificar: () => j("/api/ativacao/verificar", { method: "POST" }),
  ativacaoSair: () => j("/api/ativacao/sair", { method: "POST" }),
  // administrador (o servidor confere de novo: 403 para quem não é)
  adminUsuarios: (busca = "", status = "") =>
    j(`/api/ativacao/admin/usuarios?busca=${encodeURIComponent(busca)}&status=${encodeURIComponent(status)}`),
  adminAcao: (acao, email) => j("/api/ativacao/admin/acao", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ acao, email }),
  }),
  adminLiberar: (email) => j("/api/ativacao/admin/liberar", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ email }),
  }),
  adminAprovacao: (modo) => j("/api/ativacao/admin/aprovacao", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ modo }),
  }),
  salvarChave: (chave) => j("/api/config/chave", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ chave }),
  }),
  removerChave: () => j("/api/config/chave", { method: "DELETE" }),
  remotionEstado: () => j("/api/remotion/estado"),
  remotionAtivar: () => j("/api/remotion/ativar", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ aceito: true }),
  }),
  remotionRemover: () => j("/api/remotion", { method: "DELETE" }),
  cancelarTarefa: (tid) => j(`/api/tarefas/${tid}/cancelar`, { method: "POST" }),
  motionEstados: (id) => j(`/api/projetos/${id}/motion`),
  // selos da serie (PARTE n / Continua) para a previa: o mesmo WebM do export
  selos: (id) => j(`/api/projetos/${id}/selos`),
  motionRender: (id, mid, corpo = {}) => j(`/api/projetos/${id}/motion/${mid}/render`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(corpo),
  }),
  elemento3dUrl: (nome) => `/api/elementos-3d/${encodeURIComponent(nome)}`,
  salvarChaveRemotion: (chave) => j("/api/config/remotion/chave", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ chave }),
  }),
  removerChaveRemotion: () => j("/api/config/remotion/chave", { method: "DELETE" }),
  testarChave: () => j("/api/config/testar", { method: "POST" }),

  // --- edicao automatica por IA ---
  // aplicar=false PROPOE o plano; aplicar=true grava. Sao duas chamadas de
  // proposito: o plano mexe em corte, estilo e elementos de uma vez.
  iaEditar: (id, aplicar = false) => j(`/api/projetos/${id}/ia/editar`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ aplicar }),
  }),

  // --- Editar com IA (agente) ---
  // O POST da rodada tambem e SSE, lido direto em EditarComIA.
  agenteEstado: () => j("/api/agente/estado"),
  agenteEstimativa: (id, pedido = "") =>
    j(`/api/projetos/${id}/agente/estimativa?pedido=${encodeURIComponent(pedido)}`),
  agenteHistorico: (id) => j(`/api/projetos/${id}/agente`),
  agenteLimpar: (id) => j(`/api/projetos/${id}/agente`, { method: "DELETE" }),
  agenteResponder: (id, respostas) => j(`/api/projetos/${id}/agente/responder`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ respostas }),
  }),
  // recado com a rodada rodando: entra no próximo passo do editor (409 = acabou)
  agenteMensagem: (id, texto) => j(`/api/projetos/${id}/agente/mensagem`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ texto }),
  }),
  agenteVersoes: (id) => j(`/api/projetos/${id}/agente/versoes`),
  agenteVersao: (id, v) => j(`/api/projetos/${id}/agente/versao/${v}`),
  agenteArquivo: (id, caminho) => `/api/projetos/${id}/agente/arquivo/${caminho.split("/").map(encodeURIComponent).join("/")}`,
  agenteMiniatura: (id, nome) => `/api/projetos/${id}/agente/miniatura/${encodeURIComponent(nome)}`,
  ajustarAMao: (id, versao) => j(`/api/projetos/${id}/agente/ajustar-a-mao`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ versao }),
  }),
  // versão à mão (CONTRATO-VERSAO-MAO.md): o MESMO projeto entra no modo à
  // mão partindo de uma versão (devolve o projeto inteiro atualizado) e
  // "salvar" grava vN com origem "mao" ({versao, rotulo, versoes})
  modoMao: (id, versao) => j(`/api/projetos/${id}/agente/modo-mao`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ versao }),
  }),
  salvarMao: (id) => j(`/api/projetos/${id}/agente/salvar-mao`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: "{}",
  }),
  // exporta a versão escolhida na barra: devolve a mesma tarefa da exportação
  // normal (acompanhar serve igual) e o resultado traz "versao"
  // opcoes = {fps, qualidade, hardware} do modal: iguais à versão -> cópia
  // rápida; diferentes -> o servidor renderiza de novo da fonte
  exportarVersao: (id, versao, opcoes = {}) => j(`/api/projetos/${id}/agente/exportar-versao`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({
      versao, fps: opcoes.fps ?? null, qualidade: opcoes.qualidade ?? null,
      hardware: opcoes.hardware ?? "auto",
    }),
  }),
  // sai do modo à mão: {projeto, versoes, salvou: "v9" | null}
  sairModoMao: (id) => j(`/api/projetos/${id}/agente/sair-modo-mao`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: "{}",
  }),
  elementos3d: () => j("/api/elementos-3d"),
  rosto: (id) => j(`/api/projetos/${id}/rosto`),

  versoes: (id) => j(`/api/projetos/${id}/versoes`),
  gerarPrevias: (id) =>
    j(`/api/projetos/${id}/previas`, { method: "POST" }),
  aplicarVersao: (id, vid) =>
    j(`/api/projetos/${id}/versoes/${vid}`, { method: "POST" }),
  exportar: (id, opc = {}) => j(`/api/projetos/${id}/exportar`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(opc),
  }),
  abrirPasta: (id) => j(`/api/projetos/${id}/abrir-pasta`, { method: "POST" }),

  tarefa: (tid) => j(`/api/tarefas/${tid}`),

  modelos: () => j("/api/modelos"),
  aplicarModelo: (id, nome) => j(`/api/projetos/${id}/modelos/aplicar`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ nome }),
  }),
  salvarModelo: (pid, nome, descricao = "") => j("/api/modelos", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ pid, nome, descricao }),
  }),
  apagarModelo: (mid) => j(`/api/modelos/${encodeURIComponent(mid)}`, { method: "DELETE" }),
  // meus estilos: o visual de uma versão, guardado fora dos projetos
  salvarEstilo: (pid, versao, nome) => j(`/api/projetos/${pid}/agente/salvar-estilo`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ versao, nome }),
  }),
  estilosMeus: () => j("/api/estilos-meus"),
  miniaturaEstiloMeu: (eid) => `/api/estilos-meus/${encodeURIComponent(eid)}/miniatura`,
  apagarEstiloMeu: (eid) => j(`/api/estilos-meus/${encodeURIComponent(eid)}`, { method: "DELETE" }),
  presets: () => j("/api/presets"),
  salvarPreset: (corpo) => j("/api/presets", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(corpo),
  }),
  apagarPreset: (slug) => j(`/api/presets/${slug}`, { method: "DELETE" }),
  aplicarPreset: (id, slug) =>
    j(`/api/projetos/${id}/aplicar-preset/${slug}`, { method: "POST" }),

  midia: (id, tipo) => `/api/projetos/${id}/midia/${tipo}`,
  cartao: (id) => `/api/projetos/${id}/cartao`,
  arquivo: (id, sub, nome) => `/api/projetos/${id}/arquivo/${sub}/${nome}`,

  // --- redesenho (12/10/2026): bibliotecas, timeline e inicio ---
  motionTipos: () => j("/api/motion/tipos"),
  ferramenta: (id, nome, args = {}) => j(`/api/projetos/${id}/ferramenta/${nome}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(args),
  }),
  renomear: (id, nome) => j(`/api/projetos/${id}/nome`, {
    method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ nome }),
  }),
  tira: (id) => j(`/api/projetos/${id}/tira`),
  onda: (id) => j(`/api/projetos/${id}/onda`),
};

/** Acompanha uma tarefa ate terminar, chamando `aoAndar` a cada passo. */
export async function acompanhar(tid, aoAndar, intervalo = 500) {
  for (;;) {
    const t = await api.tarefa(tid);
    aoAndar?.(t);
    if (t.estado !== "rodando") return t;
    await new Promise((r) => setTimeout(r, intervalo));
  }
}
