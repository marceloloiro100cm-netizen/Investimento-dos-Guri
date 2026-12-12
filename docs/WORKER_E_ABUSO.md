# Worker isolado, rate limit distribuído, backpressure e teto de custo (V2-07)

Este documento descreve os controles do pacote **V2-07** contra abuso, negação de serviço (DoS), vazamento de credenciais durante leitura de arquivos e explosão de custo na nuvem.

## 1. Isolamento do worker de arquivos (sem KMS nem Firestore financeiro)

### Camada 1 — Isolamento ativo em processo limpo (já ativo no código)
Toda chamada `ler_arquivo(..., isolado=True)` (`api/importadores/arquivos.py`) executa `api/importadores/worker.py` em um subprocesso Python isolado (`python -I`):
- **Ambiente mínimo (`ambiente_worker_limpo`):** nenhuma variável do app ou da nuvem (`GURI_CHAVE_KMS`, `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_CLOUD_PROJECT`, `GURI_BRAPI_TOKEN`, `GURI_ADMINS`) é repassada; `NO_GCE_CHECK=true` e `GCE_METADATA_HOST=127.0.0.1:0` desabilitam consultas ao servidor de metadados.
- **Bloqueio de módulos (`sys.meta_path`):** impede carregar `google.cloud`, `google.auth`, `firebase_admin`, `cripto`, `repositorio`, `servicos`, `cotacoes` e `grpc`.
- **Audit hook (`sys.addaudithook`):** bloqueia conexões de rede (incluindo `169.254.169.254`), criação de subprocessos, escrita de arquivos e leitura de caminhos de credenciais.
- **Limites de recurso (POSIX):** `RLIMIT_CPU` (25 s) e `RLIMIT_AS` (768 MiB), além de timeout no processo pai.
- **Prova automatizada:** `worker.py --autoverificar` e `tests/test_v2_07_worker_limites_custo.py` comprovam em execução real que ambiente, imports KMS/Firestore, rede/metadata, subprocessos e escrita são bloqueados.

### Camada 2 — Serviço Cloud Run separado `guri-worker` (pendente de provisionamento na nuvem)
Um processo-filho no mesmo container ainda compartilha o namespace de rede do container `guri-api` diante de uma vulnerabilidade nativa fora do interpretador Python (ex.: em biblioteca C). Para isolamento forte em produção:
- `api/importadores/worker.py` já oferece `criar_app_worker()` (`/worker/ler`, `/worker/saude`) sem nenhum import de KMS/Firestore.
- Provisionar (somente com autorização explícita de Marcelo) o serviço `guri-worker` no Cloud Run com:
  - Conta de serviço própria `guri-worker@<projeto>.iam.gserviceaccount.com` com **zero papéis** em Firestore, KMS, Secret Manager, Auth ou Storage, e **zero chaves JSON**.
  - `--ingress internal` e `roles/run.invoker` concedido **apenas** à `guri-api@`.
  - Nenhuma variável sensível (`GURI_CHAVE_KMS`, `GURI_BRAPI_TOKEN`, `GURI_ADMINS`).
- Conferência somente leitura de retratos IAM: `auditar_isolamento_worker()` em `api/importadores/worker.py`.

## 2. Rate limit distribuído em duas camadas
- **Camada local (`Limitador`):** barra rajadas na própria instância em memória, evitando que um abuso gere escritas desnecessárias no Firestore.
- **Camada distribuída (`LimitadorDistribuido` + `repo.consumir_janela`):** janela deslizante de dois baldes (60 s) na coleção `limites_taxa` (com TTL automático via `expira_em`), garantindo que o limite configurado (`GURI_LIMITE_REQ_MIN` por usuário e 2x por IP) valha para a soma de todas as instâncias do Cloud Run.
- Respostas `429` incluem `Retry-After: 60`. Falha na camada distribuída falha fechado por padrão.
- As rotas públicas `GET /api/saude` e `GET /api/estado` compartilham o limite local por IP sem depender do Firestore ou do KMS. Em manutenção, o mesmo limite antecede o bloqueio com 503. Fora da manutenção, as rotas protegidas, inclusive a prontidão privada, também passam pelo limite distribuído.

## 3. Backpressure e contenção de fila
- `ControladorBackpressure` (`api/seguranca/limites.py`) limita concorrência em voo por instância:
  - `GURI_MAX_EM_VOO` (padrão `20`, alinhado ao `--concurrency 20` do Cloud Run).
  - `GURI_MAX_PESADAS_EM_VOO` (padrão `4` para rotas com `custo > 1`: importar, painel, rebalancear, exportar, cotações).
- Excesso é recusado imediatamente com **HTTP 503**, `codigo: "sobrecarga"` e `Retry-After: 5`, antes de autenticar ou consultar Firestore/KMS.
- A fila de leitura de arquivos (`MAX_FILA_LEITURA = 2`) evita acumular uploads de até 10 MB em memória.

## 4. Teto de custo global diário
Além da cota individual por pessoa (`GURI_COTA_DIARIA`, coleção `cotas`, S17):
- `GURI_TETO_CUSTO_DIARIO` (padrão `20000` pontos/dia, coleção `tetos_custo/global_<dia>`): limita o total de operações pesadas de **todas** as pessoas somadas no dia.
- `GURI_TETO_COTACOES_DIARIO` (padrão `500` chamadas/dia, coleção `tetos_custo/cotacoes_<dia>`): protege o consumo da API externa (`brapi.dev`).
- Ao atingir qualquer teto, a API responde **HTTP 429**, `codigo: "teto_custo"`, `Retry-After: 3600` e registra evento `teto_custo_atingido` na auditoria.

## 5. Pendências que dependem de Marcelo ou acesso à nuvem
1. **Provisionar `guri-worker` no Cloud Run** com conta de serviço sem KMS/Firestore (`--ingress internal`) e integrar chamada autenticada em staging antes da produção.
2. **Ativar política de TTL no Firestore** para `expira_em` nas novas coleções `limites_taxa` e `tetos_custo` (assim como já documentado para `auditoria` e `cotas`).
3. **Orçamento e alertas 50/80/100 % no Google Cloud (V2-10)** e **testes de carga controlados em homologação (V2-31)**.
4. **Confirmar plano da `brapi.dev`** para calibrar `GURI_TETO_COTACOES_DIARIO` (no plano gratuito o limite mensal é 1.000 pedidos).
