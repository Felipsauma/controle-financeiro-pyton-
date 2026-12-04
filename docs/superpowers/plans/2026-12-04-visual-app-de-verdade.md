# Visual "app de verdade": plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Novo visual (tokens do spec), Início com a régua do mês, página Extrato e barra de abas.

**Architecture:** As regras da régua entram em `financas.py`, com testes. O `app_web.py` ganha a rota `/extrato`
(que leva o conteúdo mensal do Início) e um destino de volta que respeita de onde a pessoa veio.
O `static/estilo.css` é reescrito do zero sobre os tokens. Os templates mudam de marcação onde o layout pede.

**Tech Stack:** Flask/Jinja, CSS puro, `unittest`. Prints com o Edge headless para a revisão visual.

**Spec:** `docs/superpowers/specs/2026-12-04-visual-app-de-verdade-design.md`

## Global Constraints

- Tokens, tamanhos, espaçamentos e cantos exatamente como na tabela do spec. Nenhuma cor em hex fora do `:root` e do bloco escuro.
- Sem fontes externas. A CSP passa a ser `style-src 'self' 'unsafe-inline'` e `font-src 'self'`.
- Português do Brasil, frases curtas, sem maiúsculas decorativas, sem "·" juntando metadados.
- Todos os testes continuam passando (`.venv/Scripts/python.exe -m unittest`).
- Toda tela abre sem estouro de largura em 375px (`document.documentElement.scrollWidth <= 375`).

## Review Focus

1. Sem nenhum recorrente "Salário": a régua usa o dia 1º do mês seguinte e não quebra. (Teste na Task 1.)
2. Salário no dia 31 e mês curto: o próximo salário cai no último dia do mês. (Teste na Task 1.)
3. Livre negativo: aparece em alerta, sem "por dia" negativo. (Teste na Task 2.)
4. Voltar de uma edição feita a partir do Extrato leva de volta ao mesmo mês. (Teste na Task 2.)
5. Modo escuro e 375px: legível e sem rolagem horizontal. (Prints na Task 4.)

---

### Task 1: Régua do mês em `financas.py`

**Files:** Modify `financas.py` (nova seção "Régua do mês", depois do "Cofrinho"). Test: `test_financas.py` (classe `TesteReguaDoMes`).

**Produces:** `proximo_salario(dados, hoje=None) -> date`, `ultimo_salario(dados, hoje=None) -> date`, `livre_ate(dados, ate, hoje=None) -> float`.

- [ ] Testes: com recorrente "Salário" no dia 5 e hoje = 10/12, o próximo é 05/01 e o último é 05/12. No dia 5, o próximo é 05/01 (o de hoje já entrou). Sem recorrente, o próximo é 01/01 e o último é 01/12. Com dois salários, vale o de maior valor. Salário no dia 31 com hoje em 10/02 dá 28/02. `livre_ate` desconta pendentes e agendados antes da data, ignora o que vem depois e desconta o cofrinho e as metas.
- [ ] Rodar e ver falhar (`AttributeError`/`ImportError`). Implementar. Rodar e ver passar. Commit.

### Task 2: Início com a régua, página Extrato e destino de volta

**Files:** Modify `app_web.py` (`inicio`, nova `extrato`, `voltar_para` vira `destino_de_volta`), `templates/inicio.html` (reescrito), Create `templates/extrato.html`. Test: `test_app_web.py`.

- [ ] Testes que mudam: busca, agendado, orçamento, comparação e mês inválido passam a usar `/extrato`. O cofrinho espera "Livre até o salário" e "R$ 700,00" no Início. Testes novos:
  - `/?mes=2026-10` redireciona para `/extrato?mes=2026-10`;
  - o Início mostra no máximo 5 lançamentos e o link do Extrato;
  - livre negativo aparece com a classe `negativo` e sem "por dia";
  - editar com `voltar=<mês>` redireciona para `/extrato?mes=<mês do lançamento>`, e sem `voltar` redireciona para `/`.
- [ ] Ver falhar. Implementar: `inicio` calcula `proximo`, `ultimo`, `livre`, `por_dia` e a posição de hoje na régua (%); `extrato` recebe o código mensal atual. Os redirecionamentos usam `destino_de_volta(data)`. Os links "mês anterior/seguinte" e do resumo por mês apontam para `extrato`. Ver passar. Commit.

### Task 3: Sistema de design: `estilo.css`, `base.html` e macros

**Files:** Rewrite `static/estilo.css`. Modify `templates/base.html` (sem Google Fonts; barra de abas com Início, Extrato, Guardar e Mais; botão "+"; menu lateral com Extrato), `templates/_macros.html` (`dinheiro` sem o truque da vírgula do Bodoni; linha de lançamento com a despesa em `--texto`), `app_web.py` (CSP sem o Google). Test: `test_app_web.py`.

- [ ] Teste: a CSP não contém `googleapis`; a página tem `nav` com as 4 abas e o link para `/novo`; nenhum template referencia `fonts.googleapis`.
- [ ] Ver falhar. Escrever o CSS novo em seções: tokens (claro e escuro), base, topo, barra de abas e botão "+", menu lateral (≥900px), grupos de lista, régua, formulários (valor grande, botões de categoria, campos, opções), botões, avisos, barras de categoria, gráfico de 6 meses, tabela, páginas internas e `prefers-reduced-motion`. Ver passar. Commit.

### Task 4: Telas internas e revisão visual

**Files:** templates `formulario`, `pagar`, `contas`, `conta`, `cofrinho`, `metas`, `orcamentos`, `recorrentes`, `categorias`, `importar`, `importar_revisar`, `mais`, `entrar` e `expirou` (só a marcação que o layout novo pedir).

- [ ] Prints em 390px (claro e escuro) e 1366px de Início, Extrato, Novo, Mais, Cofrinho, Metas, Contas e Entrar, usando o servidor de demonstração (dados de exemplo, nunca os reais).
- [ ] Conferir `scrollWidth <= 375` em 375px em todas as páginas com o Edge headless (`--dump-dom` de uma página que escreve o valor) e corrigir o que estourar.
- [ ] Autocrítica contra o spec e os sinais de IA (creme, serifa de revista, maiúsculas decorativas, cards iguais em tudo, "·", "→"). Ajustar. Rodar a suíte. Commit.

### Task 5: Revisão final

- [ ] Revisor independente no branch inteiro (prints incluídos). Corrigir o que for Crítico ou Importante, com teste. Merge decidido pelo usuário.
