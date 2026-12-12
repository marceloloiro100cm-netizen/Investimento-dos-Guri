# Dossiê para Homologação Contábil Humana (V2-15)

Status: **PROVISÓRIO — AGUARDANDO HOMOLOGAÇÃO CONTÁBIL HUMANA**.  
Data de elaboração: 2026-12-11. Responsável técnico: Fiscal BR (sem substituir contador).  
Escopo: pessoa física residente no Brasil, dados exclusivamente fictícios. Nenhum resultado do motor deve ser rotulado como "definitivo" antes da assinatura deste dossiê por profissional contábil habilitado.

## 1. Regras com fonte primária oficial verificada (`[PRIM]` / `[PRIM*]`)

| ID | Regra | Vigência / Fato gerador | Norma oficial | Observação para o contador |
|---|---|---|---|---|
| `RF-01` | IR regressivo renda fixa (22,5% ≤ 180d; 20% 181–360d; 17,5% 361–720d; 15% > 720d) | Resgate / pagamento | Lei 11.033/2004, art. 1º, I–IV (`[PRIM]`) | Confirmar contagem de dias corridos (`resgate - aplicação`) e arredondamento de IRRF. |
| `IOF-01` | IOF regressivo 1 a 29 dias (96% a 3%; 0% a partir de 30 dias) | Resgate < 30 dias | Decreto 6.306/2007, Anexo (`[PRIM]`) | Aplicado antes da base do IR. |
| `RV-01..03` | 15% swing, 20% day trade, isenção ações à vista ≤ R$ 20.000/mês, IRRF 0,005% | Alienação no pregão | Lei 11.033/2004, arts. 2º–3º (`[PRIM*]`); MP 1.303/2025 caducou em 08/10/2025 (Ato Declaratório CN 67/2025 `[PRIM]`) | Conferir redação original no DOU de 22/12/2004 e exclusões de ETF/FII/BDR. |
| `RV-04-05` | Day trade: mesmo dia, mesmo ativo, mesma intermediadora, sem estoque anterior; IRRF 1% | Encerramento no dia | Lei 9.959/2000, art. 8º, redação Lei 12.350/2010 (`[PRIM]`) | Motor atual ainda não recebe campo `corretora` (lacuna V2-11/V2-14). |
| `JCP-01` | IRRF JCP: 15% até 31/12/2025; 17,5% desde 01/01/2026 | Pagamento ou crédito | LC 224/2025, art. 8º / Lei 9.249/1995, art. 9º §2º (`[PRIM]`) | **Ponto aberto:** JCP creditado em 2025 e pago em 2026. |
| `DIV-01..02` | Retenção 10% sobre total de dividendos > R$ 50.000/mês por PJ pagadora; transição lucros até 2025 aprovados até 31/12/2025 | Pagamentos desde jan/2026 | Lei 9.250/1995, art. 6º-A e §3º (Lei 15.270/2025 `[PRIM]`) | Motor atual agrupa por `ticker[:4]` (proxy) e não possui `data_aprovacao_ata`. |
| `PV-01` | Previdência regressiva (35/30/25/20/15/10% em 2/4/6/8/10 anos); PGBL total, VGBL rendimentos | Resgate por lote | Lei 11.053/2004, art. 1º (`[PRIM]`) | Confirmar contagem de aniversário por ato conjunto RFB/SUSEP/PREVIC. |
| `CAL-2026` | Feriados nacionais 2026, incluindo 20/11 | Ano-calendário 2026 | Lei 14.759/2023 (`[PRIM]`) | Confirmar calendário oficial B3 para 24/12 e 31/12 (sem pregão). |

## 2. Pontos `NÃO CONFIRMADO` (decisão contábil obrigatória)

1. **IN RFB 1.585/2015 completa:** código DARF 6015, vencimento oficial no último dia útil do mês seguinte, exclusões de ETF/FII/BDR na isenção de R$ 20 mil e tratamento de sobras de frações.
2. **Virada de ano no JCP (2025 → 2026):** prevalência da data de crédito contábil vs data de pagamento efetivo.
3. **Bonificação em ações (2026):** eventual impacto do conceito de "emprego de lucros" da Lei 15.270/2025; não automatizar retenção sem parecer.
4. **Arredondamento fiscal:** meia para cima (`ROUND_HALF_UP`) vs truncamento em IRRF e DARF.
5. **Calendário B3 vs Receita Federal:** separação explícita entre dia útil de pregão B3 (sem 24/12 e 31/12) e dia útil bancário/Receita para vencimento de DARF.

## 3. Checklist de aceite do profissional contábil

- [ ] Conferência das alíquotas e vigências em `oraculos/V2-15_catalogo_fiscal.json`
- [ ] Validação dos vetores de fronteira (`180/181`, `360/361`, `720/721`, `R$ 20.000`, `R$ 50.000`, `2025-12-31`/`2026-01-01`)
- [ ] Parecer sobre os 5 pontos `NÃO CONFIRMADO` da seção 2
- [ ] Assinatura e data da homologação humana (somente após isso remover o selo provisório)
