# Portão por faixa (`portao-faixa`)

Check do GitHub Actions que aplica a regra do ADR-0001 (PR #30): cada PR segue o caminho da sua faixa
antes do merge. Projeto pessoal, de uso de Marcelo e amigos: **não há aprovação humana de Marcelo no
portão**; quem libera é a cadeia de agentes, por rótulos.

| Faixa (rótulo) | Rótulos exigidos para passar |
|---|---|
| `lane-A` | `revisor-ok` |
| `lane-B` | `revisor-ok` + `tester-ok` |
| `lane-C` | `revisor-ok` + (`seguranca-ok` **ou** `fiscal-ok`) + `validador-ok` |
| nenhum rótulo de faixa | **falha** |

- Falha fechada: o que não está claramente liberado falha.
- Com mais de um rótulo de faixa vale o mais rigoroso (C > B > A).
- **Caminhos sensíveis forçam a faixa C**, mesmo que o rótulo diga A ou B: `.github/**`, regras do Firestore/Storage,
  `firebase.json`, IAM/KMS (`api/cripto.py`, `api/seguranca/**`, nomes com `iam` ou `kms`), infraestrutura
  (`*.tf`, `terraform/`, `infra/`) e motor fiscal (`api/calculos/**`, `api/calculadoras.py`, caminhos com
  `fiscal`, `darf` ou `irpf`). Renomeações contam o nome antigo e o novo. Se o diff for grande demais para a API
  listar (3.000 arquivos ou mais), vale C.
- O rótulo `aprovado-marcelo` e a aprovação de Marcelo **não contam mais**.

## Como funciona

- Workflow: `.github/workflows/portao-faixa.yml`; decisão: `.github/scripts/portao_faixa.py` (só biblioteca padrão); testes: `tests/test_portao_faixa.py` (rodam no job de testes de sempre, sem rede).
- Roda em `pull_request_target` (abrir, sincronizar, rotular, desrotular) e manualmente (`workflow_dispatch` com o número do PR).
- Permissões: `contents: read` e `pull-requests: read`. Sem segredos além do token automático. O workflow **não baixa o código do PR**: o checkout é sempre da branch padrão (workflow e script vêm de lá, então o PR não muda as próprias regras), e o PR é lido só pela API (rótulos e lista de arquivos).

## Limites conhecidos (para a revisão de Segurança)

1. **Ainda não é check obrigatório.** Para impedir o merge ele precisa entrar no ruleset (decisão do Gerente).
2. **Os rótulos `*-ok` NÃO são apagados quando o diff muda.** Apagar rótulo exige `pull-requests: write`, que este workflow não tem de propósito. Quem aplica um `*-ok` deve removê-lo se houver commit novo; o check roda de novo a cada commit, mas só reavalia a faixa e os caminhos, não a idade do rótulo. Caminho de melhoria: etapa separada com permissão de escrita só para remover rótulos `*-ok` em `synchronize`.
3. O check não confere **quem** aplicou cada rótulo; vale para quem tiver permissão de aplicá-los.
4. A lista de caminhos sensíveis é por nome (padrões em `CAMINHOS_SENSIVEIS`); código sensível em arquivo de nome comum não é detectado. Revisar a lista a cada V2 novo.
5. Antes do merge deste PR o script não existe na branch padrão: o check não roda (ou falha fechado) nele; só passa a valer depois do merge.
6. Os rótulos `revisor-ok`, `tester-ok`, `seguranca-ok`, `fiscal-ok` e `validador-ok` precisam existir no repositório (hoje não existem; criar antes de usar).
