# Etapa 1 — Banco de dados, segurança e revisão

Data: 2026-12-04 · Situação: aguardando revisão

## Objetivo

Deixar o Controle de Gastos pronto para uso diário, no celular, de qualquer
lugar: dados num banco SQLite, app seguro para ficar na internet
(PythonAnywhere) e código revisado. Esta é a primeira de três etapas:

1. **Base** (este documento): banco, segurança, revisão, publicação.
2. Dia a dia: lançamento rápido e revisão do visual no celular.
3. Planejar o salário: quanto já está comprometido e quanto dá para gastar por dia.

**Critério de sucesso desta etapa:** o app roda no PythonAnywhere com HTTPS,
os dados atuais foram migrados sem perda, os testes (os antigos e os novos) passam, e as
falhas de segurança da revisão estão corrigidas.

## Decisões já tomadas

- **SQLite** como banco (sem serviço externo). Mesmo código no PC e no servidor.
- **Hospedagem:** PythonAnywhere, plano gratuito.
- **Uso individual:** uma pessoa, uma senha.
- **Versões de janela (`app_gastos.py`) e de terminal (`controle_gastos.py`)
  são removidas.** A versão do navegador é a única. Elas continuam no histórico do git.
- **Caminho "A":** tabelas de verdade, mas `financas.py` continua trabalhando
  com o mesmo dicionário `dados`. Só carregar/salvar mudam por dentro.

## 1. Banco (`banco.py`)

Módulo novo, responsável só por ler e gravar no SQLite. Não sabe nada de telas
nem de regras de negócio.

### Tabelas

| Tabela | Colunas |
|---|---|
| `lancamentos` | `id INTEGER PK`, `tipo`, `descricao`, `centavos INTEGER`, `categoria`, `data TEXT (AAAA-MM-DD)`, `recorrente`, `compra`, `parcela`, `conta`, `pendente INTEGER (0/1)` |
| `recorrentes` | `id TEXT PK`, `tipo`, `descricao`, `centavos`, `categoria`, `dia`, `ultimo_mes`, `conta`, `pendente` |
| `contas` | `id TEXT PK`, `nome`, `tipo`, `fechamento`, `vencimento`, `limite_centavos` |
| `metas` | `id TEXT PK`, `nome`, `alvo_centavos`, `guardado_centavos`, `prazo` |
| `cofrinho` | `id TEXT PK`, `data`, `centavos` (negativo = retirada), `descricao` |
| `categorias` | `tipo`, `nome`, `posicao`, PK (`tipo`, `nome`) |
| `icones` | `categoria TEXT PK`, `icone` |
| `orcamentos` | `categoria TEXT PK`, `limite_centavos` |
| `controle` | `chave TEXT PK`, `valor TEXT` (versão dos dados, versão do esquema, tentativas de login) |

- `CHECK` nas colunas para o banco recusar valores inválidos: tipo, valor > 0, formato da data.
- A ordem da lista de categorias vem de `posicao`, porque a cor de cada categoria depende dela.
- Campos opcionais (`recorrente`, `compra`, `parcela`, `conta`, `pendente`; em contas,
  `fechamento`, `vencimento` e `limite`; em metas, `prazo`) ficam `NULL` no banco quando
  não existem e **não aparecem** no dicionário ao carregar, como hoje: `pendente` só
  aparece quando é verdadeiro. Assim, as regras que usam `l.get(...)` continuam iguais.

### Interface

```python
carregar_dados(caminho=None) -> dict      # mesmo formato de hoje + "id" em cada lançamento
salvar_dados(dados, caminho=None)         # uma transação: grava tudo ou nada
backup_do_dia(caminho=None, hoje=None)    # cópia diária em backups/, guarda 30
```

- `carregar_dados` guarda a **versão** lida (um número na tabela `controle`).
  `salvar_dados` confere essa versão dentro da transação (`BEGIN IMMEDIATE`). Se ela
  mudou, lança `DadosAlteradosPorFora` (a mesma exceção de hoje) e não grava nada.
  Se não mudou, regrava as tabelas e soma 1 à versão.
- A versão lida fica guardada **no próprio dicionário**: `carregar_dados` devolve um
  `Dados` (subclasse de `dict` com o atributo `versao`), e não uma variável global. Assim
  cada pedido do Flask tem a sua, e `Dados` continua igual a um `dict` comum
  com o mesmo conteúdo.
- Lançamentos novos (sem `id`) recebem um `id` do banco ao salvar.
- Conversão de reais (float, 2 casas) para centavos (int) acontece só aqui, na fronteira.
- `financas.carregar_dados` e `financas.salvar_dados` passam a chamar `banco.py`.
  A validação item a item que existe hoje (`_ler_conteudo`) continua sendo usada
  na migração do JSON.
- O banco usa o modo de diário padrão do SQLite, e não o WAL, porque o PythonAnywhere guarda
  os arquivos num disco de rede, onde o WAL não é recomendado. Cada conexão é fechada logo
  depois do uso (no Windows, um arquivo aberto não pode ser renomeado).
- Arquivo do banco: `gastos.db` ao lado do código, ou o caminho na variável
  de ambiente `CONTROLE_BANCO`.

### Migração do JSON

Na primeira abertura, se `gastos.json` existe e o banco não existe ou ainda não
recebeu nenhum dado (versão 0; ele pode existir só com o contador de senhas erradas):

1. Lê o JSON com as regras atuais, que já aproveitam o que é válido e avisam o que foi ignorado.
2. Grava tudo no banco numa transação.
3. Renomeia `gastos.json` para `gastos-migrado.json`. Nada é apagado.

A migração grava primeiro num arquivo temporário (`gastos.db.migrando`), que só no fim
substitui o banco. Se falhar no meio, o temporário é apagado e o JSON continua intacto.
Um lançamento antigo com `"recorrente": true` que não pôde ser ligado a nenhum
recorrente recebe um id novo, que não aponta para nenhum recorrente. É o mesmo estado
de um recorrente que foi parado.

### Banco corrompido

Se o SQLite não abrir (`sqlite3.DatabaseError`), o arquivo é renomeado para
`gastos-corrompido-<data>.db` e o app avisa e começa vazio. É o mesmo
comportamento de hoje com o JSON. O backup do dia anterior continua em `backups/`.

## 2. App web (`app_web.py`)

- **Identificar lançamentos pelo `id`.** As rotas `/editar/<id>`, `/remover/<id>` e `/pagar/<id>`
  deixam de usar posição na lista mais `chave_do_lancamento`. Se o `id` não
  existe, aparece o mesmo aviso de hoje ("Esse lançamento mudou ou foi removido...").
- **Desfazer:** o cookie guarda os lançamentos removidos com o `id`, e o desfazer
  os recoloca com o mesmo `id` (se ainda não existirem).
- A trava (`threading.Lock`) continua. A versão no banco protege contra
  mais de um processo do servidor ao mesmo tempo.

## 3. Segurança

| Item | O que muda |
|---|---|
| Login | Bloqueio de 15 min depois de **5 erros seguidos**. O contador e o horário do bloqueio ficam na tabela `controle`, então sobrevivem a um reinício. Um acerto zera o contador. Durante o bloqueio, a página diz quanto tempo falta. |
| Senha | Mínimo de **8 caracteres** ao criar ou trocar. Uma senha antiga mais curta continua funcionando, e o app sugere trocar. |
| CSRF | Token aleatório na sessão. O `base.html` disponibiliza o token e cada `<form method="post">` envia um campo escondido. Um `before_request` recusa POST sem token válido (erro 400 com uma mensagem amigável). |
| Cookies | `HttpOnly` sempre. `Secure` quando `CONTROLE_HTTPS=1` (no PythonAnywhere). |
| Cabeçalhos | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin` e uma `Content-Security-Policy` que libera só o próprio site e o Google Fonts. Os 5 `onclick`/`onsubmit="return confirm(...)"` dos templates viram `data-confirmar="..."`, tratados por `static/confirmar.js`, porque a CSP bloqueia código JavaScript escrito direto no HTML. |
| Configuração | A senha (hash) e a chave secreta continuam em `config-web.json`, ou vêm de `CONTROLE_SENHA` e `CONTROLE_CHAVE`. |

## 4. Publicação

- `wsgi.py`: cria o app lendo a configuração (o PythonAnywhere aponta para ele).
- `python app_web.py` continua servindo para usar no PC ou no Wi-Fi de casa.
- README ganha um passo a passo: criar a conta, enviar o código (git clone),
  criar o virtualenv, configurar o WSGI e as variáveis, definir a senha (`--nova-senha`)
  e lembrar de renovar o app a cada 3 meses.
- O banco, a configuração e os backups ficam fora do git (`.gitignore` atualizado com `*.db`).

## 5. Limpeza e revisão de bugs

- Remover `app_gastos.py` e `controle_gastos.py`, e atualizar o README e as docstrings
  que citam essas versões.
- Remover de `financas.py` o que só servia para o JSON: `_versoes`, a troca de
  arquivo temporário e a conferência por data de modificação.
- Revisar `financas.py` e `app_web.py` atrás de bugs (cálculos de data, parcelas, fatura,
  limites, entradas inválidas). Cada bug confirmado ganha um teste que falha antes
  da correção.
- `requirements.txt` continua só com o Flask. Criar um `.venv` local com o Flask
  instalado para os testes web voltarem a rodar.

## 6. Testes

Os testes de hoje continuam passando (adaptados onde citam o JSON ou índices). Testes novos:

- Salvar e carregar o banco devolve exatamente o mesmo dicionário (todos os campos).
- Valores em centavos: 0,10 + 0,20 é gravado e lido como 0,30.
- Migração: o JSON vira banco, o arquivo é renomeado e os itens inválidos são ignorados com aviso.
- Migração que falha deixa o JSON intacto e não cria um banco pela metade.
- Banco corrompido: o arquivo é renomeado e o app começa vazio.
- Dois salvamentos com a mesma versão: o segundo lança `DadosAlteradosPorFora`.
- Backup diário: cria uma cópia por dia e mantém só 30.
- Login: o 6º erro bloqueia, o bloqueio sobrevive a um novo `criar_app`, e um acerto zera o contador.
- CSRF: POST sem token recebe 400, e com token funciona.
- Editar e remover por `id`, e desfazer recoloca o mesmo `id`.
- Cabeçalhos de segurança presentes.

## Fora do escopo desta etapa

Lançamento rápido, mudanças de visual, planejamento do salário (etapas 2 e 3),
mais de um usuário, aplicativo nativo, sincronização offline.
