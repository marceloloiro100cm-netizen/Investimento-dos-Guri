# V2-23 | Risco e garantias

[30 casos fictícios](../oraculos/V2-23_oraculos.json) e [suíte de referência](../tests/test_oraculo_v2_23.py).
Os testes recalculam as respostas sem importar a API. Para validar o painel,
compare a implementação com os mesmos campos de `esperado` em testes separados.

```sh
python -m pytest -q tests/test_oraculo_v2_23.py
```

São 12 vetores de risco, 18 de garantia e um teste adicional do contrato dos dados.
Cada caso indica as fontes pela chave em `fontes`. Data de consulta de todas as fontes: 12/12/2026.

## Risco | T01 a T12

Cenários inteiramente sintéticos. As referências a 2008 e 2020 descrevem formatos
de crise. Os retornos são inventados e não reproduzem índices nem carteiras reais.
A tabela usa R$ 10.000 iniciais, sem custos, impostos ou fluxos, em 12 meses.

| Cenário | Saldo final | Retorno acumulado | Queda máxima | Volatilidade anual |
| --- | ---: | ---: | ---: | ---: |
| T01 · choque inicial | R$ 7.500 | −25% | −40% | 49,06% |
| T02 · crise de crédito | R$ 6.534 | −34,66% | −40,6% | 36,53% |
| T03 · recuperação em V | R$ 10.000 | 0% | −36% | 47,19% |

### Convenções de cálculo adotadas no projeto

- Cada ponto-base (pb) equivale a 0,01 ponto percentual. Use `r = retornos_pb / 10000`.
  As taxas de saída são frações decimais com 12 casas, escritas como texto no JSON.
  Assim, `-0.400000000000` representa −40%. Campos com sufixo `_c` são centavos inteiros.
- Comece com cota 1 e multiplique por `1 + r` a cada período. Retorno acumulado é
  a última cota menos 1. Para o saldo, aplique o retorno antes do aporte de fim de período
  (zero se ausente). T06 separa o aumento de saldo do ganho de investimento.
- A queda máxima relativa é o menor valor de `cota / maior_cota_até_agora − 1`,
  incluindo a cota inicial no pico. Informe zero quando nunca caiu. Para conferir,
  o teste compara todos os pares em ordem temporal. A maior perda monetária
  é a maior diferença positiva entre uma cota anterior e outra posterior, multiplicada
  pelo capital inicial. T04 mostra que os dois piores intervalos podem ser diferentes.
- Volatilidade anual é o desvio padrão **amostral** dos retornos simples multiplicado
  pela raiz de 12 (mensal) ou de 252 (diária, convenção). Com menos de duas observações,
  use `null`. Uma série constante com pelo menos dois pontos retorna zero.
  Para reproduzir os passos do JSON, some os pontos-base em S e seus quadrados em Q.
  Para n observações e k períodos por ano, use `√[k × (nQ − S²) / (n × (n − 1))] / 10000`.
  A suíte confere o resultado pela variância de frações exatas.
- Arredonde só no fim, com meio para cima (`ROUND_HALF_UP`). Cada saída monetária
  parte da curva exata. T11 e T12 detectam arredondamento por período.
  Compare taxas antes da formatação visual. Se o painel exibir menos casas,
  arredonde a referência à mesma precisão.

### Ponto de integração verificado na base ef74054

Com −40%, +25% e dez meses estáveis, `metricas_risco` em `api/calculos/calc.py`
retornou 0% para a queda máxima. A primeira cota já reduzida virou o primeiro pico.
O valor correto em T01 é −40%. Em uma checagem separada dos dez vetores com pelo
menos dois períodos, a queda também divergiu em T04, T07, T08 e T12. Retornos e
volatilidades desses dez casos coincidiram até a tolerância absoluta de 1e-12.
Ao integrar, inclua a cota inicial apenas na curva de patrimônio. Acrescentar um
retorno zero à amostra alteraria a volatilidade.

## Garantia ordinária do FGC | T13 a T30

Os casos simulam a exposição bruta se os grupos indicados fossem atingidos na
`data_evento`. Saldos em carteira, por si só, não consomem a garantia.
Usamos contas individuais, titulares A e B, instituições associadas fictícias para
os créditos elegíveis e grupos conhecidos. Todos os contratos considerados foram
celebrados ou repactuados a partir de 22/12/2017. Não há fusões ou aquisições.

1. Some principal e rendimentos já apurados até o evento. Não projete juros até
   o vencimento. A cobertura é bruta, antes de eventual retenção tributária.
   [FAQ do FGC, itens 14 e 15](https://fgc.org.br/faq) e
   [Resolução CMN 5.279/2026, alterações do art. 2º, §§ 10 e 11](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?numero=5279&tipo=Resolu%C3%A7%C3%A3o+CMN).
2. Separe os produtos conforme a [lista do FGC](https://www.fgc.org.br/pt-br/sobre-garantia-fgc).
   Nos vetores, CDB, RDB, LCI, LCA e poupança são elegíveis. LF, LIG, debêntures,
   CRI, CRA, títulos públicos e fundos de renda fixa ficam fora da garantia ordinária.
   A lista de teste é parcial. Um produto desconhecido exige confirmação.
3. Agrupe créditos elegíveis por titular e instituição ou conglomerado financeiro.
   Aplique **R$ 250.000** uma vez por grupo e titular, mesmo com corretoras diferentes.
   Use o grupo do emissor. Instituição independente ocupa seu próprio grupo.
4. Some os valores limitados por grupo para cada titular. Aplique o saldo disponível
   dos **R$ 1.000.000 por titular a cada quatro anos**. Cada `consumo_c` é um montante
   fictício já imputado ao teto, com a data da intervenção ou liquidação correspondente.
   O primeiro evento coberto inicia o período, incluindo esse dia. Ao completar quatro
   anos, o teto integral volta. O próximo evento coberto inicia outro ciclo.
   T26 a T28 verificam a passagem de 14 para 15 e 16/09/2026. Em T27 há dois grupos
   novos para detectar a liberação incorreta de apenas uma parcela por janela móvel.
   [Regulamento do FGC, Resolução 4.222/2013, Anexo II, art. 2º, §§ 2º a 4º](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?numero=4222&tipo=Resolu%C3%A7%C3%A3o)
   e [FAQ do FGC, item 15](https://fgc.org.br/faq).

**Conferência de T25.** Para R$ 300.000 de crédito elegível e R$ 900.000 de
consumo anterior, R$ 50.000 excedem o teto local e outros R$ 150.000 excedem o
saldo global. A garantia bruta simulada fica em R$ 100.000.
Em todos os vetores, `elegivel_c = excesso_grupo_c + excesso_global_c + garantia_bruta_c`.
O total em `inelegivel_c` é separado. Sem cobertura ordinária não significa perda certa.

**NÃO CONFIRMADO para uma carteira real.** Sem identificação do titular, associação,
conglomerado ou histórico completo de garantias, sinalizar estimativa incompleta.
Não presumir teto integral. Conta conjunta, DPGE, regras de transição, liquidação
em 29 de fevereiro e rateio entre credores em situações especiais estão fora do
escopo. A suíte não substitui a apuração do FGC nem a homologação humana.
