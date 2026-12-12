# STATUS V2 - Investimento dos Guri (Onda 0, consolidado)

Data: 2026-12-11. Base: `main` em `9c52d26`. Fontes: Onda0_Tester.md (V2-01 a 18) e Onda0_Revisor.md (V2-19 a 35). Somente leitura; testes só pelo CI (396 passed, E2E 78 verificações). Pytest local não rodado (sem Python).

**Totais: Pronto 0 | Parcial 30 | Não iniciado 5** (V2-03, V2-10, V2-18, V2-31, V2-35)

| Pacote | Estado | Onda | Principal lacuna |
|---|---|---|---|
| V2-01 Coordenação e backlog | Parcial | 1 | Registro de tarefas, ADR, STATUS no repo |
| V2-02 Pipeline reproduzível | Parcial | 1 | Staging, teste N/N-1, manifesto, bypass admin no ruleset |
| V2-03 Contrato e modularização | Não iniciado | 1 | Contrato HTTP versionado, divisão por domínio, ruff/mypy |
| V2-04 Testes de referência | Parcial | 1 | Cobertura, fuzz, emulador Firestore |
| V2-05 Identidade e sessões | Parcial | 2 | MFA admin, identidades separadas (não confirmado) |
| V2-06 Cripto e privacidade | Parcial | 2 | Inventário LGPD, anti-ressurreição de exclusões |
| V2-07 Arquivos e abuso | Parcial | 2 | Worker isolado, rate limit distribuído |
| V2-08 Monitoramento e incidentes | Parcial | 2 | Alertas, bucket de auditoria, readiness, SLO (não confirmado na nuvem) |
| V2-09 Recuperação e rollback | Parcial | 2 | Rollback coordenado, modo manutenção, RTO/RPO medidos |
| V2-10 Custo de infraestrutura | Não iniciado | 2 | Alertas 50/80/100 %, orçamento (decisão de Marcelo) |
| V2-11 Livro canônico | Parcial | 3 | Titular fiscal, instrumento estável; "1 carteira = 1 CPF" não registrada |
| V2-12 Paginação integral | Parcial | 3 | Cursor para o cliente, teste de 50.000 |
| V2-13 Importação conciliada | Parcial | 3 | Checkpoints, trilha, registro de rejeitados |
| V2-14 Precisão numérica | Parcial | 3 | Decimal geral, day trade por corretora, rejeição de NaN/inf |
| V2-15 Motor fiscal | Parcial | 3 | Vigência por fato gerador, catálogo versionado, homologação contábil |
| V2-16 Renda fixa e calculadoras | Parcial | 3 | CET não exposto, vetores independentes |
| V2-17 Fontes de mercado | Parcial | 3 | Adaptadores BCB/IBGE/CVM/Tesouro, licença brapi |
| V2-18 Painel incremental | Não iniciado | 4 | Projeção por versão do livro |
| V2-19 Patrimônio e retornos | Parcial | 4 | Ligar XIRR/TWR à API e à tela |
| V2-20 Rendimentos e calendário | Parcial | 4 | Anunciado x estimado, projeção 12 meses |
| V2-21 Obrigações tributárias | Parcial | 4 | Relatório anual, simulação de venda |
| V2-22 Limite regulatório | Parcial | 4 | Dossiê CVM, parecer jurídico humano |
| V2-23 Risco e garantias | Parcial | 4 | Estresse sintético, drawdown/vol validados contra 30 oráculos e FGC por conglomerado/teto 4 anos integrados (homologação externa pendente) |
| V2-24 Planejamento e metas | Parcial | 4 | Várias metas, independência financeira |
| V2-25 Design System | Parcial | 4 | DESIGN_SYSTEM.md, componentes, mais resoluções |
| V2-26 Onboarding | Parcial | 4 | Teste com iniciantes, demo fora da produção |
| V2-27 Formulários | Parcial | 4 | Catálogo de instrumentos e instituições |
| V2-28 Importar e exportar | Parcial | 4 | Exportação como job protegido, erros por linha |
| V2-29 Estado e latência | Parcial | 4 | Timeout, offline, descarte de respostas antigas |
| V2-30 Educação | Parcial | 4 | UX_WRITING.md, exercícios, rodada com iniciantes |
| V2-31 Capacidade | Não iniciado | 5 | Testes de carga, p95/p99 |
| V2-32 Licença e direitos | Parcial | 5 | NOTICE, CONTRIBUTING, relato privado desligado |
| V2-33 Instalação independente | Parcial | 5 | Região e sites fixos, restauração do backup |
| V2-34 Exploração avançada | Parcial | 5 | Favoritos, alertas, screener |
| V2-35 Patrimônio ampliado e IA | Parcial | 5 | 1ª fatia entregue (patrimônio ampliado offline + IA educativa local opt-in); LLM externo bloqueado até decisão/orçamento/parecer |

## Correções ao diagnóstico anterior
- V2-16, V2-26, V2-27: de "pronto" para Parcial.
- V2-02 e V2-12: mais avançados que o previsto (checks obrigatórios e leitura paginada já existem).
- V2-33: de "ausente" para Parcial.

## Pendências que dependem de Marcelo ou de acesso à nuvem
- Confirmar no Google Cloud: bucket de auditoria 400 dias, alerta KMS, alerta de orçamento, IAM e Workload Identity.
- Decisão "1 carteira = 1 CPF" (V2-11): indicar onde está registrada.
- Ligar o relato privado de falhas no GitHub (ou corrigir SECURITY.md).
- Orçamento mensal, licença definitiva, parecer jurídico, homologação contábil, pentest.
