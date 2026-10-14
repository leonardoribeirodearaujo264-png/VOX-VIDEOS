// Supabase FALSO para os testes (node >= 22, roda .ts direto):
//   node supabase/teste/servidor_falso.ts
// Imita so o que o VOX usa: /auth/v1/otp, /auth/v1/verify, /auth/v1/token e
// /functions/v1/vox-licenca -- esta ultima com a MESMA logica.ts do servidor
// de verdade. Banco e caixa de e-mail em memoria (somem ao fechar).
// Ambiente: FALSO_CHAVE_PRIVADA (pkcs8 base64, so de teste), FALSO_ADMIN.
// Rotas de apoio ao teste: GET /_teste/caixa, POST /_teste/expirar.
import http from "node:http";
import { randomInt, randomUUID, webcrypto } from "node:crypto";
import { type Linha, type Repo, tratar } from "../functions/vox-licenca/logica.ts";

const ADMIN = (process.env.FALSO_ADMIN ?? "admin@teste.vox").toLowerCase();
const VALIDADE_CODIGO_MS = 3_600_000;
const INTERVALO_CODIGO_MS = Number(process.env.FALSO_INTERVALO_MS ?? 60_000);

type Codigo = { codigo: string; criado: number };
const codigos = new Map<string, Codigo>();
const ultimoPedido = new Map<string, number>();
const usuarios = new Map<string, { id: string; email: string }>(); // por e-mail
const tokens = new Map<string, string>(); // access/refresh -> e-mail
const caixa: { para: string; assunto: string; texto: string }[] = [];
const linhas: Linha[] = [];
const config = new Map<string, string>([["APROVACAO", "manual"]]);

const repo: Repo = {
  async porUsuario(id) { return linhas.find((l) => l.user_id === id) ?? null; },
  async porEmail(email) { return linhas.find((l) => l.email === email) ?? null; },
  async inserir(l) {
    const nova: Linha = {
      user_id: null, criado_em: new Date().toISOString(), liberado_em: null, versao_app: null,
      ultimo_acesso: null, observacao: null, origem: "pedido", ...l,
    };
    linhas.push(nova);
    return nova;
  },
  async atualizar(email, campos) {
    const l = linhas.find((x) => x.email === email);
    if (l) Object.assign(l, campos);
    return l ?? null;
  },
  async listar(busca, status) {
    return linhas.filter((l) => (!busca || l.email.includes(busca)) && (!status || l.status === status));
  },
  async config(k) { return config.get(k) ?? null; },
  async definirConfig(k, v) { config.set(k, v); },
};

const chave = webcrypto.subtle.importKey(
  "pkcs8", Buffer.from(process.env.FALSO_CHAVE_PRIVADA ?? "", "base64"), { name: "Ed25519" }, false, ["sign"],
);
const ctx = {
  repo,
  correio: { async enviar(para: string, assunto: string, texto: string) { caixa.push({ para, assunto, texto }); } },
  assinar: async (d: Uint8Array) => new Uint8Array(await webcrypto.subtle.sign("Ed25519", await chave, d)),
  emailAdmin: ADMIN,
};

function sessao(email: string) {
  const access = "acc-" + randomUUID();
  const refresh = "ref-" + randomUUID();
  tokens.set(access, email);
  tokens.set(refresh, email);
  const u = usuarios.get(email)!;
  return { access_token: access, refresh_token: refresh, expires_in: 3600, token_type: "bearer", user: { id: u.id, email } };
}

function ler(req: http.IncomingMessage): Promise<Record<string, unknown>> {
  return new Promise((ok) => {
    let s = "";
    req.on("data", (c) => (s += c));
    req.on("end", () => { try { ok(JSON.parse(s || "{}")); } catch { ok({}); } });
  });
}

const servidor = http.createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", "http://x");
  const enviar = (http: number, corpo: unknown) => {
    res.writeHead(http, { "Content-Type": "application/json" });
    res.end(JSON.stringify(corpo));
  };
  const corpo = req.method === "POST" ? await ler(req) : {};
  if (url.pathname !== "/_teste/caixa" && !req.headers["apikey"]) return enviar(401, { message: "No API key found in request" });

  if (url.pathname === "/auth/v1/otp") {
    const email = String(corpo.email ?? "").toLowerCase();
    const antes = ultimoPedido.get(email) ?? 0;
    if (Date.now() - antes < INTERVALO_CODIGO_MS) {
      return enviar(429, { code: 429, error_code: "over_email_send_rate_limit", msg: "For security purposes, you can only request this after 60 seconds." });
    }
    ultimoPedido.set(email, Date.now());
    if (!usuarios.has(email)) usuarios.set(email, { id: randomUUID(), email });
    const codigo = String(randomInt(0, 1_000_000)).padStart(6, "0");
    codigos.set(email, { codigo, criado: Date.now() });
    caixa.push({ para: email, assunto: "Seu código do VOX", texto: `Seu código: ${codigo}` });
    return enviar(200, {});
  }
  if (url.pathname === "/auth/v1/verify") {
    const email = String(corpo.email ?? "").toLowerCase();
    const c = codigos.get(email);
    if (!c || c.codigo !== String(corpo.token) || Date.now() - c.criado > VALIDADE_CODIGO_MS) {
      return enviar(403, { code: 403, error_code: "otp_expired", msg: "Token has expired or is invalid" });
    }
    codigos.delete(email);
    return enviar(200, sessao(email));
  }
  if (url.pathname === "/auth/v1/token" && url.searchParams.get("grant_type") === "refresh_token") {
    const email = tokens.get(String(corpo.refresh_token ?? ""));
    if (!email) return enviar(400, { error_code: "refresh_token_not_found", msg: "Invalid Refresh Token" });
    tokens.delete(String(corpo.refresh_token));
    return enviar(200, sessao(email));
  }
  if (url.pathname === "/functions/v1/vox-licenca" || url.pathname === "/functions/v1/smart-action") {
    const email = tokens.get(String(req.headers["authorization"] ?? "").replace(/^Bearer\s+/i, ""));
    const u = email ? usuarios.get(email)! : null;
    const r = await tratar(ctx, u ? { id: u.id, email: u.email, confirmado: true } : null, corpo);
    return enviar(r.http, r.corpo);
  }
  if (url.pathname === "/_teste/caixa") return enviar(200, caixa);
  if (url.pathname === "/_teste/expirar") {
    const c = codigos.get(String(corpo.email ?? "").toLowerCase());
    if (c) c.criado -= 2 * VALIDADE_CODIGO_MS;
    return enviar(200, {});
  }
  enviar(404, { message: "nao existe" });
});

servidor.listen(0, "127.0.0.1", () => {
  const a = servidor.address();
  console.log("PORTA " + (typeof a === "object" && a ? a.port : 0));
});
