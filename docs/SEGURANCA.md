# Segurança do Investimento dos Guri

O repositório é público. Por isso nenhuma proteção depende de esconder o código: tudo que é segredo fica no Google Cloud (chave no KMS, contas de serviço sem chave exportada) e toda decisão de acesso acontece na API.

## O que protegemos e de quem

| Ameaça | Defesa |
|---|---|
| Alguém de fora tenta ler o banco direto pelo SDK do Firebase | Regras do Firestore e do Storage negam tudo (`allow read, write: if false`). Só a conta de serviço da API acessa. |
| Alguém com conta Google qualquer entra no site | A API só responde a e-mails liberados (administradores definidos no servidor, ou convidados). O resto recebe 403. |
| Convite feito por engano vira acesso permanente | Cancelar o convite, remover a pessoa ou apagar a carteira tira o acesso que veio de convite quando ela fica sem carteira e sem convite pendente. Quem já tem carteira própria continua entrando; o administrador revoga em Carteira > Acessos. Acesso liberado pelo administrador nunca cai sozinho. |
| Robô ou script chamando a API | App Check com reCAPTCHA Enterprise obrigatório em produção; limite de requisições distribuído em duas camadas (memória + Firestore `limites_taxa`) por usuário e por IP, backpressure por concorrência (503) e tetos diários global e de cotações (`tetos_custo`). Detalhes em [WORKER_E_ABUSO.md](WORKER_E_ABUSO.md) (V2-07). |
| Sessão roubada ou esquecida aberta | Sessão só na aba (fecha a aba, sai); saída por inatividade em 20 minutos; token conferido com revogação a cada chamada. |
| Ação destrutiva com sessão antiga | Convidar, mudar papéis, remover pessoas, exportar e apagar carteira exigem login feito há até 10 minutos. A confirmação abre num diálogo e o Google abre no toque do botão, para Safari e celular não bloquearem a janela. |
| Um membro da família vê ou mexe no que não deve | Papéis por carteira: dono, editor, leitor. Quem não é membro recebe "carteira não encontrada", igual a uma carteira que não existe. |
| Vazamento do banco (backup, erro de configuração) | Registros cifrados com AES-256-GCM e chave de dados por carteira, guardada cifrada pelo Cloud KMS. O texto cifrado é amarrado ao caminho do documento: copiá-lo para outra carteira não funciona. |
| Apagar carteira e sobrar dado ou voltar em backup | A exclusão grava uma lápide sem dados financeiros em `exclusoes/{id}` (retenção de 15 semanas) e espelha a lápide no log de auditoria de 400 dias; em seguida apaga a DEK e as subcoleções (crypto-shredding). A API bloqueia qualquer carteira listada em `exclusoes` e o procedimento de restauração ([RESTAURACAO.md](RESTAURACAO.md)) reaplica as lápides antes de reabrir o banco (V2-06). As cópias de segurança continuam guardando o dado cifrado até vencerem (14 semanas); a tela de apagar avisa isso. |
| Arquivo malicioso no upload | Tipo decidido pelo conteúdo; limite de 10 MB; planilhas com macro recusadas; zip bomb barrada; XML lido com defusedxml; PDF com senha recusado; leitura em subprocesso isolado (`python -I`, ambiente limpo sem credenciais/KMS, bloqueio de imports KMS/Firestore e de rede/escrita, limite de CPU, memória, tempo e fila). O arquivo não é guardado ([WORKER_E_ABUSO.md](WORKER_E_ABUSO.md)). |
| Colunas sensíveis em planilhas de banco | Colunas de conta, agência, CPF e titular não são oferecidas no mapeamento e não entram no app. |
| XSS no site | Tela montada só com `textContent` (um teste reprova `innerHTML` com dados); CSP sem `unsafe-inline` nem `unsafe-eval` em scripts; `frame-ancestors 'none'`. |
| Injeção de fórmula ao abrir exportação no Excel | Células que começam com `=`, `+`, `-` ou `@` saem com apóstrofo. |
| Código malicioso entrando por dependência | Front sem dependências de npm; API com poucas dependências; pip-audit e CodeQL no CI; Dependabot semanal. |
| Imagem quebrada chegando à produção | O CI constrói a mesma imagem Docker da produção e roda um teste de fumaça dentro dela, sem rede: importa todos os módulos, confere código somente leitura e usuário sem root, lê um PDF de 60 páginas com o limite de memória e calcula uma carteira. |
| Chave de nuvem vazada do GitHub | Não existe chave: o GitHub Actions entra no Google Cloud por OIDC, e só a `main` deste repositório pode publicar. |
| Alguém usar a chave de criptografia por fora da API | O uso da chave no KMS fica registrado (leituras e escritas) e um alerta manda e-mail ao dono quando outra identidade que não a `guri-api` cifra ou decifra (S08). |
| Quem invadir a API apagar o rastro | Cada evento de auditoria também vira uma linha no registro do Cloud Run; o coletor `guri-auditoria` copia essas linhas e o uso da chave KMS para um bucket de registros de 400 dias. A conta da API não tem nenhum papel de registros, então não apaga nem altera a cópia (S29). |
| Dependência trocada na publicação | A imagem instala versões exatas conferidas por hash (`api/requirements-lock.txt`) sobre uma imagem base travada pelo digest; o CI testa com o mesmo Python e as mesmas versões (S27). Para mudar uma dependência, edite `api/requirements.txt` e rode `python scripts/travar_dependencias.py`. |
| Erro de configuração derrubando a proteção | A API não sobe em produção sem KMS, administradores e origens; App Check não pode ser desligado em produção; o modo de teste se recusa a rodar no Cloud Run. |
| Acesso administrativo sem segundo fator ou mistura de identidades na nuvem | `GURI_MFA_ADMIN=1` exige segundo fator (`totp`) nas rotas `admin=True` com auditoria em recusa; separação entre execução (`guri-api`), publicação (`guri-deployer`) e administração auditada em [IDENTIDADES_E_MFA.md](IDENTIDADES_E_MFA.md) e `scripts/auditar-google-cloud.sh` (V2-05). |

## Dados guardados

Inventário completo com bases legais propostas (não é parecer jurídico) em [INVENTARIO_DADOS_LGPD.md](INVENTARIO_DADOS_LGPD.md).

| Coleção | Conteúdo | Cifrado |
|---|---|---|
| `acessos/{indice_hmac}` | e-mails liberados e quem liberou (chave do documento é HMAC do e-mail, S30) | sim (AES-256-GCM com DEK de sistema) |
| `usuarios/{uid}` | e-mail, nome, `email_idx` (HMAC), último acesso e corte de sessão | e-mail e nome sim (S30); metadados técnicos não |
| `carteiras/{id}` | nome, membros e papéis, e-mails de membros e convites, DEK cifrada e `kms_versao` | e-mails e convites sim (S30); DEK cifrada pelo Cloud KMS |
| `carteiras/{id}/movimentacoes`, `proventos`, `aplicacoes`, `importacoes`, `ativos`, `planos` | dados financeiros e metadados de importação (nome do arquivo, hash, formato) | sim (só o mês e a referência da importação ficam em claro, para ordenar e desfazer) |
| `sistema/emails` | DEK cifrada do subsistema de e-mails e `kms_versao` | sim (Cloud KMS) |
| `exclusoes/{id}` | lápides anti-ressurreição (ID técnico da carteira apagada e data, sem dados financeiros ou e-mails) | não (apenas identificador opaco; retido 15 semanas, V2-06) |
| `cotas/{chave}` | contadores diários de cota de uso (S17) | não; apagados após 2 dias (TTL) |
| `auditoria` | quem fez o quê e quando, sem valores e com e-mails pseudonimizados | não; apagada após 2 anos (TTL) |

Firestore em São Paulo (`southamerica-east1`), com recuperação de 7 dias (PITR), proteção contra exclusão e backup semanal guardado por 14 semanas. Restauração ensaiada em 10/12/2026: passo a passo em [RESTAURACAO.md](RESTAURACAO.md). Para desfazer uma publicação (API ou site), veja [VOLTAR_VERSAO.md](VOLTAR_VERSAO.md).

## Rotina

- Rodar `bash scripts/auditar-google-cloud.sh ID-DO-PROJETO` de vez em quando.
- Ativar verificação em duas etapas nas contas Google da família.
- Revisar a lista de acessos e a atividade recente na aba Carteira.
- Restringir a chave de API do Firebase por domínio no console do Google Cloud (passo em IMPLANTACAO.md).

## Limites conhecidos

- O Firebase Auth aceita a criação de usuário por qualquer conta Google; a barreira é a API (403). Para bloquear já no login, dá para ativar o Identity Platform com função de bloqueio.
- O limite de requisições é compartilhado entre instâncias via `limites_taxa` no Firestore (com pré-filtro em memória); o isolamento completo contra RCE nativa no leitor de arquivos depende da futura implantação do serviço Cloud Run dedicado `guri-worker` sem acesso a KMS/Firestore ([WORKER_E_ABUSO.md](WORKER_E_ABUSO.md)).
- A publicação roda o teste de fumaça na própria imagem que vai para o Cloud Run, publica pelo digest, confere que é ela que está rodando e registra a proveniência no GitHub (`gh attestation verify oci://IMAGEM --repo marceloloiro100cm-netizen/Investimento-dos-Guri`). O Cloud Run não recusa sozinho uma imagem sem proveniência: isso exigiria o Binary Authorization (S28).
- Só o dono pode exportar os dados decifrados (o editor lança e importa, mas não leva a carteira inteira embora): o arquivo exportado fica sob responsabilidade de quem baixou.
