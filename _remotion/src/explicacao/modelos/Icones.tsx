import React from 'react';
import {abrindo, molaReal, rgba} from '../../comum';
import type {BatidaDe, ModeloProps, Tema} from '../tipos';
import {AppIcone, SQUIRCLE} from './icones/AppIcone';
import {dispGrade, dispOrbita, type Slot} from './icones/layout';
import {definirMarca} from './icones/marcas';

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/** Anel de squircle que se expande e some: o "ping" de quando o ícone chega e a onda de pulso do hub. */
const Onda: React.FC<{s: number; p: number; cor: string; forca: number; largura?: number}> = ({s, p, cor, forca, largura = 2.2}) => (
  <svg width={s} height={s} viewBox="0 0 100 100" style={{position: 'absolute', inset: 0, overflow: 'visible', pointerEvents: 'none',
       opacity: forca * (1 - p) * clamp01(p * 12), transform: `scale(${1 + p * 0.55})`}}>
    <path d={SQUIRCLE} fill="none" stroke={cor} strokeWidth={largura} />
  </svg>
);

interface ItemProps {
  marca: string; rotulo: string; i: number; lt: number; tIni: number; fps: number;
  slot: Slot; s: number; rotuloPx: number; tema: Tema; orbita: boolean; uid: string;
}

/** Um ícone: entra na palavra com mola (leve rebote), inclinação 3D e rotação que assentam; ping de chegada,
 *  varredura de brilho, flutuação suave depois; o rótulo sobe logo atrás. */
const Item: React.FC<ItemProps> = ({marca, rotulo, i, lt, tIni, fps, slot, s, rotuloPx, tema, orbita, uid}) => {
  const tt = lt - tIni;
  if (tt < 0) return null;
  const def = definirMarca(marca);
  const f = tt * fps;
  const e = molaReal(f, fps, {dur: 0.62, rebote: 0.34});
  const lado = i % 2 === 0 ? 1 : -1;
  const vive = clamp01(tt / 0.7);                                           // a flutuação só entra depois do assentamento
  const flut = Math.sin(lt * 1.9 + i * 1.7) * s * 0.022 * vive;
  const incl = Math.sin(lt * 1.1 + i * 2.1) * 2.4 * vive;
  const perto = orbita ? 0.93 + 0.14 * slot.prof : 1;                       // quem está mais "à frente" na órbita é maior
  const esc = (0.38 + 0.62 * e) * perto;
  const pingP = clamp01((tt - 0.2) / 0.6);
  const brilhoP = clamp01((tt - 0.45) / 0.7);
  const rotuloP = abrindo(f, fps, 0.4, Math.round(0.16 * fps));
  const nome = (rotulo || def.nome).trim();
  const halo = clamp01(1 - tt / 0.8);
  return (
    <div style={{position: 'absolute', left: slot.x - s / 2, top: slot.y - s / 2, width: s, height: s,
                 zIndex: Math.round(slot.prof * 10) + 2}}>
      {/* luz da marca que estoura na chegada */}
      <div style={{position: 'absolute', left: -s * 0.5, top: -s * 0.5, width: s * 2, height: s * 2, borderRadius: '50%',
                   background: `radial-gradient(circle, ${rgba(def.base, tema.claro ? 0.30 : 0.42)} 0%, transparent 62%)`,
                   opacity: halo * halo}} />
      <div style={{position: 'absolute', inset: 0, opacity: clamp01(tt / 0.1), perspective: s * 5,
                   transform: `translateY(${(1 - e) * s * 0.3 + flut}px)`}}>
        <div style={{position: 'absolute', inset: 0, transformStyle: 'preserve-3d',
                     transform: `scale(${esc}) rotateX(${(1 - e) * 26 + incl * 0.6}deg) rotateY(${(1 - e) * 20 * lado + incl}deg) rotateZ(${(1 - e) * 14 * -lado}deg)`}}>
          <Onda s={s} p={pingP} cor={rgba(def.topo, 0.9)} forca={0.55} largura={1.1} />
          <AppIcone marca={marca} tamanho={s} uid={uid} tema={tema} brilho={brilhoP > 0 && brilhoP < 1 ? brilhoP : null} />
        </div>
      </div>
      <div style={{position: 'absolute', left: '50%', top: s * 1.1, transform: `translate(-50%, ${(1 - rotuloP) * s * 0.12}px)`,
                   opacity: rotuloP, fontFamily: tema.fonteCorpo, fontWeight: 600, fontSize: rotuloPx, lineHeight: 1.1,
                   letterSpacing: -0.2, whiteSpace: 'nowrap', color: tema.texto,
                   textShadow: tema.claro ? '0 1px 0 rgba(255,255,255,.6)' : '0 2px 10px rgba(0,0,0,.55)'}}>
        {nome}
      </div>
    </div>
  );
};

/** Marcas/ferramentas que entram uma a uma na palavra dita (ref01: "todas as redes"). `grade` arruma em colunas;
 *  `orbita` põe os ícones numa elipse (com profundidade) ao redor de um hub opcional, ligados por linhas que se
 *  desenham até cada um. Ícones de aplicativo com acabamento realista; marca desconhecida vira monograma. */
export const Icones: React.FC<ModeloProps<BatidaDe<'icones'>>> = ({b, lt, fps, W, H, u, tema}) => {
  const n = b.itens.length;
  const orbita = b.arranjo === 'orbita';
  const comHub = orbita && !!b.centro;
  const d = orbita ? dispOrbita(n, W, H, comHub) : dispGrade(n, W, H);
  const tIni = (t: number) => Math.max(0, t - b.t);
  const hubE = molaReal(lt * fps, fps, {dur: 0.7, rebote: 0.28});
  const hubDef = b.centro ? definirMarca(b.centro.marca) : null;
  const hubNome = b.centro ? (b.centro.rotulo || hubDef?.nome || '').trim() : '';
  const anelP = abrindo(lt * fps, fps, 0.9, 0);
  const ordem = b.itens.map((_, i) => i).sort((p, q) => d.slots[p].prof - d.slots[q].prof);
  const hubBrilho = clamp01((lt - 0.4) / 0.8);

  return (
    <div style={{position: 'absolute', inset: 0}}>
      {d.anel ? (
        <svg width={W} height={H} style={{position: 'absolute', inset: 0}}>
          {!d.hub ? (
            <>
              <defs>
                <radialGradient id="nucleo"><stop offset="0" stopColor={tema.destaque} stopOpacity={tema.claro ? 0.2 : 0.3} />
                  <stop offset="1" stopColor={tema.destaque} stopOpacity={0} /></radialGradient>
              </defs>
              <ellipse cx={d.anel.cx} cy={d.anel.cy} rx={d.anel.rx * 0.8} ry={d.anel.ry * 1.1} fill="url(#nucleo)" opacity={anelP} />
            </>
          ) : null}
          <ellipse cx={d.anel.cx} cy={d.anel.cy} rx={d.anel.rx} ry={d.anel.ry} fill="none" stroke={rgba(tema.texto, tema.claro ? 0.14 : 0.2)}
                   strokeWidth={Math.max(2, u * 0.32)} strokeDasharray={`${u * 0.9} ${u * 1.6}`} strokeLinecap="round"
                   style={{opacity: anelP}} />
          {d.hub ? b.itens.map((it, i) => {
            const sl = d.slots[i];
            const p = abrindo((lt - tIni(it.t)) * fps, fps, 0.55, 0);
            if (lt < tIni(it.t) || p <= 0) return null;
            const gid = `lin-${i}`;
            const fase = (lt * 0.5 + i * 0.37) % 1;
            const px = d.hub!.x + (sl.x - d.hub!.x) * fase, py = d.hub!.y + (sl.y - d.hub!.y) * fase;
            return (
              <g key={i}>
                <defs>
                  <linearGradient id={gid} gradientUnits="userSpaceOnUse" x1={d.hub!.x} y1={d.hub!.y} x2={sl.x} y2={sl.y}>
                    <stop offset="0" stopColor={tema.destaque} stopOpacity={0.75} />
                    <stop offset="1" stopColor={tema.destaque} stopOpacity={0.22} />
                  </linearGradient>
                </defs>
                <line x1={d.hub!.x} y1={d.hub!.y} x2={sl.x} y2={sl.y} stroke={`url(#${gid})`} strokeWidth={Math.max(2.5, u * 0.5)}
                      strokeLinecap="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - p} />
                {p >= 0.999 ? <circle cx={px} cy={py} r={Math.max(3, u * 0.7)} fill={tema.claro ? tema.destaque : '#fff'}
                                      opacity={Math.sin(fase * Math.PI) * 0.9}
                                      style={{filter: `drop-shadow(0 0 ${u * 0.9}px ${tema.destaque})`}} /> : null}
              </g>
            );
          }) : null}
        </svg>
      ) : null}

      {d.hub && b.centro && hubDef ? (
        <div style={{position: 'absolute', left: d.hub.x - d.hub.s / 2, top: d.hub.y - d.hub.s / 2, width: d.hub.s, height: d.hub.s, zIndex: 1,
                     opacity: clamp01(hubE * 2), transform: `scale(${0.5 + 0.5 * hubE})`}}>
          <div style={{position: 'absolute', left: -d.hub.s * 0.9, top: -d.hub.s * 0.9, width: d.hub.s * 2.8, height: d.hub.s * 2.8, borderRadius: '50%',
                       background: `radial-gradient(circle, ${rgba(tema.destaque, tema.claro ? 0.22 : 0.34)} 0%, transparent 62%)`}} />
          {[0, 0.5].map((k) => <Onda key={k} s={d.hub!.s} p={(lt * 0.4 + k) % 1} cor={rgba(tema.destaque, 0.9)} forca={0.4} largura={1.3} />)}
          <div style={{transform: `translateY(${Math.sin(lt * 1.5) * d.hub.s * 0.015}px)`}}>
            <AppIcone marca={b.centro.marca} tamanho={d.hub.s} uid="hub" tema={tema} brilho={hubBrilho < 1 ? hubBrilho : null} />
          </div>
          {hubNome ? (
            <div style={{position: 'absolute', left: '50%', top: d.hub.s * 1.07, transform: 'translateX(-50%)', whiteSpace: 'nowrap',
                         padding: `${d.rotuloPx * 0.28}px ${d.rotuloPx * 0.8}px`, borderRadius: d.rotuloPx * 2, fontFamily: tema.fonteCorpo,
                         fontWeight: 700, fontSize: d.rotuloPx * 1.05, color: tema.texto, letterSpacing: -0.2,
                         background: tema.claro ? 'rgba(255,255,255,0.82)' : 'rgba(255,255,255,0.10)',
                         border: `1px solid ${tema.borda}`, backdropFilter: 'blur(10px)',
                         boxShadow: tema.claro ? '0 4px 14px rgba(16,24,48,.14)' : '0 4px 16px rgba(0,0,0,.4)'}}>
              {hubNome}
            </div>
          ) : null}
        </div>
      ) : null}

      {ordem.map((i) => (
        <Item key={i} marca={b.itens[i].marca} rotulo={b.itens[i].rotulo} i={i} lt={lt} tIni={tIni(b.itens[i].t)} fps={fps}
              slot={d.slots[i]} s={d.s} rotuloPx={d.rotuloPx} tema={tema} orbita={orbita} uid={`ic${i}`} />
      ))}
    </div>
  );
};
