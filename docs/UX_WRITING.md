# Guia de UX Writing e Linguagem Simples — Investimento dos Guri (V2-30)

> **Escopo e limite regulatório:** este guia padroniza a redação de textos, avisos, rótulos e mensagens de interface do **Investimento dos Guri** para investidores iniciantes. Toda diretriz aqui descrita reforça o caráter **estritamente informativo, educativo e de cálculo** do aplicativo. O app **não presta consultoria nem recomendação individual de valores mobiliários** (ver [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md)) e **não substitui contador habilitado** (ver [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md)).

---

## 1. Objetivo e público-alvo

O **Investimento dos Guri** atende investidores pessoa física iniciantes no Brasil — hoje em uso familiar por convite, com horizonte de abertura gradual (portões G4 e G5) — principalmente em **computador (desktop primeiro)**, preservando clareza no celular e em zoom de 200%, conforme [`docs/DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md).

Este guia existe para garantir que qualquer texto novo ou revisado no aplicativo cumpra quatro compromissos:

1. **Compreensão imediata:** explicar conceitos financeiros e fiscais em português simples, sem exigir formação prévia em finanças.
2. **Transparência de cálculo:** mostrar origem dos números, premissas e data de referência (*"Como chegou"*).
3. **Segurança regulatória e fiscal:** nunca induzir compra, venda ou expectativa de ganho garantido, e sinalizar com clareza o que é estimativa ou cálculo provisório.
4. **Acessibilidade real (WCAG 2.2 AA):** escrever textos que funcionem sem depender de cor, em leitores de tela e sem sobrecarregar quem está aprendendo.

---

## 2. Voz, tom e princípios de português claro

### 2.1 Voz do aplicativo
- **Direta e calma:** vai ao ponto sem rodeios, inclusive diante de erro ou número negativo.
- **Didática sem paternalismo:** explica o termo técnico com respeito, sem infantilizar nem presumir jargão de mesa de operações.
- **Neutra diante de decisões financeiras:** apresenta fatos, regras, custos e cenários; a decisão é sempre de quem usa.

### 2.2 Regras práticas de redação (Linguagem Simples)
- **Uma ideia por frase:** prefira frases curtas (meta prática: até 20 palavras por frase na interface).
- **Voz ativa e ordem direta:** prefira *"O app calcula o preço médio somando os custos"* a *"O preço médio é calculado mediante a incorporação dos custos operacionais"*.
- **Pergunta real antes do nome técnico:** como já adotado na tela **Calculadoras** (`web/js/telas/calculadoras.js`), conduza pela dúvida cotidiana (*"Quanto rende um CDB, LCI ou Tesouro?"*) e deixe o nome técnico como subtítulo auxiliar.
- **Explique a sigla na primeira aparição:** use a forma expandida ou um link para [`web/glossario.html`](../web/glossario.html) (ex.: *JCP — juros sobre capital próprio*, *CET — Custo Efetivo Total*).
- **Números no padrão brasileiro:** `R$ 10.000,00`, `22,5%`, `180 dias`, `07/12/2026`. Evite abreviações ambíguas como `"10k"` ou `"a.a."` sem contexto em rótulos voltados a iniciantes (prefira *"ao ano"* ou *"por mês"*).
- **Botões começam com verbo específico:** prefira *"Confirmar importação"*, *"Salvar plano"*, *"Tentar de novo"*, *"Ocultar valores"* em vez de *"OK"*, *"Enviar"* ou *"Processar"*.
- **Rótulos consistentes com as telas existentes:** mantenha os nomes oficiais de navegação do app (`Painel`, `Assessoria`, `Importar`, `Lançamentos`, `Impostos`, `Proventos`, `Calculadoras`, `Exploração`, `Carteira`).

### 2.3 Explicação em camadas (revelação progressiva)
Para não poluir a tela sem esconder o raciocínio, todo conceito complexo deve seguir até quatro camadas:

| Camada | Onde aparece | Função | Exemplo no app |
|---|---|---|---|
| **1. Rótulo direto** | Cartão, coluna ou botão | Dizer o que o número representa em 2–5 palavras | `Preço médio`, `DARF estimado`, `Resgate em 1 dia` |
| **2. "Como chegou"** | Bloco expansível (`cartaoKpi` em `web/js/components/kpi.js`) | Mostrar a conta exata, premissas e data de referência | Custo total ÷ quantidade; CDI e IPCA de referência |
| **3. Ajuda da tela** | Bloco *"Como usar esta tela"* logo abaixo do título | Explicar o objetivo da seção e a primeira ação esperada | Passo a passo por tela + botão *"Fazer um tour pelo app"* |
| **4. Referência completa** | [`web/glossario.html`](../web/glossario.html), [`web/ajuda.html`](../web/ajuda.html) e [`docs/GLOSSARIO_E_EXERCICIOS.md`](GLOSSARIO_E_EXERCICIOS.md) | Aprofundar conceito, exemplos fictícios e regras gerais | Definição, exemplo numérico fictício e armadilhas comuns |

---

## 3. Fronteira regulatória educativa (aderência à CVM)

Esta seção operacionaliza no texto de interface os limites documentados em [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md) (Resoluções CVM nº 19/2021, nº 20/2021, nº 21/2021 e nº 30/2021; Lei nº 6.385/1976). Enquanto o **parecer jurídico humano** sobre a tela Assessoria estiver **pendente**, toda redação do projeto deve permanecer rigorosamente dentro da faixa educativa e informativa.

### 3.1 Regras inegociáveis de redação regulatória
1. **Nunca recomendar compra, venda ou manutenção de ativo específico:** o app pode calcular, comparar regras gerais e simular cenários sob parâmetros escolhidos pela própria pessoa; nunca pode dizer *"compre X"*, *"venda Y"* ou *"este ativo é ideal para você"*.
2. **Nunca prometer ou insinuar garantia de retorno** (Res. CVM nº 19/2021, art. 12, §1º e art. 18): projeções devem sempre usar verbos condicionais ou descritivos (*"estimativa com premissas fixas"*, *"neste cenário simulado"*) e nunca *"você vai ganhar"* ou *"retorno garantido"*.
3. **Separar visual e textualmente três tipos de dado:**
   - **Realizado / Histórico:** o que já aconteceu na carteira ou em série histórica, sempre com **fonte** e **período/data** (respeitando [`docs/FONTES_DE_MERCADO.md`](FONTES_DE_MERCADO.md)).
   - **Estimativa / Simulação futura:** resultado dependente de premissas fixas, sempre indicando a **data de referência das premissas** e a frase de limite educativo.
   - **Exemplo fictício / Demonstração:** números inventados para aprendizado, sempre rotulados com selo explícito (*"Exemplo"*, *"dados fictícios"*, *"Modo demonstração local"*).
4. **Não atribuir perfil pessoal sem confirmação explícita:** na Assessoria, manter a regra da entrega V2-22 — nenhum perfil vem pré-confirmado como escolha pessoal do usuário.
5. **Avisos não substituem comportamento seguro:** conforme registrado no dossiê CVM (seção 2.3 e seção 5), um aviso de *"não é recomendação"* não neutraliza texto que, na prática, aconselha ou ordena operações. A própria redação principal precisa ser neutra e descritiva.

### 3.2 Vocabulário permitido × vocabulário proibido ou sensível

A tabela abaixo trata diretamente o vocabulário legado apontado como ponto de atenção em [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md) (seção 5, item 2):

| Evitar / Proibido | Por que evitar | Preferir (redação educativa) |
|---|---|---|
| *"Compre / Venda / Aplique em [ativo]"* | Configura recomendação individualizada | *"Simule como esta divisão se comporta"*; *"Compare custos e impostos"* |
| *"Melhor opção para você"* / *"Carteira ideal"* | Sugere julgamento personalizado de adequação | *"Resultado com maior valor líquido nesta simulação"*; *"Divisão simulada pelas regras gerais"* |
| *"Retorno garantido"* / *"Vai render X%"* | Insinua promessa de resultado (Res. CVM 19, art. 12, §1º) | *"Estimativa líquida com premissas de [data]"*; *"Retorno passado não garante retorno futuro"* |
| *"Consultoria"* / *"Consultor"* / *"Recomendação"* (para descrever o app) | Conota atividade privativa de consultor autorizado pela CVM | *"Simulação educativa"*, *"ferramenta de apoio ao estudo"*, *"regras gerais de referência"* |
| *"Suitability"* (em texto voltado ao usuário final) | Jargão regulatório associado à Res. CVM 30/2021 | *"Tolerância a oscilação informada por você"* ou *"limite de oscilação da simulação"* |
| *"Garantido"* (sem especificar quem garante e até qual limite) | Pode confundir garantia de crédito com ausência de risco | *"Coberto pelo FGC até R$ 250 mil por CPF e conglomerado"* ou *"Título público federal (Tesouro Nacional)"* |
| *"Imposto definitivo"* / *"DARF validado"* | Contraria o status provisório de [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md) | *"Estimativa auxiliar de imposto (confira no Sicalc ou com contador)"* |

### 3.3 Textos-padrão de avisos persistentes já adotados (e obrigatórios)

| Local | Texto de referência | Regra de exibição |
|---|---|---|
| **Rodapé global** (`web/js/app.js`) | *"Investimento dos Guri · informação e cálculo para sua decisão, não recomendação. Estimativas usam as premissas indicadas em cada tela."* | Sempre visível em todas as telas, seguido dos links `Ajuda`, `Glossário` e `Privacidade`. |
| **Topo da Assessoria** (`web/js/telas/assessoria.js`) | *"Simulação educativa (não é recomendação CVM). Esta tela usa regras gerais e premissas fixas para estudo. Não conhece sua situação completa, não executa ordens e não substitui profissional autorizado pela CVM."* | Persistente em todos os modos (`Simples`, `Detalhado`, após sair do exemplo). |
| **Junto aos resultados da Assessoria** | *"Limite desta simulação: conteúdo educativo com premissas fixas; não constitui consultoria ou recomendação individual de valores mobiliários."* | Persistente junto a cada simulação exibida. |
| **Faixa do Modo Demonstração** (`web/js/app.js`) | *"Modo demonstração local · dados fictícios · nada é gravado no servidor de produção."* | Fixa no topo enquanto a demonstração local estiver ativa. |
| **Memória de cálculo** (`web/js/telas/calculadoras.js`) | *"Estimativa para planejamento. Não é recomendação nem promessa de rentabilidade; o extrato da instituição é a fonte oficial."* | Incluída no rodapé de toda memória de cálculo exportada. |
| **Relatórios e apuração fiscal** | *"Cálculo auxiliar baseado nos lançamentos registrados e nas regras vigentes cadastradas. Conferir no Sicalc/Receita Federal ou com contador antes de pagar ou declarar."* | Obrigatório em apuração mensal, DARF e relatório anual enquanto durar o status provisório de V2-15. |

---

## 4. Estrutura padronizada de avisos, alertas e estados de interface

Os avisos devem alinhar redação aos quatro níveis semânticos e componentes reutilizáveis definidos em [`docs/DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md) (`web/js/components/estado.js` e `web/js/api.js`).

### 4.1 Fórmula de 3 partes para alertas e erros
Sempre que algo exigir atenção ou falhar, estruture a mensagem em até três frases curtas:

1. **O que aconteceu** (em linguagem comum, sem código técnico ou pilha de erro).
2. **Impacto real** (deixe explícito quando os dados continuam seguros ou quando um valor ficou de fora da conta).
3. **Próximo passo** (uma ação concreta que a pessoa consegue executar agora).

> **Exemplo bom:** *"Sem conexão com o servidor. Seus lançamentos salvos continuam seguros; confira a internet e clique em Tentar de novo."*
>
> **Exemplo ruim:** *"Erro 503 / FetchError: timeout excedido na rota /painel."*

### 4.2 Mapa de níveis semânticos (sem depender só de cor — WCAG 2.2 AA)

| Nível / Classe CSS | Tokens em `DESIGN_SYSTEM.md` | Prefixo ou papel textual recomendado | Quando usar |
|---|---|---|---|
| **Informativo** (`info`) | `--info` / `--info-claro` | *"Aviso:"*, *"Simulação educativa:"* ou *"Modo demonstração:"* | Contexto neutro, limites educativos, confirmação de modo demo |
| **Sucesso** (`ok` / `acento`) | `--acento-tinta` / `--acento-claro` | Verbo no passado (*"Carteira criada"*, *"Importação confirmada"*) | Conclusão segura de ação solicitada pela pessoa |
| **Atenção** (`alerta`) | `--alerta` / `--alerta-claro` | *"Atenção:"*, *"Exemplo:"* ou *"Premissas com mais de 45 dias:"* | Dados incompletos, premissas antigas, DARF provisório, inatividade iminente, risco de concentração/FGC |
| **Erro** (`erro` / `perigo`) | `--perigo` / `--perigo-claro` | *"Não foi possível..."*, *"Dados não aceitos:"* ou *"Sem permissão:"* | Validação impedida, falha de rede/servidor, conflito, limite excedido |

### 4.3 Modelos de texto para estados obrigatórios da interface

| Estado / Componente | Modelo recomendado | Regra de clareza |
|---|---|---|
| **Carregando** (`estadoCarregando`) | *"Carregando painel da carteira…"* / *"Calculando XIRR e TWR da carteira…"* | Dizer o que está sendo carregado; usar `aria-busy="true"` e texto acessível. |
| **Vazio** (`estadoVazio`) | *"Ainda não há lançamentos nesta carteira. Importe o extrato da B3 ou lance a primeira operação à mão."* + botão de ação | Nunca deixar tela em branco nem dizer apenas *"Nenhum registro encontrado"*. |
| **Erro recuperável** (`estadoErro`) | *"Não foi possível carregar as cotações agora. Os valores pelo preço de compra continuam visíveis; tente de novo em instantes."* + botão *"Tentar de novo"* | Sempre oferecer saída clara e preservar contexto. |
| **Premissas desatualizadas** (`avisoDesatualizado`) | *"Atenção: as premissas de CDI, Selic ou IPCA têm mais de 45 dias (referência [data]). Confira as taxas atuais antes de usar esta estimativa."* | Exibir data exata de referência (`VALIDADE_PREMISSAS_DIAS = 45`). |
| **Ativo sem cotação** (`api/cotacoes.py`) | *"Sem cotação no momento"* | **Nunca** substituir preço indisponível por `R$ 0,00`, pois induz erro de avaliação patrimonial. |
| **Sem rede / offline** (`web/js/app.js`) | *"Sem conexão com a internet. Algumas ações precisam de rede para continuar."* | Usar `role="status"` e `aria-live="polite"`; remover automaticamente ao reconectar. |
| **Manutenção** (`telaManutencao`) | *"Sistema em manutenção programada. Nenhum dado foi alterado ou apagado; tente de novo em alguns minutos."* | Informar previsão de retorno quando existir. |
| **Inatividade** (`mostrarAvisoSessao`) | *"Sua sessão termina em 2 minutos por falta de uso. O que não foi salvo será perdido."* + botão *"Continuar conectado"* | Avisar antes de encerrar e dar ação de um clique. |
| **Confirmação destrutiva** (`abrirDialogo`) | Título explícito (*"Apagar esta operação?"*), consequência clara (*"Isso recalcula o preço médio e os impostos do período."*) e botão específico (*"Apagar operação"* × *"Cancelar"*). | Nunca usar *"Tem certeza? Sim / Não"* sem dizer o que será apagado. |

---

## 5. Regras de clareza para termos fiscais e de risco

Erros de interpretação fiscal ou de risco custam dinheiro real. Por isso, todo texto que envolva tributos, rendimentos ou risco no aplicativo deve seguir seis regras explícitas:

### 5.1 Sempre distinguir pares que confundem iniciantes
1. **Bruto × Líquido:** sempre informar se um número já desconta IR, IOF e custos (ex.: *"Valor líquido estimado após IR"* vs. *"Rendimento bruto antes de IR"*).
2. **Valor pago (custo) × Valor de mercado:** deixar explícito que o **custo (preço médio × quantidade)** é a base fiscal do imposto, enquanto o **valor de mercado** reflete a última cotação disponível (ver [`web/ajuda.html#custo`](../web/ajuda.html)).
3. **Estimativa do app × Guia oficial (Sicalc):** o app **não emite DARF**; ele calcula uma estimativa passo a passo para conferência. O texto deve sempre apontar que a emissão oficial ocorre no **Sicalc (Receita Federal)** com o código aplicável (ex.: `6015` para renda variável, sujeito à homologação contábil de V2-15).
4. **Renda × Devolução de capital (amortização):** nunca somar amortização ou devolução de capital como se fosse dividendo; explicar que ela reduz o custo de compra do ativo.
5. **Provento anunciado × estimado × confirmado:** distinguir claramente o que já caiu na conta (`confirmado` / `recebido`), o que já passou da data e pede conferência (`a confirmar`) e o que é projeção futura (`estimado` / `a receber`).
6. **Garantia do FGC × Tesouro Nacional × Crédito sem FGC:** explicar quem garante cada papel — CDB, LCI e LCA contam com cobertura do FGC dentro dos limites vigentes; títulos do Tesouro Direto são garantidos pelo Tesouro Nacional (não dependem do FGC); ações, FIIs, ETFs, debêntures, CRI e CRA **não** têm cobertura do FGC.

### 5.2 Regras de texto para pendências e lacunas de histórico
- **DARF provisório:** quando houver venda sem compra correspondente registrada no histórico, rotular explicitamente como **"DARF provisório"** e informar que o imposto exibido pode estar incompleto até o lançamento da posição anterior (*"Antes do app"*).
- **Regra "1 carteira = 1 CPF":** sempre que o usuário criar carteira ou consultar a isenção mensal de R$ 20 mil em vendas de ações, reforçar que o limite é apurado **por pessoa física (CPF)** e não por corretora nem por carteira separada.
- **Limitações conhecidas declaradas com honestidade:** quando uma funcionalidade tiver limitação técnica conhecida (ex.: verificação de day trade por corretora ou homologação contábil pendente em [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md)), explicar o limite em uma linha clara em vez de escondê-lo.

### 5.3 Regras de redação para risco e oscilação
- **Mostrar queda em reais e em porcentagem:** iniciantes entendem melhor o risco quando veem o impacto no bolso (ex.: *"maior queda no período: -8% (cerca de -R$ 8.000 em uma carteira de R$ 100.000)"*, conforme padrão da aba Assessoria).
- **Explicar a relação prazo × risco:** vincular alertas de renda variável ou crédito privado ao prazo informado (ex.: *"Para dinheiro com prazo de até 2 anos, oscilações de bolsa podem forçar venda com prejuízo"*).
- **Nunca usar metáforas de aposta ou ganho fácil:** evitar *"lucro garantido"*, *"oportunidade imperdível"*, *"bater o mercado"*, *"dinheiro grátis"*.

---

## 6. Checklist editorial para revisão de PRs

Antes de aprovar qualquer mudança de interface ou documentação voltada ao usuário final, revisar os 10 critérios abaixo:

- [ ] **Linguagem simples:** frases curtas, voz ativa, sem jargão técnico sem explicação ou link para o glossário.
- [ ] **Padrão brasileiro:** valores (`R$ 1.234,56`), datas (`dd/mm/aaaa`) e percentuais (`12,5%`) consistentes.
- [ ] **Fronteira CVM:** nenhum verbo imperativo de compra/venda, nenhuma promessa de rentabilidade e aviso educativo mantido onde aplicável.
- [ ] **Origem e frescor:** toda estimativa ou série histórica indica fonte e data de referência; premissas antigas (> 45 dias) disparam aviso.
- [ ] **Separação de exemplo:** dados fictícios estão explicitamente rotulados como exemplo/demonstração.
- [ ] **Precisão fiscal:** distinção clara entre bruto/líquido, custo/mercado e estimativa/guia oficial; nenhum selo de "definitivo" antes da homologação contábil (V2-15).
- [ ] **Risco transparente:** cobertura do FGC, ausência de FGC (debêntures, CRI, CRA, renda variável) e liquidez explicados sem ambiguidade.
- [ ] **Estrutura de 3 partes em erros:** o que houve, se os dados estão seguros e qual é o próximo passo.
- [ ] **Acessibilidade (WCAG 2.2 AA):** sentido compreensível sem cor, botões com verbo específico, gráficos com valores legíveis ou tabela equivalente ([`docs/DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md)).
- [ ] **Rigor de fontes:** nenhuma lei, norma ou estatística inventada; qualquer ponto em aberto marcado explicitamente como pendente ou a confirmar.

---

## 7. Documentos relacionados

- [`docs/GLOSSARIO_E_EXERCICIOS.md`](GLOSSARIO_E_EXERCICIOS.md) — glossário em linguagem simples, roteiro de exercícios no modo demonstração e protocolo de teste com iniciantes.
- [`docs/DESIGN_SYSTEM.md`](DESIGN_SYSTEM.md) — tokens visuais, acessibilidade WCAG 2.2 AA, resoluções e componentes de interface.
- [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md) — análise regulatória (Resoluções CVM 19, 20, 21 e 30) e limites persistentes da Assessoria.
- [`docs/DOSSIE_HOMOLOGACAO_CONTABIL.md`](DOSSIE_HOMOLOGACAO_CONTABIL.md) — normas fiscais verificadas e pontos pendentes de homologação contábil humana.
- [`docs/FONTES_DE_MERCADO.md`](FONTES_DE_MERCADO.md) — política de atribuição de fontes, TTL e separação entre histórico e projeção.
- [`web/glossario.html`](../web/glossario.html) e [`web/ajuda.html`](../web/ajuda.html) — páginas de apoio embarcadas no aplicativo.
