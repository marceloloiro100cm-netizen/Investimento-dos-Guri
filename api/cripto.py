"""Cifragem de envelope com rastreamento de versão KMS e cache de DEK endurecido (V2-06).

Cada carteira tem uma chave de dados própria (DEK, AES-256). A DEK só é guardada
cifrada pela chave mestra do Cloud KMS, que nunca sai do KMS. Os registros
sensíveis (movimentações, proventos, aplicações, metadados de importação) são
cifrados com AES-256-GCM e um "dado associado" (AAD) que amarra o texto cifrado
ao caminho do documento: copiar um registro para outra carteira ou coleção faz a
decifragem falhar.

V2-06:
- Rastreia a versão da chave KMS (`kms_versao`) que embrulhou cada DEK e permite
  re-embrulhar (re-wrap) para a versão primária após rotação automática do KMS.
- O cache em memória da DEK usa chave `(carteira_id, digest_da_dek_cifrada)` com
  TTL e LRU: qualquer troca ou adulteração da DEK cifrada no banco invalida o
  acerto de cache imediatamente.

Apagar a carteira grava uma lápide anti-ressurreição e apaga a DEK cifrada: os
dados restantes viram lixo ilegível (crypto-shredding).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import threading
import time
from collections import OrderedDict
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSAO = "v1"
TTL_DEK_S = 300
MAX_CACHE = 64
_CABECALHO_KMS_LOCAL = b"KMV1"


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

    def cifrar_com_versao(self, dados: bytes, aad: bytes) -> tuple[bytes, str]:
        r = self._cliente.encrypt(request={"name": self._nome, "plaintext": dados,
                                           "additional_authenticated_data": aad})
        return r.ciphertext, str(getattr(r, "name", "") or "")

    def cifrar(self, dados: bytes, aad: bytes) -> bytes:
        return self.cifrar_com_versao(dados, aad)[0]

    def decifrar_com_info(self, cifrado: bytes, aad: bytes) -> tuple[bytes, bool]:
        r = self._cliente.decrypt(request={"name": self._nome, "ciphertext": cifrado,
                                           "additional_authenticated_data": aad})
        usou_primaria = bool(getattr(r, "used_primary", True))
        return r.plaintext, usou_primaria

    def decifrar(self, cifrado: bytes, aad: bytes) -> bytes:
        return self.decifrar_com_info(cifrado, aad)[0]


class KmsLocal:
    """Só para testes: chave aleatória em memória com suporte a versões e rotação (V2-06).

    config.py impede o modo de teste no Cloud Run.
    """

    def __init__(self):
        self._chaves: dict[int, AESGCM] = {1: AESGCM(AESGCM.generate_key(bit_length=256))}
        self._atual = 1
        self._desativadas: set[int] = set()
        self._trava = threading.Lock()

    @property
    def versao_primaria(self) -> str:
        with self._trava:
            return f"local/cryptoKeyVersions/{self._atual}"

    def rotacionar(self) -> str:
        """Cria uma nova versão primária mantendo as anteriores ativas para decifragem."""
        with self._trava:
            self._atual += 1
            self._chaves[self._atual] = AESGCM(AESGCM.generate_key(bit_length=256))
            return f"local/cryptoKeyVersions/{self._atual}"

    def desativar_versao(self, versao: int | str) -> None:
        """Desativa uma versão antiga para testar rotação/re-wrap."""
        num = int(str(versao).rsplit("/", 1)[-1])
        with self._trava:
            if num == self._atual:
                raise ValueError("não desative a versão primária atual")
            self._desativadas.add(num)

    def cifrar_com_versao(self, dados: bytes, aad: bytes) -> tuple[bytes, str]:
        with self._trava:
            ver = self._atual
            aes = self._chaves[ver]
        n = os.urandom(12)
        blob = _CABECALHO_KMS_LOCAL + struct.pack(">I", ver) + n + aes.encrypt(n, dados, aad)
        return blob, f"local/cryptoKeyVersions/{ver}"

    def cifrar(self, dados: bytes, aad: bytes) -> bytes:
        return self.cifrar_com_versao(dados, aad)[0]

    def decifrar_com_info(self, cifrado: bytes, aad: bytes) -> tuple[bytes, bool]:
        if cifrado.startswith(_CABECALHO_KMS_LOCAL) and len(cifrado) >= 20:
            ver = struct.unpack(">I", cifrado[4:8])[0]
            corpo = cifrado[8:]
        else:
            ver = 1
            corpo = cifrado
        with self._trava:
            if ver in self._desativadas:
                raise ErroCripto("versão da chave KMS desativada")
            aes = self._chaves.get(ver)
            usou_primaria = ver == self._atual
        if aes is None or len(corpo) <= 12:
            raise ErroCripto("chave de dados inválida")
        try:
            return aes.decrypt(corpo[:12], corpo[12:], aad), usou_primaria
        except InvalidTag as e:
            raise ErroCripto("chave de dados inválida") from e

    def decifrar(self, cifrado: bytes, aad: bytes) -> bytes:
        return self.decifrar_com_info(cifrado, aad)[0]


def _aad_carteira(carteira_id: str) -> bytes:
    return f"guri/carteira/{carteira_id}".encode()


def aad_registro(carteira_id: str, colecao: str, doc_id: str) -> bytes:
    return f"guri/{carteira_id}/{colecao}/{doc_id}".encode()


def _resumo_dek(dek_cifrada: str) -> str:
    return hashlib.sha256(dek_cifrada.encode()).hexdigest()[:32]


class Cofre:
    def __init__(self, kms: Kms, ttl_s: float = TTL_DEK_S, max_cache: int = MAX_CACHE):
        if ttl_s <= 0:
            raise ValueError("ttl_s deve ser positivo")
        if max_cache < 0:
            raise ValueError("max_cache não pode ser negativo")
        self._kms = kms
        self._ttl_s = float(ttl_s)
        self._max_cache = int(max_cache)
        # Chave (carteira_id, digest da dek_cifrada): troca ou adulteração da DEK nunca bate no cache
        self._cache: OrderedDict[tuple[str, str], tuple[float, bytes]] = OrderedDict()
        self._trava = threading.Lock()
        self._acertos = 0
        self._faltas = 0
        self._expiracoes = 0
        self._remocoes = 0

    def _cifrar_kms(self, dados: bytes, aad: bytes) -> tuple[bytes, str]:
        if hasattr(self._kms, "cifrar_com_versao"):
            return self._kms.cifrar_com_versao(dados, aad)
        return self._kms.cifrar(dados, aad), ""

    def _decifrar_kms(self, cifrado: bytes, aad: bytes) -> tuple[bytes, bool]:
        if hasattr(self._kms, "decifrar_com_info"):
            return self._kms.decifrar_com_info(cifrado, aad)
        return self._kms.decifrar(cifrado, aad), True

    # chaves de dados -----------------------------------------------------
    def nova_dek_com_versao(self, carteira_id: str) -> tuple[bytes, str, str]:
        dek = AESGCM.generate_key(bit_length=256)
        embrulhada, versao = self._cifrar_kms(dek, _aad_carteira(carteira_id))
        dek_b64 = base64.b64encode(embrulhada).decode()
        self._guardar(carteira_id, dek_b64, dek)
        return dek, dek_b64, versao

    def nova_dek(self, carteira_id: str) -> tuple[bytes, str]:
        dek, dek_b64, _ = self.nova_dek_com_versao(carteira_id)
        return dek, dek_b64

    def abrir_dek(self, carteira_id: str, dek_cifrada: str) -> bytes:
        chave_cache = (carteira_id, _resumo_dek(dek_cifrada))
        agora = time.monotonic()
        with self._trava:
            item = self._cache.get(chave_cache)
            if item is not None:
                if agora - item[0] < self._ttl_s:
                    self._cache.move_to_end(chave_cache)
                    self._acertos += 1
                    return item[1]
                del self._cache[chave_cache]
                self._expiracoes += 1
            self._faltas += 1
        dek, _ = self.abrir_dek_com_status(carteira_id, dek_cifrada)
        self._guardar(carteira_id, dek_cifrada, dek)
        return dek

    def abrir_dek_com_status(self, carteira_id: str, dek_cifrada: str) -> tuple[bytes, bool]:
        """Abre a DEK direto no KMS (sem cache) e informa se a versão usada ainda é a primária."""
        try:
            dek, usou_primaria = self._decifrar_kms(base64.b64decode(dek_cifrada), _aad_carteira(carteira_id))
        except ErroCripto:
            raise
        except Exception as e:  # erro do KMS: não vaza detalhes
            raise ErroCripto("não foi possível abrir a chave da carteira") from e
        if len(dek) != 32:
            raise ErroCripto("chave de dados com tamanho inesperado")
        return dek, usou_primaria

    def reembrulhar_dek(self, carteira_id: str, dek_cifrada: str, forcar: bool = False) -> tuple[str, str, bool]:
        """Re-embrulha a mesma DEK com a versão primária atual do KMS (rotação sem recifrar registros)."""
        dek, usou_primaria = self.abrir_dek_com_status(carteira_id, dek_cifrada)
        if usou_primaria and not forcar:
            return dek_cifrada, str(getattr(self._kms, "versao_primaria", "") or ""), False
        embrulhada, versao = self._cifrar_kms(dek, _aad_carteira(carteira_id))
        nova_b64 = base64.b64encode(embrulhada).decode()
        self.esquecer(carteira_id)
        self._guardar(carteira_id, nova_b64, dek)
        return nova_b64, versao, True

    def esquecer(self, carteira_id: str) -> None:
        with self._trava:
            chaves = [k for k in self._cache if k[0] == carteira_id]
            for k in chaves:
                del self._cache[k]
                self._remocoes += 1

    def verificar_saude(self) -> bool:
        """Sonda leve de prontidão do KMS: cifra e decifra um texto fixo sintético (não toca DEKs de carteiras)."""
        aad = b"guri/sistema/pronto"
        amostra = b"guri-pronto"
        cifrado = self._kms.cifrar(amostra, aad)
        return self._kms.decifrar(cifrado, aad) == amostra

    def limpar_cache(self) -> int:
        with self._trava:
            n = len(self._cache)
            self._cache.clear()
            self._remocoes += n
            return n

    def cache_info(self) -> dict:
        with self._trava:
            return {
                "tamanho": len(self._cache),
                "max_cache": self._max_cache,
                "ttl_s": self._ttl_s,
                "acertos": self._acertos,
                "faltas": self._faltas,
                "expiracoes": self._expiracoes,
                "remocoes": self._remocoes,
            }

    def _guardar(self, carteira_id: str, dek_cifrada: str, dek: bytes) -> None:
        if self._max_cache == 0:
            return
        chave_cache = (carteira_id, _resumo_dek(dek_cifrada))
        agora = time.monotonic()
        with self._trava:
            if chave_cache in self._cache:
                self._cache.move_to_end(chave_cache)
                self._cache[chave_cache] = (agora, dek)
                return
            if len(self._cache) >= self._max_cache:
                expiradas = [k for k, (ts, _) in self._cache.items() if agora - ts >= self._ttl_s]
                for k in expiradas:
                    del self._cache[k]
                    self._expiracoes += 1
            while len(self._cache) >= self._max_cache:
                self._cache.popitem(last=False)
                self._remocoes += 1
            self._cache[chave_cache] = (agora, dek)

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
