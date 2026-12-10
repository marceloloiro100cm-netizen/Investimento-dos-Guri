#!/usr/bin/env python3
"""Ensaio de restauração: clona o Firestore de produção num ponto do passado (PITR) para um banco separado,
compara a quantidade de documentos por coleção (sem ler conteúdo) e apaga o clone. Não escreve na produção.

Rode no Cloud Shell, logado como dono do projeto (passo a passo em docs/RESTAURACAO.md):
    TOKEN=$(gcloud auth print-access-token) python3 scripts/ensaio_restauracao.py ID-DO-PROJETO
"""
import json, os, sys, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone

P, TOKEN = sys.argv[1], os.environ["TOKEN"]
BASE = f"https://firestore.googleapis.com/v1/projects/{P}"
CLONE = "ensaio-restauracao"
COLECOES = ("acessos", "usuarios", "carteiras", "auditoria",
            "movimentacoes", "proventos", "aplicacoes", "importacoes", "ativos", "planos")


def chamar(metodo, url, corpo=None):
    req = urllib.request.Request(url, method=metodo, data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
                                          "x-goog-user-project": P})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{metodo} {url.split('/v1/')[1][:80]} -> {e.code}: {e.read()[:300]!r}")


def contar(banco, col, read_time=None):
    corpo = {"structuredAggregationQuery": {
        "structuredQuery": {"from": [{"collectionId": col, "allDescendants": True}]},
        "aggregations": [{"alias": "n", "count": {}}]}}
    if read_time:
        corpo["readTime"] = read_time
    r = chamar("POST", f"{BASE}/databases/{banco}/documents:runAggregationQuery", corpo)
    return int(r[0]["result"]["aggregateFields"]["n"]["integerValue"])


momento = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(second=0, microsecond=0)
t = momento.strftime("%Y-%m-%dT%H:%M:%SZ")
inicio = time.time()
op = chamar("POST", f"{BASE}/databases:clone", {"databaseId": CLONE, "pitrSnapshot": {
    "database": f"projects/{P}/databases/(default)", "snapshotTime": t}})
print("clone pedido para o estado de", t)
while not op.get("done"):
    time.sleep(15)
    op = chamar("GET", f"https://firestore.googleapis.com/v1/{op['name']}")
if "error" in op:
    raise SystemExit(f"clone falhou: {op['error']}")
print(f"clone pronto em {time.time() - inicio:.0f} s")
try:
    iguais = True
    for col in COLECOES:
        prod, clone = contar("(default)", col, t), contar(CLONE, col)
        iguais &= prod == clone
        print(f"  {col:<14} produção {prod:>6}   clone {clone:>6}   {'ok' if prod == clone else 'DIFERENTE'}")
    print("RESULTADO:", "restauração conferida" if iguais else "contagens diferentes")
finally:
    # o clone herda a proteção contra exclusão da produção: desliga só nele, depois apaga
    nome = f"projects/{P}/databases/{CLONE}"
    assert nome.endswith("/" + CLONE) and CLONE != "(default)"
    for metodo, url, corpo in (
            ("PATCH", f"https://firestore.googleapis.com/v1/{nome}?updateMask=deleteProtectionState",
             {"deleteProtectionState": "DELETE_PROTECTION_DISABLED"}),
            ("DELETE", f"https://firestore.googleapis.com/v1/{nome}", None)):
        op = chamar(metodo, url, corpo)
        while op.get("name", "").count("/operations/") and not op.get("done"):
            time.sleep(5)
            op = chamar("GET", f"https://firestore.googleapis.com/v1/{op['name']}")
    print("banco de ensaio apagado")
