"""Papéis e permissões: quem pode ver e alterar o quê.

Papéis
  proprietario  dono dos dados: pode tudo e ninguém altera as permissões dele.
  gerente       começa com um conjunto padrão de permissões. O proprietário
                pode dar a ele também o poder "acessos.gerenciar" (escolher o
                que os funcionários podem ver e alterar) e pode tirá-lo.
  funcionario   só tem o que o proprietário (ou um gerente autorizado) liberar.

IMPORTANTE: tudo é conferido AQUI, no servidor, em cada pedido. Esconder um
botão na tela é só para ficar bonito; quem manda de verdade é este arquivo.
"""

from functools import wraps

from flask import session

from app.extensions import db
from app.models.membro import Membro, PermissaoMembro
from app.services.comum import ErroValidacao, resposta
from app.services.seguranca import perfil_ativo, usuario_da_sessao


PAPEIS = ("proprietario", "gerente", "funcionario")

ROTULOS_PAPEL = {
    "proprietario": "Proprietário",
    "gerente": "Gerente",
    "funcionario": "Funcionário"
}

# Poder de escolher o que os funcionários podem ver e alterar
CHAVE_GERENCIAR_ACESSOS = "acessos.gerenciar"

# (nome do grupo, ((chave, descrição), ...))
GRUPOS_DE_PERMISSOES = (
    ("Painel", (
        ("painel.ver", "Ver o Painel (totais do mês)"),
    )),
    ("Movimentações", (
        ("movimentacoes.ver", "Ver as movimentações que ele mesmo lançou"),
        ("movimentacoes.ver_todas", "Ver as movimentações de todos"),
        ("movimentacoes.criar", "Lançar receitas e despesas"),
        ("movimentacoes.editar", "Editar movimentações"),
        ("movimentacoes.excluir", "Excluir movimentações"),
        ("movimentacoes.exportar", "Exportar para CSV"),
    )),
    ("Fundos", (
        ("fundos.ver", "Ver os fundos"),
        ("fundos.alterar", "Criar fundos, guardar valor e apagar"),
    )),
    ("Categorias", (
        ("categorias.alterar", "Criar, renomear e excluir categorias"),
    )),
    ("Relatórios", (
        ("relatorios.ver", "Ver os relatórios"),
    )),
    ("Acessos (só para gerente)", (
        (CHAVE_GERENCIAR_ACESSOS,
         "Escolher o que os funcionários podem ver e alterar"),
    )),
)

CHAVES = {
    chave: descricao
    for _, itens in GRUPOS_DE_PERMISSOES
    for chave, descricao in itens
}

# Marcar a permissão da esquerda exige também as da direita
EXIGE = {
    "movimentacoes.ver_todas": ("movimentacoes.ver",),
    "movimentacoes.criar": ("movimentacoes.ver",),
    "movimentacoes.editar": ("movimentacoes.ver",),
    "movimentacoes.excluir": ("movimentacoes.ver",),
    "movimentacoes.exportar": ("movimentacoes.ver",),
    "fundos.alterar": ("fundos.ver",),
}

# O que cada papel recebe quando a pessoa é adicionada
PERMISSOES_PADRAO = {
    "gerente": frozenset({
        "painel.ver", "movimentacoes.ver", "movimentacoes.ver_todas",
        "movimentacoes.criar", "movimentacoes.editar",
        "movimentacoes.exportar", "fundos.ver", "relatorios.ver"
    }),
    "funcionario": frozenset({
        "movimentacoes.ver", "movimentacoes.criar"
    }),
}


def catalogo_para_api():

    """O catálogo de permissões em formato de lista, para a tela."""

    return [
        {
            "grupo": grupo,
            "itens": [
                {"chave": chave, "descricao": descricao}
                for chave, descricao in itens
            ]
        }
        for grupo, itens in GRUPOS_DE_PERMISSOES
    ]


def normalizar_permissoes(chaves, papel):

    """Confere a lista pedida e acrescenta o que cada permissão exige."""

    if not isinstance(chaves, (list, tuple, set, frozenset)):
        raise ErroValidacao("Permissões inválidas.")

    resultado = set()

    for chave in chaves:

        if not isinstance(chave, str) or chave not in CHAVES:
            raise ErroValidacao("Permissão desconhecida.")

        resultado.add(chave)

    if CHAVE_GERENCIAR_ACESSOS in resultado and papel != "gerente":
        raise ErroValidacao(
            "Só um gerente pode ter o poder de gerenciar acessos."
        )

    for chave in list(resultado):
        resultado.update(EXIGE.get(chave, ()))

    return resultado


def definir_permissoes(membro, chaves):

    """Deixa o membro com exatamente estas permissões (já normalizadas)."""

    atuais = {p.chave: p for p in membro.permissoes}

    for chave, linha in atuais.items():

        if chave not in chaves:
            membro.permissoes.remove(linha)

    for chave in sorted(set(chaves) - set(atuais)):
        membro.permissoes.append(PermissaoMembro(chave=chave))


def criar_membro(usuario_id, dono_id, papel):

    """Cria o vínculo da pessoa com a empresa, já com as permissões padrão."""

    membro = Membro(
        usuario_id=usuario_id,
        dono_id=dono_id,
        papel=papel
    )

    if papel != "proprietario":
        definir_permissoes(membro, PERMISSOES_PADRAO[papel])

    db.session.add(membro)

    return membro


class Contexto:

    """Quem está acessando e de quem são os dados que ele enxerga."""

    def __init__(self, usuario, membro):

        self.usuario = usuario
        self.membro = membro
        self.papel = membro.papel
        self.dono_id = membro.dono_id
        self.permissoes = frozenset(membro.chaves)

    @property
    def eh_proprietario(self):

        return self.papel == "proprietario"

    @property
    def perfil(self):

        # Só o proprietário tem o perfil pessoal (privado dele).
        # Gerentes e funcionários sempre trabalham no caixa da empresa.
        if self.eh_proprietario:
            return perfil_ativo(self.usuario)

        return "empresarial"

    def pode(self, chave):

        return self.eh_proprietario or chave in self.permissoes

    def pode_ver_perfil(self, perfil):

        # O perfil pessoal é privado: só o proprietário enxerga
        return self.eh_proprietario or perfil == "empresarial"

    @property
    def ve_tudo(self):

        return self.pode("movimentacoes.ver_todas")


def contexto_do_usuario(usuario):

    """None quando a pessoa ainda não foi adicionada pelo proprietário."""

    membro = usuario.membro

    if membro is None:
        return None

    return Contexto(usuario, membro)


def exige_permissao(*chaves):

    """Rota que exige login, acesso liberado e TODAS as permissões listadas.

    A função da rota recebe o contexto (ctx) no lugar do usuário.
    """

    def decorador(funcao):

        @wraps(funcao)
        def verificar(*args, **kwargs):

            if not session.get("usuario_id"):
                return resposta("Autenticação necessária.", 401)

            usuario = usuario_da_sessao()

            if not usuario:
                return resposta("Sessão inválida.", 401)

            ctx = contexto_do_usuario(usuario)

            if ctx is None:
                return resposta(
                    "Seu acesso ainda não foi liberado pelo proprietário.",
                    403,
                    aguardando=True
                )

            for chave in chaves:

                if not ctx.pode(chave):
                    return resposta(
                        "Você não tem permissão para fazer isso.",
                        403
                    )

            return funcao(ctx, *args, **kwargs)

        return verificar

    return decorador


# Qualquer pessoa já adicionada à empresa (sem pedir uma permissão específica)
exige_acesso = exige_permissao()


def somente_proprietario(funcao):

    @exige_acesso
    @wraps(funcao)
    def verificar(ctx, *args, **kwargs):

        if not ctx.eh_proprietario:
            return resposta("Só o proprietário pode fazer isso.", 403)

        return funcao(ctx, *args, **kwargs)

    return verificar
