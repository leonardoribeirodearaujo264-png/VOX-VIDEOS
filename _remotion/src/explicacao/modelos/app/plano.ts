// Plano do tutorial de interface: transforma os `passos` do contrato em CENAS (início, telas, diálogos),
// calcula o desenho (retângulos) de cada uma e o caminho do cursor. Tudo puro e determinístico por tempo.
import {Easing} from 'remotion';
import type {BatidaDe} from '../../tipos';

export type PassoBruto = BatidaDe<'app_passos'>['passos'][number];
export type Papel = 'abrir' | 'menu' | 'botao' | 'confirmar' | 'digitar' | 'ligar';

export interface Passo {i: number; papel: Papel; rotulo: string; texto: string; t: number}
export interface Cena {
  id: number;
  tipo: 'inicio' | 'tela' | 'dialogo';
  titulo: string;
  t0: number;
  fim: number;              // quando some (tela: troca de tela; diálogo: confirmar ou próxima cena)
  itens: Passo[];           // digitar/ligar que acontecem dentro dela
  botoes: Passo[];          // botões do cabeçalho que abrem diálogos
  confirmar?: Passo;
  novo?: {texto: string; t: number};   // linha que aparece na lista depois de confirmar um diálogo
}
export interface Plano {passos: Passo[]; cenas: Cena[]; menus: string[]; tAbrir: number}

/** Classifica cada passo: o 'clicar' vira item de menu, botão que abre diálogo ou botão de confirmar. */
export const montarPlano = (brutos: PassoBruto[]): Plano => {
  const ord = [...brutos].map((p, i) => ({p, i})).sort((a, b) => a.p.t - b.p.t || a.i - b.i).map((o) => o.p);
  const passos: Passo[] = [];
  const cenas: Cena[] = [{id: 0, tipo: 'inicio', titulo: '', t0: 0, fim: Infinity, itens: [], botoes: []}];
  const menus: string[] = [];
  const emForm = (a?: PassoBruto) => a?.acao === 'digitar' || a?.acao === 'ligar';
  ord.forEach((p, k) => {
    const ant = ord[k - 1];
    const prox = ord[k + 1];
    const atual = cenas[cenas.length - 1];
    const base: Passo = {i: k, papel: 'abrir', rotulo: p.rotulo, texto: p.texto, t: p.t};
    if (p.acao === 'abrir') { passos.push(base); return; }
    if (p.acao === 'digitar' || p.acao === 'ligar') {
      base.papel = p.acao; passos.push(base); atual.itens.push(base); return;
    }
    if (emForm(ant)) {                                            // clicar depois de preencher: confirma o formulário
      base.papel = 'confirmar'; passos.push(base); atual.confirmar = base; return;
    }
    if (ant?.acao === 'clicar' && emForm(prox)) {                 // clicar → abre diálogo com os campos seguintes
      base.papel = 'botao'; passos.push(base);
      const baseTela = [...cenas].reverse().find((c) => c.tipo !== 'dialogo') ?? cenas[0];
      baseTela.botoes.push(base);
      cenas.push({id: cenas.length, tipo: 'dialogo', titulo: p.rotulo, t0: p.t, fim: Infinity, itens: [], botoes: []});
      return;
    }
    base.papel = 'menu'; passos.push(base);
    if (!menus.some((m) => m.toLowerCase() === p.rotulo.toLowerCase())) menus.push(p.rotulo);
    cenas.push({id: cenas.length, tipo: 'tela', titulo: p.rotulo, t0: p.t, fim: Infinity, itens: [], botoes: []});
  });
  cenas.forEach((c, i) => {
    const prox = cenas.slice(i + 1).find((o) => (c.tipo === 'dialogo' ? true : o.tipo !== 'dialogo'));
    if (c.tipo === 'dialogo') c.fim = c.confirmar ? c.confirmar.t + 0.3 : prox ? prox.t0 + 0.05 : Infinity;
    else c.fim = prox ? prox.t0 + 0.1 : Infinity;
  });
  cenas.forEach((c, i) => {                                       // confirmar um diálogo cria o item na tela de baixo
    if (c.tipo !== 'dialogo' || !c.confirmar) return;
    const base = [...cenas.slice(0, i)].reverse().find((o) => o.tipo !== 'dialogo');
    const nome = c.itens.find((p) => p.papel === 'digitar' && p.texto)?.texto;
    if (base && nome) base.novo = {texto: nome, t: c.confirmar.t + 0.3};
  });
  const abrir = passos.find((p) => p.papel === 'abrir');
  const primeiro = passos.find((p) => p.papel !== 'abrir');
  const tAbrir = abrir ? abrir.t : Math.max(0, (primeiro?.t ?? 0) - 0.9);
  return {passos, cenas, menus, tAbrir};
};

// ------------------------------------------------------------------ desenho ----
export interface R {x: number; y: number; w: number; h: number}
export interface ItemForm {passo: Passo; r: R; rotuloR?: R; entrada?: R; toggle?: R}
export interface Form {box: R; titulo?: R; itens: ItemForm[]; cancelar: R; ok: R; ks: number}
export interface LinhaMenu {real: boolean; rotulo: string; r: R; seed: number}
export interface LinhaLista {r: R; real?: Passo; seed: number}
export interface LayCena {botao?: R; form?: Form; lista?: {r: R; linhas: LinhaLista[]}}
export interface Desenho {
  v: number; wW: number; wH: number; esq: number; topo: number; barH: number; sbW: number; mx: number; mW: number; pad: number;
  menu: LinhaMenu[]; cenas: LayCena[]; cursorIni: {x: number; y: number};
}

/** Largura estimada de um texto de UI (Inter) em px. */
export const larg = (texto: string, fs: number, k = 0.56) => texto.length * fs * k;

const centro = (r: R) => ({x: r.x + r.w / 2, y: r.y + r.h / 2});

const formulario = (itens: Passo[], x: number, y: number, w: number, v: number, ks: number, titulo: boolean, okRotulo: string): Form => {
  const q = v * ks;
  const pad = 3.6 * q;
  let yc = y + pad;
  let tituloR: R | undefined;
  if (titulo) { tituloR = {x: x + pad, y: yc, w: w - 2 * pad, h: 6.4 * q}; yc += 6.4 * q + 3.4 * q; }
  const lista: ItemForm[] = itens.map((p) => {
    if (p.papel === 'digitar') {
      const rotuloR = {x: x + pad, y: yc, w: w - 2 * pad, h: 3.8 * q};
      const entrada = {x: x + pad, y: yc + 3.8 * q + 1.3 * q, w: w - 2 * pad, h: 8.8 * q};
      const r = {x: x + pad, y: yc, w: w - 2 * pad, h: 3.8 * q + 1.3 * q + 8.8 * q};
      yc += r.h + 3.2 * q;
      return {passo: p, r, rotuloR, entrada};
    }
    const r = {x: x + pad, y: yc, w: w - 2 * pad, h: 8.6 * q};
    const tw = 8.2 * q, th = 4.7 * q;
    const toggle = {x: r.x + r.w - tw, y: r.y + (r.h - th) / 2, w: tw, h: th};
    yc += r.h + 1.6 * q;
    return {passo: p, r, toggle};
  });
  yc += 1.2 * q;
  const okW = Math.max(17 * q, larg(okRotulo, 3.8 * q, 0.6) + 9 * q);
  const bh = 7.8 * q;
  const ok = {x: x + w - pad - okW, y: yc, w: okW, h: bh};
  const cancelar = {x: ok.x - 1.8 * q - 15 * q, y: yc, w: 15 * q, h: bh};
  return {box: {x, y, w, h: yc + bh + pad - y}, titulo: tituloR, itens: lista, cancelar, ok, ks};
};

export const desenhar = (plano: Plano, W: number, H: number): Desenho => {
  const wH = H * 0.88;
  const wW = Math.min(W * 0.9, wH * 1.72);
  const v = wH / 100;
  const barH = 7.4 * v;
  const sbW = wW * 0.255;
  const mx = sbW, mW = wW - sbW, pad = 4.4 * v;

  // sidebar: itens reais (rótulos dos cliques de menu) misturados a itens fantasmas
  const n = plano.menus.length;
  const fant = n >= 6 ? 1 : n >= 4 ? 2 : 3;
  const total = n + fant;
  const rh = Math.min(8.8 * v, (wH - barH - 20 * v) / Math.max(total, 1));
  const slots = [0, 3, 6, 8];
  const menu: LinhaMenu[] = [];
  let reais = 0, fants = 0;
  for (let k = 0; k < total; k++) {
    const eFant = fants < fant && (slots.includes(k) || reais >= n);
    const r = {x: 2.2 * v, y: barH + 4 * v + k * rh, w: sbW - 4.4 * v, h: rh - 0.8 * v};
    if (eFant) menu.push({real: false, rotulo: '', r, seed: fants++ + k});
    else menu.push({real: true, rotulo: plano.menus[reais++], r, seed: k});
  }

  const cx = mx + pad, cy = barH + 17 * v, cw = mW - 2 * pad, ch = wH - cy - 4.5 * v;
  const cenas: LayCena[] = plano.cenas.map((c): LayCena => {
    const lay: LayCena = {};
    if (c.tipo !== 'dialogo' && c.botoes.length) {
      const fs = 3.7 * v;
      const bw = Math.max(18 * v, ...c.botoes.map((b) => larg(b.rotulo, fs, 0.6) + 10 * v));
      lay.botao = {x: wW - pad - bw, y: barH + 4.6 * v, w: bw, h: 7.4 * v};
    }
    const okRot = c.confirmar?.rotulo ?? '';
    if (c.tipo === 'dialogo') {
      const dW = Math.min(mW * 0.84, 78 * v);
      let f = formulario(c.itens, 0, 0, dW, v, 1, true, okRot);
      const disp = (wH - barH) * 0.92;
      if (f.box.h > disp) f = formulario(c.itens, 0, 0, dW, v, disp / f.box.h, true, okRot);
      const x = mx + (mW - dW) / 2, y = barH + (wH - barH - f.box.h) / 2;
      lay.form = formulario(c.itens, x, y, dW, v, f.ks, true, okRot);
    } else if (c.tipo === 'inicio' && !c.itens.length && !c.confirmar) {
      // início decorativo: o cartão de busca e os cartões fantasmas são desenhados direto na tela
    } else if (c.itens.some((p) => p.papel === 'digitar') || c.confirmar) {
      const fw = Math.min(cw, 120 * v);
      let f = formulario(c.itens, cx, cy, fw, v, 1, false, okRot);
      if (f.box.h > ch) f = formulario(c.itens, cx, cy, fw, v, ch / f.box.h, false, okRot);
      lay.form = f;
    } else {
      const reais = c.itens;
      const linhasN = Math.min(5, Math.max(3, reais.length + 2));
      const rowH = Math.min(9.6 * v, ch / linhasN);
      const antes = reais.length ? 1 : 0;
      const linhas: LinhaLista[] = [];
      for (let k = 0; k < linhasN; k++) {
        const real = reais[k - antes];
        linhas.push({r: {x: cx, y: cy + k * rowH, w: cw, h: rowH}, real: k >= antes ? real : undefined, seed: c.id * 7 + k});
      }
      lay.lista = {r: {x: cx, y: cy, w: cw, h: rowH * linhasN}, linhas};
    }
    return lay;
  });
  return {v, wW, wH, esq: (W - wW) / 2, topo: (H - wH) / 2, barH, sbW, mx, mW, pad, menu, cenas, cursorIni: {x: wW * 0.82, y: wH * 0.84}};
};

/** Cena em que o passo mora (para achar o retângulo do alvo do cursor). */
const cenaDoPasso = (plano: Plano, p: Passo) =>
  plano.cenas.find((c) => c.itens.includes(p) || c.confirmar === p);

/** Ponto de ação (na janela) do passo, onde a ponta do cursor precisa chegar. */
export const alvoDoPasso = (plano: Plano, d: Desenho, p: Passo): {x: number; y: number} => {
  if (p.papel === 'menu') {
    const l = d.menu.find((m) => m.real && m.rotulo.toLowerCase() === p.rotulo.toLowerCase());
    if (l) return {x: l.r.x + l.r.w * 0.4, y: l.r.y + l.r.h / 2};
  }
  if (p.papel === 'botao') {
    const c = plano.cenas.find((o) => o.botoes.includes(p));
    const b = c ? d.cenas[c.id].botao : undefined;
    if (b) return {x: b.x + b.w * 0.55, y: b.y + b.h * 0.55};
  }
  const c = cenaDoPasso(plano, p);
  const lay = c ? d.cenas[c.id] : undefined;
  if (c && lay) {
    if (p.papel === 'confirmar' && lay.form) return {x: lay.form.ok.x + lay.form.ok.w * 0.55, y: lay.form.ok.y + lay.form.ok.h * 0.55};
    const it = lay.form?.itens.find((o) => o.passo === p);
    if (it?.entrada) return {x: it.entrada.x + it.entrada.w * 0.3, y: it.entrada.y + it.entrada.h * 0.55};
    if (it?.toggle) return centro(it.toggle);
    const li = lay.lista?.linhas.find((o) => o.real === p);
    if (li) return {x: li.r.x + li.r.w - d.v * 7, y: li.r.y + li.r.h / 2};
  }
  return {x: d.wW * 0.6, y: d.wH * 0.6};
};

// ------------------------------------------------------------------- tempo ----
/** Digitação: duração e quantos caracteres já existem em `lt` (ritmo humano e determinístico). */
export const duracaoDigitar = (plano: Plano, p: Passo) => {
  const prox = plano.passos.find((o) => o.t > p.t && o.papel !== 'abrir');
  let dur = Math.min(2.6, Math.max(0.5, p.texto.length / 15));
  if (prox) dur = Math.min(dur, Math.max(0.35, prox.t - p.t - 0.2));
  return dur;
};

const pesoChar = (c: string, i: number) => {
  const s = Math.sin((i + 1) * 12.9898) * 43758.5453;
  return 0.75 + 0.7 * (s - Math.floor(s)) + (c === ' ' ? 0.9 : 0) + (/[.,/:@-]/.test(c) ? 0.35 : 0);
};

export const caracteresDigitados = (plano: Plano, p: Passo, lt: number) => {
  const n = p.texto.length;
  if (!n || lt < p.t) return 0;
  const dur = duracaoDigitar(plano, p);
  const pesos = Array.from(p.texto, pesoChar);
  const soma = pesos.reduce((a, b) => a + b, 0);
  const alvo = Math.min(1, (lt - p.t) / dur) * soma;
  let acc = 0, k = 0;
  while (k < n && acc + pesos[k] <= alvo + 1e-9) acc += pesos[k++];
  return k;
};

export interface Ponto {t: number; ts: number; x: number; y: number; clique: boolean; passo: Passo}

/** Waypoints do cursor: chega em cada alvo no instante do passo (campo: um pouco antes, para clicar e então digitar). */
export const pontosDoCursor = (plano: Plano, d: Desenho): Ponto[] => {
  const pts: Ponto[] = [];
  let ant = {x: d.cursorIni.x, y: d.cursorIni.y, t: plano.tAbrir + 0.35};
  plano.passos.filter((p) => p.papel !== 'abrir').forEach((p) => {
    const al = alvoDoPasso(plano, d, p);
    let ta = p.papel === 'digitar' ? p.t - 0.28 : p.t;
    ta = Math.max(ta, ant.t + 0.12, plano.tAbrir + 0.5);
    ta = Math.min(ta, Math.max(p.t, ant.t + 0.12));
    const dist = Math.hypot(al.x - ant.x, al.y - ant.y);
    const dur = 0.34 + (dist / d.wW) * 0.6;
    let ts = Math.max(ant.t + 0.1, ta - dur);
    ts = Math.min(ts, ta - 0.16);
    pts.push({t: ta, ts, x: al.x, y: al.y, clique: true, passo: p});
    ant = {x: al.x, y: al.y, t: ta};
  });
  return pts;
};

const glide = Easing.bezier(0.33, 0, 0.12, 1);

/** Posição do cursor em `lt`: desliza com leve arco entre waypoints; parado, respira de forma imperceptível. */
export const posCursor = (pts: Ponto[], ini: {x: number; y: number}, lt: number, v: number) => {
  let de = {x: ini.x, y: ini.y};
  for (let j = 0; j < pts.length; j++) {
    const p = pts[j];
    if (lt < p.ts) break;
    if (lt <= p.t) {
      const q = glide((lt - p.ts) / Math.max(0.01, p.t - p.ts));
      const dx = p.x - de.x, dy = p.y - de.y;
      const dist = Math.hypot(dx, dy) || 1;
      const arco = Math.sin(Math.PI * q) * dist * 0.07 * (j % 2 ? -1 : 1);
      return {x: de.x + dx * q - (dy / dist) * arco, y: de.y + dy * q + (dx / dist) * arco};
    }
    de = {x: p.x, y: p.y};
  }
  return {x: de.x + Math.sin(lt * 1.7) * v * 0.12, y: de.y + Math.cos(lt * 1.3) * v * 0.12};
};
