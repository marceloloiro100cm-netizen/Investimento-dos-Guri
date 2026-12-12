# Registro de tarefas (backlog único)

Uma linha por pacote V2. A fonte da verdade do estado é o PR (rótulos `V2-xx`, `lane-*`, `ciclo-*`); esta tabela é o resumo versionado no repositório na base `main` (`3c897a1`). Atualize no mesmo PR que muda o estado.

## Como preencher
- **ID**: pacote V2 e, se houver, sufixo da tarefa (ex.: `V2-04a`).
- **Estado**: Não iniciado, Em andamento, Em revisão, Aprovado, Mesclado, Bloqueado.
- **Faixa**: A, B ou C, a classe de risco. No GitHub ela é registrada pelo rótulo `lane-A`, `lane-B` ou `lane-C` (ver [ADR-0001](ADR/0001-fluxo-de-pr-por-faixas.md)).
- **Evidência**: PR mesclado na `main` e documento/teste correspondente.

| ID | Título | Estado | PR(s) na `main` | Evidência principal |
|---|---|---|---|---|
| V2-01 | Coordenação, backlog e portão por faixas | Mesclado | [#30](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/30), [#33](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/33) | `docs/PORTAO_FAIXA.md`, `docs/ADR/0001-fluxo-de-pr-por-faixas.md` |
| V2-02 | Pipeline reproduzível, staging e N/N-1 | Mesclado | [#36](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/36) | `docs/STAGING.md`, `.github/workflows/ci.yml` |
| V2-03 | Contrato HTTP e lint/tipagem (`ruff`/`mypy`) | Mesclado | [#32](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/32) | `docs/CONTRATO_HTTP.md` |
| V2-04 | Testes de referência, cobertura e Hypothesis | Mesclado | [#31](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/31) | `tests/` (pytest-cov + Hypothesis) |
| V2-05 | Identidade, MFA admin e separação de papéis | Mesclado | [#46](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/46) | `docs/IDENTIDADES_E_MFA.md` |
| V2-06 | Criptografia, LGPD e exclusão anti-ressurreição | Mesclado | [#47](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/47) | `docs/INVENTARIO_DADOS_LGPD.md`, `docs/SEGURANCA.md` |
| V2-07 | Worker isolado, rate limit distribuído e backpressure | Mesclado | [#48](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/48) | `docs/WORKER_E_ABUSO.md` |
| V2-08 | Monitoramento, prontidão privada, SLO/RTO/RPO e incidentes | Mesclado | [#37](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/37) | `docs/SLO_RTO_RPO.md`, `docs/RUNBOOK_INCIDENTES.md` |
| V2-09 | Modo manutenção e rollback coordenado | Mesclado | [#38](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/38) | `docs/RUNBOOK_ROLLBACK_MANUTENCAO.md` |
| V2-10 | FinOps, orçamento e ensaio offline | Mesclado | [#68](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/68) | `docs/FINOPS_ORCAMENTO.md` |
| V2-11 | Livro canônico fiscal (instrumento estável e titular) | Mesclado | [#39](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/39), [#60](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/60) | `api/calculos/`, `tests/` |
| V2-12 | Paginação integral com cursor determinístico | Mesclado | [#49](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/49) | Testes de 20.001 e 50.000 registros |
| V2-13 | Importação conciliada B3 x corretora e rejeitados | Mesclado | [#40](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/40), [#61](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/61) | `docs/IMPORTACAO.md`, `tests/` |
| V2-14 | Precisão `Decimal`, day trade por corretora e IRRF | Mesclado | [#41](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/41), [#62](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/62) | `api/calculos/`, `tests/` |
| V2-15 | Catálogo fiscal versionado por vigência e dossiê contábil | Mesclado | [#42](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/42), [#63](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/63) | `docs/DOSSIE_HOMOLOGACAO_CONTABIL.md` |
| V2-16 | Renda fixa, oráculos em centavos e CET regulamentar | Mesclado | [#43](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/43), [#64](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/64) | `api/calculos/`, `tests/` |
| V2-17 | Catálogo e adaptadores de fontes públicas de mercado | Mesclado | [#34](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/34), [#59](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/59) | `docs/FONTES_DE_MERCADO.md` |
| V2-18 | Projeção cifrada do painel por versão do livro | Mesclado | [#50](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/50) | `api/`, `tests/` |
| V2-19 | Patrimônio, XIRR, TWR mensal, benchmarks e ativo | Mesclado | [#51](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/51) | `api/`, `web/`, `tests/` |
| V2-20 | Projeção de proventos 12m (anunciado x estimado) | Mesclado | [#44](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/44), [#65](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/65) | `api/`, `web/`, `tests/` |
| V2-21 | Relatório fiscal anual auxiliar e simulação de venda | Mesclado | [#45](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/45), [#66](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/66) | `api/`, `tests/` |
| V2-22 | Dossiê CVM da Assessoria e limites regulatórios | Mesclado | [#35](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/35) | `docs/DOSSIE_CVM_ASSESSORIA.md` |
| V2-23 | Risco (estresse, drawdown, volatilidade) e garantias FGC | Mesclado | [#71](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/71), [#74](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/74) | `oraculos/V2-23_oraculos.json`, `tests/test_v2_23_risco_garantias.py` |
| V2-24 | Múltiplos objetivos, independência financeira e diário | Mesclado | [#52](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/52) | `api/`, `web/`, `tests/` |
| V2-25 | Design System, componentes e testes de zoom 200% | Mesclado | [#53](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/53) | `docs/DESIGN_SYSTEM.md` |
| V2-26 | Onboarding e modo demonstração local fora da produção | Mesclado | [#54](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/54) | `web/js/demo_local.js`, `tests/` |
| V2-27 | Catálogo de instrumentos B3 e instituições BR | Mesclado | [#55](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/55) | `api/`, `web/`, `tests/` |
| V2-28 | Exportação como job cifrado com expiração e contagens | Mesclado | [#56](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/56) | `api/`, `web/`, `tests/` |
| V2-29 | Timeout, detecção de offline e descarte de respostas antigas | Mesclado | [#57](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/57) | `web/`, `tests/` |
| V2-30 | UX Writing, glossário didático e roteiro de exercícios | Mesclado | [#72](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/72) | `docs/UX_WRITING.md`, `docs/GLOSSARIO_E_EXERCICIOS.md` |
| V2-31 | Capacidade, carga e ensaio offline | Mesclado | [#69](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/69) | `docs/CAPACIDADE_CARGA.md` |
| V2-32 | Governança, `CONTRIBUTING`, `NOTICE`, licença e `SECURITY` | Mesclado | [#67](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/67) | `CONTRIBUTING.md`, `NOTICE`, `docs/LICENCA_DECISAO.md` |
| V2-33 | Instalação independente parametrizada e restauração | Mesclado | [#70](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/70) | `docs/INSTALACAO_INDEPENDENTE.md`, `docs/RESTAURACAO.md` |
| V2-34 | Watchlist, alertas com consentimento, screener e fechamento | Mesclado | [#58](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/58) | `api/`, `web/`, `tests/` |
| V2-35a | Patrimônio ampliado offline e IA educativa local (opt-in, 1ª fatia) | Mesclado | [#73](https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri/pull/73) | `tests/test_v2_35_patrimonio_ia.py` |
