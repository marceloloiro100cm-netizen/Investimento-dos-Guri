# ADR-0001: Fluxo de PR por faixas A/B/C

- Estado: Proposta (aguarda aprovação de Marcelo)
- Data: 2026-12-11
- Pacote V2: V2-01
- Decisor: Marcelo

## Contexto
O Plano Diretor V2 tem 35 pacotes e o trabalho é feito por agentes de IA em ritmo alto (mais de 20 PRs em dois dias antes da Onda 0). Revisar tudo com o mesmo rigor desperdiça tempo nos PRs de baixo risco e deixa passar erro nos de alto risco. Além disso, um merge na `main` pode disparar a publicação em produção (`.github/workflows/publicar.yml`).

## Decisão
Todo PR leva três rótulos que já existem no repositório:

- `V2-xx`: um único pacote V2 por PR.
- `lane-A`, `lane-B` ou `lane-C`: a faixa de risco, escolhida ao abrir o PR.
- `ciclo-1` ou `ciclo-2`: a rodada de correção em que o PR está.

| Faixa | O que entra | Caminho | Validador |
|---|---|---|---|
| A, baixo | docs, textos, testes, UI sem lógica | Programador, CI verde, Revisor em lote | por pacote V2 |
| B, médio | lógica de produto, telas com dados, config de lint/tipos/cobertura sem mudar comportamento | Programador, CI, Tester (evidência do CI), Revisor | por pacote V2 |
| C, alto | autenticação, KMS, regras, migrações, V2-05 a V2-09, motor fiscal e dados V2-11 a V2-15 | Programador, CI, Tester, Revisor, Segurança ou Fiscal BR, Validador | por PR |

Limites:
- Um ID V2 por PR e cerca de 400 linhas no máximo; maior que isso, dividir.
- No máximo 3 PRs abertos por pacote V2.
- No máximo 2 ciclos de correção. Depois do 2º, o PR é fechado ou dividido e escalado ao Gerente, sem 3ª tentativa.
- O PR descreve: ID V2, faixa, o que mudou, evidência de testes (link da execução do CI) e pendências.
- O CI precisa estar verde nos checks obrigatórios antes de qualquer revisão.
- Só Marcelo aprova o merge. Agentes abrem PR, nunca fazem merge, porque o merge na `main` pode publicar em produção.
- Mudanças em `publicar.yml`, segurança, permissões, credenciais, Firebase/GCP ou dados reais são sempre faixa C e exigem autorização explícita.

## Alternativas consideradas
- Mesmo rigor para todos os PRs: seguro, mas lento demais para o volume previsto.
- Sem classificação, só revisão do Revisor: barato, mas sem garantia extra onde o erro custa dinheiro (fiscal) ou expõe dados.

## Consequências
- Ganho: revisão proporcional ao risco e fila previsível.
- Custo: quem abre o PR precisa classificar bem; classificação errada é corrigida pelo Revisor, que pode subir a faixa.
- Evidência de sucesso: PRs da faixa A fechados sem retrabalho e nenhum PR da faixa C sem Segurança ou Fiscal BR.
