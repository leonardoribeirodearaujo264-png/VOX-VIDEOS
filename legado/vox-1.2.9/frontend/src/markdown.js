// Markdown mínimo para o texto do agente: negrito, links e quebras.
//
// O agente escreve "**1 (ND+)**" e "[Band](https://…)"; sem isto a tela
// mostrava os asteriscos e os colchetes crus (print de 12/10/2026). É um
// fatiador, não um renderizador de HTML: devolve pedaços tipados e quem
// desenha decide (nada de innerHTML). Links só http/https.

const PADRAO = /(\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<)]+)/g;

/** "a **b** [c](https://x)" -> [{t:"texto",v:"a "},{t:"negrito",v:"b"},{t:"link",v:"c",url:"https://x"}] */
export function fatiar(texto) {
  const s = String(texto ?? "");
  const fora = [];
  let i = 0;
  for (const m of s.matchAll(PADRAO)) {
    if (m.index > i) fora.push({ t: "texto", v: s.slice(i, m.index) });
    const x = m[0];
    if (x.startsWith("**")) fora.push({ t: "negrito", v: x.slice(2, -2) });
    else if (x.startsWith("[")) {
      const k = x.indexOf("](");
      fora.push({ t: "link", v: x.slice(1, k), url: x.slice(k + 2, -1) });
    } else {
      // pontuação colada no fim da URL ("…/x.") não faz parte dela
      const fim = x.match(/[.,;:!?]+$/);
      const url = fim ? x.slice(0, -fim[0].length) : x;
      fora.push({ t: "link", v: url, url });
      if (fim) fora.push({ t: "texto", v: fim[0] });
    }
    i = m.index + x.length;
  }
  if (i < s.length) fora.push({ t: "texto", v: s.slice(i) });
  return fora;
}

/** Linhas de lista ("- x", "1. x") viram itens; o resto fica como está. */
export function linhas(texto) {
  return String(texto ?? "").split("\n").map((l) => {
    const m = l.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
    return m ? { item: true, v: m[1] } : { item: false, v: l };
  });
}
