#!/usr/bin/env bash
# Confere, sem alterar nada, se as proteções do projeto continuam no lugar.
#   bash scripts/auditar-google-cloud.sh ID-DO-PROJETO
set -uo pipefail
PROJETO="${1:?Informe o ID do projeto}"
REGIAO="southamerica-east1"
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
grep -q "guri-api@" <<<"$membros" && ok "só a API cifra e decifra" || ruim "API sem acesso à chave"
grep -q "allUsers\|allAuthenticatedUsers" <<<"$membros" && ruim "chave exposta ao público" || ok "chave não é pública"

echo "Contas de serviço"
chaves="$(gcloud iam service-accounts keys list --iam-account "guri-deployer@${PROJETO}.iam.gserviceaccount.com" --managed-by=user --project "$PROJETO" --format='value(name)' 2>/dev/null)"
[ -z "$chaves" ] && ok "publicação sem chave JSON (só OIDC)" || ruim "existe chave JSON do deployer: apague"
papeis="$(gcloud projects get-iam-policy "$PROJETO" --flatten='bindings[].members' --filter='bindings.members:guri-api@' --format='value(bindings.role)')"
grep -qE 'roles/(owner|editor)' <<<"$papeis" && ruim "API com papel amplo demais" || ok "API sem papéis amplos"

echo "Total de falhas: $falhas"
exit "$falhas"
