// Espelho em JS de bin/watermark.py.
//
// Mesma regra das legendas: o preview desenha em CSS, o render desenha em PIL,
// e os dois leem o MESMO objeto `marca` do projeto. Se divergirem, o usuario
// escolhe um estilo e recebe outro. Quando mexer num, mexa no outro.
//
// Geometria identica ao Python: margem lateral 6,3%, topo 8,5%, base 82%.

export const MARG_X = 6.3;
export const TOPO = 8.5;
export const BASE = 82;

export const ESTILOS_MARCA = [
  "texto", "pilula", "contorno", "barra", "assinatura",
  "neon", "caixa", "minimal", "selo", "logo",
];

const FAMILIA = {
  "Segoe Script": "'Segoe Script', cursive",
  "Segoe Print": "'Segoe Print', cursive",
  "Ink Free": "'Ink Free', cursive",
};

function hex(c, fallback = "FFFFFF") {
  return "#" + String(c || fallback).replace("#", "");
}

/** Posicao da marca: livre quando x/y existem, senao pelo canto.
 *
 *  A coordenada livre e o CENTRO do chip, em fracao da tela -- a mesma
 *  convencao dos elementos graficos, para arrastar funcionar igual nos dois.
 *  O Python clampa para dentro da area util; aqui o clamp e feito no arraste.
 */
export function cantoMarca(pos, x, y) {
  if (x != null && y != null) {
    return {
      position: "absolute",
      left: `${x * 100}%`, top: `${y * 100}%`,
      transform: "translate(-50%, -50%)",
    };
  }
  const vert = String(pos || "sup-esq").startsWith("sup")
    ? { top: `${TOPO}%` } : { bottom: `${100 - BASE}%` };
  const horiz = String(pos || "sup-esq").endsWith("esq")
    ? { left: `${MARG_X}%` } : { right: `${MARG_X}%` };
  return { ...vert, ...horiz, position: "absolute" };
}

/** Estilos do "chip" da marca. `escala` = largura do preview / 1080. */
export function estiloMarca(m, escala) {
  const e = (n) => n * escala;
  const tam = m.tamanho || 34;
  const estilo = m.estilo || "pilula";
  const cor = hex(m.cor);
  const fundo = hex(m.cor_fundo, "000000");
  const temFundo = ["pilula", "caixa", "barra", "selo"].includes(estilo);
  const semFundo = ["texto", "assinatura", "minimal", "contorno", "neon"]
    .includes(estilo);

  const s = {
    display: "inline-flex",
    alignItems: "center",
    gap: `${e(tam * 0.34)}px`,
    whiteSpace: "nowrap",
    fontFamily: FAMILIA[m.fonte] || `'${m.fonte || "Montserrat ExtraBold"}', sans-serif`,
    fontSize: `${e(tam)}px`,
    lineHeight: 1,
    color: cor,
    opacity: m.opacidade ?? 0.78,
    padding: `${e(tam * (semFundo ? 0.18 : 0.40))}px ${e(tam * (semFundo ? 0.30 : 0.62))}px`,
  };

  if (estilo === "pilula" || estilo === "selo") {
    s.background = comAlfa(fundo, 165 / 255);
    s.borderRadius = "999px";
  } else if (estilo === "caixa") {
    s.background = comAlfa(fundo, 205 / 255);
  } else if (estilo === "barra") {
    s.background = comAlfa(fundo, 150 / 255);
    s.borderLeft = `${e(Math.max(3, tam * 0.12))}px solid ${cor}`;
    s.minWidth = `${46}%`;
  } else if (estilo === "contorno") {
    s.WebkitTextStrokeWidth = `${e(Math.max(2, tam * 0.16))}px`;
    s.WebkitTextStrokeColor = "rgba(0,0,0,.92)";
    s.paintOrder = "stroke fill";
  } else if (estilo === "neon") {
    s.textShadow = [0.30, 0.12].map((k) =>
      `0 0 ${e(tam * k * 2)}px ${cor}`).join(", ");
  } else if (estilo === "minimal") {
    s.letterSpacing = `${e(tam * 0.06)}px`;
    s.textShadow = `0 ${e(2)}px ${e(tam * 0.09)}px rgba(0,0,0,.85)`;
  } else {
    // texto e assinatura: sombra em vez de fundo, para nao tampar a imagem
    s.textShadow = `${e(2)}px ${e(3)}px ${e(tam * 0.09)}px rgba(0,0,0,.85)`;
  }
  void temFundo;
  return s;
}

function comAlfa(h, a) {
  const n = parseInt(String(h).replace("#", ""), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a.toFixed(3)})`;
}
