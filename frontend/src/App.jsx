import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { acompanhar, api } from "./api.js";
import { registrarAviso } from "./avisos.js";
import AvisoPreparando from "./componentes/AvisoPreparando.jsx";
import * as Ic from "./icones.jsx";
import { Botao, IconeBotao, Interruptor, Linha, Secao, Selecao,
  Slider, Vazio } from "./ui.jsx";
import Preview, { TAM_MOTION } from "./componentes/Preview.jsx";
import { caixaLegenda as caixaLegendaCamada, presetDaCaixa } from "./legenda.js";
import Timeline from "./componentes/Timeline.jsx";
import Galeria from "./componentes/Galeria.jsx";
import GaleriaModelos from "./componentes/GaleriaModelos.jsx";
import EditorLegenda from "./componentes/EditorLegenda.jsx";
import Transcricao from "./componentes/Transcricao.jsx";
import BarraEtapas from "./componentes/BarraEtapas.jsx";
import TresVersoes from "./componentes/TresVersoes.jsx";
import CaixaPrompt from "./componentes/CaixaPrompt.jsx";
import Divisor from "./componentes/Divisor.jsx";
import Comparador from "./componentes/Comparador.jsx";
import PainelFundo from "./componentes/PainelFundo.jsx";
import PainelMarca from "./componentes/PainelMarca.jsx";
import PainelElementos from "./componentes/PainelElementos.jsx";
import PainelAudio from "./componentes/PainelAudio.jsx";
import EdicaoIA from "./componentes/EdicaoIA.jsx";
import PrimeiraAbertura from "./componentes/PrimeiraAbertura.jsx";
import BloqueioRemotion from "./componentes/BloqueioRemotion.jsx";
import PainelConfig from "./componentes/PainelConfig.jsx";
import AtivarVox, { precisaAtivar } from "./componentes/AtivarVox.jsx";
import TelaInicio from "./componentes/TelaInicio.jsx";
import Trilho, { BIBLIOTECAS } from "./componentes/Trilho.jsx";
import BibliotecaMotion, { useCatalogoMotion } from "./componentes/BibliotecaMotion.jsx";
import GavetaIA from "./componentes/GavetaIA.jsx";
import { BarraModoMao, BarraVersoes, PlayerVersao, TimelineVersao, prepararModoMao, sairDoModoMao } from "./componentes/VersaoIA.jsx";
import PainelPropriedades from "./componentes/PainelPropriedades.jsx";
import Apresentacao from "./componentes/Apresentacao.jsx";
import DialogoParte from "./componentes/DialogoParte.jsx";
import { exportarPartes, foiCancelada } from "./loteDePartes.js";
import { avisoDosSelos, proximaConsulta } from "./previaDosSelos.js";
import { partesDaSerie } from "./serie.js";
import { resumirProjeto } from "./resumoProjeto.js";
import { caixaLegenda, encaixar as encaixarCamada, uniao as uniaoRosto } from "./arranjo.js";
import { ModalExportar, ModalProgresso, escolherExportacao } from "./componentes/ModalExportar.jsx";
import { AvisoProjetoAntigo } from "./componentes/AvisoProjetoAntigo.jsx";
import * as Cortes from "./cortes.js";
import { FUNDO_PADRAO } from "./composicao.js";


/** O foco esta num lugar onde a pessoa ESCREVE?
 *
 *  Atalho de tecla solta (Espaco, s, Delete, setas) nao pode disparar
 *  enquanto alguem digita: no chat, um paragrafo comum tem dezenas de
 *  espacos e varios "s", e cada um viraria play/pause e divisao da
 *  timeline.
 *
 *  Olhar so `tagName` nao basta por dois motivos:
 *
 *  - campo `contenteditable` nao e INPUT nem TEXTAREA, e dentro dele o
 *    alvo costuma ser um <span> ou <div> filho -- `isContentEditable`
 *    responde por toda a arvore editavel de uma vez;
 *  - dentro de shadow DOM `e.target` vem reescrito para o host, entao o
 *    campo de verdade so aparece em `composedPath()[0]`.
 *
 *  `isComposing` cobre o teclado de IME (japones, chines, coreano), onde
 *  a tecla pertence a composicao e nao ao aplicativo.
 */
/** Os campos que sao do SERVIDOR, e nao da edicao.
 *
 *  Mesma lista que `gravar` tira antes de mandar o PATCH, mais `proxy`:
 *  sao coisas que o backend calcula (o que o video e, que etapas ja
 *  rodaram, em que resolucao a copia de edicao saiu). Nenhuma delas
 *  pertence ao passo de edicao, entao nenhuma delas volta no tempo.
 *
 *  Sem isto, o Ctrl+Z apagava o preview: `abrir` semeia a pilha ANTES do
 *  proxy existir, com `etapas.proxy === false` e sem a chave `proxy`.
 *  Desfazer ate o fundo da pilha restaurava esse estado antigo, `urlVideo`
 *  virava null e o <video> saia do DOM -- o mesmo sintoma de tela preta,
 *  por outro caminho. Mesmo semeando a pilha depois, qualquer passo
 *  gravado antes de um render ou de uma troca de qualidade do proxy
 *  traria de volta um `etapas`/`proxy` velho; e por isso que a guarda
 *  fica aqui, na volta, e nao na semeadura.
 */
function doServidor(p) {
  if (!p) return {};
  // `revisao` e do servidor: desfazer volta o conteudo, nao a revisao -- senao
  // a gravacao seguinte iria com revisao antiga e seria recusada
  const { id, criado_em, atualizado_em, video, etapas, proxy, revisao } = p;
  return { id, criado_em, atualizado_em, video, etapas, proxy, revisao };
}

function digitando(e) {
  if (e.isComposing || e.keyCode === 229) return true;
  const alvo = (e.composedPath?.()[0]) || e.target;
  if (!alvo || alvo.nodeType !== 1) return false;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(alvo.tagName)) return true;
  return !!alvo.isContentEditable;
}

export default function App() {
  const [saude, setSaude] = useState(null);
  const [atualizacao, setAtualizacao] = useState(null);
  const [caps, setCaps] = useState(null);
  const [estilos, setEstilos] = useState([]);
  const [presets, setPresets] = useState([]);
  const [modelos, setModelos] = useState(null);
  const [meusEstilos, setMeusEstilos] = useState([]);
  const [lista, setLista] = useState([]);
  const [projeto, setProjeto] = useState(null);
  const [palavras, setPalavras] = useState([]);
  // biblioteca aberta no trilho da esquerda (null = fechada)
  const [biblioteca, setBiblioteca] = useState(null);
  // gaveta da IA ao lado do video: "agente" | null
  const [gaveta, setGaveta] = useState(null);
  const [pedidoIA, setPedidoIA] = useState(null);
  // versoes entregues pelo agente (versoes/vN/): com uma escolhida, o centro
  // toca o final.mp4 dela e a timeline mostra os cortes e camadas dela
  const [versoesIA, setVersoesIA] = useState([]);
  const [versaoIA, setVersaoIA] = useState(null);
  const [edicaoIA, setEdicaoIA] = useState(null);
  const [tempoVersao, setTempoVersao] = useState(0);
  const [alvoVersao, setAlvoVersao] = useState(null);
  const [ajustandoIA, setAjustandoIA] = useState(false);
  const [salvandoMao, setSalvandoMao] = useState(false);
  const [saindoMao, setSaindoMao] = useState(false);
  const [carregandoLista, setCarregandoLista] = useState(true);
  const [erroLista, setErroLista] = useState(null);
  // trilha de rosto do projeto aberto (motor/rosto.py), para o layout
  // inteligente e para a caixa tracejada opcional no preview
  const [rosto, setRosto] = useState(null);
  const [mostrarRosto, setMostrarRosto] = useState(false);
  const [selecao, setSelecao] = useState(null);
  const [tempoAtual, setTempoAtual] = useState(0);
  const [tocando, setTocando] = useState(false);
  const [sujo, setSujo] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [ocupado, setOcupado] = useState(null);
  // dica de gravacao (video 4K / acima de 30 fps / HDR), uma vez: o servidor decide
  const [dicaGravacao, setDicaGravacao] = useState(null);
  const [silencios, setSilencios] = useState(null);
  const [modal, setModal] = useState(null);
  const [tarefa, setTarefa] = useState(null);
  // preparo da cópia leve de edição: {pid, estado: preparando|erro|cancelado,
  // progresso, prontoAte, etaS}. `preparoVez` invalida um acompanhamento velho.
  const [preparo, setPreparo] = useState(null);
  const preparoVez = useRef(0);
  const [recado, setRecado] = useState(null);
  // estilo apenas "espiado" com o mouse: entra no preview sem ser salvo
  const [espiado, setEspiado] = useState(null);
  const [estadoRecorte, setEstadoRecorte] = useState({ carregando: false, erro: null });
  const [subLegenda, setSubLegenda] = useState("estilo");
  const [versoes, setVersoes] = useState([]);
  const [catalogoEl, setCatalogoEl] = useState([]);
  const [elEspiado, setElEspiado] = useState(null);
  const [leitura, setLeitura] = useState(null);
  const [ultimoPedido, setUltimoPedido] = useState("");
  // estado da chave de API. Nunca guarda a chave: so "tem chave" e o
  // disfarce que o backend manda.
  const [configIA, setConfigIA] = useState(null);
  // Remotion obrigatorio (Etapa 4): o estado vem em configIA.remotion; na
  // primeira abertura sem ele instalado, a tela de termos aparece UMA vez
  const [primeiraAbertura, setPrimeiraAbertura] = useState(false);
  const remotion = configIA?.remotion || null;
  // altura da timeline: preferencia de quem edita, nao do projeto -- fica no
  // navegador e vale para todos os videos desta maquina
  const [alturaTimeline, setAlturaTimeline] = useState(() => {
    const g = Number(localStorage.getItem("vox:alturaTimeline"));
    return g >= 150 && g <= 600 ? g : 260;
  });
  useEffect(() => {
    try { localStorage.setItem("vox:alturaTimeline", String(alturaTimeline)); }
    catch { /* modo privado: segue com o padrao */ }
  }, [alturaTimeline]);
  const [comparando, setComparando] = useState(false);
  // ativação por e-mail (GET /api/ativacao). null = ainda carregando: nada
  // aparece até a resposta, para a tela de ativação não piscar para quem já
  // está liberado. Com configurado && !licenciado, só a tela "Ativar o VOX".
  const [ativacao, setAtivacao] = useState(null);
  useEffect(() => {
    let vivo = true;
    const consultar = (primeira) => api.ativacao()
      .then((a) => { if (vivo) setAtivacao(a); })
      // backend sem a rota (ou fora do ar) na abertura: segue como antes.
      // Numa reconsulta que falha, fica o estado que já estava.
      .catch(() => { if (vivo && primeira) setAtivacao({ configurado: false }); });
    consultar(true);
    // reconsulta de hora em hora com o app aberto: um bloqueio feito pelo
    // administrador chega sem precisar fechar o VOX (quem decide é o backend)
    const h = setInterval(() => consultar(false), 60 * 60 * 1000);
    return () => { vivo = false; clearInterval(h); };
  }, []);

  const historico = useRef({ pilha: [], pos: -1 });
  const timerSalvar = useRef(null);
  // espelho do projeto corrente: as operacoes precisam do valor mais recente
  // sem passar pelo updater do setState, que o React pode chamar duas vezes
  const projetoRef = useRef(null);
  const aplicarProjeto = useCallback((p) => {
    projetoRef.current = p;
    setProjeto(p);
  }, []);
  // espelho do historico em estado: lido direto do ref durante o render, os
  // botoes de desfazer/refazer nao reavaliariam e ficariam travados
  const [navegavel, setNavegavel] = useState({ atras: false, frente: false });
  const sincronizarHistorico = useCallback(() => {
    const h = historico.current;
    setNavegavel({ atras: h.pos > 0, frente: h.pos < h.pilha.length - 1 });
  }, []);

  // ------------------------------------------------------------- carga ----
  useEffect(() => {
    api.saude().then(setSaude).catch(() => setSaude({ ok: false }));
    // uma consulta silenciosa ao abrir: sem internet nao avisa nada
    api.atualizacao().then(setAtualizacao).catch(() => {});
    api.capacidades().then(setCaps).catch(() => { });
    // Primeiro uso: sem chave configurada, a tela de configuracao abre
    // sozinha UMA vez. Depois disso quem quiser mexe pela engrenagem --
    // abrir toda vez viraria estorvo para quem decidiu nao usar IA.
    api.config().then((c) => {
      setConfigIA(c);
      const r = c.remotion;
      if (r && r.pronto === false && !r.aceito && !localStorage.getItem("vox:remotionVisto")) {
        try { localStorage.setItem("vox:remotionVisto", "1"); } catch { /* modo privado */ }
        setPrimeiraAbertura(true);
      } else if (!c.tem_chave && !localStorage.getItem("vox:configVista")) {
        try { localStorage.setItem("vox:configVista", "1"); } catch { /* modo privado */ }
        setModal("config");
      }
    }).catch(() => { });
    api.estilos().then(setEstilos).catch(() => { });
    api.presets().then(setPresets).catch(() => { });
    api.modelos().then((d) => setModelos(d.modelos || [])).catch(() => { });
    // a lista de projetos: recarregarLista (tela de inicio)
    api.elementos().then((d) => setCatalogoEl(d.categorias || [])).catch(() => { });
  }, []);

  const avisar = useCallback((txt, tipo = "ok") => {
    setRecado({ txt, tipo });
    setTimeout(() => setRecado(null), 3200);
  }, []);

  // Componentes que não recebem `avisar` por prop (as imagens que falham,
  // espalhadas em Preview/PainelElementos/Galeria) avisam por este canal.
  // Tem de vir DEPOIS da declaração de `avisar`: um useEffect que cita um
  // const declarado abaixo estoura "Cannot access before initialization" e a
  // tela fica em branco.
  useEffect(() => registrarAviso(avisar), [avisar]);

  // --------------------------------------------------------- historico ----
  // `gravar` vem antes de quem a usa: declarada depois, ficaria na zona morta
  // do const e as callbacks memoizadas prenderiam a versao da primeira
  // renderizacao.
  // gravacao pendente (ainda dentro dos 700 ms): se a pagina fechar ou
  // recarregar antes, vai por keepalive -- nada se perde
  const pendente = useRef(null);
  const gravar = useCallback(async (p) => {
    if (!p) return;
    pendente.current = null;
    setSalvando(true);
    try {
      // id/criado_em/video/etapas sao do servidor: reenviar sobrescreveria o
      // que o backend acabou de calcular (como o resultado de um render)
      const { id, criado_em, atualizado_em, video, etapas, revisao, ...resto } = p;
      void id; void criado_em; void atualizado_em; void video; void etapas; void revisao;
      // a revisao vai a mais recente que conhecemos (o ref), nao a do estado
      // capturado ha 700 ms: o chat/fila podem ter devolvido uma mais nova
      const r = await api.salvar(p.id, { ...resto, revisao: projetoRef.current?.revisao ?? p.revisao ?? 0 });
      if (r && r.revisao != null && projetoRef.current?.id === p.id) {
        projetoRef.current = { ...projetoRef.current, revisao: r.revisao };
        setProjeto((atual) => (atual && atual.id === p.id ? { ...atual, revisao: r.revisao } : atual));
      }
      setSujo(false);
    } catch (e) {
      if (e.status === 409) {
        // alguem gravou no meio (chat, agente, outra aba): o disco manda.
        avisar("o projeto foi gravado por outra parte depois da sua última leitura; recarregando o estado atual", "erro");
        try {
          const atual = await api.projeto(p.id);
          if (projetoRef.current?.id === p.id) {
            aplicarProjeto(atual);
            registrar(atual);
            setSujo(false);
          }
        } catch (e2) {
          avisar("não consegui recarregar o projeto: " + e2.message, "erro");
        }
      } else {
        avisar("não consegui salvar: " + e.message, "erro");
      }
    } finally {
      setSalvando(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [avisar, aplicarProjeto]);

  // Recarregar/fechar a pagina com gravacao pendente: manda agora, por
  // keepalive (o navegador termina o pedido mesmo com a pagina fechando).
  useEffect(() => {
    const despachar = () => {
      const p = pendente.current;
      if (!p) return;
      pendente.current = null;
      clearTimeout(timerSalvar.current);
      const { id, criado_em, atualizado_em, video, etapas, revisao, ...resto } = p;
      void criado_em; void atualizado_em; void video; void etapas; void revisao;
      api.salvarKeepalive(id, { ...resto, revisao: projetoRef.current?.revisao ?? 0 });
    };
    window.addEventListener("pagehide", despachar);
    window.addEventListener("beforeunload", despachar);
    return () => {
      window.removeEventListener("pagehide", despachar);
      window.removeEventListener("beforeunload", despachar);
    };
  }, []);

  const registrar = useCallback((p) => {
    const h = historico.current;
    h.pilha = h.pilha.slice(0, h.pos + 1);
    h.pilha.push(JSON.stringify(p));
    if (h.pilha.length > 60) h.pilha.shift();
    h.pos = h.pilha.length - 1;
    sincronizarHistorico();
  }, [sincronizarHistorico]);

  /** Mudanca local: entra no preview na hora, no historico sempre, e no disco
   *  depois de 700ms parado. Nenhuma etapa espera o servidor.
   *
   *  O projeto corrente vem do ref, nao do updater do setState: registrar no
   *  historico e um efeito colateral, e o React chama o updater duas vezes em
   *  desenvolvimento — cada edicao entrava duas vezes na pilha e um Ctrl+Z
   *  voltava so meio passo.
   */
  const mudar = useCallback((patch, { semHistorico } = {}) => {
    const atual = projetoRef.current;
    if (!atual) return;
    const novo = funde(atual, patch);
    aplicarProjeto(novo);
    if (!semHistorico) registrar(novo);
    setSujo(true);
    clearTimeout(timerSalvar.current);
    pendente.current = novo;
    timerSalvar.current = setTimeout(() => gravar(novo), 700);
  }, [registrar, gravar, aplicarProjeto]);

  const andarHistorico = useCallback((d) => {
    const h = historico.current;
    const alvo = h.pos + d;
    if (alvo < 0 || alvo >= h.pilha.length) return;
    h.pos = alvo;
    const p = { ...JSON.parse(h.pilha[alvo]), ...doServidor(projetoRef.current) };
    aplicarProjeto(p);
    setSujo(true);
    sincronizarHistorico();
    clearTimeout(timerSalvar.current);
    pendente.current = p;
    timerSalvar.current = setTimeout(() => gravar(p), 400);
  }, [gravar, sincronizarHistorico, aplicarProjeto]);

  // ----------------------------------------------------------- projeto ----
  /** Prepara a cópia leve de edição pela rota que NÃO espera
   *  (/proxy/tarefa, reaproveitada se já estiver rodando) e acompanha a
   *  tarefa. Erro técnico só no console; a tela mostra AvisoPreparando.
   *  Devolve true quando a cópia ficou pronta. */
  const prepararCopia = useCallback(async (id, refazer = false) => {
    const vez = ++preparoVez.current;
    const vivo = () => preparoVez.current === vez && projetoRef.current?.id === id;
    const PARAR = {};
    setPreparo({ pid: id, estado: "preparando", progresso: 0, prontoAte: 0, etaS: null });
    try {
      const andar = (t) => {
        if (!vivo()) throw PARAR;
        setPreparo({ pid: id, estado: "preparando", progresso: Number(t.progresso) || 0,
          prontoAte: Number(t.pronto_ate) || 0,
          etaS: Number.isFinite(Number(t.eta_s)) && t.eta_s != null ? Number(t.eta_s) : null });
      };
      const t0 = await api.proxyTarefa(id, refazer);
      andar(t0);
      const t = t0.estado === "rodando" ? await acompanhar(t0.id, andar, 700) : t0;
      if (!vivo()) return false;
      if (t.estado === "ok") {
        const q = await api.projeto(id);
        if (!vivo()) return false;
        // só o que o servidor decide: etapas/proxy. A edição em curso fica.
        aplicarProjeto({ ...projetoRef.current, etapas: q.etapas, proxy: q.proxy });
        setPreparo(null);
        return true;
      }
      if (String(t.estado).startsWith("cancel")) {
        setPreparo({ pid: id, estado: "cancelado" });
        return false;
      }
      throw new Error(t.erro || `tarefa terminou em ${t.estado}`);
    } catch (e) {
      if (e === PARAR || !vivo()) return false;
      console.error("preparo da cópia de edição falhou:", e);
      setPreparo({ pid: id, estado: "erro" });
      return false;
    }
  }, [aplicarProjeto]);

  const cancelarPreparo = useCallback(async () => {
    const id = projetoRef.current?.id;
    if (!id) return;
    preparoVez.current++;                 // para de acompanhar já
    setPreparo({ pid: id, estado: "cancelado" });
    try { await api.cancelarProxy(id); }
    catch (e) { console.error("cancelar o preparo falhou:", e); }
  }, []);

  const abrir = useCallback(async (id) => {
    setTocando(false);
    setTempoAtual(0);
    setSilencios(null);
    setVersaoIA(null);
    setEdicaoIA(null);
    setVersoesIA([]);
    const p0 = await api.projeto(id);
    // projeto que ficou no modo à mão: as camadas convertidas ganham os
    // mesmos padrões de quando a pessoa clicou em "Ajustar à mão"
    const p = p0?.modo_mao ? prepararModoMao(p0) : p0;
    aplicarProjeto(p);
    historico.current = { pilha: [JSON.stringify(p)], pos: 0 };
    sincronizarHistorico();
    setSujo(false);
    // as palavras do projeto ANTERIOR nao podem servir ao novo enquanto a
    // transcricao dele nao chega (a timeline mede o zoom pelos blocos de legenda)
    setPalavras([]);
    api.transcricao(id).then((t) => setPalavras(t.words || [])).catch(() => setPalavras([]));
    api.versoes(id).then(setVersoes).catch(() => setVersoes([]));
    setRosto(null);
    api.rosto(id).then((d) => { if (projetoRef.current?.id === id) setRosto(d.trilha || null); })
      .catch((e) => avisar("trilha de rosto indisponível: " + e.message, "erro"));
    // Cópia leve de edição: SEM esperar. A tarefa é acompanhada ao lado e o
    // vídeo já toca a parte pronta. Antes a rota bloqueante era chamada aqui
    // e de novo depois da conversão do iPhone, e a segunda caía em "já existe
    // proxy em andamento", mostrado cru na tela.
    if (!p.etapas?.proxy) prepararCopia(id);
    else { preparoVez.current++; setPreparo(null); }
  }, [avisar, sincronizarHistorico, aplicarProjeto, prepararCopia]);

  const importar = useCallback(async (arquivo) => {
    if (!arquivo) return;
    setOcupado("importar");
    try {
      const p = await api.criar(arquivo);
      setLista(await api.projetos());
      await abrir(p.id);
      if (p.aviso_iphone) avisar(p.aviso_iphone);
      if (p.dica_gravacao) setDicaGravacao(p.dica_gravacao);
      // Servidor antigo: a conversão do iPhone vinha numa tarefa à parte.
      // Ainda é acompanhada; a do próprio preparo já segue em prepararCopia.
      const tid = typeof p.tarefa === "string" ? p.tarefa : p.tarefa?.id;
      if (tid) {
        const t0 = await api.tarefa(tid).catch(() => null);
        if (t0 && t0.tipo !== "proxy") {
          setOcupado("importar");
          const t = await acompanhar(tid, setTarefa);
          setTarefa(null);
          if (t.estado === "erro") throw new Error(t.erro);
          await abrir(p.id);
        }
      }
      avisar("vídeo importado");
    } catch (e) {
      avisar("importação falhou: " + e.message, "erro");
    } finally {
      setOcupado(null);
    }
  }, [abrir, avisar]);

  // --------------------------------------------------- preset efetivo ----
  /** O que o preview desenha e o que o render recebe sao o MESMO objeto:
   *  preset base + ajustes do usuario. Nao ha segunda fonte de verdade. */
  const preset = useMemo(() => {
    // `espiado` vence enquanto o mouse estiver sobre um card: o preview mostra
    // o estilo antes do clique, sem gravar nada no projeto
    const id = espiado || projeto?.legenda?.estilo;
    if (!id) return null;
    const base = estilos.find((e) => e.id === id)?.params;
    if (!base) return null;
    // ajustes so valem para o estilo escolhido; espiando, mostra o preset puro
    return espiado ? { ...base } : { ...base, ...(projeto.legenda.ajustes || {}) };
  }, [espiado, projeto?.legenda?.estilo, projeto?.legenda?.ajustes, estilos]);

  // fundo e cenas com as URLs resolvidas para o preview desenhar
  const fundoVivo = useMemo(() => {
    const f = { ...FUNDO_PADRAO, ...(projeto?.fundo || {}) };
    return {
      ...f,
      url: f.arquivo && projeto ? api.arquivo(projeto.id, "midia", f.arquivo) : null,
    };
  }, [projeto?.fundo, projeto?.id]);

  /** A URL do proxy leva a assinatura do arquivo. Sem isso, regenerar o
   *  proxy nao trocava nada na tela: a URL era a mesma e o navegador servia
   *  a versao antiga do cache -- o usuario pedia "alta" e continuava vendo a
   *  anterior. */
  const urlProxy = useMemo(() => {
    if (!projeto) return null;
    const px = projeto.proxy || {};
    const selo = `${px.largura || 0}x${px.altura || 0}-${px.tamanho_mb || 0}`;
    return `${api.midia(projeto.id, "proxy")}?v=${encodeURIComponent(selo)}`;
  }, [projeto?.id, projeto?.proxy]);

  // Enquanto a cópia é preparada, o servidor já serve a parte pronta (MP4 que
  // cresce). A URL só aparece quando há segundos prontos; a recarga perto do
  // fim do pedaço é do Preview (`prontoAte`).
  const preparandoAqui = !!(preparo && projeto && preparo.pid === projeto.id
    && preparo.estado === "preparando");
  const temParcial = preparandoAqui && preparo.prontoAte > 0;
  const urlParcial = useMemo(() => (projeto && temParcial
    ? `${api.midia(projeto.id, "proxy")}?parcial=1` : null), [projeto?.id, temParcial]);

  const marcaViva = useMemo(() => {
    const m = projeto?.marca || {};
    return {
      ...m,
      logoUrl: m.logo && projeto ? api.arquivo(projeto.id, "midia", m.logo) : null,
    };
  }, [projeto?.marca, projeto?.id]);

  const cenasVivas = useMemo(() => (projeto?.cenas || []).map((c) => ({
    ...c,
    url: c.arquivo ? api.arquivo(projeto.id, "midia", c.arquivo) : null,
  })), [projeto?.cenas, projeto?.id]);

  // elementos 3D: o preview mostra o poster (quadro do `parado` com o texto
  // ja desenhado); o render de verdade e do ffmpeg, em grafo.py
  const tresDVivos = useMemo(() => (projeto?.elementos3d || []).map((e) => ({
    ...e,
    posterUrl: e.poster ? api.arquivo(projeto.id, "midia", e.poster) : null,
    // os tres .webm com alfa e o .json da face: o preview toca a animacao
    urls: {
      entrada: api.elemento3dUrl(`${e.elemento}-entrada.webm`),
      parado: api.elemento3dUrl(`${e.elemento}-parado.webm`),
      saida: api.elemento3dUrl(`${e.elemento}-saida.webm`),
      json: api.elemento3dUrl(`${e.elemento}.json`),
    },
  })), [projeto?.elementos3d, projeto?.id]);

  // motion graphics (Remotion): WebM com alfa em midia/, o preview toca o
  // proprio arquivo que vai para o render -- preview e resultado iguais
  const motionVivo = useMemo(() => (projeto?.motion || []).map((m) => ({
    ...m,
    url: m.arquivo && m.estado === "ok" ? api.arquivo(projeto.id, "midia", m.arquivo) : null,
  })), [projeto?.motion, projeto?.id]);

  // selos da serie (PARTE n / Continua) na previa: o servidor devolve o estado de cada WebM (o
  // mesmo que a exportacao compoe) e a tela pergunta de novo enquanto algum renderiza. So
  // pergunta com o projeto salvo: o servidor calcula pelo que esta no disco.
  const [selosPrevia, setSelosPrevia] = useState([]);
  const chaveSelos = JSON.stringify([projeto?.id, projeto?.serie, (projeto?.cortes || []).map((c) => [c.inicio, c.fim, c.ativo])]);
  useEffect(() => {
    const id = projeto?.id;
    if (!id || !projeto?.serie?.pontos?.length) { setSelosPrevia([]); return undefined; }
    if (sujo || salvando) return undefined;
    let vivo = true, timer = null, tentativasRosto = 0;
    const buscar = async () => {
      try {
        const d = await api.selos(id);
        if (!vivo) return;
        setSelosPrevia(d.selos || []);
        const espera = proximaConsulta(d, tentativasRosto);
        if (d.rosto_pendente) tentativasRosto += 1;
        if (espera) timer = setTimeout(buscar, espera);
      } catch { /* sem o selo na previa: a exportacao nao depende disto */ }
    };
    timer = setTimeout(buscar, 300);
    return () => { vivo = false; clearTimeout(timer); };
  }, [chaveSelos, sujo, salvando]);   // eslint-disable-line react-hooks/exhaustive-deps
  const selosVivos = useMemo(() => selosPrevia.map((s) => ({
    ...s, url: s.arquivo ? api.arquivo(projeto?.id, "midia", s.arquivo) : null,
  })), [selosPrevia, projeto?.id]);
  const avisoSelos = avisoDosSelos(selosPrevia);
  useEffect(() => { if (avisoSelos) avisar(avisoSelos, "erro"); }, [avisoSelos, avisar]);

  // Enquanto houver motion na fila ou renderizando, pergunta ao backend a
  // cada 2 s e atualiza SO o campo `motion` -- sem historico e sem salvar,
  // porque quem gravou o resultado foi a fila, no disco.
  const motionPendente = (projeto?.motion || []).some((m) => m.estado === "fila" || m.estado === "renderizando");
  useEffect(() => {
    if (!projeto?.id || !motionPendente) return undefined;
    let vivo = true;
    const h = setInterval(async () => {
      try {
        const d = await api.motionEstados(projeto.id);
        if (!vivo || projetoRef.current?.id !== projeto.id) return;
        const atual = projetoRef.current.motion || [];
        const porId = Object.fromEntries(d.motion.map((m) => [m.id, m]));
        const novo = atual.map((m) => porId[m.id]
          ? { ...m, estado: porId[m.id].estado, erro: porId[m.id].erro,
              arquivo: porId[m.id].arquivo || m.arquivo, progresso: porId[m.id].progresso,
              ...(porId[m.id].props ? { props: porId[m.id].props } : {}) }
          : m);
        const revisaoNova = d.revisao != null ? d.revisao : projetoRef.current.revisao;
        if (JSON.stringify(novo) !== JSON.stringify(atual) || revisaoNova !== projetoRef.current.revisao) {
          aplicarProjeto({ ...projetoRef.current, motion: novo, revisao: revisaoNova });
          const terminou = novo.filter((m, i) => m.estado !== atual[i]?.estado && (m.estado === "ok" || m.estado === "falhou"));
          for (const m of terminou) {
            avisar(m.estado === "ok" ? `motion ${m.tipo} pronto` : `motion ${m.tipo} falhou: ${m.erro || ""}`,
              m.estado === "ok" ? "ok" : "erro");
          }
        }
      } catch { /* tenta de novo no proximo tick */ }
    }, 2000);
    return () => { vivo = false; clearInterval(h); };
  }, [projeto?.id, motionPendente, aplicarProjeto, avisar]);

  const mudarPreset = useCallback((patch) => {
    mudar({ legenda: { ajustes: { ...(projeto?.legenda?.ajustes || {}), ...patch } } });
  }, [mudar, projeto?.legenda?.ajustes]);

  const escolherEstilo = useCallback((id) => {
    // troca de estilo zera os ajustes: senao o tamanho de um preset vazava
    // para o outro e o card deixava de corresponder ao resultado
    mudar({ legenda: { estilo: id, ajustes: {} } });
    setSelecao("legenda");
  }, [mudar]);

  // ------------------------------------------------------------ tarefas ----
  const rodarTarefa = useCallback(async (nome, iniciar, aoFim) => {
    setOcupado(nome);
    try {
      const t0 = await iniciar();
      const t = await acompanhar(t0.id, setTarefa);
      if (t.estado === "erro") throw new Error(t.erro);
      await aoFim?.(t);
      return t;
    } catch (e) {
      avisar(e.message, "erro");
      throw e;
    } finally {
      setOcupado(null);
      setTarefa(null);
    }
  }, [avisar]);

  const transcrever = useCallback(() => rodarTarefa("transcrever",
    () => api.transcrever(projeto.id),
    async () => {
      const t = await api.transcricao(projeto.id);
      setPalavras(t.words || []);
      aplicarProjeto(await api.projeto(projeto.id));
      avisar("transcrição pronta");
    }).catch(() => { }), [projeto, rodarTarefa, avisar, aplicarProjeto]);

  const gerarGaleria = useCallback(() => rodarTarefa("galeria",
    () => api.galeria(projeto.id),
    async () => {
      aplicarProjeto(await api.projeto(projeto.id));
      avisar("cards gerados no seu vídeo");
    }).catch(() => { }), [projeto, rodarTarefa, avisar, aplicarProjeto]);

  const editarAuto = useCallback(() => rodarTarefa("auto",
    () => api.auto(projeto.id),
    async () => {
      const t = await api.transcricao(projeto.id);
      setPalavras(t.words || []);
      const p = await api.projeto(projeto.id);
      aplicarProjeto(p);
      historico.current = { pilha: [JSON.stringify(p)], pos: 0 };
      sincronizarHistorico();
      avisar("edição automática aplicada — revise antes de exportar");
    }).catch(() => { }), [projeto, rodarTarefa, avisar, sincronizarHistorico, aplicarProjeto]);

  const medirSilencios = useCallback(async () => {
    setOcupado("silencios");
    try {
      setSilencios(await api.silencios(projeto.id));
    } catch (e) { avisar(e.message, "erro"); }
    finally { setOcupado(null); }
  }, [projeto, avisar]);

  // "Cancelar" da tela de progresso: para a tarefa que roda agora e impede o lote de seguir
  const exportacaoCancelada = useRef(false);
  const cancelarExportacao = useCallback(async (t) => {
    exportacaoCancelada.current = true;
    try { if (t?.id) await api.cancelarTarefa(t.id); } catch { /* ja terminou: o lote ainda para */ }
  }, []);

  const exportar = useCallback(async (opc) => {
    if (sujo) await gravar(projeto);
    exportacaoCancelada.current = false;
    setModal("progresso");
    // a exportação segue a seleção: versão tocando na barra -> o vídeo dela;
    // sem versão (editor ou modo à mão) -> a exportação normal do editor
    const escolha = escolherExportacao({ versaoIA, modoMao: projeto.modo_mao });
    try {
      let t;
      if (opc?.parte === "todas" && escolha.tipo !== "versao") {
        // um arquivo por parte, uma exportação depois da outra
        const { parte: _todas, ...resto } = opc;
        const numeros = partesDaSerie({ serie: projeto.serie, cortes: projeto.cortes || [], dur: projeto.video?.duracao || 0 }).map((p) => p.n);
        t = await exportarPartes({
          exportar: (o) => api.exportar(projeto.id, o), acompanhar: (id, aoAtualizar) => acompanhar(id, aoAtualizar, 400),
          numeros, opcoes: resto, aoAtualizar: setTarefa, cancelado: () => exportacaoCancelada.current,
        });
      } else {
        const t0 = escolha.tipo === "versao"
          ? await api.exportarVersao(projeto.id, escolha.versao, opc)
          : await api.exportar(projeto.id, opc);
        t = await acompanhar(t0.id, setTarefa, 400);
      }
      setTarefa(foiCancelada(t) && t.estado !== "cancelada" ? { ...t, estado: "cancelada" } : t);
      if (t.estado === "ok") {
        aplicarProjeto(await api.projeto(projeto.id));
        // no modo à mão a exportação liga o final.mp4 à versão à mão: a
        // lista volta sem a marca de "sem render"
        if (projeto.modo_mao || escolha.tipo === "versao") {
          api.agenteVersoes(projeto.id).then((d) => setVersoesIA(d.versoes || [])).catch(() => { });
        }
      }
    } catch (e) {
      setTarefa({ estado: "erro", erro: e.message, etapas: [] });
    }
  }, [projeto, sujo, gravar, aplicarProjeto, versaoIA]);

  const salvarTranscricao = useCallback(async (novas) => {
    setPalavras(novas);
    setSalvando(true);
    try { await api.gravarTranscricao(projeto.id, novas); }
    catch (e) { avisar(e.message, "erro"); }
    finally { setSalvando(false); }
  }, [projeto, avisar]);

  /** Troca a qualidade da copia de edicao e regenera o proxy.
   *  Nao mexe no original: o render final sempre le source/. */
  const mudarPreview = useCallback(async (q) => {
    if (!projeto) return;
    setOcupado("proxy");
    try {
      await api.salvar(projeto.id, { preview: { qualidade: q } });
      // mesma rota sem espera do abrir: nada de "já existe ... em andamento"
      if (await prepararCopia(projeto.id, true)) {
        avisar(q === "alta" ? "preview em alta qualidade" : "preview leve");
      }
    } catch (e) {
      console.error("trocar a qualidade da prévia falhou:", e);
      avisar("Não consegui trocar a qualidade da prévia.", "erro");
    } finally {
      setOcupado(null);
    }
  }, [projeto, avisar, prepararCopia]);

  /** Aplica uma das tres edicoes. Muda so a EDICAO -- cortes, fundo e cenas
   *  continuam como estao, porque sao material, nao estilo. */
  const gerarPrevias = useCallback(() => rodarTarefa("previas",
    () => api.gerarPrevias(projeto.id),
    async () => {
      const p = await api.projeto(projeto.id);
      aplicarProjeto(p);
      const t = await api.transcricao(projeto.id);
      setPalavras(t.words || []);
      setComparando(true);
      avisar("três edições prontas — compare e escolha");
    }).catch(() => { }), [projeto, rodarTarefa, avisar, aplicarProjeto]);

  const escolherVersao = useCallback(async (vid) => {
    if (!projeto) return;
    setOcupado("versao");
    try {
      const p = await api.aplicarVersao(projeto.id, vid);
      aplicarProjeto(p);
      registrar(p);
      avisar("edição aplicada: " + (versoes.find((v) => v.id === vid)?.nome || vid));
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      setOcupado(null);
    }
  }, [projeto, versoes, avisar, aplicarProjeto, registrar]);

  /** Elementos graficos: a lista vive no projeto e o render le a mesma. */
  const addElemento = useCallback((icone) => {
    // Layout inteligente (arranjo.js, gemeo do Python): acima da cabeca, ao
    // lado do rosto, terco de cima... nunca no rosto nem na legenda.
    const t0 = Math.max(0, tempoAtual), t1 = t0 + 3;
    const tela = projeto?.formato === "16:9" ? [1920, 1080] : projeto?.formato === "1:1" ? [1080, 1080] : [1080, 1920];
    const caixaRosto = rosto ? uniaoRosto(rosto, t0, t1, 0.04) : null;
    const legenda = projeto?.legenda?.ativa !== false ? caixaLegenda(preset, tela) : null;
    const ocupadas = (projeto?.elementos || [])
      .filter((e) => !(e.t1 <= t0 || e.t0 >= t1))
      .map((e) => { const w = e.arquivo ? (e.escala ?? 0.8) : (e.tamanho ?? 180) / tela[0];
        const h = e.arquivo ? w * 0.36 * tela[0] / tela[1] : (e.tamanho ?? 180) / tela[1];
        return [e.x - w / 2, e.y - h / 2, w, h]; });
    const r = encaixarCamada(180 / tela[0], 180 / tela[1], { tela, rosto: caixaRosto, legenda, ocupadas });
    if (r.modo === "sem_espaco") avisar("não há espaço livre nesse trecho: ficou no terço de cima, reduzido", "erro");
    const usados = (projeto?.elementos || []).map((e) => e.id);
    let n = 1; while (usados.includes("e" + n)) n++;
    const novo = { id: "e" + n, icone, t0: +t0.toFixed(2), t1: +t1.toFixed(2), x: r.x, y: r.y,
      cor: "FFE600", tamanho: Math.round(180 * r.escala), entrada: "pop", transicao: 0.25, opacidade: 1 };
    mudar({ elementos: [...(projeto?.elementos || []), novo] });
    setSelecao("elemento:" + novo.id);
  }, [projeto, mudar, tempoAtual, rosto, preset, avisar]);

  const mudarElemento = useCallback((id, patch) => {
    mudar({
      elementos: (projeto?.elementos || []).map((e) =>
        e.id === id ? { ...e, ...patch } : e),
    });
  }, [projeto, mudar]);

  const mudar3d = useCallback((id, patch) => {
    mudar({ elementos3d: (projeto?.elementos3d || []).map((e) => (e.id === id ? { ...e, ...patch } : e)) });
  }, [projeto, mudar]);

  // Girar/redimensionar um motion = re-render na fila (em segundo plano),
  // 900 ms depois da ultima mexida. Ate chegar, o preview aplica a diferenca
  // em CSS sobre o WebM anterior; a exportacao espera a fila.
  const timersRender = useRef({});
  const pedirRenderMotion = useCallback((mid) => {
    clearTimeout(timersRender.current[mid]);
    timersRender.current[mid] = setTimeout(async () => {
      const p = projetoRef.current;
      const m = (p?.motion || []).find((x) => x.id === mid);
      if (!p || !m) return;
      try {
        const r = await api.motionRender(p.id, mid, { escala: m.escala, rot: m.rot, x: m.x, y: m.y });
        if (projetoRef.current?.id !== p.id) return;
        const atual = projetoRef.current;
        aplicarProjeto({
          ...atual, revisao: r.revisao ?? atual.revisao,
          motion: (atual.motion || []).map((x) => (x.id === mid
            ? { ...x, estado: r.motion.estado, erro: r.motion.erro ?? null } : x)),
        });
        if (!r.igual) avisar(`motion ${m.tipo}: renderizando de novo com o tamanho/rotação atual`);
      } catch (e) {
        avisar("não consegui re-renderizar o motion: " + e.message, "erro");
      }
    }, 900);
  }, [aplicarProjeto, avisar]);

  const mudarMotion = useCallback((id, patch) => {
    mudar({ motion: (projeto?.motion || []).map((m) => (m.id === id ? { ...m, ...patch } : m)) });
    if (patch.escala != null || patch.rot != null) pedirRenderMotion(id);
  }, [projeto, mudar, pedirRenderMotion]);

  const removerElemento = useCallback((id) => {
    mudar({ elementos: (projeto?.elementos || []).filter((e) => e.id !== id) });
    setSelecao(null);
  }, [projeto, mudar]);

  /** Le o pedido escrito e mostra o que entendeu, SEM gravar ainda. */
  const interpretarPedido = useCallback(async (texto) => {
    if (!projeto) return;
    setOcupado("prompt");
    try {
      setUltimoPedido(texto);
      setLeitura(await api.prompt(projeto.id, texto, false));
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      setOcupado(null);
    }
  }, [projeto, avisar]);

  const aplicarPedido = useCallback(async () => {
    if (!projeto || !ultimoPedido) return;
    setOcupado("prompt");
    try {
      const r = await api.prompt(projeto.id, ultimoPedido, true);
      if (r.projeto) { aplicarProjeto(r.projeto); registrar(r.projeto); }
      setLeitura(null);
      avisar("aplicado: " + (r.entendido || []).join("; "));
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      setOcupado(null);
    }
  }, [projeto, ultimoPedido, avisar, aplicarProjeto, registrar]);

  /** Cena nova pelo botao +. `modo` decide se cobre o video (B-roll) ou
   *  entra atras da pessoa. O arquivo e escolhido logo depois, no painel. */
  const addCena = useCallback((modo) => {
    if (!projeto) return;
    const dur = Math.max(1, projeto.video?.duracao || 1);
    const alvo = Math.min(4, dur);
    const t0 = Math.max(0, Math.min(tempoAtual, dur - alvo));
    const nova = {
      id: "s" + Date.now(), t0, t1: Math.min(dur, t0 + alvo),
      transicao: 0.4, arquivo: null, tipo: "video", modo,
      escala: 1, pos_x: 0, pos_y: 0,
    };
    mudar({ cenas: [...(projeto.cenas || []), nova] });
    setBiblioteca("fundo");
    avisar(modo === "cobrir"
      ? "cena criada — escolha o arquivo na aba Fundo"
      : "cena atrás da pessoa criada — escolha o arquivo na aba Fundo");
  }, [projeto, tempoAtual, mudar, avisar]);

  const enviarMidia = useCallback(async (arquivo, alvo) => {
    if (!arquivo || !projeto) return;
    setOcupado("midia");
    try {
      const p = await api.enviarMidia(projeto.id, alvo, arquivo);
      aplicarProjeto(p);
      registrar(p);
      avisar("mídia carregada");
    } catch (e) {
      avisar("não consegui carregar: " + e.message, "erro");
    } finally {
      setOcupado(null);
    }
  }, [projeto, avisar, aplicarProjeto, registrar]);

  const salvarPadrao = useCallback(async () => {
    if (!preset) return;
    try {
      await api.salvarPreset({
        nome: "Meu padrão", formato: projeto.formato,
        legenda: projeto.legenda, marca: projeto.marca,
        auto: projeto.auto, render: projeto.render,
      });
      setPresets(await api.presets());
      avisar("padrão salvo");
    } catch (e) { avisar(e.message, "erro"); }
  }, [preset, projeto, avisar]);

  // ------------------------------------------------------------- cortes ----
  // um unico conjunto de operacoes serve os botoes da timeline e o teclado
  const ops = useMemo(() => {
    const dur = projeto?.video?.duracao || 0;
    const cortes = projeto?.cortes || [];
    const idSel = selecao?.startsWith?.("corte:") ? selecao.slice(6) : null;
    const aplicar = (lista) => {
      if (!lista) return;
      mudar({ cortes: lista });
      setSelecao(null);
    };
    /** Apaga o que estiver selecionado, seja qual for o tipo.
     *  A tecla Delete e o botao do preview chamam a mesma coisa -- antes so
     *  servia para corte, e o usuario nao tinha como remover um elemento ou a
     *  marca sem ir ate a lista do painel lateral. */
    const excluirSelecionado = () => {
      if (!selecao) return;
      if (selecao.startsWith("elemento:")) {
        const id = selecao.slice(9);
        mudar({ elementos: (projeto?.elementos || []).filter((e) => e.id !== id) });
        setSelecao(null);
      } else if (selecao.startsWith("3d:")) {
        const id = selecao.slice(3);
        mudar({ elementos3d: (projeto?.elementos3d || []).filter((e) => e.id !== id) });
        setSelecao(null);
      } else if (selecao.startsWith("motion:")) {
        const id = selecao.slice(7);
        mudar({ motion: (projeto?.motion || []).filter((m) => m.id !== id) });
        setSelecao(null);
      } else if (selecao === "marca") {
        mudar({ marca: { ativa: false } });
        setSelecao(null);
      } else if (selecao === "legenda") {
        mudar({ legenda: { ativa: false } });
        setSelecao(null);
      } else if (idSel) {
        aplicar(Cortes.excluir(cortes, dur, idSel));
      }
    };

    return {
      dividir: () => aplicar(Cortes.dividir(cortes, dur, tempoAtual)),
      excluir: excluirSelecionado,
      excluirSelecionado,
      ripple: () => idSel && aplicar(Cortes.ripple(cortes, dur, idSel)),
      // `null` = nada sobraria: o botao nao pode ficar mudo, a pessoa precisa
      // saber por que o clique nao fez nada
      definirInicio: () => {
        const r = Cortes.definirInicio(cortes, dur, tempoAtual);
        if (!r) avisar("Não há trecho mantido depois do cursor: mova o cursor para dentro de um trecho para cortar o início aqui.", "erro");
        else aplicar(r);
      },
      definirFim: () => {
        const r = Cortes.definirFim(cortes, dur, tempoAtual);
        if (!r) avisar("Não há trecho mantido antes do cursor: mova o cursor para dentro de um trecho para cortar o fim aqui.", "erro");
        else aplicar(r);
      },
    };
  }, [projeto?.video?.duracao, projeto?.cortes, projeto?.elementos, projeto?.elementos3d, projeto?.motion,
      selecao, tempoAtual, mudar, avisar]);

  // resumo para o painel da direita quando nada esta selecionado
  const resumo = useMemo(() => (projeto ? resumirProjeto({ projeto, palavras }) : null), [projeto, palavras]);

  // ----------------------------------------------------------- atalhos ----
  useEffect(() => {
    const k = (e) => {
      // regra firme: com o foco num campo de texto, NENHUM atalho dispara
      if (digitando(e)) return;
      if (modal === "apresentacao" || modal === "parte") return;   // nenhum atalho de edição por baixo destas telas
      const ctrl = e.ctrlKey || e.metaKey;
      if (ctrl && e.key.toLowerCase() === "s") { e.preventDefault(); gravar(projeto); return; }
      if (ctrl && e.key.toLowerCase() === "z") {
        e.preventDefault(); andarHistorico(e.shiftKey ? 1 : -1); return;
      }
      if (!projeto) return;
      if (e.code === "Space") { e.preventDefault(); setTocando((v) => !v); }
      if (e.key === "Delete" || e.key === "Backspace") {
        e.preventDefault(); ops.excluir();
      }
      if (e.key.toLowerCase() === "v" && !ctrl && !modal) { e.preventDefault(); setModal("apresentacao"); return; }
      if (e.key.toLowerCase() === "s" && !ctrl) { e.preventDefault(); ops.dividir(); }
      if (e.key.toLowerCase() === "i" && !ctrl) { e.preventDefault(); ops.definirInicio(); }
      if (e.key.toLowerCase() === "o" && !ctrl) { e.preventDefault(); ops.definirFim(); }
      if (e.key.toLowerCase() === "r" && !ctrl) { e.preventDefault(); ops.ripple(); }
      // Com uma camada selecionada, as setas movem a camada (CaixaTransformacao),
      // nao o tempo. Sem camada selecionada, andam um quadro.
      if (camadaSelecionadaRef.current) return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        setTempoAtual((t) => Math.max(0, t - 1 / (projeto.video.fps || 30)));
      }
      if (e.key === "ArrowRight") {
        e.preventDefault();
        setTempoAtual((t) => Math.min(projeto.video.duracao,
          t + 1 / (projeto.video.fps || 30)));
      }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [projeto, gravar, andarHistorico, ops, modal]);
  const camadaSelecionadaRef = useRef(false);
  useEffect(() => {
    camadaSelecionadaRef.current = !!selecao && /^(elemento:|3d:|motion:|marca$|legenda$)/.test(selecao);
  }, [selecao]);

  const temFrame = !!projeto?.etapas?.galeria;

  // A camada selecionada, numa visao unica para o painel de propriedades.
  // Cada tipo guarda tamanho do seu jeito (tamanho px, escala, ...); aqui
  // tudo vira {x, y, w, rot, opacidade, entrada, saida} e volta pelo
  // `aoMudar`, que traduz para o campo real.
  const camadaSel = useMemo(() => {
    if (!projeto || !selecao) return null;
    const tela = projeto.formato === "16:9" ? [1920, 1080] : projeto.formato === "1:1" ? [1080, 1080] : [1080, 1920];
    if (selecao.startsWith("elemento:")) {
      const el = (projeto.elementos || []).find((e) => e.id === selecao.slice(9));
      if (!el) return null;
      const img = !!el.arquivo;
      return { ...el, tipo: "elemento", tipoAnim: img ? "imagem" : "icone", rotulo: img ? "imagem" : el.icone,
        w: img ? (el.escala ?? 0.8) : (el.tamanho ?? 180) / tela[0], podeRedimensionar: true, podeGirar: true,
        temOpacidade: true, temAnimacao: true, temProfundidade: true, temTempo: true,
        cores: img ? null : ["cor"] };
    }
    if (selecao.startsWith("3d:")) {
      const el = (projeto.elementos3d || []).find((e) => e.id === selecao.slice(3));
      return el ? { ...el, tipo: "3d", tipoAnim: "3d", rotulo: "3D " + (el.texto || el.elemento), w: el.escala ?? 0.42,
        podeRedimensionar: true, podeGirar: true, temOpacidade: false, temAnimacao: true, temProfundidade: true,
        temTempo: true, cores: ["texto"] } : null;
    }
    if (selecao.startsWith("motion:")) {
      const m = (projeto.motion || []).find((e) => e.id === selecao.slice(7));
      const tam = m ? (TAM_MOTION[m.tipo] || [0.6, 0.15]) : [0.6, 0.15];
      return m ? { ...m, tipo: "motion", tipoAnim: "motion", rotulo: m.tipo, x: m.x ?? m.props?.x ?? 0.5,
        y: m.y ?? m.props?.y ?? 0.3, w: tam[0] * (m.escala ?? m.props?.escala ?? 1), rot: m.rot ?? m.props?.rot ?? 0,
        podeRedimensionar: true, podeGirar: true, temOpacidade: false, temAnimacao: true, temProfundidade: true,
        temTempo: true, cores: [] } : null;
    }
    if (selecao === "legenda") {
      const pr = preset;
      if (!pr) return null;
      const cx = caixaLegendaCamada(pr, tela[0], tela[1], 2);
      return { tipo: "legenda", tipoAnim: "motion", rotulo: "legenda", x: cx.x, y: cx.y, w: cx.w, h: cx.h,
        travado: !!pr.travado, podeRedimensionar: true, podeGirar: false, temOpacidade: false, temAnimacao: false,
        cores: ["cor_destaque", "fonte"], cor_destaque: pr.cor_destaque, fonte: pr.fonte };
    }
    if (selecao === "marca") {
      const mq = projeto.marca || {};
      return { ...mq, tipo: "marca", tipoAnim: "marca", rotulo: "@ " + (mq.arroba || ""), x: mq.x ?? 0.12, y: mq.y ?? 0.12,
        podeRedimensionar: false, podeGirar: true, temOpacidade: true, temAnimacao: true,
        cores: ["cor", "cor_fundo", "fonte", "estilo_marca"] };
    }
    return null;
  }, [projeto, selecao, preset]);

  const mudarCamadaSel = useCallback((patch) => {
    if (!camadaSel) return;
    const tela = projeto.formato === "16:9" ? [1920, 1080] : projeto.formato === "1:1" ? [1080, 1080] : [1080, 1920];
    const { w, ...resto } = patch;
    if (camadaSel.tipo === "elemento") {
      const p2 = { ...resto };
      if (w != null) { if (camadaSel.arquivo) p2.escala = w; else p2.tamanho = Math.round(w * tela[0]); }
      mudarElemento(camadaSel.id, p2);
    } else if (camadaSel.tipo === "3d") {
      mudar3d(camadaSel.id, { ...resto, ...(w != null ? { escala: w } : {}) });
    } else if (camadaSel.tipo === "motion") {
      const tam = TAM_MOTION[camadaSel.tipo === "motion" ? (projeto.motion || []).find((m) => m.id === camadaSel.id)?.tipo : ""] || [0.6, 0.15];
      mudarMotion(camadaSel.id, { ...resto, ...(w != null ? { escala: Math.max(0.2, Math.min(3, w / tam[0])) } : {}) });
    } else if (camadaSel.tipo === "legenda") {
      const pr = preset;
      if (!pr) return;
      const { travado, cor_destaque, fonte, ...geo } = resto;
      if (cor_destaque != null || fonte != null) {
        mudarPreset({ ...(cor_destaque != null ? { cor_destaque } : {}), ...(fonte != null ? { fonte } : {}) });
        if (!Object.keys(geo).length && travado == null && w == null) return;
      }
      const patch = presetDaCaixa({ ...geo, ...(w != null ? { w } : {}) }, pr, tela[0], tela[1], 2);
      if (travado != null) patch.travado = travado;
      mudarPreset(patch);
    } else if (camadaSel.tipo === "marca") {
      mudar({ marca: { ...(projeto.marca || {}), ...resto } });
    }
  }, [camadaSel, projeto, mudarElemento, mudar3d, mudarMotion, mudar, mudarPreset, preset]);

  const duplicarCamadaSel = useCallback(() => {
    if (!camadaSel || camadaSel.tipo === "marca" || camadaSel.tipo === "legenda") return;
    const copia = (c) => ({ ...c, x: Math.min(0.95, (c.x ?? 0.5) + 0.05), y: Math.min(0.95, (c.y ?? 0.3) + 0.05) });
    if (camadaSel.tipo === "elemento") {
      const { tipo, tipoAnim, rotulo, w, podeRedimensionar, podeGirar, temOpacidade, temAnimacao, temProfundidade, ...el } = camadaSel;
      void tipo; void tipoAnim; void rotulo; void w; void podeRedimensionar; void podeGirar; void temOpacidade; void temAnimacao; void temProfundidade;
      let n = 1; while ((projeto.elementos || []).some((e) => e.id === "e" + n)) n++;
      const novo = copia({ ...el, id: "e" + n });
      mudar({ elementos: [...(projeto.elementos || []), novo] });
      setSelecao("elemento:" + novo.id);
    } else if (camadaSel.tipo === "3d") {
      const { tipo, tipoAnim, rotulo, w, podeRedimensionar, podeGirar, temOpacidade, temAnimacao, temProfundidade, ...el } = camadaSel;
      void tipo; void tipoAnim; void rotulo; void w; void podeRedimensionar; void podeGirar; void temOpacidade; void temAnimacao; void temProfundidade;
      const novo = copia({ ...el, id: "e3d" + Math.random().toString(36).slice(2, 8) });
      mudar({ elementos3d: [...(projeto.elementos3d || []), novo] });
      setSelecao("3d:" + novo.id);
    }
  }, [camadaSel, projeto, mudar]);

  // ------------------------------------------- bibliotecas, gaveta, inicio ----
  const catalogoMotion = useCatalogoMotion(api);

  const recarregarLista = useCallback(() => {
    setCarregandoLista(true); setErroLista(null);
    api.projetos().then(setLista).catch((e) => setErroLista(e.message)).finally(() => setCarregandoLista(false));
  }, []);
  useEffect(() => { recarregarLista(); }, [recarregarLista]);

  /** Um item da biblioteca (motion/card/titulo) entra pela MESMA ferramenta
   *  do chat e do agente: validacao, layout inteligente e desfazer iguais. */
  const adicionarPedido = useCallback(async (pedido, t) => {
    if (!projeto) return;
    const dur = pedido.t1 - pedido.t0;
    const t0 = t == null ? pedido.t0 : Math.max(0, Math.min(t, (projeto.video?.duracao || t) - dur));
    const args = { ...pedido, t0: +t0.toFixed(2), t1: +(t0 + dur).toFixed(2) };
    setOcupado("ferramenta");
    try {
      const r = await api.ferramenta(projeto.id, "adicionar_motion", args);
      aplicarProjeto(r.projeto); registrar(r.projeto); setSujo(false);
      avisar(r.resumo);
      const novo = (r.projeto.motion || []).slice(-1)[0];
      if (novo) setSelecao("motion:" + novo.id);
    } catch (e) {
      avisar("não consegui acrescentar: " + e.message, "erro");
    } finally {
      setOcupado(null);
    }
  }, [projeto, aplicarProjeto, registrar, avisar]);

  const soltarItem = useCallback((pedido, t) => adicionarPedido(pedido, t), [adicionarPedido]);

  const renomear = useCallback(async (nome) => {
    if (!projeto) return;
    try {
      const p = await api.renomear(projeto.id, nome);
      aplicarProjeto(p); setLista(await api.projetos());
    } catch (e) { avisar("não consegui renomear: " + e.message, "erro"); }
  }, [projeto, aplicarProjeto, avisar]);

  const fecharProjeto = useCallback(() => {
    setTocando(false); setSelecao(null); setGaveta(null); setBiblioteca(null);
    setProjeto(null);
    setPalavras([]);
    recarregarLista();
  }, [recarregarLista]);

  const abrirGaveta = useCallback((qual, pedido) => {
    setGaveta(qual || "agente");
    if (pedido) setPedidoIA({ ...pedido, em: Date.now() });
  }, []);

  // ---------------------------------------------------- meus estilos ----
  const recarregarMeusEstilos = useCallback(() => {
    api.estilosMeus().then((d) => setMeusEstilos(d.estilos || [])).catch(() => { });
  }, []);
  useEffect(() => {
    if (biblioteca === "modelos") recarregarMeusEstilos();
  }, [biblioteca, recarregarMeusEstilos]);
  const salvarMeuEstilo = useCallback(async (versao, nome) => {
    if (!projeto?.id || !versao) return;
    try {
      const e = await api.salvarEstilo(projeto.id, versao, nome);
      avisar(`Estilo '${e.nome || nome}' salvo`);
      recarregarMeusEstilos();
    } catch (e) { avisar("não consegui salvar o estilo: " + e.message, "erro"); }
  }, [projeto?.id, avisar, recarregarMeusEstilos]);

  // ---------------------------------------------- versoes do agente ----
  useEffect(() => {
    if (!projeto?.id) return;
    api.agenteVersoes(projeto.id).then((d) => setVersoesIA(d.versoes || []))
      .catch((e) => { setVersoesIA([]); avisar("não consegui listar as versões da IA: " + e.message, "erro"); });
  }, [projeto?.id, avisar]);

  useEffect(() => {
    if (!projeto?.id || !versaoIA) { setEdicaoIA(null); return undefined; }
    let vivo = true;
    api.agenteVersao(projeto.id, versaoIA).then((e) => { if (vivo) setEdicaoIA(e); })
      .catch((e) => avisar("não consegui ler a versão " + versaoIA + ": " + e.message, "erro"));
    return () => { vivo = false; };
  }, [projeto?.id, versaoIA, avisar]);

  const escolherVersaoIA = useCallback((v) => {
    setTocando(false); setSelecao(null); setTempoVersao(0); setAlvoVersao(null); setVersaoIA(v);
  }, []);

  const abrirProjetoOriginal = useCallback(async (info) => {
    if (!info?.projeto) return;
    try {
      await abrir(info.projeto);
      if (info.versao) escolherVersaoIA(info.versao);
    } catch (e) {
      avisar("não consegui abrir o projeto original: " + e.message, "erro");
    }
  }, [abrir, escolherVersaoIA, avisar]);

  const aoVersoesIA = useCallback((lista, nova) => {
    setVersoesIA(lista || []);
    if (nova) escolherVersaoIA(nova);
  }, [escolherVersaoIA]);

  // Gravação ainda dentro dos 700 ms vai agora: o backend guarda o estado do
  // editor (modo-mao) ou converte o project.json (salvar-mao) a partir do
  // DISCO, então o que a pessoa acabou de mexer tem de estar lá antes.
  const gravarPendente = useCallback(async () => {
    clearTimeout(timerSalvar.current);
    const p = pendente.current;
    if (p) await gravar(p);
  }, [gravar]);

  // "Ajustar à mão": o MESMO projeto entra no modo à mão partindo da versão
  // (contrato, seção 2). Sem projeto novo e sem mexer na lista de projetos;
  // a gaveta da IA fica como estava. O desfazer recomeça aqui, como no abrir:
  // voltar para antes da conversão misturaria dois estados do projeto.
  const ajustarAMao = useCallback(async (v) => {
    if (!projeto?.id) return;
    setAjustandoIA(true);
    try {
      await gravarPendente();
      const p = prepararModoMao(await api.modoMao(projeto.id, v));
      setTocando(false); setSelecao(null); setTempoAtual(0);
      setVersaoIA(null); setEdicaoIA(null);
      aplicarProjeto(p);
      historico.current = { pilha: [JSON.stringify(p)], pos: 0 };
      sincronizarHistorico();
      setSujo(false);
      avisar(`modo à mão: partindo da ${v} — mexa nas camadas e salve a versão`);
    } catch (e) {
      avisar("não consegui abrir a versão no editor: " + e.message, "erro");
    } finally {
      setAjustandoIA(false);
    }
  }, [projeto?.id, gravarPendente, aplicarProjeto, sincronizarHistorico, avisar]);

  const salvarMao = useCallback(async () => {
    if (!projeto?.id) return;
    setSalvandoMao(true);
    try {
      await gravarPendente();
      const r = await api.salvarMao(projeto.id);
      setVersoesIA(r.versoes || []);
      avisar(`${r.rotulo || r.versao + " à mão"} salva — exporte para gerar o vídeo`);
    } catch (e) {
      avisar("não consegui salvar a versão à mão: " + e.message, "erro");
    } finally {
      setSalvandoMao(false);
    }
  }, [projeto?.id, gravarPendente, avisar]);

  // "Sair do modo à mão": o backend guarda as mudanças como vN à mão (se
  // houver) e devolve o projeto fora do modo. O desfazer recomeça, como no
  // ajustarAMao, e o player mostra a versão mais nova da lista.
  const sairModoMao = useCallback(async () => {
    if (!projeto?.id) return;
    setSaindoMao(true);
    try {
      await gravarPendente();
      const r = await sairDoModoMao(api, projeto.id);
      const p = r.projeto;
      setTocando(false); setSelecao(null); setTempoAtual(0);
      if (p) {
        aplicarProjeto(p);
        historico.current = { pilha: [JSON.stringify(p)], pos: 0 };
        sincronizarHistorico();
        setSujo(false);
      }
      setVersoesIA(r.versoes);
      if (r.aviso) avisar(r.aviso);
      if (r.mostrar) escolherVersaoIA(r.mostrar); else setVersaoIA(null);
    } catch (e) {
      avisar("não consegui sair do modo à mão: " + e.message, "erro");
    } finally {
      setSaindoMao(false);
    }
  }, [projeto?.id, gravarPendente, aplicarProjeto, sincronizarHistorico, avisar, escolherVersaoIA]);

  // Esc fecha o que estiver aberto, do mais perto para o mais longe: modal
  // (FecharComEsc), selecao, gaveta da IA, biblioteca. Toda tela tem saida.
  useEffect(() => {
    const k = (e) => {
      if (e.key !== "Escape" || modal || digitando(e)) return;
      if (selecao) { setSelecao(null); return; }
      if (gaveta) { setGaveta(null); return; }
      if (biblioteca) setBiblioteca(null);
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [modal, selecao, gaveta, biblioteca]);

  // -------------------------------------------------------------- vista ----
  // Redesenho de 12/10/2026: uma barra de cima, trilho de bibliotecas a
  // esquerda, preview no centro, propriedades a direita, gaveta da IA ao
  // lado do video (nunca por cima), timeline embaixo; inicio com cards.
  const trilhasVivas = { V1: {}, A1: {}, EL: {}, CC: {}, ...(projeto?.trilhas || {}) };
  const elOcultos = !!trilhasVivas.EL.oculta;
  const projetoVisivel = projeto && trilhasVivas.CC.oculta
    ? { ...projeto, legenda: { ...(projeto.legenda || {}), ativa: false } } : projeto;
  const bib = BIBLIOTECAS.find((b) => b.id === biblioteca);

  // portão da ativação: depois de TODOS os hooks (um return antes deles
  // quebraria a ordem dos hooks quando a ativação mudar)
  if (ativacao === null) return <div className="h-screen bg-vox-fundo" />;
  if (precisaAtivar(ativacao)) {
    return <AtivarVox api={api} ativacao={ativacao} aoLiberar={setAtivacao} />;
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-vox-fundo text-zinc-200" data-modo={projeto ? "editor" : "inicio"}>
      <Cabecalho {...{
        saude, projeto, sujo, salvando, navegavel, andarHistorico, configIA,
        aoSalvar: () => gravar(projeto),
        aoExportar: () => setModal("exportar"),
        aoApresentar: () => setModal("apresentacao"),
        aoConfigurar: () => setModal("config"),
        aoRenomear: renomear,
        atualizacao,
        gaveta, aoGaveta: () => (gaveta ? setGaveta(null) : abrirGaveta("agente")),
      }} />

      <div className="flex min-h-0 flex-1">
        {!projeto ? (
          <TelaInicio lista={lista} carregando={carregandoLista} erro={erroLista}
            aoAbrir={abrir} aoImportar={importar} importando={ocupado === "importar"}
            atualizacao={atualizacao}
            urlCapa={(p) => (p.etapas?.galeria ? api.arquivo(p.id, "thumbnails", "frame_base.png") : null)}
            aoApagar={async (p) => {
              if (!confirm(`Apagar o projeto "${p.nome}"? O vídeo original vai junto.`)) return;
              try { await api.apagar(p.id); setLista(await api.projetos()); }
              catch (e) { avisar("não consegui apagar: " + e.message, "erro"); }
            }}
            aoTentarDeNovo={recarregarLista} />
        ) : (
          <>
            <Trilho atual={biblioteca} aoEscolher={setBiblioteca} aoInicio={fecharProjeto}
              gaveta={gaveta} aoGaveta={(g) => (g ? abrirGaveta(g) : setGaveta(null))} temProjeto />

            {bib && (
              <aside className="flex w-[300px] shrink-0 flex-col border-r border-zinc-800 bg-zinc-900" data-biblioteca-painel={bib.id}>
                <div className="flex h-11 shrink-0 items-center gap-2 border-b border-zinc-800 px-3">
                  <bib.icone t={15} className="text-emerald-300" />
                  <p className="min-w-0 flex-1 truncate text-[13px] font-semibold text-zinc-100">{bib.nome}</p>
                  <button onClick={() => setBiblioteca(null)} title="Fechar (Esc)" aria-label="Fechar a biblioteca"
                    className="grid h-7 w-7 place-items-center rounded-r1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-100">
                    <Ic.Fechar t={14} />
                  </button>
                </div>
                <div className="min-h-0 flex-1 overflow-y-auto">
                  {biblioteca === "midia" && (
                    <>
                      <BarraEtapas projeto={projeto} ocupado={ocupado} aoIrPara={(a) => setBiblioteca(a === "estilos" ? "legendas" : a)}
                        aoTranscrever={transcrever} aoAuto={editarAuto}
                        aoExportar={() => setModal("exportar")} />
                      <SeletorFormato formatos={caps?.formatos}
                        atual={projeto.formato || "9:16"}
                        video={projeto.video}
                        aoEscolher={(f) => { mudar({ formato: f }); avisar(`formato ${f}`); }} />
                      <Secao titulo="B-roll e cenas">
                        <div className="grid grid-cols-2 gap-1.5">
                          <Botao variante="normal" onClick={() => addCena("cobrir")} dica="Cobre o vídeo no trecho escolhido, como um corte de B-roll.">Vídeo/imagem na tela</Botao>
                          <Botao variante="normal" onClick={() => addCena("atras")} dica="Entra no fundo, com a pessoa recortada na frente.">Cena atrás</Botao>
                        </div>
                      </Secao>
                      <EdicaoIA auto={projeto.auto} aoMudar={(p) => mudar({ auto: p })}
                        silencios={silencios} analisando={ocupado === "silencios"}
                        aoAnalisar={medirSilencios} aoAuto={editarAuto}
                        rodandoAuto={ocupado === "auto"} somenteImagem
                        remotion={remotion} aoInstalarRemotion={() => setPrimeiraAbertura(true)} />
                      <CaixaPrompt aoInterpretar={interpretarPedido}
                        aoAplicar={aplicarPedido} resultado={leitura}
                        ocupado={ocupado === "prompt"}
                        aoLimpar={() => setLeitura(null)} />
                      <Secao titulo="Outro vídeo">
                        <ZonaImportar importar={importar} ocupado={ocupado} />
                      </Secao>
                    </>
                  )}
                  {(biblioteca === "motion" || biblioteca === "cards" || biblioteca === "texto") && (
                    <>
                      <BibliotecaMotion grupo={biblioteca} tempoAtual={tempoAtual} duracao={projeto.video?.duracao || 0}
                        aoAdicionar={adicionarPedido} ocupado={ocupado}
                        bloqueio={remotion?.pronto === false ? (remotion.bloqueio || remotion.motivo) : null}
                        aoInstalar={() => setPrimeiraAbertura(true)}
                        aoPesquisarNoticia={() => abrirGaveta("agente", { texto: "Pesquisa notícias sobre o assunto do vídeo e me mostra" })}
                        projeto={projeto} edicao={versaoIA ? (edicaoIA || { camadas: [] }) : null}
                        aoIr={(t, chave) => { setTocando(false); setTempoAtual(t); if (chave) setSelecao(chave); }}
                        aoIrVersao={(t) => { setTempoVersao(t); setAlvoVersao({ t, em: Date.now() }); }}
                        aoPedirIA={(texto) => abrirGaveta("agente", { texto })}
                        catalogo={catalogoMotion.catalogo} carregando={catalogoMotion.carregando}
                        erro={catalogoMotion.erro} aoTentarDeNovo={catalogoMotion.recarregar} />
                      {biblioteca === "motion" && (
                        <PainelElementos catalogo={catalogoEl}
                          elementos={projeto.elementos || []}
                          selecao={selecao?.startsWith?.("elemento:") ? selecao.slice(9) : null}
                          aoSelecionar={(id) => setSelecao("elemento:" + id)}
                          aoAdicionar={addElemento}
                          aoMudar={mudarElemento}
                          aoRemover={removerElemento}
                          aoEspiar={setElEspiado}
                          urlIcone={api.iconePng}
                          tempoAtual={tempoAtual}
                          duracao={projeto.video?.duracao || 0} />
                      )}
                      {biblioteca === "texto" && (
                        <PainelMarca tempoAtual={tempoAtual} marca={projeto.marca}
                          aoMudar={(p) => mudar({ marca: p })}
                          aoEnviarLogo={(f) => enviarMidia(f, "logo")}
                          enviando={ocupado === "midia"} />
                      )}
                    </>
                  )}
                  {biblioteca === "legendas" && (
                    <>
                      <div className="flex gap-1 border-b border-zinc-800 px-3 py-2">
                        {[["estilo", "Aparência"], ["texto", "Transcrição"]].map(([k, r]) => (
                          <button key={k} onClick={() => setSubLegenda(k)} aria-pressed={subLegenda === k}
                            className={`rounded-r1 px-2.5 py-1 text-[11px] transition
                              ${subLegenda === k
                                ? "bg-zinc-800 text-zinc-100"
                                : "text-zinc-500 hover:text-zinc-300"}`}>{r}</button>
                        ))}
                      </div>
                      {subLegenda === "estilo" ? (
                        <>
                          <Galeria projeto={projeto} estilos={estilos}
                            atual={projeto.legenda?.estilo} aoEscolher={escolherEstilo}
                            aoEspiar={setEspiado}
                            palavras={palavras} temFrame={temFrame}
                            aoGerarFrame={gerarGaleria} gerando={ocupado === "galeria"}
                            presets={presets}
                            aoAplicarPreset={async (slug) => {
                              const p = await api.aplicarPreset(projeto.id, slug);
                              aplicarProjeto(p); avisar("preset aplicado");
                            }}
                            aoSalvarPreset={async (nome) => {
                              await api.salvarPreset({ ...projeto, nome });
                              setPresets(await api.presets()); avisar("preset salvo");
                            }}
                            aoApagarPreset={async (slug) => {
                              await api.apagarPreset(slug);
                              setPresets(await api.presets());
                            }} />
                          <EditorLegenda preset={preset} aoMudar={mudarPreset}
                            ativa={projeto.legenda?.ativa !== false}
                            aoAtivar={(v) => mudar({ legenda: { ativa: v } })}
                            aoSalvarPadrao={salvarPadrao} />
                        </>
                      ) : (
                        <Transcricao palavras={palavras} aoMudar={salvarTranscricao}
                          preset={preset} tempoAtual={tempoAtual}
                          aoMudarTempo={setTempoAtual} aoTranscrever={transcrever}
                          transcrevendo={ocupado === "transcrever"} salvando={salvando} />
                      )}
                    </>
                  )}
                  {biblioteca === "audio" && (
                    <PainelAudio auto={projeto.auto} aoMudar={(p) => mudar({ auto: p })}
                      silencios={silencios} analisando={ocupado === "silencios"}
                      aoAnalisar={medirSilencios} />
                  )}
                  {biblioteca === "fundo" && (
                    <PainelFundo fundo={{ ...FUNDO_PADRAO, ...(projeto.fundo || {}) }}
                      aoMudar={(p) => mudar({ fundo: p })}
                      aoEnviarArquivo={enviarMidia} enviando={ocupado === "midia"}
                      estadoRecorte={estadoRecorte}
                      cenas={projeto.cenas || []}
                      aoMudarCenas={(c) => mudar({ cenas: c })}
                      tempoAtual={tempoAtual}
                      duracao={projeto.video?.duracao || 0} />
                  )}
                  {biblioteca === "modelos" && (
                    <>
                      {remotion?.pronto === false && (
                        <BloqueioRemotion estado={remotion} aoInstalar={() => setPrimeiraAbertura(true)} className="mb-2" />
                      )}
                      <GaleriaModelos modelos={modelos} estilos={estilos} atual={projeto.modelo}
                        ocupado={ocupado} meusEstilos={meusEstilos} miniaturaEstilo={api.miniaturaEstiloMeu}
                        // quem aplica modelo/estilo agora é o agente: abre o Editar com IA e já envia
                        aoPedir={(texto) => abrirGaveta("agente", { texto, enviar: true })}
                        aoApagarEstilo={async (e) => {
                          try {
                            await api.apagarEstiloMeu(e.id);
                            recarregarMeusEstilos(); avisar(`estilo "${e.nome}" apagado`);
                          } catch (err) { avisar("não consegui apagar: " + err.message, "erro"); }
                        }}
                        aoSalvar={async (nome) => {
                          try {
                            await api.salvarModelo(projeto.id, nome);
                            setModelos((await api.modelos()).modelos); avisar(`modelo "${nome}" salvo`);
                          } catch (e) { avisar("não consegui salvar o modelo: " + e.message, "erro"); }
                        }}
                        aoApagar={async (m) => {
                          try {
                            await api.apagarModelo(m.id);
                            setModelos((await api.modelos()).modelos); avisar(`modelo "${m.nome}" apagado`);
                          } catch (e) { avisar("não consegui apagar: " + e.message, "erro"); }
                        }} />
                      <TresVersoes versoes={versoes} atual={projeto.versao}
                        aoEscolher={escolherVersao} ocupado={!!ocupado}
                        previas={Object.fromEntries(
                          (projeto.previas?.itens || []).map((x) => [x.id, x.arquivo]))}
                        aoGerarPrevias={() => {
                          if (projeto.previas?.itens?.length) setComparando(true);
                          else gerarPrevias();
                        }}
                        gerando={ocupado === "previas"} />
                    </>
                  )}
                </div>
              </aside>
            )}

            <div className="flex min-w-0 flex-1 flex-col">
              <div className="flex min-h-0 flex-1">
                {comparando && projeto.previas?.itens?.length ? (
                  <Comparador versoes={versoes}
                    previas={Object.fromEntries(
                      (projeto.previas?.itens || []).map((x) => [x.id, x.arquivo]))}
                    urlPrevia={(nome) => api.arquivo(projeto.id, "thumbnails", nome)}
                    atual={projeto.versao} ocupado={!!ocupado}
                    aoEscolher={(vid) => { escolherVersao(vid); setComparando(false); }}
                    aoFechar={() => setComparando(false)} />
                ) : (
                  <div className="relative flex min-w-0 flex-1 flex-col">
                    <AvisoProjetoAntigo info={projeto.projeto_antigo_mao} aoAbrir={abrirProjetoOriginal} />
                    <BarraVersoes versoes={versoesIA} atual={versaoIA} base={projeto.modo_mao?.base}
                      aoEscolher={escolherVersaoIA}
                      aoEditor={() => setVersaoIA(null)} aoAjustar={ajustarAMao} ajustando={ajustandoIA}
                      aoSalvarEstilo={salvarMeuEstilo} />
                    {!versaoIA && (
                      <BarraModoMao modo={projeto.modo_mao} aoSalvar={salvarMao} salvando={salvandoMao}
                        aoSair={sairModoMao} saindo={saindoMao} />
                    )}
                    {versaoIA ? (
                      <PlayerVersao versao={versaoIA} tempo={tempoVersao} aoTempo={setTempoVersao} alvo={alvoVersao}
                        url={api.agenteArquivo(projeto.id, `versoes/${versaoIA}/final.mp4`)} />
                    ) : (
                    <Preview
                      projeto={projetoVisivel} preset={preset} palavras={palavras}
                      urlVideo={projeto.etapas?.proxy ? urlProxy : urlParcial}
                      prontoAte={!projeto.etapas?.proxy && preparandoAqui ? preparo.prontoAte : null}
                      semVideo={preparandoAqui || !preparo ? "Preparando o vídeo…" : "Vídeo ainda não preparado."}
                      aoMudarPreset={mudarPreset}
                      aoMudarMarca={(p) => mudar({ marca: p })}
                      selecao={selecao} aoSelecionar={setSelecao}
                      tempoAtual={tempoAtual} aoMudarTempo={setTempoAtual}
                      tocando={tocando} aoTocar={setTocando}
                      fundo={fundoVivo} cenas={elOcultos ? [] : cenasVivas} marca={marcaViva}
                      elementos={elOcultos ? [] : (projeto.elementos || [])} elEspiado={elEspiado}
                      elementos3d={elOcultos ? [] : tresDVivos}
                      motion={elOcultos ? [] : motionVivo}
                      selos={selosVivos}
                      aoMudar3d={mudar3d} aoMudarMotion={mudarMotion}
                      rosto={rosto} mostrarRosto={mostrarRosto} aoMostrarRosto={() => setMostrarRosto((v) => !v)}
                      aoMudarElemento={mudarElemento}
                      aoApagarSelecao={ops.excluirSelecionado}
                      aoEstadoRecorte={setEstadoRecorte}
                      aoTranscrever={transcrever}
                      qualidade={projeto.preview?.qualidade || "alta"}
                      aoMudarQualidade={mudarPreview}
                      refazendo={ocupado === "proxy"}
                      infoProxy={projeto.proxy}
                      mudo={!!trilhasVivas.A1.muda}
                      aoSoltar={soltarItem}
                    />
                    )}
                  </div>
                )}

                {gaveta && (
                  <GavetaIA aoFechar={() => setGaveta(null)} projeto={projeto} api={api}
                    aoConfigurar={() => setModal("config")} pedidoInicial={pedidoIA}
                    versaoAtual={versaoIA} aoVersoes={aoVersoesIA} />
                )}

                {!gaveta && (
                  <aside className="flex w-[300px] shrink-0 flex-col border-l border-zinc-800 bg-zinc-900">
                    <PainelPropriedades camada={camadaSel} aoMudar={mudarCamadaSel}
                      aoFechar={() => setSelecao(null)} aoApagar={ops.excluirSelecionado}
                      aoDuplicar={camadaSel && camadaSel.tipo !== "marca" && camadaSel.tipo !== "legenda" ? duplicarCamadaSel : null}
                      formato={projeto.formato || "9:16"} formatos={caps?.formatos}
                      aoFormato={(f) => { mudar({ formato: f }); avisar(`formato ${f}`); }}
                      aoAbrirBiblioteca={setBiblioteca}
                      resumo={resumo} aoTranscrever={transcrever} transcrevendo={ocupado === "transcrever"} bloqueado={!!ocupado} />
                  </aside>
                )}
              </div>

              <Divisor altura={alturaTimeline} aoMudar={setAlturaTimeline} />
              <div className="shrink-0" style={{ height: alturaTimeline }}>
                {versaoIA ? (
                  <TimelineVersao edicao={edicaoIA} tempo={tempoVersao}
                    aoBuscar={(t) => { setTempoVersao(t); setAlvoVersao({ t, em: Date.now() }); }} />
                ) : (
                <Timeline projeto={projeto} preset={preset} palavras={palavras}
                  tempoAtual={tempoAtual} aoMudarTempo={setTempoAtual}
                  cortes={projeto.cortes || []}
                  aoMudarCortes={(c) => mudar({ cortes: c })}
                  selecao={selecao} aoSelecionar={setSelecao} ops={ops}
                  api={api} trilhas={trilhasVivas} aoMudarTrilhas={(t) => mudar({ trilhas: t })}
                  aoMudarAudio={(patch) => mudar(patch)}
                  aoAdicionarParte={() => { setTocando(false); setModal("parte"); }}
                  aoSoltar={soltarItem}
                  aoMais={(t) => { setTempoAtual(t); setBiblioteca("motion"); }}
                  menu={{
                    aoAdicionarCena: addCena,
                    aoAdicionarElemento: () => setBiblioteca("motion"),
                    aoTranscrever: transcrever,
                    aoImportar: importar,
                    temTranscricao: !!projeto.etapas?.transcricao,
                    ocupado: !!ocupado,
                  }} />
                )}
              </div>
            </div>
          </>
        )}
      </div>

      {projeto && preparo && preparo.pid === projeto.id && (
        <div className={`pointer-events-none fixed left-1/2 z-40 -translate-x-1/2 ${
          ocupado && ocupado !== "proxy" && tarefa ? "bottom-20" : "bottom-4"}`}>
          <AvisoPreparando estado={preparo.estado} progresso={preparo.progresso}
            etaS={preparo.etaS} aoCancelar={cancelarPreparo}
            aoTentarDeNovo={() => prepararCopia(projeto.id)} />
        </div>
      )}
      {ocupado && ocupado !== "proxy" && tarefa && (
        <div className="pointer-events-none fixed bottom-4 left-1/2 z-40 -translate-x-1/2
          rounded-r2 border border-zinc-700 bg-zinc-900/95 px-4 py-2 shadow-2xl">
          <p className="text-[11px] text-zinc-300">
            {tarefa.etapas?.[tarefa.etapa]?.nome} —{" "}
            <span className="text-zinc-500">{tarefa.mensagem}</span>
          </p>
          <div className="mt-1.5 h-1 w-56 overflow-hidden rounded-full bg-zinc-800">
            <div className="h-full bg-emerald-400 transition-all"
              style={{ width: `${Math.round((tarefa.progresso || 0) * 100)}%` }} />
          </div>
        </div>
      )}

      {recado && (
        <div className={`fixed bottom-4 right-4 z-50 max-w-sm rounded-r2 border px-3 py-2
          text-[11px] shadow-2xl
          ${recado.tipo === "erro" ? "border-red-500/40 bg-red-950/90 text-red-200"
            : "border-emerald-500/40 bg-emerald-950/90 text-emerald-200"}`}>
          {recado.txt}
        </div>
      )}

      {primeiraAbertura && (
        <PrimeiraAbertura estado={remotion}
          aoFechar={() => setPrimeiraAbertura(false)}
          aoInstalado={(novo) => {
            setConfigIA((c) => ({ ...(c || {}), remotion: novo }));
            setPrimeiraAbertura(false);
            avisar("Motion graphics instalado. Edição automática e modelos liberados.");
          }} />
      )}

      {/* Esc fecha qualquer modal (Configuracao, exportar, progresso). Medido
          no teste de uso real de 12/10/2026: a Configuracao so fechava pelo X. */}
      {modal && <FecharComEsc aoFechar={() => { setModal(null); if (modal === "progresso") setTarefa(null); }} />}
      {modal === "config" && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4"
          onClick={(e) => e.target === e.currentTarget && setModal(null)}>
          <PainelConfig api={api} aoFechar={() => setModal(null)}
            aoMudar={setConfigIA}
            aoAtivacao={(a) => { setModal(null); setAtivacao(a); }} />
        </div>
      )}
      {modal === "parte" && projeto && (
        <DialogoParte projeto={projeto} palavras={palavras} tempoAtual={tempoAtual}
          aoAplicar={(serie) => mudar({ serie })} aoFechar={() => setModal(null)} />
      )}
      {modal === "apresentacao" && projeto && (
        <Apresentacao projeto={projeto} resumo={resumo} aoFechar={() => setModal(null)} />
      )}
      {modal === "exportar" && (
        <ModalExportar projeto={projeto} capacidades={caps} versao={versaoIA}
          duracaoVersao={versoesIA.find((v) => v.versao === versaoIA)?.duracao ?? edicaoIA?.duracao_saida}
          aoFechar={() => setModal(null)}
          aoExportar={(opc) => exportar(opc)} />
      )}
      {dicaGravacao && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/60" data-dica-gravacao>
          <div className="w-[420px] max-w-[92vw] rounded-xl border border-zinc-700 bg-zinc-900 p-5 shadow-2xl">
            <p className="text-[13px] font-semibold text-zinc-100">Dica para editar mais rápido</p>
            <p className="mt-2 text-[12px] leading-relaxed text-zinc-300">{dicaGravacao}</p>
            <div className="mt-4 flex justify-end">
              <button type="button" onClick={() => setDicaGravacao(null)}
                className="rounded-md bg-emerald-500 px-3 py-1.5 text-[12px] font-medium text-zinc-950 hover:bg-emerald-400">
                Entendi
              </button>
            </div>
          </div>
        </div>
      )}
      {modal === "progresso" && (
        <ModalProgresso tarefa={tarefa} projeto={projeto} versao={versaoIA}
          aoFechar={() => { setModal(null); setTarefa(null); }}
          aoCancelar={cancelarExportacao}
          aoAbrirPasta={() => api.abrirPasta(projeto.id)}
          aoNova={() => { setModal("exportar"); setTarefa(null); }} />
      )}
    </div>
  );
}


// ----------------------------------------------------------------- peças ----

/** Formato de saída: vertical, YouTube ou quadrado.
 *
 *  Trocar aqui reposiciona legenda, marca e elementos sozinho — tudo isso é
 *  guardado em porcentagem, não em pixel. O que NÃO se ajusta sozinho é o
 *  enquadramento: gravação vertical em 16:9 deixa as laterais vazias, e o
 *  aviso abaixo diz isso antes de a pessoa gastar um render para descobrir.
 */
function SeletorFormato({ formatos, atual, video, aoEscolher }) {
  const lista = formatos?.length ? formatos : [
    { id: "9:16", nome: "Vertical", onde: "Reels, TikTok, Shorts" },
    { id: "16:9", nome: "YouTube", onde: "YouTube, TV" },
    { id: "1:1", nome: "Quadrado", onde: "feed" },
  ];
  const vertical = (video?.altura || 0) > (video?.largura || 0);
  return (
    <Secao titulo="Formato de saída">
      <div className="grid grid-cols-3 gap-1.5">
        {lista.map((f) => (
          <button key={f.id} onClick={() => aoEscolher(f.id)} title={f.onde}
            className={`rounded-lg border p-2 text-center transition-colors ${
              atual === f.id
                ? "border-emerald-600 bg-emerald-950/40"
                : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"}`}>
            <span className={`mx-auto mb-1 block rounded-sm ${
              atual === f.id ? "bg-emerald-500" : "bg-zinc-600"}`}
              style={{
                width: f.id === "16:9" ? 28 : f.id === "1:1" ? 18 : 12,
                height: f.id === "16:9" ? 16 : f.id === "1:1" ? 18 : 21,
              }} />
            <span className="block text-[11px] font-medium text-zinc-200">{f.nome}</span>
            <span className="block text-[11px] text-zinc-500">{f.id}</span>
          </button>
        ))}
      </div>
      {atual === "16:9" && vertical && (
        <p className="mt-2 rounded-lg border border-amber-900/60 bg-amber-950/30
          p-2 text-[11px] leading-relaxed text-amber-300">
          A gravação é vertical. Em 16:9 sobram laterais vazias — ligue o fundo
          desfocado na aba Fundo para preenchê-las.
        </p>
      )}
    </Secao>
  );
}

function funde(dst, src) {
  const out = { ...dst };
  for (const [k, v] of Object.entries(src)) {
    const objeto = v && typeof v === "object" && !Array.isArray(v);
    // Mesma convencao do backend: dicionario VAZIO significa "limpe isto".
    // Sem ela trocar de estilo arrastava os ajustes do estilo anterior, e o
    // card da galeria deixava de corresponder ao que saia no video.
    const fundir = objeto && Object.keys(v).length > 0
      && dst[k] && typeof dst[k] === "object" && !Array.isArray(dst[k]);
    out[k] = fundir ? funde(dst[k], v) : v;
  }
  return out;
}

export function Cabecalho({ saude, projeto, sujo, salvando, navegavel, andarHistorico,
  configIA, aoSalvar, aoExportar, aoApresentar, aoConfigurar, aoRenomear, atualizacao, gaveta, aoGaveta }) {
  const [editandoNome, setEditandoNome] = useState(false);
  const [nome, setNome] = useState("");
  const confirmar = () => {
    setEditandoNome(false);
    const n = nome.trim();
    if (n && n !== projeto?.nome) aoRenomear(n);
  };
  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b border-zinc-800 bg-zinc-900 px-3" data-barra-topo>
      <span className="text-[13px] font-extrabold tracking-wide">
        VOX <span className="text-emerald-400">VIDEOS</span>
      </span>
      {/* o nome do encoder (ex.: libx264) e detalhe técnico: fica em
          Configurações > Detalhes técnicos; aqui só o aviso se o backend cair */}
      {saude && !saude.ok && (
        <span className="hidden text-[11px] text-amber-400 sm:inline">servidor fora do ar</span>
      )}
      <div className="h-5 w-px bg-zinc-800" />
      {projeto ? (
        editandoNome ? (
          <input autoFocus value={nome} onChange={(e) => setNome(e.target.value)}
            onBlur={confirmar}
            onKeyDown={(e) => { if (e.key === "Enter") confirmar(); if (e.key === "Escape") { e.stopPropagation(); setEditandoNome(false); } }}
            aria-label="nome do projeto"
            className="w-64 rounded-r1 border border-emerald-500 bg-zinc-950 px-2 py-1 text-[13px] font-semibold text-zinc-100 outline-none" />
        ) : (
          <button onClick={() => { setNome(projeto.nome || ""); setEditandoNome(true); }}
            title="Clique para renomear o projeto" data-nome-projeto
            className="flex min-w-0 items-center gap-1.5 rounded-r1 border border-transparent px-2 py-1 text-[13px] font-semibold text-zinc-100 hover:border-zinc-700">
            <span className="truncate">{projeto.nome}</span>
            <Ic.Lapis t={12} className="shrink-0 text-zinc-500" />
          </button>
        )
      ) : (
        <span className="text-[12px] text-zinc-500">Projetos</span>
      )}
      {projeto && (
        <span className={`rounded-full border px-2 py-0.5 text-[11px]
          ${salvando ? "border-zinc-700 text-zinc-400" : sujo ? "border-amber-700 text-amber-300" : "border-emerald-800 text-emerald-400"}`}
          data-salvamento={salvando ? "salvando" : sujo ? "pendente" : "salvo"}>
          {salvando ? "salvando…" : sujo ? "alterações pendentes" : "tudo salvo"}
        </span>
      )}
      <div className="flex-1" />
      {atualizacao?.disponivel && (
        <button onClick={aoConfigurar}
          title={`Versão ${atualizacao.versao} publicada. Clique para atualizar.`}
          className="rounded-full border border-amber-700/60 bg-amber-950/40 px-2 py-0.5
            text-[11px] text-amber-300 hover:bg-amber-900/40">
          atualização {atualizacao.versao} disponível
        </button>
      )}
      <IconeBotao icone={Ic.Desfazer} dica="Desfazer (Ctrl+Z)"
        onClick={() => andarHistorico(-1)} disabled={!navegavel.atras} />
      <IconeBotao icone={Ic.Refazer} dica="Refazer (Ctrl+Shift+Z)"
        onClick={() => andarHistorico(1)} disabled={!navegavel.frente} />
      <div className="h-5 w-px bg-zinc-800" />
      {/* O menu "Editar com IA": abre a gaveta ao lado do video, nunca por
          cima. Sem nome de produto de terceiro no botao; o "powered by Claude"
          fica em letra pequena dentro do painel. */}
      <button onClick={aoGaveta} disabled={!projeto}
        title="Editar com IA: um agente edita o vídeo a partir do seu pedido"
        className={`flex items-center gap-1.5 rounded-r1 border px-2.5 py-1.5 text-[12px]
          font-medium transition disabled:opacity-40
          ${gaveta
            ? "border-emerald-500 bg-emerald-500/15 text-emerald-200"
            : "border-emerald-800 text-emerald-300 hover:border-emerald-500"}`}>
        <Ic.Faisca t={13} />
        Editar com IA
      </button>
      <IconeBotao icone={Ic.Olho} dica="Apresentar ao cliente (V)" onClick={aoApresentar} disabled={!projeto} />
      <Botao variante="forte" icone={Ic.Exportar} onClick={aoExportar}
        disabled={!projeto} dica="Gera o MP4 final">Exportar</Botao>
      <IconeBotao icone={Ic.Engrenagem}
        dica={configIA?.tem_chave
          ? `Configuração (IA configurada: ${configIA.chave_disfarcada})`
          : "Configuração (configurar a chave de IA)"}
        onClick={aoConfigurar} />
      {configIA && !configIA.tem_chave && (
        <span className="-ml-2 h-1.5 w-1.5 rounded-full bg-amber-400"
          title="sem chave de IA" />
      )}
      <Botao variante="fantasma" icone={Ic.Salvar} onClick={aoSalvar}
        disabled={!projeto || (!sujo && !salvando)} dica="Salvar (Ctrl+S)">Salvar</Botao>
    </header>
  );
}

/** Zona de soltar/clicar para importar um video (biblioteca Midia). */
function ZonaImportar({ importar, ocupado }) {
  const entrada = useRef(null);
  const [sobre, setSobre] = useState(false);
  return (
    <div onDragOver={(e) => { e.preventDefault(); setSobre(true); }}
      onDragLeave={() => setSobre(false)}
      onDrop={(e) => { e.preventDefault(); setSobre(false); importar(e.dataTransfer.files?.[0]); }}
      onClick={() => entrada.current?.click()}
      className={`grid cursor-pointer place-items-center rounded-r2 border border-dashed p-4 text-center transition
        ${sobre ? "border-emerald-400 bg-emerald-500/10" : "border-zinc-700 hover:border-zinc-500"}`}>
      <Ic.Upload t={18} className="mb-1 text-zinc-500" />
      <p className="text-[11px] text-zinc-300">{ocupado === "importar" ? "importando…" : "Arraste um vídeo (abre como projeto novo)"}</p>
      <p className="text-[11px] text-zinc-600">ou clique para escolher</p>
      <input ref={entrada} type="file" accept="video/*" className="hidden"
        onChange={(e) => { importar(e.target.files?.[0]); e.target.value = ""; }} />
    </div>
  );
}

/** Ouve Esc enquanto um modal esta aberto. Na fase de captura, para ganhar
 *  dos atalhos do editor (que ignoram teclas com modal aberto). */
function FecharComEsc({ aoFechar }) {
  useEffect(() => {
    const f = (e) => { if (e.key === "Escape") { e.stopPropagation(); aoFechar(); } };
    window.addEventListener("keydown", f, true);
    return () => window.removeEventListener("keydown", f, true);
  }, [aoFechar]);
  return null;
}
