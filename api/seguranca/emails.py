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
import threading

ID_CHAVE = "sistema-emails"  # entra no AAD da DEK, como o id de uma carteira
PREFIXO = "c1:"
AAD = b"guri:email"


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
                        _, cifrada = self.cofre.nova_dek(ID_CHAVE)
                        cfg = self.repo.criar_sistema_se_faltar("emails", {"dek_cifrada": cifrada})
                    dek = self.cofre.abrir_dek(ID_CHAVE, cfg["dek_cifrada"])
                    self._chave_indice = hmac.new(dek, b"indice-de-email", hashlib.sha256).digest()
                    self._dek = dek
        return self._dek

    def indice(self, email: str) -> str:
        self._carregar()
        return "e" + hmac.new(self._chave_indice, normalizar(email).encode(), hashlib.sha256).hexdigest()[:40]

    def fechar(self, email: str | None) -> str | None:
        if not email:
            return email
        return PREFIXO + self.cofre.cifrar(self._carregar(), AAD, {"e": email})

    def abrir(self, valor: str | None) -> str:
        if not valor:
            return ""
        if not str(valor).startswith(PREFIXO):
            return str(valor)  # dado de antes da cifra
        return self.cofre.decifrar(self._carregar(), AAD, str(valor)[len(PREFIXO):])["e"]

    @staticmethod
    def cifrado(valor) -> bool:
        return isinstance(valor, str) and valor.startswith(PREFIXO)
