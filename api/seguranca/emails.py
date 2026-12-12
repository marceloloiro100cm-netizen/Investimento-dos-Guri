"""S30: e-mails guardados cifrados, com um índice secreto para achar o documento.

O banco não guarda mais o e-mail em claro: guarda o texto cifrado (para mostrar na tela) e um
HMAC do e-mail (para buscar, por exemplo, o acesso ou os convites de quem entra). A chave sai de
uma DEK do sistema protegida pelo KMS, criada na primeira vez e guardada em `sistema/emails`.

Dados de antes continuam valendo: `abrir` devolve o texto em claro como está, e os serviços
migram o documento antigo para o formato novo na primeira vez que o leem.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import threading

from cripto import ErroCripto

log = logging.getLogger("guri.emails")

ID_CHAVE = "sistema-emails"  # entra no AAD da DEK, como o id de uma carteira
PREFIXO = "c1:"
ILEGIVEL = "(e-mail ilegível)"


def normalizar(email: str) -> str:
    return (email or "").strip().lower()


class Emails:
    def __init__(self, cofre, repo):
        self.cofre, self.repo = cofre, repo
        self._dek: bytes | None = None
        self._chave_indice: bytes | None = None
        self._trava = threading.Lock()

    def _carregar(self) -> bytes:
        if self._dek is None:
            with self._trava:
                if self._dek is None:
                    cfg = self.repo.obter_sistema("emails")
                    if not cfg:
                        _, cifrada, kms_versao = self.cofre.nova_dek_com_versao(ID_CHAVE)
                        cfg = self.repo.criar_sistema_se_faltar(
                            "emails", {"dek_cifrada": cifrada, "kms_versao": kms_versao}
                        )
                        if cfg["dek_cifrada"] != cifrada:
                            # outra instância gravou a chave primeiro: a nossa, que ficou no cache, não vale
                            self.cofre.esquecer(ID_CHAVE)
                            log.warning("chave dos e-mails criada por outra instância; usando a gravada")
                    dek = self.cofre.abrir_dek(ID_CHAVE, cfg["dek_cifrada"])
                    self._chave_indice = hmac.new(dek, b"indice-de-email", hashlib.sha256).digest()
                    self._dek = dek
        return self._dek

    def reembrulhar_chave(self, forcar: bool = False) -> tuple[str, bool]:
        """V2-06: re-embrulha a DEK do sistema de e-mails para a versão primária atual do KMS."""
        cfg = self.repo.obter_sistema("emails")
        if not cfg or not cfg.get("dek_cifrada"):
            self._carregar()
            cfg = self.repo.obter_sistema("emails")
        nova_cifrada, versao, mudou = self.cofre.reembrulhar_dek(ID_CHAVE, cfg["dek_cifrada"], forcar=forcar)
        if mudou:
            if hasattr(self.repo, "atualizar_sistema"):
                self.repo.atualizar_sistema("emails", {"dek_cifrada": nova_cifrada, "kms_versao": versao})
            elif hasattr(self.repo, "sistema"):
                self.repo.sistema["emails"] = {**cfg, "dek_cifrada": nova_cifrada, "kms_versao": versao}
        return versao, mudou

    def indice(self, email: str) -> str:
        self._carregar()
        return "e" + hmac.new(self._chave_indice, normalizar(email).encode(), hashlib.sha256).hexdigest()[:40]

    def pseudonimo(self, email: str) -> str:
        """Para a auditoria: identifica a mesma pessoa entre eventos sem revelar o e-mail."""
        return "p" + self.indice(email)[1:17]

    # `onde` amarra o texto cifrado ao lugar em que ele fica (acesso:<índice>, membro:<carteira>,
    # convite:<carteira>, usuario:<uid>): um e-mail cifrado copiado para outro lugar não abre.
    def fechar(self, email: str | None, onde: str) -> str | None:
        if not email:
            return email
        return PREFIXO + self.cofre.cifrar(self._carregar(), f"guri:email:{onde}".encode(), {"e": email})

    def abrir(self, valor: str | None, onde: str) -> str:
        if not valor:
            return ""
        if not str(valor).startswith(PREFIXO):
            return str(valor)  # dado de antes da cifra
        try:
            return self.cofre.decifrar(self._carregar(), f"guri:email:{onde}".encode(), str(valor)[len(PREFIXO):])["e"]
        except ErroCripto:
            log.error("e-mail cifrado que não abre em %s", onde.split(":")[0])
            return ILEGIVEL

    @staticmethod
    def cifrado(valor) -> bool:
        return isinstance(valor, str) and valor.startswith(PREFIXO)
