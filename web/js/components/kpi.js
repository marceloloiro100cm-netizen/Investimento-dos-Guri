// Componente de cartão KPI com bloco expansível "Como chegou" (V2-25).
import { el } from "../ui.js";

export function cartaoKpi({ rotulo, valor, nota = null, detalhe = null }) {
  return el("div", { class: "cartao kpi" },
    el("div", { class: "rotulo" }, rotulo),
    el("div", { class: "valor" }, valor),
    nota ? el("div", { class: "nota" }, nota) : null,
    detalhe ? el("details", { class: "kpi-detalhe" }, el("summary", {}, "Como chegou"), detalhe) : null);
}
