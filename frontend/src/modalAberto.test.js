import { describe, expect, it } from "vitest";
import { modalAberto } from "./modalAberto.js";

describe("modalAberto", () => {
  it("vê um diálogo aria-modal; sem ele ou sem documento, não", () => {
    expect(modalAberto({ querySelector: (q) => (q === '[aria-modal="true"]' ? {} : null) })).toBe(true);
    expect(modalAberto({ querySelector: () => null })).toBe(false);
    expect(modalAberto(null)).toBe(false);
  });
});
