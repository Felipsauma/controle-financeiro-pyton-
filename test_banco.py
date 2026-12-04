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
