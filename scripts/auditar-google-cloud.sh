#!/usr/bin/env bash
# Confere, sem alterar nada (100% somente leitura), se as proteções e a separação
# de identidades (V2-05) do projeto continuam no lugar.
#   bash scripts/auditar-google-cloud.sh ID-DO-PROJETO
set -uo pipefail
PROJETO="${1:?Informe o ID do projeto}"
REGIAO="${REGIAO:-southamerica-east1}"
API_SA="guri-api@${PROJETO}.iam.gserviceaccount.com"
DEPLOY_SA="guri-deployer@${PROJETO}.iam.gserviceaccount.com"
ADMIN_SA="guri-admin@${PROJETO}.iam.gserviceaccount.com"
falhas=0
ok() { printf '  [ok]   %s\n' "$*"; }
ruim() { printf '  [FALHA] %s\n' "$*"; falhas=$((falhas + 1)); }

echo "Firestore"
info="$(gcloud firestore databases describe --database='(default)' --project "$PROJETO" --format=json 2>/dev/null)"
grep -q '"pointInTimeRecoveryEnablement": "POINT_IN_TIME_RECOVERY_ENABLED"' <<<"$info" && ok "recuperação de 7 dias ligada" || ruim "recuperação (PITR) desligada"
grep -q '"deleteProtectionState": "DELETE_PROTECTION_ENABLED"' <<<"$info" && ok "proteção contra exclusão" || ruim "banco sem proteção contra exclusão"

echo "Cloud KMS"
rot="$(gcloud kms keys describe dados --keyring guri --location "$REGIAO" --project "$PROJETO" --format='value(rotationPeriod)' 2>/dev/null)"
[ -n "$rot" ] && ok "rotação da chave: $rot" || ruim "chave sem rotação automática"
membros="$(gcloud kms keys get-iam-policy dados --keyring guri --location "$REGIAO" --project "$PROJETO" --format=json 2>/dev/null)"
grep -q "guri-api@" <<<"$membros" && ok "API tem acesso à chave dados" || ruim "API sem acesso à chave"
grep -q "guri-deployer@" <<<"$membros" && ruim "publicação (guri-deployer) não pode ter acesso ao KMS" || ok "publicação sem acesso à chave KMS"
grep -q "allUsers\|allAuthenticatedUsers" <<<"$membros" && ruim "chave exposta ao público" || ok "chave não é pública"

echo "Contas de serviço e separação execução / publicação / admin (V2-05)"
chaves_dep="$(gcloud iam service-accounts keys list --iam-account "$DEPLOY_SA" --managed-by=user --project "$PROJETO" --format='value(name)' 2>/dev/null)"
[ -z "$chaves_dep" ] && ok "publicação sem chave JSON (só OIDC)" || ruim "existe chave JSON do deployer: apague"
chaves_api="$(gcloud iam service-accounts keys list --iam-account "$API_SA" --managed-by=user --project "$PROJETO" --format='value(name)' 2>/dev/null)"
[ -z "$chaves_api" ] && ok "execução sem chave JSON" || ruim "existe chave JSON da API: apague"

papeis_api="$(gcloud projects get-iam-policy "$PROJETO" --flatten='bindings[].members' --filter="bindings.members:serviceAccount:${API_SA}" --format='value(bindings.role)' 2>/dev/null)"
grep -qE 'roles/(owner|editor|run\.|iam\.|logging\.|cloudkms\.admin)' <<<"$papeis_api" && ruim "execução (guri-api) com papel amplo ou de deploy/admin" || ok "execução sem papéis amplos/admin"

papeis_dep="$(gcloud projects get-iam-policy "$PROJETO" --flatten='bindings[].members' --filter="bindings.members:serviceAccount:${DEPLOY_SA}" --format='value(bindings.role)' 2>/dev/null)"
grep -qE 'roles/(owner|editor|datastore\.user|datastore\.owner|cloudkms\.|firebaseauth\.)' <<<"$papeis_dep" && ruim "publicação (guri-deployer) com papel de dados/KMS/admin" || ok "publicação sem acesso a dados financeiros ou KMS"

run_sa="$(gcloud run services describe guri-api --region "$REGIAO" --project "$PROJETO" --format='value(spec.template.spec.serviceAccountName)' 2>/dev/null)"
[ "$run_sa" = "$API_SA" ] && ok "Cloud Run usa exclusivamente ${API_SA}" || ruim "Cloud Run roda com '${run_sa:-padrao}' em vez de ${API_SA}"

wif_cond="$(gcloud iam workload-identity-pools providers describe github --workload-identity-pool=github --location=global --project "$PROJETO" --format='value(attributeCondition)' 2>/dev/null)"
grep -q "refs/heads/main" <<<"$wif_cond" && ok "WIF restringe branch main" || ruim "WIF não restringe refs/heads/main"
if grep -q "repository_id" <<<"$wif_cond" && grep -q "repository_owner_id" <<<"$wif_cond"; then
  ok "WIF usa repository_id e repository_owner_id imutáveis"
else
  ruim "WIF ainda usa nome mutável do repositório (migrar para repository_id e repository_owner_id)"
fi

if gcloud iam service-accounts describe "$ADMIN_SA" --project "$PROJETO" >/dev/null 2>&1; then
  chaves_adm="$(gcloud iam service-accounts keys list --iam-account "$ADMIN_SA" --managed-by=user --project "$PROJETO" --format='value(name)' 2>/dev/null)"
  [ -z "$chaves_adm" ] && ok "admin (${ADMIN_SA}) sem chave JSON" || ruim "existe chave JSON na conta admin"
  iam_adm="$(gcloud iam service-accounts get-iam-policy "$ADMIN_SA" --project "$PROJETO" --format=json 2>/dev/null)"
  grep -q "workloadIdentityUser" <<<"$iam_adm" && ruim "conta admin não pode ter vínculo WIF (GitHub)" || ok "conta admin isolada do WIF"
  grep -qE "guri-deployer@|guri-api@" <<<"$iam_adm" && ruim "execução/publicação não pode atuar como admin" || ok "conta admin não impersonável pela API nem pelo deployer"
fi

echo "Total de falhas: $falhas"
exit "$falhas"
