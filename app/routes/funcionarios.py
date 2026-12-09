"""Painel de funcionários (Etapa 2): o proprietário adiciona
pessoas por e-mail, vê os membros, muda papéis e permissões.

Regras (conferidas no servidor, em app/services/permissoes.py):
- Só o proprietário adiciona, muda papel e remove.
- Gerenciar permissões: o proprietário, ou um gerente com o poder
  "acessos.gerenciar" — e o gerente só mexe nas permissões de
  funcionários, nunca de gerentes nem do proprietário.
- A pessoa adicionada precisa já ter uma conta no FinControl:
  o convite por e-mail ainda não existe (ver RELATORIO.md), então
  quem não tem conta recebe 404 com a orientação.
- Remover alguém devolve a ela o vínculo de proprietária de si
  mesma, para não perder o acesso aos próprios dados.
"""

from flask import Blueprint, jsonify

from app.extensions import db
from app.models.membro import Membro
from app.models.usuario import Usuario
from app.services.comum import obter_json, resposta, validar_email
from app.services.permissoes import (
    CHAVE_GERENCIAR_ACESSOS, CHAVES, PERMISSOES_PADRAO, ROTULOS_PAPEL,
    catalogo_para_api, criar_membro,
    definir_permissoes, exige_acesso, normalizar_permissoes,
    somente_proprietario
)


bp = Blueprint("funcionarios", __name__)


def membro_para_dict(membro):

    usuario = membro.usuario

    return {
        "id": membro.id,
        "usuario_id": membro.usuario_id,
        "nome": usuario.nome if usuario else None,
        "email": usuario.email if usuario else None,
        "papel": membro.papel,
        "rotulo_papel": ROTULOS_PAPEL.get(membro.papel, membro.papel),
        "permissoes": sorted(membro.chaves),
        "dono_id": membro.dono_id,
        "criado_em": membro.criado_em.isoformat() if membro.criado_em else None
    }


def _buscar_membro(ctx, membro_id):

    return Membro.query.filter_by(
        id=membro_id,
        dono_id=ctx.dono_id
    ).first()


# ==========================================
# LISTAR MEMBROS E CATÁLOGO DE PERMISSÕES
# ==========================================

@bp.route("/api/funcionarios", methods=["GET"])
@exige_acesso
def listar_funcionarios(ctx):

    if not ctx.eh_proprietario and not ctx.pode(CHAVE_GERENCIAR_ACESSOS):
        return resposta(
            "Você não tem permissão para ver os funcionários.",
            403
        )

    membros = Membro.query.filter_by(
        dono_id=ctx.dono_id
    ).order_by(Membro.id).all()

    return jsonify({
        "papel": ctx.papel,
        "permissoes": sorted(ctx.permissoes),
        "membros": [membro_para_dict(m) for m in membros]
    })


@bp.route("/api/funcionarios/permissoes", methods=["GET"])
@exige_acesso
def catalogo_permissoes(ctx):

    return jsonify({
        "catalogo": catalogo_para_api(),
        "papeis": ROTULOS_PAPEL,
        "padrao": {
            papel: sorted(chaves)
            for papel, chaves in PERMISSOES_PADRAO.items()
        },
        "chaves": sorted(CHAVES)
    })


# ==========================================
# ADICIONAR PESSOA POR E-MAIL
# ==========================================

@bp.route("/api/funcionarios", methods=["POST"])
@somente_proprietario
def adicionar_funcionario(ctx):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    email = dados.get("email")
    papel = dados.get("papel")
    chaves = dados.get("permissoes")

    if not isinstance(email, str) or not validar_email(email.strip().lower()):
        return resposta("E-mail inválido.", 400)

    if papel not in ("gerente", "funcionario"):
        return resposta(
            "Papel inválido: use gerente ou funcionario.",
            400
        )

    email = email.strip().lower()

    usuario = Usuario.query.filter_by(email=email).first()

    if not usuario:
        return resposta(
            "Não encontramos uma conta com esse e-mail. Peça para a "
            "pessoa criar uma conta no FinControl primeiro e tente "
            "de novo.",
            404
        )

    if usuario.id == ctx.usuario.id:
        return resposta("Você já é o proprietário.", 400)

    membro = usuario.membro

    if membro is not None and membro.dono_id == ctx.dono_id:
        return resposta(
            "Essa pessoa já faz parte da sua empresa.",
            409
        )

    if membro is not None and membro.dono_id != usuario.id:
        return resposta(
            "Essa pessoa já faz parte de outra empresa.",
            409
        )

    if chaves is None:
        chaves_normais = set(PERMISSOES_PADRAO[papel])
    else:
        try:
            chaves_normais = normalizar_permissoes(chaves, papel)
        except Exception as erro:
            return resposta(str(erro), 400)

    if membro is None:
        membro = criar_membro(usuario.id, ctx.dono_id, papel)
    else:
        # Era proprietária de si mesma: vira membro da empresa
        membro.dono_id = ctx.dono_id
        membro.papel = papel

    definir_permissoes(membro, chaves_normais)

    db.session.commit()

    return resposta(
        "Pessoa adicionada.",
        201,
        membro=membro_para_dict(membro)
    )


# ==========================================
# MUDAR PAPEL
# ==========================================

@bp.route("/api/funcionarios/<int:membro_id>/papel", methods=["PUT"])
@somente_proprietario
def mudar_papel(ctx, membro_id):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    papel = dados.get("papel")

    if papel not in ("gerente", "funcionario"):
        return resposta(
            "Papel inválido: use gerente ou funcionario.",
            400
        )

    membro = _buscar_membro(ctx, membro_id)

    if not membro:
        return resposta("Membro não encontrado.", 404)

    if membro.papel == "proprietario":
        return resposta(
            "O papel do proprietário não pode ser mudado.",
            403
        )

    membro.papel = papel

    # Novo papel, permissões padrão do novo papel
    definir_permissoes(membro, set(PERMISSOES_PADRAO[papel]))

    db.session.commit()

    return resposta(
        "Papel alterado.",
        membro=membro_para_dict(membro)
    )


# ==========================================
# MUDAR PERMISSÕES
# ==========================================

@bp.route("/api/funcionarios/<int:membro_id>/permissoes", methods=["PUT"])
@exige_acesso
def mudar_permissoes(ctx, membro_id):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    membro = _buscar_membro(ctx, membro_id)

    if not membro:
        return resposta("Membro não encontrado.", 404)

    if membro.papel == "proprietario":
        return resposta(
            "As permissões do proprietário não podem ser mudadas: "
            "ele pode tudo.",
            403
        )

    # Gerente com "acessos.gerenciar" só mexe em funcionário
    if not ctx.eh_proprietario:
        if not ctx.pode(CHAVE_GERENCIAR_ACESSOS):
            return resposta(
                "Você não tem permissão para fazer isso.",
                403
            )
        if membro.papel != "funcionario":
            return resposta(
                "Um gerente só pode mudar as permissões de funcionários.",
                403
            )

    try:
        chaves = normalizar_permissoes(dados.get("permissoes"), membro.papel)
    except Exception as erro:
        return resposta(str(erro), 400)

    definir_permissoes(membro, chaves)

    db.session.commit()

    return resposta(
        "Permissões alteradas.",
        membro=membro_para_dict(membro)
    )


# ==========================================
# REMOVER PESSOA
# ==========================================

@bp.route("/api/funcionarios/<int:membro_id>", methods=["DELETE"])
@somente_proprietario
def remover_funcionario(ctx, membro_id):

    membro = _buscar_membro(ctx, membro_id)

    if not membro:
        return resposta("Membro não encontrado.", 404)

    if membro.papel == "proprietario":
        return resposta(
            "O proprietário não pode ser removido.",
            403
        )

    # A pessoa volta a ser proprietária de si mesma
    membro.dono_id = membro.usuario_id
    membro.papel = "proprietario"

    definir_permissoes(membro, set())

    db.session.commit()

    return resposta(
        "Pessoa removida. Ela voltou a ter acesso só aos próprios dados.",
        membro=membro_para_dict(membro)
    )
