// As cores vem dos tokens (src/tokens.css). `zinc` e `emerald`, que o
// codigo inteiro ja usa, passam a apontar para a paleta do redesenho: assim
// uma mudanca no tokens.css muda a tela inteira, e so existe UMA cor de
// destaque (emerald = --acento).
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        vox: {
          fundo: "var(--fundo)", painel: "var(--painel)", "painel-2": "var(--painel-2)",
          "painel-3": "var(--painel-3)", borda: "var(--borda)", "borda-forte": "var(--borda-forte)",
          texto: "var(--texto)", "texto-2": "var(--texto-2)", mudo: "var(--mudo)",
          acento: "var(--acento)", "acento-escuro": "var(--acento-escuro)", "acento-tinta": "var(--acento-tinta)",
          perigo: "var(--perigo)", aviso: "var(--aviso)",
        },
        zinc: {
          50: "#F7F7FA", 100: "#ECECF4", 200: "#D9D9E3", 300: "#B4B4C6", 400: "#8A8AA0",
          500: "#6E6E84", 600: "#4E4E62", 700: "#33334A", 800: "#262633", 900: "#17171F", 950: "#0B0B0F",
        },
        emerald: {
          50: "#E8FFF6", 100: "#C7FBE6", 200: "#9AF2D1", 300: "#5FEDBD", 400: "#2EE6A6",
          500: "#2EE6A6", 600: "#15B482", 700: "#0F8C66", 800: "#0B5E46", 900: "#0B3A2E", 950: "#0B2A20",
        },
      },
      borderRadius: { "r1": "var(--r-1)", "r2": "var(--r-2)", "r3": "var(--r-3)" },
      fontSize: {
        t1: ["var(--t-1)", "1.4"], t2: ["var(--t-2)", "1.45"], t3: ["var(--t-3)", "1.45"],
        t4: ["var(--t-4)", "1.4"], t5: ["var(--t-5)", "1.3"],
      },
    },
  },
  plugins: [],
}
