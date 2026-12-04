"""
Ponto de entrada para o servidor (PythonAnywhere ou outro servidor WSGI).

O servidor importa este arquivo e usa a variável "application". A senha e a
chave vêm de config-web.json (crie com: python app_web.py --nova-senha --so-senha)
ou das variáveis de ambiente CONTROLE_SENHA e CONTROLE_CHAVE.
"""

from app_web import app_da_configuracao

application = app_da_configuracao()
