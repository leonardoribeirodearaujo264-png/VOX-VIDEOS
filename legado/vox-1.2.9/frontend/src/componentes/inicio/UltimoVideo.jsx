import { useEffect, useState } from "react";
import { api } from "../../api.js";
import * as Ic from "../../icones.jsx";
import { formatarDuracao, nomeDaVersao, quando, selosDoProjeto } from "../../estudio.js";

/** Uma prévia tocável. As prévias moram no cache, que a limpeza pode esvaziar:
 *  se o arquivo sumiu, a tela diz isso em vez de mostrar um player quebrado. */
function PreviaVideo({ pid, item }) {
  const [falhou, setFalhou] = useState(false);
  const nome = nomeDaVersao(item.id);
  return (
    <>
      {falhou ? (
        <p role="alert" className="grid aspect-[9/16] w-full place-items-center rounded-r1 bg-[var(--e-papel-2)] p-2 text-center text-[11px] text-[var(--e-perigo)]">
          O arquivo desta prévia não está mais no cache. Abra o projeto e gere de novo.
        </p>
      ) : (
        <video src={api.arquivo(pid, "thumbnails", item.arquivo)} controls muted playsInline preload="metadata"
          aria-label={`Prévia ${nome}`} onError={() => setFalhou(true)}
          className="aspect-[9/16] w-full rounded-r1 bg-black object-cover" />
      )}
      <p className="mt-1 truncate text-center text-[11px] text-[var(--e-tinta-2)]">{nome}</p>
    </>
  );
}

/** O projeto que a pessoa mexeu por ultimo, em destaque, com as prévias das
 *  versões que já existem (assistíveis ali mesmo). Só mostra prévia que o
 *  backend afirma ter gerado (`previas.itens`); nada é inventado. */
export default function UltimoVideo({ projeto, urlCapa, aoAbrir }) {
  const [previas, setPrevias] = useState([]);
  const [erro, setErro] = useState(null);

  useEffect(() => {
    let vivo = true;
    api.projeto(projeto.id)
      .then((p) => { if (vivo) setPrevias(p?.previas?.itens || []); })
      .catch((e) => { if (vivo) setErro(e.message || "falha ao ler o projeto"); });
    return () => { vivo = false; };
  }, [projeto.id]);

  const capa = urlCapa?.(projeto);
  const selos = selosDoProjeto(projeto);

  return (
    <section aria-labelledby="e-ult" data-ultimo-video
      className="grid gap-5 rounded-r3 border border-[var(--e-linha)] bg-[var(--e-papel)] p-5 e-sombra md:grid-cols-[minmax(0,260px)_1fr]">
      <button onClick={() => aoAbrir(projeto.id)} title={`abrir ${projeto.nome}`}
        className="group relative block aspect-[9/16] max-h-[420px] w-full overflow-hidden rounded-r2 bg-[var(--e-papel-2)]">
        {capa && (
          <img src={capa} alt="" className="h-full w-full object-cover"
            onError={(e) => { e.currentTarget.style.display = "none"; }} />
        )}
        <span className="absolute bottom-2 right-2 rounded bg-black/65 px-1.5 py-0.5 font-mono text-[11px] text-white">
          {formatarDuracao(projeto.video?.duracao)}
        </span>
      </button>

      <div className="flex min-w-0 flex-col">
        <p className="text-[11px] font-semibold uppercase tracking-[.14em] text-[var(--e-mudo)]">Continue de onde parou</p>
        <h2 id="e-ult" className="e-titulo mt-1 truncate text-[26px] font-semibold leading-tight">{projeto.nome}</h2>
        <p className="mt-1 text-[12px] text-[var(--e-mudo)]">
          editado {quando(projeto.atualizado_em || projeto.criado_em)}
          {projeto.video?.largura ? ` · ${projeto.video.largura}×${projeto.video.altura}` : ""}
        </p>

        {selos.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Etapas já feitas">
            {selos.map((s) => (
              <li key={s} className="rounded-full bg-[var(--e-verde-tinta)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--e-verde)]">{s}</li>
            ))}
          </ul>
        )}

        <div className="mt-4">
          <button onClick={() => aoAbrir(projeto.id)}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--e-verde-fundo)] px-5 py-2.5 text-[13px] font-semibold text-white transition hover:opacity-90">
            <Ic.Lapis t={14} /> Continuar editando
          </button>
        </div>

        <div className="mt-5">
          <h3 className="text-[11px] font-semibold uppercase tracking-[.14em] text-[var(--e-mudo)]">Prévias das versões</h3>
          {erro && (
            <p role="alert" className="mt-2 text-[12px] text-[var(--e-perigo)]">Não consegui ler as prévias: {erro}</p>
          )}
          {!erro && previas.length === 0 && (
            <p className="mt-2 text-[12px] text-[var(--e-mudo)]">
              Ainda não há prévias. Abra o projeto e use “Ver as três em vídeo” para gerar.
            </p>
          )}
          {previas.length > 0 && (
            <ul className="mt-2 grid grid-cols-3 gap-2">
              {previas.map((i) => (
                <li key={i.id}><PreviaVideo pid={projeto.id} item={i} /></li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
