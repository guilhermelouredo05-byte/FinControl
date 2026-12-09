"""Movimentações: criar, listar, editar, excluir e exportar (CSV).

Etapa 2: os dados são da empresa (dono_id); usuario_id é quem
lançou. Quem só tem "movimentacoes.ver" vê só os próprios
lançamentos; quem tem "ver_todas" vê os de todos.
"""

import csv
import io

from flask import Blueprint, jsonify, Response
from sqlalchemy import func

from app.extensions import db
from app.models.movimentacao import Movimentacao
from app.services.comum import ler_inteiro_query, obter_json, resposta, ROTULOS_FORMA_PAGAMENTO
from app.services.financeiro import (
    consulta_movimentacoes, filtro_empresa, movimentacao_para_dict,
    reais, validar_movimentacao
)
from app.services.permissoes import exige_permissao


bp = Blueprint("movimentacoes", __name__)


def _autor_id(ctx):

    # None = vê todas; id = vê só as que a pessoa lançou
    return None if ctx.ve_tudo else ctx.usuario.id


def _buscar_da_empresa(ctx, movimentacao_id):

    """A movimentação, se pertencer à empresa (404 se não pertencer)."""

    return Movimentacao.query.filter(
        filtro_empresa(ctx.dono_id),
        Movimentacao.id == movimentacao_id
    ).first()


def _pode_mexer(ctx, movimentacao):

    # Editar/excluir lançamento de outra pessoa exige "ver todas"
    return ctx.ve_tudo or movimentacao.usuario_id == ctx.usuario.id


# ==========================================
# ADICIONAR MOVIMENTAÇÃO
# ==========================================

@bp.route("/api/movimentacoes", methods=["POST"])
@exige_permissao("movimentacoes.criar")
def adicionar_movimentacao(ctx):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    perfil = ctx.perfil

    campos = validar_movimentacao(dados, ctx.dono_id, perfil)

    movimentacao = Movimentacao(
        usuario_id=ctx.usuario.id,
        dono_id=ctx.dono_id,
        perfil=perfil,
        **campos
    )

    db.session.add(movimentacao)

    db.session.commit()

    return resposta(
        "Movimentação cadastrada.",
        201,
        id=movimentacao.id
    )


# ==========================================
# LISTAR MOVIMENTAÇÕES
# ==========================================

@bp.route("/api/movimentacoes", methods=["GET"])
@exige_permissao("movimentacoes.ver")
def listar_movimentacoes(ctx):

    perfil = ctx.perfil

    consulta = consulta_movimentacoes(
        ctx.dono_id, perfil, _autor_id(ctx)
    )

    limite = ler_inteiro_query("limite", 1, 500) or 200

    totais = {"receita": 0, "despesa": 0}
    quantidade = 0

    resumo = consulta.order_by(None).with_entities(
        Movimentacao.tipo,
        func.sum(Movimentacao.valor_centavos),
        func.count(Movimentacao.id)
    ).group_by(Movimentacao.tipo).all()

    for tipo, soma, qtd in resumo:
        totais[tipo] = int(soma or 0)
        quantidade += qtd

    itens = consulta.order_by(
        Movimentacao.data.desc(),
        Movimentacao.id.desc()
    ).limit(limite).all()

    return jsonify({
        "itens": [movimentacao_para_dict(i) for i in itens],
        "quantidade": quantidade,
        "limitado": quantidade > limite,
        "total_receitas": reais(totais["receita"]),
        "total_despesas": reais(totais["despesa"])
    })


# ==========================================
# EDITAR MOVIMENTAÇÃO
# ==========================================

@bp.route(
    "/api/movimentacoes/<int:movimentacao_id>",
    methods=["PUT"]
)
@exige_permissao("movimentacoes.editar")
def editar_movimentacao(ctx, movimentacao_id):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    movimentacao = _buscar_da_empresa(ctx, movimentacao_id)

    if not movimentacao or not _pode_mexer(ctx, movimentacao):
        return resposta(
            "Movimentação não encontrada.",
            404
        )

    # A movimentação continua no perfil em que foi criada
    campos = validar_movimentacao(
        dados,
        ctx.dono_id,
        movimentacao.perfil
    )

    for nome, valor in campos.items():
        setattr(movimentacao, nome, valor)

    db.session.commit()

    return resposta("Movimentação atualizada.")


# ==========================================
# EXCLUIR MOVIMENTAÇÃO
# ==========================================

@bp.route(
    "/api/movimentacoes/<int:movimentacao_id>",
    methods=["DELETE"]
)
@exige_permissao("movimentacoes.excluir")
def excluir_movimentacao(ctx, movimentacao_id):

    movimentacao = _buscar_da_empresa(ctx, movimentacao_id)

    if not movimentacao or not _pode_mexer(ctx, movimentacao):
        return resposta(
            "Movimentação não encontrada.",
            404
        )

    db.session.delete(movimentacao)

    db.session.commit()

    return resposta("Movimentação excluída.")


# ==========================================
# EXPORTAR MOVIMENTAÇÕES (CSV)
# ==========================================

def proteger_planilha(valor):

    """Evita injeção de fórmulas no Excel (células que começam com = + - @)."""

    texto = str(valor)

    if texto and texto[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + texto

    return texto


@bp.route("/api/movimentacoes/exportar", methods=["GET"])
@exige_permissao("movimentacoes.exportar")
def exportar_movimentacoes(ctx):

    perfil = ctx.perfil

    itens = consulta_movimentacoes(
        ctx.dono_id, perfil, _autor_id(ctx)
    ).order_by(
        Movimentacao.data.desc(),
        Movimentacao.id.desc()
    ).limit(50000).all()

    saida = io.StringIO()

    escritor = csv.writer(saida, delimiter=";")

    escritor.writerow(
        ["Data", "Tipo", "Descrição", "Categoria",
         "Forma de pagamento", "Valor"]
    )

    for item in itens:

        escritor.writerow([
            item.data.strftime("%d/%m/%Y"),
            "Receita" if item.tipo == "receita" else "Despesa",
            proteger_planilha(item.descricao),
            proteger_planilha(item.categoria),
            ROTULOS_FORMA_PAGAMENTO.get(
                item.forma_pagamento,
                "Não informado"
            ),
            f"{reais(item.valor_centavos):.2f}".replace(".", ",")
        ])

    # utf-8-sig: o Excel abre com os acentos corretos
    conteudo = saida.getvalue().encode("utf-8-sig")

    return Response(
        conteudo,
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                f"attachment; filename=fincontrol_{perfil}.csv"
        }
    )
