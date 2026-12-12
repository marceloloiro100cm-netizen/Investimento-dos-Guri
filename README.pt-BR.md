[🇧🇷 Português](README.pt-BR.md) | [🇺🇸 English](README.md)

# Investimento dos Guri

**Acompanhe seus investimentos no Brasil em um só lugar privado: importe extratos da B3 e de bancos, veja preço médio, IR mensal e DARFs, proventos e renda fixa líquida, sem os dados da carteira morarem no repositório Git.**

![Licença: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python 3.13](https://img.shields.io/badge/Python-3.13-blue)
![Firebase Hosting](https://img.shields.io/badge/Firebase-Hosting-orange)
![Cloud Run](https://img.shields.io/badge/Cloud%20Run-Starlette-blueviolet)
![Status](https://img.shields.io/badge/Pacotes%20V2-35%2F35-green)

**No ar:** https://investimentodosguri.web.app

> Ferramenta educacional e informativa. Calcula e apresenta informações para a sua decisão; **não é recomendação nem consultoria de investimento**.

## O que faz

- **Importa** extratos da B3, notas de corretagem e planilhas de bancos (veja [docs/IMPORTACAO.md](docs/IMPORTACAO.md))
- **Acompanha** preço médio, proventos e retorno líquido de renda fixa
- **Calcula** apuração mensal de IR e preparação de DARFs, além das calculadoras avulsas (IRPF 2026, PGBL x VGBL, financiamento, metas)
- **Aba Assessoria:** sugere como dividir um valor pelo prazo e perfil, pergunta como um corretor (mesada, salário desejado, isenção de IR), mostra como a carteira teria ido nos últimos 12 meses e deixa você ajustar classe por classe e produto por produto, vendo na hora o efeito. Veja [docs/ASSESSORIA.md](docs/ASSESSORIA.md)

## Destaques do V2 (35/35 pacotes)

- Motor de risco e garantias validado contra 30 vetores-oráculo: drawdown/volatilidade corrigidos, cenários de estresse e cobertura FGC agrupada por conglomerado com o teto global de 4 anos (itens não confirmados são sinalizados)
- Visão de patrimônio ampliada e IA educativa local opcional (1ª fatia; sem LLM externo)
- Documentação de segurança, privacidade, inventário LGPD, runbooks de incidente, rollback/manutenção, staging e orçamento de custos em `docs/`
- Suíte ampla de testes: API, segurança, importadores, calculadoras, cenários da assessoria, fumaça da imagem Docker e ponta a ponta no navegador (headless)

## Arquitetura

```
navegador ──(login Google + App Check)──> Firebase Hosting ──/api/**──> Cloud Run (API Starlette)
                                                                      │
                                   Firestore (fechado ao navegador) <┤
                                   Cloud KMS (chave mestra)        <┘
```

- O navegador nunca fala com o banco: as regras do Firestore negam tudo, e só a API (com conta de serviço própria) lê e grava.
- Cada carteira tem uma chave de dados própria, guardada cifrada pelo Cloud KMS. Movimentações, proventos, aplicações e metadados das importações são gravados cifrados (AES-256-GCM).
- Acesso só por convite: o administrador libera e-mails; o dono de uma carteira convida a família com papel de dono, editor ou leitor.

Detalhes em [docs/SEGURANCA.md](docs/SEGURANCA.md). Stack oficial: **Firebase Hosting + Cloud Run (Starlette) + Firestore/Cloud KMS**. Sem Vercel, sem Supabase.

## Quickstart (rodar os testes localmente)

```bash
git clone https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri.git
cd Investimento-dos-Guri
python3 -m pip install --no-deps --require-hashes -r api/requirements-lock.txt
python3 -m pip install pytest && python3 -m pytest -q tests
```

Python 3.13 recomendado (o lockfile em `api/requirements-lock.txt` foi gerado para ele, conforme o README atual). Teste no navegador (Chromium headless, API real em modo de teste, Firebase falso, nada sai da máquina):

```bash
python3 -m pip install playwright && python3 -m playwright install chromium
python3 tests/e2e_navegador.py
```

O CI também constrói a imagem Docker da API e roda `tests/fumaca_imagem.py` dentro dela.

## Publicar

Passo a passo único em [docs/IMPLANTACAO.md](docs/IMPLANTACAO.md). Depois disso, todo push na `main` testa e publica sozinho via GitHub Actions com login federado (sem chave guardada).

## Mapa do repositório

| Pasta | O que tem |
|---|---|
| `web/` | Site estático (HTML, CSS e JavaScript sem dependências de npm) |
| `api/` | API Starlette: autenticação, permissões, cifragem, importadores e calculadoras |
| `api/calculos/` | Calculadoras da skill Consultor de Investimentos (mesma base testada) |
| `tests/` | Testes de API, segurança, importadores, calculadoras, cenários da assessoria, fumaça da imagem e navegador |
| `scripts/` | Preparação e auditoria do Google Cloud |
| `docs/` | Segurança, implantação, formatos de importação, assessoria e runbooks |
| `oraculos/` | Vetores de referência dos cálculos de risco e garantias (V2-23) |

## Segurança e privacidade

Dados de carteira nunca ficam neste repositório. Segredos são bloqueados pelo `.gitignore` (`.env*`, `*-sa.json`, `*.pem`, `*.key`, exportações pessoais). Veja [SECURITY.md](SECURITY.md) e [docs/INVENTARIO_DADOS_LGPD.md](docs/INVENTARIO_DADOS_LGPD.md).

## Aviso

Informação e cálculo para a decisão de quem usa, não recomendação de investimento. As regras tributárias seguem a data de referência indicada em `api/calculos/` e precisam ser revistas quando a lei mudar.

## Licença

Código sob a licença MIT (veja [LICENSE](LICENSE)): pode ser copiado, alterado e reutilizado, mantendo o aviso de autoria. A licença vale para o código; dados de carteira nunca ficam no repositório.
