import { useCallback, useEffect, useState } from "react";
import { Botao, Secao } from "../ui.jsx";
import { acompanhar } from "../api.js";
import { ProgressoInstalacao } from "./PrimeiraAbertura.jsx";
import * as Ic from "../icones.jsx";

/**
 * Tela de configuração: é aqui que o cliente cola a chave de API dele.
 *
 * Três decisões que valem a leitura:
 *
 * 1. A chave NUNCA volta do servidor. A tela recebe só "tem chave: sim" e o
 *    disfarce ("sk-ant-...4Xy2"). Chave inteira chegando no navegador acaba
 *    em log, captura de tela ou histórico do DevTools.
 *
 * 2. Salvar TESTA antes. Sem isso o pior caso é cruel: a pessoa cola a chave
 *    errada, a tela diz "salvo", e o erro só aparece dez minutos depois no
 *    meio de uma edição. O teste gasta poucos tokens.
 *
 * 3. O campo é type="password" com botão de ver. Pessoas configuram isso com
 *    alguém olhando a tela, ou gravando o próprio tutorial.
 */
export default function PainelConfig({ api, aoFechar, aoMudar }) {
  const [cfg, setCfg] = useState(null);
  const [chave, setChave] = useState("");
  const [vendo, setVendo] = useState(false);
  const [ocupado, setOcupado] = useState("");
  const [recado, setRecado] = useState(null);
  const [chaveLic, setChaveLic] = useState("");
  const [recadoLic, setRecadoLic] = useState(null);
  const [atu, setAtu] = useState(null);          // resposta de /api/atualizacao
  const [tarefaAtu, setTarefaAtu] = useState(null);

  const carregar = useCallback(async () => {
    try {
      const d = await api.config();
      setCfg(d);
      aoMudar?.(d);
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    }
  }, [api, aoMudar]);

  useEffect(() => { carregar(); }, [carregar]);

  async function salvar() {
    if (!chave.trim()) return;
    setOcupado("salvar");
    setRecado(null);
    try {
      const d = await api.salvarChave(chave.trim());
      setChave("");
      setVendo(false);
      setCfg((c) => ({ ...c, ...d }));
      aoMudar?.(d);
      setRecado({
        tipo: "ok",
        texto: `Chave aceita e guardada no cofre do Windows. Testei com ${d.testado_com} em ${d.segundos}s.`,
      });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function ativarLicenca() {
    if (!chaveLic.trim()) return;
    setOcupado("licenca");
    setRecadoLic(null);
    try {
      const d = await api.ativarLicenca(chaveLic.trim());
      setChaveLic("");
      await carregar();
      setRecadoLic({
        tipo: "ok",
        texto: `Licença ativada para ${d.cliente}`
          + (d.vence_em ? `, válida até ${d.vence_em}.` : ", sem prazo de validade."),
      });
    } catch (e) {
      setRecadoLic({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function testar() {
    setOcupado("testar");
    setRecado(null);
    try {
      const d = await api.testarChave();
      setRecado({ tipo: "ok", texto: `Conexão funcionando (${d.modelo}, ${d.segundos}s).` });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function remover() {
    setOcupado("remover");
    setRecado(null);
    try {
      const d = await api.removerChave();
      setCfg((c) => ({ ...c, ...d }));
      aoMudar?.(d);
      setRecado({ tipo: "ok", texto: "Chave removida do cofre deste computador." });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function verificarAtualizacao() {
    setOcupado("atualizacao");
    setAtu(null);
    setTarefaAtu(null);
    try {
      setAtu(await api.atualizacao());
    } catch (e) {
      setAtu({ offline: true, erro: e.message });
    } finally {
      setOcupado("");
    }
  }

  /** Baixa, confere e abre o instalador. O backend fecha o app em seguida:
   *  o instalador não consegue trocar arquivos que o próprio app está
   *  usando. A tarefa é acompanhada passo a passo para a pessoa ver o que
   *  está acontecendo — e, se a soma não bater, o erro aparece aqui e nada
   *  é instalado. */
  async function instalarAtualizacao() {
    setTarefaAtu({ estado: "rodando", etapa: 0, progresso: 0, etapas: [], mensagem: "" });
    try {
      const t = await api.atualizar();
      await acompanhar(t.id, setTarefaAtu);
    } catch (e) {
      setTarefaAtu({ estado: "erro", erro: e.message, etapas: [] });
    }
  }

  if (!cfg) {
    return <div className="p-6 text-[12px] text-zinc-500">carregando…</div>;
  }

  const temChave = cfg.tem_chave;
  const lic = cfg.licenca;

  return (
    <div className="flex max-h-[82vh] w-[560px] flex-col overflow-hidden rounded-xl
      border border-zinc-800 bg-zinc-900 shadow-2xl">

      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-zinc-800 px-4">
        <Ic.Engrenagem className="h-4 w-4 text-zinc-400" />
        <span className="text-[13px] font-semibold">Configuração</span>
        <div className="flex-1" />
        <button onClick={aoFechar} className="rounded p-1 text-zinc-500 hover:text-zinc-200">
          <Ic.Fechar className="h-4 w-4" />
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">

        {!cfg.cofre && (
          <p className="mb-4 rounded-lg border border-red-900/60 bg-red-950/40 p-3
            text-[12px] leading-relaxed text-red-300">
            {cfg.erro}
          </p>
        )}

        <Secao titulo="Licença">
          <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
            Cole a chave que você recebeu na compra. Sem ela o editor abre e
            edita normalmente, mas <strong className="text-zinc-300">não
            exporta</strong>. A conferência é feita neste computador, sem
            internet.
          </p>

          {lic?.ativa ? (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-900/60
              bg-emerald-950/30 px-3 py-2">
              <Ic.Ok className="h-4 w-4 shrink-0 text-emerald-400" />
              <span className="text-[12px] text-emerald-300">
                Licenciado para <strong>{lic.cliente}</strong>
                {lic.vence_em ? ` · até ${lic.vence_em}` : " · sem prazo"}
              </span>
            </div>
          ) : (
            <>
              <div className="mb-2 flex items-center gap-2 rounded-lg border
                border-red-900/60 bg-red-950/30 px-3 py-2">
                <Ic.Erro className="h-4 w-4 shrink-0 text-red-400" />
                <span className="text-[12px] text-red-300">
                  Sem licença — a exportação está bloqueada.
                </span>
              </div>
              <div className="flex gap-2">
                <input
                  value={chaveLic}
                  onChange={(e) => setChaveLic(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && ativarLicenca()}
                  placeholder="VOX-..."
                  spellCheck={false}
                  autoComplete="off"
                  className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950
                    px-3 py-2 font-mono text-[12px] uppercase text-zinc-200
                    outline-none placeholder:text-zinc-600 focus:border-emerald-700"
                />
                <Botao variante="forte" onClick={ativarLicenca}
                  disabled={!chaveLic.trim() || ocupado === "licenca"}>
                  {ocupado === "licenca" ? "conferindo…" : "Ativar"}
                </Botao>
              </div>
            </>
          )}

          {recadoLic && (
            <p className={`mt-3 rounded-lg border p-3 text-[12px] leading-relaxed ${
              recadoLic.tipo === "ok"
                ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-300"
                : "border-red-900/60 bg-red-950/40 text-red-300"}`}>
              {recadoLic.texto}
            </p>
          )}
        </Secao>

        <Secao titulo="Chave de API">
          <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
            A edição automática usa inteligência artificial, cobrada por uso na
            <strong className="text-zinc-300"> sua própria conta</strong>. Cole aqui a
            sua chave. Ela fica guardada no cofre de credenciais do Windows,
            nunca em arquivo de texto, e não é enviada para nenhum servidor
            nosso — as chamadas saem deste computador direto para o provedor.
          </p>

          {temChave ? (
            <div className="mb-3 flex items-center gap-2 rounded-lg border border-emerald-900/60
              bg-emerald-950/30 px-3 py-2">
              <Ic.Ok className="h-4 w-4 shrink-0 text-emerald-400" />
              <span className="text-[12px] text-emerald-300">
                Chave configurada: <code className="text-emerald-200">{cfg.chave_disfarcada}</code>
              </span>
            </div>
          ) : (
            <div className="mb-3 flex items-center gap-2 rounded-lg border border-amber-900/60
              bg-amber-950/30 px-3 py-2">
              <Ic.Erro className="h-4 w-4 shrink-0 text-amber-400" />
              <span className="text-[12px] text-amber-300">
                Sem chave. A edição automática fica indisponível.
              </span>
            </div>
          )}

          <div className="flex gap-2">
            <div className="relative flex-1">
              <input
                type={vendo ? "text" : "password"}
                value={chave}
                onChange={(e) => setChave(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && salvar()}
                placeholder={temChave ? "colar uma chave nova para substituir" : "sk-ant-..."}
                spellCheck={false}
                autoComplete="off"
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2
                  pr-9 font-mono text-[12px] text-zinc-200 outline-none
                  placeholder:text-zinc-600 focus:border-emerald-700"
              />
              <button
                onClick={() => setVendo((v) => !v)}
                title={vendo ? "esconder" : "mostrar"}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-zinc-500
                  hover:text-zinc-300">
                <Ic.Olho className="h-4 w-4" />
              </button>
            </div>
            <Botao variante="forte" onClick={salvar}
              disabled={!chave.trim() || ocupado === "salvar"}>
              {ocupado === "salvar" ? "testando…" : "Salvar"}
            </Botao>
          </div>

          <p className="mt-2 text-[11px] text-zinc-600">
            Ao salvar, faço uma chamada mínima de teste para confirmar que a
            chave funciona antes de guardar.
          </p>

          {recado && (
            <p className={`mt-3 rounded-lg border p-3 text-[12px] leading-relaxed ${
              recado.tipo === "ok"
                ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-300"
                : "border-red-900/60 bg-red-950/40 text-red-300"}`}>
              {recado.texto}
            </p>
          )}

          {temChave && (
            <div className="mt-3 flex gap-2">
              <Botao onClick={testar} disabled={ocupado === "testar"}>
                {ocupado === "testar" ? "testando…" : "Testar conexão"}
              </Botao>
              <Botao variante="perigo" onClick={remover} disabled={ocupado === "remover"}>
                Remover chave
              </Botao>
            </div>
          )}
        </Secao>

        <SecaoRemotion api={api} r={cfg.remotion || {}}
          aoMudar={(d) => setCfg((c) => ({ ...c, remotion: d }))} />

        <Secao titulo="Consumo neste computador">
          <p className="mb-2 text-[12px] leading-relaxed text-zinc-400">
            Contagem local, somada das respostas do provedor. Serve para
            conferir; a cobrança oficial é a do painel da sua conta.
          </p>
          <dl className="grid grid-cols-3 gap-2 text-center">
            {[
              ["chamadas", cfg.consumo?.chamadas ?? 0],
              ["tokens enviados", (cfg.consumo?.tokens_entrada ?? 0).toLocaleString("pt-BR")],
              ["tokens recebidos", (cfg.consumo?.tokens_saida ?? 0).toLocaleString("pt-BR")],
            ].map(([r, v]) => (
              <div key={r} className="rounded-lg border border-zinc-800 bg-zinc-950 p-2">
                <dd className="text-[15px] font-semibold text-zinc-200">{v}</dd>
                <dt className="text-[11px] text-zinc-500">{r}</dt>
              </div>
            ))}
          </dl>
          {cfg.consumo?.custo == null && (cfg.consumo?.chamadas ?? 0) > 0 && (
            <p className="mt-2 text-[11px] text-zinc-600">
              Valor em dinheiro não é mostrado porque a tabela de preços ainda
              não foi conferida — número inventado aqui viraria cobrança errada
              na sua tela.
            </p>
          )}
        </Secao>

        <Secao titulo="Atualização">
          <p className="mb-3 text-[12px] leading-relaxed text-zinc-400">
            Versão instalada: <strong className="text-zinc-300">{cfg.versao}</strong>.
            A verificação consulta as versões publicadas. O instalador só roda
            depois de a assinatura SHA-256 conferir, e não toca nos seus
            projetos, na configuração nem na licença.
          </p>

          {!atu && (
            <Botao onClick={verificarAtualizacao} disabled={ocupado === "atualizacao"}>
              {ocupado === "atualizacao" ? "consultando…" : "Verificar atualização"}
            </Botao>
          )}

          {atu?.offline && (
            <div className="rounded-lg border border-amber-900/60 bg-amber-950/30 p-3">
              <p className="text-[12px] text-amber-300">
                Não consegui consultar as versões publicadas — sem internet,
                ou nada foi publicado ainda.
              </p>
              <Botao className="mt-2" onClick={verificarAtualizacao}>Tentar de novo</Botao>
            </div>
          )}

          {atu && !atu.offline && !atu.disponivel && !atu.incompleta && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-900/60
              bg-emerald-950/30 px-3 py-2">
              <Ic.Ok className="h-4 w-4 shrink-0 text-emerald-400" />
              <span className="text-[12px] text-emerald-300">
                Você está na versão mais recente ({atu.atual}).
              </span>
            </div>
          )}

          {atu?.incompleta && (
            <p className="rounded-lg border border-amber-900/60 bg-amber-950/30 p-3
              text-[12px] text-amber-300">
              A versão {atu.versao} foi publicada sem instalador ou sem a soma
              de verificação. Por segurança, não baixo.
            </p>
          )}

          {atu?.disponivel && (
            <div className="rounded-lg border border-emerald-900/60 bg-emerald-950/20 p-3">
              <p className="text-[12px] text-emerald-300">
                <strong>Versão {atu.versao} disponível</strong>
                {atu.publicada_em && ` · publicada em ${new Date(atu.publicada_em).toLocaleDateString("pt-BR")}`}
                {atu.bytes > 0 && ` · ${(atu.bytes / 1048576).toFixed(0)} MB`}
              </p>
              {atu.novidades && (
                <pre className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap
                  font-sans text-[11px] leading-relaxed text-zinc-400">{atu.novidades}</pre>
              )}

              {!tarefaAtu && (
                <Botao variante="forte" className="mt-3" onClick={instalarAtualizacao}>
                  Baixar e instalar
                </Botao>
              )}

              {tarefaAtu && tarefaAtu.estado === "rodando" && (
                <div className="mt-3">
                  <p className="text-[12px] text-zinc-300">
                    {tarefaAtu.etapas?.[tarefaAtu.etapa]?.nome || "preparando…"}
                    {tarefaAtu.mensagem && (
                      <span className="text-zinc-500"> — {tarefaAtu.mensagem}</span>
                    )}
                  </p>
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-zinc-800">
                    <div className="h-full bg-emerald-500 transition-[width]"
                      style={{ width: `${Math.round((tarefaAtu.progresso || 0) * 100)}%` }} />
                  </div>
                </div>
              )}

              {tarefaAtu?.estado === "ok" && (
                <p className="mt-3 rounded-lg border border-emerald-900/60 bg-emerald-950/30
                  p-3 text-[12px] leading-relaxed text-emerald-300">
                  Instalador aberto. O VOX Videos vai fechar agora; siga as telas
                  do instalador e ele reabre sozinho ao terminar.
                </p>
              )}

              {tarefaAtu?.estado === "erro" && (
                <div className="mt-3">
                  <p className="rounded-lg border border-red-900/60 bg-red-950/40 p-3
                    text-[12px] leading-relaxed text-red-300">
                    {tarefaAtu.erro}
                  </p>
                  <Botao className="mt-2" onClick={instalarAtualizacao}>Tentar de novo</Botao>
                </div>
              )}
            </div>
          )}
        </Secao>

        <Secao titulo="Sobre">
          <dl className="space-y-1 text-[12px]">
            <div className="flex justify-between">
              <dt className="text-zinc-500">versão</dt>
              <dd className="font-mono text-zinc-300">{cfg.versao}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-zinc-500">provedor</dt>
              <dd className="text-zinc-300">{cfg.provedor}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-zinc-500">modelo</dt>
              <dd className="font-mono text-zinc-300">{cfg.modelo}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-zinc-500">a chave fica em</dt>
              <dd className="text-zinc-300">Gerenciador de Credenciais do Windows</dd>
            </div>
          </dl>
        </Secao>

        <DetalhesTecnicos api={api} />
      </div>
    </div>
  );
}


/**
 * Encoder e placa de vídeo: detalhe técnico que não aparece na barra do
 * topo (o cliente não precisa ler "libx264"). Fica aqui, recolhido, para
 * suporte e para quem quiser conferir. Os dados vêm de /api/capacidades.
 */
export function DetalhesTecnicos({ api }) {
  const [caps, setCaps] = useState(null);
  const [erro, setErro] = useState("");
  useEffect(() => {
    let vivo = true;
    api.capacidades?.()
      .then((c) => { if (vivo) setCaps(c); })
      .catch((e) => { if (vivo) setErro(e.message); });
    return () => { vivo = false; };
  }, [api]);
  const hw = caps?.hardware || [];
  const tps = Number(caps?.tempo_por_segundo);
  return (
    <details className="mt-4 rounded-lg border border-zinc-800 bg-zinc-950/40 p-3" data-detalhes-tecnicos>
      <summary className="cursor-pointer select-none text-[12px] font-semibold text-zinc-300">
        Detalhes técnicos
      </summary>
      {erro ? (
        <p className="mt-2 text-[12px] text-red-300">{erro}</p>
      ) : !caps ? (
        <p className="mt-2 text-[12px] text-zinc-500">carregando…</p>
      ) : (
        <dl className="mt-2 space-y-1 text-[12px]">
          <div className="flex justify-between gap-3">
            <dt className="text-zinc-500">encoder em uso</dt>
            <dd className="font-mono text-zinc-300">{caps.escolhido}{caps.nome && caps.nome !== caps.escolhido ? ` (${caps.nome})` : ""}</dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-zinc-500">placa de vídeo encontrada</dt>
            <dd className="text-right text-zinc-300">
              {hw.length ? hw.map((h) => h.nome || h.encoder).join(", ") : "nenhuma (usa o processador)"}
            </dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-zinc-500">tempo de exportação</dt>
            <dd className="text-zinc-300">
              {Number.isFinite(tps) && tps > 0
                ? `~${tps.toLocaleString("pt-BR")} s por segundo de vídeo` : "—"}
            </dd>
          </div>
        </dl>
      )}
    </details>
  );
}


/**
 * Motion graphics (Remotion): ativar com aceite, baixar com progresso e
 * cancelar, chave de licença do PRÓPRIO usuário, desativar e remover.
 *
 * O VOX não distribui o Remotion: o botão "Ativar" primeiro mostra o aviso
 * de licença; só depois do "li e aceito" o backend baixa Node, pacotes e
 * Chrome para a pasta base da pessoa. Tudo o que esta tela mostra vem de
 * /api/remotion/estado e da tarefa de instalação — nada é suposto.
 */
function SecaoRemotion({ api, r, aoMudar }) {
  const [aviso, setAviso] = useState(false);     // modal do aceite aberto
  const [aceitei, setAceitei] = useState(false);
  const [tarefa, setTarefa] = useState(null);     // instalação em curso
  const [chave, setChave] = useState("");
  const [recado, setRecado] = useState(null);
  const [ocupado, setOcupado] = useState("");
  const ren = r.renders || {};

  const recarregar = useCallback(async () => {
    try { aoMudar(await api.remotionEstado()); } catch { /* a tela segue com o que tem */ }
  }, [api, aoMudar]);

  // instalação já em curso quando a tela abriu (ex.: fechou e reabriu)
  useEffect(() => {
    if (r.instalando && !tarefa) api.tarefa(r.instalando).then(setTarefa).catch(() => {});
  }, [r.instalando, tarefa, api]);

  // acompanha a tarefa de instalação
  useEffect(() => {
    if (!tarefa || tarefa.estado !== "rodando") return undefined;
    let vivo = true;
    const tick = async () => {
      try {
        const t = await api.tarefa(tarefa.id);
        if (!vivo) return;
        setTarefa(t);
        if (t.estado !== "rodando") {
          await recarregar();
          setRecado(t.estado === "ok"
            ? { tipo: "ok", texto: `Remotion instalado (Node ${t.resultado?.node}, ${t.resultado?.tamanho_mb} MB em ${t.resultado?.pasta}).` }
            : { tipo: "erro", texto: t.erro || "a instalação não terminou" });
        }
      } catch (e) {
        if (vivo) setRecado({ tipo: "erro", texto: e.message });
      }
    };
    const h = setInterval(tick, 1500);
    return () => { vivo = false; clearInterval(h); };
  }, [tarefa, api, recarregar]);

  async function ativar() {
    setRecado(null);
    setOcupado("ativar");
    try {
      const t = await api.remotionAtivar();
      setAviso(false);
      setTarefa(t);
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function cancelar() {
    if (!tarefa) return;
    try { await api.cancelarTarefa(tarefa.id); } catch (e) { setRecado({ tipo: "erro", texto: e.message }); }
  }

  async function remover() {
    setOcupado("remover");
    setRecado(null);
    try {
      const d = await api.remotionRemover();
      setTarefa(null);
      aoMudar(d);
      setRecado({ tipo: "ok", texto: d.removido
        ? "Remotion desativado e removido deste computador."
        : "Desativado, mas a pasta não pôde ser apagada por completo." });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function salvarChave() {
    if (!chave.trim()) return;
    setOcupado("chave");
    setRecado(null);
    try {
      const d = await api.salvarChaveRemotion(chave.trim());
      setChave("");
      aoMudar(d);
      setRecado({ tipo: "ok", texto: "Sua chave foi guardada no cofre do Windows e vai em cada render para a sua conta na Remotion." });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  async function removerChave() {
    setOcupado("chave-remover");
    try {
      aoMudar(await api.removerChaveRemotion());
      setRecado({ tipo: "ok", texto: "Chave removida. Os renders seguem como licença gratuita." });
    } catch (e) {
      setRecado({ tipo: "erro", texto: e.message });
    } finally {
      setOcupado("");
    }
  }

  const instalando = tarefa?.estado === "rodando";

  return (
    <Secao titulo="Motion graphics (Remotion)">
      <p className="mb-2 text-[12px] leading-relaxed text-zinc-400">
        Títulos animados, lower thirds, contadores e cards são renderizados pelo
        Remotion, um software de terceiros que <strong className="text-zinc-300">não vem
        com o VOX</strong>: você aceita os termos aqui e ele é baixado e instalado no seu
        computador. A <strong className="text-zinc-300">edição automática e os modelos
        precisam dele</strong>; o restante do editor funciona sem.
      </p>

      <p className={`mb-3 rounded-lg border px-3 py-2 text-[12px]
        ${r.pronto ? "border-emerald-900/60 bg-emerald-950/30 text-emerald-200"
          : "border-amber-900/60 bg-amber-950/30 text-amber-200"}`}>
        {r.pronto
          ? `Instalado em ${r.pasta} (${r.tamanho_mb == null ? "calculando o tamanho…" : `${r.tamanho_mb} MB`}).`
          : r.aceito
            ? (r.bloqueio || r.motivo || "Instalação incompleta.")
            : "Não instalado: a edição automática e os modelos ficam bloqueados até instalar."}
      </p>

      {instalando && (
        <div className="mb-3">
          <ProgressoInstalacao tarefa={tarefa} downloadMb={r.download_estimado_mb}
            aoCancelar={cancelar} />
        </div>
      )}

      {!instalando && !r.pronto && (
        <div className="mb-3 flex flex-wrap gap-2">
          <Botao variante="forte" onClick={() => { setAceitei(false); setAviso(true); }}>
            {r.aceito ? "Baixar e instalar de novo" : "Ativar motion graphics (Remotion)"}
          </Botao>
          {r.aceito && (
            <Botao variante="perigo" onClick={remover} disabled={ocupado === "remover"}>
              Desativar e remover Remotion
            </Botao>
          )}
        </div>
      )}

      {aviso && (
        <div className="mb-3 rounded-lg border border-amber-900/60 bg-amber-950/30 p-3">
          <p className="text-[12px] font-semibold text-amber-200">Antes de ativar, leia:</p>
          <p className="mt-1 text-[12px] leading-relaxed text-amber-100/90">{r.aviso_licenca}</p>
          <p className="mt-1 text-[12px]">
            <a href={r.link_licenca} target="_blank" rel="noreferrer"
              className="text-amber-300 underline">Licença e preços da Remotion (remotion.pro)</a>
          </p>
          <label className="mt-2 flex items-start gap-2 text-[12px] text-amber-100">
            <input type="checkbox" checked={aceitei} onChange={(e) => setAceitei(e.target.checked)}
              className="mt-0.5" />
            Li e aceito: a licença do Remotion é minha responsabilidade, e o VOX vai baixar e
            instalar o Node.js, os pacotes do Remotion e o Chrome Headless Shell (≈ {r.download_estimado_mb} MB) neste computador.
          </label>
          <div className="mt-2 flex gap-2">
            <Botao variante="forte" onClick={ativar} disabled={!aceitei || ocupado === "ativar"}>
              {ocupado === "ativar" ? "começando…" : "Aceitar e baixar"}
            </Botao>
            <Botao onClick={() => setAviso(false)}>Agora não</Botao>
          </div>
        </div>
      )}

      {r.pronto && (
        <>
          <dl className="mb-3 grid grid-cols-3 gap-2 text-center">
            {[["renders", ren.renders ?? 0], ["neste mês", ren.renders_no_mes ?? 0],
              ["na fila", r.fila?.na_fila ?? 0]].map(([k, v]) => (
                <div key={k} className="rounded-lg border border-zinc-800 bg-zinc-950 p-2">
                  <dd className="text-[15px] font-semibold text-zinc-200">{v}</dd>
                  <dt className="text-[11px] text-zinc-500">{k}</dt>
                </div>
              ))}
          </dl>
          <p className="mb-2 text-[11px] text-zinc-500">
            Contagem local dos renders bem-sucedidos. Se a sua empresa precisa do plano pago da
            Remotion, a cobrança é feita por eles, na sua conta.
          </p>
          {r.tem_chave_licenca ? (
            <p className="mb-2 text-[12px] text-zinc-300">
              Sua chave de licença da Remotion: <code className="text-emerald-200">{r.chave_disfarcada}</code>
            </p>
          ) : (
            <p className="mb-2 text-[12px] text-zinc-400">
              Chave de licença (opcional): sem ela os renders vão como licença gratuita, que vale
              para pessoa física e empresa de até 3 pessoas.
            </p>
          )}
          <div className="mb-3 flex gap-2">
            <input type="password" value={chave} onChange={(e) => setChave(e.target.value)}
              placeholder={r.tem_chave_licenca ? "colar uma chave nova para substituir" : "sua chave do remotion.pro (opcional)"}
              className="min-w-0 flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2
                text-[12px] text-zinc-200 outline-none focus:border-emerald-700" />
            <Botao variante="forte" onClick={salvarChave} disabled={!chave.trim() || ocupado === "chave"}>
              {ocupado === "chave" ? "salvando…" : "Salvar"}
            </Botao>
            {r.tem_chave_licenca && (
              <Botao variante="perigo" onClick={removerChave} disabled={ocupado === "chave-remover"}>Remover</Botao>
            )}
          </div>
          <Botao variante="perigo" onClick={remover} disabled={ocupado === "remover"}>
            {ocupado === "remover" ? "removendo…" : "Desativar e remover Remotion"}
          </Botao>
        </>
      )}

      {recado && (
        <p className={`mt-2 text-[12px] ${recado.tipo === "erro" ? "text-red-300" : "text-emerald-300"}`}>
          {recado.texto}
        </p>
      )}
    </Secao>
  );
}
