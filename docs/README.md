# Índice da documentação

Guia navegável dos documentos de `docs/` do **Investimento dos Guri**, agrupados por tema. Nenhum arquivo foi movido; os caminhos existentes permanecem estáveis.

## Segurança, Privacidade e LGPD
- [SEGURANCA.md](SEGURANCA.md) — Arquitetura de segurança, Firestore fechado, Cloud KMS e AES-256-GCM
- [INVENTARIO_DADOS_LGPD.md](INVENTARIO_DADOS_LGPD.md) — Inventário de dados pessoais, retenção e exclusão
- [IDENTIDADES_E_MFA.md](IDENTIDADES_E_MFA.md) — Separação de identidades (execução, publicação, admin) e MFA
- [SECURITY.md](../SECURITY.md) — Política de relato privado de vulnerabilidades (raiz do repositório)

## Implantação, Operação e Runbooks
- [IMPLANTACAO.md](IMPLANTACAO.md) — Passo a passo de publicação no Firebase Hosting + Cloud Run
- [INSTALACAO_INDEPENDENTE.md](INSTALACAO_INDEPENDENTE.md) — Parametrização para subir uma instância própria
- [STAGING.md](STAGING.md) — Ambiente de homologação e compatibilidade N/N-1
- [RESTAURACAO.md](RESTAURACAO.md) — Procedimento de restauração de backups
- [RUNBOOK_INCIDENTES.md](RUNBOOK_INCIDENTES.md) — Resposta a incidentes
- [RUNBOOK_ROLLBACK_MANUTENCAO.md](RUNBOOK_ROLLBACK_MANUTENCAO.md) — Modo manutenção e rollback coordenado
- [VOLTAR_VERSAO.md](VOLTAR_VERSAO.md) — Guia rápido para reverter versão publicada
- [CAPACIDADE_CARGA.md](CAPACIDADE_CARGA.md) — Ensaios de carga e capacidade
- [FINOPS_ORCAMENTO.md](FINOPS_ORCAMENTO.md) — Orçamento, alertas de custo e controles FinOps
- [SLO_RTO_RPO.md](SLO_RTO_RPO.md) — Metas de disponibilidade e recuperação
- [WORKER_E_ABUSO.md](WORKER_E_ABUSO.md) — Worker isolado, limite de taxa e proteção contra abuso

## API, Importação e Fontes de Dados
- [CONTRATO_HTTP.md](CONTRATO_HTTP.md) — Contrato HTTP versionado da API Starlette
- [IMPORTACAO.md](IMPORTACAO.md) — Formatos suportados (B3, notas de corretagem, bancos) e conciliação
- [FONTES_DE_MERCADO.md](FONTES_DE_MERCADO.md) — Catálogo de fontes públicas (BCB, IBGE, CVM, Tesouro), licenças e TTL

## Fiscal, CVM e Governança
- [DOSSIE_CVM_ASSESSORIA.md](DOSSIE_CVM_ASSESSORIA.md) — Limites regulatórios e escopo educacional da Assessoria
- [DOSSIE_HOMOLOGACAO_CONTABIL.md](DOSSIE_HOMOLOGACAO_CONTABIL.md) — Regras fiscais, vigências e base para homologação contábil
- [RISCO_E_GARANTIAS_ORACULOS.md](RISCO_E_GARANTIAS_ORACULOS.md) — Oráculos de drawdown, volatilidade, estresse e FGC (V2-23)
- [LICENCA_DECISAO.md](LICENCA_DECISAO.md) — Notas sobre a licença MIT e decisões de licenciamento
- [PORTAO_FAIXA.md](PORTAO_FAIXA.md) — Regras do portão de PR por faixa de risco (`lane-A`, `lane-B`, `lane-C`)

## Produto, Design e Educação
- [ASSESSORIA.md](ASSESSORIA.md) — Funcionamento da aba Assessoria
- [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) — Design System, acessibilidade WCAG 2.2 AA e componentes
- [UX_WRITING.md](UX_WRITING.md) — Guia de linguagem simples e escrita de interface
- [GLOSSARIO_E_EXERCICIOS.md](GLOSSARIO_E_EXERCICIOS.md) — Glossário didático e roteiro de exercícios

## Planejamento e Decisões (ADRs)
- [STATUS_V2.md](STATUS_V2.md) — Consolidação dos 35/35 pacotes do plano V2 e pendências externas
- [REGISTRO_TAREFAS.md](REGISTRO_TAREFAS.md) — Backlog único e mapa de PRs mesclados
- [ADR/](ADR/README.md) — Registros de Decisão Arquitetural (incluindo [ADR-0001](ADR/0001-fluxo-de-pr-por-faixas.md))
