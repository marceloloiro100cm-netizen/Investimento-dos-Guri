# SLO, RTO, RPO e Alertas de Operação (V2-08)

Metas simples de confiabilidade e plano de alertas para o **Investimento dos Guri** (Firebase Hosting + Cloud Run + Firestore + Cloud KMS).

> **Importante:** este documento define alvos e propostas. Alertas e coletores no Google Cloud **não foram confirmados nem alterados** por este PR; toda aplicação na nuvem depende de aprovação explícita de Marcelo e execução pelo Executor.

## 1. Liveness x Readiness (por que são separados)

| Rota | Acesso | O que verifica | Quando falha |
|---|---|---|---|
| `GET /api/saude` (**liveness**) | Pública | Apenas se o processo da API está vivo e respondendo HTTP. Não chama banco nem KMS. | Processo travado ou container morto (Cloud Run reinicia). |
| `GET /api/saude/pronto` (**readiness**) | Privada (`admin=True` + App Check) | Conectividade com **Firestore** (`sistema/saude`) e **Cloud KMS** (cifragem/decifragem de amostra fixa sintética, sem tocar DEKs nem dados reais). | Retorna **HTTP 503** com `{"ok": false, "dependencias": {"banco": ..., "kms": ...}}`, sem vazar erro interno. |

Manter o readiness atrás de autenticação administrativa evita que alguém de fora gere custo de KMS/Firestore ou descubra falhas internas sem autorização.

## 2. SLOs (objetivos de serviço) e orçamento de erro

| Indicador (SLI) | Meta (SLO) | Janela | Orçamento de erro |
|---|---|---|---|
| Disponibilidade da API (`/api/saude` + rotas autenticadas sem 5xx) | **99,5 %** | 30 dias | ~3 h 36 min/mês |
| Taxa de erro interno (HTTP 5xx) | **< 1 %** das requisições | 5 minutos | Aciona alerta se passar por 2 janelas seguidas |
| Latência p95 das rotas de leitura (`/api/eu`, `/api/carteiras/*/painel`) | **≤ 1,5 s** (instância aquecida) | 30 dias | Cold start do `min-instances=0` medido à parte |
| Prontidão de dependências (`/api/saude/pronto`) | **100 %** das checagens sintéticas verdes | Contínua (5–15 min em homologação) | 2 falhas seguidas abrem incidente |

## 3. RTO e RPO (recuperação)

| Métrica | Definição em palavras simples | Alvo proposto | Situação atual |
|---|---|---|---|
| **RPO** (perda máxima de dados) | Quanto tempo de lançamentos pode se perder num desastre | **≤ 5 minutos** (via PITR de 7 dias do Firestore) | PITR configurado no script; **existência na nuvem não confirmada** |
| **RTO — Rollback de versão** | Tempo para voltar API + site + regras juntos | **≤ 15 minutos** | Alvo a medir em ensaio periódico (V2-09) |
| **RTO — Restauração de banco** | Tempo para recuperar o banco em desastre | **≤ 60 minutos** | Relato de ensaio em clone isolado: 563 s (~9,4 min) em 10/12 (`docs/RESTAURACAO.md`); passos de export/import completos **não ensaiados** |

## 4. Alertas propostos (para aplicar no Google Cloud após aprovação de Marcelo)

| # | Alerta | Condição | Canal / Ação | Estado na nuvem |
|---|---|---|---|---|
| 1 | Taxa de 5xx na `guri-api` | `status >= 500` > 1 % ou ≥ 5 erros em 5 min | E-mail de Marcelo + runbook Cenário A | Não criado (proposta) |
| 2 | Latência p95 alta | p95 > 3 s por 10 min | E-mail de Marcelo + investigação SRE | Não criado (proposta) |
| 3 | Falha de readiness | `checar_saude.py --com-readiness` falha 2x seguidas (homologação/monitor) | Runbook Cenário B (Firestore/KMS) | Não criado (proposta) |
| 4 | Uso da chave KMS por outra identidade (S08) | Qualquer `Encrypt`/`Decrypt` em `dados` fora de `guri-api@` | E-mail imediato para Marcelo + Segurança (Cenário C) | Documentado em `docs/SEGURANCA.md`; **não confirmado** |
| 5 | Coletor de auditoria 400 dias (S29) | Queda ou erro no sink `guri-auditoria` | Investigação SRE + Executor | Documentado; **não confirmado** |
| 6 | Orçamento de nuvem (V2-10) | 50 %, 80 % e 100 % do orçamento definido por Marcelo + 100 % previsão | E-mail + revisão FinOps (Cenário D) | Pendente decisão de orçamento |

## 5. Checagem sintética local/homologação (`scripts/checar_saude.py`)

```bash
# Somente público (confere liveness=200, /api/eu=401 e /api/saude/pronto=401)
python scripts/checar_saude.py --url https://SEU-STAGING.web.app --verificar-csp

# Com conta fictícia administrativa de homologação (variáveis de ambiente, nunca na linha de comando)
GURI_CHEQUE_TOKEN=... GURI_CHEQUE_APP_CHECK=... \
  python scripts/checar_saude.py --url https://SEU-STAGING.web.app --com-readiness
```
