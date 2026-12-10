# Investimento dos Guri

Projeto independente para gestão de investimentos. O Cloud Firestore é o banco de dados oficial, no projeto Firebase `investimento-dos-guri-a6cff`.

## Infraestrutura

- GitHub: código-fonte e versionamento (`main`).
- Firebase: Authentication e Cloud Firestore.
- Nenhum dado financeiro real deve ser registrado neste repositório.
- O modelo de dados e as permissões por usuário serão definidos antes de liberar o acesso ao banco.

## Configuração local

Instale o SDK com `npm install` e forneça a chave web do Firebase ao inicializar o módulo `src/firebase.js`, por meio da configuração do ambiente da futura aplicação. A chave web identifica o projeto; não substitui autenticação nem regras de segurança. Não versione arquivos `.env` nem credenciais administrativas.

As regras iniciais em `firestore.rules` negam acesso de clientes a todos os documentos. Para publicá-las, um administrador autenticado deve executar `npx firebase-tools deploy --only firestore:rules,firestore:indexes --project investimento-dos-guri-a6cff`.

A ativação de provedores de autenticação e o teste de conexão em produção dependem de acesso ao console Firebase.

## Publicação

Endereço principal: https://investimentodosguri.web.app/

O endereço anterior https://investimento-dos-guri-a6cff.web.app/ redireciona para o principal. Ambos pertencem ao mesmo projeto Firebase. A publicação na main atualiza o Hosting automaticamente; o workflow também verifica a página principal e o redirecionamento.
