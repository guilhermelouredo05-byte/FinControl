"""
Testes automáticos do FinControl.

Como rodar (com o ambiente virtual ativo, na pasta do projeto):

    pytest -v

Os testes usam um banco em memória: o seu fincontrol.db NÃO é tocado.
"""

import os
import re
import threading

# Precisam ser definidos ANTES de importar o app
os.environ["SECRET_KEY"] = "chave-so-para-testes"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["FLASK_ENV"] = "development"

import pytest # type: ignore

from app import create_app
from app.extensions import db, limiter
from app.models.fundo import DepositoFundo, Fundo
from app.models.movimentacao import Movimentacao
from app.models.usuario import Usuario
from app.services import banco
from app.services import emails as servico_emails
from app.services import senha as servico_senha

app = create_app()

SENHA = "senha-bem-forte-123"


# ------------------------------------------------------------------
# Preparação
# ------------------------------------------------------------------

@pytest.fixture(autouse=True)
def banco_limpo():

    with app.app_context():
        db.drop_all()
        db.create_all()

    limiter.reset()
    limiter.enabled = False

    yield

    limiter.enabled = False


class Cliente:

    """Navegador de mentira: guarda cookies e o token CSRF."""

    def __init__(self):
        self.c = app.test_client()
        self.token = None

    def pedir(self, metodo, url, json=None, com_token=True):

        if com_token and self.token is None:
            self.token = self.c.get("/api/csrf-token").get_json()["csrf_token"]

        cabecalhos = {"X-CSRFToken": self.token} if com_token else {}

        r = self.c.open(url, method=metodo, json=json, headers=cabecalhos)

        corpo = r.get_json(silent=True)

        if isinstance(corpo, dict) and "csrf_token" in corpo:
            self.token = corpo["csrf_token"]

        return r

    def get(self, url):
        return self.c.get(url)

    def post(self, url, json=None, **kw):
        return self.pedir("POST", url, json, **kw)

    def put(self, url, json=None):
        return self.pedir("PUT", url, json)

    def delete(self, url):
        return self.pedir("DELETE", url)


def cadastrar(email="ana@exemplo.com", perfil="pessoal", nome="Ana Souza"):

    cli = Cliente()

    r = cli.post("/api/cadastro", {
        "nome": nome,
        "email": email,
        "senha": SENHA,
        "perfil": perfil
    })

    assert r.status_code == 201, r.get_json()

    return cli


def lancar(cli, descricao="Mercado", valor="10.50", tipo="despesa",
           categoria="Alimentação", data="2026-11-10",
           forma_pagamento="pix"):

    return cli.post("/api/movimentacoes", {
        "descricao": descricao,
        "valor": valor,
        "tipo": tipo,
        "categoria": categoria,
        "data": data,
        "forma_pagamento": forma_pagamento
    })


# ------------------------------------------------------------------
# Páginas e arquivos estáticos
# ------------------------------------------------------------------

def test_paginas_e_redirecionamentos():

    cli = Cliente()

    assert cli.get("/").status_code == 302
    assert cli.get("/login").status_code == 200
    assert cli.get("/cadastro").status_code == 200

    r = cli.get("/painel")
    assert r.status_code == 302 and "/login" in r.headers["Location"]

    logado = cadastrar()

    assert logado.get("/painel").status_code == 200

    r = logado.get("/login")
    assert r.status_code == 302 and "/painel" in r.headers["Location"]


def test_arquivos_estaticos_com_tipo_correto():

    cli = Cliente()

    js = cli.get("/static/js/api.js")
    assert js.status_code == 200
    assert "javascript" in js.content_type

    css = cli.get("/static/css/estilo.css")
    assert css.status_code == 200
    assert "text/css" in css.content_type


# ------------------------------------------------------------------
# Cadastro, login e logout
# ------------------------------------------------------------------

def test_cadastro_login_e_logout():

    cli = cadastrar()

    me = cli.get("/api/me").get_json()
    assert me["email"] == "ana@exemplo.com"
    assert me["perfil"] == "pessoal"
    assert "senha" not in me

    assert cli.post("/api/logout").status_code == 200
    assert cli.get("/api/me").status_code == 401

    # Como no navegador: a tela de login recarrega e pede um token novo
    cli.token = None

    r = cli.post("/api/login", {"email": "ANA@exemplo.com ", "senha": SENHA})
    assert r.status_code == 200
    assert cli.get("/api/me").status_code == 200


def test_senha_fica_guardada_como_hash():

    cadastrar()

    with app.app_context():
        usuario = Usuario.query.first()
        assert usuario.senha != SENHA
        assert usuario.senha.startswith("scrypt:")


@pytest.mark.parametrize("campo,valor", [
    ("senha", "curta"),
    ("senha", "x" * 129),
    ("email", "sem-arroba"),
    ("nome", "A"),
    ("perfil", "admin"),
])
def test_cadastro_rejeita_dados_invalidos(campo, valor):

    dados = {
        "nome": "Ana",
        "email": "ana@exemplo.com",
        "senha": SENHA,
        "perfil": "pessoal"
    }

    dados[campo] = valor

    r = Cliente().post("/api/cadastro", dados)

    assert r.status_code == 400


def test_cadastro_com_tipos_errados_nao_quebra():

    r = Cliente().post("/api/cadastro", {
        "nome": ["Ana"], "email": 1, "senha": None, "perfil": {}
    })

    assert r.status_code == 400


def test_email_duplicado():

    cadastrar()

    r = Cliente().post("/api/cadastro", {
        "nome": "Outra",
        "email": "ANA@exemplo.com",
        "senha": SENHA,
        "perfil": "pessoal"
    })

    assert r.status_code == 409


def test_login_nao_revela_se_o_email_existe():

    cadastrar()

    errado = Cliente().post(
        "/api/login", {"email": "ana@exemplo.com", "senha": "senha-errada-123"}
    )

    inexistente = Cliente().post(
        "/api/login", {"email": "ninguem@exemplo.com", "senha": SENHA}
    )

    assert errado.status_code == inexistente.status_code == 401
    assert errado.get_json() == inexistente.get_json()


def test_csrf_e_obrigatorio():

    cli = Cliente()

    r = cli.post("/api/cadastro", {
        "nome": "Ana", "email": "a@a.com", "senha": SENHA, "perfil": "pessoal"
    }, com_token=False)

    assert r.status_code == 400
    assert "CSRF" in r.get_json()["mensagem"]


def test_rotas_protegidas_exigem_login():

    cli = Cliente()

    for url in ("/api/me", "/api/movimentacoes", "/api/categorias",
                "/api/resumo", "/api/relatorios", "/api/movimentacoes/exportar",
                "/api/fundos"):
        assert cli.get(url).status_code == 401, url


def test_limite_de_tentativas_de_login():

    cadastrar()

    limiter.enabled = True
    limiter.reset()

    cli = Cliente()

    codigos = [
        cli.post("/api/login", {
            "email": "ana@exemplo.com", "senha": "senha-errada-123"
        }).status_code
        for _ in range(7)
    ]

    assert codigos[:5] == [401] * 5
    assert 429 in codigos[5:]


def test_corpo_muito_grande_e_recusado():

    r = Cliente().post("/api/cadastro", {"nome": "x" * 20000})

    assert r.status_code == 413


# ------------------------------------------------------------------
# Categorias
# ------------------------------------------------------------------

def test_categorias_padrao_por_perfil():

    pessoal = cadastrar(perfil="pessoal").get("/api/categorias").get_json()
    empresa = cadastrar("emp@exemplo.com", "empresarial").get("/api/categorias").get_json()

    nomes_pessoal = {c["nome"] for c in pessoal if c["tipo"] == "despesa"}
    nomes_empresa = {c["nome"] for c in empresa if c["tipo"] == "despesa"}

    assert "Alimentação" in nomes_pessoal
    assert "Fornecedores" in nomes_empresa
    assert "Fornecedores" not in nomes_pessoal


def test_categorias_criar_renomear_excluir():

    cli = cadastrar()

    r = cli.post("/api/categorias", {"nome": "  Pets  ", "tipo": "despesa"})
    assert r.status_code == 201
    id_pets = r.get_json()["id"]

    # Nome repetido (sem diferenciar maiúsculas) é recusado
    assert cli.post("/api/categorias", {"nome": "pets", "tipo": "despesa"}).status_code == 409

    # O mesmo nome em outro tipo é permitido
    assert cli.post("/api/categorias", {"nome": "Pets", "tipo": "receita"}).status_code == 201

    assert cli.post("/api/categorias", {"nome": "", "tipo": "despesa"}).status_code == 400
    assert cli.post("/api/categorias", {"nome": "X", "tipo": "outro"}).status_code == 400

    lancar(cli, categoria="Pets")

    # Em uso: não pode excluir
    assert cli.delete(f"/api/categorias/{id_pets}").status_code == 409

    # Renomear atualiza as movimentações antigas
    assert cli.put(f"/api/categorias/{id_pets}", {"nome": "Animais"}).status_code == 200

    itens = cli.get("/api/movimentacoes").get_json()["itens"]
    assert itens[0]["categoria"] == "Animais"

    # Apagando o lançamento, a categoria pode ser excluída
    cli.delete(f"/api/movimentacoes/{itens[0]['id']}")
    assert cli.delete(f"/api/categorias/{id_pets}").status_code == 200


def test_categoria_de_outro_usuario_e_invisivel():

    ana = cadastrar()
    bia = cadastrar("bia@exemplo.com", nome="Bia")

    id_ana = ana.post("/api/categorias", {"nome": "Segredo", "tipo": "despesa"}).get_json()["id"]

    assert bia.put(f"/api/categorias/{id_ana}", {"nome": "X"}).status_code == 404
    assert bia.delete(f"/api/categorias/{id_ana}").status_code == 404

    nomes = {c["nome"] for c in bia.get("/api/categorias").get_json()}
    assert "Segredo" not in nomes


# ------------------------------------------------------------------
# Movimentações
# ------------------------------------------------------------------

def test_movimentacao_criar_editar_excluir():

    cli = cadastrar()

    r = lancar(cli)
    assert r.status_code == 201
    mov_id = r.get_json()["id"]

    item = cli.get("/api/movimentacoes").get_json()["itens"][0]
    assert item["valor"] == 10.5
    assert item["data"] == "2026-11-10"

    r = cli.put(f"/api/movimentacoes/{mov_id}", {
        "descricao": "Feira", "valor": "20,00".replace(",", "."),
        "tipo": "despesa", "categoria": "transporte", "data": "2026-11-11",
        "forma_pagamento": "dinheiro"
    })
    assert r.status_code == 200

    item = cli.get("/api/movimentacoes").get_json()["itens"][0]
    assert item["descricao"] == "Feira"
    assert item["forma_pagamento"] == "dinheiro"
    assert item["categoria"] == "Transporte"  # grafia oficial da categoria

    assert cli.delete(f"/api/movimentacoes/{mov_id}").status_code == 200
    assert cli.delete(f"/api/movimentacoes/{mov_id}").status_code == 404


@pytest.mark.parametrize("valor", [
    "abc", "", "0", 0, -5, "-1", "NaN", "Infinity", True, False, None, [], {},
    "1e999999999", "9e999999999", "99999999999999", "1" * 30, "0.001",
])
def test_valores_invalidos_nunca_causam_erro_500(valor):

    cli = cadastrar()

    r = lancar(cli, valor=valor)

    assert r.status_code == 400, (valor, r.get_json())


@pytest.mark.parametrize("valor,esperado", [
    ("10", 10.0), (10.5, 10.5), ("0.01", 0.01), ("1234.56", 1234.56),
    ("2.005", 2.01), ("9999999999.99", 9999999999.99),
])
def test_valores_validos(valor, esperado):

    cli = cadastrar()

    assert lancar(cli, valor=valor).status_code == 201

    assert cli.get("/api/movimentacoes").get_json()["itens"][0]["valor"] == esperado


@pytest.mark.parametrize("campo,valor", [
    ("tipo", "transferencia"),
    ("categoria", "NaoExiste"),
    ("categoria", "Salário"),          # existe, mas é categoria de receita
    ("data", "31/12/2026"),
    ("data", "2026-13-45"),
    ("data", "1999-01-01"),
    ("data", 20261110),
    ("descricao", ""),
    ("descricao", "x" * 121),
    ("descricao", "tem\x00nulo"),
    ("forma_pagamento", "boleto"),
    ("forma_pagamento", "PIX"),
    ("forma_pagamento", ""),
    ("forma_pagamento", None),
    ("forma_pagamento", 1),
    ("forma_pagamento", True),
    ("forma_pagamento", ["pix"]),
    ("forma_pagamento", {"a": 1}),
])
def test_movimentacao_rejeita_dados_invalidos(campo, valor):

    cli = cadastrar()

    dados = {
        "descricao": "Teste", "valor": "5", "tipo": "despesa",
        "categoria": "Alimentação", "data": "2026-11-10",
        "forma_pagamento": "pix"
    }

    dados[campo] = valor

    assert cli.post("/api/movimentacoes", dados).status_code == 400


def test_data_padrao_e_hoje():

    from datetime import date

    cli = cadastrar()

    cli.post("/api/movimentacoes", {
        "descricao": "Sem data", "valor": "5", "tipo": "despesa",
        "categoria": "Alimentação", "forma_pagamento": "pix"
    })

    item = cli.get("/api/movimentacoes").get_json()["itens"][0]

    assert item["data"] == date.today().isoformat()


def test_usuarios_nao_enxergam_dados_um_do_outro():

    ana = cadastrar()
    bia = cadastrar("bia@exemplo.com", nome="Bia")

    mov_id = lancar(ana).get_json()["id"]

    assert bia.get("/api/movimentacoes").get_json()["itens"] == []
    assert bia.delete(f"/api/movimentacoes/{mov_id}").status_code == 404

    r = bia.put(f"/api/movimentacoes/{mov_id}", {
        "descricao": "Invadida", "valor": "1", "tipo": "despesa",
        "categoria": "Alimentação"
    })
    assert r.status_code == 404

    assert len(ana.get("/api/movimentacoes").get_json()["itens"]) == 1


def test_texto_malicioso_e_guardado_como_texto():

    cli = cadastrar()

    texto = "<img src=x onerror=alert(1)>"

    lancar(cli, descricao=texto)

    r = cli.get("/api/movimentacoes")

    assert r.get_json()["itens"][0]["descricao"] == texto
    assert r.content_type.startswith("application/json")


def test_filtros_busca_e_totais():

    cli = cadastrar()

    lancar(cli, "Mercado do bairro", "100", "despesa", "Alimentação", "2026-11-05")
    lancar(cli, "Uber", "30", "despesa", "Transporte", "2026-11-20")
    lancar(cli, "Salário", "3000", "receita", "Salário", "2026-11-01")
    lancar(cli, "Mercado", "50", "despesa", "Alimentação", "2026-10-15")

    def buscar(qs=""):
        return cli.get("/api/movimentacoes" + qs).get_json()

    assert buscar()["quantidade"] == 4
    assert buscar("?ano=2026&mes=11")["quantidade"] == 3
    assert buscar("?ano=2026&mes=11")["total_despesas"] == 130
    assert buscar("?ano=2026&mes=11")["total_receitas"] == 3000
    assert buscar("?tipo=receita")["quantidade"] == 1
    assert buscar("?categoria=Transporte")["quantidade"] == 1
    assert buscar("?busca=MERCADO")["quantidade"] == 2
    assert buscar("?busca=%25")["quantidade"] == 0   # % não vira curinga
    assert buscar("?limite=2")["limitado"] is True
    assert len(buscar("?limite=2")["itens"]) == 2

    for erro in ("?mes=13&ano=2026", "?mes=5", "?ano=abc", "?tipo=x", "?limite=0"):
        assert cli.get("/api/movimentacoes" + erro).status_code == 400, erro


def test_perfis_tem_caixas_separados():

    cli = cadastrar(perfil="pessoal")

    lancar(cli, "Almoço", "25", "despesa", "Alimentação")

    assert cli.put("/api/perfil", {"perfil": "empresarial"}).status_code == 200
    assert cli.get("/api/me").get_json()["perfil"] == "empresarial"

    assert cli.get("/api/movimentacoes").get_json()["itens"] == []

    nomes = {c["nome"] for c in cli.get("/api/categorias").get_json()}
    assert "Fornecedores" in nomes

    # Categoria do perfil pessoal não vale no empresarial
    assert lancar(cli, categoria="Alimentação").status_code == 400

    assert lancar(cli, "Compra de material", "400", "despesa", "Materiais").status_code == 201

    cli.put("/api/perfil", {"perfil": "pessoal"})
    itens = cli.get("/api/movimentacoes").get_json()["itens"]
    assert [i["descricao"] for i in itens] == ["Almoço"]

    assert cli.put("/api/perfil", {"perfil": "hacker"}).status_code == 400


# ------------------------------------------------------------------
# Resumo, relatórios e exportação
# ------------------------------------------------------------------

def preparar_dados():

    cli = cadastrar()

    lancar(cli, "Salário", "3000", "receita", "Salário", "2026-11-01")
    lancar(cli, "Freela", "500", "receita", "Renda extra", "2026-11-12")
    lancar(cli, "Mercado", "800", "despesa", "Alimentação", "2026-11-05")
    lancar(cli, "Ônibus", "200", "despesa", "Transporte", "2026-11-06")
    lancar(cli, "Aluguel", "1000", "despesa", "Moradia", "2026-10-05")
    lancar(cli, "Salário", "2000", "receita", "Salário", "2026-10-01")

    return cli


def test_resumo_do_painel():

    r = preparar_dados().get("/api/resumo?ano=2026&mes=11").get_json()

    assert r["mes"]["receitas"] == 3500
    assert r["mes"]["despesas"] == 1000
    assert r["mes"]["resultado"] == 2500
    assert r["mes"]["percentual"] == 71.4
    assert r["saldo_total"] == 5500 - 2000

    categorias = {c["categoria"]: c for c in r["despesas_por_categoria"]}
    assert categorias["Alimentação"]["total"] == 800
    assert categorias["Alimentação"]["percentual"] == 80.0
    assert r["despesas_por_categoria"][0]["categoria"] == "Alimentação"

    assert len(r["ultimas"]) == 6


def test_resumo_sem_receitas_nao_divide_por_zero():

    r = cadastrar().get("/api/resumo?ano=2026&mes=1").get_json()

    assert r["mes"]["percentual"] is None
    assert r["saldo_total"] == 0


def test_relatorio_anual_e_mensal():

    cli = preparar_dados()

    ano = cli.get("/api/relatorios?ano=2026").get_json()

    assert len(ano["mensal"]) == 12
    assert ano["mensal"][9] == {"mes": 10, "receitas": 2000, "despesas": 1000, "resultado": 1000}
    assert ano["mensal"][10] == {"mes": 11, "receitas": 3500, "despesas": 1000, "resultado": 2500}
    assert ano["mensal"][0]["receitas"] == 0
    assert ano["periodo"]["receitas"] == 5500
    assert ano["periodo"]["despesas"] == 2000
    assert 2026 in ano["anos_disponiveis"]

    mes = cli.get("/api/relatorios?ano=2026&mes=10").get_json()

    assert mes["periodo"]["despesas"] == 1000
    assert [c["categoria"] for c in mes["despesas_por_categoria"]] == ["Moradia"]
    assert [c["categoria"] for c in mes["receitas_por_categoria"]] == ["Salário"]

    assert cli.get("/api/relatorios?ano=1800").status_code == 400


def test_exportar_csv_e_protecao_contra_formulas():

    cli = cadastrar()

    cli.post("/api/categorias", {"nome": "=SOMA(A1)", "tipo": "despesa"})

    lancar(cli, "=HYPERLINK(\"http://x\")", "12.5", "despesa", "=SOMA(A1)")

    r = cli.get("/api/movimentacoes/exportar")

    assert r.status_code == 200
    assert "text/csv" in r.content_type
    assert "attachment" in r.headers["Content-Disposition"]

    texto = r.data.decode("utf-8-sig")

    assert texto.splitlines()[0] == "Data;Tipo;Descrição;Categoria;Forma de pagamento;Valor"
    assert "'=HYPERLINK" in texto
    assert "'=SOMA" in texto
    assert ";12,50" in texto


# ------------------------------------------------------------------
# Segurança geral
# ------------------------------------------------------------------

def test_cabecalhos_de_seguranca():

    r = Cliente().get("/login")

    csp = r.headers["Content-Security-Policy"]

    assert "script-src 'self'" in csp
    assert "unsafe-inline" not in csp
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cache-Control"] == "no-store"


def test_cookie_de_sessao_e_protegido():

    cli = Cliente()

    r = cli.post("/api/cadastro", {
        "nome": "Ana", "email": "a@a.com", "senha": SENHA, "perfil": "pessoal"
    })

    cookie = r.headers.get("Set-Cookie", "")

    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


def test_html_nao_tem_script_nem_estilo_inline():

    """A CSP bloqueia código inline: as páginas não podem depender dele."""

    import re

    cli = cadastrar()

    for url in ("/login", "/cadastro", "/painel", "/esqueci-senha",
                "/redefinir-senha/link-invalido"):

        html = cli.get(url).get_data(as_text=True) if url == "/painel" \
            else Cliente().get(url).get_data(as_text=True)

        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), url
        assert "<style" not in html, url
        assert " style=" not in html, url
        assert not re.search(r"\son[a-z]+=", html), url

# ------------------------------------------------------------------
# Fundos (dinheiro guardado)
# ------------------------------------------------------------------

def criar_fundo(cli, nome="Reserva de emergência"):

    r = cli.post("/api/fundos", {"nome": nome})

    assert r.status_code == 201, r.get_json()

    return r.get_json()["id"]


def guardar(cli, fundo_id, valor="100.00", **extra):

    return cli.post(f"/api/fundos/{fundo_id}/depositos", {"valor": valor, **extra})


def test_fundos_comecam_vazios():

    cli = cadastrar()

    assert cli.get("/api/fundos").get_json() == {"total_guardado": 0.0, "itens": []}


def test_criar_fundo_guardar_valores_e_somar():

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    assert guardar(cli, fundo_id, "150.50").status_code == 201

    r = guardar(cli, fundo_id, "49.50")

    assert r.status_code == 201
    assert r.get_json()["total"] == 200.0

    dados = cli.get("/api/fundos").get_json()

    assert dados["total_guardado"] == 200.0

    (fundo,) = dados["itens"]

    assert fundo["nome"] == "Reserva de emergência"
    assert fundo["total"] == 200.0
    assert fundo["quantidade"] == 2
    assert fundo["limitado"] is False
    assert sorted(d["valor"] for d in fundo["depositos"]) == [49.5, 150.5]


def test_total_guardado_soma_todos_os_fundos():

    cli = cadastrar()

    reserva = criar_fundo(cli, "Reserva")
    viagem = criar_fundo(cli, "Viagem")

    guardar(cli, reserva, "300")
    guardar(cli, viagem, "1234.56")

    assert cli.get("/api/fundos").get_json()["total_guardado"] == 1534.56


@pytest.mark.parametrize("valor", [
    "abc", "", "0", 0, -5, "-1", "NaN", "Infinity", True, False, None, [], {},
    "1e999999999", "9e999999999", "99999999999999", "1" * 30, "0.001",
])
def test_valor_invalido_no_fundo_nunca_causa_erro_500(valor):

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    r = guardar(cli, fundo_id, valor)

    assert r.status_code == 400, (valor, r.get_json())

    assert cli.get("/api/fundos").get_json()["total_guardado"] == 0.0


def test_data_do_deposito():

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    assert guardar(cli, fundo_id, "10", data="2026-10-05").status_code == 201
    assert guardar(cli, fundo_id, "20", data="2026-11-03").status_code == 201

    depositos = cli.get("/api/fundos").get_json()["itens"][0]["depositos"]

    # O mais recente aparece primeiro
    assert [d["data"] for d in depositos] == ["2026-11-03", "2026-10-05"]

    for data in ("31/12/2026", "2026-13-45", "1999-01-01", 20261110, "2101-01-01"):

        r = guardar(cli, fundo_id, "5", data=data)

        assert r.status_code == 400, (data, r.get_json())

    # Sem data, vale hoje
    assert guardar(cli, fundo_id, "5").status_code == 201


@pytest.mark.parametrize("nome", ["", "   ", "x" * 61, None, 123, ["a"], "tem\x00nulo"])
def test_nome_de_fundo_invalido(nome):

    cli = cadastrar()

    assert cli.post("/api/fundos", {"nome": nome}).status_code == 400


def test_nome_de_fundo_repetido_ignora_maiusculas():

    cli = cadastrar()

    criar_fundo(cli, "Reserva de emergência")

    for nome in ("Reserva de emergência", "RESERVA DE EMERGÊNCIA", "  reserva de emergência  "):

        assert cli.post("/api/fundos", {"nome": nome}).status_code == 409, nome

    assert len(cli.get("/api/fundos").get_json()["itens"]) == 1


def test_fundos_de_cada_perfil_sao_separados():

    cli = cadastrar()

    criar_fundo(cli, "Reserva")

    assert cli.put("/api/perfil", {"perfil": "empresarial"}).status_code == 200

    assert cli.get("/api/fundos").get_json()["itens"] == []

    # O mesmo nome pode existir no outro perfil
    criar_fundo(cli, "Reserva")

    assert cli.put("/api/perfil", {"perfil": "pessoal"}).status_code == 200

    assert len(cli.get("/api/fundos").get_json()["itens"]) == 1


def test_apagar_deposito_atualiza_o_total():

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    guardar(cli, fundo_id, "100")
    guardar(cli, fundo_id, "50")

    fundo = cli.get("/api/fundos").get_json()["itens"][0]

    maior = max(fundo["depositos"], key=lambda d: d["valor"])

    r = cli.delete(f"/api/fundos/{fundo_id}/depositos/{maior['id']}")

    assert r.status_code == 200

    fundo = cli.get("/api/fundos").get_json()["itens"][0]

    assert fundo["total"] == 50.0
    assert fundo["quantidade"] == 1

    # Apagar duas vezes: já não existe
    assert cli.delete(f"/api/fundos/{fundo_id}/depositos/{maior['id']}").status_code == 404


def test_apagar_fundo_apaga_tambem_os_depositos():

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    guardar(cli, fundo_id, "100")
    guardar(cli, fundo_id, "50")

    assert cli.delete(f"/api/fundos/{fundo_id}").status_code == 200

    assert cli.get("/api/fundos").get_json() == {"total_guardado": 0.0, "itens": []}

    with app.app_context():

        assert Fundo.query.count() == 0
        assert DepositoFundo.query.count() == 0

    assert cli.delete(f"/api/fundos/{fundo_id}").status_code == 404


def test_fundo_de_outra_pessoa_nao_pode_ser_mexido():

    ana = cadastrar("ana@exemplo.com")
    bia = cadastrar("bia@exemplo.com", nome="Bia Lima")

    fundo_id = criar_fundo(ana)

    guardar(ana, fundo_id, "100")

    deposito_id = ana.get("/api/fundos").get_json()["itens"][0]["depositos"][0]["id"]

    assert bia.get("/api/fundos").get_json()["itens"] == []

    assert guardar(bia, fundo_id, "999").status_code == 404
    assert bia.delete(f"/api/fundos/{fundo_id}/depositos/{deposito_id}").status_code == 404
    assert bia.delete(f"/api/fundos/{fundo_id}").status_code == 404

    # Nada mudou para a Ana
    fundo = ana.get("/api/fundos").get_json()["itens"][0]

    assert fundo["total"] == 100.0
    assert fundo["quantidade"] == 1


def test_deposito_so_vale_dentro_do_proprio_fundo():

    cli = cadastrar()

    a = criar_fundo(cli, "A")
    b = criar_fundo(cli, "B")

    guardar(cli, a, "100")

    deposito_id = cli.get("/api/fundos").get_json()["itens"][0]["depositos"][0]["id"]

    # O depósito é do fundo A: pelo caminho do fundo B não pode ser apagado
    assert cli.delete(f"/api/fundos/{b}/depositos/{deposito_id}").status_code == 404

    assert cli.get("/api/fundos").get_json()["total_guardado"] == 100.0


def test_fundos_exigem_login_e_csrf():

    anonimo = Cliente()

    assert anonimo.post("/api/fundos", {"nome": "X"}).status_code == 401
    assert anonimo.post("/api/fundos/1/depositos", {"valor": "1"}).status_code == 401
    assert anonimo.delete("/api/fundos/1").status_code == 401
    assert anonimo.delete("/api/fundos/1/depositos/1").status_code == 401

    cli = cadastrar()

    assert cli.post("/api/fundos", {"nome": "Sem token"}, com_token=False).status_code == 400

    fundo_id = criar_fundo(cli)

    assert cli.post(
        f"/api/fundos/{fundo_id}/depositos", {"valor": "1"}, com_token=False
    ).status_code == 400


def test_limite_de_fundos_por_perfil(monkeypatch):

    monkeypatch.setitem(app.config, "MAX_FUNDOS_POR_PERFIL", 2)

    cli = cadastrar()

    criar_fundo(cli, "A")
    criar_fundo(cli, "B")

    r = cli.post("/api/fundos", {"nome": "C"})

    assert r.status_code == 400
    assert "Limite" in r.get_json()["mensagem"]


def test_total_do_fundo_nao_passa_do_limite():

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    assert guardar(cli, fundo_id, "9999999999.99").status_code == 201

    r = guardar(cli, fundo_id, "0.01")

    assert r.status_code == 400
    assert "limite" in r.get_json()["mensagem"]

    assert cli.get("/api/fundos").get_json()["itens"][0]["total"] == 9999999999.99


def test_lista_de_depositos_mostra_so_os_mais_recentes(monkeypatch):

    monkeypatch.setitem(app.config, "DEPOSITOS_POR_FUNDO_NA_LISTA", 2)

    cli = cadastrar()

    fundo_id = criar_fundo(cli)

    for dia, valor in (("2026-11-01", "10"), ("2026-11-02", "20"), ("2026-11-03", "30")):
        guardar(cli, fundo_id, valor, data=dia)

    fundo = cli.get("/api/fundos").get_json()["itens"][0]

    # O total e a quantidade contam TODOS os depósitos
    assert fundo["total"] == 60.0
    assert fundo["quantidade"] == 3
    assert fundo["limitado"] is True
    assert [d["valor"] for d in fundo["depositos"]] == [30.0, 20.0]


def test_painel_tem_fundos_saudacao_e_cores():

    cli = cadastrar()

    html = cli.get("/painel").get_data(as_text=True)

    for trecho in ('id="usuario-saudacao"', 'id="topo-saudacao"', 'id="view-fundos"',
                   'data-view="fundos"', "js/fundos.js"):
        assert trecho in html, trecho

    # painel.js precisa ser o último script
    assert html.index("js/fundos.js") < html.index("js/painel.js")

    assert cli.get("/static/js/fundos.js").status_code == 200


def test_paleta_de_cores_tem_cores_diferentes():

    from pathlib import Path

    js = (Path(__file__).parent / "static" / "js" / "api.js").read_text(encoding="utf-8")

    bloco = re.search(r"FC\.PALETA = \[(.*?)\];", js, re.S).group(1)

    cores = re.findall(r"#[0-9a-fA-F]{6}", bloco)

    assert len(cores) >= 10
    assert len(cores) == len(set(c.lower() for c in cores))


# ------------------------------------------------------------------
# Esqueci minha senha (link assinado enviado por e-mail)
# ------------------------------------------------------------------

@pytest.fixture
def emails(monkeypatch):

    """Troca o envio de e-mail por uma lista: cada item é (destino, assunto, texto)."""

    enviados = []

    monkeypatch.setattr(
        "app.routes.autenticacao.disparar_email",
        lambda destino, assunto, texto: enviados.append((destino, assunto, texto))
    )

    return enviados


def caminho_do_link(emails):

    return re.search(r"https?://[^/\s]+(/redefinir-senha/\S+)", emails[-1][2]).group(1)


def pedir_link(email="ana@exemplo.com"):

    """Cria a conta, pede o link e devolve (caminho, token)."""

    cadastrar(email)

    cli = Cliente()

    assert cli.post("/api/esqueci-senha", {"email": email}).status_code == 200

    return cli


def test_esqueci_senha_responde_igual_exista_a_conta_ou_nao(emails):

    cadastrar("ana@exemplo.com")

    cli = Cliente()

    existe = cli.post("/api/esqueci-senha", {"email": "ana@exemplo.com"})
    nao_existe = cli.post("/api/esqueci-senha", {"email": "ninguem@exemplo.com"})

    assert existe.status_code == nao_existe.status_code == 200
    assert existe.get_json() == nao_existe.get_json()
    assert "30 minutos" in existe.get_json()["mensagem"]

    # Só a conta que existe recebe o e-mail
    assert [e[0] for e in emails] == ["ana@exemplo.com"]
    assert emails[0][1] == "FinControl: redefinir sua senha"


def test_esqueci_senha_ignora_maiusculas_e_espacos_no_email(emails):

    cadastrar("ana@exemplo.com")

    assert Cliente().post("/api/esqueci-senha", {"email": "  ANA@Exemplo.com "}).status_code == 200

    assert [e[0] for e in emails] == ["ana@exemplo.com"]


@pytest.mark.parametrize("email", ["", "abc", "a b@c.com", None, 123, ["a@b.com"], {}])
def test_esqueci_senha_valida_o_email(email, emails):

    r = Cliente().post("/api/esqueci-senha", {"email": email})

    assert r.status_code == 400
    assert emails == []


def test_esqueci_senha_exige_csrf(emails):

    cadastrar("ana@exemplo.com")

    r = Cliente().post("/api/esqueci-senha", {"email": "ana@exemplo.com"}, com_token=False)

    assert r.status_code == 400
    assert emails == []


def test_texto_do_email_tem_link_e_nome(emails):

    pedir_link()

    destino, assunto, texto = emails[0]

    assert texto.startswith("Olá, Ana!")
    assert "30 minutos" in texto
    assert re.search(r"/redefinir-senha/[\w\-\.]+", texto)


def test_redefinir_senha_fluxo_completo(emails):

    cli = pedir_link()

    caminho = caminho_do_link(emails)
    token = caminho.rsplit("/", 1)[1]

    pagina = cli.get(caminho)

    assert pagina.status_code == 200

    html = pagina.get_data(as_text=True)

    assert 'id="form-redefinir"' in html
    assert f'data-token="{token}"' in html

    nova = "uma-senha-nova-bem-longa"

    r = cli.post("/api/redefinir-senha", {"token": token, "senha": nova})

    assert r.status_code == 200

    # A senha antiga deixa de valer; a nova entra
    assert Cliente().post("/api/login", {"email": "ana@exemplo.com", "senha": SENHA}).status_code == 401
    assert Cliente().post("/api/login", {"email": "ana@exemplo.com", "senha": nova}).status_code == 200


def test_link_de_senha_so_funciona_uma_vez(emails):

    cli = pedir_link()

    caminho = caminho_do_link(emails)
    token = caminho.rsplit("/", 1)[1]

    assert cli.post("/api/redefinir-senha", {"token": token, "senha": "primeira-senha-nova-123"}).status_code == 200

    # Segundo uso do mesmo link: recusado (API e página)
    r = cli.post("/api/redefinir-senha", {"token": token, "senha": "segunda-senha-nova-456"})

    assert r.status_code == 400
    assert "expirou" in r.get_json()["mensagem"]

    html = cli.get(caminho).get_data(as_text=True)

    assert "Link inválido" in html
    assert 'id="form-redefinir"' not in html

    # E a senha continua sendo a primeira
    assert Cliente().post("/api/login", {"email": "ana@exemplo.com", "senha": "primeira-senha-nova-123"}).status_code == 200


def test_pedir_outro_link_nao_invalida_o_anterior_mas_trocar_a_senha_invalida_todos(emails):

    cli = pedir_link()

    assert cli.post("/api/esqueci-senha", {"email": "ana@exemplo.com"}).status_code == 200

    (_, _, primeiro), (_, _, segundo) = emails

    token1 = re.search(r"/redefinir-senha/([\w\-\.]+)", primeiro).group(1)
    token2 = re.search(r"/redefinir-senha/([\w\-\.]+)", segundo).group(1)

    # Usa o segundo: o primeiro também deixa de valer (a senha mudou)
    assert cli.post("/api/redefinir-senha", {"token": token2, "senha": "senha-trocada-pelo-2-ok"}).status_code == 200
    assert cli.post("/api/redefinir-senha", {"token": token1, "senha": "senha-trocada-pelo-1-ok"}).status_code == 400


def test_link_de_senha_vencido(emails, monkeypatch):

    cli = pedir_link()

    caminho = caminho_do_link(emails)
    token = caminho.rsplit("/", 1)[1]

    monkeypatch.setitem(app.config, "VALIDADE_LINK_SENHA", -1)

    assert cli.post("/api/redefinir-senha", {"token": token, "senha": "senha-nova-bem-longa-1"}).status_code == 400
    assert "Link inválido" in cli.get(caminho).get_data(as_text=True)


def test_link_de_senha_falsificado_e_recusado(emails):

    cli = pedir_link()

    token = caminho_do_link(emails).rsplit("/", 1)[1]

    from itsdangerous import URLSafeTimedSerializer

    chave = app.config["SECRET_KEY"]

    with app.app_context():
        usuario_id = Usuario.query.filter_by(email="ana@exemplo.com").one().id
        assinador = servico_senha.serializador_de_senha()

    falsos = [
        "",
        "abc",
        "x" * 300,
        token[:-3] + "abc",                                        # adulterado
        token.split(".")[0],                                       # sem assinatura
        URLSafeTimedSerializer(chave, salt="outro-assunto").dumps(  # outra "finalidade"
            {"id": usuario_id, "marca": "qualquer"}),
        URLSafeTimedSerializer("outra-chave", salt="fincontrol-redefinir-senha").dumps(
            {"id": usuario_id, "marca": "qualquer"}),             # outra chave secreta
        assinador.dumps(                  # assinatura certa, mas marca errada
            {"id": usuario_id, "marca": "errada"}),
        assinador.dumps(                  # conta que não existe
            {"id": 99999, "marca": "x"}),
        assinador.dumps("texto"),         # conteúdo que não é um dicionário
        assinador.dumps(
            {"id": "1", "marca": "x"}),                             # id que não é número
    ]

    for falso in falsos:

        r = cli.post("/api/redefinir-senha", {"token": falso, "senha": "senha-nova-bem-longa-1"})

        assert r.status_code == 400, falso[:40]

    assert Cliente().post("/api/login", {"email": "ana@exemplo.com", "senha": SENHA}).status_code == 200


def test_redefinir_senha_valida_a_senha_nova_sem_gastar_o_link(emails):

    cli = pedir_link()

    token = caminho_do_link(emails).rsplit("/", 1)[1]

    for senha in ("curta", "a" * 11, "a" * 129, None, 123, ["x"]):

        assert cli.post("/api/redefinir-senha", {"token": token, "senha": senha}).status_code == 400, senha

    assert cli.post("/api/redefinir-senha", {"token": 123, "senha": "senha-nova-bem-longa-1"}).status_code == 400

    # O link não foi gasto pelas tentativas inválidas
    assert cli.post("/api/redefinir-senha", {"token": token, "senha": "senha-nova-bem-longa-1"}).status_code == 200


def test_redefinir_senha_exige_csrf(emails):

    cli = pedir_link()

    token = caminho_do_link(emails).rsplit("/", 1)[1]

    r = cli.post("/api/redefinir-senha", {"token": token, "senha": "senha-nova-bem-longa-1"}, com_token=False)

    assert r.status_code == 400


def test_redefinir_senha_encerra_a_sessao_de_quem_estava_logado(emails):

    cli = cadastrar("ana@exemplo.com")

    assert cli.get("/api/me").status_code == 200

    cli.post("/api/esqueci-senha", {"email": "ana@exemplo.com"})

    token = caminho_do_link(emails).rsplit("/", 1)[1]

    assert cli.post("/api/redefinir-senha", {"token": token, "senha": "senha-nova-bem-longa-1"}).status_code == 200

    assert cli.get("/api/me").status_code == 401


def test_paginas_de_recuperar_senha():

    anonimo = Cliente()

    assert anonimo.get("/esqueci-senha").status_code == 200

    # Link inválido: a página abre, mas só oferece pedir um novo
    html = anonimo.get("/redefinir-senha/qualquer-coisa").get_data(as_text=True)

    assert "Link inválido" in html
    assert 'id="form-redefinir"' not in html

    # Quem já está logado vai direto para o painel
    logado = cadastrar()

    r = logado.get("/esqueci-senha")

    assert r.status_code == 302 and "/painel" in r.headers["Location"]


def test_login_tem_o_link_esqueci_senha_escondido_ate_errar():

    html = Cliente().get("/login").get_data(as_text=True)

    assert re.search(r'<p class="auth-esqueci" id="esqueci-senha" hidden>', html)
    assert 'href="/esqueci-senha"' in html


def test_esqueci_senha_tem_limite_de_pedidos(emails):

    cadastrar("ana@exemplo.com")

    limiter.enabled = True
    limiter.reset()

    cli = Cliente()

    codigos = [
        cli.post("/api/esqueci-senha", {"email": "ana@exemplo.com"}).status_code
        for _ in range(5)
    ]

    # 3 pedidos por hora para o mesmo e-mail
    assert codigos[:3] == [200] * 3
    assert codigos[3:] == [429] * 2
    assert len(emails) == 3


def test_link_usa_o_endereco_configurado_e_nao_o_do_navegador(emails, monkeypatch):

    monkeypatch.setitem(app.config, "BASE_URL", "https://financeiro.exemplo.com.br")

    cadastrar("ana@exemplo.com")

    cli = Cliente()

    token = cli.c.get("/api/csrf-token").get_json()["csrf_token"]

    # O navegador de mentira só envia o cookie de sessão ao endereço original;
    # copiamos o cookie para o endereço falso para o pedido passar pelo CSRF.
    cookie = cli.c.get_cookie("session")

    cli.c.set_cookie("session", cookie.value, domain="site-do-atacante.com")

    # Mesmo que alguém envie um endereço (Host) falso, o link usa o BASE_URL
    r = cli.c.post(
        "/api/esqueci-senha",
        json={"email": "ana@exemplo.com"},
        headers={"X-CSRFToken": token, "Host": "site-do-atacante.com"}
    )

    assert r.status_code == 200, r.get_json()
    assert emails[0][2].count("https://financeiro.exemplo.com.br/redefinir-senha/") == 1
    assert "atacante" not in emails[0][2]


# ------------------------------------------------------------------
# Envio de e-mail (modo de teste e SMTP)
# ------------------------------------------------------------------

@pytest.fixture
def contexto_do_app():

    """Mantém um contexto do app aberto (o envio de e-mail lê a configuração)."""

    with app.app_context():
        yield


def test_email_no_modo_de_teste_aparece_no_terminal(monkeypatch, capsys, contexto_do_app):

    monkeypatch.delenv("MAIL_SERVER", raising=False)

    assert servico_emails.enviar_email("ana@exemplo.com", "Assunto de teste", "Corpo do e-mail\n") is True

    saida = capsys.readouterr().out

    assert "modo de teste" in saida
    assert "ana@exemplo.com" in saida
    assert "Assunto de teste" in saida
    assert "Corpo do e-mail" in saida

    assert servico_emails.email_em_modo_teste() is True


def test_em_producao_sem_servidor_de_email_nada_e_impresso(monkeypatch, capsys, contexto_do_app):

    monkeypatch.delenv("MAIL_SERVER", raising=False)
    monkeypatch.setitem(app.config, "ENVIRONMENT", "production")

    assert servico_emails.enviar_email("ana@exemplo.com", "Assunto", "https://segredo/link") is False

    saida = capsys.readouterr().out

    # O link de redefinição jamais vai para o terminal/log em produção
    assert "segredo" not in saida
    assert servico_emails.email_em_modo_teste() is False


class SMTPDeMentira:

    """Finge ser o servidor de e-mail e anota o que o app fez."""

    chamadas = []
    falhar_no_envio = False

    def __init__(self, servidor, porta, timeout=None, context=None):
        SMTPDeMentira.chamadas = [("conectar", servidor, porta, type(self).__name__)]

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        SMTPDeMentira.chamadas.append(("sair",))

    def starttls(self, context=None):
        SMTPDeMentira.chamadas.append(("starttls", context is not None))

    def login(self, usuario, senha):
        SMTPDeMentira.chamadas.append(("login", usuario, senha))

    def send_message(self, mensagem):

        if SMTPDeMentira.falhar_no_envio:
            raise OSError("servidor fora do ar")

        SMTPDeMentira.chamadas.append(("enviar", mensagem))


class SSLDeMentira(SMTPDeMentira):

    pass


@pytest.fixture
def smtp(monkeypatch, contexto_do_app):

    SMTPDeMentira.chamadas = []
    SMTPDeMentira.falhar_no_envio = False

    monkeypatch.setattr(servico_emails.smtplib, "SMTP", SMTPDeMentira)
    monkeypatch.setattr(servico_emails.smtplib, "SMTP_SSL", SSLDeMentira)

    monkeypatch.setenv("MAIL_SERVER", "smtp.exemplo.com")
    monkeypatch.setenv("MAIL_PORT", "587")
    monkeypatch.setenv("MAIL_USERNAME", "usuario@exemplo.com")
    monkeypatch.setenv("MAIL_PASSWORD", "senha-do-smtp")
    monkeypatch.setenv("MAIL_FROM", "FinControl <nao-responda@exemplo.com>")
    monkeypatch.delenv("MAIL_USE_SSL", raising=False)
    monkeypatch.delenv("MAIL_USE_TLS", raising=False)

    return SMTPDeMentira


def test_email_pelo_smtp_com_starttls(smtp):

    assert servico_emails.enviar_email("ana@exemplo.com", "Assunto", "Olá, Ana!\n") is True

    nomes = [c[0] for c in smtp.chamadas]

    assert nomes == ["conectar", "starttls", "login", "enviar", "sair"]
    assert smtp.chamadas[0] == ("conectar", "smtp.exemplo.com", 587, "SMTPDeMentira")
    assert smtp.chamadas[1] == ("starttls", True)
    assert smtp.chamadas[2] == ("login", "usuario@exemplo.com", "senha-do-smtp")

    mensagem = smtp.chamadas[3][1]

    assert mensagem["To"] == "ana@exemplo.com"
    assert mensagem["From"] == "FinControl <nao-responda@exemplo.com>"
    assert mensagem["Subject"] == "Assunto"
    assert "Olá, Ana!" in mensagem.get_content()


def test_email_pelo_smtp_com_ssl(smtp, monkeypatch):

    monkeypatch.setenv("MAIL_USE_SSL", "1")
    monkeypatch.setenv("MAIL_PORT", "465")

    assert servico_emails.enviar_email("ana@exemplo.com", "Assunto", "Corpo\n") is True

    assert smtp.chamadas[0] == ("conectar", "smtp.exemplo.com", 465, "SSLDeMentira")

    # Na conexão SSL não se usa starttls
    assert "starttls" not in [c[0] for c in smtp.chamadas]


def test_email_sem_tls_para_servidor_de_testes_local(smtp, monkeypatch):

    monkeypatch.setenv("MAIL_USE_TLS", "0")
    monkeypatch.delenv("MAIL_USERNAME")
    monkeypatch.delenv("MAIL_PASSWORD")

    assert servico_emails.enviar_email("ana@exemplo.com", "Assunto", "Corpo\n") is True

    assert [c[0] for c in smtp.chamadas] == ["conectar", "enviar", "sair"]


def test_falha_no_smtp_e_registrada_sem_levantar_erro(smtp):

    smtp.falhar_no_envio = True

    assert servico_emails.enviar_email("ana@exemplo.com", "Assunto", "Corpo\n") is False


def test_com_smtp_o_envio_acontece_em_segundo_plano(smtp, monkeypatch):

    feito = threading.Event()
    threads = []

    def falso_enviar(destino, assunto, texto):

        threads.append(threading.current_thread())

        feito.set()

    monkeypatch.setattr(servico_emails, "enviar_email", falso_enviar)

    servico_emails.disparar_email("ana@exemplo.com", "Assunto", "Corpo\n")

    assert feito.wait(timeout=5)
    assert threads[0] is not threading.main_thread()


# ------------------------------------------------------------------
# Forma de pagamento (pix, cartão ou dinheiro)
# ------------------------------------------------------------------

def formas_da_lista(cli, consulta=""):

    itens = cli.get("/api/movimentacoes" + consulta).get_json()["itens"]

    return {i["descricao"]: i["forma_pagamento"] for i in itens}


def zerar_forma_de_pagamento():

    """Deixa todas as movimentações como as de antes do campo existir."""

    with app.app_context():

        Movimentacao.query.update({"forma_pagamento": None})

        db.session.commit()


def corpo_de_movimentacao(**mudancas):

    dados = {
        "descricao": "Teste", "valor": "5", "tipo": "despesa",
        "categoria": "Alimentação", "data": "2026-11-10",
        "forma_pagamento": "pix"
    }

    dados.update(mudancas)

    return dados


def test_forma_de_pagamento_vale_para_receita_e_despesa():

    cli = cadastrar()

    assert lancar(cli, "Almoço", "30", "despesa", "Alimentação", forma_pagamento="cartao").status_code == 201
    assert lancar(cli, "Venda", "100", "receita", "Salário", forma_pagamento="dinheiro").status_code == 201
    assert lancar(cli, "Fornecedor", "50", "despesa", "Moradia", forma_pagamento="pix").status_code == 201
    assert lancar(cli, "Cliente", "80", "receita", "Salário", forma_pagamento="pix").status_code == 201

    assert formas_da_lista(cli) == {
        "Almoço": "cartao", "Venda": "dinheiro",
        "Fornecedor": "pix", "Cliente": "pix"
    }


def test_forma_de_pagamento_e_obrigatoria_ao_criar_e_ao_editar():

    cli = cadastrar()

    sem_forma = corpo_de_movimentacao()

    del sem_forma["forma_pagamento"]

    r = cli.post("/api/movimentacoes", sem_forma)

    assert r.status_code == 400
    assert "forma de pagamento" in r.get_json()["mensagem"].lower()

    mov_id = lancar(cli).get_json()["id"]

    assert cli.put(f"/api/movimentacoes/{mov_id}", sem_forma).status_code == 400

    # Nada foi alterado pela tentativa
    assert formas_da_lista(cli) == {"Mercado": "pix"}


def test_editar_troca_a_forma_de_pagamento():

    cli = cadastrar()

    mov_id = lancar(cli, "Mercado", forma_pagamento="pix").get_json()["id"]

    r = cli.put(
        f"/api/movimentacoes/{mov_id}",
        corpo_de_movimentacao(descricao="Mercado", forma_pagamento="cartao")
    )

    assert r.status_code == 200
    assert formas_da_lista(cli) == {"Mercado": "cartao"}


def test_filtrar_por_forma_de_pagamento():

    cli = cadastrar()

    lancar(cli, "A", "10", forma_pagamento="pix")
    lancar(cli, "B", "20", forma_pagamento="cartao")
    lancar(cli, "C", "30", forma_pagamento="pix")
    lancar(cli, "D", "100", "receita", "Salário", forma_pagamento="pix")

    dados = cli.get("/api/movimentacoes?forma=pix").get_json()

    assert sorted(i["descricao"] for i in dados["itens"]) == ["A", "C", "D"]
    assert dados["quantidade"] == 3
    assert dados["total_despesas"] == 40.0
    assert dados["total_receitas"] == 100.0

    assert formas_da_lista(cli, "?forma=cartao") == {"B": "cartao"}
    assert formas_da_lista(cli, "?forma=dinheiro") == {}

    # Funciona junto com os outros filtros
    assert formas_da_lista(cli, "?forma=pix&tipo=receita") == {"D": "pix"}

    for invalida in ("boleto", "PIX", "x" * 100):

        assert cli.get(f"/api/movimentacoes?forma={invalida}").status_code == 400, invalida


def test_movimentacao_antiga_aparece_como_nao_informada():

    cli = cadastrar()

    lancar(cli, "Velha", "10")

    zerar_forma_de_pagamento()

    mov_id = cli.get("/api/movimentacoes").get_json()["itens"][0]["id"]

    assert cli.get("/api/movimentacoes").get_json()["itens"][0]["forma_pagamento"] is None

    lancar(cli, "Nova", "5", forma_pagamento="cartao")

    assert formas_da_lista(cli, "?forma=nao_informado") == {"Velha": None}
    assert formas_da_lista(cli, "?forma=pix") == {}

    # Para editar uma movimentação antiga é preciso escolher a forma
    sem_forma = corpo_de_movimentacao(descricao="Velha")

    del sem_forma["forma_pagamento"]

    assert cli.put(f"/api/movimentacoes/{mov_id}", sem_forma).status_code == 400

    assert cli.put(
        f"/api/movimentacoes/{mov_id}",
        corpo_de_movimentacao(descricao="Velha", forma_pagamento="dinheiro")
    ).status_code == 200

    assert formas_da_lista(cli, "?forma=nao_informado") == {}


def test_csv_inclui_a_forma_de_pagamento():

    cli = cadastrar()

    lancar(cli, "Velha", "4")

    zerar_forma_de_pagamento()

    lancar(cli, "Pix", "1", forma_pagamento="pix")
    lancar(cli, "Cartao", "2", forma_pagamento="cartao")
    lancar(cli, "Dinheiro", "3", forma_pagamento="dinheiro")

    texto = cli.get("/api/movimentacoes/exportar").data.decode("utf-8-sig")

    linhas = texto.splitlines()

    assert linhas[0].split(";")[4] == "Forma de pagamento"

    assert {l.split(";")[2]: l.split(";")[4] for l in linhas[1:]} == {
        "Pix": "Pix", "Cartao": "Cartão",
        "Dinheiro": "Dinheiro", "Velha": "Não informado"
    }

    # O filtro também vale para a exportação
    filtrado = cli.get("/api/movimentacoes/exportar?forma=cartao").data.decode("utf-8-sig")

    assert len(filtrado.splitlines()) == 2


def test_banco_antigo_ganha_a_coluna_sem_perder_movimentacoes():

    from sqlalchemy import inspect, text

    cli = cadastrar()

    lancar(cli, "Antiga", "10")

    with app.app_context():

        # Simula um banco criado antes do campo existir
        db.session.execute(text("ALTER TABLE movimentacoes DROP COLUMN forma_pagamento"))
        db.session.commit()

        colunas = {c["name"] for c in inspect(db.engine).get_columns("movimentacoes")}

        assert "forma_pagamento" not in colunas

        banco.migrar_forma_pagamento()
        banco.migrar_forma_pagamento()  # rodar de novo não faz mal

        colunas = {c["name"] for c in inspect(db.engine).get_columns("movimentacoes")}

        assert "forma_pagamento" in colunas

    item = cli.get("/api/movimentacoes").get_json()["itens"][0]

    assert item["descricao"] == "Antiga"
    assert item["forma_pagamento"] is None


def test_painel_tem_os_campos_de_forma_de_pagamento():

    html = cadastrar().get("/painel").get_data(as_text=True)

    for trecho in ('id="mov-forma"', 'id="fil-forma"', 'value="nao_informado"'):
        assert trecho in html, trecho

    for valor in ("pix", "cartao", "dinheiro"):
        assert f'value="{valor}"' in html, valor


# ------------------------------------------------------------------
# Banco de dados e migrations
# ------------------------------------------------------------------

def abrir_banco(caminho, **extra):

    """Abre o sistema apontando para um arquivo SQLite (como a pessoa faz ao rodar)."""

    return create_app({
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{caminho.as_posix()}",
        **extra
    })


def fechar_banco(aplicativo):

    with aplicativo.app_context():
        db.engine.dispose()


def ler_arquivo_do_banco(caminho):

    """Lê direto do arquivo: (tabelas, linhas por tabela, versão das migrations, colunas de movimentacoes)."""

    import sqlite3

    con = sqlite3.connect(caminho)

    try:

        tabelas = sorted(
            r[0] for r in con.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        )

        linhas = {
            t: con.execute(f"select count(*) from {t}").fetchone()[0]
            for t in tabelas if t != "alembic_version"
        }

        versao = (
            [r[0] for r in con.execute("select version_num from alembic_version")]
            if "alembic_version" in tabelas else None
        )

        colunas = [r[1] for r in con.execute("pragma table_info(movimentacoes)")]

    finally:
        con.close()

    return tabelas, linhas, versao, colunas


TABELAS_DO_SISTEMA = {"usuarios", "categorias", "movimentacoes", "fundos", "depositos_fundo", "membros", "permissoes_membro"}


def test_banco_novo_e_criado_pelas_migrations(tmp_path):

    caminho = tmp_path / "novo.db"

    aplicativo = abrir_banco(caminho)

    tabelas, linhas, versao, colunas = ler_arquivo_do_banco(caminho)

    assert TABELAS_DO_SISTEMA <= set(tabelas)
    assert versao == ["0002"]
    assert "forma_pagamento" in colunas
    assert all(n == 0 for n in linhas.values())

    fechar_banco(aplicativo)


def criar_banco_no_formato_antigo(caminho):

    """Banco como o de antes das migrations: sem a coluna forma_pagamento e sem fundos, já com dados."""

    from sqlalchemy import text

    antigo = abrir_banco(caminho, AUTO_MIGRAR=False)

    with antigo.app_context():

        db.create_all()

        usuario = Usuario(
            nome="Ana", email="ana@exemplo.com", senha="hash-qualquer", tipo_perfil="pessoal"
        )

        db.session.add(usuario)
        db.session.commit()

        db.session.add(Movimentacao(
            usuario_id=usuario.id, perfil="pessoal", descricao="Antiga",
            valor_centavos=12345, tipo="despesa", categoria="Alimentação",
            data=__import__("datetime").date(2026, 11, 1), forma_pagamento="pix"
        ))
        db.session.commit()

        db.session.execute(text("DROP TABLE depositos_fundo"))
        db.session.execute(text("DROP TABLE fundos"))
        db.session.execute(text("DROP TABLE IF EXISTS permissoes_membro"))
        db.session.execute(text("DROP TABLE IF EXISTS membros"))
        db.session.execute(text("ALTER TABLE movimentacoes DROP COLUMN forma_pagamento"))
        db.session.commit()

    fechar_banco(antigo)


def test_banco_de_antes_das_migrations_e_atualizado_sem_perder_dados(tmp_path):

    caminho = tmp_path / "antigo.db"

    criar_banco_no_formato_antigo(caminho)

    antes = ler_arquivo_do_banco(caminho)

    assert "fundos" not in antes[0] and "forma_pagamento" not in antes[3] and antes[2] is None

    aplicativo = abrir_banco(caminho)

    tabelas, linhas, versao, colunas = ler_arquivo_do_banco(caminho)

    assert TABELAS_DO_SISTEMA <= set(tabelas)
    assert "forma_pagamento" in colunas
    assert versao == ["0002"]

    # Nada que já existia foi perdido
    assert linhas["usuarios"] == 1
    assert linhas["movimentacoes"] == 1
    assert linhas["fundos"] == 0 and linhas["depositos_fundo"] == 0

    # Etapa 2: o usuário antigo virou proprietário de si mesmo e a
    # movimentação antiga ganhou dono_id = quem lançou
    assert linhas["membros"] == 1

    # E o sistema consegue ler a movimentação antiga (sem forma de pagamento)
    with aplicativo.app_context():

        item = Movimentacao.query.one()

        assert item.descricao == "Antiga"
        assert item.valor_centavos == 12345
        assert item.forma_pagamento is None

    fechar_banco(aplicativo)


def test_abrir_o_sistema_de_novo_nao_muda_o_banco(tmp_path):

    caminho = tmp_path / "repetido.db"

    criar_banco_no_formato_antigo(caminho)

    primeira = abrir_banco(caminho)
    depois_da_primeira = ler_arquivo_do_banco(caminho)
    fechar_banco(primeira)

    segunda = abrir_banco(caminho)
    depois_da_segunda = ler_arquivo_do_banco(caminho)
    fechar_banco(segunda)

    assert depois_da_primeira == depois_da_segunda


def test_auto_migrar_desligado_nao_mexe_no_banco(tmp_path):

    caminho = tmp_path / "vazio.db"

    aplicativo = abrir_banco(caminho, AUTO_MIGRAR=False)

    assert ler_arquivo_do_banco(caminho)[0] == []

    fechar_banco(aplicativo)


def test_migrations_a_versao_inicial_nao_pode_ser_desfeita(tmp_path):

    from flask_migrate import downgrade

    caminho = tmp_path / "sem_volta.db"

    aplicativo = abrir_banco(caminho)

    with aplicativo.app_context():

        # O Flask-Migrate transforma o erro em "encerrar com código 1"
        with pytest.raises(SystemExit):
            downgrade(revision="base")

    # Os dados financeiros continuam no lugar. A Etapa 2 já tinha
    # sido desfeita antes de a versão inicial barrar o resto, então
    # as tabelas de membros somem (os usuários continuam cadastrados
    # e podem ser adicionados de novo).
    tabelas_restantes = set(ler_arquivo_do_banco(caminho)[0])
    assert {"usuarios", "categorias", "movimentacoes", "fundos", "depositos_fundo"} <= tabelas_restantes
    assert "membros" not in tabelas_restantes
    assert "permissoes_membro" not in tabelas_restantes

    fechar_banco(aplicativo)


# ------------------------------------------------------------------
# Etapa 2: papéis, permissões e painel de funcionários
# ------------------------------------------------------------------

def test_me_traz_papel_e_permissoes():

    cli = cadastrar(perfil="empresarial")

    me = cli.get("/api/me").get_json()

    assert me["papel"] == "proprietario"
    assert me["aguardando"] is False
    assert me["permissoes"] == []
    assert me["dono_id"] == me["id"]


def test_usuario_sem_membro_fica_aguardando():

    from werkzeug.security import generate_password_hash

    with app.app_context():
        db.session.add(Usuario(
            nome="Sem Acesso", email="sem@exemplo.com",
            senha=generate_password_hash(SENHA, method="scrypt"),
            tipo_perfil="pessoal"
        ))
        db.session.commit()

    cli = Cliente()
    assert cli.post("/api/login", {
        "email": "sem@exemplo.com", "senha": SENHA
    }).status_code == 200

    me = cli.get("/api/me").get_json()
    assert me["papel"] is None
    assert me["aguardando"] is True

    r = cli.get("/api/movimentacoes")
    assert r.status_code == 403
    assert r.get_json()["aguardando"] is True


def adicionar_pessoa(dono_cli, email, papel="funcionario", permissoes=None):

    corpo = {"email": email, "papel": papel}

    if permissoes is not None:
        corpo["permissoes"] = permissoes

    return dono_cli.post("/api/funcionarios", corpo)


def test_funcionarios_adicionar_listar_mudar_e_remover():

    dono = cadastrar("dono@exemplo.com", "empresarial", "Dono Silva")
    bia = cadastrar("bia@exemplo.com", nome="Bia")

    # E-mail sem conta: 404 com orientação
    r = adicionar_pessoa(dono, "ninguem@exemplo.com")
    assert r.status_code == 404

    # Adicionar a Bia como funcionária
    r = adicionar_pessoa(dono, "bia@exemplo.com", "funcionario")
    assert r.status_code == 201, r.get_json()
    membro_id = r.get_json()["membro"]["id"]
    assert r.get_json()["membro"]["papel"] == "funcionario"
    assert r.get_json()["membro"]["permissoes"] == [
        "movimentacoes.criar", "movimentacoes.ver"
    ]

    # De novo: já faz parte
    assert adicionar_pessoa(dono, "bia@exemplo.com").status_code == 409

    # A Bia agora é funcionária da empresa: perfil sempre empresarial
    me_bia = bia.get("/api/me").get_json()
    assert me_bia["papel"] == "funcionario"
    assert me_bia["perfil"] == "empresarial"
    assert me_bia["aguardando"] is False

    # Listar membros (só o proprietário vê)
    membros = dono.get("/api/funcionarios").get_json()["membros"]
    assert {m["email"] for m in membros} == {"dono@exemplo.com", "bia@exemplo.com"}
    assert bia.get("/api/funcionarios").status_code == 403

    # Mudar papel para gerente: ganha as permissões padrão de gerente
    r = dono.put(f"/api/funcionarios/{membro_id}/papel", {"papel": "gerente"})
    assert r.status_code == 200, r.get_json()
    assert "movimentacoes.ver_todas" in r.get_json()["membro"]["permissoes"]
    assert "relatorios.ver" in r.get_json()["membro"]["permissoes"]

    # Voltar para funcionária e dar só "ver" (sem criar)
    dono.put(f"/api/funcionarios/{membro_id}/papel", {"papel": "funcionario"})
    r = dono.put(
        f"/api/funcionarios/{membro_id}/permissoes",
        {"permissoes": ["movimentacoes.ver"]}
    )
    assert r.status_code == 200
    assert r.get_json()["membro"]["permissoes"] == ["movimentacoes.ver"]

    # Permissão desconhecida é recusada
    assert dono.put(
        f"/api/funcionarios/{membro_id}/permissoes",
        {"permissoes": ["tudo.ver"]}
    ).status_code == 400

    # Remover: a Bia volta a ser proprietária de si mesma
    assert dono.delete(f"/api/funcionarios/{membro_id}").status_code == 200
    me_bia = bia.get("/api/me").get_json()
    assert me_bia["papel"] == "proprietario"
    assert me_bia["perfil"] == "pessoal"


def test_funcionario_so_ve_os_proprios_lancamentos():

    dono = cadastrar("dono@exemplo.com", "empresarial", "Dono Silva")
    bia = cadastrar("bia@exemplo.com", nome="Bia")
    adicionar_pessoa(dono, "bia@exemplo.com", "funcionario")

    # O dono lança uma venda; a Bia lança uma despesa
    dono.put("/api/perfil", {"perfil": "empresarial"})
    assert lancar(dono, "Venda", "100", "receita", "Vendas").status_code == 201
    assert lancar(bia, "Material de escritório", "20", "despesa", "Materiais").status_code == 201

    itens_bia = bia.get("/api/movimentacoes").get_json()["itens"]
    assert [i["descricao"] for i in itens_bia] == ["Material de escritório"]

    # A Bia não tem permissão de excluir: 403
    itens_dono = dono.get("/api/movimentacoes").get_json()["itens"]
    mov_dono = next(i for i in itens_dono if i["descricao"] == "Venda")
    assert bia.delete(f"/api/movimentacoes/{mov_dono['id']}").status_code == 403

    # Mesmo com editar/excluir, sem "ver todas" ela não alcança o
    # lançamento do dono: 404 (o lançamento fica invisível para ela)
    membros = dono.get("/api/funcionarios").get_json()["membros"]
    membro_bia = next(m for m in membros if m["email"] == "bia@exemplo.com")
    dono.put(
        f"/api/funcionarios/{membro_bia['id']}/permissoes",
        {"permissoes": [
            "painel.ver", "movimentacoes.ver", "movimentacoes.criar",
            "movimentacoes.editar", "movimentacoes.excluir"
        ]}
    )
    assert bia.delete(f"/api/movimentacoes/{mov_dono['id']}").status_code == 404
    assert bia.put(f"/api/movimentacoes/{mov_dono['id']}", {
        "descricao": "Invadida", "valor": "1", "tipo": "despesa",
        "categoria": "Materiais", "data": "2026-11-10",
        "forma_pagamento": "pix"
    }).status_code == 404

    # E o resumo dela também é só dela (mês dos lançamentos: nov/2026)
    resumo = bia.get("/api/resumo?ano=2026&mes=11").get_json()
    assert resumo["mes"]["despesas"] == 20.0
    assert resumo["mes"]["receitas"] == 0.0


def test_gerente_ve_todos_e_gerencia_acessos_de_funcionario():

    dono = cadastrar("dono@exemplo.com", "empresarial", "Dono Silva")
    carlos = cadastrar("carlos@exemplo.com", nome="Carlos")
    bia = cadastrar("bia@exemplo.com", nome="Bia")

    gerente_id = adicionar_pessoa(
        dono, "carlos@exemplo.com", "gerente"
    ).get_json()["membro"]["id"]
    func_id = adicionar_pessoa(
        dono, "bia@exemplo.com", "funcionario"
    ).get_json()["membro"]["id"]

    # Gerente padrão vê todos, mas ainda não gerencia acessos
    assert lancar(dono, "Venda", "100", "receita", "Vendas").status_code == 201
    assert len(carlos.get("/api/movimentacoes").get_json()["itens"]) == 1
    assert carlos.put(
        f"/api/funcionarios/{func_id}/permissoes",
        {"permissoes": ["movimentacoes.ver"]}
    ).status_code == 403

    # O dono dá ao gerente o poder de gerenciar acessos
    r = dono.put(
        f"/api/funcionarios/{gerente_id}/permissoes",
        {"permissoes": [
            "painel.ver", "movimentacoes.ver", "movimentacoes.ver_todas",
            "movimentacoes.criar", "movimentacoes.editar",
            "movimentacoes.exportar", "fundos.ver", "relatorios.ver",
            "acessos.gerenciar"
        ]}
    )
    assert r.status_code == 200

    # Agora o gerente muda as permissões da funcionária...
    r = carlos.put(
        f"/api/funcionarios/{func_id}/permissoes",
        {"permissoes": ["movimentacoes.ver", "movimentacoes.criar"]}
    )
    assert r.status_code == 200

    # ...mas não as de outro gerente
    assert carlos.put(
        f"/api/funcionarios/{gerente_id}/permissoes",
        {"permissoes": ["movimentacoes.ver"]}
    ).status_code == 403


def test_funcionario_sem_permissao_recebe_403_e_nao_troca_perfil():

    dono = cadastrar("dono@exemplo.com", "empresarial", "Dono Silva")
    bia = cadastrar("bia@exemplo.com", nome="Bia")
    adicionar_pessoa(dono, "bia@exemplo.com", "funcionario")

    # Funcionária padrão: pode ver e criar, nada mais
    assert bia.post("/api/categorias", {"nome": "X", "tipo": "despesa"}).status_code == 403
    assert bia.get("/api/relatorios").status_code == 403
    assert bia.post("/api/fundos", {"nome": "Reserva"}).status_code == 403
    assert bia.get("/api/movimentacoes/exportar").status_code == 403

    # E não pode trocar de perfil (só o proprietário)
    assert bia.put("/api/perfil", {"perfil": "pessoal"}).status_code == 403

    # O proprietário continua podendo tudo
    assert dono.put("/api/perfil", {"perfil": "pessoal"}).status_code == 200


def test_painel_funcionarios_pagina_e_js():

    cli = Cliente()

    assert cli.get("/funcionarios").status_code == 302

    logado = cadastrar()

    html = logado.get("/funcionarios").get_data(as_text=True)
    assert 'id="func-form"' in html
    assert 'id="func-lista"' in html
    assert "Funcionários" in html

    js = logado.get("/static/js/funcionarios.js")
    assert js.status_code == 200
    assert "javascript" in js.content_type


def test_migracao_0002_pode_voltar_para_0001(tmp_path):

    from flask_migrate import downgrade, upgrade

    caminho = tmp_path / "volta.db"

    aplicativo = abrir_banco(caminho)
    assert ler_arquivo_do_banco(caminho)[2] == ["0002"]

    with aplicativo.app_context():
        downgrade(revision="0001")

    tabelas, linhas, versao, colunas = ler_arquivo_do_banco(caminho)
    assert "membros" not in tabelas
    assert "permissoes_membro" not in tabelas
    assert "dono_id" not in colunas
    assert versao == ["0001"]

    with aplicativo.app_context():
        upgrade()

    assert ler_arquivo_do_banco(caminho)[2] == ["0002"]

    fechar_banco(aplicativo)
