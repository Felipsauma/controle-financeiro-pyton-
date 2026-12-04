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

# Quanto esperar (segundos) quando outro programa está usando o banco
ESPERA_TRAVA = 10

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
    conexao = sqlite3.connect(str(caminho), timeout=ESPERA_TRAVA, isolation_level=None)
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
