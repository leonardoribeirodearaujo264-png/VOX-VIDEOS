import { describe, expect, it } from "vitest";
import { definirFim, definirInicio, dividir, excluir, ripple, trechos } from "./cortes.js";

const DUR = 40;
const T = (id, inicio, fim, extra = {}) => ({ id, inicio, fim, ativo: true, ...extra });
// o resultado de "remover silencios": tres trechos mantidos
const CORTADO = [T("a", 0, 10), T("b", 14, 25), T("c", 28, 40)];

describe("operacoes que ja existiam (nao podem mudar)", () => {
  it("lista vazia e o video inteiro", () => {
    expect(trechos([], DUR)).toEqual([T("c0", 0, DUR)]);
  });

  it("dividir parte um trecho em dois e recusa ponto na borda", () => {
    const r = dividir(CORTADO, DUR, 20);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [14, 20], [20, 25], [28, 40]]);
    expect(dividir(CORTADO, DUR, 12)).toBeNull();            // no buraco
    expect(dividir(CORTADO, DUR, 14.02)).toBeNull();         // colado na borda
  });

  it("excluir recusa o ultimo trecho; ripple puxa os seguintes", () => {
    expect(excluir([T("x", 0, 5)], DUR, "x")).toBeNull();
    expect(ripple(CORTADO, DUR, "b").map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [28 - 11, 40 - 11]]);
  });
});

describe("Inicio aqui: corta o comeco SEM perder os cortes que ja existem", () => {
  it("dentro de um trecho: encolhe esse e descarta so o que ficou antes", () => {
    const r = definirInicio(CORTADO, DUR, 18);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[18, 25], [28, 40]]);   // ANTES: [[18, 40]]
  });

  it("no buraco entre dois trechos: o proximo comeca inteiro", () => {
    const r = definirInicio(CORTADO, DUR, 12);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[14, 25], [28, 40]]);
  });

  it("antes de tudo: nada muda", () => {
    const r = definirInicio(CORTADO, DUR, 0);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [14, 25], [28, 40]]);
  });

  it("sem cortes (video inteiro) continua dando um trecho so", () => {
    const r = definirInicio([], DUR, 5);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[5, DUR]]);
  });

  it("no ultimo instante do ultimo trecho: devolve null em vez de apagar o video", () => {
    expect(definirInicio(CORTADO, DUR, 39.99)).toBeNull();
  });

  it("depois de todos os cortes (buraco no fim): devolve null", () => {
    expect(definirInicio([T("a", 0, 10), T("b", 14, 25)], DUR, 30)).toBeNull();
  });

  it("t exatamente na borda de um trecho", () => {
    const na_borda = (t) => definirInicio(CORTADO, DUR, t).map((c) => [c.inicio, c.fim]);
    expect(na_borda(10)).toEqual([[14, 25], [28, 40]]);       // fim do 1o: ele sai
    expect(na_borda(14)).toEqual([[14, 25], [28, 40]]);       // inicio do 2o: fica inteiro
    expect(na_borda(25)).toEqual([[28, 40]]);
  });

  it("nao apaga um trecho curto que esta todo depois do cursor", () => {
    const lista = [T("a", 0, 10), T("b", 14, 14.08)];         // `dividir` aceita pedacos de 0,05 s
    expect(definirInicio(lista, DUR, 13.99).map((c) => [c.inicio, c.fim])).toEqual([[14, 14.08]]);
  });

  it("descarta o que sobraria menor que 0,1 s do trecho aparado", () => {
    expect(definirInicio(CORTADO, DUR, 24.95).map((c) => [c.inicio, c.fim])).toEqual([[28, 40]]);
  });

  it("se so restarem trechos inativos, devolve null (a saida teria duracao zero)", () => {
    const lista = [T("a", 0, 10), T("b", 14, 25, { ativo: false })];
    expect(definirInicio(lista, DUR, 18)).toBeNull();
  });

  it("video inteiro com o cursor no fim devolve null", () => {
    expect(definirInicio([], DUR, DUR - 0.05)).toBeNull();
  });

  it("nao altera a lista original", () => {
    const copia = JSON.parse(JSON.stringify(CORTADO));
    definirInicio(CORTADO, DUR, 18);
    expect(CORTADO).toEqual(copia);
  });

  it("preserva id e ativo dos trechos que nao foram tocados", () => {
    const r = definirInicio([T("a", 0, 10), T("b", 14, 25, { ativo: false })], DUR, 5);
    expect(r.map((c) => c.id)).toEqual(["a", "b"]);
    expect(r[1].ativo).toBe(false);
  });
});

describe("Fim aqui: corta o final SEM perder os cortes que ja existem", () => {
  it("dentro de um trecho: encolhe esse e descarta so o que veio depois", () => {
    const r = definirFim(CORTADO, DUR, 20);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [14, 20]]);    // ANTES: [[0, 20]]
  });

  it("no buraco entre dois trechos: o anterior fica inteiro", () => {
    const r = definirFim(CORTADO, DUR, 26);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [14, 25]]);
  });

  it("depois de tudo: nada muda", () => {
    const r = definirFim(CORTADO, DUR, DUR);
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [14, 25], [28, 40]]);
  });

  it("antes de todos os cortes (buraco no comeco): devolve null", () => {
    expect(definirFim([T("b", 14, 25), T("c", 28, 40)], DUR, 5)).toBeNull();
  });

  it("t exatamente na borda de um trecho", () => {
    const na_borda = (t) => definirFim(CORTADO, DUR, t).map((c) => [c.inicio, c.fim]);
    expect(na_borda(25)).toEqual([[0, 10], [14, 25]]);        // fim do 2o: fica inteiro
    expect(na_borda(28)).toEqual([[0, 10], [14, 25]]);        // inicio do 3o: ele sai
    expect(na_borda(14)).toEqual([[0, 10]]);
  });

  it("nao apaga um trecho curto que esta todo antes do cursor", () => {
    const lista = [T("a", 0, 0.08), T("b", 14, 25)];
    expect(definirFim(lista, DUR, 20).map((c) => [c.inicio, c.fim])).toEqual([[0, 0.08], [14, 20]]);
  });

  it("nao apaga um trecho curto que termina logo antes do cursor", () => {
    const lista = [T("a", 0, 10), T("b", 14, 14.08)];         // todo antes de t = 14,09
    expect(definirFim(lista, DUR, 14.09).map((c) => [c.inicio, c.fim])).toEqual([[0, 10], [14, 14.08]]);
  });

  it("se so restarem trechos inativos, devolve null", () => {
    const lista = [T("a", 0, 10, { ativo: false }), T("b", 14, 25)];
    expect(definirFim(lista, DUR, 12)).toBeNull();
  });

  it("preserva id e ativo dos trechos que nao foram tocados", () => {
    const r = definirFim([T("a", 0, 10, { ativo: false }), T("b", 14, 25)], DUR, 20);
    expect(r.map((c) => [c.id, c.ativo])).toEqual([["a", false], ["b", true]]);
  });

  it("sem cortes (video inteiro) continua dando um trecho so", () => {
    expect(definirFim([], DUR, 30).map((c) => [c.inicio, c.fim])).toEqual([[0, 30]]);
  });

  it("antes do comeco de tudo: devolve null em vez de apagar o video", () => {
    expect(definirFim(CORTADO, DUR, 0.05)).toBeNull();
  });

  it("nao deixa sobrar um trecho menor que 0,1 s", () => {
    const r = definirFim(CORTADO, DUR, 14.05);                 // sobraria 0,05 s do trecho b
    expect(r.map((c) => [c.inicio, c.fim])).toEqual([[0, 10]]);
  });
});
