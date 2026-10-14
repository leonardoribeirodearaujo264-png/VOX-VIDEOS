// Regras da ativacao do VOX, sem nada de Supabase/Deno aqui dentro: o
// index.ts liga isto ao banco, ao Resend e a chave privada; os testes ligam
// a um banco em memoria (supabase/teste/servidor_falso.ts). Assim o MESMO
// codigo roda no servidor e no teste.

export type Status = "pendente" | "ativo" | "bloqueado";
export const STATUS: Status[] = ["pendente", "ativo", "bloqueado"];

export interface Linha {
  email: string;
  status: Status;
  user_id: string | null;
  criado_em: string;
  liberado_em: string | null;
  versao_app: string | null;
  ultimo_acesso: string | null;
  observacao: string | null;
  origem: string;
}

export interface Repo {
  porUsuario(userId: string): Promise<Linha | null>;
  porEmail(email: string): Promise<Linha | null>;
  inserir(l: Partial<Linha> & { email: string; status: Status }): Promise<Linha>;
  atualizar(email: string, campos: Partial<Linha>): Promise<Linha | null>;
  listar(busca: string, status: Status | ""): Promise<Linha[]>;
  config(chave: string): Promise<string | null>;
  definirConfig(chave: string, valor: string): Promise<void>;
}

export interface Correio {
  enviar(para: string, assunto: string, texto: string): Promise<void>;
}

export interface Usuario {
  id: string;
  email: string;
  confirmado: boolean;
}

export interface Ctx {
  repo: Repo;
  correio: Correio;
  assinar: (dados: Uint8Array) => Promise<Uint8Array>;
  emailAdmin: string;
  agora?: () => Date;
}

export interface Resposta {
  http: number;
  corpo: Record<string, unknown>;
}

/** Quanto tempo o app pode ficar sem internet depois da ultima confirmacao. */
export const DIAS_OFFLINE = 7;

const EMAIL_OK = /^[^\s@]{1,64}@[^\s@]{1,190}\.[a-z]{2,24}$/i;

export function normalizarEmail(v: unknown): string {
  return typeof v === "string" ? v.trim().toLowerCase() : "";
}

function b64url(b: Uint8Array): string {
  let s = "";
  for (const x of b) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** Licenca = base64url(JSON) + "." + base64url(assinatura Ed25519 do JSON). */
export async function emitirLicenca(ctx: Ctx, l: Linha, userId: string): Promise<string> {
  const agora = (ctx.agora ?? (() => new Date()))();
  const dados = {
    v: 1,
    email: l.email,
    status: "ativo",
    usuario: userId,
    emitida_em: agora.toISOString(),
    valida_ate: new Date(agora.getTime() + DIAS_OFFLINE * 86_400_000).toISOString(),
  };
  const bytes = new TextEncoder().encode(JSON.stringify(dados));
  return b64url(bytes) + "." + b64url(await ctx.assinar(bytes));
}

const PASSO_A_PASSO =
  "Como ativar:\n" +
  "1. Abra o VOX Videos no seu computador.\n" +
  "2. Na tela \"Ativar o VOX\", digite este e-mail e clique em \"Receber código\".\n" +
  "3. Digite o código de 6 dígitos que chegar por e-mail e clique em \"Ativar\".\n";

async function avisar(ctx: Ctx, para: string, assunto: string, texto: string): Promise<boolean> {
  try {
    await ctx.correio.enviar(para, assunto, texto);
    return true;
  } catch (e) {
    console.error("[vox-licenca] e-mail nao enviado:", e instanceof Error ? e.message : e);
    return false;
  }
}

function ehAdmin(ctx: Ctx, u: Usuario): boolean {
  const adm = normalizarEmail(ctx.emailAdmin);
  return !!adm && u.confirmado && normalizarEmail(u.email) === adm;
}

function publica(l: Linha) {
  return {
    email: l.email,
    status: l.status,
    criado_em: l.criado_em,
    liberado_em: l.liberado_em,
    versao_app: l.versao_app,
    ultimo_acesso: l.ultimo_acesso,
    observacao: l.observacao,
  };
}

/** status: chamado pelo app ao ativar e na checagem diaria. */
async function status(ctx: Ctx, u: Usuario, corpo: Record<string, unknown>): Promise<Resposta> {
  const agora = (ctx.agora ?? (() => new Date()))().toISOString();
  const email = normalizarEmail(u.email);
  const admin = ehAdmin(ctx, u);
  const versao = typeof corpo.versao_app === "string" ? corpo.versao_app.slice(0, 40) : null;

  let l = (await ctx.repo.porUsuario(u.id)) ?? (await ctx.repo.porEmail(email));
  if (!l) {
    const modo = (await ctx.repo.config("APROVACAO")) ?? "manual";
    const ativo = admin || modo === "automatica";
    l = await ctx.repo.inserir({
      email,
      status: ativo ? "ativo" : "pendente",
      user_id: u.id,
      liberado_em: ativo ? agora : null,
      origem: "pedido",
    });
    if (!ativo) {
      await avisar(ctx, ctx.emailAdmin, "VOX: pedido de acesso novo",
        `${email} pediu acesso ao VOX Videos.\n\nAbra o VOX > Configurações > Administrador para aprovar ou bloquear.\n`);
    }
  }
  const campos: Partial<Linha> = { ultimo_acesso: agora };
  if (!l.user_id) campos.user_id = u.id;
  if (versao) campos.versao_app = versao;
  // o admin nunca fica preso fora do proprio painel
  if (admin && l.status !== "ativo") {
    campos.status = "ativo";
    campos.liberado_em = l.liberado_em ?? agora;
  }
  l = (await ctx.repo.atualizar(l.email, campos)) ?? l;

  const r: Record<string, unknown> = { ok: true, status: l.status, email: l.email, admin };
  if (l.status === "ativo") r.licenca = await emitirLicenca(ctx, l, u.id);
  return { http: 200, corpo: r };
}

async function adminAcao(ctx: Ctx, corpo: Record<string, unknown>): Promise<Resposta> {
  const email = normalizarEmail(corpo.email);
  const acao = corpo.operacao; // aprovar | bloquear | desbloquear | reenviar
  // so e-mail de verdade: a linha '#config' da tabela nao e um usuario
  const l = EMAIL_OK.test(email) ? await ctx.repo.porEmail(email) : null;
  if (!l) return { http: 404, corpo: { ok: false, mensagem: "Esse e-mail não está na lista." } };
  const agora = (ctx.agora ?? (() => new Date()))().toISOString();

  if (acao === "aprovar" || acao === "desbloquear") {
    await ctx.repo.atualizar(email, { status: "ativo", liberado_em: l.liberado_em ?? agora });
    const foi = await avisar(ctx, email, "Seu acesso ao VOX foi liberado",
      "Seu acesso ao VOX Videos foi liberado.\n\n" +
      "Se o VOX já está aberto, clique em \"Verificar de novo\". Se não, é só abrir: ele libera sozinho.\n\n" +
      PASSO_A_PASSO);
    return { http: 200, corpo: { ok: true, mensagem: `${email} liberado.` + (foi ? " E-mail enviado." : " (O e-mail não saiu: confira o Resend.)") } };
  }
  if (acao === "bloquear") {
    if (email === normalizarEmail(ctx.emailAdmin)) {
      return { http: 400, corpo: { ok: false, mensagem: "Você não pode bloquear o seu próprio e-mail de administrador." } };
    }
    await ctx.repo.atualizar(email, { status: "bloqueado" });
    return { http: 200, corpo: { ok: true, mensagem: `${email} bloqueado. O VOX dele para na próxima checagem (até 1 dia).` } };
  }
  if (acao === "reenviar") {
    if (l.status === "bloqueado") {
      return { http: 400, corpo: { ok: false, mensagem: "Esse e-mail está bloqueado. Desbloqueie antes de reenviar." } };
    }
    const texto = l.status === "ativo"
      ? "Seu acesso ao VOX Videos está liberado.\n\n" + PASSO_A_PASSO
      : "Recebemos o seu pedido de acesso ao VOX Videos. Você recebe outro e-mail assim que ele for liberado.\n";
    const foi = await avisar(ctx, email, l.status === "ativo" ? "Seu acesso ao VOX" : "Seu pedido de acesso ao VOX", texto);
    if (!foi) return { http: 502, corpo: { ok: false, mensagem: "O e-mail não saiu. Confira a chave do Resend nos segredos do Supabase." } };
    return { http: 200, corpo: { ok: true, mensagem: `E-mail reenviado para ${email}.` } };
  }
  return { http: 400, corpo: { ok: false, mensagem: "Ação desconhecida." } };
}

async function adminLiberar(ctx: Ctx, corpo: Record<string, unknown>): Promise<Resposta> {
  const email = normalizarEmail(corpo.email);
  if (!EMAIL_OK.test(email)) return { http: 400, corpo: { ok: false, mensagem: "Digite um e-mail válido." } };
  const agora = (ctx.agora ?? (() => new Date()))().toISOString();
  const l = await ctx.repo.porEmail(email);
  if (l) {
    await ctx.repo.atualizar(email, { status: "ativo", liberado_em: l.liberado_em ?? agora });
  } else {
    await ctx.repo.inserir({ email, status: "ativo", user_id: null, liberado_em: agora, origem: "admin" });
  }
  const foi = await avisar(ctx, email, "Seu acesso ao VOX Videos está liberado",
    "Olá! Seu acesso ao VOX Videos foi liberado.\n\n" + PASSO_A_PASSO);
  return { http: 200, corpo: { ok: true, mensagem: `${email} liberado.` + (foi ? " E-mail com o passo a passo enviado." : " (O e-mail não saiu: confira o Resend.)") } };
}

/** Porta de entrada: `usuario` ja conferido pelo index.ts (token do Supabase). */
export async function tratar(ctx: Ctx, usuario: Usuario | null, corpo: Record<string, unknown>): Promise<Resposta> {
  if (!usuario || !usuario.email) {
    return { http: 401, corpo: { ok: false, mensagem: "Entre de novo com o código do e-mail." } };
  }
  const acao = String(corpo.acao ?? "status");
  if (acao === "status") return status(ctx, usuario, corpo);

  if (!acao.startsWith("admin_")) return { http: 400, corpo: { ok: false, mensagem: "Ação desconhecida." } };
  if (!ehAdmin(ctx, usuario)) {
    return { http: 403, corpo: { ok: false, mensagem: "Só o administrador pode fazer isso." } };
  }
  if (acao === "admin_listar") {
    const st = STATUS.includes(corpo.status as Status) ? (corpo.status as Status) : "";
    const busca = typeof corpo.busca === "string" ? corpo.busca.trim().toLowerCase().slice(0, 100) : "";
    const linhas = await ctx.repo.listar(busca, st);
    return {
      http: 200,
      corpo: { ok: true, usuarios: linhas.map(publica), aprovacao: (await ctx.repo.config("APROVACAO")) ?? "manual" },
    };
  }
  if (acao === "admin_acao") return adminAcao(ctx, corpo);
  if (acao === "admin_liberar") return adminLiberar(ctx, corpo);
  if (acao === "admin_aprovacao") {
    const modo = corpo.modo === "automatica" ? "automatica" : corpo.modo === "manual" ? "manual" : null;
    if (!modo) return { http: 400, corpo: { ok: false, mensagem: "Escolha manual ou automática." } };
    await ctx.repo.definirConfig("APROVACAO", modo);
    return { http: 200, corpo: { ok: true, aprovacao: modo } };
  }
  // admin_pagamento: reservado para o Mercado Pago marcar "ativo" quem pagou
  // (coluna pagamento_ref ja existe). Desligado de proposito.
  return { http: 400, corpo: { ok: false, mensagem: "Ação desconhecida." } };
}
