# Catálogo de fontes de mercado, licenças e direitos de uso (V2-17)

> **Aviso importante:** este catálogo foi compilado pela Conformidade em **11/12/2026** com base na leitura de páginas e documentos oficiais disponíveis na data. **Não é parecer jurídico.** Itens cujo texto integral não pôde ser lido estão marcados explicitamente como **NÃO CONFIRMADO** ou **A confirmar**. Termos de uso mudam sem aviso: reconferir antes de expandir o uso ou abrir o app ao público (G5).

## 1. Resumo das fontes (código atual e alternativas)

Base conferida: `main` em `9c52d26` (`api/cotacoes.py`, `api/calculos/indicadores.py`, `api/assessoria.py`, `api/historico.py`, `web/js/telas/assessoria.js`, `docs/ASSESSORIA.md`).
Como o repositório é público sob licença MIT, qualquer série de terceiros **embutida no código** configura redistribuição pública.

| Fonte | Uso no app hoje (arquivo) | TTL / validade | Licença / termos declarados | Veredito |
|---|---|---|---|---|
| **brapi.dev** | **Já usada:** cotações B3 via servidor (`api/cotacoes.py`). Plano contratado: **NÃO CONFIRMADO** | Cache de 20 min (`VALIDADE_S = 1200`) | Termos próprios (§2) vedam revenda, redistribuição e "espelho" público sem acordo escrito | 🟡 **A confirmar** |
| **BCB (CDI; SGS)** | **Já usada:** CDI fixo em `api/calculos/indicadores.py` | Premissas avisam após 45 dias (`VALIDADE_PREMISSAS_DIAS = 45`) | Conjunto SGS declara ODbL; rodapé do portal diz "Todos os direitos reservados" | 🟡 **A confirmar** (provável ODbL por conjunto) |
| **BCB Copom (Selic)** | **Já usada:** Selic meta fixa em `api/calculos/indicadores.py` | 45 dias (`indicadores.py`) | Licença específica não localizada | ⚪ **Não confirmado** |
| **BCB Boletim Focus** | **Já usada:** premissas de projeção em `api/assessoria.py` (ref. 07/12/2026) | Data fixa `PREMISSAS["data"]` | Licença específica não localizada | ⚪ **Não confirmado** (risco baixo: poucos números macro públicos) |
| **IBGE (IPCA / SIDRA)** | **Já usada:** IPCA 12m fixo em `api/calculos/indicadores.py` | 45 dias (`indicadores.py`) | Páginas oficiais retornaram HTTP 403; indício secundário de CC BY-ND 3.0 | ⚪ **Não confirmado** |
| **Tesouro Direto (site)** | **Já usada:** taxas de 07/12/2026 em `api/assessoria.py` | Data fixa `PREMISSAS["data"]` | Termos de `tesourodireto.com.br` retornaram HTTP 403 (fonte distinta do Tesouro Transparente) | ⚪ **Não confirmado** |
| **Mais Retorno** | **Já usada:** 10 séries de 12 meses embutidas em `api/historico.py` desde `3ce162b` (10/12/2026), exibidas na tela (`assessoria.js`) e em `docs/ASSESSORIA.md` | Atualização manual mensal (congelada até decisão) | Itens 11.2, 11.3, 11.3.1 e 11.3.3 proíbem copiar, reproduzir, raspar e redistribuir sem autorização escrita | 🔴 **Não permitido sem autorização** |
| **CVM Dados Abertos** | Avaliada para adaptador V2-17 (não usada em produção ainda) | Definir no adaptador (ex.: 24h) | ODbL; serviço público gratuito com atribuição obrigatória | 🟢 **Permitido com atribuição** (confirmar ODbL por conjunto) |
| **Tesouro Transparente (STN)** | Avaliada como substituta aberta para taxas/PU do Tesouro | Definir no adaptador (ex.: 24h) | ODbL + Termos §3/§4: uso para qualquer finalidade citando a STN, sem logotipo | 🟢 **Permitido com atribuição** |
| **BCB PTAX** | Avaliada para câmbio em adaptador V2-17 | Definir no adaptador | Licença específica não localizada | ⚪ **Não confirmado** |
| **ANBIMA (IMA-B, IMA-B 5+, IRF-M, IDA, IHFA)** | Dono original de 5 índices embutidos em `api/historico.py` | — | Metodologia IMA (dez/2023) define caráter informativo; ANBIMA Data/Feed vedam raspagem e redistribuição sem contrato | 🔴 **Não permitido redistribuir sem contrato** (contrato integral não lido) |
| **B3 (Ibovespa, IFIX, IBSD)** | Dono original de 3 índices embutidos em `api/historico.py` | — | Política Comercial de Market Data B3 v3.0.4 (15/10/2024, vigente 01/01/2025): Cap. 7 e Cap. 8 exigem Contrato de Distribuição assinado | 🔴 **Não permitido redistribuir sem Contrato de Distribuição** |
| **S&P Dow Jones Indices (S&P 500)** | Dono original do S&P 500 embutido em `api/historico.py` | — | Termos gerais SPDJI limitam uso sem contrato a uso pessoal não comercial e vedam exibição/publicação em apps/sites sem licença escrita | 🔴 **Não permitido exibir/redistribuir sem licença** |

---

## 2. Detalhe por fonte e cláusulas oficiais

### 2.1 brapi.dev — 🟡 A confirmar
- **Links oficiais:** [Termos de Uso](https://brapi.dev/legal/terms-of-use) (atualizados em 09/12/2026); [Planos](https://brapi.dev/pricing); [Autenticação](https://brapi.dev/docs/authentication).
- **Uso no código:** `api/cotacoes.py` (`FonteBrapi`) envia apenas tickers no servidor, com `Authorization: Bearer <token>`, cache em memória de **20 minutos** (`VALIDADE_S = 20 * 60`), lotes de 10 e fallback para 1 por vez. Falha de rede ou preço inválido vira "sem cotação" (nunca zero).
- **Cláusulas lidas (§2):** proíbe "Revender, redistribuir ou sublicenciar os Dados ou o acesso à API para terceiros" e "Criar um serviço de proxy, 'espelho' ou qualquer forma de wrapper… com o intuito de oferecer um serviço concorrente ou de acesso público", salvo acordo escrito. §4 afasta aconselhamento financeiro e fornece o serviço "como está".
- **O que não foi confirmado:**
  - **Plano contratado na conta real:** **NÃO CONFIRMADO** (o código menciona "plano gratuito" em comentários, mas apenas a conta da brapi confirma). Referência pública de planos: gratuito (atraso 30 min, 1.000 pedidos/mês), Startup (15 min, 150 mil/mês), Pro/Business (5 min).
  - Regras explícitas de cache/armazenamento e atribuição.
  - Se o plano gratuito autoriza uso em app aberto ao público (o FAQ indica planos pagos para apps/portais).
- **Origem declarada pela brapi:** rodapé afirma reunir fontes abertas (CVM, BCB, Tesouro Direto) para fins informativos e **não cita contrato com a B3**.
- **Regra segura até confirmação:** manter cache de 20 min apenas para consulta sob demanda na carteira do usuário; **não** republicar nem embutir séries históricas da brapi no repositório; Marcelo deve confirmar o plano e consultar a brapi por escrito antes da abertura gradual (G5).

### 2.2 CVM Dados Abertos — 🟢 Permitido com atribuição
- **Links oficiais:** [Sobre o Portal](https://dados.cvm.gov.br/about) (publicado em 05/08/2024); exemplo de conjunto [DFP Cias Abertas](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp).
- **Condições lidas:** serviço público gratuito; exigir citação `"Portal de Dados Abertos da CVM, https://dados.cvm.gov.br/"`; dados fornecidos "tal como estão", sem garantia de continuidade; a CVM pode limitar acessos automatizados; conferir a licença (em geral ODbL) nos metadados de cada conjunto.
- **A confirmar:** obrigações completas da licença ODbL caso o app redistribua bases derivadas em repositório público (texto integral da ODbL ainda não revisado juridicamente).

### 2.3 Tesouro Transparente (STN) — 🟢 Permitido com atribuição
- **Links oficiais:** [Termos de Uso](https://www.tesourotransparente.gov.br/sobre/dados-abertos/termos-de-uso) (§3 e §4); conjunto [Taxas dos Títulos Ofertados pelo Tesouro Direto](https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto) (ODbL, atualização diária).
- **Condições lidas (§3):** a Secretaria do Tesouro Nacional autoriza o uso "para qualquer finalidade", inclusive atividades lucrativas, reprodução total ou parcial e distribuição, **desde que cite a fonte**: `"Secretaria do Tesouro Nacional - disponível em: www.tesourotransparente.gov.br"`. **Proibido usar o logotipo** da STN.
- **Atenção:** o site `tesourodireto.com.br` possui termos próprios que retornaram HTTP 403 (**NÃO CONFIRMADO**). Para automação e redistribuição segura, usar os conjuntos oficiais do **Tesouro Transparente**.

### 2.4 Banco Central do Brasil (SGS, Copom, Focus, PTAX) — 🟡 A confirmar / ⚪ Não confirmado
- **Links oficiais:** exemplo SGS [Série 11 - Selic](https://dadosabertos.bcb.gov.br/dataset/11-taxa-de-juros---selic) (declara **ODbL**, autor BCB/Demab); portal [Dados Abertos BCB](https://dadosabertos.bcb.gov.br/).
- **Restrição técnica relevante (SGS):** desde **26/03/2025**, a API do SGS exige filtros explícitos de data inicial/final e impõe janela máxima de **10 anos** por consulta (o adaptador técnico de V2-17 deve respeitar essa janela).
- **Conflito pendente:** enquanto os conjuntos individuais do SGS declaram ODbL, o rodapé do portal exibe `"© Banco Central do Brasil - Todos os direitos reservados"` e `dadosabertos.bcb.gov.br/about` retornou erro 502 na leitura de 11/12/2026. Páginas de direitos autorais em `bcb.gov.br` carregam dinamicamente e não puderam ser lidas em texto estático.
- **Copom, Boletim Focus e PTAX:** licença específica **não localizada** (⚪ **Não confirmado**).
- **Atribuição prática sugerida:** `"Banco Central do Brasil (BCB), SGS — série <nome/número>"` (até confirmação da redação oficial).

### 2.5 IBGE (IPCA / SIDRA) — ⚪ Não confirmado
- **Situação:** páginas oficiais de termos, API e SIDRA retornaram HTTP **403** nas consultas automatizadas de 11/12/2026. Texto oficial **não lido**.
- **Indício secundário (não oficial):** referências no portal `gov.br` citam CC BY-ND 3.0 com atribuição `"Fonte: IBGE"`. A cláusula **ND (Sem Derivações)** exige atenção jurídica caso o app transforme ou derive novas séries a partir dos dados.
- **Ação pendente:** Marcelo ou advogado abrir os termos do IBGE/SIDRA em navegador comum e registrar o texto oficial aqui.

### 2.6 Mais Retorno — 🔴 Não permitido sem autorização
- **Link oficial:** [Termos de Uso Mais Retorno](https://maisretorno.com/termos-de-uso) (versão de 23/10/2026, conferida em 11/12/2026).
- **Cláusulas lidas:**
  - **Item 11.2:** proíbe copiar, replicar, distribuir, alterar e reproduzir as informações sem autorização expressa e por escrito.
  - **Itens 11.3 e 11.3.1:** proíbem reprodução, redistribuição, raspagem automatizada e criação de produto concorrente.
  - **Item 11.3.3:** uso comercial em escala exige licença via `https://maisretorno.com/api`.
  - **Exposição contratual:** multa de **R$ 250.000** (corrigida pelo IGP-M/FGV) prevista para **pessoa jurídica ou uso comercial indevido**; **pessoa física sem fim comercial** responde por **perdas e danos apurados**.
- **Situação no código:** `api/historico.py` embute 10 séries de 12 meses no repositório público desde o commit `3ce162b` (10/12/2026) e exibe a fonte em `web/js/telas/assessoria.js` e `docs/ASSESSORIA.md`.
- **Recomendação da Conformidade:** **não atualizar** as séries da Mais Retorno até decisão de Marcelo (cada atualização é nova reprodução). Avaliar com advogado a remoção ou substituição e se convém ou não alterar histórico público do Git.

### 2.7 Donos originais dos índices em `api/historico.py`
Trocar o site intermediário **não elimina** os direitos do proprietário do índice:

1. **ANBIMA (IMA-B, IMA-B 5+, IRF-M, IDA LIQ IPCA Infra, IHFA) — 🔴 Redistribuição pública sem contrato vedada**
   - *Documento lido:* Metodologia IMA (dez/2023, item 8 — Exoneração de Responsabilidade: divulgação de caráter informativo, sem responsabilidade da ANBIMA).
   - *Regras de acesso e redistribuição (ANBIMA Data / ANBIMA Feed):* consultas pontuais no portal são para visualização/análise própria; raspagem automatizada e redistribuição pública em aplicativos/plataformas exigem contrato de redistribuição no ANBIMA Feed. *Nota:* o contrato-padrão de redistribuição da ANBIMA não foi lido na íntegra (**a confirmar**).
2. **B3 (Ibovespa, IFIX, Ibovespa Smart Dividendos) — 🔴 Não permitido redistribuir sem Contrato de Distribuição**
   - *Documento oficial lido:* **Política Comercial de Market Data B3, versão 3.0.4 (15/10/2024, vigente desde 01/01/2025)**.
   - *Cláusulas literais:*
     - **Seção 7.3:** distribuição/divulgação exclusiva de índices da B3 (tempo real ou atraso) ocorre na modalidade de contratação para Distribuidores e Redistribuidores.
     - **Seções 7.9 e 7.10:** embora **Dados de Fim de Dia** e **Dados Históricos B3** possam ser distribuídos sem custo **pelos Distribuidores ou Redistribuidores** sem autorização prévia, o **Capítulo 8 (Contrato de Distribuição)** determina expressamente que *"A assinatura do CONTRATO DE DISTRIBUIÇÃO é necessária para todos os DISTRIBUIDORES e REDISTRIBUIDORES do MARKET DATA B3"* e que a divulgação sem contrato assinado é considerada *"utilização indevida"*.
   - *Conclusão técnica:* um app/repositório público sem Contrato de Distribuição com a B3 não tem permissão livre para embutir ou redistribuir índices oficiais da B3.
3. **S&P Dow Jones Indices (S&P 500) — 🔴 Não permitido exibir/redistribuir publicamente sem licença**
   - *Termos gerais SPDJI:* limitam o acesso não contratado a uso pessoal e não comercial, proibindo divulgar, duplicar, exibir ou publicar níveis de índice e valores históricos em sites, aplicativos móveis ou redes públicas sem licença comercial escrita. *Nota:* cláusula específica da página do produto S&P 500 deve ser confirmada antes de qualquer licenciamento (**a confirmar**).

---

## 3. Recomendação por série de `api/historico.py`

| Série atual | Dono do índice | Alternativa aberta avaliada | Recomendação (aguarda decisão de Marcelo) |
|---|---|---|---|
| `cdi` | CETIP/B3 (divulgado pelo BCB) | **BCB SGS** (série oficial CDI) | 🟡 Substituir por adaptador/fixture BCB SGS após confirmar conflito ODbL × rodapé BCB |
| `ima_b`, `ima_b5_mais` | ANBIMA | **Tesouro Transparente (STN)** — proxy por variação de PU de Tesouro IPCA+ | 🟢 Viável via STN (ODbL) **mudando o rótulo na tela** para "Tesouro IPCA+ (referência STN)" em vez de "IMA-B" |
| `irf_m` | ANBIMA | **Tesouro Transparente (STN)** — proxy por PU de Tesouro Prefixado | 🟢 Viável via STN (ODbL) **mudando o rótulo** para "Tesouro Prefixado (referência STN)" |
| `ida_infra`, `ihfa` | ANBIMA | Sem equivalente aberto direto (CVM fundos exige projeto próprio) | 🔴 Remover série embutida ou contratar licença ANBIMA; se usar proxy (ex.: CDI/Tesouro), rotular claramente |
| `ifix`, `ibov`, `ibsd` | B3 | Sem licença aberta para redistribuição de índice | 🔴 Remover série embutida ou contratar licença/redistribuidor oficial B3 |
| `sp500_brl` | S&P DJI + câmbio | Sem licença aberta para redistribuição pública | 🔴 Remover série embutida ou contratar licença S&P DJI |

---

## 4. Política de TTL, data de referência e governança de fontes

1. **Fonte antes do código:** nenhuma nova fonte entra no código sem registro prévio neste catálogo contendo link dos termos, licença, forma de atribuição, TTL e veredito. *(Nota: Focus, Copom, IBGE, Tesouro Direto e Mais Retorno já estavam embutidos antes desta regra; a política passa a valer para toda inclusão e atualização futura.)*
2. **TTL e frescor explícitos:**
   - Cotações em tempo de execução (`api/cotacoes.py`): TTL de **20 minutos** (`VALIDADE_S = 1200`), falha nunca vira zero ("sem cotação").
   - Premissas de indicadores (`api/calculos/indicadores.py`): validade máxima de **45 dias** (`VALIDADE_PREMISSAS_DIAS = 45`) antes de disparar aviso de premissas desatualizadas.
   - Adaptadores V2-17 (BCB, IBGE, CVM, Tesouro): devem registrar `fonte`, `data_referencia`, `coletado_em` e `ttl_segundos`, operar em modo degradado seguro em falha de rede e **não** habilitar redistribuição pública de fontes sem licença confirmada.
3. **Separação obrigatória:** distinguir claramente na interface e na API **série histórica realizada** de **projeção/simulação futura** (premissas).
4. **Atribuição visível:** listar toda fonte ativa no arquivo `NOTICE` e na tela onde o dado é exibido, acompanhada do aviso `"informação, não recomendação"`.
5. **Proibição de embutir séries fechadas:** não versionar séries históricas de fontes proprietárias ou sem licença confirmada em repositório público.

---

## 5. Pendências exclusivas de Marcelo

1. **Mais Retorno (`api/historico.py`):** decidir entre (a) contratar licença/autorização escrita, (b) substituir apenas pelas fontes abertas confirmadas (STN/BCB) com remoção das séries proprietárias, ou (c) pausar o histórico de 12 meses até definição.
2. **Histórico do Git:** avaliar com advogado se há necessidade de reescrever histórico público após eventual remoção de `api/historico.py`.
3. **brapi.dev:** confirmar qual plano está contratado na conta real e autorizar consulta escrita à brapi sobre uso em app aberto com cache de 20 min.
4. **Termos pendentes:** abrir em navegador comum os termos de IBGE/SIDRA, `tesourodireto.com.br` e BCB (Copom/Focus/PTAX) e validar obrigações da ODbL com advogado.
