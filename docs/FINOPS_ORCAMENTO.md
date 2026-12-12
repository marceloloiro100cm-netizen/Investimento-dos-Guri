# Orçamento mensal de infraestrutura

**Decisão de Marcelo:** escolher o valor mensal e confirmar a moeda da conta (BRL ou USD), o projeto e quem receberá os avisos. Usar um plano por projeto para separar homologação e produção. O plano proposto apenas envia alertas. A cobrança pode continuar após 100%.

## Simular antes de aprovar

Na raiz do repositório, com Python 3, rode o exemplo fictício:

```sh
python scripts/plano_orcamento.py --numero-projeto 123456789012 --moeda BRL --valor 50.00
```

O programa valida as entradas e imprime JSON localmente. Confira o número do projeto, o período MONTH, a moeda, o valor e as três regras de gasto efetivo. O exemplo usa R$ 50 apenas para demonstrar. Erros de entrada encerram com código 2. O script não pede credenciais nem tem opção de aplicar.

| Gasto no mês | Ação de quem recebe | Exemplo com R$ 50 |
|---|---|---|
| 50% | Conferir o ritmo de consumo e os serviços com maior variação | R$ 25 |
| 80% | Identificar a causa e levar a projeção de fechamento a Marcelo | R$ 40 |
| 100% | Avisar Marcelo e registrar sua decisão sobre gasto adicional | R$ 50 |

Após aprovação, o Executor confere projeto, moeda e destinatários em Faturamento → Orçamentos e alertas. Registre mês, projeto, valor aprovado e destinatário responsável. Avisos podem chegar com atraso. Para rever a decisão, simule outro valor e compare os planos antes de aprovar qualquer alteração.

## Fechamento do mês

Em Faturamento → Tabela de custos, selecione o mês da fatura e o projeto, agrupe por serviço e SKU (item cobrado) e exporte o CSV para o responsável financeiro. Compare Cloud Run, Firestore, Hosting, KMS e armazenamento com o mês anterior. Registre separadamente créditos e ajustes. Para custo por usuário, divida o gasto líquido do projeto pela contagem agregada de usuários ativos no mesmo mês. Com zero usuários, registre “sem base de cálculo”. Evite anexar faturas ou identificadores pessoais ao repositório.

[Formato oficial de orçamento do Google Cloud](https://cloud.google.com/billing/docs/reference/budget/rest/v1/billingAccounts.budgets) · [Tabela de custos](https://cloud.google.com/billing/docs/how-to/cost-table)
