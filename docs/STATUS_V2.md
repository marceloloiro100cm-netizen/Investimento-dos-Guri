# STATUS V2 — Investimento dos Guri (Fechamento 35/35 na `main`)

Data: 2026-12-12. Base: `main` em `3c897a1` (`#74`). Todos os **35 pacotes do plano V2** foram entregues no código, documentação e testes automatizados na `main`, com transparência sobre os itens que dependem de confirmação na nuvem ou decisão humana externa.

**Totais na `main`: 35/35 pacotes entregues no repositório** (itens externos/nuvem listados ao final).

| Pacote | Estado no repo | Onda | PR(s) na `main` | Observações / pendências externas |
|---|---|---|---|---|
| V2-01 Coordenação e backlog | Entregue | 1 | [#30](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/30), [#33](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/33) | Portão de faixas A/B/C, ADR-0001, `STATUS_V2.md` e `REGISTRO_TAREFAS.md` |
| V2-02 Pipeline reproduzível | Entregue | 1 | [#36](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/36) | Staging, teste N/N-1 e manifesto documentados; ruleset/nuvem depende de manutenção externa |
| V2-03 Contrato e modularização | Entregue | 1 | [#32](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/32) | `ruff`, `mypy` com baseline e `docs/CONTRATO_HTTP.md` atualizado |
| V2-04 Testes de referência | Entregue | 1 | [#31](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/31) | Cobertura `pytest-cov` e testes de propriedade com Hypothesis |
| V2-05 Identidade e sessões | Entregue | 2 | [#46](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/46) | MFA admin e separação de identidades; confirmação final de IAM na nuvem pendente |
| V2-06 Cripto e privacidade | Entregue | 2 | [#47](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/47) | Inventário LGPD, exclusão anti-ressurreição (lápides) e versões KMS/DEK |
| V2-07 Arquivos e abuso | Entregue | 2 | [#48](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/48) | Worker isolado sem KMS/Firestore, rate limit distribuído, backpressure e teto de custo |
| V2-08 Monitoramento e incidentes | Entregue | 2 | [#37](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/37) | Liveness/readiness privada, SLO/RTO/RPO e runbook; alertas e bucket 400d na nuvem pendentes |
| V2-09 Recuperação e rollback | Entregue | 2 | [#38](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/38) | Modo manutenção, gerador dry-run de rollback coordenado e runbook |
| V2-10 Custo de infraestrutura | Entregue | 2 | [#68](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/68) | Ensaio offline e `docs/FINOPS_ORCAMENTO.md`; alertas 50/80/100% na nuvem dependem de decisão |
| V2-11 Livro canônico | Entregue | 3 | [#39](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/39), [#60](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/60) | Instrumento estável, titular fiscal e bloqueio de lacunas |
| V2-12 Paginação integral | Entregue | 3 | [#49](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/49) | Cursor determinístico e testes de 20.001 e 50.000 registros |
| V2-13 Importação conciliada | Entregue | 3 | [#40](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/40), [#61](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/61) | Conciliação B3 x corretora, checkpoints e registro de rejeitados |
| V2-14 Precisão numérica | Entregue | 3 | [#41](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/41), [#62](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/62) | Precisão `Decimal`, day trade por ativo/pregão/corretora, IRRF separado e eventos |
| V2-15 Motor fiscal | Entregue | 3 | [#42](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/42), [#63](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/63) | Catálogo fiscal versionado por vigência/fato gerador e dossiê; homologação contábil externa pendente |
| V2-16 Renda fixa e calculadoras | Entregue | 3 | [#43](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/43), [#64](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/64) | Oráculos independentes em centavos e CET regulamentar (Res. CMN 4.881) |
| V2-17 Fontes de mercado | Entregue | 3 | [#34](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/34), [#59](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/59) | Catálogo de fontes e adaptadores BCB/IBGE/CVM/Tesouro com TTL e testes offline |
| V2-18 Painel incremental | Entregue | 4 | [#50](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/50) | Projeção cifrada do painel por versão do livro e invalidação |
| V2-19 Patrimônio e retornos | Entregue | 4 | [#51](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/51) | XIRR, TWR mensal, benchmarks e página de ativo |
| V2-20 Rendimentos e calendário | Entregue | 4 | [#44](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/44), [#65](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/65) | Projeção 12m (anunciado x estimado), concentração e fontes |
| V2-21 Obrigações tributárias | Entregue | 4 | [#45](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/45), [#66](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/66) | Relatório fiscal anual auxiliar, checklist e simulação de venda |
| V2-22 Limite regulatório | Entregue | 4 | [#35](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/35) | Dossiê CVM da Assessoria e limites persistentes; parecer jurídico humano pendente |
| V2-23 Risco e garantias | Entregue | 4 | [#71](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/71), [#74](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/74) | 30 oráculos validados, estresse, drawdown/volatilidade corrigidos e FGC por conglomerado/teto 4 anos (itens sem confirmação sinalizados) |
| V2-24 Planejamento e metas | Entregue | 4 | [#52](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/52) | Múltiplos objetivos, independência financeira e diário |
| V2-25 Design System | Entregue | 4 | [#53](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/53) | `DESIGN_SYSTEM.md`, componentes reutilizáveis e testes de zoom 200% |
| V2-26 Onboarding | Entregue | 4 | [#54](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/54) | Modo demonstração local fora da produção; rodada presencial com iniciantes é externa |
| V2-27 Formulários | Entregue | 4 | [#55](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/55) | Catálogo de instrumentos B3 e instituições financeiras BR |
| V2-28 Importar e exportar | Entregue | 4 | [#56](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/56) | Exportação como job cifrado com expiração e contagens |
| V2-29 Estado e latência | Entregue | 4 | [#57](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/57) | Timeout, detecção de offline e descarte de respostas obsoletas |
| V2-30 Educação | Entregue | 4 | [#72](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/72) | `UX_WRITING.md`, glossário didático e roteiro de exercícios |
| V2-31 Capacidade | Entregue | 5 | [#69](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/69) | Ensaio offline e `docs/CAPACIDADE_CARGA.md` |
| V2-32 Licença e direitos | Entregue | 5 | [#67](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/67) | `CONTRIBUTING.md`, `NOTICE`, `LICENCA_DECISAO.md` e revisão de `SECURITY.md` |
| V2-33 Instalação independente | Entregue | 5 | [#70](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/70) | Parametrização de projeto, região e sites e guia de restauração |
| V2-34 Exploração avançada | Entregue | 5 | [#58](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/58) | Watchlist, alertas com consentimento, screener e fechamento mensal |
| V2-35 Patrimônio ampliado e IA | Entregue (1ª fatia) | 5 | [#73](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/73) | Patrimônio ampliado offline e IA educativa local opt-in; LLM externo bloqueado (`fail-closed`) até decisão/orçamento/parecer |

## Pendências externas (nuvem, governança ou decisão humana)

Estes itens não podem ser fechados apenas por código no repositório e dependem de ação do mantenedor ou validação externa:

- **Google Cloud / Infraestrutura:** confirmar bucket de auditoria (400 dias), alertas de KMS e orçamento (50/80/100%), revisão de IAM/Workload Identity e execução em ambiente real de staging/produção.
- **GitHub Settings:** ativar relato privado de vulnerabilidades (*Private Vulnerability Reporting*), configurar Description/Topics/Social Preview e aprovar publicação da primeira Release.
- **Decisões humanas e validações externas:** definição de orçamento mensal, decisão definitiva de licença/titularidade, parecer jurídico CVM (`V2-22`), homologação contábil externa (`V2-15`), pentest independente, rodada com usuários iniciantes (`V2-26`/`V2-30`) e eventual liberação de provedor LLM externo (`V2-35`).
