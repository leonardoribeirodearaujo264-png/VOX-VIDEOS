// Icones em SVG inline: sem dependencia externa e sem fonte de icones para
// carregar. Todos herdam currentColor.
const I = ({ children, t = 18, ...r }) => (
  <svg width={t} height={t} viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
    strokeLinejoin="round" {...r}>{children}</svg>
);

export const Play = (p) => <I {...p}><polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none" /></I>;
export const Pause = (p) => <I {...p}><rect x="6" y="5" width="4" height="14" fill="currentColor" stroke="none" /><rect x="14" y="5" width="4" height="14" fill="currentColor" stroke="none" /></I>;
export const Inicio = (p) => <I {...p}><polygon points="19 5 10 12 19 19" fill="currentColor" stroke="none" /><rect x="5" y="5" width="2.5" height="14" fill="currentColor" stroke="none" /></I>;
export const Fim = (p) => <I {...p}><polygon points="5 5 14 12 5 19" fill="currentColor" stroke="none" /><rect x="16.5" y="5" width="2.5" height="14" fill="currentColor" stroke="none" /></I>;
export const Antes = (p) => <I {...p}><polyline points="15 18 9 12 15 6" /></I>;
export const Depois = (p) => <I {...p}><polyline points="9 18 15 12 9 6" /></I>;
export const Baixo = (p) => <I {...p}><polyline points="6 9 12 15 18 9" /></I>;
export const Tesoura = (p) => <I {...p}><circle cx="6" cy="6" r="2.6" /><circle cx="6" cy="18" r="2.6" /><line x1="20" y1="4" x2="8.1" y2="15.9" /><line x1="14.5" y1="14.5" x2="20" y2="20" /><line x1="8.1" y1="8.1" x2="12" y2="12" /></I>;
export const Lixeira = (p) => <I {...p}><polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></I>;
export const Mais = (p) => <I {...p}><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></I>;
export const Menos = (p) => <I {...p}><line x1="5" y1="12" x2="19" y2="12" /></I>;
export const Salvar = (p) => <I {...p}><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><polyline points="17 21 17 13 7 13 7 21" /><polyline points="7 3 7 8 15 8" /></I>;
export const Exportar = (p) => <I {...p}><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" /></I>;
export const Faisca = (p) => <I {...p}><path d="M12 2l2.2 6.3L20.5 10l-5.4 3.4L16.4 20 12 16.3 7.6 20l1.3-6.6L3.5 10l6.3-1.7z" /></I>;
export const Desfazer = (p) => <I {...p}><polyline points="9 14 4 9 9 4" /><path d="M20 20v-5a6 6 0 0 0-6-6H4" /></I>;
export const Refazer = (p) => <I {...p}><polyline points="15 14 20 9 15 4" /><path d="M4 20v-5a6 6 0 0 1 6-6h10" /></I>;
export const Filme = (p) => <I {...p}><rect x="2.5" y="4" width="19" height="16" rx="2" /><line x1="7" y1="4" x2="7" y2="20" /><line x1="17" y1="4" x2="17" y2="20" /><line x1="2.5" y1="12" x2="21.5" y2="12" /></I>;
export const Onda = (p) => <I {...p}><line x1="4" y1="10" x2="4" y2="14" /><line x1="8" y1="6" x2="8" y2="18" /><line x1="12" y1="9" x2="12" y2="15" /><line x1="16" y1="4" x2="16" y2="20" /><line x1="20" y1="10" x2="20" y2="14" /></I>;
export const Texto = (p) => <I {...p}><polyline points="4 7 4 4 20 4 20 7" /><line x1="12" y1="4" x2="12" y2="20" /><line x1="9" y1="20" x2="15" y2="20" /></I>;
export const Olho = (p) => <I {...p}><path d="M1.6 12S5.2 5 12 5s10.4 7 10.4 7-3.6 7-10.4 7S1.6 12 1.6 12z" /><circle cx="12" cy="12" r="3" /></I>;
export const Grade = (p) => <I {...p}><rect x="3" y="3" width="18" height="18" rx="2" /><line x1="9" y1="3" x2="9" y2="21" /><line x1="15" y1="3" x2="15" y2="21" /><line x1="3" y1="9" x2="21" y2="9" /><line x1="3" y1="15" x2="21" y2="15" /></I>;
export const Alvo = (p) => <I {...p}><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="4" /><line x1="12" y1="1" x2="12" y2="5" /><line x1="12" y1="19" x2="12" y2="23" /><line x1="1" y1="12" x2="5" y2="12" /><line x1="19" y1="12" x2="23" y2="12" /></I>;
export const Centralizar = (p) => <I {...p}><line x1="12" y1="3" x2="12" y2="21" strokeDasharray="3 3" /><rect x="6" y="9" width="12" height="6" rx="1.5" /></I>;
export const Upload = (p) => <I {...p}><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 8 12 3 17 8" /><line x1="12" y1="3" x2="12" y2="15" /></I>;
export const Pasta = (p) => <I {...p}><path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></I>;
export const Ok = (p) => <I {...p}><polyline points="4 12.5 9.5 18 20 6" /></I>;
export const Erro = (p) => <I {...p}><circle cx="12" cy="12" r="9" /><line x1="12" y1="7.5" x2="12" y2="13" /><line x1="12" y1="16.5" x2="12" y2="16.6" /></I>;
export const Fechar = (p) => <I {...p}><line x1="6" y1="6" x2="18" y2="18" /><line x1="18" y1="6" x2="6" y2="18" /></I>;
export const Engrenagem = (p) => <I {...p}><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 1.56V21a2 2 0 1 1-4 0v-.09A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.56-1H3a2 2 0 1 1 0-4h.09A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.56V3a2 2 0 1 1 4 0v.09A1.7 1.7 0 0 0 15 4.6a1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.7 1.7 0 0 0 19.4 9v.09A1.7 1.7 0 0 0 21 10h.09a2 2 0 1 1 0 4H21a1.7 1.7 0 0 0-1.56 1z" /></I>;
export const Camada = (p) => <I {...p}><polygon points="12 2 22 8 12 14 2 8" /><polyline points="2 16 12 22 22 16" /></I>;
export const Marca = (p) => <I {...p}><rect x="3" y="3" width="18" height="18" rx="4" /><circle cx="12" cy="12" r="3.6" /><circle cx="17" cy="7" r="1.1" fill="currentColor" /></I>;
export const Busca = (p) => <I {...p}><circle cx="11" cy="11" r="7" /><line x1="16.2" y1="16.2" x2="21" y2="21" /></I>;

// ---- redesenho (12/10/2026): trilho de bibliotecas, timeline e inicio ----
export const Midia = (p) => <I {...p}><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 15 5-5 4 4 3-3 6 6" /><circle cx="8.5" cy="9" r="1.5" /></I>;
export const Motion = (p) => <I {...p}><path d="M5 4l14 8-14 8z" /><path d="M3 12h2M19 12h2" /></I>;
export const Cartao = (p) => <I {...p}><rect x="3" y="4" width="18" height="16" rx="2" /><line x1="7" y1="9" x2="17" y2="9" /><line x1="7" y1="13" x2="13" y2="13" /></I>;
export const Legenda = (p) => <I {...p}><rect x="3" y="14" width="18" height="6" rx="1" /><line x1="6" y1="17" x2="14" y2="17" /><line x1="16" y1="17" x2="18" y2="17" /></I>;
export const Audio = (p) => <I {...p}><path d="M4 10v4h3l5 4V6L7 10H4z" /><path d="M16 9a4 4 0 0 1 0 6" /><path d="M18.5 6.5a7.5 7.5 0 0 1 0 11" /></I>;
export const Fundo = (p) => <I {...p}><rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="9" cy="9" r="2" /><path d="m21 15-5-5-9 9" /></I>;
export const Modelos = (p) => <I {...p}><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></I>;
export const Cadeado = (p) => <I {...p}><rect x="4" y="10" width="16" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></I>;
export const CadeadoAberto = (p) => <I {...p}><rect x="4" y="10" width="16" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 7.5-2" /></I>;
export const Mudo = (p) => <I {...p}><path d="M4 10v4h3l5 4V6L7 10H4z" /><line x1="16" y1="9" x2="22" y2="15" /><line x1="22" y1="9" x2="16" y2="15" /></I>;
export const OlhoFechado = (p) => <I {...p}><path d="M3 3l18 18" /><path d="M10.6 10.6a3 3 0 0 0 4.2 4.2" /><path d="M9.9 5.2A10.3 10.3 0 0 1 12 5c6.8 0 10.4 7 10.4 7a17 17 0 0 1-3.2 4.2M6.4 6.4A17.6 17.6 0 0 0 1.6 12s3.6 7 10.4 7a10 10 0 0 0 5.6-1.7" /></I>;
export const Casa = (p) => <I {...p}><path d="M3 11l9-7 9 7" /><path d="M5 10v10h14V10" /><path d="M10 20v-6h4v6" /></I>;
export const Duplicar = (p) => <I {...p}><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" /></I>;
export const Lapis = (p) => <I {...p}><path d="M4 20h4l10.5-10.5a2 2 0 0 0 0-2.8l-1.2-1.2a2 2 0 0 0-2.8 0L4 16z" /></I>;
export const Dividir = (p) => <I {...p}><rect x="3" y="7" width="18" height="10" rx="2" /><line x1="12" y1="4" x2="12" y2="20" /></I>;
export const Setas = (p) => <I {...p}><path d="M5 9l-3 3 3 3M19 9l3 3-3 3M9 5l3-3 3 3M9 19l3 3 3-3M2 12h20M12 2v20" /></I>;
