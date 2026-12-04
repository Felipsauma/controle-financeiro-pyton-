# Etapa 1 — Banco SQLite, segurança e revisão: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar o `gastos.json` por um banco SQLite, deixar o app web seguro para ficar na internet (PythonAnywhere), remover as versões de janela e de terminal, e corrigir os bugs encontrados.

**Architecture:** Um módulo novo, `banco.py`, só lê e grava no SQLite (tabelas de verdade, dinheiro em centavos, uma transação por gravação, versão para detectar conflito). `financas.carregar_dados` e `financas.salvar_dados` passam a usar o `banco.py`, devolvendo e recebendo o mesmo dicionário de hoje, então as regras de `financas.py` não mudam. O `app_web.py` passa a identificar lançamentos pelo `id` do banco e ganha CSRF, bloqueio de login, cabeçalhos de segurança e um `wsgi.py`.

**Tech Stack:** Python 3.13 (mínimo 3.9), `sqlite3` da biblioteca padrão, Flask ≥ 3.0, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-04-etapa1-banco-seguranca-design.md`

## Global Constraints

- Única dependência externa: Flask (`requirements.txt` continua só com `flask>=3.0`).
- Python ≥ 3.9: nada de `match`, nada de `X | Y` em tipos em tempo de execução.
- Todo texto visível ao usuário, comentário e docstring em **português do Brasil**, no tom atual do código (frases simples, explicando o porquê).
- Dinheiro no banco sempre em **centavos inteiros**. Fora do banco, o dicionário continua com reais em `float` de 2 casas.
- O formato do dicionário `dados` não muda (veja a docstring de `financas.py`), exceto que cada lançamento carregado ganha `"id"` (int).
- Nenhuma conexão SQLite fica aberta depois da função que a abriu (`contextlib.closing`), porque o Windows não renomeia arquivos abertos.
- Sem modo WAL. Usar o diário padrão do SQLite.
- Nomes de tabela em SQL só a partir de constantes. Valores sempre por parâmetro `?`.
- Ambiente de testes: `.venv` na raiz do projeto, com Flask instalado. Comando de teste: `.venv/Scripts/python.exe -m unittest -v` (Windows/Git Bash).
- Commits terminam com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Branch: `etapa1-banco-seguranca` (já existe).

## Review Focus

1. **Um `gastos.json` real, com campos antigos (`"recorrente": true`, itens inválidos), migrado na primeira abertura**: tudo que é válido aparece, nada é apagado e o JSON fica guardado como `gastos-migrado.json`. Teste na Task 2 (`test_migra_arquivo_antigo_com_recorrente_sem_id`).
2. **Senha errada antes da primeira abertura com dados** (o banco passa a existir só com o contador de senhas): a migração do JSON ainda acontece. Teste na Task 2 (`test_migra_mesmo_com_banco_so_com_controle`).
3. **Link de edição velho** (lançamento removido, ou id que nunca existiu): mostra o aviso e não altera nada, inclusive depois que o desfazer recoloca o lançamento. Teste na Task 3 (`test_editar_id_que_nao_existe` e `test_desfazer_mantem_o_mesmo_id`).
4. **Formulário enviado depois que a sessão mudou** (por exemplo, entrou de novo em outra aba): o POST sem o token certo recebe 400 com uma página amigável, não um erro genérico. Teste na Task 4 (`test_post_sem_token_e_recusado`).
5. **Entradas malformadas nos formulários de importação** (`quantidade=abc` ou um número enorme): não podem dar erro 500. Teste na Task 7 (`test_importar_quantidade_invalida`).

---

## Mapa de arquivos

| Arquivo | Responsabilidade | Ação |
|---|---|---|
| `banco.py` | Ler e gravar no SQLite: esquema, conversão de centavos, versão, ids, controle, backup | Criar |
| `test_banco.py` | Testes do `banco.py` | Criar |
| `financas.py` | Regras. `carregar_dados` e `salvar_dados` passam a usar o banco, mais a migração do JSON e o backup diário | Modificar |
| `test_financas.py` | Testes de arquivo adaptados ao banco, mais migração | Modificar |
| `app_web.py` | Rotas por id, CSRF, cabeçalhos, bloqueio de login, `app_da_configuracao` | Modificar |
| `test_app_web.py` | Cliente com token CSRF, testes por id, segurança | Modificar |
| `templates/*.html` | `ident` no lugar de `indice`/`c`, campo CSRF, `data-confirmar` | Modificar |
| `templates/expirou.html` | Página do erro 400 de CSRF | Criar |
| `static/confirmar.js` | Pede confirmação nos formulários com `data-confirmar` | Criar |
| `wsgi.py` | Ponto de entrada do PythonAnywhere | Criar |
| `app_gastos.py`, `controle_gastos.py` | Versões aposentadas | Remover |
| `README.md`, `.gitignore`, `iniciar.bat` | Documentação, ignorar o banco, atalho | Modificar |

---

### Task 0: Ambiente de testes

**Files:** nenhum arquivo do projeto (o `.venv/` já está no `.gitignore`).

- [ ] **Step 1: Criar o ambiente e instalar o Flask**

```bash
cd "c:/Users/rmcsa/Downloads/trabalho em pyton"
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

- [ ] **Step 2: Rodar os testes atuais (linha de base)**

Run: `.venv/Scripts/python.exe -m unittest`
Expected: `Ran 120 tests` e `OK`, sem `skipped`. Se algum teste falhar aqui, pare e reporte: é um bug que já existia, e entra na Task 7.

(Sem commit: nada versionado mudou.)

---

### Task 1: `banco.py`, leitura e gravação no SQLite

**Files:**
- Create: `banco.py`
- Test: `test_banco.py`

**Interfaces:**
- Produces:
  - `banco.VersaoDiferente(Exception)`
  - `banco.ler(caminho) -> tuple[dict, int]`: `(conteudo, versao)`. `conteudo` tem as chaves `lancamentos, orcamentos, recorrentes, categorias ({"despesa": [...], "receita": [...]}), icones, contas, metas, cofrinho`. Lança `sqlite3.DatabaseError` se o arquivo não for um banco.
  - `banco.versao(caminho) -> int`: 0 se nunca gravou dados. Lança `sqlite3.DatabaseError`.
  - `banco.gravar(caminho, dados, versao_esperada=None) -> int`: nova versão. Lança `VersaoDiferente` e `ValueError` (valor não finito). Escreve o `"id"` nos lançamentos novos, no próprio dicionário.
  - `banco.ler_controle(caminho, chave, padrao=None) -> str | None`: não cria o arquivo.
  - `banco.gravar_controle(caminho, valores: dict) -> None`
  - `banco.copiar(caminho, destino) -> None`

- [ ] **Step 1: Escrever os testes que falham**

Criar `test_banco.py`:

```python
"""
Testes automáticos do banco de dados (banco.py).

Como rodar:  python -m unittest -v
Cada teste usa uma pasta temporária, apagada no final.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

import banco


def vazio():
    return {"lancamentos": [], "orcamentos": {}, "recorrentes": [],
            "categorias": {"despesa": ["Alimentação", "Lazer"], "receita": ["Salário"]},
            "icones": {}, "contas": [], "metas": [], "cofrinho": []}


def completo():
    dados = vazio()
    dados["lancamentos"] = [
        {"tipo": "despesa", "descricao": "Almoço", "valor": 25.9, "categoria": "Alimentação",
         "data": "2026-10-15"},
        {"tipo": "despesa", "descricao": "TV (1/2)", "valor": 1200.0, "categoria": "Lazer",
         "data": "2026-10-16", "compra": "c1", "parcela": "1/2", "conta": "k1", "pendente": True},
        {"tipo": "receita", "descricao": "Salário", "valor": 3500.0, "categoria": "Salário",
         "data": "2026-10-05", "recorrente": "r1"},
    ]
    dados["recorrentes"] = [
        {"id": "r1", "tipo": "receita", "descricao": "Salário", "valor": 3500.0,
         "categoria": "Salário", "dia": 5, "ultimo_mes": "2026-10"},
        {"id": "r2", "tipo": "despesa", "descricao": "Luz", "valor": 150.0, "categoria": "Lazer",
         "dia": 10, "ultimo_mes": "2026-10", "conta": "k1", "pendente": True},
    ]
    dados["orcamentos"] = {"Lazer": 300.0}
    dados["icones"] = {"Lazer": "🎮"}
    dados["contas"] = [
        {"id": "k1", "nome": "Nubank", "tipo": "cartao", "fechamento": 3, "vencimento": 10, "limite": 2000.0},
        {"id": "k2", "nome": "Carteira", "tipo": "dinheiro"},
    ]
    dados["metas"] = [{"id": "m1", "nome": "Viagem", "alvo": 5000.0, "guardado": 0.0, "prazo": "2027-07"},
                      {"id": "m2", "nome": "Reserva", "alvo": 1000.0, "guardado": 250.5}]
    dados["cofrinho"] = [{"id": "x1", "data": "2026-10-01", "valor": 200.0, "descricao": "Sobra"},
                         {"id": "x2", "data": "2026-10-02", "valor": -50.0, "descricao": "Retirado"}]
    return dados


class ComBanco(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.caminho = self.pasta / "gastos.db"


class TesteLerEGravar(ComBanco):
    def test_banco_novo_comeca_vazio_na_versao_zero(self):
        conteudo, versao = banco.ler(self.caminho)
        self.assertEqual(versao, 0)
        self.assertEqual(conteudo["lancamentos"], [])
        self.assertEqual(conteudo["categorias"], {"despesa": [], "receita": []})

    def test_grava_e_le_todos_os_campos(self):
        dados = completo()
        banco.gravar(self.caminho, dados)
        conteudo, versao = banco.ler(self.caminho)
        self.assertEqual(versao, 1)
        self.assertEqual(conteudo, dados)  # os ids novos foram escritos em 'dados' também

    def test_campos_opcionais_ausentes_continuam_ausentes(self):
        banco.gravar(self.caminho, completo())
        conteudo, _ = banco.ler(self.caminho)
        almoco = conteudo["lancamentos"][0]
        self.assertEqual(set(almoco), {"id", "tipo", "descricao", "valor", "categoria", "data"})
        self.assertNotIn("limite", conteudo["contas"][1])
        self.assertNotIn("prazo", conteudo["metas"][1])

    def test_ordem_das_listas_e_mantida(self):
        dados = completo()
        dados["categorias"]["despesa"] = ["Lazer", "Alimentação"]
        banco.gravar(self.caminho, dados)
        conteudo, _ = banco.ler(self.caminho)
        self.assertEqual(conteudo["categorias"]["despesa"], ["Lazer", "Alimentação"])
        self.assertEqual([m["id"] for m in conteudo["cofrinho"]], ["x1", "x2"])

    def test_centavos_sem_erro_de_arredondamento(self):
        dados = vazio()
        dados["lancamentos"].append({"tipo": "despesa", "descricao": "x", "valor": 0.1 + 0.2,
                                     "categoria": "Lazer", "data": "2026-10-01"})
        banco.gravar(self.caminho, dados)
        self.assertEqual(banco.ler(self.caminho)[0]["lancamentos"][0]["valor"], 0.3)

    def test_ids_sao_fixos_e_nunca_reaproveitados(self):
        dados = completo()
        banco.gravar(self.caminho, dados)
        ids = [l["id"] for l in dados["lancamentos"]]
        self.assertEqual(len(set(ids)), 3)
        dados["lancamentos"].pop()  # remove o de maior id
        banco.gravar(self.caminho, dados)
        dados["lancamentos"].append({"tipo": "despesa", "descricao": "Novo", "valor": 1.0,
                                     "categoria": "Lazer", "data": "2026-10-20"})
        banco.gravar(self.caminho, dados)
        self.assertGreater(dados["lancamentos"][-1]["id"], max(ids))

    def test_valor_nao_finito_nao_grava_nada(self):
        banco.gravar(self.caminho, completo())
        ruim = completo()
        ruim["lancamentos"][0]["valor"] = float("nan")
        with self.assertRaises(ValueError):
            banco.gravar(self.caminho, ruim)
        conteudo, versao = banco.ler(self.caminho)
        self.assertEqual(versao, 1)
        self.assertEqual(len(conteudo["lancamentos"]), 3)


class TesteVersao(ComBanco):
    def test_versao_diferente_nao_grava(self):
        banco.gravar(self.caminho, vazio())                  # versão 1
        outro = completo()
        banco.gravar(self.caminho, outro, versao_esperada=1)  # versão 2
        with self.assertRaises(banco.VersaoDiferente):
            banco.gravar(self.caminho, vazio(), versao_esperada=1)
        self.assertEqual(banco.versao(self.caminho), 2)
        self.assertEqual(len(banco.ler(self.caminho)[0]["lancamentos"]), 3)

    def test_arquivo_que_nao_e_banco(self):
        self.caminho.write_text("isto não é um banco", encoding="utf-8")
        with self.assertRaises(sqlite3.DatabaseError):
            banco.ler(self.caminho)
        self.caminho.rename(self.pasta / "renomeado.db")  # a conexão foi fechada (importa no Windows)


class TesteControleECopia(ComBanco):
    def test_controle_nao_cria_o_arquivo_ao_ler(self):
        self.assertEqual(banco.ler_controle(self.caminho, "erros_login", "0"), "0")
        self.assertFalse(self.caminho.exists())

    def test_controle_grava_sem_mudar_a_versao(self):
        banco.gravar_controle(self.caminho, {"erros_login": "3"})
        self.assertEqual(banco.ler_controle(self.caminho, "erros_login"), "3")
        self.assertEqual(banco.versao(self.caminho), 0)

    def test_controle_nao_mexe_na_versao(self):
        with self.assertRaises(ValueError):
            banco.gravar_controle(self.caminho, {"versao": "99"})

    def test_copiar(self):
        banco.gravar(self.caminho, completo())
        destino = self.pasta / "copia.db"
        banco.copiar(self.caminho, destino)
        self.assertEqual(banco.ler(destino), banco.ler(self.caminho))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/Scripts/python.exe -m unittest test_banco -v`
Expected: erro `ModuleNotFoundError: No module named 'banco'`.

- [ ] **Step 3: Implementar o `banco.py`**

```python
"""
Banco de dados do Controle de Gastos (SQLite)
---------------------------------------------
Este módulo só lê e grava. As regras (validar, calcular...) ficam em financas.py.

Os dados entram e saem no mesmo formato de dicionário que o resto do programa
usa (veja a docstring de financas.py). Aqui dentro:
  - dinheiro fica em centavos (números inteiros), sem erro de arredondamento;
  - cada lista guarda a posição dos itens, para voltar na mesma ordem;
  - cada lançamento tem um "id" fixo, que nunca é reaproveitado.

Cada gravação é uma transação: ou grava tudo, ou nada. A tabela "controle"
guarda a versão dos dados (aumenta a cada gravação), para perceber quando
outro pedido gravou no meio do caminho, e o contador de senhas erradas.

Cada função abre e fecha a sua conexão: no Windows, um arquivo aberto não
pode ser renomeado (e o programa renomeia bancos estragados e backups).
"""

import math
import sqlite3
from contextlib import closing
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lancamentos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    posicao    INTEGER NOT NULL,
    tipo       TEXT    NOT NULL CHECK (tipo IN ('despesa', 'receita')),
    descricao  TEXT    NOT NULL,
    centavos   INTEGER NOT NULL CHECK (centavos > 0),
    categoria  TEXT    NOT NULL,
    data       TEXT    NOT NULL CHECK (data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    recorrente TEXT,
    compra     TEXT,
    parcela    TEXT,
    conta      TEXT,
    pendente   INTEGER NOT NULL DEFAULT 0 CHECK (pendente IN (0, 1))
);
CREATE TABLE IF NOT EXISTS recorrentes (
    id         TEXT    PRIMARY KEY,
    posicao    INTEGER NOT NULL,
    tipo       TEXT    NOT NULL CHECK (tipo IN ('despesa', 'receita')),
    descricao  TEXT    NOT NULL,
    centavos   INTEGER NOT NULL CHECK (centavos > 0),
    categoria  TEXT    NOT NULL,
    dia        INTEGER NOT NULL CHECK (dia BETWEEN 1 AND 31),
    ultimo_mes TEXT    NOT NULL,
    conta      TEXT,
    pendente   INTEGER NOT NULL DEFAULT 0 CHECK (pendente IN (0, 1))
);
CREATE TABLE IF NOT EXISTS contas (
    id              TEXT    PRIMARY KEY,
    posicao         INTEGER NOT NULL,
    nome            TEXT    NOT NULL,
    tipo            TEXT    NOT NULL CHECK (tipo IN ('corrente', 'dinheiro', 'cartao')),
    fechamento      INTEGER CHECK (fechamento BETWEEN 1 AND 31),
    vencimento      INTEGER CHECK (vencimento BETWEEN 1 AND 31),
    limite_centavos INTEGER CHECK (limite_centavos > 0)
);
CREATE TABLE IF NOT EXISTS metas (
    id                TEXT    PRIMARY KEY,
    posicao           INTEGER NOT NULL,
    nome              TEXT    NOT NULL,
    alvo_centavos     INTEGER NOT NULL CHECK (alvo_centavos > 0),
    guardado_centavos INTEGER NOT NULL CHECK (guardado_centavos >= 0),
    prazo             TEXT
);
CREATE TABLE IF NOT EXISTS cofrinho (
    id        TEXT    PRIMARY KEY,
    posicao   INTEGER NOT NULL,
    data      TEXT    NOT NULL,
    centavos  INTEGER NOT NULL CHECK (centavos <> 0),
    descricao TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS categorias (
    tipo    TEXT    NOT NULL CHECK (tipo IN ('despesa', 'receita')),
    nome    TEXT    NOT NULL,
    posicao INTEGER NOT NULL,
    PRIMARY KEY (tipo, nome)
);
CREATE TABLE IF NOT EXISTS icones (
    categoria TEXT PRIMARY KEY,
    icone     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orcamentos (
    categoria       TEXT    PRIMARY KEY,
    limite_centavos INTEGER NOT NULL CHECK (limite_centavos > 0)
);
CREATE TABLE IF NOT EXISTS controle (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""

# Tabelas apagadas e regravadas a cada gravação (nomes fixos: nunca vêm de fora)
TABELAS_DE_DADOS = ("lancamentos", "recorrentes", "contas", "metas", "cofrinho",
                    "categorias", "icones", "orcamentos")


class VersaoDiferente(Exception):
    """Outro pedido gravou no banco depois que estes dados foram lidos."""


# ----------------------------------------------------------------------
# Conexão e conversões
# ----------------------------------------------------------------------

def _conectar(caminho):
    """Abre o banco (criando as tabelas, se faltarem). Quem chama fecha."""
    conexao = sqlite3.connect(str(caminho), timeout=10, isolation_level=None)
    try:
        conexao.row_factory = sqlite3.Row
        conexao.executescript(ESQUEMA)
    except BaseException:
        conexao.close()  # um arquivo estragado não pode ficar aberto
        raise
    return conexao


def _centavos(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        raise ValueError(f"Valor inválido: {valor!r}")
    return round(valor * 100)


def _centavos_ou_nada(valor):
    return None if valor is None else _centavos(valor)


def _versao(conexao):
    linha = conexao.execute("SELECT valor FROM controle WHERE chave = 'versao'").fetchone()
    return int(linha["valor"]) if linha else 0


def _transacao(conexao, gravar):
    """Roda gravar(conexao) numa transação: ou grava tudo, ou nada."""
    conexao.execute("BEGIN IMMEDIATE")
    try:
        resultado = gravar(conexao)
        conexao.execute("COMMIT")
    except BaseException:
        conexao.execute("ROLLBACK")
        raise
    return resultado


# ----------------------------------------------------------------------
# Linha do banco -> dicionário
# ----------------------------------------------------------------------

def _opcionais(item, linha, campos):
    for campo in campos:
        if linha[campo] is not None:
            item[campo] = linha[campo]
    return item


def _lancamento(linha):
    l = {"id": linha["id"], "tipo": linha["tipo"], "descricao": linha["descricao"],
         "valor": linha["centavos"] / 100, "categoria": linha["categoria"], "data": linha["data"]}
    _opcionais(l, linha, ("recorrente", "compra", "parcela", "conta"))
    if linha["pendente"]:
        l["pendente"] = True
    return l


def _recorrente(linha):
    r = {"id": linha["id"], "tipo": linha["tipo"], "descricao": linha["descricao"],
         "valor": linha["centavos"] / 100, "categoria": linha["categoria"], "dia": linha["dia"],
         "ultimo_mes": linha["ultimo_mes"]}
    _opcionais(r, linha, ("conta",))
    if linha["pendente"]:
        r["pendente"] = True
    return r


def _conta(linha):
    c = _opcionais({"id": linha["id"], "nome": linha["nome"], "tipo": linha["tipo"]},
                   linha, ("fechamento", "vencimento"))
    if linha["limite_centavos"] is not None:
        c["limite"] = linha["limite_centavos"] / 100
    return c


def _meta(linha):
    return _opcionais({"id": linha["id"], "nome": linha["nome"], "alvo": linha["alvo_centavos"] / 100,
                       "guardado": linha["guardado_centavos"] / 100}, linha, ("prazo",))


def _movimento(linha):
    return {"id": linha["id"], "data": linha["data"], "valor": linha["centavos"] / 100,
            "descricao": linha["descricao"]}


# ----------------------------------------------------------------------
# Ler e gravar os dados
# ----------------------------------------------------------------------

def ler(caminho):
    """Os dados guardados e a versão deles: (conteudo, versao).

    Lança sqlite3.DatabaseError se o arquivo não for um banco válido.
    """
    with closing(_conectar(caminho)) as c:
        c.execute("BEGIN")  # tudo lido do mesmo momento do banco
        try:
            categorias = {"despesa": [], "receita": []}
            for linha in c.execute("SELECT tipo, nome FROM categorias ORDER BY tipo, posicao"):
                categorias[linha["tipo"]].append(linha["nome"])
            conteudo = {
                "lancamentos": [_lancamento(l) for l in c.execute("SELECT * FROM lancamentos ORDER BY posicao")],
                "orcamentos": {l["categoria"]: l["limite_centavos"] / 100
                               for l in c.execute("SELECT * FROM orcamentos")},
                "recorrentes": [_recorrente(l) for l in c.execute("SELECT * FROM recorrentes ORDER BY posicao")],
                "categorias": categorias,
                "icones": {l["categoria"]: l["icone"] for l in c.execute("SELECT * FROM icones")},
                "contas": [_conta(l) for l in c.execute("SELECT * FROM contas ORDER BY posicao")],
                "metas": [_meta(l) for l in c.execute("SELECT * FROM metas ORDER BY posicao")],
                "cofrinho": [_movimento(l) for l in c.execute("SELECT * FROM cofrinho ORDER BY posicao")],
            }
            versao = _versao(c)
        finally:
            c.execute("COMMIT")
    return conteudo, versao


def versao(caminho):
    """Quantas vezes os dados já foram gravados (0 = nunca)."""
    with closing(_conectar(caminho)) as c:
        return _versao(c)


def gravar(caminho, dados, versao_esperada=None):
    """Grava todos os dados numa transação e retorna a nova versão.

    Com versao_esperada, confere antes se ninguém gravou depois da leitura:
    se gravou, lança VersaoDiferente e não grava nada. Lançamentos sem "id"
    recebem um (escrito no próprio dicionário, depois que tudo deu certo).
    """
    novos = []

    def gravar_tudo(c):
        atual = _versao(c)
        if versao_esperada is not None and atual != versao_esperada:
            raise VersaoDiferente()
        for tabela in TABELAS_DE_DADOS:
            c.execute(f"DELETE FROM {tabela}")
        for posicao, l in enumerate(dados["lancamentos"]):
            cursor = c.execute(
                "INSERT INTO lancamentos (id, posicao, tipo, descricao, centavos, categoria, data,"
                " recorrente, compra, parcela, conta, pendente) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (l.get("id"), posicao, l["tipo"], l["descricao"], _centavos(l["valor"]), l["categoria"],
                 l["data"], l.get("recorrente"), l.get("compra"), l.get("parcela"), l.get("conta"),
                 1 if l.get("pendente") is True else 0))
            if l.get("id") is None:
                novos.append((l, cursor.lastrowid))
        for posicao, r in enumerate(dados["recorrentes"]):
            c.execute(
                "INSERT INTO recorrentes (id, posicao, tipo, descricao, centavos, categoria, dia,"
                " ultimo_mes, conta, pendente) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (r["id"], posicao, r["tipo"], r["descricao"], _centavos(r["valor"]), r["categoria"],
                 r["dia"], r["ultimo_mes"], r.get("conta"), 1 if r.get("pendente") is True else 0))
        for posicao, k in enumerate(dados["contas"]):
            c.execute(
                "INSERT INTO contas (id, posicao, nome, tipo, fechamento, vencimento, limite_centavos)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (k["id"], posicao, k["nome"], k["tipo"], k.get("fechamento"), k.get("vencimento"),
                 _centavos_ou_nada(k.get("limite"))))
        for posicao, m in enumerate(dados["metas"]):
            c.execute(
                "INSERT INTO metas (id, posicao, nome, alvo_centavos, guardado_centavos, prazo)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (m["id"], posicao, m["nome"], _centavos(m["alvo"]), _centavos(m.get("guardado", 0)),
                 m.get("prazo")))
        for posicao, x in enumerate(dados["cofrinho"]):
            c.execute("INSERT INTO cofrinho (id, posicao, data, centavos, descricao) VALUES (?, ?, ?, ?, ?)",
                      (x["id"], posicao, x["data"], _centavos(x["valor"]), x["descricao"]))
        for tipo, nomes in dados["categorias"].items():
            c.executemany("INSERT INTO categorias (tipo, nome, posicao) VALUES (?, ?, ?)",
                          [(tipo, nome, posicao) for posicao, nome in enumerate(nomes)])
        c.executemany("INSERT INTO icones (categoria, icone) VALUES (?, ?)", dados["icones"].items())
        c.executemany("INSERT INTO orcamentos (categoria, limite_centavos) VALUES (?, ?)",
                      [(cat, _centavos(limite)) for cat, limite in dados["orcamentos"].items()])
        nova = atual + 1
        c.execute("INSERT OR REPLACE INTO controle (chave, valor) VALUES ('versao', ?)", (str(nova),))
        return nova

    with closing(_conectar(caminho)) as c:
        nova = _transacao(c, gravar_tudo)
    for l, ident in novos:
        l["id"] = ident
    return nova


# ----------------------------------------------------------------------
# Controle (contador de senhas erradas) e cópia de segurança
# ----------------------------------------------------------------------

def ler_controle(caminho, chave, padrao=None):
    """Um valor da tabela de controle. Não cria o banco se ele não existe."""
    if not Path(caminho).exists():
        return padrao
    with closing(_conectar(caminho)) as c:
        linha = c.execute("SELECT valor FROM controle WHERE chave = ?", (chave,)).fetchone()
    return linha["valor"] if linha else padrao


def gravar_controle(caminho, valores):
    """Grava vários valores de controle de uma vez ({chave: texto})."""
    if "versao" in valores:
        raise ValueError("A versão só muda quando os dados são gravados.")
    with closing(_conectar(caminho)) as c:
        _transacao(c, lambda c: c.executemany(
            "INSERT OR REPLACE INTO controle (chave, valor) VALUES (?, ?)", list(valores.items())))


def copiar(caminho, destino):
    """Cópia do banco pela API de backup do SQLite (fica certa mesmo com o app aberto)."""
    with closing(sqlite3.connect(str(caminho))) as origem, closing(sqlite3.connect(str(destino))) as copia:
        origem.backup(copia)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/Scripts/python.exe -m unittest test_banco -v`
Expected: 13 testes, `OK`.

- [ ] **Step 5: Commit**

```bash
git add banco.py test_banco.py
git commit -m "Banco de dados SQLite (banco.py): tabelas, centavos, ids e versão

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `financas.py` usa o banco (migração, banco estragado, backup)

**Files:**
- Modify: `financas.py` (docstring do topo; linhas 42-56 dos imports e do `ARQUIVO`; linhas 113-406 da parte "Salvar e carregar dados")
- Test: `test_financas.py` (`ComPastaTemporaria`, `TesteArquivo`, `TesteRecorrentes.test_arquivo_antigo_sem_id_e_ligado_pelo_nome` e `escrever_antigo`, `TesteNovosDadosNoArquivo.test_conta_invalida_e_ignorada_com_backup`, `TesteBackupDiario`)

**Interfaces:**
- Consumes: `banco.ler`, `banco.versao`, `banco.gravar`, `banco.copiar`, `banco.VersaoDiferente` (Task 1).
- Produces:
  - `financas.ARQUIVO`: `Path` de `gastos.db` (ou `CONTROLE_BANCO`).
  - `financas.Dados(dict)`: atributo `versao: int`.
  - `financas.carregar_dados(arquivo=None) -> Dados`: lança `DadosCorrompidos` (com `.dados`, `.backup` e `.ignorados`).
  - `financas.salvar_dados(dados, arquivo=None, forcar=False) -> None`: lança `DadosAlteradosPorFora` e `ValueError`.
  - `financas.CAMPOS_EXTRAS` passa a incluir `"id"`.

- [ ] **Step 1: Adaptar e escrever os testes que falham**

Em `test_financas.py`:

1. No topo, junto dos imports: `from unittest import mock` e `import banco`.
2. `ComPastaTemporaria.setUp`: trocar `self.arquivo = self.pasta / "gastos.json"` por:

```python
        self.arquivo = self.pasta / "gastos.db"
        self.json = self.pasta / "gastos.json"  # o arquivo da versão antiga, que é migrado
```

3. Substituir a classe `TesteArquivo` inteira por:

```python
class TesteArquivo(ComPastaTemporaria):
    def escrever(self, conteudo):
        """Escreve um gastos.json da versão antiga, que é migrado ao carregar."""
        texto = conteudo if isinstance(conteudo, str) else json.dumps(conteudo)
        self.json.write_text(texto, encoding="utf-8")

    def sem_ids(self, lancamentos):
        return [{k: v for k, v in l.items() if k != "id"} for l in lancamentos]

    def test_arquivo_inexistente_comeca_vazio(self):
        self.assertEqual(carregar_dados(self.arquivo), dados_vazios())
        self.assertFalse(self.arquivo.exists())  # só ler não cria o banco

    def test_salvar_e_carregar(self):
        dados = dados_vazios()
        dados["lancamentos"].append(lancamento("receita", 10, "2026-10-01", "Ação", "Investimentos"))
        dados["orcamentos"]["Lazer"] = 300
        salvar_dados(dados, self.arquivo)
        self.assertEqual(carregar_dados(self.arquivo), dados)  # salvar escreveu o "id" em dados
        self.assertEqual(list(self.pasta.iterdir()), [self.arquivo])  # não sobra arquivo temporário

    def test_converte_formato_antigo(self):
        self.escrever([{"descricao": "Uber", "valor": 20, "categoria": "Transporte", "data": "2026-10-01"}])
        dados = carregar_dados(self.arquivo)
        self.assertEqual(dados["lancamentos"][0]["tipo"], "despesa")
        self.assertEqual(dados["orcamentos"], {})
        self.assertEqual(dados["recorrentes"], [])
        self.assertEqual(dados["categorias"], dados_vazios()["categorias"])

    def test_migracao_renomeia_o_json_e_nao_repete(self):
        self.escrever({"lancamentos": [lancamento("despesa", 20, "2026-10-01", "Uber", "Transporte")]})
        original = self.json.read_text(encoding="utf-8")
        primeira = carregar_dados(self.arquivo)
        self.assertFalse(self.json.exists())
        self.assertEqual((self.pasta / "gastos-migrado.json").read_text(encoding="utf-8"), original)
        self.assertEqual(carregar_dados(self.arquivo), primeira)  # a segunda vez só lê o banco
        self.assertEqual(len(primeira["lancamentos"]), 1)

    def test_migracao_que_falha_nao_deixa_banco_pela_metade(self):
        self.escrever({"lancamentos": [lancamento("despesa", 20, "2026-10-01")]})
        with mock.patch("banco.gravar", side_effect=OSError("disco cheio")):
            with self.assertRaises(OSError):
                carregar_dados(self.arquivo)
        self.assertTrue(self.json.exists())
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["gastos.json"])

    def test_migra_mesmo_com_banco_so_com_controle(self):
        banco.gravar_controle(self.arquivo, {"erros_login": "1"})  # senha errada antes de tudo
        self.escrever({"lancamentos": [lancamento("despesa", 20, "2026-10-01")]})
        self.assertEqual(len(carregar_dados(self.arquivo)["lancamentos"]), 1)

    def test_migra_arquivo_antigo_com_recorrente_sem_id(self):
        self.escrever({"lancamentos": [dict(lancamento("despesa", 50, "2026-10-01", "Academia", "Saúde"),
                                            recorrente=True)]})
        dados = carregar_dados(self.arquivo)
        l = dados["lancamentos"][0]
        self.assertIsInstance(l["recorrente"], str)  # ganhou um id que não aponta para nenhum recorrente
        self.assertIsNone(recorrente_do_lancamento(dados, l))

    def test_arquivo_corrompido_vira_backup_e_nao_se_perde(self):
        self.escrever('[{"descricao": "Uber", "val')
        with self.assertRaises(DadosCorrompidos) as contexto:
            carregar_dados(self.arquivo)

        backup = contexto.exception.backup
        self.assertFalse(self.json.exists())
        self.assertEqual(backup.read_text(encoding="utf-8"), '[{"descricao": "Uber", "val')
        self.assertEqual(contexto.exception.dados, dados_vazios())

        # Salvar depois disso grava no banco e não mexe no backup
        salvar_dados(dados_vazios(), self.arquivo)
        self.assertTrue(backup.exists())

    def test_banco_corrompido_vira_backup(self):
        self.arquivo.write_text("isto não é um banco", encoding="utf-8")
        with self.assertRaises(DadosCorrompidos) as contexto:
            carregar_dados(self.arquivo)
        self.assertFalse(self.arquivo.exists())
        self.assertTrue(contexto.exception.backup.name.startswith("gastos-corrompido-"))
        self.assertEqual(contexto.exception.backup.suffix, ".db")
        self.assertEqual(contexto.exception.dados, dados_vazios())

    def test_itens_invalidos_sao_ignorados_e_o_resto_aproveitado(self):
        bom = lancamento("despesa", 20, "2026-10-01", "Uber", "Transporte")
        self.escrever({
            "lancamentos": [
                bom,
                {"descricao": "Sem valor", "categoria": "Lazer", "data": "2026-10-01"},
                lancamento("despesa", "20", "2026-10-01"),         # valor em texto
                lancamento("despesa", 20, "01/10/2026"),           # data no formato errado
                lancamento("transferencia", 20, "2026-10-01"),     # tipo que não existe
                "lixo",
            ],
            "orcamentos": {"Lazer": 300, "Saúde": -5},
            "recorrentes": [{"tipo": "receita", "descricao": "Salário", "valor": 3500,
                             "categoria": "Salário", "dia": 40, "ultimo_mes": "2026-10"}],
        })
        original = self.json.read_text(encoding="utf-8")
        with self.assertRaises(DadosCorrompidos) as contexto:
            carregar_dados(self.arquivo)

        erro = contexto.exception
        self.assertEqual(erro.ignorados, 7)
        self.assertEqual(self.sem_ids(erro.dados["lancamentos"]), [bom])
        self.assertEqual(erro.dados["orcamentos"], {"Lazer": 300})
        self.assertEqual(erro.dados["recorrentes"], [])
        # O original foi guardado duas vezes: no backup e como gastos-migrado.json
        self.assertEqual((self.pasta / "gastos-migrado.json").read_text(encoding="utf-8"), original)
        self.assertEqual(erro.backup.read_text(encoding="utf-8"), original)
        # O que foi aproveitado já está no banco
        self.assertEqual(self.sem_ids(carregar_dados(self.arquivo)["lancamentos"]), [bom])

    def test_secoes_com_tipo_errado(self):
        self.escrever({"lancamentos": None, "orcamentos": [], "recorrentes": {}})
        with self.assertRaises(DadosCorrompidos) as contexto:
            carregar_dados(self.arquivo)
        self.assertEqual(contexto.exception.ignorados, 3)
        self.assertEqual(contexto.exception.dados, dados_vazios())

    def test_nan_no_arquivo_e_ignorado(self):
        self.escrever('{"lancamentos": [{"tipo": "despesa", "descricao": "x", "valor": NaN, '
                      '"categoria": "Lazer", "data": "2026-10-01"}]}')
        with self.assertRaises(DadosCorrompidos) as contexto:
            carregar_dados(self.arquivo)
        self.assertEqual(contexto.exception.dados["lancamentos"], [])

    def test_nao_grava_nan(self):
        dados = dados_vazios()
        dados["lancamentos"].append(lancamento("despesa", float("nan"), "2026-10-01"))
        with self.assertRaises(ValueError):
            salvar_dados(dados, self.arquivo)

    def test_percebe_quando_outro_pedido_gravou_no_meio(self):
        salvar_dados(dados_vazios(), self.arquivo)
        dados = carregar_dados(self.arquivo)

        # Outro pedido grava um lançamento enquanto este estava com os dados abertos
        outra = dados_vazios()
        outra["lancamentos"].append(lancamento("despesa", 99, "2026-10-01", "Feito no outro pedido"))
        salvar_dados(outra, self.arquivo)

        dados["orcamentos"]["Lazer"] = 300
        with self.assertRaises(DadosAlteradosPorFora):
            salvar_dados(dados, self.arquivo)
        self.assertEqual(carregar_dados(self.arquivo), outra)  # nada foi perdido

        # Recarregou: agora pode salvar normalmente
        salvar_dados(carregar_dados(self.arquivo), self.arquivo)

    def test_forcar_salva_mesmo_com_alteracao_de_fora(self):
        dados = carregar_dados(self.arquivo)
        salvar_dados(dados_vazios(), self.arquivo)
        salvar_dados(dados, self.arquivo, forcar=True)
        salvar_dados(dados, self.arquivo)  # e depois disso segue normal

    def test_salvamentos_seguidos_nao_dao_conflito(self):
        dados = carregar_dados(self.arquivo)
        for i in range(5):
            dados["orcamentos"]["Lazer"] = 100 + i
            salvar_dados(dados, self.arquivo)

    def test_caminho_padrao_e_o_banco_ao_lado_do_modulo(self):
        self.assertEqual(financas.ARQUIVO.name, "gastos.db")
```

4. Em `TesteRecorrentes`, substituir `test_arquivo_antigo_sem_id_e_ligado_pelo_nome` e `escrever_antigo` por:

```python
    def test_arquivo_antigo_sem_id_e_ligado_pelo_nome(self):
        self.escrever_antigo()
        dados = carregar_dados(self.arquivo)
        recorrente = dados["recorrentes"][0]
        self.assertTrue(recorrente["id"])
        self.assertIs(recorrente_do_lancamento(dados, dados["lancamentos"][0]), recorrente)
        # O recorrente da academia já tinha sido parado: ganha um id que não aponta para nada
        self.assertIsInstance(dados["lancamentos"][1]["recorrente"], str)
        self.assertIsNone(recorrente_do_lancamento(dados, dados["lancamentos"][1]))

    def escrever_antigo(self):
        self.json.write_text(json.dumps({
            "lancamentos": [
                dict(lancamento("receita", 3500, "2026-10-05", "Salário", "Salário"), recorrente=True),
                dict(lancamento("despesa", 50, "2026-10-01", "Academia", "Saúde"), recorrente=True),
            ],
            "recorrentes": [{"tipo": "receita", "descricao": "Salário", "valor": 3500,
                             "categoria": "Salário", "dia": 5, "ultimo_mes": "2026-10"}],
        }), encoding="utf-8")
```

5. Em `TesteNovosDadosNoArquivo.test_conta_invalida_e_ignorada_com_backup`, trocar `self.arquivo.write_text(` por `self.json.write_text(`.

6. Substituir a classe `TesteBackupDiario` inteira por:

```python
class TesteBackupDiario(ComPastaTemporaria):
    def test_guarda_uma_copia_por_dia_antes_de_gravar_por_cima(self):
        salvar_dados(dados_vazios(), self.arquivo)  # o banco ainda não existia: nada a copiar
        self.assertFalse((self.pasta / "backups").exists())
        dados = dados_vazios()
        dados["orcamentos"]["Lazer"] = 100.0
        salvar_dados(dados, self.arquivo)
        salvar_dados(dados, self.arquivo)
        copias = list((self.pasta / "backups").glob("gastos-*.db"))
        self.assertEqual(len(copias), 1)
        self.assertEqual(carregar_dados(copias[0])["orcamentos"], {})  # a cópia é de antes

    def test_mantem_so_os_ultimos_dias(self):
        pasta = self.pasta / "backups"
        pasta.mkdir()
        for dia in range(1, 36):
            (pasta / f"gastos-2026-01-{dia:02d}.db").write_text("", encoding="utf-8")
        salvar_dados(dados_vazios(), self.arquivo)
        financas._backup_do_dia(self.arquivo, hoje=date(2026, 2, 1))
        copias = sorted(p.name for p in pasta.glob("gastos-*.db"))
        self.assertEqual(len(copias), financas.DIAS_DE_BACKUP)
        self.assertEqual(copias[-1], "gastos-2026-02-01.db")

    def test_backup_que_falha_nao_impede_de_salvar(self):
        salvar_dados(dados_vazios(), self.arquivo)
        with mock.patch("banco.copiar", side_effect=OSError("sem espaço")):
            salvar_dados(dados_vazios(), self.arquivo)
        self.assertEqual(list((self.pasta / "backups").glob("*")), [])  # nenhuma cópia pela metade
```

7. Acrescentar em `TesteNovosDadosNoArquivo`:

```python
    def test_editar_mantem_o_id(self):
        antigo = dict(lancamento("despesa", 10.0, "2026-01-01"), id=7)
        novo = manter_extras(antigo, lancamento("despesa", 20.0, "2026-01-01"))
        self.assertEqual(novo["id"], 7)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/Scripts/python.exe -m unittest test_financas -v`
Expected: falhas em `TesteArquivo`, `TesteBackupDiario`, `test_arquivo_antigo_sem_id_e_ligado_pelo_nome` e `test_editar_mantem_o_id` (por exemplo, `AssertionError: 'gastos.json' != 'gastos.db'`).

- [ ] **Step 3: Implementar no `financas.py`**

3a. Docstring do topo: trocar o bloco "Quem usa este módulo" e "Formato do arquivo gastos.json" por:

```
Quem usa este módulo:
  - app_web.py          (o app, no navegador)
  - test_financas.py    (testes automáticos)

Os dados ficam no banco SQLite gastos.db (veja banco.py). Para o resto do
programa, eles são um dicionário:
```

e manter o exemplo do dicionário que já existe, acrescentando `"id": 12, ` no começo do exemplo de lançamento. Trocar "Sobre dinheiro: os valores ficam no arquivo como números com 2 casas" por "Sobre dinheiro: no banco, os valores ficam em centavos; no dicionário, como números com 2 casas".

3b. Imports e caminho (substituir as linhas 42-56):

```python
import calendar
import csv
import json
import math
import os
import re
import shutil
import sqlite3
import unicodedata
import uuid
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import banco

# Banco onde os dados são guardados: ao lado deste script, ou onde a
# variável de ambiente CONTROLE_BANCO mandar (no servidor, por exemplo)
ARQUIVO = Path(os.environ.get("CONTROLE_BANCO") or Path(__file__).parent / "gastos.db")
```

3c. `CAMPOS_EXTRAS` (linha 88):

```python
CAMPOS_EXTRAS = ("id",) + CAMPOS_DE_LIGACAO + ("conta", "pendente")
```

3d. Na seção "Salvar e carregar dados":
- **Remover** `_versoes`, `_versao(arquivo)` e `_lembrar_versao(arquivo)`.
- Em `_guardar_backup`, remover a linha `_lembrar_versao(arquivo)`.
- Atualizar a docstring de `DadosAlteradosPorFora`: "Os dados foram gravados por outro pedido depois de carregados. Salvar agora apagaria essas mudanças."
- Depois de `dados_vazios()`, acrescentar:

```python
class Dados(dict):
    """Os dados carregados do banco, lembrando a versão em que foram lidos
    (salvar_dados usa isso para perceber se alguém gravou no meio do caminho).
    É igual a um dicionário comum com o mesmo conteúdo."""

    def __init__(self, conteudo, versao):
        super().__init__(conteudo)
        self.versao = versao
```

- Em `_ligar_recorrentes`, ao final da função, acrescentar:

```python
    # Os que sobraram com "recorrente": true eram de um recorrente que já foi parado.
    # Recebem um id que não aponta para nada, como acontece hoje ao parar um recorrente.
    for l in dados["lancamentos"]:
        if l.get("recorrente") is True:
            l["recorrente"] = uuid.uuid4().hex
```

- Renomear a função `carregar_dados` atual para `_carregar_json`. Trocar a docstring por "Lê o gastos.json da versão antiga (só usado na migração para o banco)." e remover as duas chamadas `_lembrar_versao(arquivo)`. O resto fica igual.
- Substituir `_backup_do_dia` e `salvar_dados` e acrescentar as funções novas:

```python
def _banco_sem_dados(arquivo):
    """O banco não existe, ou existe mas nunca recebeu dados (só o contador de senhas)."""
    if not arquivo.exists():
        return True
    try:
        return banco.versao(arquivo) == 0
    except sqlite3.DatabaseError:
        return False  # banco estragado: carregar_dados cuida dele


def _migrar_json(antigo, arquivo):
    """Primeira abertura depois da troca para o banco: passa o gastos.json para
    o banco e renomeia o JSON para gastos-migrado.json (nada é apagado).

    Grava primeiro num arquivo temporário, que só no fim substitui o banco:
    se algo der errado no meio, o JSON continua intacto e não sobra banco pela metade.
    """
    aviso = None
    try:
        dados = _carregar_json(antigo)
    except DadosCorrompidos as erro:  # o que deu para aproveitar é migrado, e o aviso continua
        aviso, dados = erro, erro.dados
    temporario = arquivo.with_name(arquivo.name + ".migrando")
    temporario.unlink(missing_ok=True)
    try:
        banco.gravar(temporario, dados)
        temporario.replace(arquivo)
    except BaseException:
        temporario.unlink(missing_ok=True)
        raise
    if antigo.exists():  # um JSON ilegível já foi renomeado para -corrompido
        antigo.replace(antigo.with_name(f"{antigo.stem}-migrado{antigo.suffix}"))
    carregados = carregar_dados(arquivo)
    if aviso:
        aviso.dados = carregados
        raise aviso
    return carregados


def carregar_dados(arquivo=None):
    """Lê os dados do banco.

    - Banco não existe: começa vazio (só ler não cria o banco).
    - Existe um gastos.json da versão antiga: migra para o banco (veja _migrar_json).
    - Banco ilegível: renomeia para gastos-corrompido-<data>.db e lança
      DadosCorrompidos (com dados vazios), para nada ser gravado por cima dele.
    """
    arquivo = Path(arquivo or ARQUIVO)
    antigo = arquivo.with_suffix(".json")
    if antigo.exists() and _banco_sem_dados(arquivo):
        return _migrar_json(antigo, arquivo)
    if not arquivo.exists():
        return Dados(dados_vazios(), 0)
    try:
        conteudo, versao = banco.ler(arquivo)
    except sqlite3.DatabaseError:
        _guardar_backup(arquivo)  # renomeia e lança DadosCorrompidos
    dados = dados_vazios()
    for chave, valor in conteudo.items():
        if chave != "categorias":
            dados[chave] = valor
    for tipo in TIPOS:
        if conteudo["categorias"][tipo]:  # banco sem categorias: ficam as padrão
            dados["categorias"][tipo] = conteudo["categorias"][tipo]
    return Dados(dados, versao)


def _backup_do_dia(arquivo, hoje=None):
    """Antes de gravar por cima, guarda uma cópia do banco por dia em
    "backups/" (a primeira versão de cada dia), mantendo os últimos 30 dias.
    Se a cópia não der certo, o salvamento continua normalmente."""
    if not arquivo.exists():
        return
    pasta = arquivo.parent / "backups"
    destino = pasta / f"{arquivo.stem}-{(hoje or date.today()).isoformat()}{arquivo.suffix}"
    try:
        if destino.exists():
            return
        pasta.mkdir(exist_ok=True)
        banco.copiar(arquivo, destino)
        copias = sorted(pasta.glob(f"{arquivo.stem}-????-??-??{arquivo.suffix}"))
        for antiga in copias[:-DIAS_DE_BACKUP]:
            antiga.unlink()
    except (OSError, sqlite3.Error):
        destino.unlink(missing_ok=True)  # não deixa uma cópia pela metade


def salvar_dados(dados, arquivo=None, forcar=False):
    """Grava os dados no banco, numa transação (ou grava tudo, ou nada).

    Se 'dados' veio de carregar_dados e alguém gravou depois disso, lança
    DadosAlteradosPorFora em vez de apagar essas mudanças (forcar=True grava
    mesmo assim). Lançamentos novos recebem um "id".
    """
    arquivo = Path(arquivo or ARQUIVO)
    _backup_do_dia(arquivo)
    esperada = None if forcar else getattr(dados, "versao", None)
    try:
        nova = banco.gravar(arquivo, dados, esperada)
    except banco.VersaoDiferente:
        raise DadosAlteradosPorFora() from None
    if isinstance(dados, Dados):
        dados.versao = nova
```

Atenção: `destino.unlink(missing_ok=True)` dentro do `except` precisa de `destino` definido antes do `try` (como está acima). `shutil` continua sendo usado por `_carregar_json` (cópia do JSON com itens inválidos), e `os` por `ARQUIVO`.

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/Scripts/python.exe -m unittest test_financas test_banco -v`
Expected: tudo `OK`.

- [ ] **Step 5: Rodar a suíte inteira e anotar o que quebrou no web**

Run: `.venv/Scripts/python.exe -m unittest`
Expected: `test_app_web` com falhas (ele ainda lê JSON e usa `chave_do_lancamento`), que são corrigidas na Task 3. `test_financas` e `test_banco` passam.

- [ ] **Step 6: Commit**

```bash
git add financas.py test_financas.py
git commit -m "Dados no banco SQLite: migração do gastos.json, banco estragado e backup diário

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: App web identifica lançamentos pelo `id`

**Files:**
- Modify: `app_web.py` (`chave_do_lancamento`, linhas 223-232; `achar_lancamento`, 495-502; `itens_da_lista`, 512-522; `mostrar_formulario`, 661-669; rotas `editar`, `salvar_edicao`, `remover`, `desfazer` e `marcar_como_pago`, 703-808; `salvar`, 448-460)
- Modify: `templates/formulario.html`, `templates/_macros.html`, `templates/inicio.html`, `templates/pagar.html`
- Test: `test_app_web.py`

**Interfaces:**
- Consumes: `financas.carregar_dados -> Dados` e lançamentos com `"id"` (Task 2); `CAMPOS_DE_LIGACAO`.
- Produces: rotas `/editar/<int:ident>`, `/remover/<int:ident>`, `/pagar/<int:ident>`; itens de lista com `item.ident` (int, 0 se o lançamento ainda não foi gravado). Templates usam `ident`, não `indice` nem `c`.

- [ ] **Step 1: Adaptar os testes**

Em `test_app_web.py`:

1. Imports: remover `chave_do_lancamento` do `from app_web import (...)` e acrescentar `from financas import carregar_dados, mes_atual, somar_meses` (substituindo a linha `from financas import mes_atual, somar_meses`).
2. `setUp`: `self.arquivo = Path(self.pasta.name) / "gastos.db"`.
3. Substituir `dados` e `escrever`:

```python
    def dados(self):
        return carregar_dados(self.arquivo)

    def escrever(self, conteudo):
        """Escreve um gastos.json da versão antiga: o app migra na próxima página."""
        self.arquivo.with_suffix(".json").write_text(json.dumps(conteudo), encoding="utf-8")
```

4. Substituir os testes que usavam índice e `c`:

```python
    def test_editar(self):
        self.entrar()
        self.adicionar()
        antigo = self.dados()["lancamentos"][0]
        self.cliente.post(f"/editar/{antigo['id']}", data={
            "tipo": "despesa", "valor": "30",
            "descricao": "Jantar", "categoria_despesa": "Alimentação", "data": antigo["data"]})
        novo = self.dados()["lancamentos"][0]
        self.assertEqual((novo["descricao"], novo["valor"], novo["id"]), ("Jantar", 30.0, antigo["id"]))

    def test_editar_id_que_nao_existe(self):
        self.entrar()
        self.adicionar()
        resposta = self.cliente.post("/editar/999", data={
            "tipo": "despesa", "valor": "30",
            "descricao": "Jantar", "categoria_despesa": "Alimentação"}, follow_redirects=True)
        self.assertIn("mudou ou foi removido", resposta.get_data(as_text=True))
        self.assertEqual(self.dados()["lancamentos"][0]["descricao"], "Almoço")
        self.assertEqual(self.cliente.get("/editar/999", follow_redirects=True).status_code, 200)

    def test_editar_recorrente_aplica_aos_proximos_meses_so_se_pedir(self):
        self.entrar()
        self.adicionar(descricao="Aluguel", valor="1000", categoria_despesa="Moradia", repetir="on")
        for proximos, esperado in [("", 1000.0), ("on", 1200.0)]:
            l = self.dados()["lancamentos"][0]
            self.cliente.post(f"/editar/{l['id']}", data={
                "tipo": "despesa", "valor": "1200", "descricao": "Aluguel",
                "categoria_despesa": "Moradia", "data": l["data"], "proximos": proximos})
            self.assertEqual(self.dados()["recorrentes"][0]["valor"], esperado)

    def test_remover_e_parar_de_repetir(self):
        self.entrar()
        self.adicionar(descricao="Academia", categoria_despesa="Saúde", repetir="on")
        l = self.dados()["lancamentos"][0]
        self.cliente.post(f"/remover/{l['id']}", data={"parar": "on"})
        dados = self.dados()
        self.assertEqual(dados["lancamentos"], [])
        self.assertEqual(dados["recorrentes"], [])

    def test_remover_parcela_e_as_seguintes(self):
        self.entrar()
        self.adicionar(descricao="Sofá", valor="300", parcelas="3")
        segunda = self.dados()["lancamentos"][1]
        self.cliente.post(f"/remover/{segunda['id']}", data={"seguintes": "on"})
        self.assertEqual([l["parcela"] for l in self.dados()["lancamentos"]], ["1/3"])

    def test_desfazer_mantem_o_mesmo_id(self):
        self.entrar()
        self.adicionar(descricao="Cinema", categoria_despesa="Lazer")
        l = self.dados()["lancamentos"][0]
        resposta = self.cliente.post(f"/remover/{l['id']}", follow_redirects=True)
        self.assertIn("Desfazer", resposta.get_data(as_text=True))
        self.assertEqual(self.dados()["lancamentos"], [])
        self.cliente.post("/desfazer")
        self.assertEqual(self.dados()["lancamentos"], [l])  # mesmo id: o link antigo volta a valer
        self.cliente.post("/desfazer")  # a segunda vez não duplica
        self.assertEqual(len(self.dados()["lancamentos"]), 1)
        self.assertEqual(self.cliente.get(f"/editar/{l['id']}").status_code, 200)

    def test_conta_a_pagar_e_paguei(self):
        self.entrar()
        self.adicionar(descricao="Luz", valor="150", pendente="on")
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("Contas a pagar", pagina)
        self.assertIn("Paguei", pagina)
        l = self.dados()["lancamentos"][0]
        self.assertTrue(l["pendente"])
        self.assertIn(f'/pagar/{l["id"]}', pagina)
        self.cliente.post(f"/pagar/{l['id']}")
        self.assertNotIn("pendente", self.dados()["lancamentos"][0])

    def test_links_da_lista_usam_o_id(self):
        self.entrar()
        self.adicionar()
        l = self.dados()["lancamentos"][0]
        self.assertIn(f'/editar/{l["id"]}', self.cliente.get("/").get_data(as_text=True))
```

(Remover os antigos `test_editar_algo_que_mudou_em_outro_lugar_nao_altera_nada` e `test_desfazer_remocao`, que foram substituídos acima.)

5. `test_arquivo_corrompido_e_guardado_e_avisado`: trocar os dois `glob("gastos-corrompido-*.json")` por `glob("gastos-corrompido-*.db")`. O `self.arquivo.write_text("{ isto não é json", ...)` continua igual: agora ele estraga o banco.

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/Scripts/python.exe -m unittest test_app_web -v`
Expected: falhas e erros nos testes de editar, remover, pagar e desfazer (as rotas ainda esperam `c`).

- [ ] **Step 3: Implementar no `app_web.py`**

- Remover a função `chave_do_lancamento` (linhas 223-232). `hashlib` e `json` continuam sendo usados em outras partes.
- Na mensagem de `DadosAlteradosPorFora`, dentro de `salvar`:

```python
        except DadosAlteradosPorFora:
            flash("Os dados foram alterados em outra página neste mesmo instante. Nada foi salvo: "
                  "confira a lista e tente de novo.", "erro")
```

- Atualizar a docstring de `criar_app` ("'arquivo' é o banco de dados (os testes usam um temporário)") e a de `dados_do_arquivo` ("Carrega os dados do banco e cria os lançamentos recorrentes que venceram. A trava fica presa até o fim do bloco.").
- `achar_lancamento`:

```python
    def achar_lancamento(dados, ident):
        """O lançamento com este id, ou None (com aviso) se ele não existe mais."""
        for l in dados["lancamentos"]:
            if l.get("id") == ident:
                return l
        flash("Esse lançamento mudou ou foi removido em outro lugar. Confira a lista e tente de novo.",
              "erro")
        return None
```

- `itens_da_lista`, trocando `"indice": i, "chave": chave_do_lancamento(l),` por `"ident": l.get("id", 0),`:

```python
        return [{"ident": l.get("id", 0), "l": l,
                 "futuro": eh_futuro(l), "pendente": esta_pendente(l), "atrasado": esta_atrasado(l),
                 "icone": icone_da_categoria(dados, l["categoria"]),
                 "cor": cor_da_categoria(l["categoria"], categorias[l["tipo"]]),
                 "conta": contas.get(l.get("conta"))}
                for _, l in pares]
```

- `mostrar_formulario`: assinatura `def mostrar_formulario(dados, campos, ident=None, lancamento=None, erro=None):` e, no `render_template`, trocar `indice=indice, chave=request.values.get("c"),` por `ident=ident,`.
- Rotas:

```python
    @app.get("/editar/<int:ident>")
    def editar(ident):
        dados = ler_dados()
        l = achar_lancamento(dados, ident)
        if l is None:
            return redirect(url_for("inicio", mes=voltar_para()))
        campos = {"tipo": l["tipo"], "descricao": l["descricao"], "valor": formatar_numero(l["valor"]),
                  "data": l["data"], "categoria": l["categoria"], "conta": l.get("conta", ""),
                  "pendente": esta_pendente(l)}
        return mostrar_formulario(dados, campos, ident=ident, lancamento=l)

    @app.post("/editar/<int:ident>")
    def salvar_edicao(ident):
        with dados_do_arquivo() as dados:
            antigo = achar_lancamento(dados, ident)
            if antigo is None:
                return redirect(url_for("inicio", mes=voltar_para()))
            recorrente = recorrente_do_lancamento(dados, antigo)
            try:
                lancamento = ler_formulario(dados)
            except ValueError as erro:
                return mostrar_formulario(dados, campos_do_pedido(), ident=ident, lancamento=antigo,
                                          erro=str(erro))
            manter_extras(antigo, lancamento, ("id",) + CAMPOS_DE_LIGACAO)
            lista = dados["lancamentos"]
            lista[next(i for i, x in enumerate(lista) if x is antigo)] = lancamento
            if recorrente and request.form.get("proximos"):
                atualizar_recorrente(recorrente, lancamento)
            if salvar(dados):
                flash("Lançamento atualizado.", "ok")
        return redirect(url_for("inicio", mes=voltar_para(lancamento["data"])))

    @app.post("/remover/<int:ident>")
    def remover(ident):
        with dados_do_arquivo() as dados:
            l = achar_lancamento(dados, ident)
            if l is not None:
                if l.get("compra") and request.form.get("seguintes"):
                    removidos = [item for _, item in parcelas_seguintes(dados, l)]
                else:
                    removidos = [l]
                ids = {item["id"] for item in removidos}
                dados["lancamentos"][:] = [x for x in dados["lancamentos"] if x.get("id") not in ids]

                parado = None
                recorrente = recorrente_do_lancamento(dados, l)
                if recorrente and request.form.get("parar"):
                    parar_recorrente(dados, recorrente)
                    parado = recorrente

                if salvar(dados):
                    guardar_para_desfazer(removidos, parado)
                    if len(removidos) > 1:
                        texto = f"{len(removidos)} parcelas de \"{l['descricao']}\" foram removidas."
                    else:
                        texto = f"\"{l['descricao']}\" foi removido."
                    flash(texto, "desfazer" if "desfazer" in session else "ok")
        return redirect(url_for("inicio", mes=voltar_para()))
```

- Em `desfazer`, trocar as duas linhas de `chave_do_lancamento`:

```python
            existentes = {l.get("id") for l in dados["lancamentos"]}
            for l in guardado["lancamentos"]:
                if l.get("id") not in existentes:
                    dados["lancamentos"].append(l)
```

- `marcar_como_pago`: `@app.post("/pagar/<int:ident>")`, `def marcar_como_pago(ident):` e `l = achar_lancamento(dados, ident)`.

- [ ] **Step 4: Atualizar os templates**

`templates/formulario.html`:
- linha 3: `{% set editando = ident is not none %}`
- linhas 14-16:

```html
  <form class="formulario" method="post"
        action="{{ url_for('salvar_edicao', ident=ident) if editando else url_for('criar') }}">
```

(apagar a linha `<input type="hidden" name="c" ...>`)
- linhas 103-104: `<form class="remover" method="post" action="{{ url_for('remover', ident=ident) }}">` (apagar a linha seguinte, com o `name="c"`).

`templates/_macros.html` (linha 34): `href="{{ url_for('editar', ident=item.ident, voltar=voltar) }}">`

`templates/inicio.html`:
- linha 234: `<a class="item-texto" href="{{ url_for('editar', ident=item.ident, voltar=aqui) }}">`
- linha 239: `<form method="post" action="{{ url_for('marcar_como_pago', ident=item.ident) }}">` (apagar a linha 240, do `name="c"`).

`templates/pagar.html`:
- linha 17: `<a class="item-texto" href="{{ url_for('editar', ident=item.ident, voltar=item.l.data[:7]) }}">`
- linha 22: `<form method="post" action="{{ url_for('marcar_como_pago', ident=item.ident) }}">` (apagar a linha 23).

Conferir que não sobrou nenhuma referência:

Run: `grep -rn "indice\|item.chave\|name=\"c\"\|chave_do_lancamento" templates app_web.py test_app_web.py`
Expected: nenhuma linha.

- [ ] **Step 5: Rodar e ver passar**

Run: `.venv/Scripts/python.exe -m unittest -v`
Expected: tudo `OK` (banco, finanças e web).

- [ ] **Step 6: Commit**

```bash
git add app_web.py test_app_web.py templates/
git commit -m "App web identifica lançamentos pelo id do banco

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: CSRF, cabeçalhos de segurança e confirmações sem JavaScript inline

**Files:**
- Modify: `app_web.py` (`criar_app`: config, `before_request`, `after_request`, `context_processor`)
- Create: `templates/expirou.html`, `static/confirmar.js`
- Modify: todos os templates com `method="post"` (`base.html` 2, `categorias.html` 2, `cofrinho.html` 2, `conta.html` 1, `contas.html` 1, `entrar.html` 1, `formulario.html` 2, `importar.html` 1, `importar_revisar.html` 1, `inicio.html` 1, `mais.html` 1, `metas.html` 3, `orcamentos.html` 1, `pagar.html` 1, `recorrentes.html` 1), além dos 5 `onclick`/`onsubmit`
- Test: `test_app_web.py`

**Interfaces:**
- Produces: função de template `campo_csrf()`, que devolve `<input type="hidden" name="csrf" value="...">`; a sessão guarda o token em `session["csrf"]`; POST sem token válido recebe status 400 com `expirou.html`.

- [ ] **Step 1: Cliente de teste com token e testes que falham**

Em `test_app_web.py`, depois dos imports:

```python
import os
import re
from unittest import mock

from flask.testing import FlaskClient


class ClienteComToken(FlaskClient):
    """Cliente de teste que manda o token CSRF em todo POST, como o navegador
    faz com o campo escondido dos formulários."""

    def post(self, *args, **kwargs):
        with self.session_transaction() as sessao:
            token = sessao.setdefault("csrf", "token-de-teste")
        dados = kwargs.setdefault("data", {})
        if isinstance(dados, dict):
            dados.setdefault("csrf", token)
        return super().post(*args, **kwargs)


def cliente_de(app):
    app.config["TESTING"] = True
    app.test_client_class = ClienteComToken
    return app.test_client()
```

No `setUp`, substituir as três linhas `app = criar_app(...)`, `app.config["TESTING"] = True` e `self.cliente = app.test_client()` por:

```python
        self.app = criar_app(RESUMO, self.arquivo)
        self.cliente = cliente_de(self.app)
```

Em `test_continua_conectado_quando_o_programa_reabre`, trocar `criar_app(...).test_client()` por `cliente_de(criar_app(...))` nas três ocorrências.

Novos testes, numa seção `# ---------------- Segurança ----------------`:

```python
    def test_post_sem_token_e_recusado(self):
        self.entrar()
        # Cliente comum (não o ClienteComToken): manda o cookie da sessão, mas não o token
        sem_token = FlaskClient(self.app, self.app.response_class)
        sem_token.set_cookie("session", self.cliente.get_cookie("session").value)
        resposta = sem_token.post("/novo", data={"tipo": "despesa", "valor": "10", "descricao": "x",
                                                 "categoria_despesa": "Lazer"})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("A página expirou", resposta.get_data(as_text=True))
        self.assertEqual(self.dados()["lancamentos"], [])

    def test_post_com_token_errado_e_recusado(self):
        self.entrar()
        resposta = self.cliente.post("/novo", data={"csrf": "chutado", "tipo": "despesa", "valor": "10",
                                                    "descricao": "x", "categoria_despesa": "Lazer"})
        self.assertEqual(resposta.status_code, 400)

    def test_formularios_tem_o_campo_do_token(self):
        self.entrar()
        self.assertIn('name="csrf"', self.cliente.get("/novo").get_data(as_text=True))
        pasta = Path(__file__).parent / "templates"
        for arquivo in pasta.glob("*.html"):
            texto = arquivo.read_text(encoding="utf-8")
            self.assertEqual(texto.count('method="post"'), texto.count("campo_csrf()"), arquivo.name)
            self.assertIsNone(re.search(r"\son(click|submit)=", texto), arquivo.name)

    def test_cabecalhos_de_seguranca(self):
        resposta = self.cliente.get("/entrar")
        self.assertEqual(resposta.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(resposta.headers["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", resposta.headers["Content-Security-Policy"])

    def test_cookie_seguro_com_https(self):
        with mock.patch.dict(os.environ, {"CONTROLE_HTTPS": "1"}):
            app = criar_app(RESUMO, self.arquivo)
        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertFalse(criar_app(RESUMO, self.arquivo).config["SESSION_COOKIE_SECURE"])
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/Scripts/python.exe -m unittest test_app_web -v`
Expected: os 5 testes novos falham (status 302/200 em vez de 400, cabeçalho ausente, contagem de `campo_csrf()` diferente).

- [ ] **Step 3: Implementar no `app_web.py`**

Imports: acrescentar `from markupsafe import Markup` (vem junto com o Flask) e `render_template` (já está importado).

Perto das constantes do topo:

```python
# O que a página pode carregar: só o próprio site, mais as fontes do Google.
# 'unsafe-inline' em estilos porque as barras dos gráficos usam style="height: ...".
POLITICA_DE_CONTEUDO = (
    "default-src 'self'; script-src 'self'; img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
)
```

Em `criar_app`, dentro do `app.config.update(...)`:

```python
        SESSION_COOKIE_HTTPONLY=True,
        # No servidor (HTTPS), o cookie só viaja criptografado
        SESSION_COOKIE_SECURE=os.environ.get("CONTROLE_HTTPS") == "1",
```

Logo depois do bloco "Senha" (antes de `@app.before_request def pedir_senha`, para rodar primeiro):

```python
    # ---------------- Proteção dos formulários (CSRF) ----------------

    def token_csrf():
        """Um segredo por sessão, que vai escondido em cada formulário. Outro site
        não consegue lê-lo, então não consegue enviar formulários em seu nome."""
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    @app.before_request
    def conferir_csrf():
        if request.method != "POST":
            return None
        esperado = session.get("csrf", "")
        if not esperado or not compare_digest(request.form.get("csrf", ""), esperado):
            return render_template("expirou.html"), 400
        return None

    @app.after_request
    def cabecalhos_de_seguranca(resposta):
        resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
        resposta.headers.setdefault("X-Frame-Options", "DENY")
        resposta.headers.setdefault("Referrer-Policy", "same-origin")
        resposta.headers.setdefault("Content-Security-Policy", POLITICA_DE_CONTEUDO)
        return resposta
```

No `context_processor` `funcoes_das_paginas`, acrescentar ao dicionário:

```python
                "campo_csrf": lambda: Markup('<input type="hidden" name="csrf" value="{}">').format(token_csrf()),
```

(`compare_digest` já é importado em `app_web.py`, usado em `senha_confere`. Confirmar com `grep -n compare_digest app_web.py`.)

- [ ] **Step 4: Página de erro e script de confirmação**

`templates/expirou.html`:

```html
{% extends "base.html" %}

{% block titulo %}Página expirada{% endblock %}

{% block conteudo %}
  <div class="entrar">
    <h1>A página expirou</h1>
    <p class="suave">Por segurança, o formulário não foi enviado. Volte, recarregue a página e tente de novo.</p>
    <a class="botao botao-largo" href="{{ url_for('inicio') }}">Voltar ao início</a>
  </div>
{% endblock %}
```

`static/confirmar.js`:

```js
// Pede confirmação antes de enviar formulários perigosos (remover, apagar...).
// O texto vem do atributo data-confirmar do formulário ou do botão clicado.
// Fica num arquivo separado porque a política de segurança da página não deixa
// rodar JavaScript escrito direto no HTML.
document.addEventListener("submit", function (evento) {
  var botao = evento.submitter;
  var texto = (botao && botao.dataset.confirmar) || evento.target.dataset.confirmar;
  if (texto && !window.confirm(texto)) {
    evento.preventDefault();
  }
});
```

`templates/base.html`, dentro do `<head>`, depois do link do `estilo.css`:

```html
  <script src="{{ url_for('static', filename='confirmar.js') }}" defer></script>
```

- [ ] **Step 5: Campo do token em todos os formulários e `data-confirmar`**

Em cada template da lista de **Files**, logo depois de cada linha que abre um `<form ... method="post" ...>` (a tag pode ocupar várias linhas: coloque o campo depois do `>` que fecha a tag), acrescentar:

```html
    {{ campo_csrf() }}
```

Trocar os 5 handlers inline:
- `templates/categorias.html:37`: `onclick="return confirm('Remover esta categoria?')"` → `data-confirmar="Remover esta categoria?"`
- `templates/cofrinho.html:70`: `onsubmit="return confirm('Apagar este movimento do histórico?')"` → `data-confirmar="Apagar este movimento do histórico?"`
- `templates/conta.html:40`: → `data-confirmar="Remover esta conta? Os lançamentos dela continuam na lista."`
- `templates/metas.html:42`: → `data-confirmar="Remover esta meta?"`
- `templates/recorrentes.html:26`: → `data-confirmar="Parar de repetir este lançamento? Os que já foram criados continuam na lista."`

Conferir as contagens:

Run: `for f in templates/*.html; do echo "$f $(grep -c 'method="post"' $f) $(grep -c 'campo_csrf()' $f)"; done`
Expected: em cada linha, os dois números são iguais.

- [ ] **Step 6: Rodar e ver passar**

Run: `.venv/Scripts/python.exe -m unittest -v`
Expected: tudo `OK`.

- [ ] **Step 7: Conferir no navegador que as confirmações funcionam**

Run: `.venv/Scripts/python.exe app_web.py` (criar uma senha de teste, se ele pedir), abrir `http://localhost:5000`, entrar, ir em Categorias, clicar em "Remover categoria" e cancelar. Expected: aparece a caixa de confirmação e nada é removido. O console do navegador (F12) não mostra erros de CSP. Fechar com Ctrl+C.

- [ ] **Step 8: Commit**

```bash
git add app_web.py test_app_web.py templates/ static/confirmar.js
git commit -m "Proteção CSRF, cabeçalhos de segurança e confirmações sem JavaScript inline

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Bloqueio de login, senha mínima, configuração e `wsgi.py`

**Files:**
- Modify: `app_web.py` (`entrar`, `criar_app`, `pedir_senha_nova`, `main`; nova `app_da_configuracao`)
- Create: `wsgi.py`
- Test: `test_app_web.py`

**Interfaces:**
- Consumes: `banco.ler_controle`, `banco.gravar_controle` (Task 1); `financas.ARQUIVO` (Task 2).
- Produces:
  - `app_web.MAXIMO_ERROS = 5`, `app_web.MINUTOS_BLOQUEIO = 15`, `app_web.TAMANHO_MINIMO_SENHA = 8`
  - `app.config["ESPERA_SENHA_ERRADA"]` (segundos; 1 por padrão, os testes usam 0)
  - `app_web.app_da_configuracao(arquivo_config=ARQUIVO_CONFIG) -> Flask`: lança `SystemExit` sem senha ou chave.
  - `wsgi.application`

- [ ] **Step 1: Testes que falham**

Em `test_app_web.py`: trocar `SENHA = "segredo"` por `SENHA = "segredo-forte"`. No `setUp`, depois de criar `self.app`: `self.app.config["ESPERA_SENHA_ERRADA"] = 0`. Acrescentar `import app_web` aos imports. Novos testes na seção de segurança:

```python
    def errar(self, vezes, cliente=None):
        for _ in range(vezes):
            (cliente or self.cliente).post("/entrar", data={"senha": "chute"})

    def test_bloqueia_depois_de_cinco_erros(self):
        self.errar(app_web.MAXIMO_ERROS)
        resposta = self.cliente.post("/entrar", data={"senha": SENHA})  # mesmo a senha certa
        self.assertIn("Muitas tentativas", resposta.get_data(as_text=True))
        self.assertEqual(self.cliente.get("/").status_code, 302)

    def test_bloqueio_continua_depois_de_reabrir(self):
        self.errar(app_web.MAXIMO_ERROS)
        outro = criar_app(RESUMO, self.arquivo)
        outro.config["ESPERA_SENHA_ERRADA"] = 0
        resposta = cliente_de(outro).post("/entrar", data={"senha": SENHA})
        self.assertIn("Muitas tentativas", resposta.get_data(as_text=True))

    def test_bloqueio_acaba_depois_do_tempo(self):
        self.errar(app_web.MAXIMO_ERROS)
        depois = app_web.datetime.now() + app_web.timedelta(minutes=app_web.MINUTOS_BLOQUEIO, seconds=1)
        with mock.patch("app_web.agora", return_value=depois):
            self.entrar()
        self.assertEqual(self.cliente.get("/").status_code, 200)

    def test_acertar_zera_o_contador(self):
        self.errar(app_web.MAXIMO_ERROS - 1)
        self.entrar()
        self.cliente.post("/sair")
        self.errar(app_web.MAXIMO_ERROS - 1)
        self.entrar()
        self.assertEqual(self.cliente.get("/").status_code, 200)

    def test_senha_curta_antiga_entra_com_aviso(self):
        app = criar_app(resumo_da_senha("1234"), self.arquivo)
        cliente = cliente_de(app)
        resposta = cliente.post("/entrar", data={"senha": "1234"}, follow_redirects=True)
        self.assertIn("menos de 8 caracteres", resposta.get_data(as_text=True))

    def test_entrar_sem_erros_nao_cria_o_banco(self):
        self.entrar()
        self.assertFalse(self.arquivo.exists())

    def test_app_da_configuracao(self):
        config = Path(self.pasta.name) / "config-web.json"
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CONTROLE_SENHA", None)
            os.environ.pop("CONTROLE_CHAVE", None)
            with self.assertRaises(SystemExit):
                app_web.app_da_configuracao(config)
            salvar_config({"senha": RESUMO, "chave": "abc"}, config)
            app = app_web.app_da_configuracao(config)
        self.assertEqual(app.config["SECRET_KEY"], "abc")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/Scripts/python.exe -m unittest test_app_web -v`
Expected: falham `test_bloqueia...`, `test_bloqueio...`, `test_acertar...` (este pode passar por acaso, e tudo bem), `test_senha_curta...` e `test_app_da_configuracao` (`AttributeError`).

- [ ] **Step 3: Implementar**

Imports em `app_web.py`: `from datetime import date, datetime, timedelta` e `import banco`, além de `import financas` (para `financas.ARQUIVO`).

Constantes, perto de `PORTA`:

```python
# Senha: depois de 5 erros seguidos, o login fica bloqueado por 15 minutos
# (mesmo que o programa seja reaberto: o contador fica no banco)
MAXIMO_ERROS = 5
MINUTOS_BLOQUEIO = 15
TAMANHO_MINIMO_SENHA = 8


def agora():
    """A hora atual (separada para os testes poderem adiantar o relógio)."""
    return datetime.now()
```

Em `criar_app`, junto de `trava = threading.Lock()`:

```python
    caminho_banco = Path(arquivo or financas.ARQUIVO)
    # Uma tentativa de senha por vez: quem tenta adivinhar não ganha nada
    # mandando várias ao mesmo tempo
    trava_da_senha = threading.Lock()
```

e no `app.config.update(...)`: `ESPERA_SENHA_ERRADA=1,`.

Substituir a rota `entrar`:

```python
    def tentar_senha(digitada):
        """Confere a senha respeitando o bloqueio. Retorna a mensagem de erro, ou None se entrou."""
        with trava_da_senha:
            bloqueado_ate = banco.ler_controle(caminho_banco, "bloqueado_ate", "")
            if bloqueado_ate and datetime.fromisoformat(bloqueado_ate) > agora():
                minutos = math.ceil((datetime.fromisoformat(bloqueado_ate) - agora()).total_seconds() / 60)
                return f"Muitas tentativas erradas. Espere {minutos} minuto(s) e tente de novo."
            if senha_confere(digitada, senha):
                if banco.ler_controle(caminho_banco, "erros_login", "0") != "0" or bloqueado_ate:
                    banco.gravar_controle(caminho_banco, {"erros_login": "0", "bloqueado_ate": ""})
                return None
            erros = int(banco.ler_controle(caminho_banco, "erros_login", "0")) + 1
            if erros >= MAXIMO_ERROS:
                ate = agora() + timedelta(minutes=MINUTOS_BLOQUEIO)
                banco.gravar_controle(caminho_banco, {"erros_login": "0", "bloqueado_ate": ate.isoformat()})
            else:
                banco.gravar_controle(caminho_banco, {"erros_login": str(erros)})
            time.sleep(app.config["ESPERA_SENHA_ERRADA"])  # atrasa quem tenta adivinhar
            return "Senha incorreta."

    @app.route("/entrar", methods=["GET", "POST"])
    def entrar():
        erro = None
        if request.method == "POST":
            digitada = request.form.get("senha", "")
            erro = tentar_senha(digitada)
            if erro is None:
                session.clear()
                session.permanent = True  # continua logado por 90 dias
                session["entrou"] = True
                if len(digitada) < TAMANHO_MINIMO_SENHA:
                    flash(f"Sua senha tem menos de {TAMANHO_MINIMO_SENHA} caracteres. Para trocar, rode "
                          "\"python app_web.py --nova-senha\" no computador.", "aviso")
                return redirect(url_for("inicio"))
        return render_template("entrar.html", erro=erro)
```

`pedir_senha_nova`: trocar `if len(senha) < 4:` e a mensagem por:

```python
        if len(senha) < TAMANHO_MINIMO_SENHA:
            print(f"Use pelo menos {TAMANHO_MINIMO_SENHA} caracteres.")
```

Nova função (antes de `main`) e `main` refeito:

```python
def app_da_configuracao(arquivo_config=ARQUIVO_CONFIG):
    """O app com a senha e a chave guardadas em config-web.json (ou nas variáveis
    de ambiente CONTROLE_SENHA e CONTROLE_CHAVE). É o que o servidor usa (wsgi.py)."""
    config = carregar_config(arquivo_config)
    senha = os.environ.get("CONTROLE_SENHA") or config.get("senha")
    chave = os.environ.get("CONTROLE_CHAVE") or config.get("chave")
    if not senha or not chave:
        raise SystemExit("Crie a senha antes: python app_web.py --nova-senha --so-senha")
    return criar_app(senha, chave=chave)


def configurar_senha(nova_senha):
    """Pede a senha (se ainda não existe, ou se pediu uma nova) e guarda a configuração."""
    config = carregar_config()
    if nova_senha:
        # Chave nova também: quem entrou com a senha antiga precisa digitar a nova
        config.pop("chave", None)
    if nova_senha or not (os.environ.get("CONTROLE_SENHA") or config.get("senha")):
        config["senha"] = resumo_da_senha(pedir_senha_nova())
        print("Senha guardada. Ela não será pedida de novo neste computador.")
    config.setdefault("chave", secrets.token_hex(32))
    salvar_config(config)


def main():
    argumentos = sys.argv[1:]
    configurar_senha("--nova-senha" in argumentos)
    if "--so-senha" in argumentos:  # no servidor: só configura, quem roda o app é o wsgi.py
        return
    app = app_da_configuracao()

    endereco = f"http://localhost:{PORTA}"
    print()
    print("  Controle de Gastos no navegador")
    print(f"  No celular (mesmo Wi-Fi):  http://{endereco_na_rede()}:{PORTA}")
    print(f"  Neste computador:          {endereco}")
    print("  Para trocar a senha:       python app_web.py --nova-senha")
    print("  Para fechar, aperte Ctrl+C.")
    print()
    if "--sem-navegador" not in argumentos:
        threading.Timer(1.5, abrir_janela, [endereco]).start()
    try:
        app.run(host="0.0.0.0", port=PORTA)
    except OSError:
        print(f"A porta {PORTA} já está em uso. O programa já está aberto em outra janela?")
        sys.exit(1)
```

Atenção: antes, uma senha vinda de `CONTROLE_SENHA` não era gravada no arquivo. Isso continua assim: `configurar_senha` só pede uma senha nova se não houver nem variável nem senha guardada.

`wsgi.py`:

```python
"""
Ponto de entrada para o servidor (PythonAnywhere ou outro servidor WSGI).

O servidor importa este arquivo e usa a variável "application". A senha e a
chave vêm de config-web.json (crie com: python app_web.py --nova-senha --so-senha)
ou das variáveis de ambiente CONTROLE_SENHA e CONTROLE_CHAVE.
"""

from app_web import app_da_configuracao

application = app_da_configuracao()
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/Scripts/python.exe -m unittest -v`
Expected: tudo `OK`.

- [ ] **Step 5: Conferir o `wsgi.py` de verdade**

Run: `.venv/Scripts/python.exe -c "import wsgi; print(wsgi.application.name)"`
Expected: imprime `app_web` (usa o `config-web.json` real do projeto, que já existe). Se ele não existir, a saída esperada é a mensagem "Crie a senha antes...".

- [ ] **Step 6: Commit**

```bash
git add app_web.py test_app_web.py wsgi.py
git commit -m "Bloqueio de login após 5 erros, senha mínima de 8 caracteres e wsgi.py para o servidor

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Aposentar as versões antigas e atualizar a documentação

**Files:**
- Delete: `app_gastos.py`, `controle_gastos.py`
- Modify: `README.md`, `.gitignore`, `iniciar.bat` (se citar as versões removidas), docstring de `app_web.py` (se citar as versões removidas), `test_app_web.py` e `test_financas.py` (docstrings que citam `gastos.json`)

- [ ] **Step 1: Confirmar que nada importa os arquivos que saem**

Run: `grep -rn "app_gastos\|controle_gastos" --include=*.py --include=*.bat --include=*.md .`
Expected: só aparecem `README.md` e os próprios arquivos. Se algum `.py` restante importar algum deles, ajuste antes de apagar.

- [ ] **Step 2: Remover e atualizar**

```bash
git rm app_gastos.py controle_gastos.py
```

`.gitignore`, na seção "Dados pessoais":

```
gastos.json
gastos.db
gastos.db.migrando
gastos-migrado.json
gastos-corrompido-*
config-web.json
backups/
*.json.tmp
lancamentos*.csv
```

(o `gastos-corrompido-*` substitui o antigo `gastos-corrompido-*.json`)

`iniciar.bat`: ler o arquivo. Se ele só roda `app_web.py`, não mexer. Se citar outra versão, trocar por `app_web.py`.

Docstrings: em `app_web.py`, `test_app_web.py` e `test_financas.py`, trocar menções a `gastos.json` por `gastos.db`, e "a versão de janela ou de terminal" por "outra página aberta ao mesmo tempo". Conferir com `grep -n "gastos.json\|versão de janela\|terminal" app_web.py test_app_web.py test_financas.py financas.py`; ficam só as menções à migração do JSON antigo.

`README.md`, reescrever estas partes (o resto, com a lista de funcionalidades, continua):
- **Topo:** "Programa em Python para controlar as finanças pessoais, usado pelo navegador (no celular ou no computador)." Remover a tabela das três versões e o parágrafo sobre tkinter. Deixar: "Precisa do Python 3.9 ou mais novo e do Flask (`pip install -r requirements.txt`). No Windows, dê dois cliques em `iniciar.bat`."
- Remover a frase "Editar um lançamento: na janela, é só dar um duplo clique na linha", a seção "Só na versão para o navegador" vira parte de "Funcionalidades", e as menções a "nas duas versões".
- **Nova seção "Usar de qualquer lugar (PythonAnywhere)"**, com estes passos:

~~~markdown
## Usar de qualquer lugar (PythonAnywhere)

Para lançar gastos no celular fora de casa, o programa pode ficar num servidor
gratuito, com endereço próprio e HTTPS (cadeado).

1. Crie uma conta gratuita em pythonanywhere.com. O endereço será `seunome.pythonanywhere.com`.
2. Abra um **Bash console** (aba Consoles) e baixe o código:
   `git clone <endereço do seu repositório> controle`
3. Crie o ambiente e instale o Flask:
   `cd controle && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
4. Crie a senha (mínimo de 8 caracteres): `.venv/bin/python app_web.py --nova-senha --so-senha`
5. Para levar os dados do computador: envie o seu `gastos.db` (ou o `gastos.json` antigo)
   para a pasta `controle` pela aba **Files**. Na primeira abertura, o JSON é convertido sozinho.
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

No plano gratuito, o site fica no ar por 3 meses: entre na aba **Web** e clique em
**Run until 3 months from today** antes de vencer (o PythonAnywhere avisa por e-mail).
Os backups diários ficam na pasta `backups/` do servidor. Para trazer uma cópia,
baixe pela aba **Files**.
~~~

- **Organização do código:** a tabela fica `banco.py` (banco SQLite: tabelas, transações, backup), `financas.py`, `app_web.py`, `wsgi.py`, `iniciar.bat`, `requirements.txt`, `templates/`, `static/` (`estilo.css`, `confirmar.js`), `test_banco.py`, `test_financas.py`, `test_app_web.py`, `gastos.db`, `config-web.json` e `backups/`.
- **Segurança dos dados:** trocar os itens do arquivo temporário e do "duas versões abertas" por:
  - "Os dados ficam num banco SQLite. Cada gravação é uma transação: se algo der errado no meio, nada fica pela metade."
  - "Se duas páginas gravarem ao mesmo tempo, a segunda é recusada com um aviso, em vez de apagar o que a primeira gravou."
  - "Na primeira abertura, o `gastos.json` da versão antiga é passado para o banco e guardado como `gastos-migrado.json`."
  - "Senha: guardada só como resumo (scrypt). Depois de 5 erros seguidos, o login fica bloqueado por 15 minutos. Senhas novas precisam de pelo menos 8 caracteres."
  - "Todos os formulários levam um código secreto (proteção CSRF), e o servidor envia cabeçalhos que impedem a página de ser embutida em outros sites."
  - Manter os itens dos centavos e do banco ou arquivo corrompido (ajustando para `gastos-corrompido-<data>.db`).
- **Testes:** "`python -m unittest -v`" e um parágrafo curto que cite os três arquivos de teste (sem números fixos de testes, que mudam).

- [ ] **Step 3: Rodar a suíte**

Run: `.venv/Scripts/python.exe -m unittest`
Expected: `OK`.

- [ ] **Step 4: Commit**

```bash
git add -A
git status   # conferir: não pode aparecer gastos.db, config-web.json nem backups/
git commit -m "Remove as versões de janela e de terminal e atualiza o README com o guia do PythonAnywhere

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Revisão de bugs

**Files:**
- Modify: `app_web.py` (`confirmar_importacao`), e o que mais a revisão confirmar
- Test: `test_app_web.py` e `test_financas.py`

- [ ] **Step 1: Teste do bug já confirmado (importação com quantidade inválida)**

`confirmar_importacao` faz `int(request.form.get("quantidade", 0) or 0)`: com `quantidade=abc` isso dá `ValueError` sem tratamento (erro 500), e com um número enorme roda um laço gigante. Teste em `test_app_web.py`:

```python
    def test_importar_quantidade_invalida(self):
        self.entrar()
        for quantidade in ("abc", "-1", "99999999999"):
            resposta = self.cliente.post("/importar/confirmar", data={"quantidade": quantidade},
                                         follow_redirects=True)
            self.assertEqual(resposta.status_code, 200, quantidade)
        self.assertEqual(self.dados()["lancamentos"], [])
```

Run: `.venv/Scripts/python.exe -m unittest test_app_web.TesteSite.test_importar_quantidade_invalida -v`
Expected: FAIL com status 500 em `"abc"`.

- [ ] **Step 2: Corrigir**

Importar `MAXIMO_IMPORTACAO` de `financas` (junto dos outros nomes do `from financas import (...)`) e, em `confirmar_importacao`, substituir o `for i in range(int(...))` por:

```python
            texto = request.form.get("quantidade", "")
            quantidade = min(int(texto), MAXIMO_IMPORTACAO) if texto.isdigit() else 0
            for i in range(quantidade):
```

Run: o mesmo teste. Expected: PASS.

- [ ] **Step 3: Revisar o resto, com um teste para cada bug confirmado**

Ler por inteiro `financas.py` e `app_web.py`, procurando especificamente:
1. Todo `int(...)`, `float(...)`, `date.fromisoformat(...)` e `datetime.fromisoformat(...)` aplicado a `request.form`/`request.args` sem `try` (erro 500 com entrada malformada). Testar cada rota com o campo `"abc"`.
2. Rotas com `<identificador>` (contas, metas, cofrinho, recorrentes) recebendo um id que não existe: precisam de 404 ou aviso, nunca de 500.
3. Datas no limite: compra no dia exato do fechamento do cartão (`mes_da_fatura`), fechamento no dia 31 em fevereiro, vencimento menor que o fechamento, parcelas começando em 31 de janeiro, recorrente no dia 29 de fevereiro em ano não bissexto.
4. `marcar_pago` muda a data para hoje: uma conta a pagar lançada num cartão muda de fatura ao ser paga? Se mudar, isso é bug: escrever o teste e corrigir para manter a data quando o lançamento estiver num cartão.
5. Valores no limite: `VALOR_MAXIMO`, parcelas com valor menor que a quantidade, orçamento `0`, meta com `guardado` maior que `alvo`.

Para cada suspeita: escrever o teste primeiro e rodar.
- Se o teste **falha**, é bug confirmado: corrigir com o menor código possível, rodar a suíte e fazer um commit para cada bug com a mensagem `Corrige: <o que acontecia>`.
- Se o teste **passa**, o comportamento está certo: manter o teste só se ele cobre algo que nenhum outro teste cobre.

Registrar em uma lista (para o relatório final ao usuário) cada suspeita, se foi confirmada e o que foi feito.

- [ ] **Step 4: Commit do bug da importação**

```bash
git add app_web.py test_app_web.py
git commit -m "Corrige: importar com quantidade inválida dava erro 500

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Verificação final com os dados reais

**Files:** nenhum versionado.

- [ ] **Step 1: Suíte completa**

Run: `.venv/Scripts/python.exe -m unittest -v 2>&1 | tail -5`
Expected: `OK` e nenhum `skipped`.

- [ ] **Step 2: Migração dos dados reais, numa cópia**

```bash
mkdir -p "$TMPDIR/migracao" && cp gastos.json "$TMPDIR/migracao/"
.venv/Scripts/python.exe -c "import sys, financas; d = financas.carregar_dados(sys.argv[1]); print({k: len(v) for k, v in d.items()})" "$TMPDIR/migracao/gastos.db"
ls "$TMPDIR/migracao"
```

Expected: as contagens batem com as do JSON original (5 lançamentos, 0 orçamentos, 0 recorrentes, 2 tipos de categorias, 0 ícones, 1 conta, 0 metas, 1 movimento no cofrinho), e a pasta tem `gastos.db` e `gastos-migrado.json`. O `gastos.json` real do projeto **não** foi tocado.

- [ ] **Step 3: Rodar o app de verdade**

Run: `.venv/Scripts/python.exe app_web.py`. Entrar, conferir que os 5 lançamentos aparecem (a migração do JSON real acontece aqui), lançar uma despesa, editar, remover, desfazer e marcar uma conta como paga. Fechar com Ctrl+C. Conferir que existem `gastos.db` e `gastos-migrado.json`, e que `git status` não mostra nenhum dos dois.
```
