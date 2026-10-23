import React from 'react';
import {abrindo, contraste, misturar, molaReal, rgba, sombra} from '../../comum';
import type {BatidaDe, ModeloProps, Tema} from '../tipos';
import {
  caracteresDigitados, desenhar, larg, montarPlano, pontosDoCursor, posCursor,
  type Cena, type Desenho, type Form, type LayCena, type Passo, type Plano, type Ponto, type R,
} from './app/plano';
import {Esqueleto, IconeGenerico, Interruptor, Monograma, Ondulacao, Seta, paletaJanela, semente, type Paleta} from './app/Pecas';

/** Tutorial de interface: uma janela de app GENÉRICA (sem logotipo nem layout de terceiros) onde o cursor clica nos
 *  itens falados, os campos se preenchem e os interruptores acendem, cada coisa no instante `t` do seu passo.
 *  Tudo é função do tempo (`lt`): nenhum timer, nenhum acaso. O plano e o desenho ficam em ./app/plano.ts. */

interface Ctx {
  lt: number; fps: number; d: Desenho; plano: Plano; pts: Ponto[]; pal: Paleta; tema: Tema;
  dest: string; sobreDest: string;
}

const pressao = (c: Ctx, passo: Passo) => {
  const pt = c.pts.find((p) => p.passo === passo);
  if (!pt) return 0;
  const idade = c.lt - pt.t;
  return idade >= 0 && idade < 0.2 ? Math.sin((Math.PI * idade) / 0.2) : 0;
};

/** Último passo (por chegada do cursor) já realizado em `lt`: é quem tem o foco. */
const focoAtual = (c: Ctx): Passo | undefined => [...c.pts].reverse().find((p) => p.t <= c.lt)?.passo;

const Texto: React.FC<{r: R; fs: number; cor: string; peso?: number; children: React.ReactNode; centro?: boolean}> = ({r, fs, cor, peso = 600, children, centro}) => (
  <div style={{position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, display: 'flex', alignItems: 'center',
               justifyContent: centro ? 'center' : 'flex-start', fontSize: fs, fontWeight: peso, color: cor, whiteSpace: 'nowrap',
               overflow: 'hidden', textOverflow: 'ellipsis', letterSpacing: -fs * 0.01}}>{children}</div>
);

const Botao: React.FC<{r: R; rotulo: string; c: Ctx; press: number; fs: number; mais?: boolean}> = ({r, rotulo, c, press, fs, mais}) => (
  <div style={{position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: r.h * 0.3, display: 'flex', alignItems: 'center',
               justifyContent: 'center', gap: fs * 0.35, color: c.sobreDest, fontWeight: 700, fontSize: fs, whiteSpace: 'nowrap',
               background: `linear-gradient(180deg, ${misturar(c.dest, '#ffffff', 0.14)}, ${misturar(c.dest, '#000000', 0.1)})`,
               boxShadow: `inset 0 1px 0 ${rgba('#ffffff', 0.4)}, 0 ${r.h * 0.1}px ${r.h * 0.3}px ${rgba(c.dest, 0.35)}`,
               transform: `scale(${1 - 0.05 * press})`, filter: press ? `brightness(${1 - 0.08 * press})` : undefined}}>
    {mais ? <svg width={fs * 0.9} height={fs * 0.9} viewBox="0 0 12 12"><path d="M6 1.5v9M1.5 6h9" stroke={c.sobreDest} strokeWidth={1.9} strokeLinecap="round" /></svg> : null}
    {rotulo || <div style={{width: r.w * 0.42, height: r.h * 0.17, borderRadius: r.h, background: rgba(c.sobreDest, 0.4)}} />}
  </div>
);

const BotaoFantasma: React.FC<{r: R; c: Ctx}> = ({r, c}) => (
  <div style={{position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: r.h * 0.3, border: `1px solid ${c.pal.bordaCampo}`,
               boxSizing: 'border-box', display: 'grid', placeItems: 'center'}}>
    <div style={{width: r.w * 0.5, height: r.h * 0.16, borderRadius: r.h, background: c.pal.esqueleto}} />
  </div>
);

const Campo: React.FC<{it: Form['itens'][number]; q: number; c: Ctx; foco: boolean}> = ({it, q, c, foco}) => {
  const e = it.entrada as R;
  const rotuloR = it.rotuloR as R;
  const n = caracteresDigitados(c.plano, it.passo, c.lt);
  const texto = it.passo.texto.slice(0, n);
  const fs = 4.1 * q;
  const interno = e.w - 5 * q;
  const estoura = larg(texto, fs, 0.52) + 2 * q > interno;
  const digitando = n > 0 && n < it.passo.texto.length;
  const caret = foco && (digitando || (c.lt * 2.2) % 1 < 0.58);
  return (
    <>
      {it.passo.rotulo ? <Texto r={rotuloR} fs={3.35 * q} cor={c.pal.suave} peso={600}>{it.passo.rotulo}</Texto> : null}
      <div style={{position: 'absolute', left: e.x, top: e.y, width: e.w, height: e.h, borderRadius: e.h * 0.24, background: c.pal.campo,
                   border: `${foco ? 1.6 : 1}px solid ${foco ? c.dest : c.pal.bordaCampo}`, boxSizing: 'border-box',
                   boxShadow: foco ? `0 0 0 ${0.8 * q}px ${rgba(c.dest, 0.32)}, 0 ${0.4 * q}px ${1.4 * q}px ${rgba(c.dest, 0.18)}` : `inset 0 1px 1px ${rgba('#000000', c.pal.claro ? 0.04 : 0.25)}`}}>
        {!texto && !foco ? <Esqueleto x={2.4 * q} y={e.h * 0.42} w={e.w * 0.3} h={e.h * 0.16} cor={c.pal.esqueleto} /> : null}
        <div style={{position: 'absolute', left: 2.5 * q, right: 2.5 * q, top: 0, bottom: 0, display: 'flex', alignItems: 'center',
                     justifyContent: estoura ? 'flex-end' : 'flex-start', overflow: 'hidden', fontSize: fs, fontWeight: 500, color: c.pal.texto,
                     whiteSpace: 'pre', letterSpacing: -fs * 0.005,
                     WebkitMaskImage: estoura ? 'linear-gradient(90deg, transparent 0, #000 7%)' : undefined}}>
          {texto}
          <span style={{display: 'inline-block', width: Math.max(2, 0.34 * q), height: 5.2 * q, marginLeft: 0.3 * q, borderRadius: 2,
                        background: c.pal.texto, opacity: caret ? 1 : 0, flex: 'none'}} />
        </div>
      </div>
    </>
  );
};

const Formulario: React.FC<{f: Form; c: Ctx; cena: Cena; titulo?: string}> = ({f, c, cena, titulo}) => {
  const q = c.d.v * f.ks;
  const foco = focoAtual(c);
  const conf = cena.confirmar;
  const pOk = conf ? pressao(c, conf) : 0;
  return (
    <>
      {f.titulo && titulo ? (
        <>
          <Texto r={{...f.titulo, w: f.titulo.w - 7 * q}} fs={4.9 * q} cor={c.pal.texto} peso={750}>{titulo}</Texto>
          <svg style={{position: 'absolute', left: f.titulo.x + f.titulo.w - 3 * q, top: f.titulo.y + f.titulo.h / 2 - 1.5 * q}} width={3 * q} height={3 * q} viewBox="0 0 12 12">
            <path d="M2 2l8 8M10 2l-8 8" stroke={c.pal.suave} strokeWidth={1.6} strokeLinecap="round" />
          </svg>
        </>
      ) : null}
      {f.itens.map((it) => it.passo.papel === 'digitar' ? (
        <Campo key={it.passo.i} it={it} q={q} c={c} foco={foco === it.passo} />
      ) : (
        <React.Fragment key={it.passo.i}>
          <div style={{position: 'absolute', left: it.r.x - 0.8 * q, top: it.r.y, width: it.r.w + 1.6 * q, height: it.r.h, borderRadius: 1.4 * q, background: c.pal.cartao,
                       border: `1px solid ${c.pal.borda}`, boxSizing: 'border-box'}} />
          <Texto r={{...it.r, x: it.r.x + 2.4 * q, w: it.r.w - 14 * q}} fs={4.1 * q} cor={c.pal.texto} peso={600}>{it.passo.rotulo}</Texto>
          <Interruptor x={(it.toggle as R).x - 1.2 * q} y={(it.toggle as R).y} w={(it.toggle as R).w} h={(it.toggle as R).h}
                       p={molaReal(c.lt * c.fps, c.fps, {inicio: it.passo.t * c.fps, dur: 0.38, rebote: 0.2})} destaque={c.dest} trilho={c.pal.trilho} />
        </React.Fragment>
      ))}
      <BotaoFantasma r={f.cancelar} c={c} />
      <Botao r={f.ok} rotulo={conf?.rotulo ?? ''} c={c} press={pOk} fs={3.8 * q} />
    </>
  );
};

const Lista: React.FC<{lay: NonNullable<LayCena['lista']>; c: Ctx; novo?: Cena['novo']}> = ({lay, c, novo}) => {
  const v = c.d.v;
  const dest = c.dest;
  return (
    <>
      <div style={{position: 'absolute', left: lay.r.x, top: lay.r.y, width: lay.r.w, height: lay.r.h, borderRadius: 2 * v, background: c.pal.cartao,
                   border: `1px solid ${c.pal.borda}`, boxSizing: 'border-box'}} />
      {lay.linhas.map((l, k) => {
        const sd = semente(String(l.seed));
        const tam = Math.min(5.4 * v, l.r.h * 0.6);
        const tw = 7.4 * v, th = 4.2 * v;
        const ligadoFantasma = l.seed % 3 !== 1;
        const eNovo = !!novo && k === 0 && !l.real && c.lt >= novo.t;
        const pNovo = novo ? molaReal(c.lt * c.fps, c.fps, {inicio: novo.t * c.fps, dur: 0.5, rebote: 0.2}) : 0;
        const p = l.real ? molaReal(c.lt * c.fps, c.fps, {inicio: l.real.t * c.fps, dur: 0.38, rebote: 0.2})
          : eNovo ? molaReal(c.lt * c.fps, c.fps, {inicio: (novo as NonNullable<typeof novo>).t * c.fps + 0.12, dur: 0.38, rebote: 0.2}) : ligadoFantasma ? 1 : 0;
        return (
          <React.Fragment key={k}>
            {k > 0 ? <div style={{position: 'absolute', left: l.r.x + 2 * v, width: l.r.w - 4 * v, top: l.r.y, height: 1, background: c.pal.borda}} /> : null}
            <div style={{position: 'absolute', left: l.r.x + 2.4 * v, top: l.r.y + (l.r.h - tam) / 2, width: tam, height: tam, borderRadius: tam * 0.28,
                         background: rgba(dest, l.real ? 0.26 : 0.12), display: 'grid', placeItems: 'center'}}>
              <IconeGenerico tam={tam * 0.58} cor={c.pal.texto} semente={sd + k} />
            </div>
            {eNovo ? <div style={{position: 'absolute', left: l.r.x + 0.5, top: l.r.y + 0.5, width: l.r.w - 1, height: l.r.h - 1, borderRadius: 1.6 * v,
                                  background: rgba(dest, 0.14 * (1 - Math.min(1, pNovo) * 0.55)), boxShadow: `inset 0 0 0 1.5px ${rgba(dest, 0.5 * (1 - Math.min(1, pNovo) * 0.6))}`}} /> : null}
            {l.real || eNovo ? (
              <Texto r={{x: l.r.x + 2.4 * v + tam + 2 * v + (eNovo ? (1 - Math.min(1, pNovo)) * 3 * v : 0), y: l.r.y, w: l.r.w - tam - tw - 11 * v, h: l.r.h}} fs={4.1 * v}
                     cor={c.pal.texto}>{l.real ? l.real.rotulo : (novo as NonNullable<typeof novo>).texto}</Texto>
            ) : (
              <>
                <Esqueleto x={l.r.x + 2.4 * v + tam + 2 * v} y={l.r.y + l.r.h * 0.33} w={l.r.w * 0.3} h={v * 1.5} cor={c.pal.esqueleto} semente={sd} />
                <Esqueleto x={l.r.x + 2.4 * v + tam + 2 * v} y={l.r.y + l.r.h * 0.33 + v * 2.4} w={l.r.w * 0.2} h={v * 1.2} cor={c.pal.esqueleto} semente={sd + 3} opacidade={0.7} />
              </>
            )}
            <Interruptor x={l.r.x + l.r.w - 2.4 * v - tw} y={l.r.y + (l.r.h - th) / 2} w={tw} h={th} p={p}
                         destaque={l.real || eNovo ? dest : misturar(dest, c.pal.fundo, 0.55)} trilho={c.pal.trilho} />
          </React.Fragment>
        );
      })}
    </>
  );
};

const Inicio: React.FC<{c: Ctx}> = ({c}) => {
  const {d, pal, dest} = c;
  const v = d.v;
  const x = d.mx + d.pad, y = d.barH + 17 * v, w = d.mW - 2 * d.pad;
  const gap = 2.4 * v, cw = (w - 2 * gap) / 3;
  return (
    <>
      <div style={{position: 'absolute', left: x, top: y, width: w, height: 12 * v, borderRadius: 3 * v, background: pal.campo, border: `1px solid ${pal.bordaCampo}`,
                   boxSizing: 'border-box', boxShadow: `0 ${v * 0.6}px ${v * 2.4}px ${rgba('#000000', pal.claro ? 0.07 : 0.3)}`}}>
        <Esqueleto x={3 * v} y={5.4 * v} w={w * 0.34} h={1.7 * v} cor={pal.esqueleto} />
        <div style={{position: 'absolute', right: 2.2 * v, top: 2.4 * v, width: 7.2 * v, height: 7.2 * v, borderRadius: 7.2 * v,
                     background: `linear-gradient(145deg, ${misturar(dest, '#ffffff', 0.2)}, ${misturar(dest, '#000000', 0.18)})`, display: 'grid', placeItems: 'center'}}>
          <svg width={3.4 * v} height={3.4 * v} viewBox="0 0 12 12"><path d="M6 10V2M2.5 5.5 6 2l3.5 3.5" stroke={c.sobreDest} strokeWidth={1.8} fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </div>
      </div>
      {[0, 1, 2].map((k) => (
        <div key={k} style={{position: 'absolute', left: x + k * (cw + gap), top: y + 16 * v, width: cw, height: 22 * v, borderRadius: 2 * v, background: pal.cartao,
                             border: `1px solid ${pal.borda}`, boxSizing: 'border-box'}}>
          <div style={{position: 'absolute', left: 2.2 * v, top: 2.2 * v, width: 5.4 * v, height: 5.4 * v, borderRadius: 1.6 * v, background: rgba(dest, 0.16 + k * 0.04),
                       display: 'grid', placeItems: 'center'}}><IconeGenerico tam={3.2 * v} cor={pal.texto} semente={k * 5 + 2} /></div>
          <Esqueleto x={2.2 * v} y={11 * v} w={cw * 0.6} h={1.7 * v} cor={pal.esqueleto} semente={k + 11} />
          <Esqueleto x={2.2 * v} y={14.6 * v} w={cw * 0.8} h={1.3 * v} cor={pal.esqueleto} semente={k + 21} opacidade={0.7} />
          <Esqueleto x={2.2 * v} y={17.4 * v} w={cw * 0.5} h={1.3 * v} cor={pal.esqueleto} semente={k + 31} opacidade={0.7} />
        </div>
      ))}
    </>
  );
};

const Tela: React.FC<{cena: Cena; lay: LayCena; c: Ctx; app: string}> = ({cena, lay, c, app}) => {
  const {d, lt} = c;
  const v = d.v;
  const titulo = cena.tipo === 'inicio' ? app : cena.titulo;
  const botao = cena.botoes.find((b) => b.t >= lt - 0.4) ?? cena.botoes[cena.botoes.length - 1];
  const bw = lay.botao ? lay.botao.w : 0;
  const maxT = d.mW - 2 * d.pad - bw - 2 * v;
  const fs = Math.min(7.4 * v, maxT / Math.max(1, titulo.length * 0.6));
  return (
    <>
      <Texto r={{x: d.mx + d.pad, y: d.barH + 4.2 * v, w: maxT, h: 8 * v}} fs={fs} cor={c.pal.texto} peso={780}>{titulo}</Texto>
      <Esqueleto x={d.mx + d.pad} y={d.barH + 13 * v} w={d.mW * 0.3} h={1.5 * v} cor={c.pal.esqueleto} semente={cena.id + 4} />
      {lay.botao && botao ? <Botao r={lay.botao} rotulo={botao.rotulo} c={c} press={pressao(c, botao)} fs={3.7 * v} mais /> : null}
      {lay.lista ? <Lista lay={lay.lista} c={c} novo={cena.novo} /> : null}
      {lay.form ? (
        <>
          <div style={{position: 'absolute', left: lay.form.box.x, top: lay.form.box.y, width: lay.form.box.w, height: lay.form.box.h, borderRadius: 2.2 * v * lay.form.ks,
                       background: c.pal.cartao, border: `1px solid ${c.pal.borda}`, boxSizing: 'border-box'}} />
          <Formulario f={lay.form} c={c} cena={cena} />
        </>
      ) : null}
      {!lay.lista && !lay.form ? <Inicio c={c} /> : null}
    </>
  );
};

const Dialogo: React.FC<{cena: Cena; lay: LayCena; c: Ctx}> = ({cena, lay, c}) => {
  const {lt, fps, d} = c;
  const f = lay.form as Form;
  const ini = cena.t0 + 0.1;
  const entra = molaReal(lt * fps, fps, {inicio: ini * fps, dur: 0.5, rebote: 0.16});
  const sai = Number.isFinite(cena.fim) ? abrindo(lt * fps, fps, 0.22, cena.fim * fps) : 0;
  const op = Math.min(1, entra * 1.8) * (1 - sai);
  const esc = (0.945 + 0.055 * entra) * (1 - 0.04 * sai);
  if (op < 0.002) return null;
  const centroX = f.box.x + f.box.w / 2, centroY = f.box.y + f.box.h / 2;
  return (
    <>
      <div style={{position: 'absolute', left: 0, top: d.barH, right: 0, bottom: 0, background: rgba(c.pal.claro ? '#0b0d14' : '#000000', 0.38 * op)}} />
      <div style={{position: 'absolute', left: 0, top: 0, width: d.wW, height: d.wH, opacity: op, transformOrigin: `${centroX}px ${centroY}px`,
                   transform: `translateY(${(1 - Math.min(1, entra)) * 2 * d.v}px) scale(${esc})`}}>
        <div style={{position: 'absolute', left: f.box.x, top: f.box.y, width: f.box.w, height: f.box.h, borderRadius: 2.4 * d.v * f.ks, background: c.pal.fundo,
                     border: `1px solid ${c.pal.borda}`, boxSizing: 'border-box', boxShadow: sombra(d.v * 6, '000000')}} />
        <Formulario f={f} c={c} cena={cena} titulo={cena.titulo} />
      </div>
    </>
  );
};

/** Intensidade da ação (0..1): o zoom da câmera cresce enquanto algo está acontecendo. */
const acao = (pts: Ponto[], s: number) => {
  let a = 0.15;
  pts.forEach((p) => {
    const dur = p.passo.papel === 'digitar' ? Math.max(0.5, p.passo.texto.length / 15) + 0.5 : 0.9;
    if (s >= p.t - 0.35 && s <= p.t + dur) a = 1;
  });
  return a;
};

export const AppPassos: React.FC<ModeloProps<BatidaDe<'app_passos'>>> = ({b, lt, fps, W, H, tema}) => {
  const plano = React.useMemo(() => montarPlano(b.passos), [b.passos]);
  const d = React.useMemo(() => desenhar(plano, W, H), [plano, W, H]);
  const pts = React.useMemo(() => pontosDoCursor(plano, d), [plano, d]);
  const pal = paletaJanela(tema);
  const v = d.v;
  const dest = tema.destaque;
  const c: Ctx = {lt, fps, d, plano, pts, pal, tema, dest, sobreDest: contraste(dest)};

  // câmera: média do cursor e da intensidade nos últimos ~0.6 s = movimento suave, com leve atraso (sem tremor)
  let fx = 0, fy = 0, fa = 0;
  const N = 9;
  for (let k = 0; k < N; k++) {
    const s = lt - k * 0.07;
    const p = posCursor(pts, d.cursorIni, s, v);
    fx += p.x / N; fy += p.y / N; fa += acao(pts, s) / N;
  }
  // o zoom cresce em direção ao ponto de ação (origem da escala perto do cursor) e nunca passa de ~5 %: a janela não é cortada
  const zoom = 1.012 + 0.05 * fa;
  const ox = d.wW / 2 + (fx - d.wW / 2) * 0.6;
  const oy = d.wH / 2 + (fy - d.wH / 2) * 0.6;
  const ry = ((fx - d.wW / 2) / d.wW) * 2.2;
  const rx = -((fy - d.wH / 2) / d.wH) * 1.6;

  const abre = molaReal(lt * fps, fps, {inicio: plano.tAbrir * fps, dur: 0.62, rebote: 0.14});
  const cur = posCursor(pts, d.cursorIni, lt, v);
  const curOp = abrindo(lt * fps, fps, 0.25, (plano.tAbrir + 0.3) * fps);
  const clique = pts.find((p) => lt >= p.t && lt < p.t + 0.16);
  const press = clique ? 1 - 0.2 * Math.sin((Math.PI * (lt - clique.t)) / 0.16) : 1;
  const corOnda = misturar(dest, pal.claro ? '#000000' : '#ffffff', 0.18);
  const letra = (b.app.trim()[0] ?? 'A').toUpperCase();

  // item de menu selecionado e sua transição (último clique de menu já realizado)
  const cliquesMenu = plano.passos.filter((p) => p.papel === 'menu' && p.t <= lt);
  const ultimo = cliquesMenu[cliquesMenu.length - 1];
  const barra = d.barH;
  const fsMenu = Math.max(2.6 * v, Math.min(4.1 * v, ...d.menu.filter((m) => m.real).map((m) => (d.sbW - 4.4 * v - 3.9 * v - 5 * v) / Math.max(1, m.rotulo.length * 0.56))));

  return (
    <div style={{position: 'absolute', inset: 0, fontFamily: tema.fonteCorpo, perspective: 2200}}>
      <div style={{position: 'absolute', left: d.esq, top: d.topo, width: d.wW, height: d.wH, opacity: Math.min(1, abre * 1.7),
                   transformOrigin: `${ox}px ${oy}px`,
                   transform: `translateY(${(1 - Math.min(1, abre)) * 5 * v}px) scale(${(0.9 + 0.1 * abre) * zoom}) rotateY(${ry}deg) rotateX(${rx}deg)`}}>
        {/* corpo da janela */}
        <div style={{position: 'absolute', inset: 0, borderRadius: 2.4 * v, overflow: 'hidden', background: pal.fundo,
                     boxShadow: `${sombra(v * 9)}, 0 0 0 1px ${pal.claro ? 'rgba(0,0,0,0.10)' : 'rgba(255,255,255,0.10)'}`}}>
          {/* barra de título */}
          <div style={{position: 'absolute', left: 0, top: 0, width: d.wW, height: barra, background: pal.lateral, borderBottom: `1px solid ${pal.borda}`}}>
            {['#ff5f57', '#febc2e', '#28c840'].map((cor, k) => (
              <div key={k} style={{position: 'absolute', left: 2.6 * v + k * 3.3 * v, top: barra / 2 - 0.95 * v, width: 1.9 * v, height: 1.9 * v, borderRadius: 2 * v, background: cor,
                                   boxShadow: 'inset 0 0 0 1px rgba(0,0,0,0.12)'}} />
            ))}
            <div style={{position: 'absolute', left: 0, right: 0, top: 0, height: barra, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 1.4 * v}}>
              <Monograma tam={3.6 * v} letra={letra} destaque={dest} texto={c.sobreDest} />
              <span style={{fontSize: 3.5 * v, fontWeight: 650, color: pal.suave, letterSpacing: -0.02 * v}}>{b.app}</span>
            </div>
          </div>
          {/* lateral */}
          <div style={{position: 'absolute', left: 0, top: barra, width: d.sbW, bottom: 0, background: pal.lateral, borderRight: `1px solid ${pal.borda}`}} />
          {d.menu.map((m, k) => {
            const sd = m.real ? semente(m.rotulo) : m.seed * 13 + 5;
            const cliq = cliquesMenu.filter((p) => p.rotulo.toLowerCase() === m.rotulo.toLowerCase());
            const ultimoDele = cliq[cliq.length - 1];
            const atual = !!(m.real && ultimo && ultimo.rotulo.toLowerCase() === m.rotulo.toLowerCase());
            const sel = m.real && ultimoDele ? (atual ? abrindo(lt * fps, fps, 0.28, ultimoDele.t * fps) : 1 - abrindo(lt * fps, fps, 0.25, ultimo.t * fps)) : 0;
            const sobre = m.real ? Math.max(0, 1 - Math.abs(cur.y - (m.r.y + m.r.h / 2)) / (m.r.h * 0.62)) * (cur.x < d.sbW ? 1 : 0) : 0;
            const pr = m.real && ultimoDele ? pressao(c, ultimoDele) : 0;
            const icone = 3.9 * v;
            return (
              <div key={k} style={{position: 'absolute', left: m.r.x, top: m.r.y, width: m.r.w, height: m.r.h, borderRadius: 1.5 * v, boxSizing: 'border-box',
                                   background: sel > 0.01 ? rgba(dest, 0.24 * sel) : rgba(pal.texto, 0.07 * sobre),
                                   boxShadow: sel > 0.01 ? `inset 0 0 0 1px ${rgba(dest, 0.55 * sel)}` : undefined, transform: `scale(${1 - 0.03 * pr})`}}>
                <div style={{position: 'absolute', left: 1.8 * v, top: (m.r.h - icone) / 2, opacity: m.real ? 0.85 : 0.5}}>
                  {m.real ? <IconeGenerico tam={icone} cor={pal.texto} semente={sd} />
                    : <div style={{width: icone, height: icone, borderRadius: icone * 0.3, background: pal.fraco}} />}
                </div>
                {m.real ? (
                  <Texto r={{x: 1.8 * v + icone + 1.6 * v, y: 0, w: m.r.w - icone - 4.6 * v, h: m.r.h}}
                         fs={fsMenu}
                         cor={pal.texto} peso={sel > 0.5 ? 700 : 560}>{m.rotulo}</Texto>
                ) : <Esqueleto x={1.8 * v + icone + 1.6 * v} y={m.r.h / 2 - 0.8 * v} w={m.r.w * 0.5} h={1.6 * v} cor={pal.fraco} semente={sd} />}
              </div>
            );
          })}
          {/* perfil no pé da lateral */}
          <div style={{position: 'absolute', left: 3 * v, top: d.wH - 7.6 * v, width: 4.6 * v, height: 4.6 * v, borderRadius: 5 * v, background: pal.fraco}} />
          <Esqueleto x={9 * v} y={d.wH - 6.2 * v} w={d.sbW * 0.4} h={1.5 * v} cor={pal.fraco} semente={2} />
          <Esqueleto x={9 * v} y={d.wH - 3.8 * v} w={d.sbW * 0.28} h={1.2 * v} cor={pal.esqueleto} semente={5} />

          {/* telas com transição suave */}
          {plano.cenas.filter((s) => s.tipo !== 'dialogo').map((s) => {
            const entra = s.id === 0 ? 1 : abrindo(lt * fps, fps, 0.34, (s.t0 + 0.1) * fps);
            const sai = Number.isFinite(s.fim) ? abrindo(lt * fps, fps, 0.26, (s.fim - 0.02) * fps) : 0;
            const op = entra * (1 - sai);
            if (op < 0.003) return null;
            return (
              <div key={s.id} style={{position: 'absolute', inset: 0, opacity: op, transform: `translateX(${(1 - entra) * 3.2 * v - sai * 2 * v}px)`}}>
                <Tela cena={s} lay={d.cenas[s.id]} c={c} app={b.app} />
              </div>
            );
          })}
          {plano.cenas.filter((s) => s.tipo === 'dialogo').map((s) => (
            lt >= s.t0 ? <Dialogo key={s.id} cena={s} lay={d.cenas[s.id]} c={c} /> : null
          ))}
        </div>
        {/* cursor e ondulações (por cima de tudo, na mesma câmera da janela) */}
        {pts.map((p, k) => <Ondulacao key={k} x={p.x} y={p.y} idade={lt - p.t} raio={5.6 * v} cor={corOnda} />)}
        <Seta x={cur.x} y={cur.y} tam={5.6 * v} escala={press} opacidade={curOp} />
      </div>
    </div>
  );
};
