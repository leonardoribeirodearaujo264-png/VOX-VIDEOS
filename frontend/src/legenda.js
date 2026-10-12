// Espelho em JS do motor de legenda (bin/caption_styles.py).
//
// Por que existe: o preview precisa reagir no mesmo instante em que o usuario
// clica num estilo ou mexe numa cor. Esperar o servidor queimar um frame a
// cada clique seria inutilizavel.
//
// O risco dessa escolha e preview e render divergirem. Entao este arquivo nao
// "interpreta" o estilo: ele reproduz as MESMAS decisoes do Python — o mesmo
// agrupamento em blocos, a mesma palavra ativa, as mesmas unidades (tudo em
// 1080x1920, convertido para pixels de tela por um unico fator de escala).
// Quando algo mudar la, muda aqui. O botao "conferir frame real" na interface
// queima o frame pelo libass justamente para o usuario checar os dois.

// Quadro PADRAO (vertical). Nao e mais uma constante do sistema: o mesmo
// preset serve para o YouTube (1920x1080), e quem desenha passa o quadro de
// verdade. Ficam aqui como padrao para quem nao passa nada.
export const LARG = 1080;
export const ALT = 1920;

// mesma lista de CHAVE do Python
const CHAVE = new Set([
  "requisitos", "preso", "presos", "direito", "direitos", "visita",
  "saidinha", "semiaberto", "temporaria", "judiciario", "automatico",
  "beneficio", "pena", "regime", "familiar", "lei", "artigo", "prazo",
  "audiencia", "juiz", "juiza", "advogado", "advogada", "processo",
]);

const semAcento = (s) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "");

export function ehChave(w) {
  return CHAVE.has(semAcento(w || "").replace(/[^\w]/g, "").toLowerCase());
}

/** Agrupamento identico ao blocos() do Python: limite de palavras, fim de
 *  frase ou pausa >= gap. */
export function montarBlocos(words, maxp, gap = 0.45) {
  const out = [];
  let cur = [];
  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    cur.push(w);
    const nxt = words[i + 1] || null;
    const t = (w.text || "").replace(/\s+$/, "");
    const fim = [".", "?", "!"].includes(t.slice(-1));
    const pausa = nxt ? nxt.start - w.end : 0;
    if (!nxt || cur.length >= maxp || fim || pausa >= gap) {
      out.push({ inicio: cur[0].start, fim: cur[cur.length - 1].end, palavras: cur });
      cur = [];
    }
  }
  return out;
}

export function blocoEm(blocos, t) {
  // A folga de entrada/saida nunca deixa um bloco passar do inicio do
  // seguinte: na emenda vale o bloco novo (mesma regra do ASS, motor.sem_sobreposicao)
  for (let i = 0; i < blocos.length; i++) {
    const b = blocos[i];
    const prox = blocos[i + 1];
    if (prox && t >= prox.inicio - 0.06) continue;
    if (t >= b.inicio - 0.06 && t <= b.fim + 0.08) return b;
  }
  return null;
}

export function indiceAtivo(bloco, t) {
  if (!bloco) return -1;
  for (let i = 0; i < bloco.palavras.length; i++) {
    const w = bloco.palavras[i];
    if (t >= w.start && t <= w.end) return i;
  }
  // entre palavras: mantem a ultima ja falada, como o ASS faz ao estender o
  // dialogo da palavra ate o inicio da proxima
  let ult = -1;
  bloco.palavras.forEach((w, i) => { if (t > w.end) ult = i; });
  return ult;
}

const hex = (c) => "#" + String(c || "FFFFFF").replace("#", "");

/** Contorno do ASS: o libass desenha a borda POR FORA do glifo. O
 *  -webkit-text-stroke do navegador desenha centrado e engorda a letra, por
 *  isso vem com paint-order:stroke, que empurra o traco para tras do
 *  preenchimento e produz a mesma silhueta. */
function contorno(px, cor) {
  if (!px) return {};
  return {
    WebkitTextStrokeWidth: `${px}px`,
    WebkitTextStrokeColor: hex(cor),
    paintOrder: "stroke fill",
  };
}

/** Converte o preset em estilos de tela.
 *
 *  `escala` = largura do preview / largura do quadro, para que 82px de ASS
 *  virem 82px proporcionais na tela. `larg` e o quadro de saida: 1080 no
 *  vertical, 1920 no YouTube. So o deslocamento horizontal depende dele --
 *  o resto do posicionamento ja e em porcentagem. */
export function estilosDoPreset(p, escala, larg = LARG) {
  const e = (n) => n * escala;
  const bloco = {
    position: "absolute",
    left: `${p.margem_lateral_pct}%`,
    right: `${p.margem_lateral_pct}%`,
    bottom: `${100 - p.y_pct}%`,
    transform: `translateX(${(p.desloc_x_pct || 0) * (larg / 100) * escala}px)`,
    textAlign: "center",
    fontFamily: `'${p.fonte}', 'Segoe UI', sans-serif`,
    fontSize: `${e(p.tamanho)}px`,
    lineHeight: 1.18,
    letterSpacing: `${e(p.espacamento || 0)}px`,
    textTransform: p.maiusculas ? "uppercase" : "none",
    // destaque por peso: a fonte base e regular (Inter) e so a ativa engrossa
    fontWeight: p.destaque_negrito ? 400 : undefined,
    color: hex(p.cor),
    pointerEvents: "none",
    userSelect: "none",
    whiteSpace: "pre-wrap",
    wordBreak: "break-word",
  };
  if (p.sombra_px) {
    bloco.textShadow = `${e(p.sombra_px)}px ${e(p.sombra_px)}px ${e(p.sombra_px) * 1.6}px rgba(0,0,0,.85)`;
  }
  if (p.caixa_bloco) {
    // BorderStyle 3 do ASS: faixa opaca atras da linha inteira
    const a = 1 - (p.caixa_alpha ?? 40) / 255;
    bloco.background = hexParaRgba(p.caixa_cor, a);
    bloco.padding = `${e(p.contorno_px) * 0.45}px ${e(p.contorno_px)}px`;
    bloco.borderRadius = `${e(4)}px`;
    bloco.width = "fit-content";
    bloco.marginLeft = "auto";
    bloco.marginRight = "auto";
  } else {
    Object.assign(bloco, contorno(e(p.contorno_px), "000000"));
  }
  return bloco;
}

function hexParaRgba(c, a) {
  const h = String(c || "000000").replace("#", "");
  const n = parseInt(h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a.toFixed(3)})`;
}

/** Quanto a palavra cresce a mais, em pontos de escala.
 *
 *  GEMEO EXATO de reforco_destaque() em motor/caption_styles.py: `manual` e o
 *  `destaque: true` gravado na palavra pelo chat e pesa 12; a palavra-chave
 *  automatica pesa 4. Os dois numeros tem de bater com o Python, senao o
 *  preview mostra uma enfase e o arquivo exportado mostra outra. */
export function reforcoDestaque(p, { chave, manual }) {
  if (manual) return 12;
  return chave && p.destaque_chave ? 4 : 0;
}

/** Estilo da palavra: ativa, chave ou normal. `progresso` (0..1) so e usado
 *  pelo karaoke. */
export function estiloPalavra(p, escala, { ativa, chave, manual, progresso, indice, futura }) {
  const e = (n) => n * escala;
  const s = {};
  const reforco = reforcoDestaque(p, { chave, manual });
  // palavra ainda nao falada: some (acumular) ou fica fantasma (alpha) --
  // GEMEO do caption_styles: alpha ASS 0xA6 = 35% visivel
  if (futura && (p.acumular || p.fantasma)) {
    if (p.fantasma) return { opacity: 1 - (p.fantasma_alpha ?? 166) / 255 };
    return { display: "none" };
  }
  if (p.animacao === "karaoke") {
    // \kf do ASS: preenche da cor secundaria para a primaria conforme a fala.
    const pct = Math.round(Math.max(0, Math.min(1, progresso ?? 0)) * 100);
    s.background = `linear-gradient(90deg, ${hex(p.cor_destaque)} ${pct}%, ${hex(p.cor)} ${pct}%)`;
    s.WebkitBackgroundClip = "text";
    s.backgroundClip = "text";
    s.color = "transparent";
    return s;
  }
  if (p.animacao === "fade") return s; // bloco inteiro em fade, sem palavra ativa
  // giro e alternancia valem para toda palavra, nao so a falada. O angulo
  // vem do indice (nao de random) para a palavra nao tremer a cada repintura,
  // exatamente como o rz do lado do ASS.
  if (p.giro_graus && indice != null) {
    const a = (((indice * 2654435761) % 2001) / 1000 - 1) * p.giro_graus;
    s.transform = `rotate(${a.toFixed(1)}deg)`;
    s.display = "inline-block";
  }
  if (!ativa) {
    if (reforco) {
      s.color = hex(p.cor_destaque);
      if (p.destaque_negrito) s.fontWeight = 800;
    } else if (p.animacao === "alternada" && indice % 2 === 1) {
      s.color = hex(p.cor_destaque);
    }
    return s;
  }
  s.color = hex(p.cor_destaque);
  s.display = "inline-block";
  if (p.destaque_negrito) s.fontWeight = 800;
  if (p.caixa_destaque && p.caixa_bloco) {
    // pilula: a caixa do trecho ativo na cor de destaque, texto escuro
    // (BorderStyle 3 + \3c no ASS); cantos retos como o libass desenha
    s.background = hexParaRgba(p.cor_destaque, 1 - (p.caixa_alpha ?? 40) / 255);
    s.color = hex(p.caixa_destaque_texto || "141414");
    s.padding = `0 ${e(p.contorno_px || 6)}px`;
    s.margin = `0 -${e(p.contorno_px || 6)}px`;
  }
  if (p.destaque_fonte) s.fontFamily = `'${p.destaque_fonte}', serif`;
  if (p.destaque_italico) s.fontStyle = "italic";
  if (p.destaque_tamanho_pct && p.destaque_tamanho_pct !== 100) {
    s.fontSize = `${e(p.tamanho * p.destaque_tamanho_pct / 100)}px`;
  }
  if (p.caixa) {
    // o ASS finge caixa por palavra com um contorno grosso na cor da caixa
    Object.assign(s, contorno(Math.max(e(10), e(p.contorno_px) * 2), p.caixa_cor));
  }
  const alvo = (p.intensidade + reforco) / 100;
  const ms = p.pop_ms || 100;
  switch (p.animacao) {
    case "escala": case "suave": case "pop":
      s.animation = `vox-pop ${ms}ms ease-out`;
      s["--vox-de"] = alvo;
      break;
    case "bounce": case "giro":
      s.animation = `vox-bounce ${ms}ms ease-in-out`;
      s["--vox-ate"] = alvo;
      break;
    case "mola":
      // 0.8 -> alvo -> 1, o overshoot do Hormozi
      s.animation = `vox-mola ${ms}ms cubic-bezier(.22,1.2,.36,1)`;
      s["--vox-ate"] = alvo;
      break;
    case "gigante":
      s.animation = `vox-gigante ${ms}ms ease-out`;
      break;
    case "blur":
      s.animation = `vox-blur ${ms}ms ease-out`;
      break;
    case "glow":
      // o libass faz o brilho com contorno borrado; no navegador o
      // equivalente mais proximo e uma pilha de text-shadow na mesma cor
      s.textShadow = [4, 10, 22].map((r) =>
        `0 0 ${e(r)}px ${hex(p.cor_destaque)}`).join(", ");
      s.animation = `vox-glow ${ms * 2}ms ease-in-out`;
      break;
    default:
      break;
  }
  return s;
}

/** Caixa da marca d'agua, com a MESMA geometria de bin/watermark.py. */
export function caixaMarca(m) {
  const margX = 6.3, topo = 8.5, base = 82;
  const vert = m.pos.startsWith("sup") ? { top: `${topo}%` } : { bottom: `${100 - base}%` };
  const horiz = m.pos.endsWith("esq") ? { left: `${margX}%` } : { right: `${margX}%` };
  return { ...vert, ...horiz };
}


/**
 * A legenda como CAMADA, para a caixa de transformacao: centro x,y, largura
 * e altura em fracao da tela, a partir do preset (com os ajustes ja
 * fundidos). GEMEO da conta do ASS (motor/caption_styles.py): y_pct e a
 * BASE do bloco contada do topo (MarginV = H - y_pct*H/100), a largura e
 * a tela menos as duas margens, e desloc_x_pct desloca o centro.
 * `linhas` e quantas linhas o bloco tem (altura = tamanho * 1.18 * linhas
 * + folga do contorno).
 */
export function caixaLegenda(p, baseL = LARG, baseA = ALT, linhas = 1) {
  const margem = Number(p.margem_lateral_pct ?? 6.3);
  const w = Math.max(0.1, 1 - 2 * margem / 100);
  const h = Math.max(0.02, (Number(p.tamanho || 60) * 1.18 * Math.max(1, linhas) + 2 * Number(p.contorno_px || 0)) / baseA);
  const yBase = Number(p.y_pct ?? 73) / 100;
  return { x: 0.5 + Number(p.desloc_x_pct || 0) / 100, y: yBase - h / 2, w, h };
}

/** O caminho de volta: a caixa que a pessoa moveu/redimensionou vira os
 *  campos do preset. Redimensionar muda o TAMANHO da letra pela altura (a
 *  largura so muda as margens laterais). */
export function presetDaCaixa(caixa, p, baseL = LARG, baseA = ALT, linhas = 1) {
  const fora = {};
  const atual = caixaLegenda(p, baseL, baseA, linhas);
  let h = atual.h;
  if (caixa.h != null && Math.abs(caixa.h - atual.h) > 1e-6) {
    const tam = Math.round((caixa.h * baseA - 2 * Number(p.contorno_px || 0)) / (1.18 * Math.max(1, linhas)));
    fora.tamanho = Math.max(30, Math.min(200, tam));
    h = (fora.tamanho * 1.18 * Math.max(1, linhas) + 2 * Number(p.contorno_px || 0)) / baseA;
  }
  if (caixa.w != null && Math.abs(caixa.w - atual.w) > 1e-6) {
    fora.margem_lateral_pct = Math.max(2, Math.min(30, +((1 - caixa.w) / 2 * 100).toFixed(2)));
  }
  const margem = fora.margem_lateral_pct ?? Number(p.margem_lateral_pct ?? 6.3);
  if (caixa.x != null) {
    fora.desloc_x_pct = Math.max(-margem, Math.min(margem, +((caixa.x - 0.5) * 100).toFixed(2)));
  }
  if (caixa.y != null) {
    // a BASE do bloco e o que o ASS guarda: com a altura da caixa arrastada
    // (quando veio), a base fica exatamente onde a pessoa deixou -- mesmo
    // que o tamanho da letra tenha batido no limite
    const hCaixa = caixa.h != null ? caixa.h : h;
    fora.y_pct = Math.max(8, Math.min(92, +((caixa.y + hCaixa / 2) * 100).toFixed(2)));
  }
  return fora;
}
