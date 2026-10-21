// Resumo do projeto para o painel da direita quando nada esta selecionado.
// So fatos que o proprio projeto afirma; nada inventado. Sem React, sem rede.
import { duracaoSaida, trechos as trechosMantidos } from "./tempo.js";
import { partesDaSerie } from "./serie.js";

/** "0:35" / "10:05" (segundos arredondados para baixo); vazio se invalido. */
export function formatarDuracao(s) {
  if (!Number.isFinite(s) || s < 0) return "";
  const m = Math.floor(s / 60), seg = Math.floor(s % 60);
  return `${m}:${String(seg).padStart(2, "0")}`;
}

/** "0,6" abaixo de 10 s (arredondar para inteiro dizia "0 s removidos" para 0,4 s), "7" acima. */
export function formatarSegundos(s) {
  if (!Number.isFinite(s) || s < 0) return "";
  return s < 10 ? s.toFixed(1).replace(".", ",") : String(Math.round(s));
}

/** A marca so entra no render com `ativa` e (arroba nao vazia OU logo com
 *  estilo "logo"): a mesma condicao de backend/app.py, para o resumo nao
 *  prometer uma marca que o arquivo exportado nao tem. */
function marcaSeriaDesenhada(marca) {
  if (!marca?.ativa) return false;
  return !!((marca.arroba || "").trim() || (marca.estilo === "logo" && marca.logo));
}

export function resumirProjeto({ projeto, palavras = [] }) {
  const dur = Number(projeto?.video?.duracao) || 0;
  const cortes = projeto?.cortes || [];
  // trechos MANTIDOS e fundidos (dois cortes sobrepostos sao um so), os mesmos
  // que o render usa; lista de cortes vazia = video inteiro = 0 trechos a mostrar
  const mantidos = dur > 0 && cortes.length ? trechosMantidos(cortes, dur).length : 0;
  const final = dur > 0 ? duracaoSaida(cortes, dur) : 0;
  const palavrasDeVerdade = palavras.filter((w) => (w.type ?? "word") === "word").length;
  const legenda = projeto?.legenda || {};
  // fato do disco (existe transcript.json?), nao "as palavras ainda nao chegaram":
  // durante a abertura as palavras vem num pedido separado e a lista fica vazia
  const transcrito = projeto?.etapas?.transcricao;

  const partes = dur > 0 && projeto?.serie?.pontos?.length ? partesDaSerie({ serie: projeto.serie, cortes, dur }) : [];

  const pendencias = [];
  if (dur > 0 && transcrito === false && palavrasDeVerdade === 0) {
    pendencias.push({
      id: "transcricao", acao: "transcrever",
      texto: "Falta transcrever: sem a transcrição não há legenda nem corte de silêncio.",
    });
  } else if (dur > 0 && projeto?.transcricao_pendente) {
    pendencias.push({
      id: "transcricao-interrompida", acao: "transcrever",
      texto: "Uma transcrição ficou pela metade. Transcreva de novo para continuar de onde parou.",
    });
  }

  return {
    duracaoFonte: dur,
    duracaoFinal: final,
    removido: Math.max(0, dur - final),
    trechos: mantidos,
    legenda: {
      ativa: legenda.ativa !== false, estilo: legenda.estilo || null, palavras: palavrasDeVerdade,
      // transcreveu e nao achou fala: nao e "falta transcrever", e um video sem fala
      semFala: transcrito === true && palavrasDeVerdade === 0,
    },
    camadas: {
      elementos: (projeto?.elementos || []).length,
      motion: (projeto?.motion || []).length,
      tresD: (projeto?.elementos3d || []).length,
      cenas: (projeto?.cenas || []).length,
      marca: marcaSeriaDesenhada(projeto?.marca),
    },
    // so com 2 partes ou mais; `saida` e a duracao de cada parte no arquivo final
    serie: partes.length > 1 ? { partes: partes.map(({ n, saida }) => ({ n, saida })) } : null,
    exportacao: { feito:!!projeto?.etapas?.render, em: projeto?.ultimo_render?.em || null },
    pendencias,
  };
}
