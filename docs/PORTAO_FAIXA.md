# Portão por faixa (`portao-faixa`)

Check do GitHub Actions que aplica a regra do [ADR-0001](ADR/0001-fluxo-de-pr-por-faixas.md): cada PR
segue o caminho da sua faixa antes do merge.

| Faixa (rótulo) | Passa quando |
|---|---|
| `lane-A` | o PR tem o rótulo `revisor-ok` |
| `lane-B` ou `lane-C` | `marceloloiro100cm-netizen` aprovou o commit mais recente do PR, **ou** o rótulo `aprovado-marcelo` foi aplicado por essa pessoa |
| nenhum rótulo de faixa | **falha** |

- Com mais de um rótulo de faixa vale o mais rigoroso (C > B > A).
- Aprovação de commit antigo, descartada ou seguida de "pedir mudanças" não vale. Comentário não anula aprovação.
- O rótulo `aprovado-marcelo` só vale se o último evento de aplicação dele foi de Marcelo e se ele ainda está no PR.

## Como funciona

- Workflow: `.github/workflows/portao-faixa.yml`; decisão: `.github/scripts/portao_faixa.py` (só biblioteca padrão); testes: `tests/test_portao_faixa.py` (rodam no job de testes de sempre, sem rede).
- Roda em `pull_request_target` (abrir, sincronizar, rotular), em `pull_request_review` (aprovações) e manualmente (`workflow_dispatch` com o número do PR).
- Permissões: `contents: read` e `pull-requests: read`. Sem segredos além do token automático. O workflow **não baixa o código do PR**: o checkout é sempre da branch padrão, e o PR é lido só pela API.

## Limites conhecidos (para a revisão de Segurança)

1. **Ainda não é check obrigatório.** Para impedir o merge ele precisa ser incluído no ruleset (decisão do Gerente).
2. **Rótulo `revisor-ok`** vale para quem tiver permissão de aplicar rótulos; o check não confere quem o aplicou (a regra pedida não exige).
3. **Rótulo `aprovado-marcelo` não expira com commits novos.** Quem aprova deve remover o rótulo se o PR mudar. A aprovação por revisão, ao contrário, expira.
4. **Eventos `pull_request_review`** usam o arquivo de workflow do próprio PR (limite do GitHub); o script, porém, vem sempre da branch padrão. Por isso mudanças em `.github/workflows/` e neste portão são faixa C.
5. Enquanto este PR não for mesclado, o script não existe na branch padrão e o check falha de propósito (falha fechada). Ele só passa a valer depois do merge aprovado por Marcelo.
6. Os rótulos `revisor-ok` e `aprovado-marcelo` precisam existir no repositório (hoje não existem; criar antes de usar).
