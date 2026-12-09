"""Categorias: listar, criar, renomear e excluir.

Etapa 2: as categorias são da empresa (dono_id). Ver a lista é para
qualquer pessoa com acesso; criar, renomear e excluir exigem a
permissão "categorias.alterar".
"""

from flask import Blueprint, jsonify
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.categoria import Categoria
from app.models.movimentacao import Movimentacao
from app.services.comum import limpar_texto, obter_json, resposta, TIPOS
from app.services.financeiro import (
    buscar_categoria, categorias_do_usuario, filtro_empresa,
    garantir_categorias_padrao
)
from app.services.permissoes import exige_acesso, exige_permissao


bp = Blueprint("categorias", __name__)


# ==========================================
# CATEGORIAS
# ==========================================

@bp.route("/api/categorias", methods=["GET"])
@exige_acesso
def listar_categorias(ctx):

    perfil = ctx.perfil

    garantir_categorias_padrao(ctx.dono_id, perfil)

    usos = {}

    linhas = db.session.query(
        Movimentacao.tipo,
        Movimentacao.categoria,
        func.count(Movimentacao.id)
    ).filter(
        filtro_empresa(ctx.dono_id),
        Movimentacao.perfil == perfil
    ).group_by(
        Movimentacao.tipo,
        Movimentacao.categoria
    ).all()

    for tipo, nome, quantidade in linhas:
        usos[(tipo, nome)] = quantidade

    categorias = sorted(
        categorias_do_usuario(ctx.dono_id, perfil),
        key=lambda c: (c.tipo, c.nome.casefold())
    )

    return jsonify([
        {
            "id": c.id,
            "nome": c.nome,
            "tipo": c.tipo,
            "lancamentos": usos.get((c.tipo, c.nome), 0)
        }
        for c in categorias
    ])


@bp.route("/api/categorias", methods=["POST"])
@exige_permissao("categorias.alterar")
def criar_categoria(ctx):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    perfil = ctx.perfil

    nome = limpar_texto(dados.get("nome"))
    tipo = dados.get("tipo")

    if nome is None or not 1 <= len(nome) <= 60:
        return resposta("Nome inválido (use de 1 a 60 caracteres).", 400)

    if tipo not in TIPOS:
        return resposta("Tipo inválido.", 400)

    if buscar_categoria(ctx.dono_id, perfil, tipo, nome):
        return resposta("Já existe uma categoria com esse nome.", 409)

    categoria = Categoria(
        usuario_id=ctx.dono_id,
        perfil=perfil,
        tipo=tipo,
        nome=nome
    )

    try:

        db.session.add(categoria)

        db.session.commit()

    except IntegrityError:

        db.session.rollback()

        return resposta("Já existe uma categoria com esse nome.", 409)

    return resposta(
        "Categoria criada.",
        201,
        id=categoria.id
    )


@bp.route("/api/categorias/<int:categoria_id>", methods=["PUT"])
@exige_permissao("categorias.alterar")
def renomear_categoria(ctx, categoria_id):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    categoria = Categoria.query.filter_by(
        id=categoria_id,
        usuario_id=ctx.dono_id
    ).first()

    if not categoria:
        return resposta("Categoria não encontrada.", 404)

    novo_nome = limpar_texto(dados.get("nome"))

    if novo_nome is None or not 1 <= len(novo_nome) <= 60:
        return resposta("Nome inválido (use de 1 a 60 caracteres).", 400)

    repetida = buscar_categoria(
        ctx.dono_id,
        categoria.perfil,
        categoria.tipo,
        novo_nome
    )

    if repetida and repetida.id != categoria.id:
        return resposta("Já existe uma categoria com esse nome.", 409)

    nome_antigo = categoria.nome

    try:

        # As movimentações antigas acompanham o novo nome
        Movimentacao.query.filter(
            filtro_empresa(ctx.dono_id),
            Movimentacao.perfil == categoria.perfil,
            Movimentacao.tipo == categoria.tipo,
            Movimentacao.categoria == nome_antigo
        ).update({"categoria": novo_nome})

        categoria.nome = novo_nome

        db.session.commit()

    except IntegrityError:

        db.session.rollback()

        return resposta("Já existe uma categoria com esse nome.", 409)

    return resposta("Categoria atualizada.")


@bp.route("/api/categorias/<int:categoria_id>", methods=["DELETE"])
@exige_permissao("categorias.alterar")
def excluir_categoria(ctx, categoria_id):

    categoria = Categoria.query.filter_by(
        id=categoria_id,
        usuario_id=ctx.dono_id
    ).first()

    if not categoria:
        return resposta("Categoria não encontrada.", 404)

    em_uso = Movimentacao.query.filter(
        filtro_empresa(ctx.dono_id),
        Movimentacao.perfil == categoria.perfil,
        Movimentacao.tipo == categoria.tipo,
        Movimentacao.categoria == categoria.nome
    ).count()

    if em_uso:
        return resposta(
            f"Categoria em uso por {em_uso} movimentação(ões). "
            "Altere ou exclua esses lançamentos primeiro.",
            409
        )

    db.session.delete(categoria)

    db.session.commit()

    return resposta("Categoria excluída.")
