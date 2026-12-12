# Implantação (uma vez só)

> **Neste repositório:** `ID` = `investimento-dos-guri-a6cff` (já criado, plano Blaze ativo, app Web `investimento-dos-guri-web` já registrado). Endereço principal: **https://investimentodosguri.web.app**; o endereço `investimento-dos-guri-a6cff.web.app` redireciona para ele. Os passos 1.1, 1.2 e 1.4 já estão feitos.

Para projeto próprio, siga o [guia de instalação independente](INSTALACAO_INDEPENDENTE.md). Defina PROJETO, REGIAO, SITE, URL_DO_SEU_REPOSITORIO, REPO_GITHUB, REPO_GITHUB_ID e REPO_OWNER_ID antes de usar o Cloud Shell. Os endereços acima identificam a instalação original.

## 1. Projeto no Firebase

1. Em console.firebase.google.com, crie o projeto (ex.: `investimento-dos-guri`). Anote o **ID do projeto**.
2. Para a instalação aprovada, confira o plano **Blaze** (pagamento por uso) e o valor de orçamento decidido por Marcelo para o projeto próprio.
3. **Authentication** > Método de login > ative só **Google**. Em Configurações, ative a proteção contra enumeração de e-mail e confira os domínios autorizados da instalação (SITE.web.app, PROJETO.web.app e PROJETO.firebaseapp.com).
4. **Configurações do projeto** > Seus apps > adicione um app **Web**. Anote `apiKey` e `appId`.
5. **App Check** > registre o app web com **reCAPTCHA Enterprise** (crie a chave para os domínios do passo 3). Anote a chave do site.

## 2. Google Cloud (Cloud Shell)

Abra o Cloud Shell (ícone `>_` no console.cloud.google.com) e rode:

```bash
git clone "$URL_DO_SEU_REPOSITORIO" instalacao-guri
cd instalacao-guri
REGIAO="$REGIAO" SITE="$SITE" REPO_GITHUB="$REPO_GITHUB" REPO_GITHUB_ID="$REPO_GITHUB_ID" REPO_OWNER_ID="$REPO_OWNER_ID" \
  bash scripts/preparar-google-cloud.sh "${PROJETO:?Informe o ID do projeto}"
```

O script prepara o Firestore na região escolhida (com recuperação de 7 dias e backup semanal), a chave no KMS, as contas de serviço, o login federado do GitHub e o serviço da API. No fim ele mostra as variáveis do próximo passo.

## 3. Restringir a chave de API do navegador

Google Cloud > APIs e serviços > Credenciais > a chave "Browser key" criada pelo Firebase:
- Restrição de aplicativo: **Referenciadores HTTP**: `https://SITE.web.app/*`, `https://PROJETO.web.app/*` e `https://PROJETO.firebaseapp.com/*`, substituindo os nomes pelos da instalação.
- Restrição de API: Identity Toolkit, Token Service, Firebase App Check e reCAPTCHA Enterprise.

## 4. GitHub

No repositório: Settings > Secrets and variables > Actions > **Variables** (não são segredos), crie:

| Variável | Valor |
|---|---|
| `GCP_PROJECT` | ID do projeto |
| `GCP_REGION` | Região da preparação (padrão southamerica-east1) |
| `FIREBASE_HOSTING_SITE` | Nome do site principal |
| `GCP_WIF_PROVIDER` | mostrado pelo script |
| `GCP_DEPLOYER_SA` | mostrado pelo script |
| `GURI_CHAVE_KMS` | mostrado pelo script |
| `GURI_ORIGENS` | Origens do projeto mostradas pelo script |
| `GURI_ADMINS` | seu e-mail Google (vários separados por vírgula) |
| `FIREBASE_API_KEY` | do passo 1.4 |
| `FIREBASE_APP_ID` | do passo 1.4 |
| `RECAPTCHA_SITE_KEY` | do passo 1.5 |

Recomendado:
- Settings > Environments > **producao** > Required reviewers: você. Cada publicação passa a esperar sua aprovação.
- Settings > Branches > proteção da `main`: exigir que "Testes e segurança" passe.
- Settings > Code security: ative Dependabot alerts, secret scanning e push protection.

## 5. Primeira publicação

Actions > "Publicar (API, regras e site)" > Run workflow. Ao terminar, abra o domínio do site configurado para esta instalação e valide com a conta de ensaio.

## 6. Conferir

```bash
REGIAO="$REGIAO" bash scripts/auditar-google-cloud.sh "${PROJETO:?Informe o ID do projeto}"
```

## Atualizar premissas e regras

- CDI, Selic e IPCA das estimativas: `api/calculos/indicadores.py`.
- Regras tributárias: constantes no topo de `api/calculos/consultor.py` e `api/calculos/calc.py`, com testes em `tests/`.
