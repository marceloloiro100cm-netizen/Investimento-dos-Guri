# Design System — Investimento dos Guri (V2-25)

Guia de tokens, componentes reutilizáveis, responsividade e acessibilidade (WCAG 2.2 AA) do aplicativo **Investimento dos Guri**. Público principal: investidores iniciantes em computador (desktop primeiro), com experiência preservada no celular.

## 1. Princípios

1. **Desktop primeiro, celular preservado:** menu lateral fixo a partir de `1024px`; abas horizontais no topo abaixo disso.
2. **Sem build obrigatório:** CSS nativo em `web/css/app.css` e ES Modules nativos em `web/js/components/`.
3. **Acessibilidade WCAG 2.2 AA:** contraste mínimo de `4,5:1` para texto normal e `3:1` para bordas de campos e componentes gráficos; nunca depender só de cor.
4. **Teclado completo:** todos os controles operáveis sem mouse, foco visível (`3px solid var(--foco)`), restauração de foco ao fechar diálogos.
5. **Menos movimento:** respeitar `prefers-reduced-motion: reduce` em animações e rolagem.
6. **Gráficos com tabela:** toda representação gráfica acompanha valores legíveis ou tabela equivalente.
7. **Clareza para iniciantes:** frases curtas, termos explicados no glossário, "Como chegou" nos indicadores e aviso claro onde o valor é estimado.

## 2. Tokens CSS (`web/css/app.css`)

Todos os tokens semânticos são definidos em `:root` (tema claro) e redefinidos em `@media (prefers-color-scheme: dark)` (tema escuro):

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `--fundo` | `#f3f5f7` | `#0f1a24` | Fundo geral da página |
| `--cartao` | `#ffffff` | `#172430` | Superfície de cartões |
| `--tinta` | `#14212e` | `#e6edf3` | Texto principal |
| `--suave` | `#5b6b7a` | `#a7b6c4` | Texto secundário e rótulos |
| `--linha` | `#dde3e8` | `#2b3b49` | Divisores e bordas sutis |
| `--borda-campo` | `#7b8a97` | `#6f8396` | Borda de inputs/selects (contraste ≥ 3:1) |
| `--foco` | `#1d4e6f` | `#8fc7f0` | Contorno `:focus-visible` (3px) |
| `--marca` | `#12304a` | `#1d4e6f` | Cor primária (topo, botão primário) |
| `--marca-2` | `#1d4e6f` | `#8fc7f0` | Links e destaques secundários |
| `--marca-texto` | `#12304a` | `#a9d1ee` | Cor da marca usada como texto |
| `--acento` | `#1f7a63` | `#3fb68f` | Acento positivo / barras |
| `--acento-claro` | `#e3f2ec` | `#173a30` | Fundo de sucesso / prévia |
| `--acento-tinta` | `#175c4a` | `#8fe0c2` | Texto positivo / sucesso |
| `--ouro` | `#b8902f` | `#b8902f` | Destaque secundário |
| `--ouro-claro` | `#f8efd7` | `#3a3015` | Fundo de etiqueta neutra/ouro |
| `--ouro-tinta` | `#7a5d14` | `#ecd08a` | Texto sobre `--ouro-claro` |
| `--perigo` | `#b4462f` | `#f2937c` | Erro, valor negativo, ação destrutiva |
| `--perigo-claro` | `#fbece8` | `#3c211b` | Fundo de aviso de erro |
| `--alerta` | `#8a6a12` | `#ecd08a` | Texto de alerta / atenção |
| `--alerta-claro` | `#fbf3dc` | `#362c13` | Fundo de alerta |
| `--info` | `#19405e` | `#b5d6f2` | Texto informativo |
| `--info-claro` | `#e9f1f8` | `#182d3f` | Fundo informativo |
| `--campo` | `#ffffff` | `#0f1a24` | Fundo de campos e botão secundário |
| `--superficie` | `#f8fafb` | `#1c2a37` | Faixa interna / hover de tabela |
| `--neutro` | `#eef2f5` | `#243341` | Fundo de etiquetas neutras e esqueletos |
| `--raio` | `12px` | `12px` | Raio padrão de cartões |
| `--sombra` | `0 1px 2px ...` | `0 1px 2px ...` | Elevação suave de cartões |

## 3. Resoluções e zoom obrigatórios

Todas as telas devem operar **sem rolagem lateral** (`scrollWidth <= clientWidth`), sem sobreposição de elementos e sem esconder ações principais nas larguras:

- `1920×1080` (desktop amplo)
- `1366×768` (notebook comum)
- `1024×768` (desktop compacto com menu lateral)
- **Zoom 200%** em desktop (largura CSS efetiva `640px` a `683px`, sem rolagem lateral)
- `390×844` (celular)

## 4. Componentes reutilizáveis (`web/js/components/`)

- `web/js/components/kpi.js`: `cartaoKpi({ rotulo, valor, nota, detalhe })` — cartão de indicador com `tabular-nums`, valor borrável em modo privacidade e bloco expansível "Como chegou".
- `web/js/components/estado.js`:
  - `estadoCarregando(texto)` — esqueleto acessível (`aria-busy="true"`, texto para leitor de tela).
  - `estadoVazio({ mensagem, rotuloAcao, href, aoClicar })` — mensagem clara com próxima ação.
  - `estadoErro({ mensagem, aoTentarDeNovo })` — alerta com botão "Tentar de novo".
  - `avisoDesatualizado(texto)` — faixa de aviso para premissas ou dados defasados.
- `web/js/components/modal.js`: `abrirDialogo({ titulo, corpo, acoes, role })` — diálogo modal nativo `<dialog>` com foco inicial seguro e restauração de foco ao elemento de origem ao fechar.
- `web/js/components/index.js`: ponto único de exportação dos componentes.

## 5. Verificação automatizada

- `tests/test_design_system.py`: valida paridade de tokens entre `web/css/app.css` e este documento, redefinição no tema escuro, presença de `:focus-visible` e `prefers-reduced-motion`, sintaxe dos componentes e teste no Chromium nas resoluções `1920×1080`, `1366×768`, `1024×768`, `390×844` e **zoom 200%**.
- `tests/e2e_navegador.py`: valida as resoluções e o zoom de 200% também no job de navegador do CI.
