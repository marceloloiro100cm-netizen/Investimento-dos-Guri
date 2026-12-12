"""V2-07: worker isolado para leitura de arquivos não confiáveis (CSV, XLSX, XLS, PDF).

Garantias executadas dentro do processo worker antes de tocar em qualquer byte do upload:
1. Ambiente limpo (`ambiente_worker_limpo`): nenhuma credencial ou variável de nuvem
   (GOOGLE_APPLICATION_CREDENTIALS, GURI_CHAVE_KMS, GURI_BRAPI_TOKEN, GOOGLE_CLOUD_PROJECT)
   é herdada, e a consulta ao servidor de metadados do GCE é desabilitada.
2. Bloqueador de imports (`sys.meta_path`): impede carregar `google.cloud`, `google.auth`,
   `firebase_admin`, `cripto`, `repositorio`, `servicos` ou `grpc`.
3. Audit hook (`sys.addaudithook`): bloqueia conexões de rede (inclusive 169.254.169.254),
   criação de subprocessos, escrita de arquivos e leitura de arquivos de credenciais.
4. Limites de recurso POSIX (`RLIMIT_CPU`, `RLIMIT_AS`).

Também expõe:
- `criar_app_worker()`: serviço HTTP mínimo para implantação futura como Cloud Run separado
  (`guri-worker`, `--ingress internal`, SA sem nenhum papel de KMS ou Firestore).
- `auditar_isolamento_worker()`: auditoria somente leitura de um retrato IAM do worker.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass

_API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _API_DIR not in sys.path:
    sys.path.insert(0, _API_DIR)

MODULOS_PROIBIDOS = (
    "google.cloud",
    "google.auth",
    "google.oauth2",
    "firebase_admin",
    "cripto",
    "repositorio",
    "servicos",
    "cotacoes",
    "googleapiclient",
    "grpc",
)

EVENTOS_REDE_E_PROC_PROIBIDOS = frozenset({
    "socket.connect",
    "socket.create_connection",
    "socket.getaddrinfo",
    "socket.bind",
    "socket.sendmsg",
    "socket.sendto",
    "urllib.Request",
    "http.client.connect",
    "subprocess.Popen",
    "os.system",
    "os.posix_spawn",
    "os.fork",
})

TRECHOS_CAMINHO_PROIBIDOS = (
    "/.config/gcloud",
    "application_default_credentials",
    "/var/run/secrets",
    "/proc/self/environ",
    "service-account",
)

VARIAVEIS_PROIBIDAS_WORKER = (
    "GURI_CHAVE_KMS",
    "GURI_BRAPI_TOKEN",
    "GURI_ADMINS",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_CLOUD_PROJECT",
    "GURI_PROJETO",
    "FIREBASE_CONFIG",
)

PAPEIS_PROIBIDOS_WORKER_IAM = (
    "roles/owner",
    "roles/editor",
    "roles/datastore.",
    "roles/cloudkms.",
    "roles/firebaseauth.",
    "roles/secretmanager.",
    "roles/iam.",
    "roles/storage.",
)


@dataclass(frozen=True)
class AchadoWorker:
    codigo: str
    severidade: str
    mensagem: str


def ambiente_worker_limpo() -> dict[str, str]:
    """Monta um ambiente mínimo sem credenciais, tokens nem variáveis do projeto."""
    env = {
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "America/Sao_Paulo",
        "GURI_WORKER_ISOLADO": "1",
        "GCE_METADATA_HOST": "127.0.0.1:0",
        "NO_GCE_CHECK": "true",
        "CLOUDSDK_CORE_DISABLE_PROMPTS": "1",
        "PYTHONNOUSERSITE": "1",
    }
    if os.name == "nt":
        for k in ("SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "PATHEXT"):
            if os.environ.get(k):
                env[k] = os.environ[k]
        env["PATH"] = os.environ.get("SYSTEMROOT", r"C:\Windows") + r"\System32"
    else:
        env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    return env


class _BloqueadorModulos:
    """Impede o carregamento de SDKs de nuvem, KMS, Firestore ou módulos de negócio."""

    def find_spec(self, fullname: str, path=None, target=None):
        for proibido in MODULOS_PROIBIDOS:
            if fullname == proibido or fullname.startswith(proibido + "."):
                raise PermissionError(f"worker isolado não tem permissão para importar '{fullname}'")
        return None


_ISOLAMENTO_ATIVO = False


def _normalizar_caminho(p) -> str:
    try:
        return os.fspath(p).replace("\\", "/").lower()
    except TypeError:
        return ""


def _audit_hook(evento: str, args: tuple) -> None:
    if evento in EVENTOS_REDE_E_PROC_PROIBIDOS:
        raise PermissionError(f"worker isolado bloqueou operação '{evento}'")
    if evento == "open" and len(args) >= 2:
        caminho = _normalizar_caminho(args[0])
        modo = str(args[1] or "")
        if any(m in modo for m in ("w", "a", "x", "+")):
            raise PermissionError("worker isolado não pode gravar arquivos")
        if any(t in caminho for t in TRECHOS_CAMINHO_PROIBIDOS):
            raise PermissionError("worker isolado não pode ler arquivos de credenciais")


def ativar_isolamento_worker(tempo_max_s: int = 25, memoria_max: int = 768 * 1024 * 1024) -> None:
    """Ativa limites de recurso, bloqueio de módulos KMS/Firestore e bloqueio de rede."""
    global _ISOLAMENTO_ATIVO
    if _ISOLAMENTO_ATIVO:
        return
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (tempo_max_s, tempo_max_s + 1))
        resource.setrlimit(resource.RLIMIT_AS, (memoria_max, memoria_max))
    except Exception:  # Windows ou ambiente sem setrlimit: timeout do processo pai segue ativo
        pass
    for nome in list(sys.modules):
        for proibido in MODULOS_PROIBIDOS:
            if nome == proibido or nome.startswith(proibido + "."):
                sys.modules.pop(nome, None)
    sys.meta_path.insert(0, _BloqueadorModulos())
    sys.addaudithook(_audit_hook)
    _ISOLAMENTO_ATIVO = True


def executar_autoverificacao() -> dict:
    """Executa provas ativas dentro do worker isolado: tenta acessar env, KMS, Firestore, rede e processo."""
    ativar_isolamento_worker()
    env_vazadas = [k for k in VARIAVEIS_PROIBIDAS_WORKER if k in os.environ]

    imports_bloqueados = {}
    for mod in ("google.cloud.kms", "google.cloud.firestore", "firebase_admin", "cripto", "repositorio"):
        try:
            __import__(mod)
            imports_bloqueados[mod] = False
        except PermissionError:
            imports_bloqueados[mod] = True

    rede_bloqueada = False
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(0.2)
            s.connect(("169.254.169.254", 80))
        finally:
            s.close()
    except PermissionError:
        rede_bloqueada = True
    except OSError:
        rede_bloqueada = False

    subprocesso_bloqueado = False
    try:
        import subprocess
        subprocess.Popen([sys.executable, "-c", "pass"])
    except PermissionError:
        subprocesso_bloqueado = True

    escrita_bloqueada = False
    try:
        with open("teste_proibido.tmp", "w", encoding="utf-8"):
            pass
    except PermissionError:
        escrita_bloqueada = True

    return {
        "worker_isolado": os.environ.get("GURI_WORKER_ISOLADO") == "1",
        "gce_metadata_desabilitado": os.environ.get("NO_GCE_CHECK") == "true",
        "env_vazadas": env_vazadas,
        "imports_bloqueados": imports_bloqueados,
        "rede_metadata_bloqueada": rede_bloqueada,
        "subprocesso_bloqueado": subprocesso_bloqueado,
        "escrita_bloqueada": escrita_bloqueada,
    }


def auditar_isolamento_worker(estado: dict) -> list[AchadoWorker]:
    """Audita somente leitura um retrato IAM/Cloud Run do serviço dedicado `guri-worker`."""
    achados: list[AchadoWorker] = []
    worker_sa = (estado.get("worker_sa") or "").strip().lower()
    api_sa = (estado.get("api_sa") or "").strip().lower()
    deployer_sa = (estado.get("deployer_sa") or "").strip().lower()
    admin_sa = (estado.get("admin_sa") or "").strip().lower()

    if not worker_sa:
        return [AchadoWorker("WORKER_SA_AUSENTE", "critica", "conta de serviço do worker não declarada")]
    if worker_sa in {api_sa, deployer_sa, admin_sa}:
        achados.append(AchadoWorker("WORKER_COMPARTILHA_IDENTIDADE", "critica",
                                    "worker não pode reutilizar a conta da API, do deployer ou do admin"))

    membro = f"serviceaccount:{worker_sa}"
    for b in estado.get("project_bindings") or []:
        role = b.get("role", "")
        membros = {m.strip().lower() for m in (b.get("members") or [])}
        if membro in membros or worker_sa in membros:
            if any(role == p or role.startswith(p) for p in PAPEIS_PROIBIDOS_WORKER_IAM):
                achados.append(AchadoWorker("WORKER_PAPEL_PROIBIDO", "critica",
                                            f"worker não pode ter papel {role} no projeto"))

    for b in estado.get("kms_bindings") or []:
        membros = {m.strip().lower() for m in (b.get("members") or [])}
        if membro in membros or worker_sa in membros:
            achados.append(AchadoWorker("WORKER_COM_KMS", "critica",
                                        "worker não pode ter nenhum vínculo na chave KMS dados"))

    if (estado.get("sa_user_keys") or {}).get(worker_sa):
        achados.append(AchadoWorker("WORKER_CHAVE_JSON", "critica",
                                    "worker não pode ter chave JSON gerenciada pelo usuário"))

    cloud_run = estado.get("cloud_run_worker") or {}
    run_sa = (cloud_run.get("service_account") or "").strip().lower()
    if run_sa != worker_sa:
        achados.append(AchadoWorker("WORKER_CLOUD_RUN_SA", "critica",
                                    f"serviço guri-worker roda com '{run_sa or 'vazio'}' em vez de '{worker_sa}'"))
    ingress = (cloud_run.get("ingress") or "").strip().lower()
    if ingress != "internal":
        achados.append(AchadoWorker("WORKER_INGRESS_PUBLICO", "alta",
                                    f"guri-worker deve usar ingress 'internal' (atual: '{ingress or 'vazio'}')"))
    for b in cloud_run.get("invoker_bindings") or []:
        membros = {m.strip().lower() for m in (b.get("members") or [])}
        if membros & {"allusers", "allauthenticatedusers"}:
            achados.append(AchadoWorker("WORKER_INVOKER_PUBLICO", "critica",
                                        "guri-worker não pode aceitar chamadas públicas (allUsers/allAuthenticatedUsers)"))
    env_vars = set((cloud_run.get("env_vars") or {}).keys())
    vazadas = sorted(env_vars & set(VARIAVEIS_PROIBIDAS_WORKER))
    if vazadas:
        achados.append(AchadoWorker("WORKER_ENV_SENSIVEL", "critica",
                                    f"guri-worker recebeu variáveis proibidas: {', '.join(vazadas)}"))
    return achados


def criar_app_worker(max_upload_bytes: int = 10 * 1024 * 1024):
    """Aplicação ASGI mínima para implantação futura como Cloud Run `guri-worker` (zero KMS/Firestore)."""
    from starlette.applications import Starlette
    from starlette.concurrency import run_in_threadpool
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    from importadores.arquivos import ArquivoRecusado, ler_arquivo

    async def saude(_request: Request):
        return JSONResponse({"ok": True, "worker": True})

    async def ler(request: Request):
        declarado = request.headers.get("content-length")
        if declarado and declarado.isdigit() and int(declarado) > max_upload_bytes:
            return JSONResponse({"erro": "arquivo grande demais"}, status_code=413)
        partes, total = [], 0
        async for pedaco in request.stream():
            total += len(pedaco)
            if total > max_upload_bytes:
                return JSONResponse({"erro": "arquivo grande demais"}, status_code=413)
            partes.append(pedaco)
        try:
            tipo, dados = await run_in_threadpool(ler_arquivo, b"".join(partes), max_upload_bytes, True)
            return JSONResponse({"tipo": tipo, "dados": dados})
        except ArquivoRecusado as e:
            return JSONResponse({"erro": str(e)}, status_code=400)

    return Starlette(routes=[Route("/worker/saude", saude, methods=["GET"]),
                             Route("/worker/ler", ler, methods=["POST"])])


def _escrever_json(obj: dict) -> None:
    dados = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(dados)
    sys.stdout.buffer.flush()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--autoverificar"]:
        _escrever_json(executar_autoverificacao())
        return 0
    if len(args) != 1:
        _escrever_json({"status": "recusado", "valor": "uso inválido do worker"})
        return 2
    tipo = args[0]
    from importadores.arquivos import MEMORIA_MAX, TEMPO_MAX_S, _ler_sem_excecao

    ativar_isolamento_worker(TEMPO_MAX_S, MEMORIA_MAX)
    conteudo = sys.stdin.buffer.read()
    status, valor = _ler_sem_excecao(tipo, conteudo)
    _escrever_json({"status": status, "valor": valor})
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
