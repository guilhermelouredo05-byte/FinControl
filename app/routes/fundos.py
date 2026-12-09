"""Fundos (dinheiro guardado): criar, guardar valor e apagar.

Etapa 2: os fundos são da empresa (dono_id). Ver exige
"fundos.ver"; criar, guardar e apagar exigem "fundos.alterar".
"""

from flask import Blueprint, current_app, jsonify
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.fundo import DepositoFundo, Fundo
from app.services.comum import ler_data, LIMITE_VALOR_CENTAVOS, limpar_texto, obter_json, resposta
from app.services.financeiro import converter_valor, reais
from app.services.permissoes import exige_permissao


bp = Blueprint("fundos", __name__)


def fundo_do_usuario(usuario_id, fundo_id):

    # Sempre filtra pelo dono: ninguém mexe no fundo de outra pessoa
    return Fundo.query.filter_by(
        id=fundo_id,
        usuario_id=usuario_id
    ).first()


def buscar_fundo_por_nome(usuario_id, perfil, nome):

    """Procura o fundo ignorando maiúsculas e minúsculas."""

    alvo = nome.casefold()

    fundos = Fundo.query.filter_by(
        usuario_id=usuario_id,
        perfil=perfil
    ).all()

    for fundo in fundos:

        if fundo.nome.casefold() == alvo:
            return fundo

    return None


def total_do_fundo(fundo_id):

    soma = db.session.query(
        func.sum(DepositoFundo.valor_centavos)
    ).filter(
        DepositoFundo.fundo_id == fundo_id
    ).scalar()

    return int(soma or 0)


# ==========================================
# FUNDOS (DINHEIRO GUARDADO)
# ==========================================

@bp.route("/api/fundos", methods=["GET"])
@exige_permissao("fundos.ver")
def listar_fundos(ctx):

    perfil = ctx.perfil

    fundos = Fundo.query.filter_by(
        usuario_id=ctx.dono_id,
        perfil=perfil
    ).order_by(Fundo.id).all()

    somas = {}

    if fundos:

        linhas = db.session.query(
            DepositoFundo.fundo_id,
            func.sum(DepositoFundo.valor_centavos),
            func.count(DepositoFundo.id)
        ).filter(
            DepositoFundo.fundo_id.in_([f.id for f in fundos])
        ).group_by(
            DepositoFundo.fundo_id
        ).all()

        for fundo_id, soma, quantidade in linhas:
            somas[fundo_id] = (int(soma or 0), quantidade)

    itens = []
    total_geral = 0

    for fundo in fundos:

        total, quantidade = somas.get(fundo.id, (0, 0))

        total_geral += total

        recentes = DepositoFundo.query.filter_by(
            fundo_id=fundo.id
        ).order_by(
            DepositoFundo.data.desc(),
            DepositoFundo.id.desc()
        ).limit(current_app.config["DEPOSITOS_POR_FUNDO_NA_LISTA"]).all()

        itens.append({
            "id": fundo.id,
            "nome": fundo.nome,
            "total": reais(total),
            "quantidade": quantidade,
            "limitado": quantidade > len(recentes),
            "depositos": [
                {
                    "id": d.id,
                    "valor": reais(d.valor_centavos),
                    "data": d.data.isoformat()
                }
                for d in recentes
            ]
        })

    return jsonify({
        "total_guardado": reais(total_geral),
        "itens": itens
    })


@bp.route("/api/fundos", methods=["POST"])
@exige_permissao("fundos.alterar")
def criar_fundo(ctx):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    perfil = ctx.perfil

    nome = limpar_texto(dados.get("nome"))

    if nome is None or not 1 <= len(nome) <= 60:
        return resposta("Nome inválido (use de 1 a 60 caracteres).", 400)

    if buscar_fundo_por_nome(ctx.dono_id, perfil, nome):
        return resposta("Já existe um fundo com esse nome.", 409)

    quantidade = Fundo.query.filter_by(
        usuario_id=ctx.dono_id,
        perfil=perfil
    ).count()

    if quantidade >= current_app.config["MAX_FUNDOS_POR_PERFIL"]:
        return resposta(
            f"Limite de {current_app.config['MAX_FUNDOS_POR_PERFIL']} fundos atingido.",
            400
        )

    fundo = Fundo(
        usuario_id=ctx.dono_id,
        perfil=perfil,
        nome=nome
    )

    try:

        db.session.add(fundo)

        db.session.commit()

    except IntegrityError:

        db.session.rollback()

        return resposta("Já existe um fundo com esse nome.", 409)

    return resposta(
        "Fundo criado.",
        201,
        id=fundo.id
    )


@bp.route("/api/fundos/<int:fundo_id>", methods=["DELETE"])
@exige_permissao("fundos.alterar")
def apagar_fundo(ctx, fundo_id):

    fundo = fundo_do_usuario(ctx.dono_id, fundo_id)

    if not fundo:
        return resposta("Fundo não encontrado.", 404)

    # Os depósitos do fundo são apagados junto (cascade)
    db.session.delete(fundo)

    db.session.commit()

    return resposta("Fundo apagado.")


@bp.route("/api/fundos/<int:fundo_id>/depositos", methods=["POST"])
@exige_permissao("fundos.alterar")
def guardar_valor(ctx, fundo_id):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    fundo = fundo_do_usuario(ctx.dono_id, fundo_id)

    if not fundo:
        return resposta("Fundo não encontrado.", 404)

    valor_centavos = converter_valor(dados.get("valor"))

    if valor_centavos is None:
        return resposta("Valor financeiro inválido.", 400)

    data = ler_data(dados.get("data"))

    novo_total = total_do_fundo(fundo.id) + valor_centavos

    if novo_total > LIMITE_VALOR_CENTAVOS:
        return resposta(
            "O total do fundo passaria do limite permitido.",
            400
        )

    deposito = DepositoFundo(
        fundo_id=fundo.id,
        valor_centavos=valor_centavos,
        data=data
    )

    db.session.add(deposito)

    db.session.commit()

    return resposta(
        "Valor guardado.",
        201,
        id=deposito.id,
        total=reais(novo_total)
    )


@bp.route(
    "/api/fundos/<int:fundo_id>/depositos/<int:deposito_id>",
    methods=["DELETE"]
)
@exige_permissao("fundos.alterar")
def apagar_deposito(ctx, fundo_id, deposito_id):

    fundo = fundo_do_usuario(ctx.dono_id, fundo_id)

    if not fundo:
        return resposta("Fundo não encontrado.", 404)

    deposito = DepositoFundo.query.filter_by(
        id=deposito_id,
        fundo_id=fundo.id
    ).first()

    if not deposito:
        return resposta("Depósito não encontrado.", 404)

    db.session.delete(deposito)

    db.session.commit()

    return resposta("Depósito apagado.")
