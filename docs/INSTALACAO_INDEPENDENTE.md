# Instalação em projeto próprio

Na raiz de um checkout limpo, qualquer pessoa pode simular os destinos. A preparação, a publicação e o ensaio em nuvem são etapas futuras do Executor, com autorização específica de Marcelo. Use um repositório próprio e um projeto de ensaio dedicado, com dados fictícios.

## 1. Conferir os destinos offline

```sh
export PROJETO=projeto-ficticio REGIAO=us-central1 SITE=site-ficticio
python scripts/config_instalacao.py --projeto "$PROJETO" --regiao "$REGIAO" --site "$SITE"
python -m pytest -q tests/test_v2_33_instalacao.py
```

O JSON deve mostrar o site próprio, a região do serviço guri-api e o redirecionamento do site padrão para o principal. Escolhendo o próprio ID de projeto como site obtém-se uma única entrada. Escolha uma região disponível para todos os serviços e para o encaminhamento do Hosting. O projeto original conserva seus dois sites e São Paulo por padrão. A configuração renderizada preserva regras, índices e cabeçalhos. Use sempre projeto explícito em ferramentas locais, pois o alias versionado em .firebaserc corresponde à instalação original.

## 2. Preparar a instalação aprovada

1. No projeto próprio, confira faturamento, app Web, site principal e site padrão. Se usar um nome alternativo, o site precisa existir nesse projeto. Registre número e ID do projeto, região escolhida e nomes dos sites.
2. Siga as etapas Firebase de [Implantação](IMPLANTACAO.md) com seus próprios domínios. Obtenha os identificadores públicos do app Web e do reCAPTCHA Enterprise. Use o modelo web/js/config.example.js para conferir os campos. A publicação gera o arquivo local de configuração.
3. Ao preparar o Cloud Shell, use o checkout do repositório próprio e informe REGIAO, SITE, REPO_GITHUB, REPO_GITHUB_ID e REPO_OWNER_ID da instalação. O argumento posicional de scripts/preparar-google-cloud.sh é o ID de projeto. O script de preparação provisiona recursos e exige aprovação. Confira Firestore, chave KMS, repositório de imagens, serviço Cloud Run e identidades pelo roteiro de implantação antes de habilitar a publicação.
4. Configure no repositório próprio as variáveis da tabela de implantação, incluindo GCP_PROJECT, GCP_REGION e FIREBASE_HOSTING_SITE. Use os valores públicos de app, origens e identidade federada do projeto próprio. Confira também o pré-requisito do workflow para a referência guri-brapi-token:latest no projeto de destino com o responsável pelas credenciais. Registre a aprovação do ambiente producao. Para esta instalação, mantenha o fluxo separado de homologação desativado até configurar e revisar seus destinos de forma independente.
5. Na primeira publicação aprovada, confira o digest da imagem, o encaminhamento /api/**, a resposta 200 de /api/saude e 401 de /api/eu sem sessão. Entre com uma conta de teste autorizada e crie uma carteira fictícia. Se houver alias, confira se uma rota preserva seu caminho no redirecionamento. Em caso de divergência, interrompa a abertura e siga [rollback](RUNBOOK_ROLLBACK_MANUTENCAO.md).

## 3. Restaurar um backup de ensaio em base isolada

1. No projeto de ensaio, prepare exclusivamente registros fictícios com IDs conhecidos. Registre coleções, caminhos e contagens no instante do backup e o horário UTC. Confirme que o backup agendado está pronto e que a versão da chave usada para cifrar a amostra continua disponível.
2. No Firestore do projeto próprio, selecione o backup pela origem, localização e horário. Na ação de restaurar, indique um ID de banco **novo** (por exemplo, ensaio-restauro-01) no projeto de ensaio. Confira o destino e a estimativa de custo antes da execução autorizada. Mantenha a aplicação apontada para seu banco habitual.
3. Aguarde o fim da operação. No banco novo, compare contagens por coleção, IDs e caminhos da amostra com o inventário do mesmo instante. Confira índices, regras e políticas de expiração separadamente. Use a chave do ensaio para verificar a leitura de uma amostra cifrada no caminho original. Verifique as exclusões registradas desde o backup conforme o [procedimento de restauração](RESTAURACAO.md), antes de liberar qualquer acesso.
4. Caso haja divergência, mantenha o banco restaurado isolado. Registre projeto, IDs dos bancos, backup, horário UTC, duração, executor, contagens e resultado. A destinação posterior da cópia requer decisão de Marcelo. O teste local verifica cópia e isolamento com dois repositórios em memória. Compatibilidade do serviço gerenciado e tempo real de recuperação dependem do ensaio autorizado.

[Backups e restauração do Firestore](https://cloud.google.com/firestore/docs/backups)
