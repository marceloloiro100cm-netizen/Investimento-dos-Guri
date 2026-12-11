import { test } from "node:test";
import assert from "node:assert/strict";

async function carregarRede() {
  try {
    return await import("../../web/js/rede.js");
  } catch (erro) {
    assert.fail(`cliente de rede indisponível: ${erro.code}`);
  }
}

test("offline é informado antes de iniciar a chamada", async () => {
  const { requisitar } = await carregarRede();
  await assert.rejects(requisitar(() => assert.fail("a chamada foi iniciada"), { online: false }),
    { tipo: "offline" });
});

test("o prazo cancela inclusive uma leitura de resposta pendente", async () => {
  const { requisitar } = await carregarRede();
  await assert.rejects(requisitar((sinal) => new Promise((_, rejeitar) => {
    sinal.addEventListener("abort", () => rejeitar(sinal.reason), { once: true });
  }), { prazoMs: 10 }), { tipo: "timeout" });
});

test("uma resposta recente continua válida mesmo com outra pendente", async () => {
  const { controleDeResposta } = await carregarRede();
  const controle = controleDeResposta();
  const antiga = controle.iniciar();
  const recente = controle.iniciar();
  assert.equal(antiga(), false);
  assert.equal(recente(), true);
  controle.invalidar();
  assert.equal(recente(), false);
});

test("devolve uma resposta normal e sinaliza falhas de conexão", async () => {
  const { requisitar } = await carregarRede();
  assert.equal(await requisitar(async () => 42, { prazoMs: 50 }), 42);
  await assert.rejects(requisitar(async () => { throw new TypeError("rede"); }), { tipo: "rede" });
});
