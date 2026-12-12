"""Renderiza a configuração do Hosting no stdout a partir do modelo versionado."""
import argparse
import json
from pathlib import Path
import re

RAIZ = Path(__file__).resolve().parents[1]


def configurar(projeto, regiao, site=None):
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", projeto):
        raise ValueError("ID de projeto inválido.")
    if not re.fullmatch(r"[a-z]+-[a-z]+[1-9][0-9]*", regiao):
        raise ValueError("Região inválida.")
    modelo = json.loads((RAIZ / "firebase.json").read_text(encoding="utf-8"))
    principal, alias = modelo["hosting"]
    site = site or (principal["site"] if projeto == alias["site"] else projeto)
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,28}[a-z0-9])?", site):
        raise ValueError("ID de site inválido.")
    principal["site"] = site
    for regra in principal["rewrites"]:
        if "run" in regra:
            regra["run"]["region"] = regiao
    if site == projeto:
        modelo["hosting"] = [principal]
    else:
        alias["site"] = projeto
        for regra in alias["redirects"]:
            caminho = regra["destination"].split("/", 3)[3]
            regra["destination"] = f"https://{site}.web.app/{caminho}"
    return modelo


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projeto", required=True)
    parser.add_argument("--regiao", default="southamerica-east1")
    parser.add_argument("--site")
    parser.add_argument("--somente-site", action="store_true")
    args = parser.parse_args()
    try:
        cfg = configurar(args.projeto, args.regiao, args.site)
    except ValueError as erro:
        parser.error(str(erro))
    print(cfg["hosting"][0]["site"] if args.somente_site else json.dumps(cfg, indent=2))
