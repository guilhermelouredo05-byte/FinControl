"""Relatórios: gráfico mensal, totais por categoria e histórico.

Etapa 2: os relatórios são da empresa (dono_id) e exigem a
permissão "relatorios.ver".
"""

from datetime import date

from flask import Blueprint, jsonify
from sqlalchemy import extract, func

from app.extensions import db
from app.models.movimentacao import Movimentacao
from app.services.comum import ler_inteiro_query
from app.services.financeiro import (
    filtro_empresa, intervalo_do_periodo, percentual, reais,
    totais_do_periodo, totais_por_categoria
)
from app.services.permissoes import exige_permissao


bp = Blueprint("relatorios", __name__)


# ==========================================
# RELATÓRIOS
# ==========================================

@bp.route("/api/relatorios", methods=["GET"])
@exige_permissao("relatorios.ver")
def relatorios(ctx):

    perfil = ctx.perfil

    hoje = date.today()

    ano = ler_inteiro_query("ano", 2000, 2100) or hoje.year
    mes = ler_inteiro_query("mes", 1, 12)

    # Histórico mês a mês do ano escolhido
    inicio_ano, fim_ano = intervalo_do_periodo(ano, None)

    linhas = db.session.query(
        extract("month", Movimentacao.data),
        Movimentacao.tipo,
        func.sum(Movimentacao.valor_centavos)
    ).filter(
        filtro_empresa(ctx.dono_id),
        Movimentacao.perfil == perfil,
        Movimentacao.data >= inicio_ano,
        Movimentacao.data < fim_ano
    ).group_by(
        extract("month", Movimentacao.data),
        Movimentacao.tipo
    ).all()

    meses = {
        n: {"receita": 0, "despesa": 0}
        for n in range(1, 13)
    }

    for numero_mes, tipo, total in linhas:
        meses[int(numero_mes)][tipo] = int(total or 0)

    mensal = [
        {
            "mes": n,
            "receitas": reais(v["receita"]),
            "despesas": reais(v["despesa"]),
            "resultado": reais(v["receita"] - v["despesa"])
        }
        for n, v in meses.items()
    ]

    # Totais e categorias do período escolhido (ano inteiro ou um mês)
    inicio, fim = intervalo_do_periodo(ano, mes)

    periodo = totais_do_periodo(ctx.dono_id, perfil, inicio, fim)

    resultado = periodo["receita"] - periodo["despesa"]

    anos = {
        int(a) for (a,) in db.session.query(
            extract("year", Movimentacao.data)
        ).filter(
            filtro_empresa(ctx.dono_id),
            Movimentacao.perfil == perfil
        ).distinct()
    }

    anos.add(hoje.year)
    anos.add(ano)

    return jsonify({
        "perfil": perfil,
        "ano": ano,
        "mes": mes,
        "anos_disponiveis": sorted(anos, reverse=True),
        "periodo": {
            "receitas": reais(periodo["receita"]),
            "despesas": reais(periodo["despesa"]),
            "resultado": reais(resultado),
            "percentual": percentual(resultado, periodo["receita"])
        },
        "mensal": mensal,
        "despesas_por_categoria": totais_por_categoria(
            ctx.dono_id, perfil, "despesa", inicio, fim
        ),
        "receitas_por_categoria": totais_por_categoria(
            ctx.dono_id, perfil, "receita", inicio, fim
        )
    })
