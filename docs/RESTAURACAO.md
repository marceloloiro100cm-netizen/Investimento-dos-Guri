# Restaurar o banco

O Firestore de produção (`(default)`, em `southamerica-east1`) tem três proteções:

- **Recuperação de 7 dias (PITR):** volta a qualquer minuto dos últimos 7 dias.
- **Backup semanal:** aos domingos, guardado por 14 semanas.
- **Proteção contra exclusão:** o banco não pode ser apagado sem antes desligá-la.

Os registros continuam cifrados no backup. Para ler, a API precisa da mesma chave no Cloud KMS, e cada registro está amarrado ao caminho do documento. Por isso a restauração deve manter os mesmos caminhos.

## Ensaio (não toca na produção)

Feito em 10/12/2026: clone do estado de 19:50 UTC num banco separado, em 563 s. As contagens das 10 coleções bateram com a produção naquele minuto. O clone foi apagado no fim.

No Cloud Shell, logado como dono do projeto:

```bash
TOKEN=$(gcloud auth print-access-token) python3 scripts/ensaio_restauracao.py ID-DO-PROJETO
```

O script faz, nesta ordem:

1. Clona a produção de 1 hora atrás para o banco `ensaio-restauracao`.
2. Conta os documentos de cada coleção nos dois bancos, no mesmo instante, sem ler o conteúdo.
3. Apaga o clone. O clone herda a proteção contra exclusão, e o script a desliga só nele antes de apagar.

O clone guarda uma cópia dos dados enquanto existe. Se o script for interrompido, apague o banco `ensaio-restauracao` no console do Firestore.

## Recuperação de verdade

O Firestore não restaura por cima de um banco existente. O caminho é este:

1. **Criar um banco novo** com o estado bom:
   - de até 7 dias atrás: clone, como no ensaio, com o horário de antes do problema;
   - mais antigo: restaure um backup semanal com `gcloud firestore databases restore --source-backup=... --destination-database=restauro`.
2. **Exportar** o banco novo para um bucket: `gcloud firestore export gs://BUCKET/restauro --database=restauro`.
3. **Importar** no `(default)`: `gcloud firestore import gs://BUCKET/restauro --database='(default)'`.

   A importação sobrescreve os documentos com o mesmo caminho e não apaga os que foram criados depois. Avise a família antes e, se for o caso, pare a API (`gcloud run services update guri-api --region southamerica-east1 --max-instances 0`) enquanto importa.
4. **Reaplicar exclusões anti-ressurreição (V2-06) antes de reabrir o app:**
   - Exporte os eventos `carteira_apagada` do bucket de auditoria de 400 dias (NDJSON) e, se ainda acessível, a coleção `exclusoes` de antes do incidente.
   - Simule primeiro (padrão seguro): `python3 scripts/reaplicar_exclusoes.py --logs-auditoria auditoria.ndjson`.
   - Com autorização explícita, aplique sobre o banco restaurado: `python3 scripts/reaplicar_exclusoes.py --logs-auditoria auditoria.ndjson --aplicar --projeto ID-DO-PROJETO`.
   - Isso garante que nenhuma carteira apagada entre a data do backup e o presente ressuscite.
5. **Conferir no app** e apagar o banco `restauro` e o export.

Os passos 2 e 3 não foram ensaiados. O ensaio provou que o estado do passado volta inteiro num banco separado.
