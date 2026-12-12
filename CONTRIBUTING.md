# Como contribuir

Obrigado pelo interesse em colaborar com o **Investimento dos Guri**. Este é um projeto familiar de código aberto voltado ao acompanhamento de investimentos de pessoa física no Brasil. Contribuições pequenas, bem testadas e fáceis de revisar são bem-vindas.

## Regras de ouro

1. **Só dados fictícios.** Nunca coloque dados reais de carteira, extratos verdadeiros, CPFs, números de conta, e-mails reais, tokens, senhas ou chaves em código, teste, issue, PR ou captura de tela.
2. **Segredos nunca entram no repositório.** Se encontrar qualquer segredo exposto, **não abra issue pública**: use o canal privado em [SECURITY.md](SECURITY.md).
3. **Falha de segurança não vai para issue pública.** Siga o procedimento de relato privado descrito em [SECURITY.md](SECURITY.md).
4. **Sem deploy nem alteração de permissões.** Contribuidores não fazem deploy nem alteram credenciais, regras de nuvem ou configurações de produção. Publicação e infraestrutura ficam sob responsabilidade exclusiva do mantenedor.

## Licença das contribuições

- O arquivo [LICENSE](LICENSE) vigente no repositório adota atualmente a licença **MIT**. A decisão definitiva sobre licença, eventual relicenciamento futuro e nome do titular do copyright é exclusiva do mantenedor (veja [docs/LICENCA_DECISAO.md](docs/LICENCA_DECISAO.md)).
- Conforme os [Termos de Serviço do GitHub, Seção D.6 (*Contributions Under Repository License*)](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service), ao enviar conteúdo a um repositório com aviso de licença, a contribuição é licenciada sob a mesma licença vigente do repositório e quem envia declara ter o direito de fazê-lo.
- Não há CLA (Contrato de Licença de Contribuidor) separado neste momento (**a confirmar** pelo mantenedor com apoio jurídico antes de eventual abertura ampla).
- **Uso de IA:** se parte relevante do PR foi escrita com apoio de ferramentas de inteligência artificial, informe isso claramente na descrição do PR.

## Passo a passo para enviar um PR

1. **Alinhe o escopo:** abra uma issue usando os modelos em `.github/ISSUE_TEMPLATE/` descrevendo o problema ou comente em uma existente antes de grandes mudanças.
2. **Crie uma branch curta a partir da `main`:** use um nome descritivo, de preferência com o ID do plano V2 quando houver (ex.: `docs/v2-32-licenca-governanca` ou `v2-XX-assunto`).
3. **Mantenha o PR pequeno e focado:** um assunto por PR (idealmente até cerca de 400 linhas alteradas) e informe como desfazer (rollback) quando aplicável.
4. **Rode os testes e verificações locais antes de abrir o PR:**
   - Testes da API e regras: `python3 -m pytest -q tests` (instruções completas no [README.md](README.md)).
   - Integridade do diff: `git diff --check`.
   - Se alterar arquivos em `web/js/`: valide a sintaxe ESM com `esbuild`, como executado em `.github/workflows/ci.yml`.
5. **Abra o PR contra `main`:** preencha o modelo `.github/pull_request_template.md` descrevendo objetivamente objetivo, arquivos alterados, critérios atendidos, testes executados e pendências abertas.
6. **Portão por faixa e ciclos de revisão:**
   - Todo PR passa pelo portão de faixas descrito em [docs/PORTAO_FAIXA.md](docs/PORTAO_FAIXA.md) (`lane-A`, `lane-B` ou `lane-C`). Os rótulos de faixa e revisão são aplicados pela coordenação/mantenedor; quem contribui de fora não precisa aplicá-los.
   - Alterações em caminhos sensíveis (como `.github/**`, `api/main.py`, `api/cripto.py`, `api/seguranca/**`, `api/calculos/**`, `requirements*.txt`, regras do Firebase ou `Dockerfile`) sobem automaticamente para `lane-C` e exigem revisão especializada.
   - Os selos de revisão expiram a cada novo commit no PR.
   - O fluxo adota **teto de 2 ciclos de correção**: se ainda houver falhas após a segunda rodada, o assunto volta para decisão do mantenedor.

## Áreas que exigem revisão extra

Indique explicitamente na descrição do PR se a mudança tocar algum destes pontos:

- **Texto ou regras da Assessoria:** risco de soar como recomendação personalizada de investimento (ver [docs/DOSSIE_CVM_ASSESSORIA.md](docs/DOSSIE_CVM_ASSESSORIA.md)).
- **Dados pessoais, privacidade ou criptografia:** impactos de LGPD e proteção de dados (ver [docs/INVENTARIO_DADOS_LGPD.md](docs/INVENTARIO_DADOS_LGPD.md) e [docs/SEGURANCA.md](docs/SEGURANCA.md)).
- **Nova dependência de software:** informe o nome, a versão e a licença verificada; para dependências Python, atualize `api/requirements.txt`, regere `api/requirements-lock.txt` com `python scripts/travar_dependencias.py` e atualize o arquivo [NOTICE](NOTICE).
- **Nova fonte de dados de mercado:** registre antes em [docs/FONTES_DE_MERCADO.md](docs/FONTES_DE_MERCADO.md) (link oficial dos termos, licença, TTL e atribuição) e no [NOTICE](NOTICE). Nunca embuta séries históricas proprietárias ou sem licença confirmada em repositório público.

## Conduta

Mantenha a comunicação educada, clara e objetiva. Críticas devem mirar o código, os testes e as evidências, nunca as pessoas.
