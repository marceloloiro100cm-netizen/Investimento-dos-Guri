# Runbook de Incidentes Operacionais (V2-08)

Procedimento operacional padrão para o **Investimento dos Guri** (Firebase Hosting → `/api/**` → Cloud Run `guri-api` → Firestore e Cloud KMS).

**Regras obrigatórias:**
- **SRE e FinOps** escreve e propõe; **Marcelo** aprova qualquer ação na nuvem; **Executor** executa os comandos aprovados.
- **Nunca** registrar dados financeiros reais, e-mails reais ou tokens em logs, issues ou comentários.
- Em ensaios, usar **apenas homologação e dados sintéticos**.

## Severidades

| Nível | Quando se aplica | Primeira resposta |
|---|---|---|
| **SEV-1** | App fora do ar, erro 5xx geral, falha de KMS/Firestore ou alerta S08 (uso indevido da chave KMS) | Imediata: avisar Marcelo, avaliar modo manutenção / rollback |
| **SEV-2** | Degradação parcial (latência > 3 s, cotações indisponíveis, erro em 1 tela) | Mesmo dia: diagnosticar e preparar correção |
| **SEV-3** | Alerta preventivo (orçamento 50 %, aviso de premissas desatualizadas) | Próxima janela de revisão |

---

## Cenário A — API fora do ar ou 5xx acima do SLO

### 1. Quando usar
Site retorna erro 500/502/503/504, `GET /api/saude` falha ou o alerta de 5xx dispara.

### 2. Quem decide e quem executa
SRE diagnostica e propõe; **Marcelo** aprova rollback ou ajuste; **Executor** executa.

### 3. Pré-requisitos
- Projeto (`investimento-dos-guri-a6cff`), região (`southamerica-east1`), serviço (`guri-api`).
- SHA e digest da versão atual e da última versão boa (manifesto em V2-02 / histórico do Cloud Run).

### 4. Passos
1. Confirmar liveness e acesso público (somente leitura):
   ```bash
   python3 scripts/checar_saude.py --url https://investimentodosguri.web.app --verificar-csp
   ```
   *Esperado normal:* `liveness_publica: ok (200)`, `login_obrigatorio: ok (401)`, `readiness_privada: ok (401)`.
2. Inspecionar últimas revisões e logs de erro (somente leitura, sem imprimir corpo de dados):
   ```bash
   gcloud run revisions list --service guri-api --region southamerica-east1 --limit 5
   gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="guri-api" AND severity>=ERROR' --limit 30 --format="table(timestamp,severity,textPayload)"
   ```
   *Esperado:* identificar se o erro começou logo após uma nova revisão.
3. Se o erro começou após publicação recente: propor **rollback coordenado** (`docs/VOLTAR_VERSAO.md` / V2-09) para aprovação de Marcelo.
4. Se `/api/saude` responde 200 mas rotas falham com 500: seguir imediatamente para o **Cenário B**.

### 5. Verificação
- `GET /api/saude` = `200 {"ok":true}`.
- `GET /api/saude/pronto` (conta admin) = `200` com `banco: ok` e `kms: ok`.
- Tela de entrada carrega com CSP; login fictício de homologação (ou validação de Marcelo) abre o painel sem 5xx por 15 min.

### 6. Reversão
Se o tráfego foi fixado numa revisão anterior, após a correção entrar na `main`, devolver o tráfego para `--to-latest` (com aprovação de Marcelo).

### 7. Registro
Anotar no log do incidente: horário (BRT), SHA/digest antes e depois, quem aprovou, quem executou, resultado e ação preventiva.

---

## Cenário B — Falha de Firestore ou Cloud KMS (`/api/saude/pronto` = 503)

### 1. Quando usar
`GET /api/saude` devolve 200 (processo vivo), mas `GET /api/saude/pronto` devolve **HTTP 503** acusando `banco: "falha"` ou `kms: "falha"`.

### 2. Quem decide e quem executa
SRE analisa; **Segurança** entra se houver suspeita de revogação/alteração indevida de IAM ou chave; **Marcelo** aprova qualquer correção; **Executor** executa.

### 3. Pré-requisitos
- Acesso de leitura ao projeto GCP e status de serviços Google Cloud (`status.cloud.google.com`).
- Resultado da checagem `/api/saude/pronto` (qual dependência falhou: `banco`, `kms` ou ambas).

### 4. Passos
1. Conferir se há incidente regional do Google Cloud em `southamerica-east1` (Firestore ou Cloud KMS).
2. Rodar a auditoria somente leitura do repositório:
   ```bash
   bash scripts/auditar-google-cloud.sh investimento-dos-guri-a6cff
   ```
   *Esperado:* `Total de falhas: 0`.
3. Se `kms: "falha"`: conferir o estado da chave `dados` no chaveiro `guri` (somente leitura):
   ```bash
   gcloud kms keys versions list --key=dados --keyring=guri --location=southamerica-east1
   ```
   *Esperado:* versão primária `ENABLED`.
4. Se `banco: "falha"`: conferir o banco `(default)` (somente leitura):
   ```bash
   gcloud firestore databases describe --database='(default)'
   ```
   *Esperado:* estado ativo em `southamerica-east1`.
5. Enquanto a dependência estiver indisponível, propor ativar o **modo manutenção** (V2-09) para dar aviso claro ao usuário sem risco de gravação parcial.

### 5. Verificação
- `/api/saude/pronto` volta a retornar `200 {"ok": true, "dependencias": {"banco": "ok", "kms": "ok"}}`.
- Zero erros `ErroCripto` ou falhas de Firestore nos logs nos 15 min seguintes.

### 6. Reversão
Desligar modo manutenção assim que a dependência estabilizar e confirmar saúde.

### 7. Registro
Horário de início/fim, dependência afetada, causa raiz (incidente GCP x configuração), SHA em execução, responsável e resultado.

---

## Cenário C — Alerta de uso da chave KMS por outra identidade (S08) ou segredo exposto

### 1. Quando usar
Alerta S08 acusa `Encrypt`/`Decrypt` na chave `dados` por conta diferente de `guri-api@`, ou `gitleaks` acusa possível segredo.

### 2. Quem decide e quem executa
**Segurança** lidera a análise; **Marcelo** decide contenção/rotação; **Executor** executa. Nenhum agente altera IAM ou rotaciona credencial sem ordem explícita de Marcelo.

### 3. Pré-requisitos
- Acesso aos logs de auditoria do KMS (`cloudkms.googleapis.com`) e ao coletor `guri-auditoria`.

### 4. Passos
1. Ler os registros de acesso a dados do KMS (somente leitura):
   ```bash
   gcloud logging read 'protoPayload.serviceName="cloudkms.googleapis.com"' --limit 30 --format="table(timestamp,protoPayload.authenticationInfo.principalEmail,protoPayload.methodName)"
   ```
   *Esperado:* confirmar qual identidade chamou e quando.
2. Notificar Marcelo imediatamente com o horário e o `principalEmail` (sem expor segredos).
3. Aguardar aprovação de Marcelo para revogar acesso indevido, rotacionar segredo ou ativar modo manutenção.

### 5. Verificação
- Novo log sem chamadas fora de `guri-api@`; `scripts/auditar-google-cloud.sh` com 0 falhas.

### 6. Reversão
Restaurar operação normal somente após parecer de Segurança e aprovação de Marcelo.

### 7. Registro
Horário, identidade observada, escopo, ações aprovadas por Marcelo e encerramento.

---

## Cenário D — Alerta de custo (50 %, 80 %, 100 % — V2-10)

### 1. Quando usar
E-mail de orçamento atinge 50 %, 80 % ou 100 % do limite mensal (ou previsão de 100 %).

### 2. Quem decide e quem executa
SRE/FinOps investiga; **Marcelo** decide qualquer corte ou mudança de limite; **Executor** aplica.

### 3. Pré-requisitos
- Orçamento definido por Marcelo (V2-10) e acesso de leitura ao detalhamento de faturamento por serviço (SKU).

### 4. Passos
1. **50 %:** conferir fatura por serviço (Cloud Run, Firestore, KMS, Artifact Registry) e registrar se o ritmo está normal.
2. **80 %:** investigar picos de leitura/escrita no Firestore, chamadas ao KMS ou instâncias do Cloud Run; propor correção (ex.: ajustar cache ou investigar cota abusiva).
3. **100 %:** avisar Marcelo na hora (lembrando que alerta de orçamento **não** freia o gasto sozinho) e apresentar opções com impacto (modo manutenção, reduzir `max-instances` ou manter aberto).

### 5. Verificação
Curva de consumo diário estabilizada após a medida aprovada.

### 6. Reversão
Retornar parâmetros (`max-instances`, modo manutenção) ao normal após eliminar a causa do pico.

### 7. Registro
Mês, valor do orçamento, serviço vilão (SKU), medida aprovada por Marcelo e resultado.
