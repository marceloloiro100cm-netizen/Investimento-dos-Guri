# Contrato HTTP da API (estado atual)

> V2-03, 1ª fatia. Documenta o que a API **já faz** em `api/main.py`, `api/esquemas.py` e `api/config.py`
> (base `9c52d26`). Não muda comportamento. Se código e documento divergirem, vale o código: abra um PR
> corrigindo este arquivo.

## 1. Regras gerais

| Tema | Regra atual |
|---|---|
| Prefixo | Tudo em `/api/...`. Rota desconhecida em `/api/` responde 404 `{"erro":"rota inexistente"}`. |
| Autenticação | Todas as rotas, exceto `GET /api/saude` e `GET /api/estado`, exigem login Google (`Authorization: Bearer <token>`), App Check (`X-Firebase-AppCheck`) e acesso liberado na lista da família. |
| Reautenticação | Rotas marcadas "reaut." exigem login recente (padrão 600 s). Sem isso: 401 com `codigo: "reautenticar"`. |
| Papéis na carteira | `leitor` (ver), `editor` (importar e lançar), `dono` (gerenciar, convidar, exportar, apagar). Sem acesso ou carteira inexistente dão a mesma resposta (403). |
| Corpo JSON | `Content-Type: application/json`, objeto JSON, até 12 MB. Campos desconhecidos são recusados (422). |
| Origem | Em métodos que não são GET/HEAD, se houver `Origin`, ele precisa estar na lista permitida. |
| Limites | Por IP e por usuário, `limite_req_min` (padrão 120/min) com pesos por rota ("custo"). Rotas com custo > 1 também entram na cota diária (`cota_diaria`, padrão 2000 pontos). Estouro: 429. |
| Cabeçalhos de resposta | `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, CSP, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin`. |

## 2. Erros

Corpo padrão: `{"erro": "<mensagem>"}`.

| Status | Quando | Corpo extra |
|---|---|---|
| 400 | Corpo inválido ou arquivo recusado | — |
| 401 | Sem login válido ou App Check ausente | `"codigo": "login"`; ou `"reautenticar"` quando falta login recente |
| 403 | Sem permissão na carteira, não é admin, ou opt-in de IA educativa desligado | `"codigo": "ia_opt_in_requerido"` quando a IA educativa está desligada |
| 404 | Recurso ou rota inexistente | — |
| 422 | Dados fora do esquema | `"detalhes": [{"campo", "msg"}]` (até 20); erros de regra (`ValueError`) vêm só com `erro` (até 200 caracteres) |
| 429 | Limite de requisições ou cota diária | — |
| 503 | Modo manutenção ou IA educativa desativada | `codigo: manutencao` (`Retry-After: 300`); ou `codigo: ia_desativada` |
| 500 | Falha ao abrir dados cifrados: `"não foi possível abrir os dados da carteira"`; demais: `"erro interno"` | — |

## 3. Unidades e formatos

| Campo | Unidade |
|---|---|
| `taxa_aa` (esquemas de registros e carteira) | decimal ao ano (`0.12` = 12% a.a.) |
| Calculadoras (`/api/calculadoras/...`) | taxas em **porcentagem** na entrada (ex.: `cdi_aa: 14.9`); a API converte para decimal internamente |
| `pct_cdi` | porcentagem do CDI (`100` = 100%) |
| Valores em dinheiro | reais (BRL), número decimal (float) |
| `qtd` | até 1e9; `preco` até 1e7 |
| Datas | ISO `AAAA-MM-DD`; `mes` das DARFs: `AAAA-MM` |
| Ticker | `^[A-Z]{4}\d{1,2}$` em registros; em `/api/cotacoes`, `[A-Z0-9]{4,12}`, de 1 a 60 por chamada |
| Metas (`alvos`) | porcentagens que somam 100 |
| Limites por importação | movimentações e proventos 50.000; aplicações 5.000; classes 2.000 |
| Tipos | movimentação `C/V/B/D/G`; provento `dividendo, jcp, rendimento_fii, cupom, amortizacao, restituicao_capital, vencimento`; aplicação `pos, pre, ipca` |

## 4. Rotas

`{cid}` = id da carteira. Todas exigem o papel mínimo indicado na carteira (ler / editar / gerenciar), salvo quando a coluna diz outra coisa.

### Sessão, perfil e saúde

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/saude` | Pública. |
| GET | `/api/estado` | Pública. Estado e mensagem do modo manutenção. |
| GET | `/api/saude/pronto` | Só admin e App Check, com MFA quando exigido. Verifica Firestore e KMS e retorna 503 se indisponíveis, sem detalhes internos. Em manutenção, retorna 503 com `codigo: manutencao` sem consultar as dependências. |
| POST | `/api/sessao/sair` | Encerra a sessão. |
| GET | `/api/eu` | Dados do usuário logado. |

### Carteiras e membros

| Método | Caminho | Observação |
|---|---|---|
| POST | `/api/carteiras` | Cria. Resposta 201. |
| GET, PATCH | `/api/carteiras/{cid}` | Ler / alterar. |
| POST | `/api/carteiras/{cid}/apagar` | Reaut. Dono. |
| GET | `/api/carteiras/{cid}/membros` | Lista membros. |
| POST | `/api/carteiras/{cid}/convites` | Reaut. Dono. 201. |
| POST | `/api/carteiras/{cid}/convites/cancelar` | Reaut. Dono. |
| PATCH, DELETE | `/api/carteiras/{cid}/membros/{uid}` | Reaut. Dono. A carteira nunca fica sem dono. |

### Importações e registros

| Método | Caminho | Observação |
|---|---|---|
| POST | `/api/carteiras/{cid}/importacoes/analisar` | Custo 5. Corpo binário até `max_upload_bytes` (10 MB); cabeçalho opcional `x-guri-mapa` (até 4000 caracteres). |
| POST | `/api/carteiras/{cid}/importacoes` | Custo 5. 201. |
| GET | `/api/carteiras/{cid}/importacoes` | Lista. |
| DELETE | `/api/carteiras/{cid}/importacoes/{iid}` | Desfaz uma importação. |
| GET, POST | `/api/carteiras/{cid}/registros/{colecao}` | `colecao` ∈ `movimentacoes, proventos, aplicacoes, planos`. POST responde 201. |
| PATCH, DELETE | `/api/carteiras/{cid}/registros/{colecao}/{rid}` | Corrige / apaga um registro. |

### Ativos, metas, saldos e DARFs

| Método | Caminho | Observação |
|---|---|---|
| GET, PUT | `/api/carteiras/{cid}/ativos` | Cadastro de ativos. |
| GET, PUT | `/api/carteiras/{cid}/instrumentos` | V2-11: livro canônico por ativo (ticker atual, histórico, titular fiscal). |
| POST | `/api/carteiras/{cid}/proventos/confirmar` | Custo 3. |
| PUT | `/api/carteiras/{cid}/metas` | Alvos em %, somam 100. |
| POST | `/api/carteiras/{cid}/rebalancear` | Custo 3. |
| PUT | `/api/carteiras/{cid}/saldos` | Saldos informados. |
| PUT, DELETE | `/api/carteiras/{cid}/darfs/{mes}` | `mes` = `AAAA-MM`. |

### Painel, cotações, exportação e auditoria

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/carteiras/{cid}/painel` | Custo 3. |
| GET | `/api/carteiras/{cid}/retornos` | Ler. Custo 3. Retornos XIRR e TWR. |
| GET | `/api/carteiras/{cid}/risco-garantias` | Ler. Custo 2. Drawdown máximo, volatilidade anualizada, estresse sintético e garantia ordinária FGC por conglomerado (V2-23). |
| GET | `/api/carteiras/{cid}/ativos/{ticker}` | Ler. Custo 2. Detalhes do ativo. |
| GET | `/api/cotacoes?tickers=A,B` | Custo 2. 1 a 60 tickers. |
| GET | `/api/carteiras/{cid}/exportar?formato=json\|csv` | Reaut. Custo 5. Só dono. Resposta como anexo (`Content-Disposition: attachment`). |
| GET | `/api/carteiras/{cid}/auditoria` | Só dono. Últimos 100 eventos. |

### Calculadoras e assessoria

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/calculadoras` | Catálogo (nome, título, campos, padrões). |
| POST | `/api/calculadoras/{nome}` | `nome` ∈ `renda_fixa, equivalencia, aportes, meta, irpf_mensal, pgbl_vgbl, previdencia, financiamento, independencia, reserva`. Nome fora da lista: 404. |
| POST | `/api/calculadoras/{nome}/memoria` | Memória de cálculo: entradas, premissas com fonte, método, versão e resultado. |
| POST | `/api/assessoria/sugerir` | Custo 2. |
| POST | `/api/assessoria/avaliar` | — |

### Fiscal: vigências e calendário (V2-15)

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/fiscal/vigencias` | V2-15: catálogo fiscal PROVISÓRIO. Parâmetros opcionais: `data_fato` (`AAAA-MM-DD`) e `ano` (`AAAA`). Campos: `versao`, `status_homologacao`, `aviso`, `data_fato`, `regras`, `calendario` (`ano`, `feriados`, `vencimentos_darf` por `AAAA-MM`). |

### Administração de acessos (admin)

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/acessos` | Só admin (`GURI_ADMINS`). |
| POST | `/api/acessos` | Só admin. Reaut. 201. |
| POST | `/api/acessos/revogar` | Só admin. Reaut. |

### Fiscal

| Método | Caminho | Observação |
|---|---|---|
| POST | `/api/carteiras/{cid}/fiscal/relatorio-anual` | V2-21: corpo `{"ano": AAAA}`; custo 3. Selo PROVISÓRIO; não emite DARF. |
| POST | `/api/carteiras/{cid}/fiscal/simular-venda` | V2-21: corpo `{"ticker", "data", "qtd", "preco", "custos", "classe"}`; custo 2; simula sem gravar. |

### Rotas adicionais (V2)

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/catalogo?q=termo` | Autenticada. Catálogo de instrumentos e instituições; busca opcional até 60 caracteres. |
| GET | `/api/fontes-mercado` | Autenticada. Custo 2. Fontes públicas com origem, referência e TTL; desativadas por padrão. |

### Exportações protegidas

| Método | Caminho | Observação |
|---|---|---|
| POST | `/api/carteiras/{cid}/exportacoes` | Só dono. Reaut. Custo 5. Cria exportação protegida. |
| GET | `/api/carteiras/{cid}/exportacoes` | Só dono. Lista exportações. |
| GET | `/api/carteiras/{cid}/exportacoes/{jid}` | Só dono solicitante. Reaut. Custo 2. Baixa antes de expirar. |
| DELETE | `/api/carteiras/{cid}/exportacoes/{jid}` | Só dono solicitante. Exclui exportação. |

### Objetivos

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/carteiras/{cid}/objetivos` | Ler. Custo 2. Objetivos e diário. |
| PUT | `/api/carteiras/{cid}/objetivos` | Editor ou dono. Atualiza plano. |

### Exploração

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/carteiras/{cid}/exploracao` | Ler. Custo 2. Watchlist, screener e fechamento mensal. |
| PUT | `/api/carteiras/{cid}/exploracao` | Editor ou dono. Atualiza preferências, favoritos e alertas com consentimento. |

### Patrimônio ampliado e IA educativa (V2-35)

| Método | Caminho | Observação |
|---|---|---|
| GET | `/api/carteiras/{cid}/patrimonio-ampliado` | Ler. Custo 2. Consolida carteira, bens fora da B3 e passivos; devolve status e `limite_regulatorio` da IA educativa. |
| PUT | `/api/carteiras/{cid}/patrimonio-ampliado` | Editor ou dono. Custo 1. Salva `bens`, `passivos` e `ia_educativa_opt_in` cifrados em `ativos/patrimonio_ampliado`. |
| POST | `/api/carteiras/{cid}/ia-educativa/explicar` | Ler. Custo 2. Explicação educativa local/determinística (CVM-safe, zero envio externo). `403` (`ia_opt_in_requerido`) se opt-in desligado; `503` (`ia_desativada`) se provedor desativado. |

## 5. Respostas das rotas centrais (resumo)

| Rota | Campos principais no JSON |
|---|---|
| `GET /api/saude` | `{"ok": true}` |
| `GET /api/eu` | `email`, `nome`, `admin`, `carteiras: [{"id", "nome", "papel"}]` |
| `POST /api/carteiras` | `id`, `nome`, `papel` (201) |
| `GET /api/carteiras/{cid}/painel` | `nome`, `papel`, `posicoes`, `por_classe`, `custo_rv`, `renda_fixa`, `valor_rf_hoje`, `apuracao`, `darfs`, `saldos_iniciais`, `pendencias`, `proventos`, `premissas`, `premissas_desatualizadas`, `contagem` |
| `GET /api/cotacoes` | `ativo`, `fonte`, `cotacoes`, `sem_cotacao` |

## 6. Lacunas conhecidas (para as próximas fatias de V2-03)

- `tests/test_contrato_http.py` verifica automaticamente que todas as rotas, cabeçalhos de segurança e códigos de erro batem com este documento; esquemas detalhados de todas as respostas ainda não estão gerados em OpenAPI/JSON Schema.
- Não há versionamento de API (`/api/v1`).
