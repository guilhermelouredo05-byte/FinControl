"""Constantes e funções comuns do sistema (não dependem do banco)."""

import re
from datetime import date, datetime, timezone

from flask import jsonify, request


# ==========================================
# CONSTANTES
# ==========================================

PERFIS = ("pessoal", "empresarial")


TIPOS = ("receita", "despesa")


# Como a movimentação entrou (receita) ou saiu (despesa)
FORMAS_PAGAMENTO = ("pix", "cartao", "dinheiro")


ROTULOS_FORMA_PAGAMENTO = {
    "pix": "Pix",
    "cartao": "Cartão",
    "dinheiro": "Dinheiro"
}


DATA_MINIMA = date(2000, 1, 1)


DATA_MAXIMA = date(2100, 12, 31)


LIMITE_VALOR_CENTAVOS = 999999999999


CATEGORIAS_PADRAO = {
    "pessoal": {
        "despesa": [
            "Alimentação", "Transporte", "Moradia",
            "Lazer", "Estudos", "Saúde", "Outros"
        ],
        "receita": ["Salário", "Renda extra", "Outros"]
    },
    "empresarial": {
        "despesa": [
            "Fornecedores", "Funcionários", "Aluguel",
            "Marketing", "Impostos", "Manutenção",
            "Materiais", "Outros"
        ],
        "receita": ["Vendas", "Serviços", "Outros"]
    }
}


def agora_utc():

    # Data/hora UTC sem fuso (formato que o banco guarda)
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ErroValidacao(Exception):

    def __init__(self, mensagem, status=400):

        super().__init__(mensagem)

        self.mensagem = mensagem
        self.status = status


# ==========================================
# FUNÇÕES AUXILIARES
# ==========================================

def resposta(mensagem, status=200, **dados):

    resultado = {
        "mensagem": mensagem
    }

    resultado.update(dados)

    return jsonify(resultado), status


def obter_json():

    dados = request.get_json(silent=True)

    if not isinstance(dados, dict):
        return None

    return dados


def validar_email(email):

    if not isinstance(email, str):
        return False

    if len(email) > 254:
        return False

    padrao = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

    return bool(re.match(padrao, email))


def limpar_texto(valor):

    """Remove espaços repetidos e rejeita caracteres de controle."""

    if not isinstance(valor, str):
        return None

    texto = " ".join(valor.split())

    if any(ord(c) < 32 or ord(c) == 127 for c in texto):
        return None

    return texto


def ler_inteiro_query(nome, minimo, maximo):

    bruto = request.args.get(nome)

    if bruto is None or bruto == "":
        return None

    try:
        numero = int(bruto)

    except ValueError:
        raise ErroValidacao(f"Parâmetro '{nome}' inválido.")

    if not minimo <= numero <= maximo:
        raise ErroValidacao(f"Parâmetro '{nome}' fora do limite.")

    return numero


# ==========================================
# FUNDOS: FUNÇÕES AUXILIARES
# ==========================================

def ler_data(valor):

    """Lê uma data 'AAAA-MM-DD'. Se vier vazia, usa a data de hoje."""

    if valor is None or valor == "":
        return date.today()

    if not isinstance(valor, str):
        raise ErroValidacao("Data inválida.")

    try:
        data = date.fromisoformat(valor)

    except ValueError:
        raise ErroValidacao("Data inválida.")

    if not DATA_MINIMA <= data <= DATA_MAXIMA:
        raise ErroValidacao("Data fora do intervalo permitido.")

    return data
