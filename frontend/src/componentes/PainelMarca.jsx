import { useRef } from "react";
import * as Ic from "../icones.jsx";
import {
  Botao, Interruptor, Linha, Secao, Selecao, SeletorCor, Slider,
} from "../ui.jsx";

const ESTILOS = [
  { v: "texto", r: "Texto", d: "Só o texto com sombra. Não tampa a imagem." },
  { v: "pilula", r: "Pílula", d: "Chip escuro arredondado atrás do texto." },
  { v: "contorno", r: "Contorno", d: "Contorno grosso. Lê em qualquer fundo." },
  { v: "barra", r: "Barra", d: "Faixa horizontal com traço colorido." },
  { v: "assinatura", r: "Assinatura", d: "Letra manuscrita, sem fundo." },
  { v: "neon", r: "Neon", d: "Brilho na cor escolhida." },
  { v: "caixa", r: "Caixa", d: "Retângulo sólido, cantos retos." },
  { v: "minimal", r: "Minimal", d: "Pequeno e discreto." },
  { v: "selo", r: "Selo", d: "Pílula com ponto colorido." },
  { v: "logo", r: "Logo", d: "Sua imagem PNG, com o @ ao lado." },
];

const FONTES = [
  "Montserrat ExtraBold", "Anton", "Bebas Neue", "Inter", "Inter Tight",
  "Poppins Black", "Instrument Serif", "JetBrains Mono",
  "Segoe UI Black", "Segoe Script", "Segoe Print", "Ink Free",
];

export default function PainelMarca({ marca, aoMudar, tempoAtual, aoEnviarLogo, enviando }) {
  const entrada = useRef(null);
  const m = (k) => (v) => aoMudar({ [k]: v });
  const estilo = marca.estilo || "pilula";
  const temFundo = ["pilula", "caixa", "barra", "selo"].includes(estilo);

  return (
    <div className="pb-4">
      <Secao titulo="Marca d'água">
        <Linha rotulo="Mostrar">
          <Interruptor ligado={!!marca.ativa} aoMudar={m("ativa")} />
        </Linha>
        <Linha rotulo="@ do perfil">
          <input value={marca.arroba || ""} placeholder="@seuperfil"
            onChange={(e) => aoMudar({ arroba: e.target.value })}
            className="w-[150px] rounded border border-zinc-700 bg-zinc-900 px-2 py-1
              text-[11px] text-zinc-100 outline-none focus:border-emerald-500" />
        </Linha>
      </Secao>

      <Secao titulo="Estilo">
        <div className="grid grid-cols-2 gap-1.5">
          {ESTILOS.map((o) => (
            <button key={o.v} title={o.d} onClick={() => aoMudar({ estilo: o.v })}
              className={`rounded-md border px-2 py-1.5 text-[10px] transition
                ${estilo === o.v
                  ? "border-emerald-400 bg-emerald-500/15 text-emerald-300"
                  : "border-zinc-800 text-zinc-400 hover:border-zinc-600"}`}>
              {o.r}
            </button>
          ))}
        </div>
        <p className="text-[10px] leading-relaxed text-zinc-600">
          {ESTILOS.find((o) => o.v === estilo)?.d}
        </p>
      </Secao>

      {estilo === "logo" && (
        <Secao titulo="Sua imagem">
          <Botao variante="normal" icone={Ic.Upload} disabled={enviando}
            onClick={() => entrada.current?.click()}
            className="w-full justify-center">
            {enviando ? "enviando…" : marca.logo || "Escolher PNG"}
          </Botao>
          <input ref={entrada} type="file" accept="image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) aoEnviarLogo(f);
              e.target.value = "";
            }} />
          <p className="text-[10px] leading-relaxed text-zinc-600">
            PNG com fundo transparente fica melhor. O @ ao lado é opcional —
            deixe em branco para só a imagem.
          </p>
        </Secao>
      )}

      <Secao titulo="Aparência">
        {estilo !== "logo" && (
          <Linha rotulo="Fonte">
            <Selecao valor={marca.fonte || "Montserrat ExtraBold"}
              aoMudar={m("fonte")} opcoes={FONTES.map((f) => ({ v: f, r: f }))} />
          </Linha>
        )}
        <Linha rotulo="Cor do texto">
          <SeletorCor valor={marca.cor || "FFFFFF"} aoMudar={m("cor")} />
        </Linha>
        {temFundo && (
          <Linha rotulo="Cor do fundo">
            <SeletorCor valor={marca.cor_fundo || "000000"} aoMudar={m("cor_fundo")} />
          </Linha>
        )}
        <Linha rotulo="Tamanho">
          <Slider valor={marca.tamanho} aoMudar={m("tamanho")} min={18} max={80} />
        </Linha>
        <Linha rotulo="Opacidade">
          <Slider valor={marca.opacidade} aoMudar={m("opacidade")}
            min={0.2} max={1} passo={0.02} />
        </Linha>
        {estilo !== "logo" && (
          <Linha rotulo="Ícone" dica="Glifo simplificado de câmera antes do @ (desenho nosso)">
            <label className="flex items-center gap-1.5 text-[11px] text-zinc-300">
              <input type="checkbox" checked={!!marca.instagram}
                onChange={(e) => aoMudar({ instagram: e.target.checked })} />
              Instagram
            </label>
          </Linha>
        )}
        <Linha rotulo="Segunda linha" dica="Texto pequeno abaixo do @, opcional">
          <input value={marca.sublinha || ""} placeholder="opcional"
            onChange={(e) => aoMudar({ sublinha: e.target.value })}
            className="w-[150px] rounded border border-zinc-700 bg-zinc-900 px-2 py-1
              text-[11px] text-zinc-100 outline-none focus:border-emerald-500" />
        </Linha>
      </Secao>

      <Secao titulo="Posição">
        <p className="text-[10px] leading-relaxed text-zinc-500">
          Arraste o @ para qualquer ponto do preview; as alças giram e
          redimensionam, as setas movem 1 px (Shift: 10 px). Posição, rotação e
          opacidade em números ficam no painel que abre ao selecionar.
        </p>
        <Linha rotulo="Canto rápido">
          <Selecao valor={marca.pos} aoMudar={(v) => aoMudar({ pos: v, x: null, y: null })} opcoes={[
            { v: "sup-esq", r: "Superior esquerda" }, { v: "sup-dir", r: "Superior direita" },
            { v: "inf-esq", r: "Inferior esquerda" }, { v: "inf-dir", r: "Inferior direita" },
          ]} />
        </Linha>
        {marca.x != null && (
          <p className="text-[10px] text-zinc-500">
            posição livre: x {Number(marca.x).toFixed(3)} · y {Number(marca.y).toFixed(3)}
            {marca.rot ? ` · ${Number(marca.rot).toFixed(0)}°` : ""}
          </p>
        )}
      </Secao>

      <Secao titulo="Quando aparece">
        <Linha rotulo="Mostrar">
          <Selecao valor={(marca.trechos || []).length ? "trechos" : "sempre"}
            aoMudar={(v) => aoMudar({ trechos: v === "sempre" ? [] : [[Math.max(0, +(tempoAtual || 0).toFixed(1)), +((tempoAtual || 0) + 5).toFixed(1)]] })}
            opcoes={[{ v: "sempre", r: "O tempo todo" }, { v: "trechos", r: "Só em certos trechos" }]} />
        </Linha>
        {(marca.trechos || []).map(([a, b], i) => (
          <div key={i} className="flex items-center gap-1 px-3 text-[10px] text-zinc-400">
            de
            <input type="number" step={0.1} min={0} value={a}
              onChange={(e) => aoMudar({ trechos: marca.trechos.map((t, j) => (j === i ? [+e.target.value, t[1]] : t)) })}
              className="w-[60px] rounded border border-zinc-700 bg-zinc-900 px-1 py-0.5 text-right text-[11px] text-zinc-100" />
            a
            <input type="number" step={0.1} min={0} value={b}
              onChange={(e) => aoMudar({ trechos: marca.trechos.map((t, j) => (j === i ? [t[0], +e.target.value] : t)) })}
              className="w-[60px] rounded border border-zinc-700 bg-zinc-900 px-1 py-0.5 text-right text-[11px] text-zinc-100" />
            s
            <button onClick={() => aoMudar({ trechos: marca.trechos.filter((_, j) => j !== i) })}
              className="ml-1 text-zinc-500 hover:text-red-300" title="remover trecho">×</button>
          </div>
        ))}
        {(marca.trechos || []).length > 0 && (
          <button onClick={() => aoMudar({ trechos: [...marca.trechos, [+(tempoAtual || 0).toFixed(1), +((tempoAtual || 0) + 5).toFixed(1)]] })}
            className="mx-3 mt-1 rounded border border-zinc-700 px-2 py-0.5 text-[10px] text-zinc-300 hover:border-emerald-700">
            + trecho no tempo atual
          </button>
        )}
      </Secao>

      <div className="px-3">
        <p className="rounded-md border border-zinc-800 bg-zinc-900/60 p-2.5
          text-[10px] leading-relaxed text-zinc-500">
          O ícone "Instagram" é um desenho simplificado de câmera feito pelo
          VOX, não a logo oficial (que é marca registrada da Meta, com regras
          próprias). Para a logo oficial ou a sua, use o estilo
          <span className="text-zinc-300"> Logo</span> com a sua própria imagem.
        </p>
      </div>
    </div>
  );
}
