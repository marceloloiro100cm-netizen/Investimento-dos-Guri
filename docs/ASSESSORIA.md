# Assessoria

> **Limites regulatórios e escopo (V2-22):** a Assessoria é uma **simulação educativa** baseada em regras gerais e premissas fixas. **Não** presta consultoria ou recomendação individual de valores mobiliários, **não** executa ordens, **não** custodia ativos e **não** substitui profissional autorizado pela CVM. O parecer jurídico humano sobre o enquadramento regulatório (Resoluções CVM 19, 20, 21 e 30) está documentado em [`docs/DOSSIE_CVM_ASSESSORIA.md`](DOSSIE_CVM_ASSESSORIA.md) e permanece **pendente de decisão e contratação por Marcelo**.

## Limites persistentes na ferramenta (V2-22)

- **Aviso regulatório persistente:** a tela exibe aviso permanente no topo e junto aos resultados (inclusive nos modos "Simples" e "Detalhado" e após sair do modo de exemplo).
- **Sem perfil pessoal pré-confirmado:** ao abrir, nenhum perfil vem marcado como escolha confirmada do usuário; salvar plano exige sair do exemplo **e** confirmar explicitamente o perfil.
- **Metadado regulatório na API:** `/api/assessoria/sugerir` e `/api/assessoria/avaliar` retornam `limite_regulatorio` indicando caráter educativo e pendência do parecer CVM.

## Como funciona

A aba **Assessoria** responde a uma pergunta: *tenho este valor, como divido?*

1. Você diz quanto quer investir, por quanto tempo, confirma seu perfil (ou responde 6 perguntas em "Não sei meu perfil") e informa se já tem reserva de emergência.
2. O app simula a divisão por classe e por produto, com o valor final líquido estimado, um cenário ruim, a comparação com um CDB 100% do CDI, a oscilação e quanto dá para resgatar em 1 dia.
3. A simulação também pergunta se você quer **tirar uma mesada todo mês** (já ou depois do prazo, e quanto) e se **prefere investimentos isentos de IR**. As respostas mudam a simulação e aparecem em dois cartões: a estimativa de renda que a carteira paga e como ela teria se saído nos últimos 12 meses.
4. Você ajusta: arraste a barra de cada classe (o que sai de uma vai para Pós-fixado, o que entra sai primeiro de lá) ou abra **Produtos** para escolher onde aplicar e quanto de cada. Tudo recalcula na hora, e os alertas avisam se a divisão saiu das regras.
5. **Salvar plano** guarda a divisão, cifrada, na carteira. Quem é leitor vê os planos, mas não salva.

## Regras usadas (skill Consultor de Investimentos)

| Regra | Como entra |
|---|---|
| Reserva primeiro | Sem reserva, o app separa 6 meses de gasto (ou 20% do valor, se o gasto não for informado) em Tesouro Selic e CDB com liquidez diária |
| Até 2 anos, nada de renda variável | Produtos de renda variável ficam bloqueados e geram erro se usados |
| Vencimento casado | IPCA+, prefixado, debêntures e CRI/CRA só a partir do prazo mínimo de cada um |
| Suitability | Renda variável até 10% (conservador), 40% (moderado) e 75% (agressivo), reduzida em prazos curtos |
| Crédito privado | No máximo 15% e nunca no perfil conservador |
| Carência | LCI/LCA só acima de 6 meses |
| FGC | Até R$ 250 mil por banco contando os rendimentos até o vencimento: o app diz em quantos bancos dividir e quanto aplicar em cada um |
| Teto global do FGC | Acima de R$ 1 milhão garantido no vencimento, o excedente vai para o Tesouro |
| Mínimo prático | Fatia menor que o mínimo do produto (R$ 1.000 em CDB, LCI, debênture; R$ 5.000 numa carteira de ações) se junta ao produto principal da classe |
| Reserva maior que o valor | Todo o valor vai para a reserva, com aviso de quanto ainda falta |
| Custódia do Tesouro Selic | Isenta até R$ 10 mil |

## Perguntas de corretor

| Pergunta | O que muda |
|---|---|
| Mesada a partir de já | 12 meses de mesada ficam em liquidez diária (além da reserva), para não vender na baixa; quando a renda variável cabe no prazo, metade das ações vai para fundos imobiliários, que pagam todo mês, isentos |
| Mesada depois do prazo | A divisão não muda; o app calcula quanto falta e o aporte mensal para chegar lá |
| Valor da mesada ("salário") | Renda que não gasta o principal = patrimônio x rendimento real da carteira (limitado a 6% ao ano) / 12, a regra de retirada da skill (`independencia_financeira`). Se não cabe: patrimônio necessário e por quantos anos a mesada dura |
| Prefere isentos | Pós-fixado em LCI/LCA, parte do IPCA+ em debêntures incentivadas e CRI/CRA (crédito privado até 15%, nunca no conservador), ações com peso em pagadoras de dividendos. O app mostra o efeito no rendimento líquido, que nos 105 cenários foi de -0,34 a +0,69 p.p. ao ano: isenção vale pelo líquido, não por si |

## Últimos 12 meses

O cartão "Se tivesse investido há 12 meses" aplica a divisão aos retornos mensais de dez/2025 a nov/2026 (antes de IR e custos): saldo final, comparação com o CDI, maior queda no caminho (em % e em reais), pior mês, meses no vermelho e oscilação, com gráfico. Cada produto usa o índice que aparece no extrato dele: CDI (pós-fixados, LCI 92%, CDB 112%), IMA-B (Tesouro IPCA+), IRF-M (Tesouro Prefixado; o CDB prefixado rende a mesma taxa sem oscilar), IDA LIQ IPCA Infraestrutura (debêntures, CRI e CRA), IHFA, IFIX, Ibovespa, Ibovespa Smart Dividendos e S&P 500 em reais.

Os dados ficam em `api/historico.py`, tirados das tabelas mensais da Mais Retorno e conferidos com os acumulados publicados (Ibovespa +12,12% em 12 meses, IMA-B +12,35% e IFIX -2,23% no ano). Para atualizar todo mês: tire o mês mais antigo, ponha o novo no fim e rode os testes.

## Premissas

Ficam em `api/assessoria.py` (`PREMISSAS`): Boletim Focus de 07/12/2026 e taxas do Tesouro Direto da mesma data, misturados meio a meio. Atualize esse bloco quando o cenário mudar; os testes avisam se alguma regra quebrar.

## Conferência: 105 cenários de R$ 100 mil

`tests/comparar_assessoria.py` roda 3 perfis x 7 prazos (6 meses a 15 anos) x 5 situações de reserva e compara a sugestão do app com uma análise independente (`tests/oraculo_assessoria.py`): otimização de média e variância com as mesmas regras da skill, que escolhe o melhor produto de cada classe sem olhar a tabela do app.

"Bate" quer dizer: nenhuma regra violada e divisão a no máximo 15 p.p. da análise, ou resultado equivalente (retorno até 0,30 p.p. ao ano abaixo, sem risco maior).

| Rodada | Bate | Distância média |
|---|---|---|
| Tabela genérica da skill, antes da calibração | 0 de 105 | 31,3 p.p. |
| App calibrado, reserva dentro da carteira | 83 de 105 (79%) | 7,5 p.p. |
| App calibrado, reserva como objetivo separado (como a skill manda) | **105 de 105 (100%)** | 3,4 p.p. |

As 22 diferenças da segunda rodada são todas de quem ainda não tem reserva, em prazos de 4 a 15 anos: a análise usa a reserva para assumir mais risco no resto, e o app a trata como objetivo à parte. Em todas as rodadas o app ficou dentro das regras em 105 de 105 cenários. A análise rende em média 0,31 p.p. ao ano a mais porque concentra em um ou dois produtos; o app diversifica (LCI/LCA, Tesouro e CDB em vez de só CDB de banco médio).

Os detalhes de cada cenário ficam em `tests/resultados/`. O `tests/test_assessoria.py` roda tudo no CI.

## Estresse por valor: 735 cenários

`tests/estresse_assessoria.py` repete os 105 cenários com R$ 10, 20, 50, 250, 300, 500 e 700 mil, em três fases:

1. **Skill**: a análise independente roda carregando as contas direto da pasta da skill (`CONSULTOR_SKILL_DIR`), já com as regras que dependem do valor.
2. **Ferramenta**: cada cenário passa pela API de verdade (`POST /api/assessoria/sugerir`, com login e App Check).
3. **Bater**: alocação (mesma régua de antes), reserva em reais, mínimos práticos, número de bancos do FGC e teto de R$ 1 milhão.

| Valor | Antes das correções | Depois |
|---|---|---|
| R$ 10 mil | 28 de 105 | 105 de 105 |
| R$ 20 mil | 42 de 105 | 105 de 105 |
| R$ 50 mil | 67 de 105 | 105 de 105 |
| R$ 250 mil | 47 de 105 | 105 de 105 |
| R$ 300 mil | 40 de 105 | 105 de 105 |
| R$ 500 mil | 24 de 105 | 105 de 105 |
| R$ 700 mil | 54 de 105 | 105 de 105 |
| **Total** | **302 de 735 (41%)** | **735 de 735** |

O que o estresse encontrou e foi corrigido: reserva maior que o valor sem aviso do que falta (126 casos); fatias abaixo do mínimo prático em valores pequenos (52); nenhuma orientação de quantos bancos usar no FGC, que conta os rendimentos (249); saldo garantido acima de R$ 1 milhão sem aviso (12); e arredondamento que deixava a reserva R$ 40 curta em R$ 700 mil (12).

Diferença que ficou, por escolha: no perfil conservador e em prazos curtos o app guarda parte do pós-fixado em Tesouro Selic, e a análise põe tudo no CDB de banco médio que paga mais. A classe é a mesma; o retorno da análise fica em média 0,47 p.p. ao ano acima no conservador e 0,2 p.p. nos outros perfis. Detalhes em `tests/resultados/estresse/`.

## Mesada: carteira que paga renda já (300 testes com R$ 400 mil)

Com "Mesada a partir de já", a ferramenta monta a carteira só com o que paga: CDB e Tesouro Selic (saque do rendimento), Tesouro IPCA+ e Prefixado com Juros Semestrais 2037, CRI e CRA com juros mensais, FII e ações pagadoras de dividendos. A pessoa escolhe entre gastar todo o rendimento ou reinvestir a inflação. O cartão "Seu salário" mostra o que cai na conta em cada um dos próximos 12 meses (calendário de renda da skill, `calendario_renda`), o mês mais fraco e quanto da renda é correção da inflação.

`tests/estresse_mesada.py` roda 3 perfis x 5 prazos x 5 mesadas x isenção x modo = 300 cenários: a análise da skill (`tests/oraculo_mesada.py`) primeiro, a ferramenta pela API depois, e as duas carteiras medidas com o calendário da skill.

| Critério (de 300) | Antes | Depois |
|---|---|---|
| Sem alerta de erro | 300 | 300 |
| Paga ao menos 90% da renda da carteira da skill | 0 | 300 |
| Veredito "cabe" igual ao da skill | 228 | 294 |
| Colchão de 12 meses de mesada | 300 | 300 |
| Risco até 1,5 p.p. acima do da skill | 300 | 300 |
| **Bate em tudo** | **0** | **294** |

Renda média por mês: R$ 620 antes, R$ 3.103 depois, R$ 3.123 na análise da skill. Os 6 vereditos diferentes ficam com a mesada a menos de 3% do que as carteiras pagam, e a ferramenta avisa "no limite".

A simulação do relatório (R$ 400 mil, moderado, 10 anos, gastando o rendimento) está em `tests/simulacao_mesada_400k.py` e é validada por `tests/validar_mesada_400k.py`, que refaz cada mês por outro caminho.

