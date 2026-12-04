# Controle de Gastos

Programa em Python para controlar as finanças pessoais, usado pelo navegador (no celular ou no computador). Ele registra **despesas** (o dinheiro que sai) e **receitas** (o dinheiro que entra, como o salário), mostra o saldo e ajuda a ver para onde o dinheiro está indo.

Precisa do Python 3.9 ou mais novo e do Flask (`pip install -r requirements.txt`). No Windows, o jeito mais fácil é dar **dois cliques em `iniciar.bat`**: na primeira vez ele prepara o Python e instala o Flask sozinho, depois abre o programa e a página no navegador.

## Usar no celular, em casa

1. No computador, rode `python app_web.py` (ou `iniciar.bat`) e crie uma senha de pelo menos 8 caracteres. Ela só é pedida na primeira vez: fica guardada em `config-web.json`, que tem apenas um resumo (hash scrypt) da senha, nunca a senha em si. Para trocar, rode `python app_web.py --nova-senha`. A senha também pode vir da variável de ambiente `CONTROLE_SENHA`.
2. O terminal mostra um endereço como `http://192.168.0.10:5000`. Abra esse endereço no navegador do celular, que precisa estar no **mesmo Wi-Fi**. Na primeira vez, o Windows pode perguntar se o Python pode usar a rede: permita em **redes privadas**.
3. Digite a senha. O celular fica conectado por 90 dias, mesmo que o programa seja fechado e aberto de novo. Trocar a senha desconecta todos os aparelhos.
4. No iPhone, toque em **Compartilhar → Adicionar à Tela de Início**. A página ganha um ícone e abre em tela cheia, como um app.

Desse jeito, a página funciona só enquanto o programa estiver aberto no computador. Para usar fora de casa, veja a próxima seção.

## Usar de qualquer lugar (PythonAnywhere)

Para lançar gastos no celular fora de casa, o programa pode ficar num servidor gratuito, com endereço próprio e HTTPS (cadeado).

1. Crie uma conta gratuita em pythonanywhere.com. O endereço será `seunome.pythonanywhere.com`.
2. Abra um **Bash console** (aba Consoles) e baixe o código:
   `git clone <endereço do seu repositório> controle`
3. Crie o ambiente e instale o Flask:
   `cd controle && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
4. Crie a senha (mínimo de 8 caracteres): `.venv/bin/python app_web.py --nova-senha --so-senha`
5. Para levar os dados do computador: envie o seu `gastos.db` (ou o `gastos.json` antigo) para a pasta `controle` pela aba **Files**. Na primeira abertura, o JSON é convertido sozinho.
6. Na aba **Web**: *Add a new web app* → *Manual configuration* → a versão de Python do seu console.
   - **Virtualenv:** `/home/seunome/controle/.venv`
   - **WSGI configuration file:** apague o conteúdo e deixe só:
     ```python
     import os, sys
     sys.path.insert(0, "/home/seunome/controle")
     os.environ["CONTROLE_HTTPS"] = "1"
     from wsgi import application
     ```
   - **Force HTTPS:** ligado.
   - Clique em **Reload**.
7. Abra `https://seunome.pythonanywhere.com` no celular, entre e use **Adicionar à Tela de Início**.

No plano gratuito, o site fica no ar por 3 meses: entre na aba **Web** e clique em **Run until 3 months from today** antes de vencer (o PythonAnywhere avisa por e-mail). Os backups diários ficam na pasta `backups/` do servidor. Para trazer uma cópia, baixe pela aba **Files**.

## Funcionalidades

- **Despesas e receitas**, com categorias diferentes para cada tipo.
- **Valores do jeito brasileiro**: `25,90`, `1.234,56` e `1.500` (mil e quinhentos) funcionam, e `1234.56` também. Textos que não são número (como `nan` ou `inf`) são recusados.
- **Categorias personalizadas**: crie as suas (por exemplo "Pets" ou "Assinaturas") ou remova as que não usa. Uma categoria com lançamentos não pode ser removida. Os ícones das categorias podem ser trocados em Mais → Categorias.
- **Saldo atual** e total de receitas e despesas do mês. Lançamentos com data futura aparecem como "agendado" e não entram no saldo atual, nem as contas a pagar que ainda não foram pagas; o saldo previsto, contando com eles, aparece ao lado.
- **Navegação por mês** (‹ Outubro de 2026 ›) ou visão de todo o período.
- **Busca** por descrição ou categoria. A busca ignora acentos e maiúsculas: "salario" encontra "Salário".
- **Orçamento por categoria**: você define um limite mensal, por exemplo "Lazer: R$ 300". A barra fica ocre quando passa de 80% do limite e vermelha quando estoura.
- **Lançamentos recorrentes**: marque "Repetir todo mês" (por exemplo, no salário e no aluguel) e o programa cria o lançamento sozinho todo mês. Se o programa ficar meses sem ser aberto, ele cria todos os meses que faltaram. Ao editar um deles (o aluguel subiu, por exemplo), dá para aplicar a mudança aos próximos meses. Em Mais → Recorrentes dá para ver a lista e parar de repetir qualquer um.
- **Compras parceladas**: lance "TV, R$ 2.400 em 10x" e as 10 parcelas são criadas, uma em cada mês. Os centavos que sobram da divisão vão para as primeiras parcelas. Ao remover uma parcela, dá para remover também as seguintes.
- **Contas a pagar**: marque "Ainda não paguei" numa despesa. Ela aparece na página inicial (em vermelho se estiver atrasada) e só entra no saldo atual quando você toca em **Paguei**. Uma conta a pagar que se repete todo mês (aluguel, luz) volta todo mês como conta a pagar.
- **Contas e cartões**: cadastre conta corrente, dinheiro e cartão de crédito e escolha em qual deles cada lançamento foi feito. No cartão, informe o dia em que a fatura fecha e o dia do vencimento: o programa mostra a fatura de cada mês e quanto do limite ainda está livre, contando as parcelas futuras.
- **Cofrinho**: guarde e retire dinheiro quando quiser, sem precisar de um objetivo. Cada movimento fica no histórico. A página inicial mostra quanto está guardado, no cofrinho e nas metas, e quanto sobra livre para gastar.
- **Metas de economia**: "Viagem: juntar R$ 5.000 até julho". Mostra quanto já foi guardado, quanto falta e quanto guardar por mês para chegar no prazo.
- **Comparação com o mês anterior**: quanto você gastou a mais ou a menos no mês, no total e em cada categoria.
- **Gráficos**: para onde foi o dinheiro e a evolução de receitas e despesas nos últimos 6 meses.
- **Importar o extrato do banco** (OFX ou CSV): antes de salvar, você confere cada lançamento, escolhe a categoria (o programa sugere a mesma usada da última vez para aquela descrição) e os que parecem já estar na lista vêm desmarcados.
- **Desfazer**: ao remover um lançamento, aparece o botão Desfazer.
- **Exportar para Excel** (CSV com `;` e vírgula decimal, que abre direto no Excel em português).
- **Backup automático**: antes de gravar por cima dos dados, o programa guarda uma cópia do dia na pasta `backups/` (os últimos 30 dias).
- **Visual inspirado nas cédulas do Real**: o saldo aparece como uma nota (azul, ou vermelha quando fica negativo), com gráfico de rosca das despesas e tema escuro automático.

## Organização do código

```
banco.py            banco de dados SQLite: tabelas, transações, versão e backup
financas.py         regras do programa: validar, calcular, orçamentos, categorias,
                    recorrentes, parcelas, contas e cartões, metas, importação e
                    exportação (nenhuma tela)
app_web.py          o app (Flask), usa financas.py
wsgi.py             ponto de entrada para o servidor (PythonAnywhere)
iniciar.bat         abre o app com dois cliques (Windows)
requirements.txt    bibliotecas necessárias (só o Flask)
templates/          as páginas
static/             o visual (estilo.css, com tema escuro) e confirmar.js
test_banco.py       testes automáticos de banco.py
test_financas.py    testes automáticos de financas.py
test_app_web.py     testes automáticos do app
gastos.db           os dados (criado automaticamente)
config-web.json     senha (resumo) e chave do app (criado automaticamente)
backups/            uma cópia dos dados por dia, dos últimos 30 dias (criada automaticamente)
```

Separar as **regras** (`financas.py`) da **tela** (`app_web.py`) e do **banco** (`banco.py`) permite testar as regras sem abrir nenhuma página e trocar a forma de guardar os dados sem mexer nelas.

## Segurança dos dados

- Os dados ficam num banco SQLite. Cada gravação é uma transação: se algo der errado no meio, nada fica pela metade.
- Se duas páginas gravarem ao mesmo tempo, a segunda é recusada com um aviso, em vez de apagar o que a primeira gravou.
- Na primeira abertura, o `gastos.json` da versão antiga é passado para o banco e guardado como `gastos-migrado.json`. Se só alguns itens dele estiverem inválidos, o programa aproveita o resto e avisa quantos foram ignorados.
- Se o banco estiver estragado, ele **não é apagado**: o programa o renomeia para `gastos-corrompido-<data>.db`, avisa e começa vazio. As cópias dos dias anteriores continuam em `backups/`.
- Os valores são guardados e somados em centavos (números inteiros), então os totais não acumulam erros de arredondamento.
- Senha: guardada só como resumo (scrypt). Depois de 5 erros seguidos, o login fica bloqueado por 15 minutos, mesmo que o programa seja reaberto. Senhas novas precisam de pelo menos 8 caracteres.
- Todos os formulários levam um código secreto (proteção CSRF), e o servidor envia cabeçalhos que impedem a página de ser embutida em outros sites ou de carregar código de fora.

## Testes

```
python -m unittest -v
```

`test_banco.py` cobre o banco (gravar e ler todos os campos, centavos, ids, versão, cópia). `test_financas.py` cobre as regras: validação de valores e datas, formatação em reais, saldos, agendados, busca, orçamentos, categorias, recorrentes (incluindo o dia 31 em fevereiro e anos bissextos), parcelas, contas a pagar, faturas, metas, cofrinho, importação de extratos, backup diário, exportação e a migração do `gastos.json` antigo. `test_app_web.py` cobre as páginas: senha e bloqueio, lançamentos, desfazer, cartões, metas, cofrinho, importação, proteção CSRF e cabeçalhos de segurança. Os testes usam pastas temporárias, que são apagadas no final, e nunca alteram os seus dados. Se o Flask não estiver instalado, os testes das páginas são pulados.
