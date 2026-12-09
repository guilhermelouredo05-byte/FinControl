"""Painel: resumo do mês.

Etapa 2: os totais são da empresa (dono_id). Funcionário sem
"ver todas" vê só os próprios lançamentos no resumo.
"""

from datetime import date

from flask import Blueprint, jsonify

from app.models.movimentacao import Movimentacao
from app.services.comum import ler_inteiro_query
from app.services.financeiro import (
    filtro_empresa, intervalo_do_periodo, movimentacao_para_dict,
    percentual, reais, totais_do_periodo, totais_por_categoria
)
from app.services.permissoes import exige_permissao


bp = Blueprint("dashboard", __name__)


# ==========================================
# RESUMO DO PAINEL (DASHBOARD)
# ==========================================

@bp.route("/api/resumo", methods=["GET"])
@exige_permissao("painel.ver")
def resumo(ctx):

    perfil = ctx.perfil

    autor_id = None if ctx.ve_tudo else ctx.usuario.id

    hoje = date.today()

    ano = ler_inteiro_query("ano", 2000, 2100) or hoje.year
    mes = ler_inteiro_query("mes", 1, 12) or hoje.month

    inicio, fim = intervalo_do_periodo(ano, mes)

    geral = totais_do_periodo(ctx.dono_id, perfil, autor_id=autor_id)
    do_mes = totais_do_periodo(
        ctx.dono_id, perfil, inicio, fim, autor_id=autor_id
    )

    resultado = do_mes["receita"] - do_mes["despesa"]

    consulta_ultimas = Movimentacao.query.filter(
        filtro_empresa(ctx.dono_id),
        Movimentacao.perfil == perfil
    )

    if autor_id is not None:
        consulta_ultimas = consulta_ultimas.filter(
            Movimentacao.usuario_id == autor_id
        )

    ultimas = consulta_ultimas.order_by(
        Movimentacao.data.desc(),
        Movimentacao.id.desc()
    ).limit(6).all()

    return jsonify({
        "perfil": perfil,
        "periodo": {"mes": mes, "ano": ano},
        "saldo_total": reais(geral["receita"] - geral["despesa"]),
        "mes": {
            "receitas": reais(do_mes["receita"]),
            "despesas": reais(do_mes["despesa"]),
            "resultado": reais(resultado),
            "percentual": percentual(resultado, do_mes["receita"])
        },
        "despesas_por_categoria": totais_por_categoria(
            ctx.dono_id, perfil, "despesa", inicio, fim, autor_id=autor_id
        ),
        "ultimas": [movimentacao_para_dict(i) for i in ultimas]
    })
