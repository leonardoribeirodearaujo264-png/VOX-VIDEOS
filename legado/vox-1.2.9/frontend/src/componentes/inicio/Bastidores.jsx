import { useEffect, useRef, useState } from "react";
import { api } from "../../api.js";
import { candidatosDaLimpeza, formatarBytes } from "../../estudio.js";

/** Bastidores: a versão do app e a limpeza do cache. Custo da IA e espaço em
 *  disco entram nas próximas etapas (o backend ainda não tem essas rotas).
 *  `atualizacao`: o que o App já consultou ao abrir (evita bater de novo no
 *  GitHub a cada volta para o início); sem ela, consulta aqui. */
export default function Bastidores({ atualizacao }) {
  return (
    <section aria-labelledby="e-bast" data-bastidores className="rounded-r3 border border-[var(--e-linha)] bg-[var(--e-papel)] p-4 e-sombra">
      <h2 id="e-bast" className="e-titulo mb-3 text-[16px] font-semibold">Bastidores</h2>
      <Versao dada={atualizacao} />
      <hr className="my-3 border-[var(--e-linha)]" />
      <LimpezaCache />
    </section>
  );
}

function Versao({ dada }) {
  const [buscada, setBuscada] = useState(null);
  const [erro, setErro] = useState(null);
  useEffect(() => {
    if (dada) return undefined;
    let vivo = true;
    api.atualizacao().then((i) => vivo && setBuscada(i)).catch((e) => vivo && setErro(e.message));
    return () => { vivo = false; };
  }, [dada]);
  const info = dada || buscada;

  if (erro && !info) return <p role="alert" className="text-[12px] text-[var(--e-perigo)]">Não consegui consultar a versão: {erro}</p>;
  if (!info) return <p role="status" className="text-[12px] text-[var(--e-mudo)]">Consultando a versão…</p>;
  return (
    <div className="text-[12px]" data-versao>
      <p className="font-semibold">VOX {info.atual}</p>
      {info.disponivel && (
        <p className="mt-1 rounded-r1 bg-[var(--e-aviso-tinta)] p-2 text-[var(--e-aviso)]">
          A versão {info.versao} está publicada. Para atualizar, abra a Configuração (engrenagem) e use Atualização.
        </p>
      )}
      {!info.disponivel && info.incompleta && (
        <p className="mt-1 text-[var(--e-aviso)]">A versão {info.versao} foi publicada sem o arquivo de instalação; ainda não dá para baixar.</p>
      )}
      {!info.disponivel && !info.incompleta && info.offline && (
        <p className="mt-1 text-[var(--e-mudo)]">
          Não consegui conferir se há versão nova agora (sem internet ou serviço indisponível). O editor segue funcionando.
        </p>
      )}
      {!info.disponivel && !info.incompleta && !info.offline && (
        <p className="mt-1 text-[var(--e-verde)]">Você está na versão mais nova.</p>
      )}
    </div>
  );
}

function LimpezaCache() {
  const dialogo = useRef(null);
  const [plano, setPlano] = useState(null);
  const [marcados, setMarcados] = useState(() => new Set());
  const [estado, setEstado] = useState("parado"); // parado | lendo | apagando
  const [erroAbrir, setErroAbrir] = useState(null);   // falha ao ler o plano (fora do diálogo)
  const [erro, setErro] = useState(null);             // falha ao apagar (dentro do diálogo)
  const [indisponivel, setIndisponivel] = useState(false);
  const [resultado, setResultado] = useState(null);

  const abrir = async () => {
    setErroAbrir(null); setErro(null); setResultado(null); setEstado("lendo");
    try {
      const p = await api.planoLimpeza();
      setPlano(p); setMarcados(new Set());
      dialogo.current?.showModal();
    } catch (e) {
      if (e.status === 404) setIndisponivel(true); else setErroAbrir(e.message);
    } finally { setEstado("parado"); }
  };

  const confirmar = async () => {
    setErro(null); setResultado(null); setEstado("apagando");
    let feito;
    try {
      feito = await api.executarLimpeza([...marcados]);
    } catch (e) {
      setErro(`Não apaguei: ${e.message}`);
      setEstado("parado");
      return;
    }
    setResultado(feito);
    setMarcados(new Set());
    try {
      setPlano(await api.planoLimpeza());
    } catch (e) {
      setErro(`Apaguei, mas não consegui reler o cache: ${e.message}. Feche e abra a limpeza de novo.`);
    }
    setEstado("parado");
  };

  const { itens, bytes } = candidatosDaLimpeza(plano);
  const alternar = (c) => setMarcados((s) => {
    const n = new Set(s);
    if (n.has(c)) n.delete(c); else n.add(c);
    return n;
  });

  return (
    <div className="text-[12px]" data-limpeza>
      <p className="font-semibold">Limpeza do cache</p>
      <p className="mt-1 text-[var(--e-mudo)]">Instaladores antigos e temporários que o VOX consegue refazer. Nada é apagado sem você marcar.</p>
      {indisponivel ? (
        <p className="mt-2 text-[var(--e-mudo)]">Esta versão do VOX ainda não tem a limpeza do cache.</p>
      ) : (
        <button onClick={abrir} disabled={estado !== "parado"}
          className="mt-2 rounded-full border border-[var(--e-linha-forte)] px-3.5 py-1.5 font-semibold transition hover:bg-[var(--e-papel-2)] disabled:opacity-50">
          {estado === "lendo" ? "Lendo o cache…" : "Ver o que posso limpar"}
        </button>
      )}
      {erroAbrir && <p role="alert" className="mt-2 text-[var(--e-perigo)]">Não consegui ler o cache: {erroAbrir}</p>}

      <dialog ref={dialogo} aria-labelledby="e-limp-t" aria-describedby="e-limp-d"
        className="w-[min(560px,92vw)] rounded-r3 border border-[var(--e-linha)] bg-[var(--e-papel)] p-5 text-[var(--e-tinta)] e-sombra">
        <h3 id="e-limp-t" className="e-titulo text-[18px] font-semibold">Limpeza do cache</h3>
        <p id="e-limp-d" className="mt-1 text-[12px] text-[var(--e-mudo)]">
          {itens.length ? `${itens.length} item(ns), ${formatarBytes(bytes)} no total. Marque o que pode sair.` : "Não há nada para limpar agora."}
        </p>

        {itens.length > 0 && (
          <ul className="mt-3 max-h-[260px] space-y-1.5 overflow-y-auto">
            {itens.map((i) => (
              <li key={i.caminho}>
                <label className="flex cursor-pointer items-start gap-2 rounded-r1 p-1.5 hover:bg-[var(--e-papel-2)]">
                  <input type="checkbox" checked={marcados.has(i.caminho)} onChange={() => alternar(i.caminho)} className="mt-0.5" />
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{i.nome}</span>
                    <span className="block text-[11px] text-[var(--e-mudo)]">{formatarBytes(i.tamanho)} · {i.motivo}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}

        {itens.length > 0 && (
          <p className="mt-3 rounded-r1 bg-[var(--e-aviso-tinta)] p-2 text-[12px] text-[var(--e-aviso)]">
            Atenção: ao confirmar, o VOX passa a aplicar esse mesmo critério sozinho, sem perguntar de novo: instaladores
            antigos depois de cada download de atualização e temporários antigos ao abrir.
            {plano?.aprovado ? " A limpeza automática já está ligada." : ""}
          </p>
        )}

        {resultado && (
          <p role="status" className="mt-3 text-[12px] text-[var(--e-verde)]">
            Apaguei {resultado.removidos?.length || 0} item(ns) e liberei {formatarBytes(resultado.liberados_bytes)}.
            {resultado.pulados?.length > 0 && (
              <span className="block text-[var(--e-aviso)]">
                Pulei {resultado.pulados.length}: {resultado.pulados.map((p) => `${p.caminho.split(/[\\/]/).pop()} (${p.motivo})`).join("; ")}
              </span>
            )}
          </p>
        )}
        {erro && <p role="alert" className="mt-3 text-[12px] text-[var(--e-perigo)]">{erro}</p>}

        <div className="mt-4 flex justify-end gap-2">
          <button onClick={() => dialogo.current?.close()} disabled={estado === "apagando"} autoFocus
            className="rounded-full border border-[var(--e-linha-forte)] px-4 py-1.5 text-[12px] font-semibold hover:bg-[var(--e-papel-2)] disabled:opacity-50">Fechar</button>
          <button onClick={confirmar} disabled={marcados.size === 0 || estado !== "parado"}
            className="rounded-full bg-[var(--e-verde-fundo)] px-4 py-1.5 text-[12px] font-semibold text-white disabled:opacity-40">
            {estado === "apagando" ? "Apagando…" : marcados.size ? `Apagar ${marcados.size} marcado(s)` : "Apagar marcados"}
          </button>
        </div>
      </dialog>
    </div>
  );
}
