# Orientações para desenvolvimento

Aplicável a Codex, Claude, Gemini e demais colaboradores autorizados.

- Projeto Firebase: `investimento-dos-guri-a6cff`.
- Branch de publicação: `main`.
- Site principal: https://investimentodosguri.web.app/
- O endereço anterior investimento-dos-guri-a6cff.web.app redireciona para o principal (segundo site em `firebase.json`).
- O código fica no GitHub; dados de usuários ficam no Firestore, cifrados pela API.
- Nunca versionar dados financeiros reais, credenciais administrativas, tokens, `web/js/config.js` ou arquivos .env.
- Utilizar as credenciais já configuradas na integração. Não copiar segredos entre agentes.

## Arquitetura da V1

- `web/`: site estático (sem build), publicado no Firebase Hosting.
- `api/`: API Python (Starlette) no Cloud Run, serviço `guri-api` em `southamerica-east1`, atrás do rewrite `/api/**` do Hosting.
- Firestore fechado ao navegador (`firestore.rules` nega tudo); só a API lê e grava, com cifragem por carteira (Cloud KMS).
- Login Google + App Check (reCAPTCHA Enterprise). Acesso só por convite.

## Publicação

- `.github/workflows/publicar.yml` roda os testes e publica API, regras e site, autenticando por OIDC (login federado, sem chave guardada).
- A publicação só acontece quando a variável `GCP_PROJECT` existe no repositório. Antes disso, pushes na `main` apenas testam; o site no ar não muda.
- Preparação única do Google Cloud: `docs/IMPLANTACAO.md`.
- Conferir a conclusão dos workflows após cada publicação. Sucesso do Hosting não comprova sucesso da API, das regras ou do login.

## Testes

- `python -m pytest -q tests` (API, segurança, importadores, calculadoras, assessoria).
- `python tests/e2e_navegador.py` (Chromium headless, API real em modo de teste, Firebase falso).
- O CI (`ci.yml`) roda os dois, a imagem Docker com teste de fumaça, gitleaks e pip-audit.

A autorização de um agente depende de sua própria integração com GitHub/Google; este arquivo não concede permissões.
