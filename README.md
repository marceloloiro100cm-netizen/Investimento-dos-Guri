# Investimento dos Guri

App web da família para acompanhar investimentos de pessoa física no Brasil: importa extratos da B3, notas de corretagem e planilhas de bancos, calcula preço médio, apuração mensal de IR e DARFs, agenda de proventos, renda fixa líquida e traz as calculadoras do projeto (IRPF 2026, PGBL x VGBL, financiamento, metas).

A aba **Assessoria** sugere como dividir um valor pelo prazo e perfil, pergunta como um corretor (mesada, salário desejado, isenção de IR), mostra como a carteira teria ido nos últimos 12 meses e deixa você ajustar classe por classe e produto por produto, vendo na hora o efeito. Veja [docs/ASSESSORIA.md](docs/ASSESSORIA.md).

Mesmo desenho do Scriptorium: site estático no **Firebase Hosting**, API em Python no **Cloud Run**, dados no **Firestore**, publicação por **GitHub Actions** com login federado (sem chave guardada).

**No ar:** https://investimentodosguri.web.app (projeto Firebase `investimento-dos-guri-a6cff`).

## Como funciona

```
navegador ──(login Google + App Check)──> Firebase Hosting ──/api/**──> Cloud Run (API)
                                                                          │
                                         Firestore (fechado ao navegador) <┤
                                         Cloud KMS (chave mestra)        <┘
```

- O navegador nunca fala com o banco: as regras do Firestore negam tudo, e só a API (com conta de serviço própria) lê e grava.
- Cada carteira tem uma chave de dados própria, guardada cifrada pelo Cloud KMS. Movimentações, proventos, aplicações e metadados das importações são gravados cifrados (AES-256-GCM).
- Acesso só por convite: o administrador libera e-mails; o dono de uma carteira convida a família com papel de dono, editor ou leitor.

Detalhes em [docs/SEGURANCA.md](docs/SEGURANCA.md).

## Pastas

| Pasta | O que tem |
|---|---|
| `web/` | Site (HTML, CSS e JavaScript sem dependências de npm) |
| `api/` | API Starlette: autenticação, permissões, cifragem, importadores e calculadoras |
| `api/calculos/` | Calculadoras da skill Consultor de Investimentos (mesma base testada) |
| `tests/` | Testes de API, segurança, importadores, calculadoras, cenários da assessoria, fumaça da imagem e navegador |
| `scripts/` | Preparação e auditoria do Google Cloud |
| `docs/` | Segurança, implantação, formatos de importação e assessoria |

## Rodar os testes

```bash
python3 -m pip install --no-deps --require-hashes -r api/requirements-lock.txt  # Linux, Python 3.13
python3 -m pip install pytest
python3 -m pytest -q tests
```

Teste no navegador (Chromium headless, API real em modo de teste, Firebase falso, nada sai da máquina):

```bash
python3 -m pip install playwright && python3 -m playwright install chromium
python3 tests/e2e_navegador.py
```

O CI também constrói a imagem Docker da API e roda `tests/fumaca_imagem.py` dentro dela.

## Publicar

Passo a passo único em [docs/IMPLANTACAO.md](docs/IMPLANTACAO.md). Depois disso, todo push na `main` testa e publica sozinho.

## Formatos de importação

Veja [docs/IMPORTACAO.md](docs/IMPORTACAO.md).

## Aviso

Informação e cálculo para a decisão de quem usa, não recomendação de investimento. As regras tributárias seguem a data de referência indicada em `api/calculos/` e precisam ser revistas quando a lei mudar.

## Licença

Código sob a licença MIT (veja [LICENSE](LICENSE)): pode ser copiado, alterado e reutilizado, mantendo o aviso de autoria. A licença vale para o código; dados de carteira nunca ficam no repositório.
