# Identidades separadas e MFA administrativo (V2-05)

Este documento descreve a separação entre as identidades de **execução**, **publicação** e **administração** no Investimento dos Guri, e o reforço de **MFA administrativo** na API.

## 1. Matriz de separação de identidades

| Identidade | Conta / Principal | O que pode fazer | O que NUNCA pode ter |
|---|---|---|---|
| **Execução** | `guri-api@<projeto>.iam.gserviceaccount.com` | Rodar o Cloud Run; ler/gravar Firestore (`roles/datastore.user`); ler usuários no Auth (`roles/firebaseauth.viewer`); cifrar/decifrar **somente** a chave KMS `dados` (`roles/cloudkms.cryptoKeyEncrypterDecrypter`). | `owner`, `editor`, `run.*`, `iam.*`, `logging.*`, `cloudkms.admin`, chaves JSON estáticas, vínculo WIF. |
| **Publicação** | `guri-deployer@<projeto>.iam.gserviceaccount.com` | Publicar imagem no Artifact Registry `guri`, atualizar Cloud Run (`roles/run.developer`), publicar Hosting/regras/índices; `roles/iam.serviceAccountUser` **somente** sobre `guri-api`. Entra apenas via OIDC (GitHub Actions na `main`). | `datastore.user`/`owner`, qualquer papel `cloudkms.*`, `firebaseauth.*`, `owner`, `editor`, chaves JSON estáticas, impersonação de `guri-admin`. |
| **Administração** | Conta humana do dono (com 2SV/MFA) ou SA break-glass `guri-admin@<projeto>.iam.gserviceaccount.com` | Operações pontuais e autorizadas (rotação/auditoria KMS, restauração isolada de backup, revisão IAM). | Rodar o serviço Cloud Run, vínculo `workloadIdentityUser` (GitHub OIDC), impersonação por `guri-api` ou `guri-deployer`, chaves JSON estáticas. |

### Login federado (Workload Identity Federation) por IDs imutáveis
O provedor OIDC do GitHub deve fixar `assertion.repository_id`, `assertion.repository_owner_id` e `assertion.ref=='refs/heads/main'`. Nomes de repositório são mutáveis; IDs numéricos não mudam se o repositório for renomeado ou transferido.

### Verificação automatizada (somente leitura)
- **Política local/CI:** `api/seguranca/identidades.py` (`auditar_separacao_identidades` e `validar_condicao_wif`) valida retratos IAM JSON sem tocar na nuvem.
- **Conferência no Cloud Shell:** `bash scripts/auditar-google-cloud.sh ID-DO-PROJETO` (somente `describe`, `list` e `get-iam-policy`).

## 2. MFA administrativo na API (`GURI_MFA_ADMIN`)

Todas as rotas administrativas (`admin=True`: `GET /api/acessos`, `POST /api/acessos`, `POST /api/acessos/revogar`) suportam exigência de segundo fator verificado no token do Firebase Auth / Google Identity Platform (`claims["firebase"]["sign_in_second_factor"]`):

- `GURI_MFA_ADMIN=0` (padrão na fase de implantação expand-contract): mantém compatibilidade enquanto o Identity Platform MFA ainda não foi ativado na nuvem.
- `GURI_MFA_ADMIN=1`: exige segundo fator válido em todas as rotas administrativas; sem ele, responde `403` com `codigo: "mfa_admin"` e registra evento de auditoria `admin_mfa_recusado` (sem consumir cota e sem alterar estado).
- `GURI_MFA_ADMIN_FATORES=totp` (padrão): aceita apenas TOTP (aplicativo autenticador). Valores aceitos pela configuração: `totp` e/ou `phone`; qualquer outro valor falha fechado na inicialização (`ConfiguracaoInvalida`).
- As ações de escrita administrativas continuam exigindo também login recente (`reautenticar=True`, janela de 10 minutos) e teto de sessão de 12 horas.

## 3. Pendências de nuvem e decisão de Marcelo (não aplicadas automaticamente)
1. **Ativar Identity Platform / MFA TOTP** no projeto Firebase e inscrever a conta administrativa (primeiro em homologação/staging, depois produção).
2. **Validar com 2 contas fictícias de homologação** (admin com TOTP + usuário comum sem privilégio admin) antes de ligar `GURI_MFA_ADMIN=1` no Cloud Run.
3. **Migrar o provedor WIF** para `repository_id` e `repository_owner_id` imutáveis (`scripts/preparar-google-cloud.sh`, primeiro em staging).
4. **Executar `scripts/auditar-google-cloud.sh`** no Cloud Shell (somente leitura) para confirmar o estado real na nuvem.
