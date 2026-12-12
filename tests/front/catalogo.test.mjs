import { test } from "node:test";
import assert from "node:assert/strict";
import { classeSugeridaParaTicker, combinarInstituicoes, combinarInstrumentos } from "../../web/js/catalogo_ui.js";

test("combina instrumentos da carteira com catálogo priorizando a classe escolhida pelo usuário", () => {
  const cat = [
    { ticker: "PETR4", nome: "Petrobras PN", classe: "acao" },
    { ticker: "HGLG11", nome: "Pátria Logística", classe: "fii" },
  ];
  const combinados = combinarInstrumentos({ HGLG11: "fii", ABCD3: "acao" }, [{ ticker: "EFGH4", classe: "acao" }], cat);
  assert.deepEqual(combinados.map((x) => x.ticker), ["ABCD3", "EFGH4", "HGLG11", "PETR4"]);
  assert.equal(classeSugeridaParaTicker("hglg11", combinados), "fii");
  assert.equal(classeSugeridaParaTicker("petr4", combinados), "acao");
  assert.equal(classeSugeridaParaTicker("INEX99", combinados), null);
});

test("combina instituições do catálogo com emissores já usados sem duplicar", () => {
  const cat = [
    { nome: "Itaú Unibanco", conglomerado: "Itaú", fgc: true },
    { nome: "Tesouro Nacional", conglomerado: "Tesouro Nacional", fgc: false },
  ];
  const lista = combinarInstituicoes([{ emissor: "Itaú Unibanco" }, { emissor: "Banco Fictício" }], cat);
  assert.equal(lista.length, 3);
  assert.ok(lista.some((i) => i.nome === "Banco Fictício"));
  assert.equal(lista.find((i) => i.nome === "Tesouro Nacional").fgc, false);
});
