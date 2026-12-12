# Runbook: Rollback Coordenado, Modo Manutenção e Exercício de Restauração (V2-09)

Procedimento operacional para o **Investimento dos Guri** (Firebase Hosting + Cloud Run + Firestore + Cloud KMS).

> **Regra da equipe:** o SRE propõe e documenta; **Marcelo** aprova qualquer execução na nuvem; o **Executor** executa. Em ensaios, usar **apenas homologação e dados sintéticos**. Nada de dado real em log.

---

## Runbook 1 — Modo manutenção (sem apagar dados)

### 1. Quando usar
- Antes de uma restauração de banco (`docs/RESTAURACAO.md`) ou migração incompatível.
- Durante um rollback coordenado quando houver incompatibilidade N/N-1 entre front, API e regras.
- Em incidente SEV-1 de banco/KMS para dar aviso claro à família sem risco de gravação parcial.

### 2. Quem decide e quem executa
SRE propõe; **Marcelo** aprova; **Executor** aplica no Cloud Run.

### 3. Pré-requisitos
- Projeto GCP (`investimento-dos-guri-a6cff` em produção ou projeto separado em homologação), região `southamerica-east1`, serviço `guri-api`.
- Mensagem curta (até 240 caracteres) e previsão opcional de retorno (até 60 caracteres).

### 4. Passos
1. Ligar o modo manutenção no Cloud Run (nenhum dado é alterado ou apagado):
   ```bash
   gcloud run services update guri-api --region southamerica-east1 \
     --update-env-vars '^|^GURI_MANUTENCAO=1|GURI_MANUTENCAO_MSG=Sistema em manutenção programada. Seus dados estão seguros; tente de novo em alguns minutos.|GURI_MANUTENCAO_ATE=15 minutos' \
     --quiet
   ```
   *Esperado:* nova revisão sobe em poucos segundos; todas as rotas de leitura/gravação da API passam a responder **HTTP 503** com `{"codigo":"manutencao"}` e cabeçalho `Retry-After: 300`, antes de tocar Firestore ou KMS.
2. Conferir o estado público:
   ```bash
   curl -fsS https://investimentodosguri.web.app/api/saude
   curl -fsS https://investimentodosguri.web.app/api/estado
   ```
   *Esperado:* `/api/saude` continua `{"ok":true}` (liveness não derruba a instância) e `/api/estado` devolve `{"manutencao":true,...}`. O navegador exibe a tela "Sistema em manutenção" com botão "Tentar de novo".

### 5. Verificação
- Testar `GET /api/eu`: retorna **503** com `codigo: "manutencao"`.
- Abrir o site no navegador: mostra tela clara de manutenção, sem erros genéricos e sem alterar nenhum registro.

### 6. Reversão (desligar modo manutenção)
```bash
gcloud run services update guri-api --region southamerica-east1 \
  --update-env-vars '^|^GURI_MANUTENCAO=0' --quiet
```
Conferir que `GET /api/estado` volta a `{"manutencao":false}` e `GET /api/eu` sem login volta a `401`.

### 7. Registro
Horário de início/fim (BRT), motivo, SHA em execução, quem aprovou, quem executou e confirmação de retorno.

---

## Runbook 2 — Rollback coordenado (front + API + regras juntos)

### 1. Quando usar
Uma publicação recente quebrou o site, a API ou as regras do Firestore, exigindo voltar **as três peças juntas** para o último estado estável conhecido.

### 2. Quem decide e quem executa
SRE gera o plano (dry-run); **Marcelo** aprova o plano; **Executor** executa os comandos.

### 3. Pré-requisitos
- Manifesto da versão boa anterior (`manifesto-staging.json` / V2-02) ou trio confirmado: SHA do commit, revisão/digest do Cloud Run e ID da versão do Firebase Hosting.
- Conferência de compatibilidade N/N-1: se a versão atual não for compatível com a versão alvo, o **modo manutenção é obrigatório**.

### 4. Passos
1. Gerar o plano validado (somente leitura, não executa nada):
   ```bash
   python3 scripts/plano_rollback.py \
     --projeto investimento-dos-guri-a6cff \
     --site investimentodosguri \
     --url-site https://investimentodosguri.web.app \
     --manifesto-alvo manifesto-anterior.json \
     --revisao-api guri-api-000XX-xxx \
     --versao-site ID_VERSAO_HOSTING \
     --formato md
   ```
   *Esperado:* roteiro ordenado sem erros de validação.
2. Apresentar o plano a Marcelo para aprovação explícita.
3. Após aprovação, o Executor executa os passos na ordem exata do plano:
   - (Se obrigatório/solicitado) ligar modo manutenção (`GURI_MANUTENCAO=1`);
   - voltar `firestore.rules` e `firestore.indexes.json` do SHA alvo;
   - voltar a API no Cloud Run (`update-traffic --to-revisions` ou deploy pelo `imagem_digest`);
   - voltar o site no Firebase Hosting (`hosting:clone <site>:@<versao> <site>:live`);
   - validar saúde e desligar modo manutenção (`GURI_MANUTENCAO=0`).
4. Abrir PR de `git revert <sha-ruim>` na `main` para alinhar o repositório e impedir que o próximo deploy sobrescreva o rollback rápido.

### 5. Verificação
- `GET /api/saude` = `200 {"ok":true}` e `GET /api/estado` = `200 {"manutencao":false}`.
- `GET /api/eu` sem login = `401`; `/` com cabeçalho `Content-Security-Policy`.
- Login com conta fictícia (homologação) ou conferência de Marcelo abre o painel e as contagens batem.

### 6. Reversão
Se o tráfego do Cloud Run foi fixado numa revisão antiga, após o PR de correção/revert entrar na `main`, devolver o tráfego à revisão mais recente (`gcloud run services update-traffic guri-api --region southamerica-east1 --to-latest`) com aprovação de Marcelo.

### 7. Registro
Horário (BRT), SHA/digest de origem e destino, tempo total (RTO medido), quem aprovou, quem executou e link do PR de `git revert`.

---

## Runbook 3 — Exercício periódico de restauração em base isolada e rollback

### 1. Quando usar
Trimestralmente (ou após mudança relevante em `firestore.rules`, cripto ou schema), sempre em **homologação** ou base isolada — nunca sobrescrevendo produção.

### 2. Quem decide e quem executa
SRE agenda a proposta; **Marcelo** autoriza cada ensaio; **Executor** executa.

### 3. Pré-requisitos
- Projeto de homologação com dados **sintéticos** (V2-02) ou autorização explícita de Marcelo para rodar `scripts/ensaio_restauracao.py` em clone isolado (`ensaio-restauracao`).
- Lembrete de privacidade (**V2-06**): restaurar um snapshot antigo pode trazer de volta carteiras apagadas na janela de PITR/backup; **nunca** restaurar sobre produção sem autorização específica e verificação de exclusões.

### 4. Passos
1. Ensaio de restore em base isolada (`docs/RESTAURACAO.md`): clonar para banco separado, conferir contagens e IDs sem ler conteúdo, e apagar o clone ao final.
2. Ensaio de modo manutenção + rollback coordenado em homologação (dados sintéticos), cronometrando o tempo ponta a ponta.

### 5. Verificação
- Contagens das coleções batem 100 % no clone e o clone foi apagado ao final.
- Tempo medido comparado aos alvos de RTO/RPO (`docs/SLO_RTO_RPO.md`).

### 6. Reversão
Se o ensaio de restore for interrompido antes do fim, desligar proteção contra exclusão **apenas no clone** (`ensaio-restauracao`) e apagá-lo.

### 7. Registro
| Data | Ambiente | Tipo (restore / rollback) | RTO medido | RPO verificado | Clone apagado? | Responsável / Aprovação |
|---|---|---|---|---|---|---|
| 2026-12-10 | produção (clone isolado) | restore PITR (relato `docs/RESTAURACAO.md`, não revalidado) | 563 s | PITR 1 h atrás | sim (relatado) | histórico do repo |
| *(próximo)* | homologação | rollback coordenado + manutenção | a medir | N/A | N/A | pendente aprovação Marcelo |
