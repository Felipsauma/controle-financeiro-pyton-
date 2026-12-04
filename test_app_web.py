"""
Testes automáticos da versão para o navegador (app_web.py).

Como rodar:  python -m unittest -v
(precisa do Flask instalado; sem ele, estes testes são pulados)

Cada teste usa uma pasta temporária (apagada no final), então o seu
gastos.db nunca é tocado.
"""

import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

try:
    import flask  # noqa: F401
except ImportError:
    raise unittest.SkipTest("Flask não está instalado (pip install flask)")

import app_web
from app_web import (
    carregar_config,
    criar_app,
    resumo_da_senha,
    salvar_config,
    senha_confere,
)
from financas import carregar_dados, mes_atual, somar_meses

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


SENHA = "segredo-forte"
RESUMO = resumo_da_senha(SENHA)  # calculado uma vez só: o scrypt é lento de propósito


class TesteSite(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.arquivo = Path(self.pasta.name) / "gastos.db"
        self.app = criar_app(RESUMO, self.arquivo)
        self.app.config["ESPERA_SENHA_ERRADA"] = 0
        self.cliente = cliente_de(self.app)

    def tearDown(self):
        self.pasta.cleanup()

    def entrar(self):
        self.cliente.post("/entrar", data={"senha": SENHA})

    def dados(self):
        return carregar_dados(self.arquivo)

    def escrever(self, conteudo):
        """Escreve um gastos.json da versão antiga: o app migra na próxima página."""
        self.arquivo.with_suffix(".json").write_text(json.dumps(conteudo), encoding="utf-8")

    def adicionar(self, **campos):
        formulario = {"tipo": "despesa", "valor": "25,90", "descricao": "Almoço",
                      "categoria_despesa": "Alimentação", "data": date.today().isoformat()}
        formulario.update(campos)
        return self.cliente.post("/novo", data=formulario, follow_redirects=True)

    # ---------------- Senha ----------------

    def test_sem_senha_vai_para_a_tela_de_entrar(self):
        resposta = self.cliente.get("/")
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/entrar", resposta.headers["Location"])

    def test_senha_errada_nao_entra(self):
        resposta = self.cliente.post("/entrar", data={"senha": "chute"})
        self.assertIn("Senha incorreta", resposta.get_data(as_text=True))
        self.assertEqual(self.cliente.get("/").status_code, 302)

    def test_senha_certa_entra(self):
        self.entrar()
        self.assertEqual(self.cliente.get("/").status_code, 200)

    def test_senha_guardada_como_resumo(self):
        guardada = resumo_da_senha(SENHA)
        self.assertNotIn(SENHA, json.dumps(guardada))
        self.assertTrue(senha_confere(SENHA, guardada))
        self.assertFalse(senha_confere("chute", guardada))

    def test_continua_conectado_quando_o_programa_reabre(self):
        # Mesma chave = o cookie de quem entrou continua valendo
        guardada = RESUMO
        primeira = cliente_de(criar_app(guardada, self.arquivo, chave="mesma-chave"))
        primeira.post("/entrar", data={"senha": SENHA})
        cookie = primeira.get_cookie("session").value

        segunda = cliente_de(criar_app(guardada, self.arquivo, chave="mesma-chave"))
        segunda.set_cookie("session", cookie)
        self.assertEqual(segunda.get("/").status_code, 200)

        outra_chave = cliente_de(criar_app(guardada, self.arquivo, chave="outra-chave"))
        outra_chave.set_cookie("session", cookie)
        self.assertEqual(outra_chave.get("/").status_code, 302)

    def test_config_corrompida_comeca_vazia(self):
        config = Path(self.pasta.name) / "config-web.json"
        config.write_text("{ isso não é json", encoding="utf-8")
        self.assertEqual(carregar_config(config), {})
        salvar_config({"chave": "abc"}, config)
        self.assertEqual(carregar_config(config), {"chave": "abc"})

    def test_icone_abre_sem_senha(self):
        # O iPhone busca o ícone sozinho, sem a sessão de quem entrou
        resposta = self.cliente.get("/apple-touch-icon.png")
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.data.startswith(b"\x89PNG"))

    def test_sair(self):
        self.entrar()
        self.cliente.post("/sair")
        self.assertEqual(self.cliente.get("/").status_code, 302)

    # ---------------- Lançamentos ----------------

    def test_adicionar_despesa(self):
        self.entrar()
        resposta = self.adicionar(valor="1.234,56")
        pagina = resposta.get_data(as_text=True)
        self.assertIn("Almoço", pagina)
        self.assertIn("R$ 1.234,56", pagina)
        lancamento = self.dados()["lancamentos"][0]
        self.assertEqual(lancamento["valor"], 1234.56)
        self.assertEqual(lancamento["tipo"], "despesa")

    def test_adicionar_receita_usa_as_categorias_de_receita(self):
        self.entrar()
        self.adicionar(tipo="receita", descricao="Salário", categoria_receita="Salário")
        lancamento = self.dados()["lancamentos"][0]
        self.assertEqual((lancamento["tipo"], lancamento["categoria"]), ("receita", "Salário"))

    def test_valor_invalido_mostra_erro_e_nao_salva(self):
        self.entrar()
        resposta = self.adicionar(valor="abc")
        pagina = resposta.get_data(as_text=True)
        self.assertIn("Digite um número válido", pagina)
        self.assertIn('value="Almoço"', pagina)  # o que foi digitado continua no formulário
        self.assertFalse(self.arquivo.exists())

    def test_categoria_que_nao_existe_e_recusada(self):
        self.entrar()
        resposta = self.adicionar(categoria_despesa="Inventada")
        self.assertIn("Escolha uma categoria", resposta.get_data(as_text=True))

    def test_data_no_formato_brasileiro_tambem_vale(self):
        self.entrar()
        self.adicionar(data="15/10/2026")
        self.assertEqual(self.dados()["lancamentos"][0]["data"], "2026-10-15")

    def test_repetir_todo_mes_cria_recorrente(self):
        self.entrar()
        self.adicionar(descricao="Aluguel", categoria_despesa="Moradia", repetir="on")
        dados = self.dados()
        self.assertEqual(len(dados["recorrentes"]), 1)
        self.assertEqual(dados["lancamentos"][0]["recorrente"], dados["recorrentes"][0]["id"])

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

    def test_contas_a_pagar_mostra_os_agendados(self):
        self.entrar()
        amanha = (date.today() + timedelta(days=1)).isoformat()
        self.adicionar(descricao="Cartão (2/4)", valor="177", data=amanha)
        pagina = self.cliente.get("/pagar").get_data(as_text=True)
        self.assertIn("Nada esperando pagamento. Os agendados somam R$ 177,00 e saem sozinhos.", pagina)
        self.assertIn("Agendados", pagina)
        self.assertIn("Cartão (2/4)", pagina)
        self.assertIn("amanhã", pagina)
        self.assertIn("Lançar conta a pagar", pagina)
        self.assertIn("Como funciona", pagina)

    def test_contas_a_pagar_resume_o_que_falta_pagar(self):
        self.entrar()
        self.adicionar(descricao="Luz", valor="150", pendente="on")
        self.adicionar(descricao="Água", valor="50", pendente="on")
        pagina = self.cliente.get("/pagar").get_data(as_text=True)
        self.assertIn("2 contas esperando pagamento, somando R$ 200,00.", pagina)
        self.assertIn("Paguei", pagina)

    def test_extrato_com_titulo_grande_e_dias_por_extenso(self):
        self.entrar()
        self.adicionar(descricao="Padaria", data="2026-12-05")
        pagina = self.cliente.get("/extrato?mes=2026-12").get_data(as_text=True)
        self.assertIn('Dezembro <span class="titulo-ano">2026</span>', pagina)
        self.assertIn("5 de dezembro, sábado", pagina)
        self.assertIn("Gasto médio por dia", pagina)

    def test_cofrinho_explica_e_resume(self):
        self.entrar()
        self.cliente.post("/cofrinho", data={"acao": "guardar", "valor": "300"})
        pagina = self.cliente.get("/cofrinho").get_data(as_text=True)
        self.assertIn("Guardar não tira dinheiro da sua conta.", pagina)
        self.assertIn("Guardado este mês", pagina)
        self.assertIn("Separado para metas", pagina)
        self.assertIn('class="cofrinho-total">R$ 300,00', pagina)

    def test_links_da_lista_usam_o_id(self):
        self.entrar()
        self.adicionar()
        l = self.dados()["lancamentos"][0]
        self.assertIn(f'/editar/{l["id"]}', self.cliente.get("/").get_data(as_text=True))

    def test_busca(self):
        self.entrar()
        self.adicionar(descricao="Padaria")
        self.adicionar(descricao="Cinema", categoria_despesa="Lazer")
        pagina = self.cliente.get("/extrato?q=padaria").get_data(as_text=True)
        self.assertIn("Padaria", pagina)
        self.assertNotIn("Cinema", pagina)

    def test_lancamento_futuro_aparece_como_agendado(self):
        self.entrar()
        self.adicionar(data=f"{date.today().year + 1}-01-10")
        pagina = self.cliente.get("/extrato?mes=todos").get_data(as_text=True)
        self.assertIn("agendado", pagina)
        self.assertIn("Contando agendados", pagina)

    def test_mes_invalido_na_endereco_vira_o_mes_atual(self):
        self.entrar()
        self.assertEqual(self.cliente.get("/extrato?mes=abc").status_code, 200)
        self.assertEqual(self.cliente.get("/extrato?mes=2026-13").status_code, 200)

    def test_mes_fora_do_calendario_nao_quebra(self):
        self.entrar()
        self.cliente.post("/contas", data={"nome": "Nubank", "tipo": "cartao", "fechamento": "3",
                                           "vencimento": "10"})
        cartao = self.dados()["contas"][0]
        for mes in ("0000-01", "9999-12"):
            self.assertEqual(self.cliente.get(f"/extrato?mes={mes}").status_code, 200, mes)
            self.assertEqual(self.cliente.get(f"/contas/{cartao['id']}?fatura={mes}").status_code, 200, mes)

    # ---------------- Início e Extrato ----------------

    def test_mes_ou_busca_no_inicio_vao_para_o_extrato(self):
        self.entrar()
        resposta = self.cliente.get("/?mes=2026-10")
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/extrato?mes=2026-10", resposta.headers["Location"])
        self.assertIn("/extrato?q=uber", self.cliente.get("/?q=uber").headers["Location"])

    def test_inicio_mostra_so_os_ultimos_5(self):
        self.entrar()
        for i in range(1, 8):  # Gasto 7 é hoje, Gasto 1 foi há 6 dias
            self.adicionar(descricao=f"Gasto {i}", data=(date.today() - timedelta(days=7 - i)).isoformat())
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("Gasto 7", pagina)
        self.assertNotIn("Gasto 2<", pagina)
        self.assertIn('href="/extrato"', pagina)

    def test_comeco_sem_dados_nao_mostra_alerta(self):
        self.entrar()
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertNotIn("passaram do que você tem", pagina)
        self.assertNotIn("Salário ", pagina)  # sem salário cadastrado, a data não é chamada de salário
        self.assertIn("Repetir todo mês", pagina)  # explica como ligar a régua ao salário

    def test_livre_negativo_aparece_em_alerta(self):
        self.entrar()
        self.adicionar(valor="500", data=date.today().isoformat())
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("Faltam R$ 500 para você chegar ao dia", pagina)
        self.assertIn("negativo", pagina)
        self.assertNotIn("por dia", pagina)

    def test_livre_positivo_mostra_por_dia(self):
        self.entrar()
        self.adicionar(tipo="receita", valor="900", descricao="Pix", categoria_receita="Outros",
                       data=date.today().isoformat())
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("Sobram R$ 900 até o dia", pagina)
        self.assertIn("por dia", pagina)

    def test_calendario_marca_hoje_as_contas_e_o_salario(self):
        self.entrar()
        self.adicionar(tipo="receita", descricao="Salário", valor="3.000", categoria_receita="Salário",
                       data=date.today().isoformat(), repetir="on")
        self.adicionar(descricao="Luz", valor="150", pendente="on", data=date.today().isoformat())
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("dias até o salário", pagina)
        self.assertIn('class="dia hoje conta"', pagina)
        self.assertIn("Luz: R$ 150,00", pagina)
        self.assertIn('class="dia salario"', pagina)
        self.assertNotIn("Tornar recorrente", pagina)

    def test_editar_pode_passar_a_repetir_todo_mes(self):
        self.entrar()
        self.adicionar(tipo="receita", descricao="Salário", valor="3.000", categoria_receita="Salário")
        self.assertIn("Repetir todo mês", self.cliente.get("/editar/1").get_data(as_text=True))
        self.cliente.post("/editar/1", data={"tipo": "receita", "valor": "3.000", "descricao": "Salário",
                                             "categoria_receita": "Salário", "data": date.today().isoformat(),
                                             "repetir": "on"})
        dados = self.dados()
        self.assertEqual(len(dados["recorrentes"]), 1)
        self.assertEqual(dados["lancamentos"][0]["recorrente"], dados["recorrentes"][0]["id"])
        self.assertNotIn('name="repetir"', self.cliente.get("/editar/1").get_data(as_text=True))

    def test_salario_sem_repetir_oferece_tornar_recorrente(self):
        self.entrar()
        self.adicionar(tipo="receita", descricao="Salário", valor="3.000", categoria_receita="Salário")
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("O salário ainda não repete todo mês.", pagina)
        self.assertIn("Tornar recorrente", pagina)
        self.assertIn('href="/editar/1?voltar=inicio"', pagina)

    def test_inicio_mostra_contas_atrasadas_e_orcamentos(self):
        self.entrar()
        ontem = (date.today() - timedelta(days=1)).isoformat()
        self.adicionar(descricao="Água", valor="80", pendente="on", data=ontem)
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("Mais R$ 80 em contas atrasadas.", pagina)
        self.assertIn("Criar orçamento", pagina)
        self.assertIn('<span class="contador">1</span>', pagina)  # Contas a pagar no menu
        self.cliente.post("/orcamentos", data={"Lazer": "300"})
        self.assertIn("Lazer", self.cliente.get("/").get_data(as_text=True))

    def test_depois_de_editar_volta_para_onde_estava(self):
        self.entrar()
        self.adicionar(data="2026-10-15")
        l = self.dados()["lancamentos"][0]
        campos = {"tipo": "despesa", "valor": "30", "descricao": "Jantar",
                  "categoria_despesa": "Alimentação", "data": "2026-10-15"}
        resposta = self.cliente.post(f"/editar/{l['id']}", data=dict(campos, voltar="2026-10"))
        self.assertIn("/extrato?mes=2026-10", resposta.headers["Location"])
        resposta = self.cliente.post(f"/editar/{l['id']}", data=dict(campos, voltar=""))
        self.assertTrue(resposta.headers["Location"].endswith("/"), resposta.headers["Location"])

    # ---------------- Orçamentos, recorrentes, categorias ----------------

    def test_orcamentos(self):
        self.entrar()
        self.cliente.post("/orcamentos", data={"Lazer": "300", "Alimentação": ""})
        self.assertEqual(self.dados()["orcamentos"], {"Lazer": 300.0})

        self.adicionar(descricao="Show", valor="350", categoria_despesa="Lazer")
        pagina = self.cliente.get(f"/extrato?mes={mes_atual()}").get_data(as_text=True)
        self.assertIn("Passou R$ 50,00", pagina)

    def test_orcamento_invalido_nao_salva_nada(self):
        self.entrar()
        resposta = self.cliente.post("/orcamentos", data={"Lazer": "300", "Saúde": "xyz"})
        self.assertIn("Confira os valores", resposta.get_data(as_text=True))
        self.assertFalse(self.arquivo.exists())

    def test_parar_recorrente(self):
        self.entrar()
        self.adicionar(descricao="Netflix", categoria_despesa="Lazer", repetir="on")
        identificador = self.dados()["recorrentes"][0]["id"]
        self.assertIn("Netflix", self.cliente.get("/recorrentes").get_data(as_text=True))
        self.cliente.post(f"/recorrentes/{identificador}/parar")
        dados = self.dados()
        self.assertEqual(dados["recorrentes"], [])
        self.assertEqual(len(dados["lancamentos"]), 1)  # o que já foi criado continua

    def test_categorias(self):
        self.entrar()
        self.cliente.post("/categorias", data={"tipo": "despesa", "acao": "adicionar", "nome": "Pets"})
        self.assertIn("Pets", self.dados()["categorias"]["despesa"])

        self.adicionar(categoria_despesa="Pets")
        resposta = self.cliente.post("/categorias", follow_redirects=True,
                                     data={"tipo": "despesa", "acao": "remover", "nome": "Pets"})
        self.assertIn("não pode ser removida", resposta.get_data(as_text=True))
        self.assertIn("Pets", self.dados()["categorias"]["despesa"])

    # ---------------- Funções novas ----------------

    def test_compra_parcelada(self):
        self.entrar()
        resposta = self.adicionar(descricao="TV", valor="1.000", parcelas="4")
        self.assertIn("em 4 parcelas", resposta.get_data(as_text=True))
        lancamentos = self.dados()["lancamentos"]
        self.assertEqual([l["valor"] for l in lancamentos], [250.0] * 4)
        self.assertEqual(lancamentos[3]["descricao"], "TV (4/4)")

    def test_parcelada_nao_pode_repetir(self):
        self.entrar()
        resposta = self.adicionar(parcelas="3", repetir="on")
        self.assertIn("não pode também se repetir", resposta.get_data(as_text=True))
        self.assertFalse(self.arquivo.exists())

    def test_cartao_e_fatura(self):
        self.entrar()
        self.cliente.post("/contas", data={"nome": "Nubank", "tipo": "cartao", "fechamento": "3",
                                           "vencimento": "10", "limite": "2.000"})
        cartao = self.dados()["contas"][0]
        self.assertEqual((cartao["fechamento"], cartao["limite"]), (3, 2000.0))
        self.adicionar(descricao="Mercado", valor="89,90", conta=cartao["id"])
        self.assertEqual(self.dados()["lancamentos"][0]["conta"], cartao["id"])
        pagina = self.cliente.get(f"/contas/{cartao['id']}").get_data(as_text=True)
        self.assertIn("Mercado", pagina)
        self.assertIn("1.910,10", pagina)  # limite livre

    def test_cartao_sem_dias_mostra_erro(self):
        self.entrar()
        resposta = self.cliente.post("/contas", data={"nome": "Inter", "tipo": "cartao"})
        self.assertIn("Digite o dia do fechamento", resposta.get_data(as_text=True))

    def test_metas(self):
        self.entrar()
        self.cliente.post("/metas", data={"nome": "Viagem", "alvo": "1.000", "prazo": ""})
        meta = self.dados()["metas"][0]
        self.cliente.post(f"/metas/{meta['id']}", data={"acao": "guardar", "valor": "250"})
        self.assertEqual(self.dados()["metas"][0]["guardado"], 250.0)
        resposta = self.cliente.post(f"/metas/{meta['id']}", data={"acao": "retirar", "valor": "999"},
                                     follow_redirects=True)
        self.assertIn("Só há R$ 250,00", resposta.get_data(as_text=True))
        self.cliente.post(f"/metas/{meta['id']}", data={"acao": "remover"})
        self.assertEqual(self.dados()["metas"], [])

    def test_importar_extrato(self):
        self.entrar()
        csv_banco = "Data;Descrição;Valor\n15/10/2026;Padaria;-12,50\n16/10/2026;Pix;100,00\n"
        resposta = self.cliente.post("/importar", data={
            "extrato": (io.BytesIO(csv_banco.encode()), "extrato.csv")}, content_type="multipart/form-data")
        pagina = resposta.get_data(as_text=True)
        self.assertIn("Padaria", pagina)
        self.assertIn("2 lançamento(s) encontrados", pagina)
        self.cliente.post("/importar/confirmar", data={
            "quantidade": "2",
            "incluir_0": "on", "data_0": "2026-10-15", "descricao_0": "Padaria", "valor_0": "12,50",
            "tipo_0": "despesa", "categoria_0": "Alimentação",
            "data_1": "2026-10-16", "descricao_1": "Pix", "valor_1": "100,00",
            "tipo_1": "receita", "categoria_1": "Outros"})  # o segundo não foi marcado
        lancamentos = self.dados()["lancamentos"]
        self.assertEqual(len(lancamentos), 1)
        self.assertEqual((lancamentos[0]["descricao"], lancamentos[0]["valor"]), ("Padaria", 12.5))

    def test_importar_quantidade_invalida(self):
        self.entrar()
        for quantidade in ("abc", "-1", "²", "99999999999"):
            resposta = self.cliente.post("/importar/confirmar", data={"quantidade": quantidade},
                                         follow_redirects=True)
            self.assertEqual(resposta.status_code, 200, quantidade)
        self.assertEqual(self.dados()["lancamentos"], [])

    def test_trocar_icone_da_categoria(self):
        self.entrar()
        self.cliente.post("/categorias", data={"tipo": "despesa", "acao": "icone", "nome": "Lazer", "icone": "🎮"})
        self.assertEqual(self.dados()["icones"], {"Lazer": "🎮"})
        self.assertIn("🎮", self.cliente.get("/novo").get_data(as_text=True))

    def test_comparacao_com_o_mes_anterior(self):
        self.entrar()
        mes = mes_atual()
        anterior = somar_meses(mes, -1)
        self.adicionar(valor="100", data=f"{anterior}-10")
        self.adicionar(valor="150", data=f"{mes}-01")
        pagina = self.cliente.get(f"/extrato?mes={mes}").get_data(as_text=True)
        self.assertIn("50% a mais que em", pagina)

    def test_cofrinho(self):
        self.entrar()
        self.adicionar(tipo="receita", descricao="Salário", valor="1.000", categoria_receita="Salário")
        self.cliente.post("/cofrinho", data={"acao": "guardar", "valor": "300", "descricao": "Reserva"})
        self.assertEqual(self.dados()["cofrinho"][0]["valor"], 300.0)
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("No cofrinho", pagina)
        self.assertIn("R$ 300,00", pagina)
        self.assertIn("Sobram R$ 700 até o dia", pagina)

        resposta = self.cliente.post("/cofrinho", data={"acao": "retirar", "valor": "500"})
        self.assertIn("Só há R$ 300,00 no cofrinho", resposta.get_data(as_text=True))
        self.cliente.post("/cofrinho", data={"acao": "retirar", "valor": "100"})
        self.assertEqual([m["valor"] for m in self.dados()["cofrinho"]], [300.0, -100.0])

        retirada = self.dados()["cofrinho"][1]
        self.cliente.post(f"/cofrinho/{retirada['id']}/apagar")
        self.assertEqual(len(self.dados()["cofrinho"]), 1)

    def test_paginas_novas_abrem(self):
        self.entrar()
        for pagina in ("/cofrinho", "/pagar", "/contas", "/metas", "/importar", "/mais", "/categorias",
                       "/orcamentos", "/recorrentes", "/guilhoche.svg"):
            self.assertEqual(self.cliente.get(pagina).status_code, 200, pagina)

    # ---------------- Segurança ----------------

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

    def test_sem_fontes_externas(self):
        self.entrar()
        resposta = self.cliente.get("/")
        self.assertNotIn("googleapis", resposta.headers["Content-Security-Policy"])
        self.assertNotIn("fonts.g", resposta.get_data(as_text=True))

    def test_barra_de_abas_e_botao_de_lancar(self):
        self.entrar()
        pagina = self.cliente.get("/").get_data(as_text=True)
        abas = pagina[pagina.index('class="abas"'):]
        for destino in ('href="/"', 'href="/extrato"', 'href="/cofrinho"', 'href="/mais"', 'href="/novo"'):
            self.assertIn(destino, abas, destino)
        self.assertIn('aria-current="page"', abas)
        # No formulário de lançamento a barra some, para o teclado ter espaço
        self.assertNotIn('class="abas"', self.cliente.get("/novo").get_data(as_text=True))

    def test_cookie_seguro_com_https(self):
        with mock.patch.dict(os.environ, {"CONTROLE_HTTPS": "1"}):
            app = criar_app(RESUMO, self.arquivo)
        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertFalse(criar_app(RESUMO, self.arquivo).config["SESSION_COOKIE_SECURE"])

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

    # ---------------- Exportar e arquivos estragados ----------------

    def test_exportar_csv(self):
        self.entrar()
        self.adicionar(valor="1.234,56")
        resposta = self.cliente.get("/exportar?mes=todos")
        self.assertIn("attachment", resposta.headers["Content-Disposition"])
        texto = resposta.data.decode("utf-8-sig")
        self.assertIn("Almoço;Alimentação;-1234,56", texto)

    def test_arquivo_corrompido_e_guardado_e_avisado(self):
        self.arquivo.write_text("{ isto não é json", encoding="utf-8")
        self.entrar()
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("Nada foi apagado", pagina)
        self.assertEqual(len(list(Path(self.pasta.name).glob("gastos-corrompido-*.db"))), 1)
        # Na próxima página o aviso não se repete nem cria outro backup
        self.assertNotIn("Nada foi apagado", self.cliente.get("/").get_data(as_text=True))
        self.assertEqual(len(list(Path(self.pasta.name).glob("gastos-corrompido-*.db"))), 1)

    def test_recorrentes_vencidos_sao_criados_ao_abrir(self):
        self.escrever({"lancamentos": [], "recorrentes": [{
            "id": "abc", "tipo": "receita", "descricao": "Salário", "valor": 3500.0,
            "categoria": "Salário", "dia": 1, "ultimo_mes": "2020-01"}]})
        self.entrar()
        pagina = self.cliente.get("/").get_data(as_text=True)
        self.assertIn("adicionados automaticamente", pagina)
        self.assertGreater(len(self.dados()["lancamentos"]), 12)


if __name__ == "__main__":
    unittest.main()
