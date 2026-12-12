# Política de segurança

O Investimento dos Guri guarda dados financeiros de uma família. Relatos responsáveis de falhas de segurança são muito bem-vindos.

## Como relatar uma falha

**Não abra uma issue pública.**

- **Canal oficial ativo:** use o **relato privado de vulnerabilidades do GitHub** na aba **Security** → **Report a vulnerability** ([abrir relato privado](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/security/advisories/new)).
  - *Estado verificado em 12/12/2026 via API do GitHub (`private-vulnerability-reporting`): ativo (`enabled: true`).*
- **Canal alternativo:** atualmente não há e-mail público alternativo cadastrado (decisão opcional do mantenedor registrada em [docs/LICENCA_DECISAO.md](docs/LICENCA_DECISAO.md)). Caso o botão de relato privado do GitHub fique indisponível por alguma alteração futura, **não publique detalhes técnicos, prova de conceito nem dados reais em issue pública**.

Ao enviar um relato, inclua:

- O que você encontrou e onde está o problema.
- Passo a passo para reproduzir usando apenas **dados fictícios**.
- O impacto estimado e, se tiver, uma sugestão de correção.

## O que esperar

- Confirmação de recebimento em até **7 dias**.
- Priorização da correção conforme a gravidade e retorno sobre o andamento quando possível.
- Crédito público ao autor do relato após a correção, se desejar.

## Regras para quem testa

- Não tente acessar, alterar, copiar ou excluir dados de outras pessoas para demonstrar a falha.
- Não execute ataques de negação de serviço (DoS), força bruta em produção, testes destrutivos ou engenharia social.
- Conceda prazo razoável para correção antes de qualquer divulgação pública.

## Escopo

Esta política cobre o código deste repositório e o serviço publicado diretamente a partir dele. Vulnerabilidades em serviços de terceiros (como Google Cloud, Firebase ou brapi.dev) devem ser reportadas pelos canais oficiais dos respectivos fornecedores.

## Incidentes envolvendo dados pessoais (LGPD)

Caso uma vulnerabilidade resulte em incidente de segurança com dados pessoais, o mantenedor avaliará a comunicação à ANPD e aos titulares afetados nos termos da LGPD e da Resolução CD/ANPD nº 15/2024 (prazo geral de 3 dias úteis — aplicabilidade concreta sujeita à validação jurídica do mantenedor). Veja a política de privacidade em [web/privacidade.html](web/privacidade.html) e o levantamento de dados em [docs/INVENTARIO_DADOS_LGPD.md](docs/INVENTARIO_DADOS_LGPD.md).

## Medidas existentes

Resumo em [docs/SEGURANCA.md](docs/SEGURANCA.md): Firestore fechado ao navegador, cifragem por carteira com Cloud KMS, login Google com convite, App Check, login recente para ações sensíveis, publicação sem chaves (OIDC), CodeQL, pip-audit, gitleaks e Dependabot.
