// Importação em três passos: escolher arquivo, revisar (e mapear colunas se preciso), confirmar.
import { api } from "../api.js";
import { avisar, caixa, CLASSES, confirmar, el, fmt, limpar, ocupado, seletor, tabela, TIPOS_MOV, TIPOS_PROV, trocar } from "../ui.js";

const ROTULOS_CAMPOS = {
  data: "Data", ticker: "Código do ativo", tipo: "Compra/venda ou tipo", qtd: "Quantidade", preco: "Preço",
  custos: "Custos", classe: "Classe", data_pagamento: "Data de pagamento", valor_por_cota: "Valor por cota",
  data_com: "Data com", valor_total: "Valor total", nome: "Nome", emissor: "Emissor", pct_cdi: "% do CDI",
  taxa_aa: "Taxa % a.a.", valor: "Valor aplicado", inicio: "Início", vencimento: "Vencimento",
};
const CAMPOS_DESTINO = {
  movimentacoes: ["data", "ticker", "tipo", "qtd", "preco", "custos", "classe"],
  proventos: ["ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd", "valor_total", "data_com"],
  aplicacoes: ["nome", "emissor", "tipo", "pct_cdi", "taxa_aa", "valor", "inicio", "vencimento"],
};

// UX25 e UX26: o caminho para conseguir o arquivo, conforme a origem.
const MODELO = (arquivo, rotulo) => el("a", { href: `modelos/${arquivo}`, download: true }, rotulo);
export const ORIGENS = {
  b3: ["B3 (Área do Investidor)", () => [
    "Entre na Área do Investidor da B3 com o seu CPF.",
    "Em Extratos, abra Negociação, escolha o período desde a sua primeira compra e baixe em Excel: são as compras e vendas.",
    "Ainda em Extratos, abra Movimentação, mesmo período, e baixe em Excel: são dividendos, JCP, rendimentos, desdobramentos e bonificações.",
    "Importe os dois arquivos aqui, um de cada vez. O que já estiver na carteira não entra repetido.",
    "O extrato de Negociação não traz custos (corretagem e taxas). Se quiser o preço médio exato, importe também as notas de corretagem.",
  ]],
  nota: ["Nota de corretagem (PDF)", () => [
    "No site ou aplicativo da corretora, procure Notas de corretagem.",
    "Baixe o PDF de cada dia em que houve compra ou venda (o padrão SINACOR, usado pela maioria das corretoras).",
    "Se o PDF pedir senha, abra-o e salve uma cópia sem senha: o app não lê arquivo protegido.",
    "Importe aqui. A nota traz os custos; a compra que veio antes pelo extrato da B3 sem custos recebe os custos da nota.",
  ]],
  banco: ["Outro banco ou corretora (planilha)", () => [
    "No site do banco ou da corretora, exporte o extrato de investimentos em CSV ou Excel.",
    "Importe aqui. Se o formato não for reconhecido, o app mostra as colunas e você diz qual é a data, o código, a quantidade e o preço.",
    "Colunas como conta, agência e CPF são ignoradas: o app não guarda esses dados.",
  ]],
  rf: ["Renda fixa (CDB, Tesouro, LCI)", () => [
    el("span", {}, "Baixe o modelo de ", MODELO("renda-fixa.csv", "renda fixa"), " e preencha uma linha por aplicação: nome, emissor, tipo, taxa, valor, início e vencimento."),
    "Os dados estão na nota de aplicação ou no extrato do banco; no Tesouro Direto, no extrato do site do Tesouro.",
    "Importe aqui. Para uma ou duas aplicações, é mais rápido lançar à mão em Lançamentos › Renda fixa.",
  ]],
  modelo: ["Planilha própria", () => [
    el("span", {}, "Baixe o modelo de ", MODELO("movimentacoes.csv", "compras e vendas"), " ou de ", MODELO("proventos.csv", "proventos"), "."),
    "Copie os seus dados para o modelo, uma operação por linha, no mesmo formato das linhas de exemplo (data como 2026-01-10 e ponto nos decimais).",
    "Importe aqui e confira a revisão antes de confirmar.",
  ]],
};

export function guiaDaOrigem() {
  const escolha = seletor(Object.fromEntries(Object.entries(ORIGENS).map(([k, [rotulo]]) => [k, rotulo])), "b3", { "aria-label": "De onde vem o arquivo" });
  const passos = el("ol", { class: "passo-a-passo" });
  const mostrar = () => trocar(passos, ORIGENS[escolha.value][1]().map((t) => el("li", {}, t)));
  escolha.addEventListener("change", mostrar);
  mostrar();
  return el("div", { class: "guia-origem" }, el("label", { class: "linha-rotulo" }, "De onde vem o arquivo? ", escolha), passos);
}

export async function telaImportar({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  const area = el("div", {});
  const historico = el("div", { class: "cartao" });
  const raiz = el("div", {}, el("h1", {}, "Importar"), area, historico);
  if (!podeEditar) {
    area.append(caixa("info", "Seu papel nesta carteira é leitor: você vê as importações, mas não pode importar."));
  } else {
    passoArquivo();
  }
  await desenharHistorico();
  return raiz;

  async function desenharHistorico() {
    const lista = await api.importacoes(carteira.id);
    limpar(historico).append(el("h2", {}, "Importações feitas"), tabela([
      { titulo: "Quando", valor: (i) => fmt.quando(i.em) },
      { titulo: "Arquivo", valor: (i) => i.nome_arquivo },
      { titulo: "Formato", valor: (i) => i.formato },
      {
        titulo: "Registros", num: true, valor: (i) => {
          const n = Object.values(i.contagem || {}).reduce((a, b) => a + b, 0);
          const rep = Object.values(i.repetidos || {}).reduce((a, b) => a + b, 0);
          if (i.status === "pendente") return el("span", { class: "etiqueta ouro", title: "A importação parou no meio. Use Desfazer e importe de novo." }, "incompleta: desfaça");
          return rep ? `${fmt.num(n)} (+${fmt.num(rep)} já existiam)` : fmt.num(n);
        },
      },
      { titulo: "Por", valor: (i) => i.por },
      {
        titulo: "", valor: (i) => {
          if (!podeEditar) return "";
          const b = el("button", { type: "button", class: "fino secundario" }, "Desfazer");
          b.addEventListener("click", () => ocupado(b, async () => {
            if (!(await confirmar(`Apagar os registros que vieram de "${i.nome_arquivo}"?`, { titulo: "Desfazer importação", botao: "Desfazer", perigo: true }))) return;
            const r = await api.desfazer(carteira.id, i.id);
            avisar(`${r.apagados} registros apagados.`, "ok");
            await desenharHistorico();
          }));
          return b;
        },
      },
    ], lista, { vazio: "Nenhuma importação ainda." }));
  }

  function passos(n) {
    return el("div", { class: "passos" }, ["1. Arquivo", "2. Revisar", "3. Pronto"].map((t, k) => el("span", { class: k === n ? "ativo" : undefined }, t)));
  }

  function passoArquivo() {
    const entrada = el("input", { type: "file", accept: ".csv,.txt,.xlsx,.xls,.pdf", id: "arquivo" });
    const zona = el("div", { class: "zona-arquivo" },
      el("p", {}, el("strong", {}, "Escolha ou arraste o arquivo")), entrada,
      el("p", { class: "suave pequeno" }, "CSV, XLSX, XLS ou PDF, até 10 MB. O arquivo é lido no servidor e não fica guardado: só os registros que você confirmar."));
    zona.addEventListener("dragover", (e) => { e.preventDefault(); zona.classList.add("sobre"); });
    zona.addEventListener("dragleave", () => zona.classList.remove("sobre"));
    zona.addEventListener("drop", (e) => {
      e.preventDefault();
      zona.classList.remove("sobre");
      if (e.dataTransfer.files[0]) analisar(e.dataTransfer.files[0]);
    });
    entrada.addEventListener("change", () => entrada.files[0] && analisar(entrada.files[0]));
    limpar(area).append(el("div", { class: "cartao" }, passos(0), zona,
      el("h3", {}, "Como conseguir o arquivo"),
      guiaDaOrigem(),
      el("p", { class: "pequeno" }, "Modelos para preencher: ",
        el("a", { href: "modelos/movimentacoes.csv", download: true }, "compras e vendas"), " · ",
        el("a", { href: "modelos/proventos.csv", download: true }, "proventos"), " · ",
        el("a", { href: "modelos/renda-fixa.csv", download: true }, "renda fixa"))));
  }

  async function analisar(arquivo, mapa) {
    if (arquivo.size > 10 * 1024 * 1024) {
      avisar("Arquivo maior que 10 MB.", "erro");
      return;
    }
    limpar(area).append(el("div", { class: "cartao" }, passos(1), el("p", { class: "carregando" }, `Lendo ${arquivo.name}…`)));
    try {
      const r = await api.analisar(carteira.id, arquivo, mapa);
      if (r.formato === "desconhecido") passoMapear(arquivo, r);
      else passoRevisar(arquivo, r);
    } catch (e) {
      limpar(area).append(el("div", { class: "cartao" }, passos(0), caixa("erro", e.message)));
      const b = el("button", { type: "button", class: "secundario" }, "Escolher outro arquivo");
      b.addEventListener("click", passoArquivo);
      area.firstChild.append(b);
    }
  }

  function passoMapear(arquivo, r) {
    const m = r.mapeamento;
    const destino = seletor({ movimentacoes: "Compras e vendas", proventos: "Proventos", aplicacoes: "Renda fixa" }, "movimentacoes");
    const camposBox = el("div", { class: "campos" });
    const opcoes = { "": "(não usar)" };
    m.colunas.forEach((c) => { opcoes[String(c.indice)] = c.nome; });
    function desenharCampos() {
      limpar(camposBox).append(CAMPOS_DESTINO[destino.value].map((cp) => el("div", {},
        el("label", {}, ROTULOS_CAMPOS[cp], seletor(opcoes, "", { dados: { campo: cp } })))));
    }
    destino.addEventListener("change", desenharCampos);
    desenharCampos();
    const botao = el("button", { type: "button" }, "Ler com este mapeamento");
    botao.addEventListener("click", () => {
      const colunas = {};
      camposBox.querySelectorAll("select").forEach((s) => { if (s.value !== "") colunas[s.dataset.campo] = Number(s.value); });
      analisar(arquivo, { destino: destino.value, linha_cabecalho: m.linha_cabecalho, colunas });
    });
    const voltar = el("button", { type: "button", class: "secundario" }, "Outro arquivo");
    voltar.addEventListener("click", passoArquivo);
    limpar(area).append(el("div", { class: "cartao" }, passos(1),
      caixa("info", `Não reconheci o formato de "${arquivo.name}". Diga o que cada coluna significa. Colunas como conta, agência e CPF não aparecem: o app não guarda esses dados.`),
      el("label", {}, "O que este arquivo traz?", destino), el("h3", {}, "Colunas"), camposBox,
      el("h3", {}, "Primeiras linhas"),
      tabela(m.colunas.map((c, k) => ({ titulo: c.nome, valor: (l) => l[k] })), m.exemplos),
      el("div", { class: "acoes" }, botao, voltar)));
  }

  function passoRevisar(arquivo, r) {
    const movs = (r.movimentacoes || (r.destino === "movimentacoes" ? r.registros : [])).map((x) => ({ ...x }));
    const provs = (r.proventos || (r.destino === "proventos" ? r.registros : [])).map((x) => ({ ...x }));
    const aplics = r.destino === "aplicacoes" ? r.registros.map((x) => ({ ...x })) : [];
    const controles = new WeakMap(); // linha -> { campo: elemento }, para marcar o que falta
    const guardar = (obj, chave, e) => {
      controles.set(obj, { ...(controles.get(obj) || {}), [chave]: e });
      e.setAttribute("aria-label", `${chave === "ticker" ? "Código do ativo" : chave === "classe" ? "Classe" : chave} da linha de ${fmt.data(obj.data || obj.data_pagamento)}`);
      e.addEventListener("change", () => e.removeAttribute("aria-invalid"));
      return e;
    };
    const editavel = (obj, chave, tipo = "text") => {
      const i = el("input", { type: tipo, valor: obj[chave] ?? "", step: tipo === "number" ? "any" : undefined });
      i.addEventListener("change", () => { obj[chave] = tipo === "number" ? Number(i.value) : i.value.trim().toUpperCase(); });
      return guardar(obj, chave, i);
    };
    const selClasse = (obj) => {
      const s = seletor({ "": "escolha…", ...CLASSES }, obj.classe || "");
      s.addEventListener("change", () => { obj.classe = s.value || null; });
      return guardar(obj, "classe", s);
    };
    const faltas = el("div", {});
    const tabMov = tabela([
      { titulo: "Data", valor: (x) => fmt.data(x.data) },
      { titulo: "Ativo", valor: (x) => (x.ticker ? x.ticker : editavel(x, "ticker")) },
      { titulo: "Classe", valor: (x) => selClasse(x) },
      { titulo: "Tipo", valor: (x) => TIPOS_MOV[x.tipo] || x.tipo },
      { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
      { titulo: "Preço", num: true, valor: (x) => fmt.brl(x.preco) },
      { titulo: "Custos", valor: (x) => editavel(x, "custos", "number") },
      { titulo: "Fator", valor: (x) => (x.tipo === "D" || x.tipo === "G" ? editavel(x, "fator", "number") : "") },
    ], movs, { vazio: "Sem compras e vendas." });
    const tabProv = tabela([
      { titulo: "Pagamento", valor: (x) => fmt.data(x.data_pagamento) },
      { titulo: "Ativo", valor: (x) => x.ticker },
      { titulo: "Tipo", valor: (x) => TIPOS_PROV[x.tipo] || x.tipo },
      { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
      { titulo: "Valor por cota", valor: (x) => editavel(x, "valor_por_cota", "number") },
    ], provs, { vazio: "Sem proventos." });
    const tabRf = tabela([
      { titulo: "Nome", valor: (x) => x.nome }, { titulo: "Tipo", valor: (x) => x.tipo },
      { titulo: "Valor", num: true, valor: (x) => fmt.brl(x.valor) },
      { titulo: "Início", valor: (x) => fmt.data(x.inicio) }, { titulo: "Vencimento", valor: (x) => fmt.data(x.vencimento) },
    ], aplics, { vazio: "" });

    const botao = el("button", { type: "button" }, "Confirmar importação");
    botao.addEventListener("click", () => ocupado(botao, async () => {
      const falta = (x) => [!x.ticker && "ticker", !x.classe && "classe", (x.tipo === "D" || x.tipo === "G") && !x.fator && "fator"].filter(Boolean);
      const faltando = movs.filter((x) => falta(x).length);
      if (faltando.length) {
        const marcados = faltando.flatMap((x) => falta(x).map((c) => (controles.get(x) || {})[c]).filter(Boolean));
        marcados.forEach((e) => e.setAttribute("aria-invalid", "true"));
        const ir = el("button", { type: "button", class: "fino" }, "Ir para a próxima");
        ir.addEventListener("click", () => {
          const prox = marcados.find((e) => e.getAttribute("aria-invalid") === "true");
          if (prox) prox.focus();
        });
        limpar(faltas).append(caixa("alerta", `${faltando.length} linha(s) precisam de código do ativo, classe ou fator. `,
          "Os campos estão marcados em vermelho na tabela de compras e vendas. ", ir));
        marcados[0]?.focus();
        return;
      }
      limpar(faltas);
      const classes = {};
      movs.forEach((x) => { classes[x.ticker] = x.classe; });
      const limparMov = ({ descricao, ...resto }) => ({ ...resto, descricao: descricao || undefined, fator: resto.fator || undefined });
      const res = await api.confirmar(carteira.id, {
        nome_arquivo: arquivo.name.slice(0, 120), hash: r.hash, formato: r.formato,
        movimentacoes: movs.map(limparMov), proventos: provs, aplicacoes: aplics, classes,
      });
      const repetidos = Object.values(res.repetidos || {}).reduce((a, b) => a + b, 0);
      limpar(area).append(el("div", { class: "cartao" }, passos(2),
        caixa("ok", `Importado: ${res.movimentacoes} movimentações, ${res.proventos} proventos, ${res.aplicacoes} aplicações.`),
        repetidos ? caixa("info", `${repetidos} linha(s) já estavam na carteira (de um extrato anterior ou lançadas à mão) e não foram repetidas.`) : null,
        res.custos_completados ? caixa("info", `${res.custos_completados} compra(s) ou venda(s) que vieram sem custos (extrato da B3) receberam os custos deste arquivo.`) : null,
        el("div", { class: "acoes" }, el("a", { href: "#/painel" }, "Ver o painel"))));
      const outro = el("button", { type: "button", class: "secundario" }, "Importar outro arquivo");
      outro.addEventListener("click", passoArquivo);
      area.firstChild.append(outro);
      await desenharHistorico();
    }));
    const cancelar = el("button", { type: "button", class: "secundario" }, "Cancelar");
    cancelar.addEventListener("click", passoArquivo);
    limpar(area).append(el("div", { class: "cartao" }, passos(1),
      el("p", {}, el("strong", {}, arquivo.name), " · formato ", el("span", { class: "etiqueta verde" }, r.formato)),
      r.avisos.map((a) => caixa("info", a)),
      r.revisar.length ? caixa("alerta", el("strong", {}, `Precisa de atenção (${r.revisar.length}): `), r.revisar.slice(0, 12).join("; "),
        r.revisar.length > 12 ? el("details", {}, el("summary", {}, `Ver todas as ${r.revisar.length}`),
          el("ul", {}, r.revisar.map((t) => el("li", {}, t)))) : null) : null,
      faltas,
      movs.length ? [el("h2", {}, `Compras, vendas e eventos (${movs.length})`), tabMov] : null,
      provs.length ? [el("h2", {}, `Proventos (${provs.length})`), tabProv] : null,
      aplics.length ? [el("h2", {}, `Renda fixa (${aplics.length})`), tabRf] : null,
      el("div", { class: "acoes" }, botao, cancelar)));
  }
}
