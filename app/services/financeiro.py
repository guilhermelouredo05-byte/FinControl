"""Regras financeiras: valores, categorias, validação e consultas de movimentações, totais por período."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from flask import request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.categoria import Categoria
from app.models.movimentacao import Movimentacao
from app.services.comum import CATEGORIAS_PADRAO, DATA_MAXIMA, DATA_MINIMA, ErroValidacao, FORMAS_PAGAMENTO, ler_inteiro_query, LIMITE_VALOR_CENTAVOS, limpar_texto, TIPOS


def converter_valor(valor):

    # Aceita apenas número ou texto (nunca True/False, listas, etc.)
    if isinstance(valor, bool):
        return None

    if not isinstance(valor, (int, float, str)):
        return None

    texto = str(valor).strip()

    # Impede entradas absurdas como "9e999999999"
    if not texto or len(texto) > 20:
        return None

    try:

        numero = Decimal(texto)

        if not numero.is_finite():
            return None

        if numero <= 0:
            return None

        # Confere o limite ANTES de multiplicar
        if numero > Decimal(LIMITE_VALOR_CENTAVOS) / 100:
            return None

        centavos = (
            numero * 100
        ).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )

        if centavos < 1 or centavos > LIMITE_VALOR_CENTAVOS:
            return None

        return int(centavos)

    # ArithmeticError cobre InvalidOperation, Overflow e similares
    except (ArithmeticError, ValueError, TypeError):
        return None


def reais(centavos):

    return float(Decimal(int(centavos or 0)) / 100)


def percentual(parte, total):

    if not total:
        return None

    return round(parte * 100 / total, 1)


def movimentacao_para_dict(item):

    return {
        "id": item.id,
        "descricao": item.descricao,
        "valor": reais(item.valor_centavos),
        "tipo": item.tipo,
        "categoria": item.categoria,
        "data": item.data.isoformat(),
        "forma_pagamento": item.forma_pagamento,
        "perfil": item.perfil,
        # Etapa 2: quem lançou e de quem são os dados
        "criado_por_id": item.usuario_id,
        "dono_id": item.dono_id
    }


def filtro_empresa(dono_id):

    """Movimentações da empresa: dono_id é o proprietário.

    As antigas (dono_id vazio) pertencem a quem as lançou.
    """

    from sqlalchemy import and_, or_

    return or_(
        Movimentacao.dono_id == dono_id,
        and_(
            Movimentacao.dono_id.is_(None),
            Movimentacao.usuario_id == dono_id
        )
    )


def intervalo_do_periodo(ano, mes):

    """Devolve (inicio, fim_exclusivo) para um ano ou um mês."""

    if ano is None:
        return None, None

    if mes is None:
        return date(ano, 1, 1), date(ano + 1, 1, 1)

    inicio = date(ano, mes, 1)

    if mes == 12:
        fim = date(ano + 1, 1, 1)
    else:
        fim = date(ano, mes + 1, 1)

    return inicio, fim


# ==========================================
# CATEGORIAS: FUNÇÕES AUXILIARES
# ==========================================

def categorias_do_usuario(usuario_id, perfil, tipo=None):

    consulta = Categoria.query.filter_by(
        usuario_id=usuario_id,
        perfil=perfil
    )

    if tipo:
        consulta = consulta.filter_by(tipo=tipo)

    return consulta.all()


def buscar_categoria(usuario_id, perfil, tipo, nome):

    """Procura a categoria ignorando maiúsculas e minúsculas."""

    alvo = nome.casefold()

    for categoria in categorias_do_usuario(usuario_id, perfil, tipo):

        if categoria.nome.casefold() == alvo:
            return categoria

    return None


def criar_categorias_padrao(usuario_id, perfil):

    existentes = {
        (c.tipo, c.nome.casefold())
        for c in categorias_do_usuario(usuario_id, perfil)
    }

    for tipo, nomes in CATEGORIAS_PADRAO[perfil].items():

        for nome in nomes:

            if (tipo, nome.casefold()) not in existentes:

                db.session.add(Categoria(
                    usuario_id=usuario_id,
                    perfil=perfil,
                    tipo=tipo,
                    nome=nome
                ))

    try:
        db.session.commit()

    except IntegrityError:
        db.session.rollback()


def garantir_categorias_padrao(usuario_id, perfil):

    # Só cria as categorias padrão na primeira vez que o perfil é usado
    if not categorias_do_usuario(usuario_id, perfil):
        criar_categorias_padrao(usuario_id, perfil)


# ==========================================
# MOVIMENTAÇÕES: VALIDAÇÃO E CONSULTAS
# ==========================================

def validar_movimentacao(dados, usuario_id, perfil):

    """Valida o corpo de POST e PUT. Levanta ErroValidacao se algo falhar."""

    descricao = limpar_texto(dados.get("descricao"))
    nome_categoria = limpar_texto(dados.get("categoria"))
    tipo = dados.get("tipo")
    data = dados.get("data")
    forma_pagamento = dados.get("forma_pagamento")

    if descricao is None or not 1 <= len(descricao) <= 120:
        raise ErroValidacao("Descrição inválida (use de 1 a 120 caracteres).")

    if nome_categoria is None or not 1 <= len(nome_categoria) <= 60:
        raise ErroValidacao("Categoria inválida.")

    if tipo not in TIPOS:
        raise ErroValidacao("Tipo de movimentação inválido.")

    if forma_pagamento not in FORMAS_PAGAMENTO:
        raise ErroValidacao(
            "Escolha a forma de pagamento: Pix, Cartão ou Dinheiro."
        )

    valor_centavos = converter_valor(dados.get("valor"))

    if valor_centavos is None:
        raise ErroValidacao("Valor financeiro inválido.")

    if data is None or data == "":
        data_movimentacao = date.today()

    elif isinstance(data, str):

        try:
            data_movimentacao = date.fromisoformat(data)

        except ValueError:
            raise ErroValidacao("Data inválida.")

    else:
        raise ErroValidacao("Data inválida.")

    if not DATA_MINIMA <= data_movimentacao <= DATA_MAXIMA:
        raise ErroValidacao("Data fora do intervalo permitido.")

    categoria = buscar_categoria(
        usuario_id,
        perfil,
        tipo,
        nome_categoria
    )

    if categoria is None:
        raise ErroValidacao(
            "Categoria não encontrada. Crie-a na aba Categorias."
        )

    return {
        "descricao": descricao,
        "valor_centavos": valor_centavos,
        "tipo": tipo,
        "categoria": categoria.nome,
        "data": data_movimentacao,
        "forma_pagamento": forma_pagamento
    }


def consulta_movimentacoes(dono_id, perfil, autor_id=None):

    """Monta a consulta com os filtros da URL (ano, mes, tipo, categoria, busca).

    Etapa 2: dono_id é o proprietário da empresa (os dados são dele);
    autor_id, quando informado, limita às movimentações que aquela
    pessoa lançou (funcionário sem "ver todas").
    """

    ano = ler_inteiro_query("ano", 2000, 2100)
    mes = ler_inteiro_query("mes", 1, 12)

    if mes is not None and ano is None:
        raise ErroValidacao("Informe o ano junto com o mês.")

    consulta = Movimentacao.query.filter(
        filtro_empresa(dono_id),
        Movimentacao.perfil == perfil
    )

    if autor_id is not None:
        consulta = consulta.filter(Movimentacao.usuario_id == autor_id)

    inicio, fim = intervalo_do_periodo(ano, mes)

    if inicio:
        consulta = consulta.filter(
            Movimentacao.data >= inicio,
            Movimentacao.data < fim
        )

    tipo = request.args.get("tipo")

    if tipo:

        if tipo not in TIPOS:
            raise ErroValidacao("Tipo inválido.")

        consulta = consulta.filter(Movimentacao.tipo == tipo)

    categoria = request.args.get("categoria", "")

    if categoria:

        if len(categoria) > 60:
            raise ErroValidacao("Categoria inválida.")

        consulta = consulta.filter(Movimentacao.categoria == categoria)

    forma = request.args.get("forma", "")

    if forma:

        if forma == "nao_informado":

            consulta = consulta.filter(
                Movimentacao.forma_pagamento.is_(None)
            )

        elif forma in FORMAS_PAGAMENTO:

            consulta = consulta.filter(
                Movimentacao.forma_pagamento == forma
            )

        else:
            raise ErroValidacao("Forma de pagamento inválida.")

    busca = limpar_texto(request.args.get("busca", ""))

    if busca is None or len(busca) > 60:
        raise ErroValidacao("Busca inválida.")

    if busca:

        consulta = consulta.filter(
            func.lower(Movimentacao.descricao).contains(
                busca.lower(),
                autoescape=True
            )
        )

    return consulta


def totais_do_periodo(dono_id, perfil, inicio=None, fim=None, autor_id=None):

    # Etapa 2: os totais são da empresa (dono_id); autor_id limita
    # aos lançamentos daquela pessoa (funcionário sem "ver todas").
    consulta = db.session.query(
        Movimentacao.tipo,
        func.sum(Movimentacao.valor_centavos)
    ).filter(
        filtro_empresa(dono_id),
        Movimentacao.perfil == perfil
    )

    if autor_id is not None:
        consulta = consulta.filter(Movimentacao.usuario_id == autor_id)

    if inicio:
        consulta = consulta.filter(
            Movimentacao.data >= inicio,
            Movimentacao.data < fim
        )

    soma = {"receita": 0, "despesa": 0}

    for tipo, total in consulta.group_by(Movimentacao.tipo):
        soma[tipo] = int(total or 0)

    return soma


def totais_por_categoria(dono_id, perfil, tipo, inicio, fim, autor_id=None):

    total_coluna = func.sum(Movimentacao.valor_centavos)

    consulta = db.session.query(
        Movimentacao.categoria,
        total_coluna
    ).filter(
        filtro_empresa(dono_id),
        Movimentacao.perfil == perfil,
        Movimentacao.tipo == tipo
    )

    if autor_id is not None:
        consulta = consulta.filter(Movimentacao.usuario_id == autor_id)

    if inicio:
        consulta = consulta.filter(
            Movimentacao.data >= inicio,
            Movimentacao.data < fim
        )

    linhas = consulta.group_by(
        Movimentacao.categoria
    ).order_by(
        total_coluna.desc()
    ).all()

    soma_geral = sum(int(total) for _, total in linhas)

    return [
        {
            "categoria": categoria,
            "total": reais(total),
            "percentual": percentual(int(total), soma_geral) or 0
        }
        for categoria, total in linhas
    ]
