import { useState } from "react";
import * as Ic from "../icones.jsx";
import { EASES, ROTULOS, ROTULOS_EASE, TIPOS, normalizar } from "../animacao.js";
import { SeletorCor, Slider } from "../ui.jsx";
import ResumoProjeto from "./ResumoProjeto.jsx";

/**
 * Painel de propriedades (coluna da direita): tudo o que uma camada
 * selecionada tem, com botao visivel: tamanho, posicao (grade de 9), rotacao,
 * opacidade, cor/fonte/estilo (quando a camada tem), tempo (inicio/fim),
 * entrada e saida, profundidade, travar, duplicar, apagar.
 *
 * `camada` e a visao normalizada que o App monta: { tipo, rotulo, x, y, w,
 * rot, opacidade, t0, t1, entrada, saida, flutuar, travado, podeRedimensionar,
 * podeGirar, temOpacidade, temAnimacao, temProfundidade, temTempo, cores }.
 * `aoMudar(patch)` recebe campos normalizados e o App traduz.
 */

// posicoes da grade: centro em fracao da tela (y=0 e o topo)
const GRADE = [
  ["sup-esq", 0.2, 0.16], ["sup", 0.5, 0.16], ["sup-dir", 0.8, 0.16],
  ["esq", 0.2, 0.5], ["centro", 0.5, 0.5], ["dir", 0.8, 0.5],
  ["inf-esq", 0.2, 0.72], ["inf", 0.5, 0.72], ["inf-dir", 0.8, 0.72],
];
const NOMES_GRADE = { "sup-esq": "canto superior esquerdo", sup: "em cima", "sup-dir": "canto superior direito",
  esq: "à esquerda", centro: "centro", dir: "à direita", "inf-esq": "canto inferior esquerdo", inf: "embaixo", "inf-dir": "canto inferior direito" };
const FONTES = ["Inter", "Montserrat ExtraBold", "Poppins ExtraBold", "Anton", "Bebas Neue", "Oswald", "Instrument Serif"];
const ESTILOS_MARCA = [["pilula", "Pílula"], ["caixa", "Caixa"], ["barra", "Barra"], ["selo", "Selo"], ["texto", "Só texto"], ["logo", "Logo"]];

export default function PainelPropriedades({ camada, aoMudar, aoFechar, aoApagar, aoDuplicar, formato, aoFormato, formatos,
  aoAbrirBiblioteca, resumo, aoTranscrever, transcrevendo, bloqueado }) {
  if (!camada) {
    return (
      <div className="flex h-full flex-col" data-painel="propriedades-vazio">
        <Cabecalho titulo="Propriedades" sub="nada selecionado" />
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
          {/* sem camada selecionada o painel vira o resumo do projeto: o que ja
              existe e o que falta, em vez de uma caixa vazia */}
          <ResumoProjeto resumo={resumo} aoTranscrever={aoTranscrever} transcrevendo={transcrevendo} bloqueado={bloqueado} />
          <p className="text-[11px] leading-relaxed text-zinc-500">
            Clique num card, título, ícone, no @ ou na legenda, no vídeo ou na timeline para mudar tamanho, posição, cor, tempo e animação aqui.
          </p>
          {aoFormato && (
            <Secao titulo="Formato de saída">
              <div className="grid grid-cols-3 gap-1.5">
                {(formatos?.length ? formatos : [{ id: "9:16", nome: "Vertical" }, { id: "16:9", nome: "YouTube" }, { id: "1:1", nome: "Quadrado" }]).map((f) => (
                  <button key={f.id} onClick={() => aoFormato(f.id)} aria-pressed={formato === f.id}
                    className={`rounded-r1 border px-2 py-2 text-[11px] transition ${formato === f.id ? "border-emerald-400 bg-emerald-500/15 text-emerald-200" : "border-zinc-800 text-zinc-400 hover:border-zinc-600"}`}>
                    <span className="block font-semibold">{f.nome}</span><span className="text-zinc-500">{f.id}</span>
                  </button>
                ))}
              </div>
            </Secao>
          )}
          <Secao titulo="Atalhos">
            <ul className="space-y-1 text-[11px] text-zinc-400">
              <li><kbd className="rounded border border-zinc-700 px-1">Espaço</kbd> tocar / pausar</li>
              <li><kbd className="rounded border border-zinc-700 px-1">S</kbd> dividir no cursor · <kbd className="rounded border border-zinc-700 px-1">Delete</kbd> apagar</li>
              <li><kbd className="rounded border border-zinc-700 px-1">I</kbd> início aqui · <kbd className="rounded border border-zinc-700 px-1">O</kbd> fim aqui · <kbd className="rounded border border-zinc-700 px-1">R</kbd> ripple</li>
              <li><kbd className="rounded border border-zinc-700 px-1">+</kbd> <kbd className="rounded border border-zinc-700 px-1">−</kbd> zoom da timeline (Ctrl + roda também)</li>
              <li><kbd className="rounded border border-zinc-700 px-1">Esc</kbd> fecha o que estiver aberto</li>
            </ul>
          </Secao>
        </div>
      </div>
    );
  }

  const an = normalizar(camada, camada.tipoAnim || "icone");
  const travado = !!camada.travado;
  const pos = GRADE.find(([, x, y]) => Math.abs((camada.x ?? 0.5) - x) < 0.08 && Math.abs((camada.y ?? 0.5) - y) < 0.08)?.[0];
  const num = (v, casas = 2) => (v == null || !Number.isFinite(Number(v)) ? "" : Number(v).toFixed(casas));

  return (
    <div className="flex h-full flex-col" data-painel="propriedades">
      <Cabecalho titulo={camada.rotulo} sub={camada.temTempo && camada.t1 != null ? `${num(camada.t0, 1)}–${num(camada.t1, 1)} s` : camada.tipo}
        aoFechar={aoFechar} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <Secao titulo="Tamanho e posição">
          {camada.podeRedimensionar && (
            <Linha rotulo="Largura">
              <Slider valor={Math.round((camada.w ?? 0.5) * 100)} aoMudar={(v) => aoMudar({ w: v / 100 })} min={2} max={100} passo={1} sufixo="%" />
            </Linha>
          )}
          {camada.tipo === "marca" && (
            <Linha rotulo="Tamanho">
              <Slider valor={camada.tamanho ?? 34} aoMudar={(v) => aoMudar({ tamanho: v })} min={14} max={120} passo={1} sufixo="px" />
            </Linha>
          )}
          <Linha rotulo="Posição">
            <div className="flex items-center gap-2">
              <div className="grid grid-cols-3 gap-1" role="group" aria-label="posição na tela">
                {GRADE.map(([k, x, y]) => (
                  <button key={k} title={NOMES_GRADE[k]} disabled={travado} onClick={() => aoMudar({ x, y })}
                    aria-pressed={pos === k}
                    className={`h-6 w-6 rounded border transition disabled:opacity-40 ${pos === k ? "border-emerald-400 bg-emerald-500" : "border-zinc-700 bg-zinc-900 hover:border-zinc-500"}`} />
                ))}
              </div>
              <div className="space-y-1">
                <Campo rotulo="X" valor={num(camada.x)} aoSetar={(v) => aoMudar({ x: v })} travado={travado} />
                <Campo rotulo="Y" valor={num(camada.y)} aoSetar={(v) => aoMudar({ y: v })} travado={travado} />
              </div>
            </div>
          </Linha>
          {camada.podeGirar && (
            <Linha rotulo="Rotação">
              <div className="flex w-full items-center gap-2">
                <input type="range" min={-180} max={180} step={1} value={Math.round(camada.rot ?? 0)} disabled={travado}
                  onChange={(e) => aoMudar({ rot: parseFloat(e.target.value) })} aria-label="rotação (deslizante)"
                  className="vox-slider h-1 flex-1 cursor-pointer appearance-none rounded bg-zinc-700" />
                <Campo rotulo="" aria="rotação" valor={num(camada.rot ?? 0, 0)} aoSetar={(v) => aoMudar({ rot: v })} travado={travado} sufixo="°" />
              </div>
            </Linha>
          )}
          {camada.temOpacidade && (
            <Linha rotulo="Opacidade">
              <Slider valor={Math.round((camada.opacidade ?? 1) * 100)} aoMudar={(v) => aoMudar({ opacidade: v / 100 })} min={0} max={100} passo={5} sufixo="%" />
            </Linha>
          )}
          {camada.temProfundidade && (
            <Linha rotulo="Profundidade" dica="Atrás: a pessoa passa na frente (só para um título de uma palavra gigante). A exportação recorta a pessoa.">
              <Segmentado valor={camada.profundidade || "frente"} opcoes={[["frente", "Frente"], ["atras", "Atrás"]]} aoMudar={(v) => aoMudar({ profundidade: v })} />
            </Linha>
          )}
        </Secao>

        {camada.cores && (
          <Secao titulo="Estilo">
            {camada.cores.includes("cor") && (
              <Linha rotulo="Cor"><SeletorCor valor={camada.cor} aoMudar={(c) => aoMudar({ cor: c })} /></Linha>
            )}
            {camada.cores.includes("cor_fundo") && (
              <Linha rotulo="Fundo"><SeletorCor valor={camada.cor_fundo} aoMudar={(c) => aoMudar({ cor_fundo: c })} /></Linha>
            )}
            {camada.cores.includes("cor_destaque") && (
              <Linha rotulo="Destaque"><SeletorCor valor={camada.cor_destaque} aoMudar={(c) => aoMudar({ cor_destaque: c })} /></Linha>
            )}
            {camada.cores.includes("fonte") && (
              <Linha rotulo="Fonte">
                <select value={camada.fonte || FONTES[0]} onChange={(e) => aoMudar({ fonte: e.target.value })}
                  className="max-w-[170px] rounded-r1 border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-100">
                  {FONTES.map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
              </Linha>
            )}
            {camada.cores.includes("estilo_marca") && (
              <Linha rotulo="Estilo">
                <select value={camada.estilo || "pilula"} onChange={(e) => aoMudar({ estilo: e.target.value })}
                  className="max-w-[170px] rounded-r1 border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-100">
                  {ESTILOS_MARCA.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
                </select>
              </Linha>
            )}
            {camada.cores.includes("texto") && (
              <Linha rotulo="Texto">
                <input value={camada.texto || ""} onChange={(e) => aoMudar({ texto: e.target.value })}
                  className="w-full rounded-r1 border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-100" />
              </Linha>
            )}
            {camada.tipo === "legenda" && aoAbrirBiblioteca && (
              <button onClick={() => aoAbrirBiblioteca("legendas")} className="w-full rounded-r1 border border-zinc-700 px-2 py-1.5 text-[11px] text-zinc-200 hover:border-emerald-500">
                Mais ajustes da legenda (biblioteca Legendas)
              </button>
            )}
            {camada.tipo === "motion" && (
              <p className="text-[11px] text-zinc-500">Texto e cores do motion mudam pelo chat ("muda a cor do título para dourado"): o Remotion renderiza de novo.</p>
            )}
          </Secao>
        )}

        {camada.temTempo && (
          <Secao titulo="Tempo">
            <div className="flex items-center gap-2">
              <Campo rotulo="Início" valor={num(camada.t0, 2)} aoSetar={(v) => aoMudar({ t0: Math.max(0, Math.min(v, (camada.t1 ?? v) - 0.1)) })} travado={travado} sufixo="s" largo />
              <Campo rotulo="Fim" valor={num(camada.t1, 2)} aoSetar={(v) => aoMudar({ t1: Math.max((camada.t0 ?? 0) + 0.1, v) })} travado={travado} sufixo="s" largo />
            </div>
          </Secao>
        )}

        {camada.temAnimacao && (
          <Secao titulo="Entrada e saída">
            {[["entrada", "Entrada"], ["saida", "Saída"]].map(([k, r]) => (
              <div key={k} className="flex items-center gap-1 text-[11px] text-zinc-400">
                <span className="w-12">{r}</span>
                <select value={an[k].tipo} disabled={travado} onChange={(e) => aoMudar({ [k]: { ...an[k], tipo: e.target.value } })}
                  className="min-w-0 flex-1 rounded-r1 border border-zinc-700 bg-zinc-900 px-1 py-1 text-[11px] text-zinc-100 disabled:opacity-50">
                  {TIPOS.map((o) => <option key={o} value={o}>{ROTULOS[o] || o}</option>)}
                </select>
                <input type="number" step={0.05} min={0} max={3} value={an[k].dur} disabled={travado} title="duração (s)"
                  onChange={(e) => aoMudar({ [k]: { ...an[k], dur: Math.max(0, Math.min(3, parseFloat(e.target.value) || 0)) } })}
                  className="w-[56px] rounded-r1 border border-zinc-700 bg-zinc-900 px-1 py-1 text-right text-[11px] text-zinc-100" />
                <select value={an[k].ease} disabled={travado} onChange={(e) => aoMudar({ [k]: { ...an[k], ease: e.target.value } })}
                  className="w-[84px] rounded-r1 border border-zinc-700 bg-zinc-900 px-1 py-1 text-[11px] text-zinc-100 disabled:opacity-50">
                  {EASES.map((o) => <option key={o} value={o}>{ROTULOS_EASE[o] || o}</option>)}
                </select>
              </div>
            ))}
            <label className="flex items-center gap-2 text-[11px] text-zinc-400">
              <input type="checkbox" checked={!!an.flutuar} disabled={travado} onChange={(e) => aoMudar({ flutuar: e.target.checked })} />
              flutuação leve enquanto está na tela
            </label>
          </Secao>
        )}

        <Secao titulo="Ações">
          <div className="flex flex-wrap gap-1.5">
            <Acao icone={travado ? Ic.Cadeado : Ic.CadeadoAberto} ativo={travado}
              dica={travado ? "Destravar: a IA e o layout voltam a poder mover" : "Travar: ninguém move (nem a IA)"}
              onClick={() => aoMudar({ travado: !travado })}>{travado ? "Travado" : "Travar"}</Acao>
            {aoDuplicar && <Acao icone={Ic.Duplicar} dica="Duplicar esta camada" onClick={aoDuplicar}>Duplicar</Acao>}
            {aoApagar && <Acao icone={Ic.Lixeira} perigo dica="Apagar (Delete)" onClick={aoApagar}>Apagar</Acao>}
          </div>
        </Secao>
      </div>
    </div>
  );
}

function Cabecalho({ titulo, sub, aoFechar }) {
  return (
    <div className="flex h-11 shrink-0 items-center gap-2 border-b border-zinc-800 px-3">
      <div className="min-w-0 flex-1">
        <p className="truncate text-[13px] font-semibold text-zinc-100">{titulo}</p>
        {sub && <p className="truncate text-[11px] text-zinc-500">{sub}</p>}
      </div>
      {aoFechar && (
        <button onClick={aoFechar} title="Desmarcar (Esc)" aria-label="Desmarcar a seleção"
          className="grid h-7 w-7 place-items-center rounded-r1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-100">
          <Ic.Fechar t={14} />
        </button>
      )}
    </div>
  );
}

function Secao({ titulo, children }) {
  return (
    <div className="border-b border-zinc-800 px-3 py-3">
      <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-[.1em] text-zinc-500">{titulo}</h4>
      <div className="space-y-2">{children}</div>
    </div>
  );
}

function Linha({ rotulo, children, dica }) {
  return (
    <div title={dica} className="flex items-center justify-between gap-3">
      <span className="w-[76px] shrink-0 text-[11px] text-zinc-400">{rotulo}</span>
      <div className="flex min-w-0 flex-1 items-center justify-end">{children}</div>
    </div>
  );
}

function Campo({ rotulo, valor, aoSetar, travado, sufixo = "", largo = false, aria }) {
  const [texto, setTexto] = useState(null);
  return (
    <label className="flex items-center gap-1 text-[11px] text-zinc-500">
      {rotulo}
      <input type="number" step={0.01} value={texto ?? valor} disabled={travado} aria-label={aria || rotulo}
        onChange={(e) => setTexto(e.target.value)}
        onBlur={() => { const v = parseFloat(texto); if (Number.isFinite(v)) aoSetar(v); setTexto(null); }}
        onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
        className={`${largo ? "w-[76px]" : "w-[64px]"} rounded-r1 border border-zinc-700 bg-zinc-900 px-1 py-0.5 text-right text-[11px] text-zinc-100 disabled:opacity-50`} />
      {sufixo}
    </label>
  );
}

function Segmentado({ valor, opcoes, aoMudar }) {
  return (
    <div className="inline-flex overflow-hidden rounded-r1 border border-zinc-700">
      {opcoes.map(([v, r]) => (
        <button key={v} onClick={() => aoMudar(v)} aria-pressed={valor === v}
          className={`px-2.5 py-1 text-[11px] ${valor === v ? "bg-zinc-800 text-emerald-300" : "text-zinc-400 hover:text-zinc-100"}`}>{r}</button>
      ))}
    </div>
  );
}

function Acao({ icone: Ico, children, dica, perigo, ativo, ...r }) {
  return (
    <button title={dica} {...r}
      className={`inline-flex items-center gap-1.5 rounded-r1 border px-2.5 py-1.5 text-[11px] transition
        ${perigo ? "border-red-900 text-red-300 hover:bg-red-950" : ativo ? "border-amber-600 bg-amber-500/15 text-amber-200" : "border-zinc-700 text-zinc-200 hover:border-zinc-500"}`}>
      <Ico t={13} />{children}
    </button>
  );
}
