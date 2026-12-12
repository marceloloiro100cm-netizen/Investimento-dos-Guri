#!/usr/bin/env bash
# Preparação única do Google Cloud para o Investimento dos Guri.
# Rode no Cloud Shell, logado como dono do projeto:
#   bash scripts/preparar-google-cloud.sh ID-DO-PROJETO
# Pode rodar de novo sem estragar nada: cada passo ignora o que já existe.
set -euo pipefail

PROJETO="${1:?Informe o ID do projeto: bash scripts/preparar-google-cloud.sh ID-DO-PROJETO}"
PROJETO_ORIGINAL="investimento-dos-guri-a6cff"
REPO_ORIGINAL="marceloloiro100cm-netizen/Investimento-dos-Guri"
REGIAO="${REGIAO:-southamerica-east1}"
SITE="$(python3 "$(dirname "$0")/config_instalacao.py" --projeto "$PROJETO" --regiao "$REGIAO" --site "${SITE:-}" --somente-site)"
# V2-05/V2-33: prefira IDs numéricos imutáveis do GitHub (não mudam se o repositório for renomeado).
REPO_GITHUB="${REPO_GITHUB:-}"
REPO_GITHUB_ID="${REPO_GITHUB_ID:-}"
REPO_OWNER_ID="${REPO_OWNER_ID:-}"

if [ -n "${REPO_GITHUB_ID}" ] || [ -n "${REPO_OWNER_ID}" ]; then
  if [ -z "${REPO_GITHUB_ID}" ] || [ -z "${REPO_OWNER_ID}" ]; then
    echo "ERRO: informe REPO_GITHUB_ID e REPO_OWNER_ID juntos." >&2
    exit 1
  fi
  if [[ ! "${REPO_GITHUB_ID}" =~ ^[0-9]+$ ]] || [[ ! "${REPO_OWNER_ID}" =~ ^[0-9]+$ ]]; then
    echo "ERRO: REPO_GITHUB_ID e REPO_OWNER_ID devem conter apenas dígitos." >&2
    exit 1
  fi
fi

if [ -n "${REPO_GITHUB}" ] && [[ ! "${REPO_GITHUB}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  echo "ERRO: REPO_GITHUB inválido (use dono/repositorio)." >&2
  exit 1
fi

if [ -z "${REPO_GITHUB_ID}" ] && [ -z "${REPO_GITHUB}" ]; then
  if [ "${PROJETO}" = "${PROJETO_ORIGINAL}" ]; then
    REPO_GITHUB="${REPO_ORIGINAL}"  # o login federado compara maiúsculas/minúsculas
  else
    echo "ERRO: para projeto próprio (${PROJETO}), informe REPO_GITHUB_ID e REPO_OWNER_ID (preferido) ou REPO_GITHUB explícito." >&2
    exit 1
  fi
fi
CRIAR_SA_ADMIN="${CRIAR_SA_ADMIN:-0}"  # V2-05: 1 cria SA administrativa dedicada (sem vínculo com Cloud Run nem WIF)
API_SA="guri-api@${PROJETO}.iam.gserviceaccount.com"
DEPLOY_SA="guri-deployer@${PROJETO}.iam.gserviceaccount.com"
ADMIN_SA="guri-admin@${PROJETO}.iam.gserviceaccount.com"

passo() { printf '\n== %s\n' "$*"; }
gcloud config set project "$PROJETO" >/dev/null
NUMERO="$(gcloud projects describe "$PROJETO" --format='value(projectNumber)')"

passo "Ativando as APIs necessárias"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudkms.googleapis.com \
  firestore.googleapis.com iamcredentials.googleapis.com sts.googleapis.com firebase.googleapis.com \
  firebasehosting.googleapis.com firebaserules.googleapis.com firebaseappcheck.googleapis.com \
  recaptchaenterprise.googleapis.com identitytoolkit.googleapis.com

passo "Firestore em ${REGIAO}, com recuperação de 7 dias, proteção contra exclusão e backup semanal"
gcloud firestore databases create --location="$REGIAO" --type=firestore-native 2>/dev/null || echo "(já existe)"
gcloud firestore databases update --database='(default)' --enable-pitr --delete-protection
gcloud firestore backups schedules create --database='(default)' --recurrence=weekly --day-of-week=SUN \
  --retention=14w 2>/dev/null || echo "(agenda de backup já existe)"

passo "Chave mestra no Cloud KMS (rotação a cada 90 dias)"
gcloud kms keyrings create guri --location="$REGIAO" 2>/dev/null || echo "(chaveiro já existe)"
gcloud kms keys create dados --keyring=guri --location="$REGIAO" --purpose=encryption \
  --rotation-period=90d --next-rotation-time="$(date -u -d '+90 days' +%Y-%m-%dT%H:%M:%SZ)" 2>/dev/null \
  || echo "(chave já existe)"

passo "Contas de serviço com o mínimo de permissão (V2-05: execução / publicação / admin separados)"
gcloud iam service-accounts create guri-api --display-name="Investimento dos Guri: API (execução)" 2>/dev/null || true
gcloud iam service-accounts create guri-deployer --display-name="Investimento dos Guri: publicação (GitHub Actions)" 2>/dev/null || true
if [ "${CRIAR_SA_ADMIN}" = "1" ]; then
  # Identidade administrativa dedicada para operações manuais/break-glass: nunca ligada ao Cloud Run nem ao GitHub OIDC.
  gcloud iam service-accounts create guri-admin --display-name="Investimento dos Guri: administração (break-glass)" 2>/dev/null || true
fi
for papel in roles/datastore.user roles/firebaseauth.viewer; do
  gcloud projects add-iam-policy-binding "$PROJETO" --member="serviceAccount:${API_SA}" --role="$papel" \
    --condition=None --quiet >/dev/null
done
gcloud kms keys add-iam-policy-binding dados --keyring=guri --location="$REGIAO" \
  --member="serviceAccount:${API_SA}" --role=roles/cloudkms.cryptoKeyEncrypterDecrypter --quiet >/dev/null
for papel in roles/run.developer roles/firebasehosting.admin roles/firebaserules.admin \
             roles/datastore.indexAdmin roles/serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "$PROJETO" --member="serviceAccount:${DEPLOY_SA}" --role="$papel" \
    --condition=None --quiet >/dev/null
done
gcloud iam service-accounts add-iam-policy-binding "$API_SA" --member="serviceAccount:${DEPLOY_SA}" \
  --role=roles/iam.serviceAccountUser --quiet >/dev/null

passo "Repositório de imagens da API"
gcloud artifacts repositories create guri --repository-format=docker --location="$REGIAO" 2>/dev/null || true
gcloud artifacts repositories add-iam-policy-binding guri --location="$REGIAO" \
  --member="serviceAccount:${DEPLOY_SA}" --role=roles/artifactregistry.writer --quiet >/dev/null

WIF_ORIGEM="${REPO_GITHUB:-repository_id=${REPO_GITHUB_ID}, repository_owner_id=${REPO_OWNER_ID}}"
passo "Login federado do GitHub (só a main de ${WIF_ORIGEM} pode publicar)"
gcloud iam workload-identity-pools create github --location=global --display-name="GitHub Actions" 2>/dev/null || true
if [ -n "${REPO_GITHUB_ID}" ] && [ -n "${REPO_OWNER_ID}" ]; then
  gcloud iam workload-identity-pools providers create-oidc github --location=global --workload-identity-pool=github \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.repository_id=assertion.repository_id,attribute.repository_owner_id=assertion.repository_owner_id,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository_id=='${REPO_GITHUB_ID}' && assertion.repository_owner_id=='${REPO_OWNER_ID}' && assertion.ref=='refs/heads/main'" 2>/dev/null || true
  gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" --role=roles/iam.workloadIdentityUser \
    --member="principalSet://iam.googleapis.com/projects/${NUMERO}/locations/global/workloadIdentityPools/github/attribute.repository_id/${REPO_GITHUB_ID}" \
    --quiet >/dev/null
else
  echo "AVISO (V2-05): REPO_GITHUB_ID e REPO_OWNER_ID não informados; usando nome mutável do repositório."
  gcloud iam workload-identity-pools providers create-oidc github --location=global --workload-identity-pool=github \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository=='${REPO_GITHUB}' && assertion.ref=='refs/heads/main'" 2>/dev/null || true
  gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" --role=roles/iam.workloadIdentityUser \
    --member="principalSet://iam.googleapis.com/projects/${NUMERO}/locations/global/workloadIdentityPools/github/attribute.repository/${REPO_GITHUB}" \
    --quiet >/dev/null
fi

passo "Serviço da API no Cloud Run (imagem provisória até a primeira publicação)"
if ! gcloud run services describe guri-api --region="$REGIAO" >/dev/null 2>&1; then
  gcloud run deploy guri-api --image=us-docker.pkg.dev/cloudrun/container/hello --region="$REGIAO" \
    --service-account="$API_SA" --allow-unauthenticated --max-instances=2 --ingress=all --quiet
fi
# A rota precisa ser pública para o Firebase Hosting encaminhar /api/**; quem protege é a própria API
# (login Google, App Check e convite em toda rota).
gcloud run services add-iam-policy-binding guri-api --region="$REGIAO" --member=allUsers \
  --role=roles/run.invoker --quiet >/dev/null

passo "Pronto. Crie estas variáveis no GitHub (Settings > Secrets and variables > Actions > Variables):"
cat <<FIM
GCP_PROJECT=${PROJETO}
GCP_REGION=${REGIAO}
FIREBASE_HOSTING_SITE=${SITE}
GCP_WIF_PROVIDER=projects/${NUMERO}/locations/global/workloadIdentityPools/github/providers/github
GCP_DEPLOYER_SA=${DEPLOY_SA}
GURI_CHAVE_KMS=projects/${PROJETO}/locations/${REGIAO}/keyRings/guri/cryptoKeys/dados
GURI_ORIGENS=https://${SITE}.web.app,https://${PROJETO}.web.app,https://${PROJETO}.firebaseapp.com
GURI_ADMINS=seu-email@gmail.com
# Opcional após ativar MFA TOTP no Identity Platform para a conta admin (V2-05):
# GURI_MFA_ADMIN=1
# GURI_MFA_ADMIN_FATORES=totp
FIREBASE_API_KEY=(Configurações do projeto no Firebase > app web)
FIREBASE_APP_ID=(Configurações do projeto no Firebase > app web)
RECAPTCHA_SITE_KEY=(chave reCAPTCHA Enterprise criada para o App Check)
FIM
