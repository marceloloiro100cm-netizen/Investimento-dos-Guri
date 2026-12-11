# Portão por faixa (`portao-faixa`)

Check do GitHub Actions que aplica a regra do ADR-0001 (PR #30): cada PR segue o caminho da sua faixa
antes do merge. Projeto pessoal, de uso de Marcelo e amigos: **não há aprovação humana de Marcelo no
portão**; quem libera é a cadeia de agentes, por rótulos.

| Faixa (rótulo) | Rótulos exigidos para passar |
|---|---|
| `lane-A` | `revisor-ok` |
| `lane-B` | `revisor-ok` + `tester-ok` |
| `lane-C` | `revisor-ok` + especialista do caminho (tabela abaixo) + `validador-ok` |
| nenhum rótulo de faixa | **falha** |

- Falha fechada: o que não está claramente liberado falha.
- Com mais de um rótulo de faixa vale o mais rigoroso (C > B > A).
- **Caminhos sensíveis forçam a faixa C**, mesmo que o rótulo diga A ou B. Renomeações contam o nome antigo e o novo.
  Se o diff for grande demais para a API listar (3.000 arquivos ou mais), vale C e exige **os dois** especialistas.
- O rótulo `aprovado-marcelo` e a aprovação de Marcelo **não contam mais**.

## Especialista da faixa C (um não vale pelo outro)

| Tipo do caminho | Caminhos | Exige |
|---|---|---|
| **Segurança** | `.github/**` (inclusive workflows só de relatório), `firestore.rules`/`storage.rules`, `firestore.indexes.json`, `firebase.json`, `.firebaserc`, nomes com `iam` ou `kms`, `api/cripto.py`, `api/seguranca/**`, `api/main.py`, `api/config.py`, `Dockerfile*`, `.dockerignore`, `requirements*.txt`, `scripts/travar_dependencias.py`, `scripts/*google-cloud*`, infraestrutura (`*.tf`, `terraform/`, `infra/`) | `seguranca-ok` |
| **Fiscal** | `api/calculos/**`, `api/calculadoras.py`, qualquer caminho com `fiscal`, `darf` ou `irpf` | `fiscal-ok` |

- Se o diff tem os dois tipos, exige `seguranca-ok` **e** `fiscal-ok`.
- `lane-C` sem nenhum caminho sensível no diff (risco classificado por quem abriu o PR) aceita `seguranca-ok` **ou** `fiscal-ok`.

## Os selos `*-ok` expiram a cada commit

Revisão antiga não vale para o diff novo. Quando entra commit novo no PR (`synchronize`):

1. `portao-faixa-expirar.yml` **remove** do PR os cinco rótulos `revisor-ok`, `tester-ok`, `seguranca-ok`, `fiscal-ok` e `validador-ok`. É o único workflow do portão com escrita (`pull-requests: write`), só para isso, sem checkout do PR. Tem fila própria e não é cancelado no meio da remoção.
2. O `portao-faixa` desse mesmo evento **ignora** os `*-ok` (`IGNORAR_OK=1`), então não passa por um selo velho durante a corrida entre os dois.
3. Cada rótulo removido dispara uma nova avaliação (`unlabeled`), e o especialista aplica o selo de novo depois de revisar o diff novo.

Para reavaliar um PR, **não** use "Re-run" de uma execução de `synchronize` (ela repete o evento e ignora os selos): aplique ou tire um rótulo, ou use `workflow_dispatch` com o número do PR.

## Como funciona

- Workflows: `.github/workflows/portao-faixa.yml` (decide) e `.github/workflows/portao-faixa-expirar.yml` (remove selos); decisão: `.github/scripts/portao_faixa.py` (só biblioteca padrão); testes: `tests/test_portao_faixa.py` (rodam no job de testes de sempre, sem rede).
- `portao-faixa` roda em `pull_request_target` (abrir, sincronizar, rotular, desrotular) e manualmente (`workflow_dispatch` com o número do PR). Permissões: `contents: read` e `pull-requests: read`.
- Nenhum dos dois **baixa o código do PR**: o checkout é sempre da branch padrão (workflow e script vêm de lá, então o PR não muda as próprias regras), e o PR é lido só pela API (rótulos e lista de arquivos). Sem segredos além do token automático.
- Nomes de arquivo do PR vão para o log e para o resumo do job **sem caracteres de controle** (trocados por `?`) e entre aspas (`repr`), com no máximo 120 caracteres: um nome com quebra de linha não vira comando `::...` do Actions nem título falso no resumo.

## Limites conhecidos (para a revisão de Segurança)

1. **Ainda não é check obrigatório.** Para impedir o merge ele precisa entrar no ruleset (decisão do Gerente).
2. **O nome do check pode ser imitado.** Qualquer workflow de PR (`pull_request`, inclusive de fork) ou um `workflow_dispatch` disparado na branch do PR pode criar um job chamado `portao-faixa` que passa. **Antes de tornar obrigatório:** usar a regra "exigir workflows" do ruleset apontando para o arquivo da branch padrão (ou fixar a origem do check) e tirar ou restringir o `workflow_dispatch`.
3. O check não confere **quem** aplicou cada rótulo: vale para quem tiver permissão de aplicá-los (os agentes agem como a conta dona). É disciplina de processo, não uma barreira contra alguém com escrita no repositório. Aceito pela decisão de Marcelo (projeto pessoal).
4. A lista de caminhos sensíveis é por nome (padrões em `CAMINHOS_SENSIVEIS`); código sensível em arquivo de nome comum não é detectado. Revisar a lista a cada V2 novo (por exemplo, importadores e migrações ainda não estão na lista).
5. Antes do merge deste PR o script e os workflows não existem na branch padrão: o check não roda neles; só passa a valer depois do merge.
6. Os rótulos `revisor-ok`, `tester-ok`, `seguranca-ok`, `fiscal-ok` e `validador-ok` precisam existir no repositório (hoje não existem; criar antes de usar). Se o rótulo não existir, a remoção dá 404 e é ignorada.
7. A remoção dos selos depende do workflow de expiração ter rodado; se ele falhar (erro de API), os selos ficam e o `portao-faixa` do `synchronize` ainda falha (ignora os selos), mas uma avaliação posterior os veria. Quem fundir deve conferir que os selos são posteriores ao último commit.
8. `lane-C` não exige `tester-ok` (regra decidida pelo Gerente), enquanto o fluxo de processo inclui o Tester. Se quiser C ⊇ B, é uma linha em `faltando()`.
