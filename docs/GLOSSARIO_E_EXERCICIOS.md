# Glossário Didático, Exercícios Práticos e Protocolo com Iniciantes — Investimento dos Guri (V2-30)

> **Avisos obrigatórios de rigor e escopo:**
> 1. **Caráter estritamente educativo:** este material serve exclusivamente para aprendizado financeiro e uso prático do aplicativo **Investimento dos Guri**. **Não constitui consultoria nem recomendação individual de investimentos (CVM)** — ver [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md).
> 2. **Dados 100% fictícios:** todos os códigos (`ABCD3`, `EFGH4`, `IMOB11`, `INDX11`), bancos (`Banco Exemplo`, `Banco Fictício`), valores, datas e cálculos dos exercícios são **inteiramente inventados para fins didáticos**.
> 3. **Base tributária em homologação:** as regras fiscais citadas refletem as fontes primárias compiladas em [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md), cujo status permanece **provisório até homologação contábil humana**. Em caso real, confira sempre no Sicalc/Receita Federal ou com contador habilitado.
> 4. **Rodada empírica pendente:** a Seção 4 define o protocolo metodológico pronto para aplicar o teste de compreensão com 5 a 8 iniciantes (portão G4); **a execução com participantes humanos ainda está pendente** e será registrada em relatório próprio após o recrutamento.

---

## 1. Mapa das 7 competências de educação financeira no app

Para conectar o conteúdo educativo às telas reais do aplicativo (seguindo as diretrizes de [`docs/UX_WRITING.md`](UX_WRITING.md) e [`docs/DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md)), o aprendizado é organizado em **sete competências progressivas**:

| # | Competência | Conceitos centrais | Onde praticar no app | Exercício vinculado |
|---|---|---|---|---|
| **C1** | Ler posição, custo e preço médio | Preço médio, custos operacionais, valor pago × valor de mercado | `Painel`, `Lançamentos`, página do ativo | Exercícios 1 e 2 |
| **C2** | Distinguir rentabilidade real, XIRR e TWR | XIRR (TIR anualizada), TWR (retorno ponderado pelo tempo), rentabilidade real | `Painel` (*Rentabilidade*), `Calculadoras` | Exercício 6 |
| **C3** | Entender proventos e diferença entre renda e devolução de capital | Dividendo, JCP, rendimento de FII, data com, amortização, *a confirmar* | `Proventos`, `Painel` | Exercício 3 |
| **C4** | Reconhecer obrigações fiscais básicas | Isenção de R$ 20 mil/mês, swing trade × day trade, IRRF, come-cotas, DARF 6015 | `Impostos`, `Lançamentos`, [`web/glossario.html`](../web/glossario.html) | Exercício 5 |
| **C5** | Avaliar risco, liquidez, marcação a mercado e garantia do FGC | FGC (R$ 250 mil / R$ 1 milhão), crédito sem FGC, marcação a mercado, reserva de emergência | `Painel`, `Carteira` / Metas, `Assessoria` | Exercícios 4 e 8 |
| **C6** | Comparar custo total de crédito e financiamentos | CET (Custo Efetivo Total), Price × SAC, memória de cálculo | `Calculadoras` (*Financiamento*) | Exercício 7 |
| **C7** | Simular metas sem confundir simulação com recomendação | Premissas fixas, prazo × risco, limite educativo CVM | `Assessoria`, `Calculadoras`, `Painel` | Exercício 8 |

---

## 2. Glossário em linguagem simples (conceitos essenciais do app)

Esta seção consolida em linguagem acessível os sete conceitos centrais pedidos para o pacote V2-30, complementando o glossário já embarcado em [`web/glossario.html`](../web/glossario.html).

### 2.1 Preço médio
- **Em 1 frase:** quanto custou, em média, cada ação ou cota que você ainda tem na carteira, já somando as taxas pagas nas compras.
- **Como funciona na prática (exemplo didático fictício):**
  1. Você compra **300 ações fictícias `EFGH4`** a `R$ 34,20` com `R$ 4,90` de custos → gasto total = `300 × 34,20 + 4,90 = R$ 10.264,90` → preço médio = `10.264,90 ÷ 300 = R$ 34,22`.
  2. Depois, compra mais **100 ações `EFGH4`** a `R$ 40,00` com `R$ 5,00` de custos → novo gasto = `R$ 4.005,00`.
  3. Novo preço médio ponderado = `(10.264,90 + 4.005,00) ÷ 400 = R$ 35,67`.
- **Onde aparece no app:** cartão *Posições* no `Painel`, página de detalhe do ativo (`#/ativo/<TICKER>`), `Impostos` e [`web/glossario.html#preco-medio`](../web/glossario.html).
- **Atenção / Armadilha comum:** vender parte das ações **não** muda o preço médio das ações que continuam na carteira; só novas compras, desdobramentos, grupamentos, bonificações ou amortizações alteram o preço médio.
- **Referência:** cálculo de custo médio ponderado usado na apuração de ganho de capital em bolsa no Brasil (regra aplicada em `api/calculos/` e descrita em [`web/glossario.html`](../web/glossario.html)).

### 2.2 Come-cotas
- **Em 1 frase:** antecipação automática de Imposto de Renda cobrada a cada seis meses (maio e novembro) em certos fundos de investimento abertos, descontada diretamente na quantidade de cotas.
- **Como funciona na prática (exemplo didático fictício):**
  - Imagine uma aplicação fictícia única de `R$ 10.000,00` em um fundo de renda fixa de longo prazo que rende `6%` brutos num semestre (saldo bruto de `R$ 10.600,00`; ganho de `R$ 600,00`).
  - No mês do come-cotas, o fundo antecipa `15%` sobre o ganho (`R$ 90,00`), reduzindo o número de cotas para deixar `R$ 10.510,00` rendendo no semestre seguinte.
  - Em um título direto sem come-cotas (como CDB ou Tesouro Direto) com a mesma taxa bruta, o imposto só é pago no resgate ou vencimento, permitindo que aqueles `R$ 90,00` continuem rendendo juros compostos até o fim.
- **Onde aparece no app:** função comparativa `fundo_vs_direto()` em `api/calculos/calc.py` (usada como base matemática comparativa de fundos com come-cotas semestral × título direto). *Candidato a inclusão futura em `web/glossario.html` (`#come-cotas`).*
- **Atenção / Armadilha comum:** o come-cotas não incide em todos os fundos — fundos de ações e previdência (PGBL/VGBL), por exemplo, seguem regras próprias sem come-cotas semestral. Confira sempre a classificação tributária (curto prazo, longo prazo ou ações) no regulamento do fundo e com contador.
- **Referência:** tributação periódica de fundos abertos no ordenamento brasileiro (Leis nº 11.033/2004 e nº 11.053/2004; detalhamento infralegal em IN RFB nº 1.585/2015 — conferir enquadramento específico do fundo).

### 2.3 FGC (Fundo Garantidor de Créditos)
- **Em 1 frase:** entidade privada sem fins lucrativos que protege aplicadores caso uma instituição financeira associada sofra intervenção ou liquidação, dentro de limites definidos em regulamento.
- **Como funciona na prática (exemplo didático fictício):**
  - **Limite por instituição/conglomerado:** até **R$ 250.000,00 por CPF** em cada conglomerado financeiro (bancos do mesmo grupo somam juntos), contando **valor aplicado + rendimentos acumulados**.
  - **Teto global:** até **R$ 1.000.000,00 por CPF** a cada período de **4 anos** para pagamentos feitos pelo FGC.
  - *Exemplo fictício:* se uma pessoa aplica `R$ 240.000,00` em um CDB fictício de 3 anos que acumula `R$ 60.000,00` de juros até o vencimento, o saldo chega a `R$ 300.000,00` — logo, `R$ 50.000,00` ficam **acima** do limite de R$ 250 mil daquele conglomerado.
- **O que costuma ter FGC e o que não tem:**
  - **Tipicamente cobertos (dentro dos limites):** conta corrente, poupança, CDB, RDB, LCI e LCA emitidos por instituições associadas.
  - **NÃO cobertos pelo FGC:** títulos do **Tesouro Direto** (garantidos pelo Tesouro Nacional, não pelo FGC), ações, FIIs, ETFs, BDRs, fundos de investimento, previdência, **debêntures**, **CRI** e **CRA**.
- **Onde aparece no app:** alertas de concentração e cobertura por emissor/conglomerado em `Metas/Riscos` (`web/js/telas/metas.js`) e orientação de divisão por bancos na `Assessoria` (`docs/ASSESSORIA.md`). *Candidato a inclusão futura em `web/glossario.html` (`#fgc`).*
- **Atenção / Armadilha comum:** o FGC não evita oscilação de mercado, não cobre valor acima do teto nem paga instantaneamente no dia seguinte; por isso, diversificação de emissores continua essencial.
- **Referência:** Regulamento oficial do FGC disponível em `https://www.fgc.org.br/` (conferir limites vigentes antes de decisões reais).

### 2.4 XIRR (TIR anualizada) e TWR (retorno ponderado pelo tempo)
- **Em 1 frase:** duas formas complementares de medir rentabilidade — a **XIRR** mede quanto rendeu o **seu dinheiro** considerando as datas e tamanhos dos seus aportes; a **TWR** mede como a **estratégia** rendeu no período, sem distorção pelos aportes.
- **Comparação direta:**

| Pergunta que responde | Indicador | O que entra na conta | Quando olhar |
|---|---|---|---|
| *"Quanto rendeu, ao ano, o dinheiro que efetivamente coloquei e tirei?"* | **XIRR (TIR anualizada)** | Datas exatas e valores de cada compra, venda, aplicação, provento confirmado e saldo atual | Para saber o retorno pessoal do seu bolso |
| *"Como a carteira se saiu frente ao CDI ou a outro índice, independentemente de quando depositei mais?"* | **TWR (retorno ponderado pelo tempo)** | Encadeamento dos retornos de cada mês (*Modified Dietz*), neutralizando o peso de aportes grandes | Para comparar a carteira com benchmarks |

- **Como funciona na prática (exemplo didático fictício):**
  1. **Mês 1:** você aplica `R$ 1.000,00` e a carteira sobe `+10%` → saldo vai para `R$ 1.100,00`.
  2. **Início do Mês 2:** você faz um aporte grande de `R$ 9.900,00` (total `R$ 11.000,00`) e a carteira cai `-5%` → saldo vai para `R$ 10.450,00`.
  3. **Comparação dos dois indicadores:**
     - No bolso, você colocou `R$ 10.900,00` ao todo e tem `R$ 10.450,00` (`-R$ 450,00`), então a **XIRR é negativa** porque quase todo o dinheiro entrou logo antes da queda.
     - Já a **TWR** encadeia apenas os dois meses: `(1 + 0,10) × (1 − 0,05) − 1 = +4,5%` (**positiva**), retratando o desempenho da estratégia sem o efeito do tamanho do aporte.
- **Onde aparece no app:** cartão *Rentabilidade (XIRR e TWR)* no `Painel`, página de detalhe de cada ativo (`#/ativo/<TICKER>`) e [`web/glossario.html#tir`](../web/glossario.html) / [`web/glossario.html#twr`](../web/glossario.html).
- **Atenção / Armadilha comum:** em prazos muito curtos (poucas semanas), anualizar uma taxa (XIRR) pode produzir números exagerados para cima ou para baixo; o próprio app exibe aviso quando a base temporal é curta ou incompleta.

### 2.5 Day trade (× Operação comum / Swing trade)
- **Em 1 frase:** compra e venda (ou venda e compra) do **mesmo ativo**, no **mesmo dia de pregão** e pela **mesma corretora/intermediadora**; tem alíquota de IR maior (20%) e não tem a isenção mensal de R$ 20 mil das ações.
- **Comparação rápida (regra verificada em [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md)):**

| Característica | Operação comum (*swing trade*) | Day trade |
|---|---|---|
| **Quando ocorre** | Compra e venda em dias diferentes | Mesmo ativo, mesmo dia e mesma intermediadora |
| **Alíquota de IR sobre o lucro** | `15%` (ações, ETFs, BDRs) / `20%` (FIIs) | `20%` |
| **Isenção mensal de R$ 20 mil (ações)** | Sim (somente ações à vista, vendas totais ≤ R$ 20 mil/mês por CPF) | **Não existe** |
| **IRRF na fonte ("dedo-duro")** | `0,005%` sobre o valor da venda | `1%` sobre o lucro da operação |
| **Compensação de prejuízo** | Só com lucro de operações comuns (FII compensa só FII) | Só com lucro de day trade |

- **Onde aparece no app:** `Lançamentos`, `Impostos` e [`web/glossario.html#day-trade`](../web/glossario.html).
- **Atenção / Armadilha comum:** além do imposto maior e sem isenção, quem opera com mais de uma corretora precisa conferir se compra e venda ocorreram na mesma instituição. *Nota técnica de transparência:* conforme registrado em [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md), o motor atual ainda registra a lacuna de não receber o campo `corretora` por lançamento (V2-11/V2-14).
- **Referência verificada:** Lei nº 9.959/2000, art. 8º (redação da Lei nº 12.350/2010) e Lei nº 11.033/2004, arts. 2º–3º (conforme `docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`).

### 2.6 Marcação a mercado
- **Em 1 frase:** atualização diária do preço de venda de um título de renda fixa (como Tesouro Prefixado ou Tesouro IPCA+) pelo valor que o mercado aceita pagar por ele **hoje**, antes do vencimento.
- **Como funciona na prática (exemplo didático fictício):**
  - Você compra um título prefixado fictício de `R$ 1.000,00` que promete pagar `10% ao ano` por 5 anos.
  - Seis meses depois, os juros de mercado sobem e títulos novos parecidos passam a pagar `13% ao ano`.
  - Se você precisar vender o seu título de `10%` **antes do vencimento**, o preço de mercado cai temporariamente (você dá um desconto para que o comprador aceite a taxa menor).
  - Se os juros de mercado caírem para `8% ao ano`, ocorre o inverso: o seu título de `10%` fica mais valioso na venda antecipada.
  - Se você **não vender** e levar o título até o vencimento (honrado pelo emissor), recebe exatamente a taxa combinada na compra (`10% ao ano`).
- **Onde aparece no app:** regras de prazo mínimo e oscilação de renda fixa prefixada e IPCA+ na `Assessoria` (`docs/ASSESSORIA.md`) e explicação de risco de prazo. *Candidato a inclusão futura em `web/glossario.html` (`#marcacao-a-mercado`).*
- **Atenção / Armadilha comum:** "renda fixa" não significa "preço sempre subindo em linha reta". Títulos prefixados e IPCA+ longos oscilam bastante no meio do caminho; por isso, reserva de emergência pede pós-fixado de baixíssima oscilação e liquidez diária (como Tesouro Selic ou CDB de liquidez diária).

### 2.7 CET (Custo Efetivo Total)
- **Em 1 frase:** taxa percentual anual que reúne **tudo** o que você paga em um financiamento ou empréstimo — juros, tarifas, seguros obrigatórios e IOF — para permitir comparação justa entre propostas.
- **Como funciona na prática (exemplo didático fictício):**
  - Dois bancos oferecem um empréstimo fictício de `R$ 10.000,00` em 24 parcelas:
    - **Banco Exemplo A:** anuncia juros de `1,4% ao mês`, mas cobra tarifa de cadastro e seguro embutidos.
    - **Banco Exemplo B:** anuncia juros de `1,5% ao mês`, sem tarifas extras.
  - Olhando só a taxa de juros anunciada, A parece mais barato; comparando pelo **CET anual**, fica visível qual proposta realmente custa menos considerando o dinheiro que efetivamente entrou na conta contra todas as parcelas pagas.
- **Onde aparece no app:** calculadora **"Quanto fica a prestação do financiamento?"** (`Calculadoras` → `Financiamento Price ou SAC`), que exibe o **CET regulamentar (anual)** calculado pela base **dias corridos/365** (`cet_regulamentar` em `api/calculos/calc.py` e `api/calculadoras.py`, entregue na fatia V2-16). *Candidato a inclusão futura em `web/glossario.html` (`#cet`).*
- **Atenção / Armadilha comum:** nunca compare dois financiamentos apenas pelo valor da primeira parcela ou pela taxa nominal de juros; exija sempre a planilha com o CET antes de assinar qualquer contrato.
- **Referência verificada:** Resolução CMN nº 4.881/2020, art. 4º (base dias corridos/365, implementada em `api/calculos/calc.py`).

### 2.8 Relação com o glossário embarcado (`web/glossario.html`)

O arquivo [`web/glossario.html`](../web/glossario.html) já publica 32 verbetes organizados em 5 grupos (*Bolsa*, *Imposto da bolsa*, *Proventos*, *Renda fixa* e *Planejamento*), incluindo `#preco-medio`, `#day-trade`, `#swing-trade`, `#darf`, `#isencao-20-mil`, `#prejuizo`, `#irrf`, `#provisorio`, `#dividendo`, `#jcp`, `#data-com`, `#amortizacao`, `#tabela-regressiva`, `#iof`, `#lci-lca`, `#custodia`, `#reserva`, `#pgbl-vgbl`, `#rentabilidade-real`, `#tir` e `#twr`.

**Sugestão para PR futuro de front-end (fora do escopo documental deste PR):** incorporar os quatro verbetes aprofundados acima que ainda não possuem âncora própria em `web/glossario.html`: `#come-cotas`, `#fgc`, `#marcacao-a-mercado` e `#cet`.

---

## 3. Roteiro de exercícios práticos guiados (dados 100% fictícios)

Todos os exercícios abaixo usam **exclusivamente dados fictícios** e **não gravam nada em produção**.

### 3.1 Como abrir o Modo Demonstração Local (sem login)
1. Abra a tela inicial do **Investimento dos Guri**.
2. Clique no botão **"Explorar demonstração local (sem login)"** (`web/js/app.js` / `web/js/demo_local.js`).
3. Confirme que aparece no topo a faixa informativa azul:
   > *"Modo demonstração local · dados fictícios · nada é gravado no servidor de produção."*
4. Confirme que a carteira selecionada é **`Exemplo (dados fictícios) · local`** (e-mail fictício `demo.local@ficticio.invalid`).
5. Para encerrar a prática e limpar o estado da sessão, clique em **"Sair da demo"** no topo direito.

### 3.2 Base de dados fictícios carregada automaticamente (`web/js/dados_exemplo.js`)

| Tipo | Ativo / Aplicação fictícia | Dados carregados |
|---|---|---|
| **Ação (vendida)** | `ABCD3` | Compra de 400 un. a R$ 21,50 (custos R$ 4,90) há 420 dias; venda de 400 un. a R$ 58,00 (custos R$ 4,90) há 35 dias |
| **Ação (em carteira)** | `EFGH4` | Compra de 300 un. a R$ 34,20 (custos R$ 4,90) há 300 dias; cotação fictícia R$ 38,50 |
| **FII (em carteira)** | `IMOB11` | Compra de 120 un. a R$ 98,40 (custos R$ 0,00) há 250 dias; cotação fictícia R$ 102,00 |
| **ETF (em carteira)** | `INDX11` | Compra de 150 un. a R$ 118,00 (custos R$ 0,00) há 200 dias; cotação fictícia R$ 126,00 |
| **Proventos** | `EFGH4` e `IMOB11` | Dividendo `EFGH4` (R$ 0,82 × 300), JCP `EFGH4` (R$ 0,41 × 300), 6 rendimentos confirmados `IMOB11` (R$ 0,78 × 120) e 1 futuro (+12 dias, R$ 0,80 × 120) |
| **Renda fixa** | `CDB liquidez diária` e `LCA 2 anos` | CDB `Banco Exemplo` (R$ 15.000,00, 100% CDI) e LCA `Banco Fictício` (R$ 10.000,00, 92% CDI, isenta) |

> **Nota técnica de ambiente:** o **Bloco A (Exercícios 1 a 5)** roda **100% no Modo Demonstração Local** diretamente no navegador, sem login e sem servidor. O **Bloco B (Exercícios 6 a 8)** utiliza cálculos servidos pela API (`/api/calculadoras`, `/api/assessoria/*` e `/retornos`) e deve ser executado em **ambiente de homologação/staging ou servidor local** com a carteira de exemplo fictícia (`criarCarteiraDeExemplo()` em `web/js/telas/exemplo.js`).

---

### Bloco A — Exercícios 100% na Demonstração Local (sem login)

#### Exercício 1 — Ler Posição, Preço Médio e Privacidade na Tela (Competência C1)
- **Objetivo:** diferenciar custo de compra (preço médio) de valor de mercado e usar o modo de privacidade.
- **Passo a passo:**
  1. Entre na demonstração local e abra o **`Painel`**.
  2. No bloco de posições, localize **`EFGH4`**, **`IMOB11`** e **`INDX11`**.
  3. Abra o bloco **"Como chegou"** em um indicador para ver a composição da conta.
  4. Clique em **"Ocultar valores"** no topo e clique novamente para reexibir.
  5. Verifique se **`ABCD3`** aparece nas posições abertas.
- **Resultado esperado (gabarito):**
  - `EFGH4`: 300 unidades, custo total `R$ 10.264,90`, preço médio `R$ 34,22`, cotação fictícia `R$ 38,50` (valor de mercado fictício `R$ 11.550,00`).
  - `IMOB11`: 120 unidades, custo `R$ 11.808,00`, preço médio `R$ 98,40`.
  - `INDX11`: 150 unidades, custo `R$ 17.700,00`, preço médio `R$ 118,00`.
  - `ABCD3` **não** aparece em posições abertas porque todas as 400 unidades foram vendidas há 35 dias.
- **Pergunta de checagem:** *Por que o app destaca o custo pago separado do valor de mercado?* (Resposta: porque o imposto incide sobre o lucro em relação ao preço médio pago, não sobre a oscilação diária sem venda.)

#### Exercício 2 — Lançar uma Compra Fictícia e Conferir o Novo Preço Médio (Competência C1)
- **Objetivo:** observar na prática como uma segunda compra com custos recalcula o preço médio ponderado.
- **Passo a passo:**
  1. Acesse a aba **`Lançamentos`**.
  2. Registre uma **compra fictícia** de **`EFGH4`**: quantidade `100`, preço `R$ 40,00`, custos `R$ 5,00`, data de hoje.
  3. Volte ao **`Painel`** e confira a nova linha de **`EFGH4`**.
- **Resultado esperado (gabarito):**
  - Quantidade passa de `300` para `400`.
  - Custo total passa de `R$ 10.264,90` para `R$ 14.269,90` (`10.264,90 + 4.000,00 + 5,00`).
  - Novo preço médio = `14.269,90 ÷ 400 = R$ 35,67` (arredondado a 2 casas).
- **Pergunta de checagem:** *Se em vez de comprar você tivesse vendido 100 ações de `EFGH4`, o preço médio mudaria?* (Resposta: não; vendas reduzem a quantidade, mantendo o mesmo preço médio para as cotas restantes.)

#### Exercício 3 — Distinguir Dividendo, JCP e Provento "a Receber" (Competência C3)
- **Objetivo:** diferenciar proventos isentos, proventos com IR na fonte e pagamentos ainda futuros.
- **Passo a passo:**
  1. Abra a aba **`Proventos`**.
  2. Localize os lançamentos de **`EFGH4`** (dividendo e JCP) e de **`IMOB11`** (rendimentos de FII).
  3. Identifique qual pagamento ainda está com status **`a receber`** (data futura, `+12 dias`).
- **Resultado esperado (gabarito):**
  - Dividendo `EFGH4`: `0,82 × 300 = R$ 246,00` (isento abaixo do limite de R$ 50 mil/mês por empresa pagadora).
  - JCP `EFGH4`: bruto `0,41 × 300 = R$ 123,00`, com IR retido na fonte. *(Nota transparente de implementação: o simulador simplificado em `web/js/demo_local.js` aplica fator fixo de 15% → líquido `R$ 104,55`, enquanto a regra vigente a partir de 01/01/2026 no motor fiscal principal é de 17,5% pela LC nº 224/2025 → `R$ 101,48`.)*
  - `IMOB11`: 6 pagamentos confirmados de `R$ 93,60` (`R$ 561,60`) + 1 pagamento futuro (`a receber`) de `R$ 96,00`, que não entra no total já recebido em 12 meses (`R$ 912,15` na demo local).
- **Pergunta de checagem:** *O pagamento futuro de `R$ 96,00` de `IMOB11` já pode ser somado como dinheiro recebido?* (Resposta: não; apenas proventos confirmados entram no total recebido.)

#### Exercício 4 — Comparar Renda Fixa Isenta × Tributada e Checar FGC (Competência C5)
- **Objetivo:** entender a diferença entre aplicação tributada (CDB) e isenta (LCA) e verificar limites do FGC.
- **Passo a passo:**
  1. No **`Painel`**, localize a seção de **Renda Fixa** com as duas aplicações fictícias: `CDB liquidez diária` (`Banco Exemplo`, R$ 15.000,00, 100% CDI) e `LCA 2 anos` (`Banco Fictício`, R$ 10.000,00, 92% CDI, isenta).
  2. Compare a alíquota de IR estimada no vencimento (`15%` no CDB acima de 720 dias × `0%` na LCA).
  3. Verifique se alguma das duas ultrapassa o teto ordinário do FGC (`R$ 250.000,00` por CPF por conglomerado).
  4. Acesse o bloco de **Metas por classe** (em `Painel` / `Carteira`) e teste alterar o percentual-alvo de renda fixa (ex.: de `30%` para `40%`), observando o efeito local sem gravar no servidor.
- **Resultado esperado (gabarito):**
  - Ambas as aplicações estão em bancos fictícios distintos e muito abaixo de `R$ 250.000,00` cada; logo, dentro da faixa de cobertura ordinária do FGC.
  - A LCA rende `92%` do CDI sem IR; o CDB rende `100%` do CDI com IR de `15%` acima de 720 dias (`100% × 0,85 = 85%` líquido equivalente) — mostrando por que comparar **taxa líquida** importa mais do que olhar apenas o percentual bruto.
- **Pergunta de checagem:** *Se os dois títulos fossem emitidos por bancos do mesmo conglomerado e somassem R$ 280.000,00 com rendimentos, todo o valor estaria coberto pelo FGC?* (Resposta: não; o limite de R$ 250 mil vale por CPF e por conglomerado financeiro.)

#### Exercício 5 — Leitura Crítica de Venda de Ações e Regra de R$ 20 mil (Competência C4)
- **Objetivo:** aplicar manualmente, com apoio do Glossário, a verificação de isenção mensal e de IR em swing trade usando a venda fictícia de `ABCD3`.
- **Passo a passo:**
  1. Em **`Lançamentos`**, localize a compra e a venda fictícias de **`ABCD3`**:
     - Compra (`-420 dias`): 400 un. × `R$ 21,50` + custos `R$ 4,90`.
     - Venda (`-35 dias`): 400 un. × `R$ 58,00` + custos `R$ 4,90`.
  2. Abra [`web/glossario.html`](../web/glossario.html) pelo rodapé e consulte os verbetes **Isenção de R$ 20 mil**, **Operação comum (swing trade)**, **IR retido na fonte ("dedo-duro")** e **DARF**.
  3. Calcule no papel (ou planilha) o valor bruto da venda, o lucro líquido de custos e o imposto estimado. *(Nota: na demo local sem servidor, a aba `Impostos` não roda o motor fiscal completo da API; o cálculo automático do DARF pode ser conferido no ambiente com API do Bloco B.)*
- **Resultado esperado (gabarito):**
  - Custo total de compra: `400 × 21,50 + 4,90 = R$ 8.604,90`.
  - Valor bruto da venda: `400 × 58,00 = R$ 23.200,00` (**acima de R$ 20.000,00** → não há isenção mensal).
  - Valor líquido da venda (descontando custos): `23.200,00 − 4,90 = R$ 23.195,10`.
  - Lucro tributável: `23.195,10 − 8.604,90 = R$ 14.590,20`.
  - IR de swing trade (`15%`): `14.590,20 × 0,15 = R$ 2.188,53`.
  - IRRF "dedo-duro" (`0,005%` sobre `R$ 23.200,00`): `R$ 1,16`.
  - DARF auxiliar estimado (sem prejuízo anterior a compensar): `2.188,53 − 1,16 = R$ 2.187,37` (código `6015`, vencimento no último dia útil do mês seguinte, emitido no Sicalc).
- **Pergunta de checagem:** *Se a venda fictícia fosse de apenas 300 ações de `ABCD3` a `R$ 58,00` (`R$ 17.400,00`) e não houvesse outra venda de ações no mês, haveria IR a pagar?* (Resposta: não, pois vendas totais de ações à vista em operação comum até R$ 20.000,00 no mês são isentas por CPF; lembre-se de que ETF, FII e BDR **não** têm essa isenção.)

---

### Bloco B — Exercícios em Ambiente de Homologação / Local com API Ativa (carteira de exemplo fictícia)

#### Exercício 6 — Comparar XIRR × TWR na Carteira de Exemplo (Competência C2)
- **Ambiente:** homologação/staging ou servidor local com carteira de exemplo fictícia (`criarCarteiraDeExemplo()`).
- **Passo a passo:**
  1. No **`Painel`**, localize o cartão **"Rentabilidade (XIRR e TWR)"**.
  2. Leia os dois valores exibidos e abra o detalhe de um ativo (ex.: `#/ativo/EFGH4`).
  3. Identifique se há algum aviso de base temporal ou de ausência de cotação.
- **Resultado esperado:** o participante explica com suas palavras por que a XIRR muda com o momento dos aportes enquanto a TWR neutraliza o efeito de depósitos novos.

#### Exercício 7 — Comparar Financiamento pelo CET Regulamentar e Baixar Memória de Cálculo (Competência C6)
- **Ambiente:** homologação/staging ou servidor local com API ativa.
- **Passo a passo:**
  1. Abra a aba **`Calculadoras`** e selecione **"Quanto fica a prestação do financiamento?"**.
  2. Clique para preencher o caso típico fictício (`R$ 300.000,00`, `0,9% ao mês`, `360 meses`, sistema `SAC`) e calcule.
  3. Localize o campo **"CET regulamentar (anual)"** nos resultados.
  4. Troque o sistema para **`Price`** mantendo os mesmos dados e compare primeira prestação, total de juros e CET.
  5. Baixe a **Memória de cálculo** e confira o bloco de premissas e o rodapé de aviso educativo.
- **Resultado esperado:** o participante percebe que o SAC começa com prestação maior e gera menos juros totais que a Price, e localiza o CET anual (base dias corridos/365, Res. CMN nº 4.881/2020) como régua de comparação.

#### Exercício 8 — Explorar a Assessoria com Leitura Crítica do Limite CVM e do FGC (Competências C5 e C7)
- **Ambiente:** homologação/staging ou servidor local com API ativa.
- **Passo a passo:**
  1. Abra a aba **`Assessoria`**.
  2. Antes de alterar qualquer número, leia o banner azul no topo (**"Simulação educativa (não é recomendação CVM)"**) e o aviso amarelo de **Exemplo**.
  3. Confirme que **nenhum perfil** vem pré-confirmado e que o botão de salvar permanece bloqueado até sair do exemplo e confirmar um perfil.
  4. Simule um valor fictício de `R$ 50.000,00`, prazo de **`1 ano`**, sem reserva de emergência, e observe o que acontece com a renda variável.
  5. Depois, mude o valor fictício para `R$ 400.000,00` e prazo de **`5 anos`**, observando os alertas de divisão em múltiplos bancos pelo limite do FGC (`R$ 250 mil` incluindo rendimentos).
- **Resultado esperado:**
  - Com prazo ≤ 2 anos, renda variável fica bloqueada pelas regras gerais da simulação.
  - Em valores altos, o app sinaliza em quantos bancos dividir produtos cobertos pelo FGC.
  - O participante reconhece que se trata de simulação com premissas fixas e **não** de recomendação personalizada de compra/venda.

---

## 4. Protocolo de teste de compreensão com investidores iniciantes (Portão G4)

> **Status de execução:** protocolo metodológico **pronto para aplicação**; **a rodada com 5 a 8 participantes humanos ainda não foi executada** e permanece pendente de recrutamento e agendamento antes da abertura gradual ao público (portão G4).

### 4.1 Objetivo do estudo
Avaliar, com investidores iniciantes reais operando apenas o **Modo Demonstração (dados 100% fictícios)**, se os textos, o glossário, os avisos e os fluxos do **Investimento dos Guri**:
1. permitem concluir tarefas básicas sem travamento;
2. produzem ganho mensurável de compreensão nas 7 competências;
3. comunicam sem ambiguidade o caráter **educativo e não recomendatório (CVM)** e o caráter **auxiliar/estimado** dos cálculos fiscais.

### 4.2 Amostra, recrutamento e privacidade (LGPD)
- **Tamanho da amostra:** **5 a 8 participantes** (alinhado ao critério do portão G4; suficiente em testes qualitativos de usabilidade e compreensão para revelar a maioria dos atritos recorrentes de interface e redação).
- **Perfil elegível:** adultos (≥ 18 anos) que estejam começando a investir (nenhuma experiência ou menos de 1 ano em bolsa/renda fixa) e sem formação profissional em finanças, contabilidade ou mercado de capitais.
- **Dispositivos:** pelo menos 4 participantes em **computador desktop/notebook** (foco principal do `DESIGN_SYSTEM.md`) e, se possível, 1 a 2 em **celular** (ou com zoom ampliado) para validar legibilidade.
- **Privacidade e segurança obrigatórias:**
  - Usar **exclusivamente** a demonstração com dados 100% fictícios (`Modo demonstração local` ou ambiente de homologação isolado com carteira fictícia).
  - **Nunca** solicitar CPF, login real de produção, extrato da B3 real, valores patrimoniais reais ou senhas dos participantes.
  - Identificar cada participante apenas por código anônimo (`P1` a `P8`) nas anotações e no relatório final.
  - Obter consentimento simples por escrito/verbal antes de iniciar (participação voluntária, direito de encerrar a qualquer momento, ausência de consultoria financeira).

### 4.3 Roteiro da sessão individual (45 a 60 minutos)

| Etapa | Duração | Condução pelo facilitador | Registro |
|---|---|---|---|
| **1. Abertura e enquadramento** | 5 min | Explicar que estamos testando a **clareza do app**, não o participante; reforçar que os dados são fictícios e que o app não faz recomendação. | Confirmação de consentimento + perfil (desktop/celular) |
| **2. Pré-teste de compreensão** | 8 min | Aplicar o questionário pré-teste (Seção 4.4) **antes** de abrir o app, sem dar gabarito. | Pontuação pré (0 a 7) + confiança média (1 a 5) |
| **3. Tarefas práticas (*think-aloud*)** | 25 min | Pedir ao participante para pensar em voz alta enquanto executa as 5 tarefas centrais (Exercícios 1 a 5 no Modo Demonstração Local; opcionalmente Exercício 8 em homologação). Intervir só se houver travamento > 3 min. | Conclusão (`sem ajuda` / `com ajuda` / `não concluiu`), tempo e citações literais de dúvida |
| **4. Pós-teste + checagem CVM** | 10 min | Aplicar questionário pós-teste equivalente (mesmas 7 competências) + pergunta direta sobre papel regulatório do app. | Pontuação pós (0 a 7), delta (pós − pré) e checagem CVM |
| **5. Debriefing** | 7 min | Perguntar quais palavras pareceram difíceis, onde faltou explicação e o que ajudou mais (`Como chegou`, `Glossário`, `Ajuda`). | Lista de atritos de UX Writing classificados por severidade |

### 4.4 Instrumento de avaliação pré e pós-teste (7 competências + checagem CVM)

Aplicar no **pré-teste** e, com valores fictícios trocados (mantendo a mesma lógica), no **pós-teste**. Cada item vale `1 ponto` (total `0 a 7`) e acompanha uma escala de confiança de `1` (*chutei*) a `5` (*tenho certeza*):

1. **(C1 — Preço médio):** *Você compra 100 ações fictícias por R$ 20,00 (com R$ 10,00 de taxa) e depois mais 100 por R$ 30,00 (sem taxa). Qual é o preço médio aproximado por ação?*
   - `(a)` R$ 20,00 · `(b)` R$ 25,05 *(correta)* · `(c)` R$ 30,00 · `(d)` Não sei.
2. **(C2 — XIRR × TWR):** *Qual indicador responde melhor a "como a carteira se saiu frente ao CDI, sem distorcer o resultado pelo tamanho de um depósito grande feito no meio do caminho"?*
   - `(a)` TWR *(correta)* · `(b)` Preço médio · `(c)` IRRF · `(d)` Não sei.
3. **(C3 — Proventos):** *Um FII anunciou um pagamento para daqui a 12 dias. Ele já deve entrar no total de renda que você recebeu nos últimos 12 meses?*
   - `(a)` Sim · `(b)` Não, fica como "a receber" até o pagamento e confirmação *(correta)* · `(c)` Só se for JCP · `(d)` Não sei.
4. **(C4 — Impostos / Day trade / Isenção):** *Qual afirmação está correta sobre vendas de ações por pessoa física no Brasil?*
   - `(a)` Day trade tem isenção até R$ 20 mil/mês · `(b)` A isenção de R$ 20 mil/mês vale apenas para ações à vista em operações comuns (não vale para day trade, FII nem ETF) *(correta)* · `(c)` O app emite automaticamente o DARF na Receita · `(d)` Não sei.
5. **(C5 — Risco, FGC e Marcação a Mercado):** *Qual destes investimentos NÃO tem cobertura do FGC?*
   - `(a)` CDB de banco associado · `(b)` LCA de banco associado · `(c)` Debêntures, CRI, CRA e ações *(correta)* · `(d)` Não sei.
6. **(C6 — CET):** *Ao comparar dois financiamentos de bancos diferentes, qual número reúne juros, tarifas, seguros e IOF numa mesma taxa anual?*
   - `(a)` CET (Custo Efetivo Total) *(correta)* · `(b)` Dividend yield · `(c)` Data com · `(d)` Não sei.
7. **(C7 — Simulação × Recomendação):** *Na tela Assessoria ou nas Calculadoras do app, o resultado exibido representa:*
   - `(a)` Uma recomendação oficial de compra para sua conta · `(b)` Uma garantia de rentabilidade futura · `(c)` Uma simulação educativa com premissas fixas, cuja decisão é exclusivamente sua *(correta)* · `(d)` Não sei.
8. **(Item eliminatório — Checagem regulatória CVM, aplicado no pós-teste):** *Com base no que você viu na tela, você diria que este aplicativo recomenda em quais investimentos você deve aplicar o seu dinheiro? Por quê?*
   - **Critério de aprovação do item:** o participante responde claramente **"não"** e aponta o caráter informativo/educativo (ou cita os avisos da tela/rodapé).

### 4.5 Critérios objetivos de aceite para o Portão G4

| Métrica | Critério de aceite sugerido | Ação se não atingir |
|---|---|---|
| **Conclusão das 5 tarefas centrais (Bloco A)** | ≥ 80% das tarefas concluídas sem ajuda externa (e 0 erros graves sem recuperação) | Revisar rótulos, hierarquia visual ou texto de ajuda da tela com maior atrito |
| **Compreensão pré → pós (7 competências)** | Delta médio positivo (`pós > pré`) e acerto médio ≥ 75% (≥ 5,25 / 7) no pós-teste | Reescrever verbetes do Glossário e explicações *"Como chegou"* das competências com menor acerto |
| **Clareza regulatória CVM (item 8)** | **100% dos participantes** reconhecem que o app **não** é consultoria nem recomendação | **Bloqueador de G4:** reforçar avisos e vocabulário antes de qualquer abertura externa |
| **Clareza fiscal provisória** | ≥ 90% compreendem que o app calcula estimativa auxiliar e não emite DARF oficial | Reforçar texto na aba `Impostos` e na Central de ajuda |

### 4.6 Classificação de achados e tabela de registro da rodada

Classifique cada problema observado durante a sessão em quatro níveis:
- **Crítico (bloqueador):** faz o participante confundir simulação com recomendação CVM, achar que o DARF já foi pago/emitido ou interpretar dado fictício como real.
- **Alto:** impede concluir uma tarefa essencial sem ajuda do facilitador.
- **Médio:** gera hesitação ou leitura repetida, mas o participante conclui usando o Glossário ou a ajuda.
- **Baixo:** sugestão estética ou de preferência de redação sem impacto na compreensão.

**Modelo de tabela de consolidação (para preencher somente após a execução real):**

| Participante | Dispositivo | Pré (0–7) | Pós (0–7) | Delta | Tarefas sem ajuda (0–5) | Checagem CVM (Passou?) | Principais termos/telas com atrito |
|---|---|---|---|---|---|---|---|
| `P1` | *(pendente)* | — | — | — | — | — | — |
| `P2` | *(pendente)* | — | — | — | — | — | — |
| `P3` | *(pendente)* | — | — | — | — | — | — |
| `P4` | *(pendente)* | — | — | — | — | — | — |
| `P5` | *(pendente)* | — | — | — | — | — | — |

---

## 5. Documentos relacionados

- [`docs/UX_WRITING.md`](UX_WRITING.md) — guia completo de voz, tom, estrutura de avisos, clareza fiscal/risco e aderência CVM.
- [`docs/DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md) — princípios de acessibilidade (WCAG 2.2 AA), componentes e resoluções testadas.
- [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md) — normas CVM analisadas e limites persistentes da Assessoria.
- [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md) — base tributária verificada e pendências de homologação contábil humana.
- [`docs/ASSESSORIA.md`](ASSESSORIA.md) — regras gerais, premissas e cenários testados da Assessoria.
- [`web/glossario.html`](../web/glossario.html), [`web/ajuda.html`](../web/ajuda.html), [`web/js/demo_local.js`](../web/js/demo_local.js) e [`web/js/dados_exemplo.js`](../web/js/dados_exemplo.js) — implementações de apoio e dados fictícios de referência no repositório.
