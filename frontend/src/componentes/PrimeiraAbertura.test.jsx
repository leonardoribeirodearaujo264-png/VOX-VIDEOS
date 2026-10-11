import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import PrimeiraAbertura, { ProgressoInstalacao, TermosRemotion } from "./PrimeiraAbertura.jsx";
import BloqueioRemotion from "./BloqueioRemotion.jsx";
import EdicaoIA from "./EdicaoIA.jsx";

/** O modal da primeira abertura (Remotion obrigatório) e o bloqueio nas
 *  telas que dependem dele. Render estático: a chamada à API é uma linha;
 *  o que pode quebrar calado é o texto dos termos e o botão habilitar sem
 *  aceite — e isso está aqui. */
const ESTADO = {
  pronto: false, aceito: false, instalando: null, download_estimado_mb: 220,
  aviso_licenca: "O Remotion e um software de terceiros, da Remotion AG, com licenca propria.",
  link_licenca: "https://www.remotion.pro/license",
};

describe("PrimeiraAbertura (termos do Remotion)", () => {
  it("mostra os termos, o link da licença e o que vai ser baixado", () => {
    const html = renderToStaticMarkup(<PrimeiraAbertura estado={ESTADO} aoFechar={() => {}} />);
    expect(html).toContain("Antes de começar: motion graphics (Remotion)");
    expect(html).toContain(ESTADO.aviso_licenca);
    expect(html).toContain('href="https://www.remotion.pro/license"');
    expect(html).toContain("até 3 pessoas");
    expect(html).toContain("Node.js");
    expect(html).toContain("Chrome");
    expect(html).toContain("220 MB");
    expect(html).toContain("edição automática");
    expect(html).toContain("Instalar depois");
  });

  it("'Instalar agora' nasce desabilitado e só habilita com o aceite", () => {
    const sem = renderToStaticMarkup(<TermosRemotion estado={ESTADO} aceitei={false} />);
    expect(sem).toMatch(/<button disabled=""[^>]*>Instalar agora<\/button>/);
    expect(sem).toContain('type="checkbox"');
    expect(sem).not.toContain("checked");
    const com = renderToStaticMarkup(<TermosRemotion estado={ESTADO} aceitei={true} />);
    expect(com).toMatch(/<button[^>]*>Instalar agora<\/button>/);
    expect(com).not.toMatch(/<button disabled=""[^>]*>Instalar agora<\/button>/);
    expect(com).toContain('checked=""');
    // enquanto a chamada esta no ar, nao deixa clicar duas vezes
    const ocupado = renderToStaticMarkup(<TermosRemotion estado={ESTADO} aceitei={true} ocupado />);
    expect(ocupado).toMatch(/<button disabled=""[^>]*>começando…<\/button>/);
  });

  it("sem estado da API, usa o texto padrão dos termos (nunca uma caixa vazia)", () => {
    const html = renderToStaticMarkup(<TermosRemotion estado={null} aceitei={false} />);
    expect(html).toContain("Remotion AG");
    expect(html).toContain("remotion.pro/license");
  });

  it("o progresso mostra a etapa, a mensagem, a barra e o cancelar", () => {
    const tarefa = {
      id: "t1", estado: "rodando", etapa: 3, progresso: 0.42, mensagem: "npm ci, ~160 MB",
      etapas: ["a", "b", "c", "Baixando o Remotion (npm)", "e", "f", "g", "h"].map((nome) => ({ nome })),
    };
    const html = renderToStaticMarkup(
      <ProgressoInstalacao tarefa={tarefa} downloadMb={220} aoCancelar={() => {}} />);
    expect(html).toContain("Baixando o Remotion (npm) — npm ci, ~160 MB");
    expect(html).toContain("etapa 4 de 8");
    expect(html).toContain("width:42%");
    expect(html).toContain(">Cancelar<");
    expect(renderToStaticMarkup(<ProgressoInstalacao tarefa={null} />)).toBe("");
  });
});

describe("BloqueioRemotion e o painel Edita no automático", () => {
  it("o bloqueio diz o que falta e oferece instalar", () => {
    const html = renderToStaticMarkup(<BloqueioRemotion estado={ESTADO} aoInstalar={() => {}} />);
    expect(html).toContain("Motion graphics não instalado.");
    expect(html).toContain("Edição automática e modelos precisam dele.");
    expect(html).toContain(">Instalar agora<");
    const instalando = renderToStaticMarkup(
      <BloqueioRemotion estado={{ ...ESTADO, instalando: "t1" }} aoInstalar={() => {}} />);
    expect(instalando).toContain("está sendo instalado");
    expect(instalando).toContain(">Ver progresso<");
  });

  const props = { auto: {}, aoMudar: () => {}, silencios: null, analisando: false,
    aoAnalisar: () => {}, aoAuto: () => {}, rodandoAuto: false, somenteImagem: true };
  /** A tag <button> que contém o texto (o botão tem um ícone SVG dentro). */
  const botaoEditar = (html) => {
    const m = html.match(/<button[^>]*>(?:(?!<\/button>)[\s\S])*EDITAR AUTOMATICAMENTE<\/button>/);
    expect(m, "botão de editar automaticamente não apareceu").not.toBeNull();
    return m[0].slice(0, m[0].indexOf(">") + 1);
  };

  it("sem o Remotion o botão de editar automaticamente fica desabilitado, com o bloqueio", () => {
    const html = renderToStaticMarkup(<EdicaoIA {...props} remotion={ESTADO} aoInstalarRemotion={() => {}} />);
    expect(html).toContain("Motion graphics não instalado.");
    expect(botaoEditar(html)).toContain('disabled=""');
  });

  it("com o Remotion pronto (ou sem o estado ainda) nada bloqueia", () => {
    const pronto = renderToStaticMarkup(<EdicaoIA {...props} remotion={{ ...ESTADO, pronto: true }} />);
    expect(pronto).not.toContain("Motion graphics não instalado.");
    // (a classe tem "disabled:opacity-40"; o atributo é o que importa)
    expect(botaoEditar(pronto)).not.toContain('disabled=""');
    const semEstado = renderToStaticMarkup(<EdicaoIA {...props} />);
    expect(semEstado).not.toContain("Motion graphics não instalado.");
    expect(botaoEditar(semEstado)).not.toContain('disabled=""');
  });
});
