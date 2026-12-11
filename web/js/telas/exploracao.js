// V2-34: Exploração avançada (watchlist/favoritos, alertas com consentimento, screener e fechamento mensal).
import { api } from "../api.js";
import { ajudaDaTela, avisar, caixa, campo, CLASSES, el, entradaDecimal, fmt, hojeIso, lerNumero, ocupado, seletor, tabela, trocar } from "../ui.js";

export async function telaExploracao({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  let filtroMes = hojeIso().slice(0, 7);
  let filtroClasse = "";
  let filtroApenasFav = false;
  const area = el("div", {});

  async function carregar() {
    const dados = await api.exploracao(carteira.id, {
      mes: filtroMes, classe: filtroClasse, apenas_favoritos: filtroApenasFav ? "1" : "",
    });
    const fm = dados.fechamento_mensal;

    const inputMes = el("input", { type: "month", valor: filtroMes, "aria-label": "Mês do fechamento" });
    inputMes.addEventListener("change", () => { filtroMes = inputMes.value || hojeIso().slice(0, 7); carregar(); });

    const selClasse = seletor({ "": "Todas as classes", ...CLASSES }, filtroClasse, { "aria-label": "Filtrar classe" });
    selClasse.addEventListener("change", () => { filtroClasse = selClasse.value; carregar(); });
    const chkFav = el("input", { type: "checkbox" });
    chkFav.checked = filtroApenasFav;
    chkFav.addEventListener("change", () => { filtroApenasFav = chkFav.checked; carregar(); });

    const chkConsent = el("input", { type: "checkbox", disabled: !podeEditar });
    chkConsent.checked = Boolean(dados.alertas_consentimento);
    chkConsent.addEventListener("change", async () => {
      try {
        await api.salvarExploracao(carteira.id, {
          favoritos: dados.favoritos, alertas_consentimento: chkConsent.checked,
        });
        avisar(chkConsent.checked ? "Alertas de preço ativados." : "Alertas de preço desativados.", "ok");
        await carregar();
      } catch (e) {
        avisar(e.message || String(e), "erro");
      }
    });

    const formFav = (() => {
      if (!podeEditar) return null;
      const ticker = el("input", { type: "text", maxlength: 6, required: true, placeholder: "PETR4" });
      const classe = seletor(CLASSES, "acao");
      const alvoBaixo = entradaDecimal("alvo_baixo", { placeholder: "Opcional" });
      const alvoAlto = entradaDecimal("alvo_alto", { placeholder: "Opcional" });
      const nota = el("input", { type: "text", maxlength: 160, placeholder: "Motivo do acompanhamento" });
      const btn = el("button", { type: "submit" }, "Salvar favorito");
      const form = el("form", {},
        el("div", { class: "campos" },
          campo("Código do ativo", ticker), campo("Classe", classe),
          campo("Alvo de compra (R$)", alvoBaixo), campo("Alvo de venda (R$)", alvoAlto),
          campo("Observação", nota)),
        el("div", { class: "acoes" }, btn));
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        ocupado(btn, async () => {
          const item = {
            ticker: ticker.value.trim().toUpperCase(),
            classe: classe.value,
            preco_alvo_baixo: lerNumero(alvoBaixo.value) || null,
            preco_alvo_alto: lerNumero(alvoAlto.value) || null,
            nota: nota.value.trim(),
          };
          const restantes = (dados.favoritos || []).filter((f) => f.ticker !== item.ticker);
          await api.salvarExploracao(carteira.id, {
            favoritos: [...restantes, item],
            alertas_consentimento: Boolean(dados.alertas_consentimento),
          });
          avisar("Favorito salvo.", "ok");
          await carregar();
        });
      });
      return form;
    })();

    trocar(area,
      el("section", { class: "cartao" },
        el("div", { class: "titulo-linha" }, el("h2", {}, `Fechamento mensal (${fmt.mes(fm.mes)})`), inputMes),
        el("p", { class: "pequeno" },
          `Operações: ${fm.operacoes} · Compras: ${fmt.brl(fm.compras)} · Vendas: ${fmt.brl(fm.vendas)} · `,
          `Proventos recebidos: ${fmt.brl(fm.proventos_recebidos)} · `,
          fm.darf ? `DARF: ${fmt.brl(fm.darf.valor)} (${fm.darf.situacao}).` : "Nenhum DARF no mês.")),
      el("section", { class: "cartao" },
        el("h2", {}, "Favoritos e alertas de preço"),
        el("label", { class: "check" }, chkConsent, "Autorizo avaliar alertas de preço-alvo para os favoritos desta carteira"),
        dados.alertas.length
          ? dados.alertas.map((a) => caixa("alerta", a.texto))
          : el("p", { class: "suave pequeno" }, dados.alertas_consentimento
            ? "Nenhum favorito atingiu o preço-alvo informado."
            : "Alertas desligados por padrão. Marque a autorização acima se quiser acompanhá-los."),
        tabela([
          { titulo: "Ativo", valor: (f) => f.ticker },
          { titulo: "Classe", valor: (f) => CLASSES[f.classe] || f.classe },
          { titulo: "Alvo compra", num: true, valor: (f) => (f.preco_alvo_baixo ? fmt.brl(f.preco_alvo_baixo) : "—") },
          { titulo: "Alvo venda", num: true, valor: (f) => (f.preco_alvo_alto ? fmt.brl(f.preco_alvo_alto) : "—") },
          { titulo: "Nota", valor: (f) => f.nota || "" },
          ...(podeEditar ? [{
            titulo: "", valor: (f) => {
              const b = el("button", { type: "button", class: "fino secundario" }, "Remover");
              b.addEventListener("click", () => ocupado(b, async () => {
                await api.salvarExploracao(carteira.id, {
                  favoritos: (dados.favoritos || []).filter((x) => x.ticker !== f.ticker),
                  alertas_consentimento: Boolean(dados.alertas_consentimento),
                });
                avisar("Favorito removido.", "ok");
                await carregar();
              }));
              return b;
            },
          }] : []),
        ], dados.favoritos || [], { vazio: "Nenhum ativo nos favoritos ainda." }),
        formFav),
      el("section", { class: "cartao" },
        el("div", { class: "titulo-linha" }, el("h2", {}, "Screener da carteira e favoritos"),
          el("div", { class: "acoes" }, selClasse, el("label", { class: "check" }, chkFav, "Só favoritos"))),
        tabela([
          { titulo: "Ativo", valor: (x) => x.ticker },
          { titulo: "Classe", valor: (x) => CLASSES[x.classe] || x.classe },
          { titulo: "Origem", valor: (x) => (x.em_carteira && x.favorito ? "Carteira + favorito" : x.em_carteira ? "Carteira" : "Favorito") },
          { titulo: "Cotação", num: true, valor: (x) => (x.cotacao !== null ? fmt.brl(x.cotacao) : "sem cotação") },
          { titulo: "Resultado", num: true, valor: (x) => (x.resultado_pct !== null ? fmt.pct(x.resultado_pct) : "—") },
        ], dados.screener || [], { vazio: "Nenhum ativo corresponde aos filtros." })),
    );
  }

  await carregar();
  return el("div", {},
    el("h1", {}, "Exploração"),
    ajudaDaTela([
      "Acompanhe ativos favoritos (watchlist) sem precisar tê-los na carteira.",
      "Alertas de preço-alvo só funcionam se você ativar o consentimento explícito.",
      "O fechamento mensal resume operações, proventos e DARF do mês escolhido.",
    ]),
    area);
}
