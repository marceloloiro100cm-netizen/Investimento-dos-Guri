"""V2-05: verificação da separação entre identidades de execução, publicação e administração.

Valida somente leitura um retrato JSON de políticas IAM/Cloud Run/KMS/WIF, sem alterar
permissões nem chamar a nuvem diretamente. Pode ser usada em testes unitários (com dados
fictícios) e na conferência manual a partir de exportações `gcloud` somente leitura.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass

PAPEIS_AMPLOS = frozenset({"roles/owner", "roles/editor"})

PAPEIS_EXECUCAO_PERMITIDOS = frozenset({
    "roles/datastore.user",
    "roles/firebaseauth.viewer",
})
PREFIXOS_PROIBIDOS_EXECUCAO = (
    "roles/iam.",
    "roles/run.",
    "roles/logging.",
    "roles/artifactregistry.",
    "roles/firebasehosting.",
    "roles/firebaserules.",
    "roles/cloudkms.admin",
    "roles/resourcemanager.",
)

PAPEIS_PUBLICACAO_PERMITIDOS = frozenset({
    "roles/run.developer",
    "roles/firebasehosting.admin",
    "roles/firebaserules.admin",
    "roles/datastore.indexAdmin",
    "roles/serviceusage.serviceUsageConsumer",
})
PAPEIS_PROIBIDOS_PUBLICACAO = frozenset({
    "roles/datastore.user",
    "roles/datastore.owner",
    "roles/firebaseauth.viewer",
    "roles/firebaseauth.admin",
    "roles/cloudkms.cryptoKeyEncrypterDecrypter",
    "roles/cloudkms.admin",
})

PAPEIS_KMS_SENSIVEIS = frozenset({
    "roles/cloudkms.cryptoKeyEncrypterDecrypter",
    "roles/cloudkms.cryptoKeyDecrypter",
    "roles/cloudkms.admin",
    "roles/owner",
    "roles/editor",
})
PAPEIS_IMPERSONACAO = frozenset({
    "roles/iam.serviceAccountUser",
    "roles/iam.serviceAccountTokenCreator",
})


@dataclass(frozen=True)
class AchadoIdentidade:
    codigo: str
    severidade: str  # "critica", "alta", "media"
    identidade: str
    mensagem: str


def _membro_sa(email: str) -> str:
    e = (email or "").strip().lower()
    return e if e.startswith("serviceaccount:") else f"serviceaccount:{e}"


def _papeis_do_membro(bindings: list[dict], membro: str) -> set[str]:
    alvo = _membro_sa(membro)
    puro = (membro or "").strip().lower()
    papeis = set()
    for b in bindings or []:
        membros = {m.strip().lower() for m in (b.get("members") or [])}
        if alvo in membros or puro in membros:
            papeis.add(b["role"])
    return papeis


def validar_condicao_wif(
    condicao: str,
    repo_id: str | None = None,
    owner_id: str | None = None,
    branch: str = "refs/heads/main",
) -> list[AchadoIdentidade]:
    """Confere se o provedor OIDC do GitHub restringe branch e usa IDs numéricos imutáveis."""
    achados: list[AchadoIdentidade] = []
    texto = (condicao or "").strip()
    if not texto:
        return [AchadoIdentidade("WIF_SEM_CONDICAO", "critica", "publicacao",
                                 "provedor WIF sem attributeCondition: qualquer repositório GitHub poderia autenticar")]
    if f"assertion.ref=='{branch}'" not in texto and f'assertion.ref=="{branch}"' not in texto:
        achados.append(AchadoIdentidade("WIF_SEM_BRANCH", "critica", "publicacao",
                                        f"condição WIF não restringe assertion.ref a {branch}"))
    tem_repo_id = bool(re.search(r"assertion\.repository_id\s*==\s*['\"]\d+['\"]", texto))
    tem_owner_id = bool(re.search(r"assertion\.repository_owner_id\s*==\s*['\"]\d+['\"]", texto))
    if not tem_repo_id or not tem_owner_id:
        achados.append(AchadoIdentidade(
            "WIF_ID_MUTAVEL", "alta", "publicacao",
            "condição WIF usa nome mutável do repositório em vez de assertion.repository_id e assertion.repository_owner_id",
        ))
    if repo_id and f"'{repo_id}'" not in texto and f'"{repo_id}"' not in texto:
        achados.append(AchadoIdentidade("WIF_REPO_ID_DIFERENTE", "critica", "publicacao",
                                        "condição WIF não fixa o repository_id esperado"))
    if owner_id and f"'{owner_id}'" not in texto and f'"{owner_id}"' not in texto:
        achados.append(AchadoIdentidade("WIF_OWNER_ID_DIFERENTE", "critica", "publicacao",
                                        "condição WIF não fixa o repository_owner_id esperado"))
    return achados


def auditar_separacao_identidades(estado: dict) -> list[AchadoIdentidade]:
    """Audita a segregação de funções entre execução (API), publicação (CI/CD) e administração.

    Espera um dicionário com chaves (todas opcionais, mas ausências críticas geram achado):
    - `identidades`: {"execucao": str, "publicacao": str, "admin": str}
    - `project_bindings`: lista de {"role": str, "members": [str]}
    - `kms_bindings`: lista de {"role": str, "members": [str]} da chave `dados`
    - `cloud_run_sa`: e-mail da conta de serviço atribuída ao serviço `guri-api`
    - `sa_bindings`: mapa {sa_email: [{"role": str, "members": [str]}]}
    - `sa_user_keys`: mapa {sa_email: [key_id, ...]} (chaves gerenciadas pelo usuário)
    - `wif`: {"condition": str, "repo_id": str | None, "owner_id": str | None}
    """
    achados: list[AchadoIdentidade] = []
    ids = estado.get("identidades") or {}
    exec_sa = (ids.get("execucao") or "").strip().lower()
    pub_sa = (ids.get("publicacao") or "").strip().lower()
    admin_id = (ids.get("admin") or "").strip().lower()

    for papel_nome, valor in (("execucao", exec_sa), ("publicacao", pub_sa), ("admin", admin_id)):
        if not valor:
            achados.append(AchadoIdentidade("IDENTIDADE_AUSENTE", "alta", papel_nome,
                                            f"identidade de {papel_nome} não declarada"))

    # 1. As três identidades precisam ser distintas entre si
    if exec_sa and pub_sa and exec_sa == pub_sa:
        achados.append(AchadoIdentidade("IDENTIDADES_MESMA_CONTA", "critica", "execucao",
                                        "execução e publicação compartilham a mesma conta"))
    if admin_id and admin_id in {exec_sa, pub_sa}:
        achados.append(AchadoIdentidade("ADMIN_COMPARTILHADO", "critica", "admin",
                                        "identidade administrativa não pode ser a mesma de execução ou publicação"))

    project_bindings = estado.get("project_bindings") or []
    kms_bindings = estado.get("kms_bindings") or []
    sa_bindings = {k.lower(): v for k, v in (estado.get("sa_bindings") or {}).items()}
    sa_keys = {k.lower(): v for k, v in (estado.get("sa_user_keys") or {}).items()}

    # 2. Execução (guri-api)
    if exec_sa:
        papeis_exec = _papeis_do_membro(project_bindings, exec_sa)
        for p in sorted(papeis_exec):
            if p in PAPEIS_AMPLOS or p.startswith(PREFIXOS_PROIBIDOS_EXECUCAO):
                achados.append(AchadoIdentidade("EXECUCAO_PAPEL_PROIBIDO", "critica", "execucao",
                                                f"conta de execução não pode ter {p}"))
            elif p not in PAPEIS_EXECUCAO_PERMITIDOS:
                achados.append(AchadoIdentidade("EXECUCAO_PAPEL_EXTRA", "media", "execucao",
                                                f"conta de execução possui papel fora do mínimo: {p}"))
        kms_exec = _papeis_do_membro(kms_bindings, exec_sa)
        if "roles/cloudkms.cryptoKeyEncrypterDecrypter" not in kms_exec:
            achados.append(AchadoIdentidade("EXECUCAO_SEM_KMS", "alta", "execucao",
                                            "conta de execução sem cryptoKeyEncrypterDecrypter na chave dados"))
        if "roles/cloudkms.admin" in kms_exec:
            achados.append(AchadoIdentidade("EXECUCAO_KMS_ADMIN", "critica", "execucao",
                                            "conta de execução não pode administrar a chave KMS"))
        if sa_keys.get(exec_sa):
            achados.append(AchadoIdentidade("CHAVE_JSON_ATIVA", "critica", "execucao",
                                            "conta de execução possui chave JSON gerenciada pelo usuário"))
        exec_sa_roles = {b["role"] for b in sa_bindings.get(exec_sa, [])}
        if "roles/iam.workloadIdentityUser" in exec_sa_roles:
            achados.append(AchadoIdentidade("EXECUCAO_COM_WIF", "critica", "execucao",
                                            "GitHub OIDC não pode autenticar diretamente como conta de execução"))
        # Quem pode agir como execução: somente publicação (via serviceAccountUser; nunca tokenCreator)
        for b in sa_bindings.get(exec_sa, []):
            role = b.get("role", "")
            if role in PAPEIS_IMPERSONACAO:
                for m in b.get("members") or []:
                    if role == "roles/iam.serviceAccountTokenCreator" or (pub_sa and m.strip().lower() != _membro_sa(pub_sa)):
                        achados.append(AchadoIdentidade("IMPERSONACAO_EXECUCAO_EXTRA", "alta", "execucao",
                                                        f"membro inesperado ({m}) com {role} sobre a conta de execução"))

    # 3. Cloud Run deve rodar estritamente com a conta de execução
    cloud_run_sa = (estado.get("cloud_run_sa") or "").strip().lower()
    if exec_sa and cloud_run_sa != exec_sa:
        achados.append(AchadoIdentidade("CLOUD_RUN_SA_ERRADA", "critica", "execucao",
                                        f"Cloud Run roda com '{cloud_run_sa or 'vazio'}' em vez de '{exec_sa}'"))

    # 4. Publicação (guri-deployer)
    if pub_sa:
        papeis_pub = _papeis_do_membro(project_bindings, pub_sa)
        for p in sorted(papeis_pub):
            if p in PAPEIS_AMPLOS or p in PAPEIS_PROIBIDOS_PUBLICACAO or p.startswith("roles/cloudkms."):
                achados.append(AchadoIdentidade("PUBLICACAO_PAPEL_PROIBIDO", "critica", "publicacao",
                                                f"conta de publicação não pode ter {p}"))
            elif p not in PAPEIS_PUBLICACAO_PERMITIDOS:
                achados.append(AchadoIdentidade("PUBLICACAO_PAPEL_EXTRA", "media", "publicacao",
                                                f"conta de publicação possui papel fora do mínimo: {p}"))
        kms_pub = _papeis_do_membro(kms_bindings, pub_sa)
        if kms_pub & PAPEIS_KMS_SENSIVEIS:
            achados.append(AchadoIdentidade("PUBLICACAO_COM_KMS", "critica", "publicacao",
                                            "conta de publicação não pode cifrar, decifrar nem administrar a chave KMS"))
        if sa_keys.get(pub_sa):
            achados.append(AchadoIdentidade("CHAVE_JSON_ATIVA", "critica", "publicacao",
                                            "conta de publicação possui chave JSON gerenciada pelo usuário"))

    # 5. Chave KMS nunca exposta ao público
    for b in kms_bindings:
        membros = set(b.get("members") or [])
        if membros & {"allUsers", "allAuthenticatedUsers"}:
            achados.append(AchadoIdentidade("KMS_PUBLICO", "critica", "execucao",
                                            "chave KMS concedida a allUsers ou allAuthenticatedUsers"))

    # 6. Administração separada (nunca no Cloud Run, nunca no WIF, nunca impersonável pelo deployer/API)
    if admin_id:
        if cloud_run_sa and cloud_run_sa == admin_id:
            achados.append(AchadoIdentidade("ADMIN_NO_CLOUD_RUN", "critica", "admin",
                                            "identidade administrativa não pode executar o serviço Cloud Run"))
        if sa_keys.get(admin_id):
            achados.append(AchadoIdentidade("CHAVE_JSON_ATIVA", "critica", "admin",
                                            "identidade administrativa possui chave JSON gerenciada pelo usuário"))
        for b in sa_bindings.get(admin_id, []):
            role = b.get("role", "")
            membros = [m.strip().lower() for m in (b.get("members") or [])]
            if role == "roles/iam.workloadIdentityUser":
                achados.append(AchadoIdentidade("ADMIN_COM_WIF", "critica", "admin",
                                                "identidade administrativa não pode ser assumida via GitHub OIDC"))
            if role in PAPEIS_IMPERSONACAO:
                for proibido in (pub_sa, exec_sa):
                    if proibido and _membro_sa(proibido) in membros:
                        achados.append(AchadoIdentidade("ADMIN_IMPERSONAVEL", "critica", "admin",
                                                        f"{proibido} não pode atuar como identidade administrativa"))

    # 7. Workload Identity Federation (se fornecido)
    if "wif" in estado and estado["wif"] is not None:
        wif = estado["wif"]
        achados.extend(validar_condicao_wif(
            wif.get("condition", ""),
            repo_id=wif.get("repo_id"),
            owner_id=wif.get("owner_id"),
            branch=wif.get("branch", "refs/heads/main"),
        ))

    return achados


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Uso: python -m seguranca.identidades <retrato-iam.json>", file=sys.stderr)
        return 2
    with open(args[0], encoding="utf-8") as f:
        estado = json.load(f)
    achados = auditar_separacao_identidades(estado)
    for a in achados:
        print(f"[{a.severidade.upper()}] ({a.identidade}) {a.codigo}: {a.mensagem}")
    print(f"Total de achados: {len(achados)}")
    return 1 if achados else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
