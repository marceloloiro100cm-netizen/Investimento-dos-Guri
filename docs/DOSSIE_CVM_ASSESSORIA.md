# Dossiê regulatório: Assessoria × CVM (V2-22)

> **Aviso importante:** este dossiê foi preparado pela Conformidade em **11/12/2026** para apoiar uma **consulta a advogado especialista em mercado de capitais**. **Não é parecer jurídico** e **não conclui** se a tela Assessoria exige autorização da CVM. O parecer jurídico humano continua **pendente de decisão e contratação por Marcelo**. Textos de normas abaixo foram conferidos nos PDFs oficiais consolidados da CVM, salvo onde marcado **a confirmar**.

## 1. Objetivo e contexto

Organizar de forma objetiva, para parecer jurídico humano, as normas potencialmente aplicáveis, o que a tela **Assessoria** faz no código atual (`main` em `9c52d26` + limites persistentes da fatia V2-22), as mitigações já implementadas, os riscos remanescentes e as perguntas centrais ao advogado.

- **Projeto:** Investimento dos Guri (`web/js/telas/assessoria.js`, `api/assessoria.py`, `api/historico.py`, `api/main.py`, `docs/ASSESSORIA.md`).
- **Situação atual:** uso familiar, acesso somente por convite, gratuito, sem execução de ordens, sem custódia e sem remuneração/afiliados.
- **Horizonte planejado:** abertura gradual ao público (portão G5), condicionada ao parecer jurídico humano.

---

## 2. Normas possivelmente aplicáveis

### 2.1 Resolução CVM nº 19/2021 (Consultoria de Valores Mobiliários) — principal
- **Art. 1º:** define consultoria de valores mobiliários como *"a prestação dos serviços de orientação, recomendação e aconselhamento, de forma **profissional, independente e individualizada**, sobre investimentos no mercado de valores mobiliários, cuja adoção e implementação sejam **exclusivas do cliente**"*.
  - **§1º:** a orientação pode abranger classes de ativos, valores mobiliários específicos e prestadores de serviço.
  - **§2º:** **não se aplica**, entre outros, a planejadores financeiros cuja atividade não envolva tais orientações e a **relatórios que apenas retratem a rentabilidade, composição ou adequação de uma carteira**.
- **Art. 2º:** atividade privativa de consultores de valores mobiliários autorizados pela CVM.
- **Arts. 3º a 6º:** requisitos de autorização para pessoa física e pessoa jurídica.
- **Art. 12:** informação verdadeira, completa e não enganosa; **§1º:** proibição de sugerir garantia de resultado.
- **Art. 16:** deveres de conduta (boa-fé, interesse do cliente, verificação de adequação, contrato escrito, independência, justificativa da recomendação e informação de riscos).
- **Art. 17:** consultoria por **sistemas automatizados ou algoritmos** sujeita-se às mesmas obrigações e responsabilidades; o **código-fonte** deve permanecer disponível para fiscalização da CVM.
- **Art. 18:** vedações (garantir retorno, omitir conflitos de interesse etc.).
- **Arts. 22 a 24:** guarda de registros e documentos por **5 anos**; infrações aos arts. 16, 18 e 20 a 23 são consideradas **graves**.
- **Fonte oficial:** [Normas da CVM](https://www.gov.br/cvm/pt-br/assuntos/normas) → Resolução CVM 19/2021.

### 2.2 Resolução CVM nº 30/2021 (Dever de Verificação da Adequação / Suitability)
- **Art. 1º, parágrafo único:** aplica-se a recomendações de produtos ou serviços direcionadas a clientes específicos, inclusive pela **rede mundial de computadores**.
- **Arts. 2º, 3º, 4º e 6º:** veda recomendar sem verificar objetivos, situação financeira e conhecimento, classificar o perfil de risco e assegurar adequação atualizada.
- **Relevância:** a Assessoria contém questionário de 6 perguntas e travas por perfil (limites de renda variável de 10%/40%/75%, crédito privado até 15%, limites do FGC), o que se aproxima visual e funcionalmente de *suitability*.

### 2.3 Outras normas a avaliar com o advogado
- **Resolução CVM nº 20/2021 (Analista de Valores Mobiliários):** arts. 1º e 2º tratam de relatórios de análise destinados à publicação sobre valores mobiliários ou emissores específicos. Relevante se o app evoluir para análise por ativo.
- **Resolução CVM nº 21/2021 (Administração de Carteiras):** gestão profissional por conta do investidor. Hoje o app **não** executa ordens nem gere carteiras.
- **Lei nº 6.385/1976:**
  - **Art. 2º:** lista valores mobiliários (ações, debêntures, cotas de fundos, derivativos etc.) e **exclui** (§1º) títulos da dívida pública federal, estadual ou municipal e títulos cambiais de responsabilidade de instituição financeira (exceto debêntures).
  - **Art. 11:** sanções administrativas (advertência, multa até o maior entre R$ 50 milhões, dobro da operação, triplo da vantagem ou dobro do prejuízo, suspensão etc.).
  - **Art. 27-E:** atuação no mercado sem autorização *"ainda que a título gratuito"* (**a confirmar:** conferir texto integral vigente e alcance exato quanto a consultor em [Planalto — Lei 6.385/1976](https://www.planalto.gov.br/ccivil_03/leis/l6385.htm)).
- **Enquadramento misto de produtos:** CDB, LCI e LCA não são tipicamente valores mobiliários e títulos do Tesouro são excluídos pelo art. 2º, §1º; porém ações, FIIs, ETFs (incluindo ETF de S&P 500), debêntures e fundos (fundo DI, fundo multimercado) **são** valores mobiliários. CRI/CRA: **a confirmar** o enquadramento regulatório específico com o advogado.
- **Avisos de "não é recomendação":** em estudos públicos da CVM sobre influenciadores digitais ([AIR 2023](https://www.gov.br/cvm/pt-br/centrais-de-conteudo/publicacoes/estudos/20230418-air-influenciadores.pdf/@@download/file) — *não lido integralmente, **a confirmar** na fonte oficial*), a autarquia sinalizou que meros avisos de isenção não descaracterizam recomendação quando a prática concreta reúne habitualidade e individualização.

---

## 3. O que a Assessoria faz hoje (fatos verificados no código)

| Função | Onde está no código | Ponto sensível regulatório |
|---|---|---|
| Coleta valor, prazo, perfil, reserva, gasto mensal, mesada desejada e preferência por isenção | `web/js/telas/assessoria.js`, `api/esquemas.py` (`PedidoAssessoria`) | Coleta de perfil/objetivos semelhante à Res. 30 (arts. 3º–4º) |
| Questionário de 6 perguntas ("Não sei meu perfil") gerando conservador/moderado/agressivo | `questionario()` em `assessoria.js` | Classificação de perfil (Res. 30); respostas individuais **não** são salvas |
| Sugere divisão por classe e por produto (Tesouro Selic/IPCA+/Prefixado, CDB, LCI/LCA, debêntures incentivadas, CRI/CRA, FIIs, ações de dividendos, ETFs, fundo DI, fundo multimercado e ETF de S&P 500) | `api/assessoria.py` (`sugerir`), `api/historico.py` | Mistura produtos fora e dentro do conceito de valor mobiliário (Res. 19, art. 1º, §1º) |
| Regras de travas por perfil, prazo, crédito privado e FGC | `api/assessoria.py` (`avaliar`) | Verificação de adequação (Res. 30, art. 6º) |
| Planos salvos e simulação de mesada | `assessoria.js`, `api/assessoria.py` | Planejamento/simulação (avaliar alcance da exclusão do art. 1º, §2º) |
| **Histórico de 12 meses** (retrato passado de 10 séries de referência) | `api/historico.py` | Informação histórica comparativa, **separada** das projeções futuras (ver risco de licença em `docs/FONTES_DE_MERCADO.md`) |
| **Projeções futuras** (estimativa líquida de IR e custos) | `api/assessoria.py` (`PREMISSAS`, Focus e Tesouro Direto de 07/12/2026) | Simulação com premissas fixas; cuidado com art. 12, §1º (não sugerir garantia de resultado) |
| Execução, custódia e monetização | Busca em `api/` e `web/` | **Não** executa ordens, **não** custodia ativos, **não** cobra, sem links de afiliado ou comissão |

---

## 4. Mitigações já existentes e limites persistentes (V2-22)

1. **Aviso regulatório persistente na interface (`assessoria.js`):** banner fixo no topo da Assessoria e nota persistente junto aos resultados deixando claro que se trata de **simulação educativa com premissas fixas, não consultoria nem recomendação individual (CVM)** — nunca desaparece ao sair do modo de exemplo e permanece visível nos modos "Simples" e "Detalhado".
2. **Sem perfil pessoal pré-confirmado (`assessoria.js`):** ao abrir a tela, nenhum chip de perfil (`Conservador`, `Moderado`, `Agressivo`) vem marcado como confirmado; salvar plano permanece bloqueado até a pessoa sair do exemplo **e** confirmar explicitamente seu perfil (ou abrir um plano já salvo).
3. **Metadado regulatório persistente na API (`api/assessoria.py`):** `/api/assessoria/sugerir` e `/api/assessoria/avaliar` devolvem `limite_regulatorio` indicando `tipo: "simulacao_educativa"`, `parecer_juridico_cvm: "pendente"`, `nao_executa_ordens: true` e `exige_confirmacao_perfil: true`.
4. **Avisos adicionais já existentes:** rodapé global (`web/js/app.js`), FAQ em `web/ajuda.html#assessoria`, nota em `README.md`, bloqueio de salvar durante o exemplo e não armazenamento das respostas individuais do questionário.
5. **Ausência de conflito comercial:** uso fechado, familiar, gratuito, sem execução de ordens, custódia, parceiros ou comissões.

---

## 5. Riscos remanescentes (para avaliação jurídica)

1. **Avisos podem não bastar:** se a substância da funcionalidade for considerada recomendação individualizada de valores mobiliários, os avisos reduzem mal-entendido mas não garantem enquadramento fora da Res. 19.
2. **Vocabulário legado no projeto:** termos como *"perfil do investidor"*, *"suitability"*, *"sugestão"* e referências à *"skill Consultor de Investimentos"* em comentários/documentação podem ser interpretados como oferta de consultoria.
3. **Abertura ao público (G5) e gratuidade:** o caráter familiar/gratuito hoje reduz exposição prática, mas o art. 27-E da Lei 6.385 menciona *"ainda que a título gratuito"* (**a confirmar**) e a abertura gradual (G5) altera o perfil de risco.
4. **Código aberto:** facilita eventual auditoria/fiscalização (art. 17), mas expõe integralmente as regras de alocação.
5. **Guarda de registros:** se a atividade for enquadrada como consultoria, a Res. 19 exige guarda de registros por 5 anos (arts. 22–23); hoje apenas planos voluntariamente salvos pelo usuário são guardados (cifrados).
6. **Dados de mercado e projeções:** conferir em conjunto com `docs/FONTES_DE_MERCADO.md` (licenças de séries históricas) e garantir que a linguagem das projeções nunca sugira promessa de retorno (art. 12, §1º).

---

## 6. Perguntas sugeridas ao advogado

1. A Assessoria, como implementada hoje, configura **consultoria de valores mobiliários** (Res. CVM 19, art. 1º), à luz dos requisitos *"profissional, independente e individualizada"*?
2. O uso **familiar, gratuito e por convite** altera o enquadramento? A partir de que ponto da **abertura gradual (G5)** o risco muda?
3. Como tratar a mistura entre valores mobiliários (ações, FIIs, ETFs, ETF de S&P 500, debêntures, fundo DI e multimercado) e ativos excluídos/bancários (Tesouro, CDB, LCI/LCA)? Qual o enquadramento de CRI/CRA?
4. O questionário de perfil atrai a Res. CVM 30? Substituir o questionário por perfil autodeclarado sem pontuação mantém a ferramenta fora do escopo?
5. Qual a **faixa segura de desenho e linguagem** para uma simulação educativa (ex.: mostrar apenas faixas por classe de ativo, sem lista de produtos específicos)?
6. Os avisos persistentes e a confirmação explícita de perfil (V2-22) são suficientes ou é necessário ocultar/restringir saídas por produto até o enquadramento?
7. O art. 17 (algoritmos) somado ao repositório aberto cria obrigações adicionais?
8. Em que cenários futuros incidiriam a Res. CVM 20 (analista) ou a Res. CVM 21 (administração de carteiras)?
9. Caso haja enquadramento, quais registros e prazos de guarda seriam exigidos?
10. Há implicações de Código de Defesa do Consumidor (CDC) ou autorregulação (ANBIMA) sobre o texto atual?
11. Qual a exposição pessoal do mantenedor (administrativa, civil e penal — Lei 6.385 arts. 11 e 27-E) e como mitigá-la?
12. Convém estruturar pessoa jurídica, buscar autorização própria ou firmar parceria com consultor autorizado pela CVM?

---

## 7. Opções de caminho (para decisão de Marcelo após o parecer)

| Opção | O que envolve | Efeito provável | Custo |
|---|---|---|---|
| **A. Manter com limites reforçados** | Manter limites persistentes (V2-22) e ajustes finos de redação indicados pelo advogado | Reduz ambiguidade; **não** garante enquadramento por si só | Baixo |
| **B. Reduzir a saída para simulação genérica** | Exibir apenas faixas por classe e simuladores sem seleção individualizada de produtos ou pontuação de perfil | Aproxima da exclusão de planejamento/relatório educativo (Res. 19, art. 1º, §2º) | Médio |
| **C. Pausar a Assessoria fora do uso familiar** | Restringir ou desativar a aba antes da abertura gradual (G5) até conclusão jurídica | Menor exposição regulatória | Médio (perda de recurso) |
| **D. Enquadramento regulatório formal** | Autorização de consultor (Res. 19) ou parceria formal com consultor habilitado | Maior segurança jurídica para escala | Alto |

---

## 8. Pendências exclusivas de Marcelo

1. **Contratar advogado especialista em mercado de capitais** e encaminhar este dossiê para obtenção do parecer jurídico humano.
2. **Decidir entre as opções A, B, C ou D** com base no parecer recebido, antes de avançar para a abertura gradual (G5).
3. **Aprovar ajustes posteriores de produto/redação** (a serem executados pelo Programador somente após o parecer jurídico).
