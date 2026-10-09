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

export default function PainelMarca({ marca, aoMudar, aoEnviarLogo, enviando }) {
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
        <Linha rotulo="Segunda linha" dica="Texto pequeno abaixo do @, opcional">
          <input value={marca.sublinha || ""} placeholder="opcional"
            onChange={(e) => aoMudar({ sublinha: e.target.value })}
            className="w-[150px] rounded border border-zinc-700 bg-zinc-900 px-2 py-1
              text-[11px] text-zinc-100 outline-none focus:border-emerald-500" />
        </Linha>
      </Secao>

      <Secao titulo="Posição">
        <Linha rotulo="Canto">
          <Selecao valor={marca.pos} aoMudar={m("pos")} opcoes={[
            { v: "sup-esq", r: "Superior esquerda" }, { v: "sup-dir", r: "Superior direita" },
            { v: "inf-esq", r: "Inferior esquerda" }, { v: "inf-dir", r: "Inferior direita" },
          ]} />
        </Linha>
        <p className="text-[10px] leading-relaxed text-zinc-600">
          Arraste a marca no preview para trocar de canto. Não existe posição
          inferior central: é onde o Reels põe legenda do post, @usuário e áudio.
        </p>
      </Secao>

      <div className="px-3">
        <p className="rounded-md border border-zinc-800 bg-zinc-900/60 p-2.5
          text-[10px] leading-relaxed text-zinc-500">
          O ícone da câmera do Instagram é marca registrada da Meta e tem regras
          próprias de uso — por isso não vem embutido. Use o estilo
          <span className="text-zinc-300"> Logo</span> com a sua própria imagem.
        </p>
      </div>
    </div>
  );
}
