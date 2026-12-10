# Política de segurança

O Investimento dos Guri guarda dados financeiros de uma família. Relatos de falhas são muito bem-vindos.

## Como relatar

**Não abra uma issue pública.** Use o relato privado do GitHub: aba Security, "Report a vulnerability".

Inclua o que encontrou, como reproduzir e o impacto esperado. Não tente acessar, alterar ou baixar dados de outras pessoas para demonstrar a falha.

## O que esperar

- Confirmação em até 7 dias.
- Correção priorizada pela gravidade.

## Medidas existentes

Resumo em [docs/SEGURANCA.md](docs/SEGURANCA.md): Firestore fechado ao navegador, cifragem por carteira com Cloud KMS, login Google com convite, App Check, login recente para ações sensíveis, publicação sem chaves (OIDC), CodeQL, pip-audit, gitleaks e Dependabot.
