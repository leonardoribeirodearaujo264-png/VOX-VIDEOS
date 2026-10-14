// Edge Function "vox-licenca" (Supabase). Liga logica.ts ao banco, ao Resend
// e a chave privada Ed25519. Segredos (Edge Functions > Secrets):
//   LICENCA_CHAVE_PRIVADA  gerada por _ferramentas/gerar_chave_ativacao.py
//   EMAIL_ADMIN            o e-mail do administrador
//   RESEND_API_KEY         chave do Resend (Sending access)
//   EMAIL_REMETENTE        ex.: VOX Videos <acesso@voxvideo.com>
// SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY o proprio Supabase ja fornece.
// "Verify JWT" DESLIGADO: o token do usuario e conferido aqui dentro.
import { createClient } from "npm:@supabase/supabase-js@2";
import { type Linha, type Repo, type Status, tratar, type Usuario } from "./logica.ts";

const CONFIG = "#config"; // linha de configuracao na tabela unica
const env = (k: string) => (Deno.env.get(k) ?? "").trim();
// chave de servico: a antiga (SUPABASE_SERVICE_ROLE_KEY) ou, em projeto que
// so tem as novas, a primeira de SUPABASE_SECRET_KEYS (JSON {nome: chave})
function chaveServico(): string {
  if (env("SUPABASE_SERVICE_ROLE_KEY")) return env("SUPABASE_SERVICE_ROLE_KEY");
  try {
    return String(Object.values(JSON.parse(env("SUPABASE_SECRET_KEYS") || "{}"))[0] ?? "");
  } catch {
    return "";
  }
}
const db = createClient(env("SUPABASE_URL"), chaveServico(), {
  auth: { persistSession: false, autoRefreshToken: false },
});

const repo: Repo = {
  async porUsuario(id) {
    const { data, error } = await db.from("vox_licencas").select("*").eq("user_id", id).maybeSingle();
    if (error) throw error;
    return data as Linha | null;
  },
  async porEmail(email) {
    const { data, error } = await db.from("vox_licencas").select("*").eq("email", email).maybeSingle();
    if (error) throw error;
    return data as Linha | null;
  },
  async inserir(l) {
    const { data, error } = await db.from("vox_licencas").insert(l).select("*").single();
    if (error) throw error;
    return data as Linha;
  },
  async atualizar(email, campos) {
    const { data, error } = await db.from("vox_licencas").update(campos).eq("email", email).select("*").maybeSingle();
    if (error) throw error;
    return data as Linha | null;
  },
  async listar(busca: string, status: Status | "") {
    let q = db.from("vox_licencas").select("*").neq("email", CONFIG).order("criado_em", { ascending: false }).limit(500);
    if (busca) q = q.ilike("email", `%${busca.replace(/[%_\\]/g, (c) => "\\" + c)}%`);
    if (status) q = q.eq("status", status);
    const { data, error } = await q;
    if (error) throw error;
    return (data ?? []) as Linha[];
  },
  // configuracao = a linha especial '#config' (so existe APROVACAO)
  async config(_chave) {
    const { data, error } = await db.from("vox_licencas").select("observacao").eq("email", CONFIG).maybeSingle();
    if (error) throw error;
    return (data?.observacao as string | undefined) ?? null;
  },
  async definirConfig(_chave, valor) {
    const { error } = await db.from("vox_licencas")
      .upsert({ email: CONFIG, status: "bloqueado", observacao: valor, origem: "admin" }, { onConflict: "email" });
    if (error) throw error;
  },
};

const correio = {
  async enviar(para: string, assunto: string, texto: string) {
    const r = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${env("RESEND_API_KEY")}`, "Content-Type": "application/json" },
      body: JSON.stringify({ from: env("EMAIL_REMETENTE"), to: [para], subject: assunto, text: texto }),
    });
    if (!r.ok) throw new Error(`Resend HTTP ${r.status}`);
  },
};

let chavePrivada: Promise<CryptoKey> | null = null;
function assinar(dados: Uint8Array): Promise<Uint8Array> {
  chavePrivada ??= crypto.subtle.importKey(
    "pkcs8",
    Uint8Array.from(atob(env("LICENCA_CHAVE_PRIVADA")), (c) => c.charCodeAt(0)),
    { name: "Ed25519" },
    false,
    ["sign"],
  );
  return chavePrivada.then(async (k) => new Uint8Array(await crypto.subtle.sign("Ed25519", k, dados)));
}

function json(corpo: unknown, http = 200) {
  return new Response(JSON.stringify(corpo), { status: http, headers: { "Content-Type": "application/json" } });
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ ok: false }, 405);
  let usuario: Usuario | null = null;
  const token = (req.headers.get("Authorization") ?? "").replace(/^Bearer\s+/i, "");
  if (token) {
    const { data } = await db.auth.getUser(token);
    if (data?.user?.email) {
      usuario = { id: data.user.id, email: data.user.email, confirmado: !!data.user.email_confirmed_at };
    }
  }
  let corpo: Record<string, unknown> = {};
  try {
    corpo = await req.json();
  } catch { /* corpo vazio = status */ }
  try {
    const r = await tratar({ repo, correio, assinar, emailAdmin: env("EMAIL_ADMIN") }, usuario, corpo);
    return json(r.corpo, r.http);
  } catch (e) {
    console.error("[vox-licenca]", e instanceof Error ? e.message : e);
    return json({ ok: false, mensagem: "O servidor de ativação falhou. Tente de novo em alguns minutos." }, 500);
  }
});
