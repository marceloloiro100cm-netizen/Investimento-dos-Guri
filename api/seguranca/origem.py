"""IP de quem acessa, para o limite de requisições (S16).

O Cloud Run acrescenta ao fim do X-Forwarded-For o endereço de quem falou com ele. Pelo
site, quem fala com ele é um proxy do Firebase Hosting (endereços do próprio Google), que
antes acrescentou o IP real. O começo do cabeçalho vem de quem acessa e pode ser inventado.
Por isso a leitura vai da direita para a esquerda e pula só os proxies do Google: o
primeiro endereço que sobra é o de quem acessa, pelo site ou direto no Cloud Run.

Conferido em 10/12/2026 nos registros do Cloud Run: pelo site, o endereço visto era
66.102.x, 74.125.x ou 192.178.x; direto, era o IP de quem acessou.
"""
from __future__ import annotations

import ipaddress

# Faixas do próprio Google (não de clientes do Google Cloud): proxies e front-ends.
_PROXIES_GOOGLE = tuple(ipaddress.ip_network(r) for r in (
    "64.233.160.0/19", "66.102.0.0/20", "66.249.64.0/19", "72.14.192.0/18", "74.125.0.0/16",
    "108.177.0.0/17", "142.250.0.0/15", "172.217.0.0/16", "172.253.0.0/16", "173.194.0.0/16",
    "192.178.0.0/15", "209.85.128.0/17", "216.58.192.0/19", "216.239.32.0/19",
    "35.191.0.0/16", "130.211.0.0/22",
    "2001:4860::/32", "2404:6800::/32", "2607:f8b0::/32", "2800:3f0::/32", "2a00:1450::/32", "2c0f:fb50::/32",
))


def _endereco(texto: str):
    try:
        return ipaddress.ip_address(texto.strip())
    except ValueError:
        return None


def eh_proxy_google(texto: str) -> bool:
    ip = _endereco(texto)
    return ip is not None and any(ip in rede for rede in _PROXIES_GOOGLE)


def ip_do_cliente(x_forwarded_for: str, direto: str | None) -> str:
    """Primeiro endereço válido, da direita para a esquerda, que não seja proxy do Google."""
    for item in reversed([p for p in (x_forwarded_for or "").split(",") if p.strip()]):
        if _endereco(item) is None:
            continue  # lixo no cabeçalho não vira chave do limite
        if not eh_proxy_google(item):
            return item.strip()
    return (direto or "?").strip() or "?"
