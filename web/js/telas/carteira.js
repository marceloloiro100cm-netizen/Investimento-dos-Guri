// Carteira: membros, convites, exportação, auditoria, acessos (administrador) e apagar.
import { api } from "../api.js";
import { avisar, baixar, caixa, confirmar, el, fmt, hojeIso, limpar, ocupado, PAPEIS, seletor, tabela } from "../ui.js";

const ACOES_AUDITORIA = {
  carteira_criada: "Carteira criada", carteira_renomeada: "Carteira renomeada", convite_enviado: "Convite enviado",
  convite_cancelado: "Convite cancelado", convite_aceito: "Convite aceito", papel_alterado: "Papel alterado",
  membro_removido: "Membro removido", acesso_revogado: "Acesso ao app encerrado", importacao: "Importação", importacao_desfeita: "Importação desfeita",
  registro_incluido: "Lançamento", registro_apagado: "Lançamento apagado", exportacao: "Exportação",
  exportacao_criada: "Exportação gerada", exportacao_baixada: "Exportação baixada", exportacao_apagada: "Exportação removida",
  proventos_confirmados: "Proventos confirmados", darf_paga: "DARF marcado como pago", darf_desmarcada: "DARF desmarcado",
  saldos_iniciais: "Saldos de antes do app",
};

// UX42: atalhos para as seções da tela. Botões (não âncoras), porque o "#" da URL é a rota do app.
export function navegacaoInterna(raiz) {
  const secoes = [...raiz.querySelectorAll(":scope > .cartao > h2")];
  if (secoes.length < 3) return null;
  return el("nav", { class: "nav-interna", "aria-label": "Seções desta tela" }, el("span", { class: "suave pequeno" }, "Ir para:"),
    secoes.map((h) => {
      const b = el("button", { type: "button", class: "link" }, h.textContent);
      b.addEventListener("click", () => {
        h.setAttribute("tabindex", "-1");
        h.scrollIntoView({ block: "start" });
        h.focus({ preventScroll: true });
      });
      return b;
    }));
}

export async function telaCarteira({ carteira, eu, recarregar }) {
  const dono = carteira.papel === "dono";
  const membrosBox = el("div", { class: "cartao" });
  const raiz = el("div", {}, el("h1", {}, carteira.nome), membrosBox);
  await desenharMembros();

  if (dono) {
    const bJson = el("button", { type: "button", class: "secundario" }, "Baixar JSON");
    const bCsv = el("button", { type: "button", class: "secundario" }, "Baixar CSV");
    const listaJobs = el("div", {});
    async function desenharJobs() {
      const jobs = await api.exportacoes(carteira.id);
      limpar(listaJobs);
      if (!jobs.length) return;
      listaJobs.append(el("h3", {}, "Exportações prontas (expiram em 15 minutos)"),
        tabela([
          { titulo: "Formato", valor: (j) => String(j.formato || "").toUpperCase() },
          { titulo: "Registros", valor: (j) => {
            const ct = j.contagens || {};
            return `${ct.movimentacoes || 0} mov., ${ct.proventos || 0} prov., ${ct.aplicacoes || 0} RF`;
          } },
          { titulo: "Expira em", valor: (j) => fmt.quando(j.expira_em) },
          { titulo: "SHA-256", valor: (j) => String(j.sha256 || "").slice(0, 12) + "…" },
          {
            titulo: "", valor: (j) => {
              const bBaixar = el("button", { type: "button", class: "fino secundario" }, "Baixar");
              bBaixar.addEventListener("click", () => ocupado(bBaixar, async () => {
                baixar(await api.baixarExportacao(carteira.id, j.id), `guri-${hojeIso()}.${j.formato}`);
              }));
              const bApagar = el("button", { type: "button", class: "fino secundario" }, "Remover");
              bApagar.addEventListener("click", () => ocupado(bApagar, async () => {
                await api.apagarExportacao(carteira.id, j.id);
                await desenharJobs();
              }));
              return el("div", { class: "acoes" }, bBaixar, bApagar);
            },
          },
        ], jobs));
    }
    [[bJson, "json"], [bCsv, "csv"]].forEach(([b, f]) => b.addEventListener("click", () => ocupado(b, async () => {
      const job = await api.criarExportacao(carteira.id, f);
      baixar(await api.baixarExportacao(carteira.id, job.id), `guri-${hojeIso()}.${f}`);
      await desenharJobs();
    })));
    raiz.append(el("div", { class: "cartao" }, el("h2", {}, "Exportar dados"),
      el("p", { class: "suave" }, "Cópia decifrada de todos os lançamentos, dos planos da Assessoria e da classe de cada ativo, com contagens de conferência. O arquivo gerado expira em 15 minutos e pede login recente."),
      el("ul", { class: "lista-simples" },
        el("li", {}, el("strong", {}, "JSON: "), "cópia completa e fiel, para guardar como backup ou levar os dados para outro programa. Não é para abrir e ler."),
        el("li", {}, el("strong", {}, "CSV: "), "planilha separada por ponto e vírgula, para abrir no Excel ou no Google Planilhas, conferir lançamentos, ",
          "levar ao contador ou consultar na declaração do IR.")),
      el("div", { class: "acoes" }, bJson, bCsv), listaJobs));
    await desenharJobs();
  }

  if (dono) {
    const audit = await api.auditoria(carteira.id);
    raiz.append(el("div", { class: "cartao" }, el("h2", {}, "Atividade recente"),
      tabela([
        { titulo: "Quando", valor: (e) => (e.em ? fmt.quando(e.em) : "") },
        { titulo: "Ação", valor: (e) => ACOES_AUDITORIA[e.acao] || e.acao },
        { titulo: "Detalhe", valor: (e) => Object.entries(e.detalhe || {}).filter(([k, v]) => !["alvo", "convidado"].includes(k) && v !== 0).map(([k, v]) => `${k}: ${v}`).join(", ") },
      ], audit.slice(0, 30), { vazio: "Sem atividade registrada." })));
  }

  if (eu.admin) raiz.append(await blocoAcessos());

  if (dono) {
    const nome = el("input", { type: "text", valor: carteira.nome, maxlength: 60 });
    const bNome = el("button", { type: "button", class: "secundario" }, "Renomear");
    bNome.addEventListener("click", () => ocupado(bNome, async () => {
      await api.renomear(carteira.id, nome.value.trim());
      avisar("Nome atualizado.", "ok");
      await recarregar();
    }));
    const campoConfirmacao = el("input", { type: "text", placeholder: carteira.nome });
    const bApagar = el("button", { type: "button", class: "perigo" }, "Apagar carteira e todos os dados");
    bApagar.addEventListener("click", () => ocupado(bApagar, async () => {
      if (!(await confirmar("Isto apaga a chave da carteira e todos os registros do app, sem volta. Some do app na hora. As cópias de segurança automáticas do banco guardam os dados cifrados por até 14 semanas e só saem quando vencem; nesse prazo, só o administrador do projeto consegue restaurá-los. Continuar?", { titulo: "Apagar carteira", botao: "Apagar tudo", perigo: true }))) return;
      await api.apagarCarteira(carteira.id, campoConfirmacao.value.trim());
      sessionStorage.removeItem("guri.carteira");
      avisar("Carteira apagada.", "ok");
      location.hash = "#/painel";
      await recarregar();
    }));
    raiz.append(el("div", { class: "cartao" }, el("h2", {}, "Nome"), el("div", { class: "acoes" }, nome, bNome)),
      el("div", { class: "cartao perigo-zona" }, el("h2", {}, "Apagar carteira"),
        el("p", { class: "suave" }, "Digite o nome da carteira para confirmar. Exporte antes se quiser guardar uma cópia."),
        el("p", { class: "suave pequeno" }, "Some do app na hora. As cópias de segurança automáticas do banco guardam os dados cifrados por até 14 semanas e só saem quando vencem; nesse prazo, só o administrador do projeto consegue restaurá-los."),
        el("div", { class: "acoes" }, campoConfirmacao, bApagar)));
  }
  const nav = navegacaoInterna(raiz);
  if (nav) membrosBox.before(nav);
  return raiz;

  async function desenharMembros() {
    const m = await api.membros(carteira.id);
    const linhas = m.membros.map((x) => ({ ...x }));
    limpar(membrosBox).append(el("h2", {}, "Pessoas com acesso"),
      el("p", { class: "suave pequeno" }, "Dono: tudo. Editor: importa e lança. Leitor: só vê."),
      tabela([
        { titulo: "E-mail", valor: (x) => x.email + (x.voce ? " (você)" : "") },
        {
          titulo: "Papel", valor: (x) => {
            if (!dono || x.voce) return PAPEIS[x.papel];
            const s = seletor(PAPEIS, x.papel);
            s.addEventListener("change", async () => {
              s.disabled = true;
              try {
                await api.mudarPapel(carteira.id, x.uid, s.value);
                avisar("Papel alterado.", "ok");
              } catch (e) {
                avisar(e.message, "erro", 8000);
                s.value = x.papel;
              } finally {
                s.disabled = false;
              }
            });
            return s;
          },
        },
        {
          titulo: "", valor: (x) => {
            if (!dono && !x.voce) return "";
            const b = el("button", { type: "button", class: "fino secundario" }, x.voce ? "Sair da carteira" : "Remover");
            b.addEventListener("click", () => ocupado(b, async () => {
              if (!(await confirmar(x.voce ? "Sair desta carteira?" : `Remover ${x.email}?`, { botao: x.voce ? "Sair" : "Remover", perigo: true }))) return;
              const r = await api.removerMembro(carteira.id, x.uid);
              if (r && r.acesso_revogado) avisar(x.voce ? "Você saiu da última carteira e o acesso ao app foi encerrado." : `${x.email} não tinha outra carteira e perdeu o acesso ao app.`, "ok", 8000);
              if (x.voce) { sessionStorage.removeItem("guri.carteira"); await recarregar(); } else await desenharMembros();
            }));
            return b;
          },
        },
      ], linhas));
    if (!dono) return;
    const email = el("input", { type: "email", placeholder: "pessoa@gmail.com", required: true });
    const papel = seletor(PAPEIS, "leitor");
    const bConv = el("button", { type: "submit" }, "Convidar");
    const form = el("form", {}, el("h3", {}, "Convidar alguém da família"),
      el("div", { class: "campos" }, el("div", {}, el("label", {}, "E-mail da conta Google", email)), el("div", {}, el("label", {}, "Papel", papel))),
      el("div", { class: "acoes" }, bConv),
      el("p", { class: "suave pequeno" }, "A pessoa entra com essa conta Google e a carteira aparece para ela. Convidar pede login recente."),
      el("details", { class: "papeis" }, el("summary", {}, "O que cada papel pode fazer"),
        el("ul", {},
          el("li", {}, el("strong", {}, "Leitor: "), "vê o painel, os lançamentos, os impostos e os cálculos. Não muda nada."),
          el("li", {}, el("strong", {}, "Editor: "), "tudo do leitor, mais importar extratos, lançar, corrigir e apagar registros, marcar DARF pago e provento recebido, e salvar planos da Assessoria."),
          el("li", {}, el("strong", {}, "Dono: "), "tudo do editor, mais convidar e remover pessoas, mudar papéis, ver a atividade, exportar os dados, renomear e apagar a carteira. A carteira sempre tem ao menos um dono."))));
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      ocupado(bConv, async () => {
        await api.convidar(carteira.id, email.value.trim(), papel.value);
        avisar("Convite registrado.", "ok");
        await desenharMembros();
      });
    });
    membrosBox.append(form);
    if (m.convites.length) {
      membrosBox.append(el("h3", {}, "Convites pendentes"), tabela([
        { titulo: "E-mail", valor: (x) => x.email }, { titulo: "Papel", valor: (x) => PAPEIS[x.papel] },
        {
          // convite vale 14 dias; para renovar, convide de novo o mesmo e-mail
          titulo: "Vale até", valor: (x) => x.vencido
            ? el("span", { class: "etiqueta vermelha", title: "Convide de novo o mesmo e-mail para renovar" }, "Vencido")
            : fmt.data(hojeIso(new Date(x.vence_em * 1000))),
        },
        {
          titulo: "", valor: (x) => {
            const b = el("button", { type: "button", class: "fino secundario" }, "Cancelar");
            b.addEventListener("click", () => ocupado(b, async () => {
              const r = await api.cancelarConvite(carteira.id, x.email);
              avisar(r && r.acesso_revogado ? `Convite cancelado. ${x.email} não entra mais no app.` : "Convite cancelado.", "ok", 6000);
              await desenharMembros();
            }));
            return b;
          },
        },
      ], m.convites));
    }
  }

  async function blocoAcessos() {
    const box = el("div", { class: "cartao" });
    async function desenhar() {
      const lista = await api.acessos();
      const email = el("input", { type: "email", placeholder: "pessoa@gmail.com" });
      const b = el("button", { type: "button" }, "Liberar acesso");
      b.addEventListener("click", () => ocupado(b, async () => { await api.liberar(email.value.trim()); await desenhar(); }));
      limpar(box).append(el("h2", {}, "Acessos ao app (administrador)"),
        caixa("info", "Quem não está nesta lista (nem é administrador na configuração do servidor) não passa do login. Convites de carteira liberam o acesso automaticamente."),
        tabela([
          { titulo: "E-mail", valor: (x) => x.email }, { titulo: "Origem", valor: (x) => x.origem || "" },
          { titulo: "Liberado por", valor: (x) => x.liberado_por || "" },
          {
            titulo: "", valor: (x) => {
              const r = el("button", { type: "button", class: "fino secundario" }, "Revogar");
              r.addEventListener("click", () => ocupado(r, async () => {
                if (!(await confirmar(`Revogar o acesso de ${x.email} ao app?`, { botao: "Revogar", perigo: true }))) return;
                await api.revogar(x.email);
                await desenhar();
              }));
              return r;
            },
          },
        ], lista, { vazio: "Ninguém além dos administradores." }),
        el("div", { class: "acoes" }, email, b));
    }
    await desenhar();
    return box;
  }
}
