// Componentes padronizados de estado: carregando, vazio, erro e dados desatualizados (V2-25).
import { caixa, el, esqueleto } from "../ui.js";

export function estadoCarregando(texto = "Carregando…") {
  return esqueleto(texto);
}

export function estadoVazio({ mensagem, rotuloAcao = null, href = null, aoClicar = null }) {
  let acao = null;
  if (rotuloAcao && href) {
    acao = el("a", { class: "botao secundario", href }, rotuloAcao);
  } else if (rotuloAcao && typeof aoClicar === "function") {
    acao = el("button", { type: "button", class: "secundario", onclick: aoClicar }, rotuloAcao);
  }
  return el("div", { class: "cartao estado-vazio", role: "status" },
    el("p", { class: "vazio" }, mensagem),
    acao ? el("div", { class: "acoes" }, acao) : null);
}

export function estadoErro({ mensagem, aoTentarDeNovo = null }) {
  const botao = typeof aoTentarDeNovo === "function"
    ? el("button", { type: "button", class: "fino", onclick: aoTentarDeNovo }, "Tentar de novo")
    : null;
  return caixa("erro", mensagem, botao ? " " : null, botao);
}

export function avisoDesatualizado(texto) {
  return caixa("alerta", texto);
}
