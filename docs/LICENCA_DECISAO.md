# Decisão de licença e titularidade do repositório (V2-32)

> **Aviso importante:** este documento é um quadro técnico objetivo preparado pela Conformidade em **12/12/2026** para apoiar a decisão exclusiva de **Marcelo**. **Não é parecer jurídico** e **não escolhe nem altera a licença do projeto**. O arquivo [LICENSE](../LICENSE) atual na branch `main` foi mantido intacto.

## 1. Situação atual verificada no repositório

Conferência feita em **12/12/2026** na branch `main` do repositório público `marceloloiro100cm-netizen/Investimento-dos-Guri`:

- **Arquivo existente:** [LICENSE](../LICENSE) com texto padrão da **MIT License** (`SPDX: MIT`).
- **Titular declarado hoje no `LICENSE`:** `Copyright (c) 2026 marceloloiro100cm-netizen` (nome de usuário do GitHub, não nome civil completo nem razão social).
- **Visibilidade:** repositório **público** no GitHub (`visibility: public`).
- **Efeito prático de commits já publicados (a confirmar com advogado):** em licenças open-source como a MIT, versões já publicadas sob MIT tendem a permanecer disponíveis sob MIT para quem já recebeu cópias. Uma eventual troca de licença aplica-se a versões futuras e exige concordância de todos os titulares de direitos sobre contribuições incorporadas.

## 2. Quadro comparativo de opções para decisão de Marcelo

| Opção | Fonte oficial | Uso comercial por terceiros | Terceiro pode hospedar cópia modificada fechada (SaaS)? | Concessão explícita de patentes | Compatibilidade com estado atual e dependências | Principal ponto de atenção |
|---|---|---|---|---|---|---|
| **1. Manter MIT** | [SPDX MIT](https://spdx.org/licenses/MIT.html) | Permitido | Sim (mantendo aviso de copyright e licença) | Não explícita | Alta (já vigente em `LICENSE`; compatível com todas as 14 dependências diretas verificadas) | Simples e amplamente aceita, mas não impede que terceiros lancem cópia fechada do app |
| **2. Apache-2.0 (versões futuras)** | [SPDX Apache-2.0](https://spdx.org/licenses/Apache-2.0.html) | Permitido | Sim (mantendo aviso, `NOTICE` e registro de mudanças) | Sim (cláusula explícita) | Alta com dependências diretas; exige relicenciamento das versões futuras (**confirmar com advogado**) | Mais completa que a MIT em patentes, uso de marca e `NOTICE`, porém mais longa |
| **3. AGPL-3.0-only (versões futuras)** | [SPDX AGPL-3.0-only](https://spdx.org/licenses/AGPL-3.0-only.html) | Permitido, desde que o código modificado em rede também seja aberto | Não (quem rodar versão modificada como serviço web deve liberar o código sob AGPL-3.0) | Sim (cláusula explícita) | **A confirmar** (verificar compatibilidade com todas as 42 dependências transitivas e relicenciamento com advogado) | Forte proteção contra apropriação fechada em SaaS; pode reduzir adoção/contribuições corporativas |
| **4. Código visível sob direitos reservados (sem licença open-source)** | Sem identificador SPDX open-source (direito autoral padrão; ver [Termos do GitHub](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)) | Não autorizado sem permissão escrita | Não autorizado em versões futuras | Não se aplica | **A confirmar com advogado** (não revoga cópias de commits antigos já distribuídos sob MIT) | Deixa de ser software livre/open-source; dificulta contribuições externas |

## 3. Leitura simples para ajudar na escolha

- **Se a prioridade for simplicidade e baixo atrito** (projeto pessoal/familiar aberto para estudo e colaboração): **Manter MIT** não exige relicenciamento nem trabalho jurídico extra de transição.
- **Se quiser manter abertura permissiva com proteção mais clara de marca, `NOTICE` e patentes:** **Apache-2.0** é a alternativa permissiva mais comum em projetos com ecossistema Google/Firebase.
- **Se a prioridade for impedir que terceiros copiem o site e rodem uma versão comercial fechada:** **AGPL-3.0-only** cobre o uso em servidor web, mas exige revisão jurídica prévia de compatibilidade das dependências transitivas e do relicenciamento.
- **Se não desejar conceder licença de reutilização em versões futuras:** remover a licença open-source (adotando aviso de direitos reservados) restringe versões futuras, mantendo a ressalva sobre commits anteriores já publicados sob MIT.

## 4. Separação obrigatória: licença do código x direitos de terceiros

A escolha em `LICENSE` cobre **somente o código autoral do projeto**. Ela **não** concede direitos sobre:

1. **Dependências de software:** as 14 dependências diretas Python (`api/requirements.txt`) e o `Firebase JS SDK 11.10.0` estão listados com licenças verificadas em [NOTICE](../NOTICE). As **42 dependências transitivas** travadas em `api/requirements-lock.txt` e os pacotes Debian da imagem base `python:3.13-slim` ainda **não foram confirmados individualmente** (recomenda-se auditoria automatizada na CI).
2. **Fontes de dados de mercado e índices:** seguem termos e contratos próprios, detalhados em [FONTES_DE_MERCADO.md](FONTES_DE_MERCADO.md). Em especial, as 10 séries da **Mais Retorno** em `api/historico.py` (e os índices de ANBIMA, B3 e S&P DJI) **não têm licença de redistribuição pública** e exigem decisão própria.

## 5. Decisões pendentes exclusivas de Marcelo

1. **Licença definitiva do código:** confirmar se o repositório permanece sob **MIT** ou se versões futuras migrarão para outra licença (e quando fazer a mudança em `LICENSE`, após orientação jurídica se houver troca).
2. **Titular do copyright:** definir se o aviso em `LICENSE` e `NOTICE` continua como `marceloloiro100cm-netizen` ou passa para nome civil completo / outra titularidade.
3. **Contribuições de terceiros e IA (confirmar com advogado):** decidir se a regra padrão dos [Termos de Serviço do GitHub, Seção D.6](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) (*"entra e sai sob a mesma licença"*) é suficiente ou se deseja exigir DCO/CLA, além de validar o tratamento autoral de trechos assistidos por IA.
4. **Canal alternativo de segurança (opcional):** decidir se deseja incluir um e-mail dedicado em [SECURITY.md](../SECURITY.md) além do relato privado do GitHub (já ativo).
5. **Pendências correlatas antes da abertura gradual (G5):** decidir o destino de `api/historico.py` e confirmar o plano da `brapi.dev` ([FONTES_DE_MERCADO.md](FONTES_DE_MERCADO.md)), além de contratar o parecer jurídico humano sobre a Assessoria x CVM ([DOSSIE_CVM_ASSESSORIA.md](DOSSIE_CVM_ASSESSORIA.md)).
