# Capacidade de leitura da API

Use este ensaio ao alterar a API ou antes de propor uma nova onda de usuários. Com o ambiente Python de testes do projeto, rode na raiz:

```sh
python scripts/carga_local.py --leituras 100 --clientes 1 5 10
```

Cada onda começa com banco vazio em memória, chave local e uma conta administrativa fictícia. Uma leitura autenticada de aquecimento prepara a sessão. Depois, 1, 5 ou 10 clientes concorrentes repetem GET /api/eu até completar 100 leituras por onda. O cliente chama a aplicação diretamente, sem servidor, rede ou endereço de destino. O limitador local permite 1.000 leituras por minuto neste ensaio.

| Critério proposto para cada onda | Meta |
|---|---|
| Tempo abaixo do qual terminam 95% das leituras (p95) | até 1.500 ms |
| Tempo abaixo do qual terminam 99% das leituras (p99) | até 2.500 ms |
| Capacidade de leitura com sucesso, após aquecimento | pelo menos 10 leituras/s |
| Respostas diferentes de HTTP 200 | zero |

O JSON traz os percentis pelo posto mais próximo superior e o número de sucessos dividido pelo tempo total da onda. A latência começa quando o cliente inicia a requisição. A vazão inclui o início e o encerramento dos trabalhadores. A saída é 0 se todas as ondas cumprem as metas e 1 se alguma falha. Para comparar versões, use a mesma máquina e carga, registre CPU, versão Python, SHA e três execuções. Guarde cada resultado, inclusive o pior.

O ensaio cobre acesso repetido a uma sessão aquecida. Abertura de instância, rede, KMS e Firestore remotos e distribuição entre usuários exigem medição separada em homologação autorizada. Em caso de regressão, identifique a primeira onda que falhou e repita a versão anterior com os mesmos parâmetros antes de ampliar o acesso. Marcelo decide a abertura com os resultados e o [objetivo operacional de latência](SLO_RTO_RPO.md).
