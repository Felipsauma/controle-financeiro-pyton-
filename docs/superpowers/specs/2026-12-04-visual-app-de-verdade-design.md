# Visual "app de verdade"

Data: 2026-12-04 · Situação: aprovado no chat

## Objetivo

Tirar a cara de página gerada por IA (fundo quase preto, Bodoni com traço duplo,
linhas de jornal, vermelho e verde em tudo) e fazer o app parecer um app
instalado no celular. A tela inicial tem que responder de cara a pergunta
**quanto ainda dá para gastar até o próximo salário**, e lançar um gasto tem
que estar a um toque de distância.

Uso: pessoal, uma pessoa, principalmente no celular, na hora do gasto.

## Sistema de design (tokens)

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `--fundo` | `#F4F6F4` | `#14181A` | fundo da página |
| `--superficie` | `#FFFFFF` | `#1C2124` | grupos de lista, campos, barra de abas |
| `--texto` | `#16201B` | `#E8ECEA` | texto e valores de despesa |
| `--texto-suave` | `#5D6A64` | `#9AA6A0` | datas, ajudas, rótulos |
| `--linha` | `#DFE4E1` | `#2B3236` | separadores e bordas |
| `--marca` | `#0B5D44` | `#5FC79C` | botões, régua, links, receitas |
| `--marca-texto` | `#FFFFFF` | `#0D1F18` | texto sobre a marca |
| `--alerta` | `#B42318` | `#F27A6E` | atrasado, orçamento estourado, saldo negativo |
| `--atencao` | `#9A5B00` | `#E0A54A` | orçamento acima de 80% |

- As despesas usam `--texto` com "−" na frente. O vermelho só aparece em alerta.
- Fonte do sistema (`system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`), números tabulares.
  Tamanhos: 13, 15, 17, 22 e 34px. Pesos: 400, 600 e 700. Nada em maiúsculas decorativas.
- Espaçamento: 4, 8, 12, 16, 24, 32 e 48px. Cantos: 8px (botões e campos), 14px (grupos), redondo (botão "+").
- Sombra só na barra de abas e no botão "+". O resto se separa por fundo e linha.
- As cores das categorias (`--cat-1` a `--cat-6`) continuam, só como marcas pequenas.
- Sem Google Fonts: a CSP perde `fonts.googleapis.com` e `fonts.gstatic.com`.

## Telas

1. **Início (`/`)**: o destaque é a **régua do mês**. Em cima dela, "Livre até o salário"
   com o valor grande e "R$ X por dia". A régua vai do último salário até o próximo e marca hoje.
   Embaixo vêm: contas a pagar (atrasadas e as que vencem em 7 dias), os últimos 5 lançamentos
   com o link "Ver extrato" e uma linha com o saldo e o total guardado (cofrinho e metas).
2. **Extrato (`/extrato?mes=AAAA-MM|todos&q=`)**: tudo que hoje fica no Início com o mês:
   navegação ‹ ›, busca, lista por dia, resumo do mês (receitas, despesas, sobra),
   comparação com o mês anterior, barras por categoria com orçamento e o gráfico de 6 meses.
   O gráfico de pizza vira uma barra simples (gasto × sobra).
   `/?mes=...` ou `/?q=...` redirecionam para o Extrato, para links antigos continuarem valendo.
3. **Barra de abas** (celular, abaixo de 900px): Início, Extrato, Guardar (cofrinho) e Mais, mais o
   botão "+" que abre o Novo lançamento. No computador, o menu lateral continua.
4. **Novo lançamento**: o valor grande primeiro, depois as categorias como botões e o resto.
5. **Demais páginas**: o mesmo visual, sem mudar o que fazem.
6. **Sem estouro de largura** a partir de 375px.

Depois de salvar, editar ou remover: volta para o Extrato do mês quando a pessoa veio do Extrato
(o campo `voltar` tem um mês ou `todos`). Nos outros casos (Início, botão "+"), volta para o Início.

## Régua do mês (`financas.py`)

- `proximo_salario(dados, hoje) -> date`: o próximo dia (depois de hoje) do recorrente de receita
  da categoria "Salário". Se houver mais de um, usa o de maior valor. Sem recorrente de salário,
  vale o dia 1º do mês seguinte.
- `ultimo_salario(dados, hoje) -> date`: o mesmo dia, um mês antes do próximo.
- `livre_ate(dados, ate, hoje) -> float`: o saldo de todos os lançamentos com data antes de `ate`
  (com as contas a pagar e os agendados) menos `total_guardado(dados)`.
- `por_dia = livre / dias até ate` (no mínimo 1 dia). Com o livre negativo, mostra só o valor, em `--alerta`.

## Fora do escopo

Lançamento em 1 toque com sugestões, metas na régua e o planejamento detalhado do salário
(etapa 3).

## Revisão (04/12): calendário e paleta noturna

A pedido, o Início segue a imagem de referência que a pessoa mandou:

- **Paleta única, escura:** fundo `#1D1A2B`, superfície `#27233A`, texto `#F4F2FA`.
  Amarelo `#FFC94D` para hoje e para o que se toca; rosa `#FF6F91` para contas e alertas;
  menta `#7EE0B5` para o salário e o dinheiro que entra. Substitui a tabela de tokens acima.
- **Títulos** em Barlow Condensed (licença OFL, servida de `static/fontes/`, sem fonte externa).
- **Frase do mês:** "Sobram R$ X até o dia D." ou "Faltam R$ X para você chegar ao dia D.",
  com o saldo na conta, as contas e as entradas até lá.
- **Calendário:** uma etiqueta por dia, do último salário até o próximo. Hoje em amarelo,
  dia com conta em rosa (com o valor), salário em menta; dias passados viram pontos.
  `previstos_ate()` em `financas.py` lista o que ainda vai cair; a soma bate com `livre_ate()`.
- **Salário sem repetir:** o link "Tornar recorrente" abre a edição, que agora aceita "Repetir todo mês".
