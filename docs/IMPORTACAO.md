# Formatos de importação

O arquivo é lido no servidor, mostrado para revisão e só então gravado (cifrado). O arquivo original não fica guardado. Importar o mesmo arquivo duas vezes na mesma carteira é bloqueado; "Desfazer" apaga tudo que veio dele.

**Extrato acumulado não duplica.** Pode importar o extrato de janeiro a novembro e depois o de janeiro a dezembro: entra só o que falta. O app compara cada linha com o que a carteira já tem (data, ativo, tipo, quantidade e preço; nos proventos, ativo, tipo, pagamento, valor e quantidade) e conta as repetições. Se o arquivo traz três compras iguais no mesmo dia e a carteira tem duas, entra uma; duas compras legítimas iguais no mesmo dia continuam valendo. Um lançamento feito à mão igual a uma linha do extrato também conta como já existente. A tela mostra quantas linhas foram ignoradas.

**Extrato da B3 e nota de corretagem não duplicam.** O mesmo negócio pode vir das duas fontes: o extrato da B3 sem custos, a nota com custos. Os custos não entram na comparação, então ele entra uma vez só. Se a nota chega depois do extrato, os custos dela completam o lançamento que estava sem custos; desfazer a importação da nota devolve como era (a não ser que o lançamento tenha sido editado depois).

**Tudo ou nada.** A importação é registrada como pendente, os lançamentos são gravados e só então ela vira concluída. Se algo falhar no meio, o que entrou é apagado. Se nem isso der certo, ela aparece como "incompleta" no histórico e o Desfazer limpa tudo.

**Erro de digitação.** Em Lançamentos, o botão Editar corrige qualquer registro, importado ou manual, sem apagar e lançar de novo. O registro editado continua ligado à importação de origem.

| Origem | Como baixar | O que entra |
|---|---|---|
| B3, extrato de Negociação | Área do Investidor > Extratos > Negociação > baixar Excel | Compras e vendas à vista e fracionário. Opções, termo e futuro ficam de fora. Sem custos: complete na revisão ou use as notas de corretagem. |
| B3, extrato de Movimentação | Área do Investidor > Extratos > Movimentação > baixar Excel | Dividendos, JCP, rendimentos de FII, desdobramentos, bonificações (com custo atribuído), leilão de frações. Grupamento pede o fator na revisão. |
| Nota de corretagem (PDF, padrão SINACOR) | Site da corretora | Compras e vendas com custos da nota rateados pelo valor. Ativos sem código na nota pedem o código na revisão. |
| Modelos do app (CSV) | Aba Importar > links dos modelos | Compras e vendas, proventos e renda fixa. |
| Qualquer planilha de banco ou corretora | | Se o formato não for reconhecido, você escolhe o que cada coluna significa. |

Limites: 10 MB, 50 mil linhas, 60 páginas de PDF por arquivo; 200 mil lançamentos de cada tipo por carteira (a importação que passaria disso é recusada inteira). Planilhas com macro e PDFs com senha são recusados.

## Day trade

Não precisa marcar. Na apuração, compra e venda do mesmo ativo no mesmo dia são casadas entre si, pelo preço médio do dia, sem mexer no preço médio da carteira: essa quantidade é day trade (20%, sem isenção, IRRF de 1% sobre o lucro). O que sobrar de compra entra na carteira; o que sobrar de venda sai dela como operação comum. Vale para qualquer origem: extrato da B3, nota, planilha ou lançamento à mão. Limitação: o app não separa por corretora; compra numa corretora e venda em outra no mesmo dia também contam como day trade.

## Venda sem compra no histórico

Se uma venda passa da quantidade que a carteira tem (o extrato importado começa depois da primeira compra, por exemplo), o lucro é apurado só sobre o que havia; a parte sem compra não vira lucro com custo zero. O valor vendido continua contando no limite de R$ 20 mil. O Painel e a aba Impostos avisam quais vendas estão sem compra, e o mês fica marcado como provisório até a compra ser lançada.

## Classes de ativo

O app sugere a classe pelo código (final 3 a 8: ação; 32 a 35 e 39: BDR). Fundos e units com final 11 precisam ser escolhidos na revisão, porque a regra de imposto muda (FII e ETF não têm a isenção de R$ 20 mil). A escolha fica lembrada para as próximas importações.
