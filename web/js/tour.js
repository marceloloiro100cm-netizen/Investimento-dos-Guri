// UX62: tour pelo app. Um diálogo no rodapé da tela passa pelas seções, destacando cada uma no menu.
// Não é modal: a pessoa vê o menu destacado; Esc ou "Fechar" encerram e o foco volta ao botão de origem.
import { el } from "./ui.js";

export const PASSOS_TOUR = [
  ["painel", "Painel", "O resumo da carteira: o que pede a sua atenção, quanto você tem em cada classe e os próximos proventos."],
  ["assessoria", "Assessoria", "Simule como dividir um valor entre renda fixa e variável e veja o efeito de cada ajuste na hora."],
  ["importar", "Importar", "Traga o extrato da B3, as notas de corretagem ou a planilha do banco. Nada entra sem você revisar."],
  ["lancamentos", "Lançamentos", "Lance, corrija ou apague operações à mão, com busca por código, nome ou data."],
  ["impostos", "Impostos", "O DARF de cada mês, com a conta passo a passo, e onde marcar o que já foi pago."],
  ["proventos", "Proventos", "Dividendos, JCP e rendimentos: o que entrou, o que falta confirmar e a agenda do que vem."],
  ["calculadoras", "Calculadoras", "Contas rápidas por pergunta: quanto rende, quanto guardar por mês, PGBL ou VGBL."],
  ["carteira", "Carteira", "Quem tem acesso e com qual papel, a exportação dos dados e a atividade recente."],
];

export function iniciarTour() {
  const origem = document.activeElement;
  let k = 0;
  const titulo = el("h2", { id: "tour-titulo" });
  const texto = el("p", {});
  const contador = el("span", { class: "suave pequeno" });
  const voltar = el("button", { type: "button", class: "secundario" }, "Voltar");
  const proximo = el("button", { type: "button" }, "Próximo");
  const fechar = el("button", { type: "button", class: "secundario fino", "aria-label": "Fechar o tour" }, "Fechar");
  const dlg = el("dialog", { class: "dialogo dialogo-curto tour", "aria-labelledby": "tour-titulo" },
    el("div", { class: "dialogo-cab titulo-linha" }, titulo, fechar),
    el("div", { class: "dialogo-corpo" }, texto),
    el("div", { class: "dialogo-pe" }, contador, el("div", { class: "espaco" }), voltar, proximo));

  const destacar = (id) => {
    document.querySelectorAll(".tour-destaque").forEach((a) => a.classList.remove("tour-destaque"));
    const a = id && document.querySelector(`nav.abas a[href="#/${id}"]`);
    if (a) {
      a.classList.add("tour-destaque");
      a.scrollIntoView({ block: "nearest", inline: "center" });
    }
  };
  const mostrar = () => {
    const fim = k === PASSOS_TOUR.length;
    if (fim) {
      titulo.textContent = "Pronto";
      texto.textContent = "Cada tela tem a ajuda dela em \"Como usar esta tela\". Os termos estão no Glossário e as dúvidas comuns na Central de ajuda, no rodapé.";
      destacar(null);
    } else {
      const [id, nome, descricao] = PASSOS_TOUR[k];
      titulo.textContent = nome;
      texto.textContent = descricao;
      destacar(id);
    }
    contador.textContent = fim ? "" : `${k + 1} de ${PASSOS_TOUR.length}`;
    voltar.disabled = k === 0;
    proximo.textContent = fim ? "Concluir" : "Próximo";
    proximo.focus();
  };
  const encerrar = () => dlg.close();
  voltar.addEventListener("click", () => { k = Math.max(0, k - 1); mostrar(); });
  proximo.addEventListener("click", () => { if (k === PASSOS_TOUR.length) encerrar(); else { k += 1; mostrar(); } });
  fechar.addEventListener("click", encerrar);
  dlg.addEventListener("keydown", (ev) => { if (ev.key === "Escape") encerrar(); });
  dlg.addEventListener("close", () => {
    destacar(null);
    dlg.remove();
    if (origem && origem.isConnected) origem.focus();
  });
  document.body.append(dlg);
  dlg.show();
  mostrar();
}
