# Registro de tarefas (backlog único)

Uma linha por tarefa. A fonte da verdade do estado é o PR (rótulos `V2-xx`, `lane-*`, `ciclo-*`); esta tabela é o resumo versionado no repositório. Atualize no mesmo PR que muda o estado.

## Como preencher
- **ID**: pacote V2 e, se houver, sufixo da tarefa (ex.: `V2-04a`).
- **SHA base**: commit da `main` em que o trabalho começou.
- **Estado**: Não iniciado, Em andamento, Em revisão, Aprovado, Mesclado, Bloqueado.
- **Faixa**: A, B ou C, a classe de risco. No GitHub ela é registrada pelo rótulo `lane-A`, `lane-B` ou `lane-C` (ver [ADR-0001](ADR/0001-fluxo-de-pr-por-faixas.md)).
- **Ciclo**: 1 ou 2 (máximo 2 correções).
- **Evidência**: link da execução do CI ou do arquivo que prova.

| ID | Título | Estado | Faixa | Ciclo | SHA base | PR | Dono | Dependências | Evidência |
|---|---|---|---|---|---|---|---|---|---|
| V2-23 | Risco (estresse, drawdown, volatilidade) e garantias FGC | Em revisão | B | 1 | `ef3d01f` | Pendente | Programador | PR #71 | `tests/test_v2_23_risco_garantias.py` |
| V2-35a | Patrimônio ampliado e IA educativa local (opt-in, 1ª fatia) | Em revisão | B | 1 | `ef74054` | Pendente | Programador | V2-06, V2-22, V2-25 | `tests/test_v2_35_patrimonio_ia.py` |
