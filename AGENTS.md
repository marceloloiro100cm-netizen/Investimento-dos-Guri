# Orientações para desenvolvimento

Aplicável a Codex, Claude, Gemini e demais colaboradores autorizados.

- Projeto Firebase: `investimento-dos-guri-a6cff`.
- Branch de publicação: `main`.
- Site principal: https://investimentodosguri.web.app/
- O endereço anterior investimento-dos-guri-a6cff.web.app redireciona para o principal.
- O código fica no GitHub; dados de usuários ficam no Firebase.
- Nunca versionar dados financeiros reais, credenciais administrativas, tokens ou arquivos .env.
- Utilizar as credenciais já configuradas na integração. Não copiar segredos entre agentes.
- A aplicação V1 ainda será fornecida pelo proprietário. Não inventar suas funcionalidades.
- Atualmente o Hosting publica a pasta `public`, sem etapa de build. Se a V1 precisar de compilação, configurar instalação, build e diretório de saída no workflow e no firebase.json antes de publicar.
- As regras iniciais negam todo acesso de clientes ao Firestore. Quando o modelo de dados da V1 estiver definido, implementar isolamento por usuário autenticado e testar acesso permitido, acesso de outro usuário e acesso anônimo antes de abrir o banco.
- Alterações na main publicam o site automaticamente. Alterações nas regras, índices ou configuração Firebase também acionam o workflow do Firestore.
- Conferir a conclusão dos workflows após cada publicação. Sucesso do Hosting não comprova sucesso das regras ou do login.
- A autorização de um agente depende de sua própria integração com GitHub/Google; este arquivo não concede permissões.
