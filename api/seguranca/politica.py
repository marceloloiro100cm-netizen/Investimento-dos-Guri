"""Quem pode o quê em cada carteira.

dono   : tudo, inclusive convidar, mudar papéis, remover pessoas, exportar e apagar a carteira
editor : importar, lançar, corrigir e apagar registros
leitor : só ver painel, registros e cálculos
"""
from __future__ import annotations

from .autenticacao import Proibido

PAPEIS = {"leitor": 1, "editor": 2, "dono": 3}
ACOES = {"ler": 1, "editar": 2, "gerenciar": 3}


def papel_de(carteira: dict, uid: str) -> str | None:
    return (carteira.get("papeis") or {}).get(uid)


def pode(papel: str | None, acao: str) -> bool:
    if papel not in PAPEIS or acao not in ACOES:
        return False
    return PAPEIS[papel] >= ACOES[acao]


def exigir(carteira: dict | None, uid: str, acao: str) -> str:
    """Devolve o papel ou levanta Proibido. Carteira inexistente e sem acesso dão a mesma resposta,
    para não revelar quais carteiras existem."""
    if not carteira:
        raise Proibido("carteira não encontrada")
    papel = papel_de(carteira, uid)
    if papel is None:
        raise Proibido("carteira não encontrada")
    if not pode(papel, acao):
        raise Proibido("seu papel nesta carteira não permite esta ação")
    return papel


def validar_mudanca_de_papel(carteira: dict, alvo_uid: str, novo_papel: str | None) -> None:
    """Impede a carteira de ficar sem dono (remoção ou rebaixamento do último dono)."""
    papeis = dict(carteira.get("papeis") or {})
    if novo_papel is not None and novo_papel not in PAPEIS:
        raise Proibido("papel inválido")
    if novo_papel is None:
        papeis.pop(alvo_uid, None)
    else:
        papeis[alvo_uid] = novo_papel
    if "dono" not in papeis.values():
        raise Proibido("a carteira precisa de pelo menos um dono")
