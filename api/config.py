"""Configuração da API lida do ambiente (Cloud Run). Nada secreto fica no repositório.

Em produção a API se recusa a subir se faltar algo essencial (falha fechada).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


class ConfiguracaoInvalida(RuntimeError):
    pass


FATORES_MFA_VALIDOS = frozenset({"totp", "phone"})
IA_PROVEDORES_VALIDOS = frozenset({"local", "desativado"})


def _lista(valor: str | None) -> frozenset[str]:
    return frozenset(e.strip().lower() for e in (valor or "").split(",") if e.strip())


def _booleano(valor: str | None, padrao: bool, nome: str) -> bool:
    if valor is None or valor.strip() == "":
        return padrao
    v = valor.strip()
    if v == "1":
        return True
    if v == "0":
        return False
    raise ConfiguracaoInvalida(f"{nome} deve ser 0 ou 1")


def _positivo(valor: str | None, padrao: int, nome: str) -> int:
    try:
        n = int(padrao if valor is None or valor.strip() == "" else valor)
    except ValueError as e:
        raise ConfiguracaoInvalida(f"{nome} deve ser inteiro positivo") from e
    if n < 1:
        raise ConfiguracaoInvalida(f"{nome} deve ser maior ou igual a 1")
    return n


@dataclass(frozen=True)
class Config:
    modo: str                      # "producao" ou "teste"
    projeto: str                   # id do projeto Google Cloud / Firebase
    chave_kms: str                 # projects/<p>/locations/<r>/keyRings/<k>/cryptoKeys/<c>
    admins: frozenset[str]         # e-mails com acesso de administrador (liberam convites gerais)
    origens: frozenset[str]        # origens aceitas no cabeçalho Origin (ex.: https://guri.web.app)
    app_check_obrigatorio: bool = True
    app_id: str = ""               # id do app web no Firebase: o App Check de outro app é recusado
    brapi_token: str = field(default="", repr=False)  # cotações (opcional); vem do Secret Manager
    reautenticacao_s: int = 600    # ações sensíveis exigem login feito há até 10 minutos
    sessao_max_s: int = 12 * 3600  # S20: login mais velho que isso é recusado no servidor, mesmo com token renovado
    mfa_admin_obrigatorio: bool = False  # V2-05: exige segundo fator (Identity Platform) em rotas admin=True
    fatores_mfa_admin: frozenset[str] = frozenset({"totp"})  # V2-05: fatores aceitos para MFA administrativo
    max_upload_bytes: int = 10 * 1024 * 1024
    limite_req_min: int = 120      # requisições por minuto por usuário
    cota_diaria: int = 2000        # S17: pontos por dia por pessoa nas rotas caras (importar custa 5)
    rate_limit_distribuido: bool = True   # V2-07: compartilha janela de taxa entre instâncias no repositório
    max_em_voo: int = 20                  # V2-07: backpressure global por instância (alinhado ao concurrency=20)
    max_pesadas_em_voo: int = 4           # V2-07: backpressure de rotas pesadas (custo > 1) por instância
    teto_custo_diario: int = 20_000       # V2-07: teto global diário de pontos de custo (todas as pessoas)
    teto_cotacoes_diario: int = 500       # V2-07: teto global diário de chamadas à API externa de cotações
    manutencao: bool = False       # V2-09: bloqueia gravações/rotas com 503 sem apagar dados
    manutencao_mensagem: str = "Sistema em manutenção programada. Seus dados estão seguros; tente de novo em alguns minutos."
    manutencao_ate: str = ""       # previsão opcional de retorno (texto curto)
    ia_provedor: str = "local"     # V2-35: apenas "local" ou "desativado" (fail-closed)
    extras: dict = field(default_factory=dict)

    @property
    def producao(self) -> bool:
        return self.modo == "producao"


def carregar(env: dict | None = None) -> Config:
    env = dict(os.environ if env is None else env)
    modo = env.get("GURI_MODO", "producao")
    max_em_voo = _positivo(env.get("GURI_MAX_EM_VOO"), 20, "GURI_MAX_EM_VOO")
    max_pesadas = _positivo(env.get("GURI_MAX_PESADAS_EM_VOO"), min(4, max_em_voo), "GURI_MAX_PESADAS_EM_VOO")
    if max_pesadas > max_em_voo:
        raise ConfiguracaoInvalida("GURI_MAX_PESADAS_EM_VOO não pode ser maior que GURI_MAX_EM_VOO")
    fatores_bruto = env.get("GURI_MFA_ADMIN_FATORES")
    fatores_mfa = frozenset({"totp"}) if fatores_bruto is None else _lista(fatores_bruto)
    if not fatores_mfa or not fatores_mfa.issubset(FATORES_MFA_VALIDOS):
        raise ConfiguracaoInvalida("GURI_MFA_ADMIN_FATORES só aceita totp e/ou phone")
    ia_provedor = (env.get("GURI_IA_PROVEDOR") or "local").strip().lower() or "local"
    if ia_provedor not in IA_PROVEDORES_VALIDOS:
        raise ConfiguracaoInvalida("GURI_IA_PROVEDOR só aceita 'local' ou 'desativado' nesta versão")
    cfg = Config(
        modo=modo,
        projeto=env.get("GOOGLE_CLOUD_PROJECT", env.get("GURI_PROJETO", "")),
        chave_kms=env.get("GURI_CHAVE_KMS", ""),
        admins=_lista(env.get("GURI_ADMINS")),
        origens=_lista(env.get("GURI_ORIGENS")),
        app_check_obrigatorio=env.get("GURI_APP_CHECK", "1") != "0",
        app_id=env.get("GURI_APP_ID", "").strip(),
        brapi_token=env.get("GURI_BRAPI_TOKEN", "").strip(),
        reautenticacao_s=int(env.get("GURI_REAUTENTICACAO_S", "600")),
        sessao_max_s=int(env.get("GURI_SESSAO_MAX_S", str(12 * 3600))),
        mfa_admin_obrigatorio=_booleano(env.get("GURI_MFA_ADMIN"), False, "GURI_MFA_ADMIN"),
        fatores_mfa_admin=fatores_mfa,
        max_upload_bytes=int(env.get("GURI_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024))),
        limite_req_min=_positivo(env.get("GURI_LIMITE_REQ_MIN"), 120, "GURI_LIMITE_REQ_MIN"),
        cota_diaria=_positivo(env.get("GURI_COTA_DIARIA"), 2000, "GURI_COTA_DIARIA"),
        rate_limit_distribuido=_booleano(env.get("GURI_RATE_LIMIT_DISTRIBUIDO"), True, "GURI_RATE_LIMIT_DISTRIBUIDO"),
        max_em_voo=max_em_voo,
        max_pesadas_em_voo=max_pesadas,
        teto_custo_diario=_positivo(env.get("GURI_TETO_CUSTO_DIARIO"), 20_000, "GURI_TETO_CUSTO_DIARIO"),
        teto_cotacoes_diario=_positivo(env.get("GURI_TETO_COTACOES_DIARIO"), 500, "GURI_TETO_COTACOES_DIARIO"),
        manutencao=env.get("GURI_MANUTENCAO", "0").strip().lower() in ("1", "true", "sim", "yes"),
        manutencao_mensagem=(env.get("GURI_MANUTENCAO_MSG", "").strip()[:240]
                             or "Sistema em manutenção programada. Seus dados estão seguros; tente de novo em alguns minutos."),
        manutencao_ate=env.get("GURI_MANUTENCAO_ATE", "").strip()[:60],
        ia_provedor=ia_provedor,
    )
    if modo not in ("producao", "teste"):
        raise ConfiguracaoInvalida("GURI_MODO deve ser producao ou teste")
    if modo == "teste" and env.get("K_SERVICE"):
        # K_SERVICE só existe dentro do Cloud Run: o modo de teste usa chave local e nunca sobe lá.
        raise ConfiguracaoInvalida("Modo de teste não pode rodar no Cloud Run")
    if cfg.producao:
        faltando = [n for n, v in (("GOOGLE_CLOUD_PROJECT", cfg.projeto), ("GURI_CHAVE_KMS", cfg.chave_kms),
                                   ("GURI_ADMINS", cfg.admins), ("GURI_ORIGENS", cfg.origens),
                                   ("GURI_APP_ID", cfg.app_id)) if not v]
        if faltando:
            raise ConfiguracaoInvalida("Faltam variáveis de ambiente: " + ", ".join(faltando))
        if not cfg.chave_kms.startswith("projects/"):
            raise ConfiguracaoInvalida("GURI_CHAVE_KMS deve ser o nome completo da chave no Cloud KMS")
        if any(not o.startswith("https://") for o in cfg.origens):
            raise ConfiguracaoInvalida("GURI_ORIGENS só aceita endereços https://")
        if not cfg.app_check_obrigatorio:
            raise ConfiguracaoInvalida("App Check não pode ser desligado em produção")
    return cfg
