import { test } from "node:test";
import assert from "node:assert/strict";

// Evita qualquer chamada de rede durante o modo demonstração local.
globalThis.fetch = () => {
  throw new Error("modo demonstração local nunca deve chamar fetch");
};

import { ativarDemoLocal, chamarDemo, DEMO_ID, desativarDemoLocal, emDemoLocal } from "../../web/js/demo_local.js";

test("modo demonstração local funciona sem rede e não grava no servidor", () => {
  desativarDemoLocal();
  assert.equal(emDemoLocal(), false);

  const carteira = ativarDemoLocal("2026-12-11");
  assert.equal(carteira.id, DEMO_ID);
  assert.equal(emDemoLocal(), true);

  const eu = chamarDemo("GET", "/api/eu");
  assert.equal(eu.carteiras.length, 1);
  assert.equal(eu.carteiras[0].id, DEMO_ID);

  const painel = chamarDemo("GET", `/api/carteiras/${DEMO_ID}/painel`);
  assert.ok(painel.posicoes.length >= 3);
  assert.ok(painel.valor_rf_hoje > 0);
  assert.equal(painel.contagem.movimentacoes, 5);

  // Gravação local fica só em memória e some ao sair da demonstração.
  const novo = chamarDemo("POST", `/api/carteiras/${DEMO_ID}/registros/movimentacoes`, {
    json: { data: "2026-12-10", ticker: "TEST4", classe: "acao", tipo: "C", qtd: 10, preco: 15 },
  });
  assert.ok(novo.id);
  const movs = chamarDemo("GET", `/api/carteiras/${DEMO_ID}/registros/movimentacoes`);
  assert.equal(movs.length, 6);

  desativarDemoLocal();
  assert.equal(emDemoLocal(), false);
});
