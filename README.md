[🇧🇷 Português](README.pt-BR.md) | [🇺🇸 English](README.md)

# Investimento dos Guri

**Track your Brazilian investments in one private place: import B3 and bank statements, see average cost, monthly income tax (IR), DARFs, dividends, and net fixed income — without your portfolio data ever living in the Git repository.**

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python 3.13](https://img.shields.io/badge/Python-3.13-blue)
![Firebase Hosting](https://img.shields.io/badge/Firebase-Hosting-orange)
![Cloud Run](https://img.shields.io/badge/Cloud%20Run-Starlette-blueviolet)
![Status](https://img.shields.io/badge/V2%20packages-35%2F35-green)

**Live:** https://investimentodosguri.web.app

> Educational and informational tool. It calculates and presents information for your own decision; it is **not investment advice or a recommendation**.

## What it does

- **Imports** B3 statements, brokerage notes, and bank spreadsheets (see [docs/IMPORTACAO.md](docs/IMPORTACAO.md), in Portuguese)
- **Tracks** average cost, dividends and other proceeds, and net fixed-income returns
- **Calculates** monthly IR assessment and DARF preparation, plus standalone calculators (IRPF 2026, PGBL vs VGBL, financing, goals)
- **Advisory tab:** suggests how to split an amount by horizon and profile, asks questions like a broker (monthly allowance, desired salary, IR exemption), shows how the portfolio would have performed over the last 12 months, and lets you adjust asset class by asset class and product by product with instant feedback. See [docs/ASSESSORIA.md](docs/ASSESSORIA.md) (Portuguese)

## V2 highlights (35/35 packages)

- Risk and guarantees engine validated against 30 oracle vectors: corrected drawdown/volatility, stress scenarios, and FGC coverage grouped by conglomerate with the global 4-year cap (unconfirmed items are flagged as such)
- Expanded wealth view and optional local educational AI (first slice; no external LLM)
- Security, privacy, LGPD inventory, incident runbooks, rollback/maintenance procedures, staging, and cost-budget documentation under `docs/`
- Extensive test suite: API, security, importers, calculators, advisory scenarios, Docker image smoke test, and headless-browser end-to-end

## Architecture

```
browser ──(Google login + App Check)──> Firebase Hosting ──/api/**──> Cloud Run (Starlette API)
                                                                      │
                                   Firestore (closed to the browser) <┤
                                   Cloud KMS (master key)            <┘
```

- The browser never talks to the database directly: Firestore rules deny everything, and only the API (with its own service account) reads and writes.
- Each portfolio has its own data key, stored encrypted with Cloud KMS. Movements, proceeds, applications, and import metadata are stored encrypted (AES-256-GCM).
- Access is invite-only: an administrator allows emails; a portfolio owner invites family members as owner, editor, or reader.

Details: [docs/SEGURANCA.md](docs/SEGURANCA.md) (Portuguese). Official stack: **Firebase Hosting + Cloud Run (Starlette) + Firestore/Cloud KMS**. No Vercel, no Supabase.

## Quickstart (run the tests locally)

```bash
git clone https://github.com/marceloloiro100cm-netizen/Investimento-dos-Guri.git
cd Investimento-dos-Guri
python3 -m pip install --no-deps --require-hashes -r api/requirements-lock.txt
python3 -m pip install pytest && python3 -m pytest -q tests
```

Python 3.13 recommended (the lockfile in `api/requirements-lock.txt` was generated for it, per the current README). Browser test (headless Chromium, real API in test mode, fake Firebase, nothing leaves your machine):

```bash
python3 -m pip install playwright && python3 -m playwright install chromium
python3 tests/e2e_navegador.py
```

CI also builds the API Docker image and runs `tests/fumaca_imagem.py` inside it.

## Deploy

One-time step-by-step guide: [docs/IMPLANTACAO.md](docs/IMPLANTACAO.md) (Portuguese). After that, every push to `main` tests and deploys automatically via GitHub Actions with federated login (no stored keys).

## Repository map

| Path | What it is |
|---|---|
| `web/` | Static site (HTML, CSS, dependency-free JavaScript) |
| `api/` | Starlette API: auth, permissions, encryption, importers, calculators |
| `api/calculos/` | Calculators from the Consultor de Investimentos skill (same tested base) |
| `tests/` | API, security, importer, calculator, advisory-scenario, image-smoke, and browser tests |
| `scripts/` | Google Cloud preparation and audit scripts |
| `docs/` | Security, deployment, import formats, advisory, runbooks |
| `oraculos/` | Reference vectors for risk/guarantee calculations (V2-23) |

## Security and privacy

Portfolio data never lives in this repository. Secrets are blocked by `.gitignore` (`.env*`, `*-sa.json`, `*.pem`, `*.key`, personal exports). See [SECURITY.md](SECURITY.md) and [docs/INVENTARIO_DADOS_LGPD.md](docs/INVENTARIO_DADOS_LGPD.md) (Portuguese).

## Disclaimer

Information and calculation for the user's own decision, not investment advice. Tax rules follow the reference date stated in `api/calculos/` and must be reviewed whenever the law changes.

## License

MIT code (see [LICENSE](LICENSE)): copy, change, and reuse while keeping the attribution notice. The license covers the code; portfolio data never belongs in the repository.
