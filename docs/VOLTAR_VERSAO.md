# Voltar a uma versão anterior

> **Rollback coordenado e modo manutenção (V2-09):** para voltar API, site e regras juntos com verificação N/N-1 e tela de manutenção sem apagar dados, use o roteiro em [RUNBOOK_ROLLBACK_MANUTENCAO.md](RUNBOOK_ROLLBACK_MANUTENCAO.md) e gere o plano dry-run com `scripts/plano_rollback.py`.

Use quando uma publicação nova quebrar o app. O banco não volta junto: para dados, veja [RESTAURACAO.md](RESTAURACAO.md).

Cada publicação da `main` cria duas coisas que guardam o histórico:

- **API (Cloud Run `guri-api`, `southamerica-east1`):** cada deploy vira uma revisão (`guri-api-00020-cpg`, …). As antigas ficam guardadas e podem voltar a receber o tráfego.
- **Site (Firebase Hosting):** cada deploy vira uma versão no histórico de lançamentos.

## Caminho normal: desfazer pelo GitHub

A `main` é protegida, então a volta também passa por PR:

```bash
git checkout main && git pull
git checkout -b reverter-<assunto>
git revert <sha-do-commit-ruim>        # um merge squash = um commit
git push -u origin HEAD
gh pr create --fill && gh pr merge --auto --squash
```

Quando as verificações passam, o PR entra e o `publicar.yml` publica de novo, API e site juntos. Leva uns 10 minutos.

## Caminho rápido: voltar já, sem esperar o CI

Para quando o app está fora do ar. Depois, faça também o revert acima: a próxima publicação da `main` sobrescreve a volta rápida.

### API

No Cloud Shell, logado como dono do projeto:

```bash
gcloud run revisions list --service guri-api --region southamerica-east1 --limit 5
gcloud run services update-traffic guri-api --region southamerica-east1 --to-revisions <revisao-boa>=100
```

Conferir: `curl -s https://investimentodosguri.web.app/api/saude` deve trazer `"ok":true`.

Atenção: com o tráfego preso numa revisão, um deploy novo **não** recebe tráfego sozinho. Depois que a correção entrar, devolva o tráfego à revisão mais nova:

```bash
gcloud run services update-traffic guri-api --region southamerica-east1 --to-latest
```

### Site

No console do Firebase: **Hosting → Histórico de lançamentos**, escolha a versão boa → **Reverter**.

Pela linha de comando, o equivalente é clonar a versão para o canal `live`:

```bash
npx firebase-tools hosting:clone <site>:@<id-da-versao> <site>:live
```

### Regras do Firestore

Saem com o site, mas não voltam com ele. Se o problema foi nas regras: no console, **Firestore → Regras**, histórico à esquerda, escolha a versão anterior e publique.

## Cuidados

- Uma versão antiga da API lê os dados gravados pela nova. Até hoje, as mudanças só acrescentaram campos e tipos, e a versão antiga ignora o que não conhece. Se um dia uma mudança alterar o formato de algo já gravado, registre aqui como voltar.
- A chave de criptografia (Cloud KMS) não muda com a versão: qualquer revisão lê os mesmos dados.
- Os segredos (`guri-brapi-token`) são lidos na versão `latest`: voltar a API não volta o segredo.
