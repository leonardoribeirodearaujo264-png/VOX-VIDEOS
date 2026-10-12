import * as Ic from "../icones.jsx";
import {
  Botao, Interruptor, Linha, Numero, Secao, Selecao, SeletorCor, Slider, Vazio,
} from "../ui.jsx";

const FONTES = [
  "Anton", "Luckiest Guy", "Bangers", "Bebas Neue", "Oswald",
  "Poppins Black", "Poppins ExtraBold", "Poppins",
  "Inter", "Inter Tight", "Instrument Serif", "JetBrains Mono",
  "Montserrat ExtraBold", "Impact", "Segoe UI Black", "Segoe UI Semibold",
  "Segoe UI", "Arial", "Bahnschrift",
];

const ANIMACOES = [
  ["nenhuma", "Nenhuma"], ["pop", "Pop"], ["mola", "Mola (overshoot)"],
  ["bounce", "Bounce"], ["giro", "Bounce + giro"], ["escala", "Scale"],
  ["gigante", "Zoom gigante"], ["blur", "Blur → nítido"],
  ["subir", "Sobe e aparece"], ["lento", "Fade lento"],
  ["glow", "Brilho neon"], ["alternada", "Duas cores"],
  ["escada", "Escada"], ["maquina", "Máquina de escrever"],
  ["fade", "Fade"], ["karaoke", "Karaokê"], ["highlight", "Highlight"],
];

/** Editor do estilo. Toda mudanca aqui vai direto para o preview: nao ha
 *  "aplicar". O que muda e o preset efetivo (preset base + ajustes), e e esse
 *  mesmo objeto que o backend usa como --sobrepor no render. */
export default function EditorLegenda({ preset, aoMudar, ativa, aoAtivar, aoSalvarPadrao }) {
  if (!preset) {
    return <Vazio>Escolha um estilo na galeria para liberar os ajustes.</Vazio>;
  }
  const m = (k) => (v) => aoMudar({ [k]: v });
  const limite = preset.margem_lateral_pct ?? 6.3;

  return (
    <div className="pb-4">
      <Secao titulo="Legenda">
        <Linha rotulo="Mostrar legenda">
          <Interruptor ligado={ativa} aoMudar={aoAtivar} />
        </Linha>
        <p className="text-[11px] leading-relaxed text-zinc-600">
          Base: <span className="text-zinc-400">{preset.nome}</span>
        </p>
      </Secao>

      <Secao titulo="Tipografia">
        <Linha rotulo="Fonte">
          <Selecao valor={preset.fonte} aoMudar={m("fonte")}
            opcoes={FONTES.map((f) => ({ v: f, r: f }))} />
        </Linha>
        <Linha rotulo="Tamanho">
          <Slider valor={preset.tamanho} aoMudar={m("tamanho")} min={28} max={140} />
        </Linha>
        <Linha rotulo="Maiúsculas">
          <Interruptor ligado={!!preset.maiusculas} aoMudar={m("maiusculas")} />
        </Linha>
        <Linha rotulo="Espaçamento">
          <Slider valor={preset.espacamento || 0} aoMudar={m("espacamento")}
            min={-4} max={14} />
        </Linha>
      </Secao>

      <Secao titulo="Cores">
        <Linha rotulo="Texto">
          <SeletorCor valor={preset.cor} aoMudar={m("cor")} />
        </Linha>
        <Linha rotulo="Destaque">
          <SeletorCor valor={preset.cor_destaque} aoMudar={m("cor_destaque")} />
        </Linha>
        <Linha rotulo="Caixa da palavra" dica="Pinta um bloco atrás da palavra falada">
          <Interruptor ligado={!!preset.caixa} aoMudar={m("caixa")} />
        </Linha>
        {preset.caixa && (
          <Linha rotulo="Cor da caixa">
            <SeletorCor valor={preset.caixa_cor} aoMudar={m("caixa_cor")} />
          </Linha>
        )}
        <Linha rotulo="Faixa atrás do bloco">
          <Interruptor ligado={!!preset.caixa_bloco} aoMudar={m("caixa_bloco")} />
        </Linha>
        {preset.caixa_bloco && (
          <>
            <Linha rotulo="Cor da faixa">
              <SeletorCor valor={preset.caixa_cor} aoMudar={m("caixa_cor")} />
            </Linha>
            <Linha rotulo="Transparência">
              <Slider valor={preset.caixa_alpha ?? 40} aoMudar={m("caixa_alpha")}
                min={0} max={200} />
            </Linha>
          </>
        )}
      </Secao>

      <Secao titulo="Contorno e sombra">
        <Linha rotulo="Contorno">
          <Slider valor={preset.contorno_px} aoMudar={m("contorno_px")} min={0} max={16} />
        </Linha>
        <Linha rotulo="Sombra">
          <Slider valor={preset.sombra_px} aoMudar={m("sombra_px")} min={0} max={10} />
        </Linha>
      </Secao>

      <Secao titulo="Posição" acao={
        <Botao variante="fantasma" icone={Ic.Centralizar}
          onClick={() => aoMudar({ desloc_x_pct: 0 })}>Centralizar</Botao>
      }>
        <Linha rotulo="Altura (Y)">
          <Slider valor={preset.y_pct} aoMudar={m("y_pct")} min={8} max={92}
            passo={0.5} sufixo="%" />
        </Linha>
        <Linha rotulo="Horizontal (X)"
          dica={`O ASS centraliza entre as margens, então o deslocamento útil vai até ±${limite}%`}>
          <Slider valor={preset.desloc_x_pct || 0} aoMudar={m("desloc_x_pct")}
            min={-limite} max={limite} passo={0.1} sufixo="%" />
        </Linha>
        <Linha rotulo="Margem lateral">
          <Slider valor={preset.margem_lateral_pct} aoMudar={m("margem_lateral_pct")}
            min={2} max={20} passo={0.1} sufixo="%" />
        </Linha>
        <p className="text-[11px] leading-relaxed text-zinc-600">
          A faixa de 68% a 78% é a que funciona em Reels: acima some atrás do
          rosto, abaixo colide com os controles do app.
        </p>
      </Secao>

      <Secao titulo="Palavras">
        <Linha rotulo="Máximo por bloco">
          <Numero valor={preset.max_palavras} aoMudar={m("max_palavras")}
            min={1} max={12} />
        </Linha>
        <Linha rotulo="Destacar termos-chave"
          dica="Pinta automaticamente palavras como direito, prazo, audiência">
          <Interruptor ligado={!!preset.destaque_chave} aoMudar={m("destaque_chave")} />
        </Linha>
      </Secao>

      <Secao titulo="Animação">
        <Linha rotulo="Tipo">
          <Selecao valor={preset.animacao} aoMudar={m("animacao")}
            opcoes={ANIMACOES.map(([v, r]) => ({ v, r }))} />
        </Linha>
        <Linha rotulo="Duração">
          <Slider valor={preset.pop_ms || 100} aoMudar={m("pop_ms")}
            min={40} max={400} passo={10} sufixo="ms" />
        </Linha>
        <Linha rotulo="Intensidade">
          <Slider valor={preset.intensidade} aoMudar={m("intensidade")}
            min={100} max={160} sufixo="%" />
        </Linha>
      </Secao>

      <div className="px-3 pt-3">
        <Botao variante="normal" icone={Ic.Salvar} onClick={aoSalvarPadrao}
          className="w-full justify-center">Salvar como meu padrão</Botao>
        <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-600">
          Vira o primeiro estilo oferecido nos próximos vídeos.
        </p>
      </div>
    </div>
  );
}
