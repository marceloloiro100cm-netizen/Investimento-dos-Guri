# Ambiente de homologação (staging), manifesto de versão e compatibilidade N/N-1 (V2-02)

Este documento descreve como validar uma versão nova antes de chegar à produção, sem nunca misturar dados reais com dados de teste.

## 1. Desenho recomendado: projeto separado

- **Regra inegociável:** homologação **nunca** lê nem grava no Firestore de produção e usa apenas **dados fictícios**.
- **Arquitetura escolhida:** projeto Google Cloud / Firebase separado (ex.: `investimento-dos-guri-stg`), criado com o mesmo `scripts/preparar-google-cloud.sh`, com seu próprio Firestore, chave KMS, contas de serviço (`guri-api`, `guri-deployer`) e orçamento próprio.
- **Construir uma vez, publicar pelo digest:** a mesma imagem Docker verificada por digest (`sha256:...`) no teste de fumaça é a que sobe em homologação e, após aprovação de Marcelo, pode ser promovida à produção sem reconstruir.
- O workflow `.github/workflows/staging.yml` é separado de `publicar.yml`, usa o ambiente GitHub `homologacao` e só executa o deploy quando `vars.GCP_STAGING_PROJECT` estiver preenchida.

## 2. Manifesto de versão (`scripts/manifesto_versao.py`)

A cada versão candidata ou homologada, o script gera um arquivo JSON determinístico (`guri-manifesto/v1`) contendo:

| Campo | Função |
|---|---|
| `sha` | Commit exato do código (7 a 40 hex). |
| `ambiente` / `estado` | `local`, `staging` ou `producao`; `candidata`, `staging-ok`, `producao`, `revertida`. |
| `imagem_digest` | Digest imutável (`sha256:...`) da imagem da API (obrigatório em `staging` e `producao`). |
| `artefatos.hash_site` | Hash determinístico de `web/` (ignorando `web/js/config.js` e `config.example.js`). |
| `artefatos.hash_regras`, `hash_indices`, `hash_storage_regras`, `hash_lock` | Hashes das regras do Firestore/Storage, índices e lockfile travado. |
| `versao_contrato` e `compativel_com` | Versão do contrato HTTP e versões N-1 validadas. |

Comandos locais (somente leitura, sem rede):

```bash
python scripts/manifesto_versao.py --ambiente local --estado candidata --saida manifesto.json
python scripts/manifesto_versao.py --validar manifesto.json
```

O mesmo manifesto serve de entrada para o rollback coordenado (V2-09), garantindo que API, site e regras voltem juntos.

## 3. Matriz de compatibilidade N/N-1

Durante uma publicação, o site antigo (N-1) pode falar por alguns instantes com a API nova (N), ou o contrário. A suíte `tests/test_compatibilidade_n_menos_1.py` valida os 4 cenários com dados sintéticos:

| Caso | Front | API | Regras / Dados | Aceite |
|---|---|---|---|---|
| 1 | N | N | N | Fluxo principal completo (saúde, login fictício, carteira, lançamentos, painel, sair) e regras negando acesso direto. |
| 2 | N-1 | N | N | API N aceita payloads mínimos/antigos (sem campos opcionais novos) e mantém chaves estáveis nas respostas. |
| 3 | N | N-1 | N-1 | Front degrada com mensagem clara em erros 404/500/503/rede e tolera ausência de campos opcionais. |
| 4 | N-1 | N | N-1 | API N abre, decifra e calcula carteiras gravadas no formato v1 sem campos opcionais novos; regras seguem `allow read, write: if false`. |

Execução local:

```bash
python -m pytest -q tests/test_compatibilidade_n_menos_1.py
```

## 4. Variáveis do ambiente GitHub `homologacao` (separadas da produção)

| Variável | Uso |
|---|---|
| `GCP_STAGING_PROJECT` | ID do projeto de homologação (vazio = deploy em staging desativado). |
| `GCP_STAGING_WIF_PROVIDER` / `GCP_STAGING_DEPLOYER_SA` | Login federado (OIDC por `repository_id` e `repository_owner_id`) e conta de publicação exclusiva do staging. |
| `GCP_STAGING_URL` | Endereço HTTPS do site de homologação para checagem pós-deploy. |
| `GURI_STAGING_ADMINS`, `GURI_STAGING_ORIGENS`, `GURI_STAGING_CHAVE_KMS` | Configuração da API em homologação (contas fictícias). |
| `FIREBASE_STAGING_API_KEY`, `FIREBASE_STAGING_APP_ID`, `RECAPTCHA_STAGING_SITE_KEY` | Configuração pública do front de homologação. |

## 5. Pendências que dependem de aprovação de Marcelo

1. Aprovar a criação do projeto separado de homologação e o orçamento mensal próprio (proposta em `SRE_Onda1.md`: R$ 20/mês).
2. Autorizar o Executor a rodar `scripts/preparar-google-cloud.sh` no projeto de homologação com OIDC por IDs imutáveis (`repository_id` e `repository_owner_id`).
3. Criar o ambiente `homologacao` no GitHub com as variáveis da tabela acima e uma conta Google fictícia exclusiva para homologação.
4. Decidir a remoção do bypass de administrador e a ativação de `strict_required_status_checks_policy` no ruleset da `main`.
