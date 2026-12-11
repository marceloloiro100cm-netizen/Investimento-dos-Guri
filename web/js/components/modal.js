// Componente de diálogo modal acessível com restauração de foco ao fechar (V2-25).
import { el } from "../ui.js";

export function abrirDialogo({ titulo, corpo, acoes = [], role = "dialog" }) {
  const origem = document.activeElement;
  const dlg = el("dialog", { class: "dialogo dialogo-curto", role, "aria-label": titulo },
    el("div", { class: "dialogo-cab" }, el("h2", {}, titulo)),
    el("div", { class: "dialogo-corpo" }, corpo),
    el("div", { class: "dialogo-pe" }, el("div", { class: "espaco" }), acoes));
  dlg.addEventListener("close", () => {
    dlg.remove();
    if (origem && origem.isConnected && typeof origem.focus === "function") origem.focus();
  });
  document.body.append(dlg);
  dlg.showModal();
  return dlg;
}
