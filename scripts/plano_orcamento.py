"""Gera na saída padrão uma proposta de orçamento mensal para um projeto."""
import argparse
import json
import re


def gerar(numero, moeda, valor):
    if not re.fullmatch(r"[1-9][0-9]{0,18}", numero):
        raise ValueError("Informe o número do projeto, sem o prefixo projects/.")
    if moeda not in {"BRL", "USD"}:
        raise ValueError("Escolha BRL ou USD, conforme a moeda da conta.")
    if not re.fullmatch(r"(0|[1-9][0-9]{0,17})(\.[0-9]{1,2})?", valor):
        raise ValueError("Use um valor positivo com até duas casas, por exemplo 50.25.")
    inteiro, _, centavos = valor.partition(".")
    nanos = int(centavos.ljust(2, "0")) * 10_000_000
    if int(inteiro) == 0 and nanos == 0:
        raise ValueError("O orçamento deve ser maior que zero.")
    return {
        "displayName": f"Infraestrutura mensal {numero}",
        "budgetFilter": {"projects": [f"projects/{numero}"], "calendarPeriod": "MONTH"},
        "amount": {"specifiedAmount": {"currencyCode": moeda, "units": inteiro, "nanos": nanos}},
        "thresholdRules": [{"thresholdPercent": faixa, "spendBasis": "CURRENT_SPEND"}
                           for faixa in (0.5, 0.8, 1.0)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--numero-projeto", required=True)
    parser.add_argument("--moeda", choices=["BRL", "USD"], required=True)
    parser.add_argument("--valor", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(gerar(args.numero_projeto, args.moeda, args.valor), indent=2))
    except ValueError as erro:
        parser.error(str(erro))
