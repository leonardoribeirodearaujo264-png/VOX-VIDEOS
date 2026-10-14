import { useEffect, useState } from "react";
import { Botao } from "../ui.jsx";
import AtivarLicenca from "./AtivarLicenca.jsx";
import * as Ic from "../icones.jsx";

/**
 * Tela cheia "Ativar o VOX" (ativação por e-mail).
 *
 * O App mostra esta tela no lugar do editor quando GET /api/ativacao diz
 * `configurado: true` e `licenciado: false`. Quem decide é o backend: aqui
 * só se pede o código, se confere e se mostra o estado que ele devolver.
 *
 * Passos: e-mail -> código de 6 dígitos -> ativo | pendente | bloqueado.
 * Os erros (código errado, expirado, muitos pedidos, sem internet) chegam
 * prontos em português no `detail` do backend e são mostrados como vêm.
 *
 * A lógica fica em funções puras (passoDe, pedirCodigo, confirmarCodigo,
 * verificarDeNovo) para o teste percorrer o fluxo sem navegador.
 * `estadoInicial` só existe para o teste renderizar um passo direto.
 */

export const TEXTO_PENDENTE =
  "Pedido recebido. Você recebe um e-mail assim que o seu acesso for liberado.";
export const TEXTO_BLOQUEADO = "Seu acesso foi suspenso. Fale com o suporte.";

/** O App precisa barrar o editor? Só com o servidor de ativação configurado. */
export function precisaAtivar(at) {
  return at?.configurado === true && at.licenciado !== true;
}

/** Estado do backend -> passo da tela. */
export function passoDe(at) {
  if (!at) return "email";
  if (at.licenciado) return "ativo";
  if (at.status === "bloqueado") return "bloqueado";
  if (at.status === "pendente") return "pendente";
  if (at.status === "codigo_enviado") return "codigo";
  // "ativo" mas não licenciado (ex.: não deu para confirmar a licença agora):
  // a pessoa confere de novo em vez de recomeçar pelo e-mail
  if (at.status === "ativo" || at.status === "expirada") return "verificar";
  return "email";
}

/** Só números, no máximo 6 (colar "123 456" também vale). */
export function soDigitos(v) {
  return String(v || "").replace(/\D/g, "").slice(0, 6);
}

/** Resposta no formato de GET /api/ativacao -> o que a tela aplica. */
export function resultadoDe(at) {
  const passo = passoDe(at);
  const fixo = ["ativo", "pendente", "bloqueado"].includes(passo);
  return {
    ativacao: at,
    passo,
    recado: at?.mensagem && !fixo ? { tipo: "aviso", texto: at.mensagem } : null,
  };
}

export async function pedirCodigo(api, email) {
  try {
    const d = await api.ativacaoCodigo(email);
    return { passo: "codigo", recado: { tipo: "ok", texto: d.mensagem } };
  } catch (e) {
    return { recado: { tipo: "erro", texto: e.message } };
  }
}

export async function confirmarCodigo(api, email, codigo) {
  try {
    return resultadoDe(await api.ativacaoConfirmar(email, codigo));
  } catch (e) {
    return { recado: { tipo: "erro", texto: e.message } };
  }
}

export async function verificarDeNovo(api) {
  try {
    return resultadoDe(await api.ativacaoVerificar());
  } catch (e) {
    return { recado: { tipo: "erro", texto: e.message } };
  }
}

const campo = `w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2.5
  text-[13px] text-zinc-200 outline-none placeholder:text-zinc-600 focus:border-emerald-700`;

function Recado({ recado }) {
  if (!recado) return null;
  return (
    <p role={recado.tipo === "erro" ? "alert" : "status"}
      className={`mt-3 rounded-lg border p-3 text-[12px] leading-relaxed ${
        recado.tipo === "ok"
          ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-300"
          : recado.tipo === "aviso"
            ? "border-amber-900/60 bg-amber-950/30 text-amber-200"
            : "border-red-900/60 bg-red-950/40 text-red-300"}`}>
      {recado.texto}
    </p>
  );
}

export default function AtivarVox({ api, ativacao, aoLiberar, estadoInicial }) {
  const ini = estadoInicial || {};
  const [at, setAt] = useState(ativacao || null);
  const [passo, setPasso] = useState(ini.passo || passoDe(ativacao));
  const [email, setEmail] = useState(ini.email ?? ativacao?.email ?? "");
  const [codigo, setCodigo] = useState(ini.codigo || "");
  const [recado, setRecado] = useState(ini.recado ?? resultadoDe(ativacao).recado);
  const [ocupado, setOcupado] = useState("");
  const [comChave, setComChave] = useState(!!ini.chave);

  function aplicar(r) {
    if (r.ativacao) {
      setAt(r.ativacao);
      if (r.ativacao.email) setEmail(r.ativacao.email);
    }
    if (r.passo) setPasso(r.passo);
    setRecado(r.recado ?? null);
  }

  // ativado: mostra "VOX ativado." por um instante e abre o editor
  useEffect(() => {
    if (passo !== "ativo") return undefined;
    const h = setTimeout(() => aoLiberar?.(at), 1200);
    return () => clearTimeout(h);
  }, [passo, at, aoLiberar]);

  async function rodar(nome, fn) {
    if (ocupado) return;
    setOcupado(nome);
    try { aplicar(await fn()); } finally { setOcupado(""); }
  }

  const receber = () => email.trim()
    && rodar("codigo", async () => {
      const r = await pedirCodigo(api, email.trim());
      if (r.passo === "codigo") setCodigo("");
      return r;
    });
  const ativar = () => codigo.length === 6
    && rodar("ativar", () => confirmarCodigo(api, email.trim(), codigo));
  const reenviar = () => rodar("reenviar", () => pedirCodigo(api, email.trim()));
  const verificar = () => rodar("verificar", () => verificarDeNovo(api));

  async function outroEmail() {
    if (ocupado) return;
    setOcupado("sair");
    // trocar de e-mail apaga o pedido anterior; se falhar, o próximo
    // "Receber código" substitui assim mesmo
    try { await api.ativacaoSair(); } catch { /* segue para o e-mail */ }
    setOcupado("");
    setCodigo("");
    setRecado(null);
    setPasso("email");
  }

  async function aposChave() {
    try { aplicar(resultadoDe(await api.ativacao())); }
    catch (e) { setRecado({ tipo: "erro", texto: e.message }); }
  }

  const extra = at?.mensagem && ![TEXTO_PENDENTE, TEXTO_BLOQUEADO].includes(at.mensagem)
    ? at.mensagem : null;

  let corpo;
  if (comChave) {
    corpo = (
      <>
        <AtivarLicenca api={api} lic={{ ativa: false }} aoAtivar={aposChave} naAtivacao />
        <button type="button" onClick={() => setComChave(false)}
          className="mt-4 text-[12px] text-zinc-400 underline hover:text-zinc-200">
          Voltar para a ativação por e-mail
        </button>
      </>
    );
  } else if (passo === "ativo") {
    corpo = (
      <div className="text-center" data-passo="ativo">
        <div className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-full
          border border-emerald-900/60 bg-emerald-950/40">
          <Ic.Ok className="h-6 w-6 text-emerald-400" />
        </div>
        <p className="text-[15px] font-semibold text-emerald-300">VOX ativado.</p>
        <p className="mt-1 text-[12px] text-zinc-500">Abrindo o editor…</p>
        <Botao variante="forte" className="mt-4" onClick={() => aoLiberar?.(at)}>
          Abrir o VOX
        </Botao>
      </div>
    );
  } else if (passo === "pendente") {
    corpo = (
      <div data-passo="pendente">
        <p className="rounded-lg border border-amber-900/60 bg-amber-950/30 p-3
          text-[13px] leading-relaxed text-amber-200">{TEXTO_PENDENTE}</p>
        {email && <p className="mt-2 text-[12px] text-zinc-500">Pedido feito com {email}.</p>}
        {extra && <p className="mt-2 text-[12px] text-zinc-400">{extra}</p>}
        <div className="mt-4 flex flex-wrap gap-2">
          <Botao variante="forte" onClick={verificar} disabled={!!ocupado}>
            {ocupado === "verificar" ? "verificando…" : "Verificar de novo"}
          </Botao>
          <Botao variante="fantasma" onClick={outroEmail} disabled={!!ocupado}>
            Usar outro e-mail
          </Botao>
        </div>
      </div>
    );
  } else if (passo === "bloqueado") {
    corpo = (
      <div data-passo="bloqueado">
        <p className="flex items-start gap-2 rounded-lg border border-red-900/60 bg-red-950/30
          p-3 text-[13px] leading-relaxed text-red-300">
          <Ic.Cadeado className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          {TEXTO_BLOQUEADO}
        </p>
        {extra && <p className="mt-2 text-[12px] text-zinc-400">{extra}</p>}
        <div className="mt-4">
          <Botao variante="normal" onClick={verificar} disabled={!!ocupado}>
            {ocupado === "verificar" ? "verificando…" : "Verificar de novo"}
          </Botao>
        </div>
      </div>
    );
  } else if (passo === "verificar") {
    corpo = (
      <div data-passo="verificar">
        <p className="text-[13px] leading-relaxed text-zinc-300">
          Não conseguimos confirmar o seu acesso agora.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Botao variante="forte" onClick={verificar} disabled={!!ocupado}>
            {ocupado === "verificar" ? "verificando…" : "Verificar de novo"}
          </Botao>
          <Botao variante="fantasma" onClick={outroEmail} disabled={!!ocupado}>
            Usar outro e-mail
          </Botao>
        </div>
      </div>
    );
  } else if (passo === "codigo") {
    corpo = (
      <div data-passo="codigo">
        <p className="mb-3 text-[13px] leading-relaxed text-zinc-300">
          Digite o código de 6 dígitos que enviamos para{" "}
          <strong className="text-zinc-100">{email}</strong>.
        </p>
        <label className="mb-1.5 block text-[12px] text-zinc-400" htmlFor="vox-codigo">
          Código
        </label>
        <div className="flex gap-2">
          <input id="vox-codigo"
            value={codigo}
            onChange={(e) => setCodigo(soDigitos(e.target.value))}
            onKeyDown={(e) => e.key === "Enter" && ativar()}
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]*"
            maxLength={6}
            placeholder="000000"
            aria-label="Código de 6 dígitos"
            autoFocus
            className={`${campo} text-center font-mono text-[18px] tracking-[.5em]`} />
          <Botao variante="forte" onClick={ativar}
            disabled={codigo.length !== 6 || !!ocupado} className="px-4">
            {ocupado === "ativar" ? "conferindo…" : "Ativar"}
          </Botao>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Botao variante="fantasma" onClick={reenviar} disabled={!!ocupado}>
            {ocupado === "reenviar" ? "enviando…" : "Reenviar código"}
          </Botao>
          <Botao variante="fantasma" onClick={outroEmail} disabled={!!ocupado}>
            Usar outro e-mail
          </Botao>
        </div>
      </div>
    );
  } else {
    corpo = (
      <div data-passo="email">
        <p className="mb-4 text-[13px] leading-relaxed text-zinc-400">
          Para usar o VOX neste computador, confirme o seu e-mail. Enviamos um
          código de 6 dígitos para ele.
        </p>
        <label className="mb-1.5 block text-[12px] text-zinc-400" htmlFor="vox-email">
          Seu e-mail
        </label>
        <div className="flex gap-2">
          <input id="vox-email" type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && receber()}
            placeholder="voce@exemplo.com"
            autoComplete="email"
            spellCheck={false}
            autoFocus
            className={campo} />
          <Botao variante="forte" onClick={receber}
            disabled={!email.trim() || !!ocupado} className="shrink-0 px-4">
            {ocupado === "codigo" ? "enviando…" : "Receber código"}
          </Botao>
        </div>
      </div>
    );
  }

  return (
    <div className="grid h-screen place-items-center overflow-y-auto bg-vox-fundo p-4 text-zinc-200"
      data-ativar-vox>
      <div className="w-[440px] max-w-full rounded-xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
        <h1 className="mb-1 text-[18px] font-semibold text-zinc-100">Ativar o VOX</h1>
        <p className="mb-5 text-[12px] text-zinc-500">
          {comChave ? "Ativação com chave de licença" : "Ativação por e-mail"}
        </p>

        {corpo}

        {!comChave && <Recado recado={recado} />}

        {!comChave && passo !== "ativo" && (
          <button type="button" onClick={() => setComChave(true)}
            className="mt-6 block text-[11px] text-zinc-500 underline hover:text-zinc-300">
            Tenho uma chave de licença
          </button>
        )}
      </div>
    </div>
  );
}
