"""V2-06: exclusão durável anti-ressurreição (lápides / tombstones e reconciliação pós-restore).

Como os backups semanais do Firestore ficam retidos por 14 semanas (e o PITR por 7 dias),
restaurar um estado passado traria de volta carteiras já apagadas. Para impedir a
ressurreição:
1. Toda exclusão de carteira grava uma lápide sem dados pessoais nem financeiros em
   `exclusoes/{cid}` (retenção de 15 semanas, maior que a janela de backup) e espelha
   a lápide no log de auditoria JSON (bucket externo imutável de 400 dias).
2. A API recusa acesso a qualquer carteira presente em `exclusoes` (falha fechada).
3. Após uma restauração, `reaplicar_exclusoes()` combina as lápides do banco e dos logs
   externos e expurga qualquer carteira ou subcoleção que tenha reaparecido no backup.
"""
from __future__ import annotations

import json
import re
import time
from typing import Iterable

from repositorio import COLECOES

# 15 semanas (105 dias): sempre maior que a janela de backup semanal (14 semanas) + PITR (7 dias)
RETENCAO_LAPIDE_S = 105 * 86_400
_ID_RE = re.compile(r"^[0-9a-f]{24}$")


def _id_valido(cid: str | None) -> bool:
    return isinstance(cid, str) and _ID_RE.fullmatch(cid) is not None


def montar_lapide(cid: str, por_marca: str | None = None, apagada_em: float | None = None) -> dict:
    agora = float(apagada_em if apagada_em is not None else time.time())
    return {
        "id": cid,
        "tipo": "carteira",
        "apagada_em": agora,
        "por_marca": por_marca or "",
        "retencao_ate": agora + RETENCAO_LAPIDE_S,
    }


def extrair_lapides_auditoria(linhas: Iterable[str]) -> list[dict]:
    """Extrai lápides de exclusão a partir de linhas JSON do espelho `guri_auditoria`.

    Aceita tanto linhas brutas de stdout quanto envelopes do Cloud Logging (`jsonPayload`).
    Ignora linhas inválidas ou eventos que não sejam exclusão de carteira.
    """
    por_id: dict[str, dict] = {}
    for linha in linhas:
        texto = (linha or "").strip()
        if not texto or not texto.startswith("{"):
            continue
        try:
            obj = json.loads(texto)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        payload = obj.get("jsonPayload") if isinstance(obj.get("jsonPayload"), dict) else obj
        evento = payload.get("guri_auditoria") if isinstance(payload.get("guri_auditoria"), dict) else None
        if not evento:
            continue
        detalhe = evento.get("detalhe") if isinstance(evento.get("detalhe"), dict) else {}
        lap = detalhe.get("lapide") if isinstance(detalhe.get("lapide"), dict) else None
        if lap and _id_valido(lap.get("id")):
            cid = lap["id"]
            apagada_em = float(lap.get("apagada_em") or evento.get("em") or time.time())
            candidata = montar_lapide(cid, por_marca=str(lap.get("por_marca") or ""), apagada_em=apagada_em)
        elif evento.get("acao") == "carteira_apagada" and _id_valido(evento.get("carteira")):
            cid = evento["carteira"]
            apagada_em = float(evento.get("em") or time.time())
            candidata = montar_lapide(cid, apagada_em=apagada_em)
        else:
            continue
        anterior = por_id.get(cid)
        if anterior is None or candidata["apagada_em"] >= anterior["apagada_em"]:
            por_id[cid] = candidata
    return [por_id[k] for k in sorted(por_id)]


def _tem_dados_ressuscitados(repo, cid: str) -> bool:
    if repo.obter_carteira(cid) is not None:
        return True
    for col in COLECOES:
        if repo.listar_registros(cid, col):
            return True
    return False


def reaplicar_exclusoes(repo, cofre, lapides: Iterable[dict]) -> dict:
    """Reaplica lápides sobre um repositório (idempotente), expurgando dados ressuscitados."""
    consolidadas: dict[str, dict] = {}
    for existente in repo.listar_exclusoes():
        cid = existente.get("id")
        if _id_valido(cid):
            consolidadas[cid] = existente
    for lap in lapides:
        if not isinstance(lap, dict):
            continue
        cid = lap.get("id")
        if not _id_valido(cid):
            continue
        normalizada = montar_lapide(
            cid,
            por_marca=str(lap.get("por_marca") or ""),
            apagada_em=float(lap.get("apagada_em") or time.time()),
        )
        ant = consolidadas.get(cid)
        if ant is None or normalizada["apagada_em"] >= float(ant.get("apagada_em") or 0):
            consolidadas[cid] = normalizada

    purgadas: list[str] = []
    ja_ausentes: list[str] = []
    for cid in sorted(consolidadas):
        lap = consolidadas[cid]
        repo.registrar_exclusao(cid, lap)
        if cofre is not None:
            cofre.esquecer(cid)
        if _tem_dados_ressuscitados(repo, cid):
            repo.apagar_carteira(cid)
            purgadas.append(cid)
        else:
            ja_ausentes.append(cid)

    return {
        "verificadas": len(consolidadas),
        "purgadas": purgadas,
        "ja_ausentes": ja_ausentes,
        "lapides_gravadas": len(consolidadas),
    }
