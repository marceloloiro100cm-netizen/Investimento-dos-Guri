// Antes do app: posição que a pessoa já tinha, prejuízo a compensar e IRRF do ano ainda não abatido.
import { api } from "../api.js";
import { avisar, campo, CLASSES, el, hojeIso, ocupado, seletor } from "../ui.js";

const PREJUIZOS = [
  ["prejuizo_comum_swing", "Prejuízo em operações comuns (R$)"],
  ["prejuizo_comum_day", "Prejuízo em day trade (R$)"],
  ["prejuizo_fii", "Prejuízo em FII (R$)"],
];

function numero(nome, valor) {
  return el("input", { type: "number", name: nome, min: 0, step: "0.01", valor: valor ?? "" });
}

function formSaldos(carteira, saldos, recarregar) {
  const entradas = Object.fromEntries(PREJUIZOS.map(([k]) => [k, numero(k, saldos[k])]));
  const irrfAno = el("input", { type: "number", name: "irrf_ano", min: 1990, max: 2100, step: 1, valor: saldos.irrf_ano ?? "" });
  const irrfValor = numero("irrf_valor", saldos.irrf_valor);
  const b = el("button", { type: "submit" }, "Salvar saldos");
  const form = el("form", {}, el("h3", {}, "Saldos de antes do app"),
    el("p", { class: "suave pequeno" }, "Copie da sua última declaração ou do controle que você usava. O prejuízo de cada grupo só compensa lucro do mesmo grupo."),
    el("div", { class: "campos" }, PREJUIZOS.map(([k, rotulo]) => campo(rotulo, entradas[k])),
      campo("IRRF a compensar: ano", irrfAno), campo("IRRF a compensar: valor (R$)", irrfValor)),
    el("div", { class: "acoes" }, b));
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    ocupado(b, async () => {
      const corpo = Object.fromEntries(PREJUIZOS.map(([k]) => [k, Number(entradas[k].value) || 0]));
      corpo.irrf_ano = irrfAno.value ? Number(irrfAno.value) : null;
      corpo.irrf_valor = Number(irrfValor.value) || 0;
      await api.salvarSaldos(carteira.id, corpo);
      avisar("Saldos salvos. A apuração foi refeita.", "ok");
      await recarregar();
    });
  });
  return form;
}

function formPosicao(carteira, recarregar) {
  const ticker = el("input", { type: "text", name: "ticker", required: true, maxlength: 12, placeholder: "PETR4" });
  const classe = seletor(CLASSES, "acao", { name: "classe" });
  const qtd = el("input", { type: "number", name: "qtd", required: true, min: 0, step: "any" });
  const preco = el("input", { type: "number", name: "preco", required: true, min: 0, step: "any" });
  const data = el("input", { type: "date", name: "data", required: true, max: hojeIso() });
  const b = el("button", { type: "submit", class: "secundario" }, "Lançar posição");
  const form = el("form", {}, el("h3", {}, "Ações que você já tinha"),
    el("p", { class: "suave pequeno" }, "Use o preço médio do seu controle ou do informe de rendimentos e uma data anterior ao primeiro extrato importado. Entra como compra, marcada como posição inicial."),
    el("div", { class: "campos" }, campo("Ativo", ticker), campo("Classe", classe), campo("Quantidade", qtd),
      campo("Preço médio (R$)", preco), campo("Data", data)),
    el("div", { class: "acoes" }, b));
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    ocupado(b, async () => {
      await api.incluir(carteira.id, "movimentacoes", {
        data: data.value, ticker: ticker.value.trim().toUpperCase(), classe: classe.value, tipo: "C",
        qtd: Number(qtd.value), preco: Number(preco.value), descricao: "Posição inicial",
      });
      avisar("Posição lançada.", "ok");
      await recarregar();
    });
  });
  return form;
}

export function cartaoAntesDoApp(carteira, saldos, recarregar) {
  if (carteira.papel === "leitor") return null;
  return el("div", { class: "cartao" }, el("h2", {}, "Antes do app"),
    formPosicao(carteira, recarregar), formSaldos(carteira, saldos || {}, recarregar));
}
