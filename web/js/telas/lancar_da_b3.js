// Formulários curtos que saem da conferência com a Posição da B3: o que a B3 já informa vem
// preenchido e a pessoa completa só o que a B3 não tem (preço médio; valor aplicado e taxa).
import { api } from "../api.js";
import { avisar, campo, CLASSES, el, entradaDecimal, hojeIso, lerNumero, ocupado, seletor, TIPOS_RF } from "../ui.js";

const semAcento = (t) => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase();

// "DI", "CDI", "SELIC" -> pós; "IPCA" -> IPCA+; "PRE", "PRÉ", "PREFIXADO" -> prefixado
export function tipoDoIndexador(indexador) {
  const t = semAcento(indexador);
  if (t.includes("IPCA")) return "ipca";
  if (t.startsWith("PRE")) return "pre";
  return "pos";
}

export const isentoPeloNome = (nome) => /\b(LCI|LCA|CRI|CRA|LIG|DEBENTURE INCENTIVADA)\b/.test(semAcento(nome));

function numeroValido(entrada, rotulo, maiorQueZero = true) {
  const v = lerNumero(entrada.value);
  if (v === null || Number.isNaN(v) || v < 0 || (maiorQueZero && v <= 0)) {
    entrada.setAttribute("aria-invalid", "true");
    entrada.focus();
    throw new Error(`Confira ${rotulo}.`);
  }
  entrada.removeAttribute("aria-invalid");
  return v;
}

// Compra marcada como posição inicial, como no cartão "Antes do app" da aba Impostos.
export function formPosicaoDeAntes(carteira, item, aoSalvar) {
  const classe = seletor(CLASSES, item.classe || "acao", { name: "classe", "aria-label": `Classe de ${item.ticker}` });
  const qtd = entradaDecimal("qtd", { valor: item.falta, "aria-label": `Quantidade de ${item.ticker}` });
  const preco = entradaDecimal("preco", { "aria-label": `Preço médio de ${item.ticker}` });
  const data = el("input", { type: "date", name: "data", required: true, max: hojeIso(), "aria-label": `Data da posição de ${item.ticker}` });
  const salvar = el("button", { type: "submit" }, `Lançar ${item.ticker}`);
  const form = el("form", { class: "lancar-b3" },
    el("p", { class: "pequeno" }, el("strong", {}, item.ticker), `: faltam ${String(item.falta).replace(".", ",")} no app. `,
      "Use o preço médio do seu controle ou do informe de rendimentos e uma data anterior à primeira compra importada."),
    el("div", { class: "campos" }, campo("Classe", classe), campo("Quantidade", qtd), campo("Preço médio (R$)", preco), campo("Data", data)),
    el("div", { class: "acoes" }, salvar));
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    ocupado(salvar, async () => {
      const q = numeroValido(qtd, "a quantidade");
      const p = numeroValido(preco, "o preço médio");
      if (!data.value) { data.focus(); throw new Error("Informe a data."); }
      await api.incluir(carteira.id, "movimentacoes", {
        data: data.value, ticker: item.ticker, classe: classe.value, tipo: "C", qtd: q, preco: p, descricao: "Posição inicial",
      });
      avisar(`Posição de ${item.ticker} lançada.`, "ok");
      await aoSalvar();
    });
  });
  return form;
}

// Título de renda fixa da Posição da B3: nome, emissor, tipo, emissão e vencimento já vêm da B3.
export function formRendaFixa(carteira, titulo, aoSalvar) {
  const nome = el("input", { type: "text", name: "nome", required: true, maxlength: 80, valor: titulo.nome || "" });
  const emissor = el("input", { type: "text", name: "emissor", maxlength: 80, valor: titulo.emissor || "" });
  const tipo = seletor(TIPOS_RF, tipoDoIndexador(titulo.indexador), { name: "tipo" });
  const taxa = entradaDecimal("taxa", { valor: tipo.value === "pos" ? 100 : "" });
  const rotuloTaxa = el("span", {});
  const valor = entradaDecimal("valor", {});
  const inicio = el("input", { type: "date", name: "inicio", required: true, max: hojeIso(), valor: titulo.emissao || "" });
  const vencimento = el("input", { type: "date", name: "vencimento", required: true, valor: titulo.vencimento || "" });
  const isento = el("input", { type: "checkbox", name: "isento", checked: isentoPeloNome(titulo.nome) });
  const atualizarTaxa = () => {
    rotuloTaxa.textContent = tipo.value === "pos" ? "% do CDI" : tipo.value === "ipca" ? "Taxa acima do IPCA (% ao ano)" : "Taxa (% ao ano)";
  };
  tipo.addEventListener("change", () => {
    taxa.value = tipo.value === "pos" ? "100" : "";
    atualizarTaxa();
  });
  atualizarTaxa();
  const salvar = el("button", { type: "submit" }, "Lançar título");
  const form = el("form", { class: "lancar-b3" },
    el("p", { class: "pequeno" }, "A B3 não informa o valor aplicado nem a taxa: estão na nota de aplicação ou no extrato do banco."),
    el("div", { class: "campos" }, campo("Nome", nome), campo("Emissor", emissor), campo("Tipo", tipo),
      el("div", {}, el("label", {}, rotuloTaxa, taxa)), campo("Valor aplicado (R$)", valor),
      campo("Início", inicio), campo("Vencimento", vencimento)),
    el("label", { class: "opcao" }, isento, " Isento de IR (LCI, LCA, CRI, CRA, debênture incentivada)"),
    el("div", { class: "acoes" }, salvar));
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    ocupado(salvar, async () => {
      const v = numeroValido(valor, "o valor aplicado");
      const t = numeroValido(taxa, "a taxa", tipo.value === "pos");
      if (!inicio.value || !vencimento.value) throw new Error("Informe o início e o vencimento.");
      await api.incluir(carteira.id, "aplicacoes", {
        nome: nome.value.trim(), emissor: emissor.value.trim(), tipo: tipo.value,
        pct_cdi: tipo.value === "pos" ? t : 100, taxa_aa: tipo.value === "pos" ? 0 : t / 100,
        valor: v, inicio: inicio.value, vencimento: vencimento.value, isento: isento.checked,
      });
      avisar(`${nome.value.trim()} lançado na renda fixa.`, "ok");
      await aoSalvar();
    });
  });
  return form;
}
