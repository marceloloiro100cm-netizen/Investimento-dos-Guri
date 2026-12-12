"""Cifragem de envelope.

Cada carteira tem uma chave de dados própria (DEK, AES-256). A DEK só é guardada
cifrada pela chave mestra do Cloud KMS, que nunca sai do KMS. Os registros
sensíveis (movimentações, proventos, aplicações, metadados de importação) são
cifrados com AES-256-GCM e um "dado associado" (AAD) que amarra o texto cifrado
ao caminho do documento: copiar um registro para outra carteira ou coleção faz a
decifragem falhar.

Apagar a carteira apaga a DEK cifrada: os dados restantes viram lixo ilegível
(crypto-shredding).
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSAO = "v1"
TTL_DEK_S = 300
MAX_CACHE = 64


class ErroCripto(Exception):
    pass


class Kms(Protocol):
    def cifrar(self, dados: bytes, aad: bytes) -> bytes: ...
    def decifrar(self, cifrado: bytes, aad: bytes) -> bytes: ...


class KmsGoogle:
    """Cloud KMS de verdade. A conta de serviço da API só tem encrypt/decrypt nesta chave."""

    def __init__(self, nome_chave: str):
        from google.cloud import kms  # importado só em produção

        self._cliente = kms.KeyManagementServiceClient()
        self._nome = nome_chave

    def cifrar(self, dados: bytes, aad: bytes) -> bytes:
        r = self._cliente.encrypt(request={"name": self._nome, "plaintext": dados,
                                           "additional_authenticated_data": aad})
        return r.ciphertext

    def decifrar(self, cifrado: bytes, aad: bytes) -> bytes:
        r = self._cliente.decrypt(request={"name": self._nome, "ciphertext": cifrado,
                                           "additional_authenticated_data": aad})
        return r.plaintext


class KmsLocal:
    """Só para testes: chave aleatória em memória. config.py impede o modo de teste no Cloud Run."""

    def __init__(self):
        self._aes = AESGCM(AESGCM.generate_key(bit_length=256))

    def cifrar(self, dados: bytes, aad: bytes) -> bytes:
        n = os.urandom(12)
        return n + self._aes.encrypt(n, dados, aad)

    def decifrar(self, cifrado: bytes, aad: bytes) -> bytes:
        try:
            return self._aes.decrypt(cifrado[:12], cifrado[12:], aad)
        except InvalidTag as e:
            raise ErroCripto("chave de dados inválida") from e


def _aad_carteira(carteira_id: str) -> bytes:
    return f"guri/carteira/{carteira_id}".encode()


def aad_registro(carteira_id: str, colecao: str, doc_id: str) -> bytes:
    return f"guri/{carteira_id}/{colecao}/{doc_id}".encode()


class Cofre:
    def __init__(self, kms: Kms):
        self._kms = kms
        self._cache: dict[str, tuple[float, bytes]] = {}
        self._trava = threading.Lock()

    # chaves de dados -----------------------------------------------------
    def nova_dek(self, carteira_id: str) -> tuple[bytes, str]:
        dek = AESGCM.generate_key(bit_length=256)
        embrulhada = self._kms.cifrar(dek, _aad_carteira(carteira_id))
        self._guardar(carteira_id, dek)
        return dek, base64.b64encode(embrulhada).decode()

    def abrir_dek(self, carteira_id: str, dek_cifrada: str) -> bytes:
        agora = time.monotonic()
        with self._trava:
            item = self._cache.get(carteira_id)
            if item and agora - item[0] < TTL_DEK_S:
                return item[1]
        try:
            dek = self._kms.decifrar(base64.b64decode(dek_cifrada), _aad_carteira(carteira_id))
        except ErroCripto:
            raise
        except Exception as e:  # erro do KMS: não vaza detalhes
            raise ErroCripto("não foi possível abrir a chave da carteira") from e
        if len(dek) != 32:
            raise ErroCripto("chave de dados com tamanho inesperado")
        self._guardar(carteira_id, dek)
        return dek

    def esquecer(self, carteira_id: str) -> None:
        with self._trava:
            self._cache.pop(carteira_id, None)

    def verificar_saude(self) -> bool:
        """Sonda leve de prontidão do KMS: cifra e decifra um texto fixo sintético (não toca DEKs de carteiras)."""
        aad = b"guri/sistema/pronto"
        amostra = b"guri-pronto"
        cifrado = self._kms.cifrar(amostra, aad)
        return self._kms.decifrar(cifrado, aad) == amostra

    def _guardar(self, carteira_id: str, dek: bytes) -> None:
        with self._trava:
            if len(self._cache) >= MAX_CACHE:
                self._cache.pop(min(self._cache, key=lambda k: self._cache[k][0]))
            self._cache[carteira_id] = (time.monotonic(), dek)

    # registros -----------------------------------------------------------
    @staticmethod
    def cifrar(dek: bytes, aad: bytes, obj: dict) -> str:
        n = os.urandom(12)
        ct = AESGCM(dek).encrypt(n, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), aad)
        return f"{VERSAO}.{base64.urlsafe_b64encode(n).decode()}.{base64.urlsafe_b64encode(ct).decode()}"

    @staticmethod
    def decifrar(dek: bytes, aad: bytes, texto: str) -> dict:
        try:
            versao, n, ct = texto.split(".")
            if versao != VERSAO:
                raise ErroCripto("versão de cifra desconhecida")
            dados = AESGCM(dek).decrypt(base64.urlsafe_b64decode(n), base64.urlsafe_b64decode(ct), aad)
            return json.loads(dados)
        except (ValueError, InvalidTag) as e:
            raise ErroCripto("registro corrompido ou fora do lugar") from e
