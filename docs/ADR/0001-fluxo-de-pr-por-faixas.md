# ADR-0001: Fluxo de PR por faixas A/B/C

- Estado: Proposta (vira Aceita quando este PR for fundido pelo Gerente)
- Data: 2026-12-11
- Pacote V2: V2-01
- Decisor: Marcelo (decisão de 2026-12-11: o Gerente funde sozinho; Marcelo só aprova o deploy em produção)

## Contexto
O Plano Diretor V2 tem 35 pacotes e o trabalho é feito por agentes de IA em ritmo alto (mais de 20 PRs em dois dias antes da Onda 0). Revisar tudo com o mesmo rigor desperdiça tempo nos PRs de baixo risco e deixa passar erro nos de alto risco. Um merge na `main` pode disparar a publicação em produção (`.github/workflows/publicar.yml`), mas a publicação para no ambiente `producao`, que só Marcelo libera.

O fluxo operacional detalhado (estados, falhas, registro) está em `Fluxo_Merge_Maestro.md` (pasta compartilhada da equipe). Este ADR registra a regra no repositório.

## Decisão

### Faixa e rótulo são coisas diferentes
- **Faixa** (A, B ou C) é a classe de risco do PR. É o conceito.
- **Rótulo `lane-A`, `lane-B` ou `lane-C`** é como o repositório registra a faixa. O fluxo de equipe chama o mesmo rótulo de `faixa-X`; no GitHub vale `lane-X`. Equivalência: faixa A = `lane-A`, e assim por diante.
- O Revisor confirma a faixa, e ela só sobe, nunca desce. O check `portao-faixa` também força a faixa C quando o diff toca caminho sensível, seja qual for o rótulo.

### Rótulos de um PR
- `V2-xx`: um único pacote V2 por PR (existe no repositório).
- `lane-A|B|C`: a faixa (existe no repositório).
- `ciclo-1` ou `ciclo-2`: a rodada de correção (existe no repositório).
- Selos de etapa: `revisor-ok`, `tester-ok`, `seguranca-ok`, `fiscal-ok`, `validador-ok`. **Ainda não existem no repositório**; a Integrações vai criá-los. O rótulo `aprovado-marcelo` **não faz parte** desta regra.

### Caminho de cada faixa
| Faixa | O que entra | Caminho até o merge |
|---|---|---|
| A, baixo | docs, textos, testes, UI sem lógica | Programador, CI verde, Revisor (`revisor-ok`) |
| B, médio | lógica de produto, telas com dados, configuração de lint/tipos/cobertura em `api/` ou `tests/` sem mudar comportamento | Programador, CI verde, **Revisor, depois Tester** (`revisor-ok`, `tester-ok`) |
| C, alto | tudo que for sensível (lista abaixo) | Programador, CI verde, Revisor, Tester, Segurança (segurança e permissões) ou Fiscal BR (fiscal e dados), Validador (`revisor-ok`, `seguranca-ok` ou `fiscal-ok`, `validador-ok`) |

O check automático `portao-faixa` confere o mínimo de rótulos acima (na faixa C ele não confere `tester-ok`; o Tester continua no processo). Nas faixas A e B o Validador fecha por pacote V2, não por PR.

### Caminhos que sempre são faixa C
- `.github/**` (workflows, scripts de CI, dependabot), inclusive um workflow novo que só gera relatório.
- `firestore.rules`, `firestore.indexes.json`, `scripts/*google-cloud*`, `firebase.json`.
- Autenticação, KMS, cripto, IAM, permissões, credenciais, ruleset e ambientes do GitHub.
- Migrações, motor fiscal, importação e dados dos pacotes V2-05 a V2-09 e V2-11 a V2-15.
- Mudanças em `publicar.yml` e no próprio `portao-faixa`.
- Enquanto `main.py` e `servicos.py` concentram tudo (V2-03), mudança neles entra no mínimo como B, por classificação do Revisor.

### Quem faz o merge
- **O Gerente funde sozinho**, em squash e com o SHA esperado do PR, quando todas as condições objetivas passam: CI verde no SHA atual, branch atualizada, um único rótulo de faixa, selos da faixa, nenhum rótulo de bloqueio, ciclo no máximo 2.
- **Marcelo não aprova merges.** Ele continua decidindo: o **deploy no ambiente `producao`** (aprovação na tela do GitHub), rollback em produção e qualquer ação com dados reais.
- Os demais agentes abrem PR e aplicam o selo da sua etapa; não fundem.

### Limites
- Um ID V2 por PR e cerca de 400 linhas no máximo; maior que isso, dividir.
- No máximo 3 PRs abertos por pacote V2.
- No máximo 2 ciclos de correção. Depois do 2º, o PR é fechado ou dividido e escalado ao Gerente, sem 3ª tentativa.
- O PR descreve: ID V2, faixa, o que mudou, evidência de testes (link da execução do CI) e pendências.
- O CI precisa estar verde nos checks obrigatórios antes de qualquer revisão.

## Alternativas consideradas
- Mesmo rigor para todos os PRs: seguro, mas lento demais para o volume previsto.
- Sem classificação, só revisão do Revisor: barato, mas sem garantia extra onde o erro custa dinheiro (fiscal) ou expõe dados.
- Aprovação de Marcelo em todo merge ou na faixa C: descartada por ele; o projeto é pessoal, de uso dele e de amigos, e o freio final fica no deploy em produção.

## Consequências
- Ganho: revisão proporcional ao risco, fila previsel e merge sem espera humana.
- Custo: quem abre o PR precisa classificar bem; classificação errada é corrigida pelo Revisor ou forçada pelo `portao-faixa`.
- Risco conhecido: os agentes agem na mesma conta do dono do repositório, então os rótulos de selo valem como regra de protocolo, não como barreira técnica. A correção definitiva é uma identidade separada, sem administração, para os agentes.
- Os selos `*-ok` não são apagados automaticamente quando o diff muda (ver `docs/PORTAO_FAIXA.md`, PR do portao-faixa); quem aplicou o selo o remove se houver commit novo.
- Evidência de sucesso: PRs da faixa A fechados sem retrabalho e nenhum PR da faixa C sem Segurança ou Fiscal BR.
