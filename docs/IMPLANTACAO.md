# Implantação (uma vez só)

> **Neste repositório:** `ID` = `investimento-dos-guri-a6cff` (já criado, plano Blaze ativo, app Web `investimento-dos-guri-web` já registrado). Endereço principal: **https://investimentodosguri.web.app**; o endereço `investimento-dos-guri-a6cff.web.app` redireciona para ele. Os passos 1.1, 1.2 e 1.4 já estão feitos.

Tempo estimado: 40 minutos. Tudo no navegador, sem instalar nada no computador.

## 1. Projeto no Firebase

1. Em console.firebase.google.com, crie o projeto (ex.: `investimento-dos-guri`). Anote o **ID do projeto**.
2. Mude para o plano **Blaze** (pagamento por uso). Cloud Run e KMS exigem; para uso familiar o custo fica perto de zero. Crie um **alerta de orçamento** de R$ 20 no Google Cloud (Faturamento > Orçamentos).
3. **Authentication** > Método de login > ative só **Google**. Em Configurações, ative a proteção contra enumeração de e-mail e confira os domínios autorizados (deixe só `investimentodosguri.web.app`, `ID.web.app` e `ID.firebaseapp.com`).
4. **Configurações do projeto** > Seus apps > adicione um app **Web**. Anote `apiKey` e `appId`.
5. **App Check** > registre o app web com **reCAPTCHA Enterprise** (crie a chave para os domínios do passo 3). Anote a chave do site.

## 2. Google Cloud (Cloud Shell)

Abra o Cloud Shell (ícone `>_` no console.cloud.google.com) e rode:

```bash
git clone https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri.git
cd Investimento-dos-Guri
bash scripts/preparar-google-cloud.sh investimento-dos-guri-a6cff
```

O script cria o Firestore em São Paulo (com recuperação de 7 dias e backup semanal), a chave no KMS, as contas de serviço com o mínimo de permissão, o login federado do GitHub e o serviço da API. No fim ele mostra as variáveis do próximo passo.

## 3. Restringir a chave de API do navegador

Google Cloud > APIs e serviços > Credenciais > a chave "Browser key" criada pelo Firebase:
- Restrição de aplicativo: **Referenciadores HTTP**: `https://investimentodosguri.web.app/*`, `https://ID.web.app/*` e `https://ID.firebaseapp.com/*`.
- Restrição de API: Identity Toolkit, Token Service, Firebase App Check e reCAPTCHA Enterprise.

## 4. GitHub

No repositório: Settings > Secrets and variables > Actions > **Variables** (não são segredos), crie:

| Variável | Valor |
|---|---|
| `GCP_PROJECT` | ID do projeto |
| `GCP_WIF_PROVIDER` | mostrado pelo script |
| `GCP_DEPLOYER_SA` | mostrado pelo script |
| `GURI_CHAVE_KMS` | mostrado pelo script |
| `GURI_ORIGENS` | `https://investimentodosguri.web.app,https://ID.web.app,https://ID.firebaseapp.com` |
| `GURI_ADMINS` | seu e-mail Google (vários separados por vírgula) |
| `FIREBASE_API_KEY` | do passo 1.4 |
| `FIREBASE_APP_ID` | do passo 1.4 |
| `RECAPTCHA_SITE_KEY` | do passo 1.5 |

Recomendado:
- Settings > Environments > **producao** > Required reviewers: você. Cada publicação passa a esperar sua aprovação.
- Settings > Branches > proteção da `main`: exigir que "Testes e segurança" passe.
- Settings > Code security: ative Dependabot alerts, secret scanning e push protection.

## 5. Primeira publicação

Actions > "Publicar (API, regras e site)" > Run workflow. Ao terminar, abra `https://investimentodosguri.web.app`, entre com o e-mail de administrador, crie a carteira e convide a família na aba Carteira.

## 6. Conferir

```bash
bash scripts/auditar-google-cloud.sh investimento-dos-guri-a6cff
```

## Atualizar premissas e regras

- CDI, Selic e IPCA das estimativas: `api/calculos/indicadores.py`.
- Regras tributárias: constantes no topo de `api/calculos/consultor.py` e `api/calculos/calc.py`, com testes em `tests/`.
