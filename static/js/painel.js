/* =========================================================
   painel.js - coordena o sistema: abas, perfil e logout
   Precisa ser o ÚLTIMO script carregado em painel.html.
   ========================================================= */

(function () {
  "use strict";

  const { api, toast } = FC;

  FC.estado = { usuario: null, perfil: "pessoal" };

  // Cada aba: título e módulo que sabe carregar os próprios dados
  const ABAS = {
    painel: { titulo: "Painel", modulo: function () { return FC.dashboard; } },
    movimentacoes: { titulo: "Movimentações", modulo: function () { return FC.movimentacoes; } },
    fundos: { titulo: "Fundos", modulo: function () { return FC.fundos; } },
    categorias: { titulo: "Categorias", modulo: function () { return FC.categorias; } },
    relatorios: { titulo: "Relatórios", modulo: function () { return FC.relatorios; } }
  };

  let abaAtual = "painel";

  function abaDaUrl() {
    const nome = window.location.hash.replace("#", "");
    return ABAS[nome] ? nome : "painel";
  }

  async function mostrarAba(nome) {
    abaAtual = nome;

    document.querySelectorAll(".view").forEach(function (secao) {
      secao.hidden = secao.id !== "view-" + nome;
    });

    document.querySelectorAll(".menu-link").forEach(function (link) {
      const ativo = link.dataset.view === nome;

      link.classList.toggle("ativo", ativo);

      if (ativo) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });

    document.getElementById("titulo-pagina").textContent = ABAS[nome].titulo;
    document.title = ABAS[nome].titulo + " · FinControl";

    try {
      // As cores dos gráficos dependem da lista de categorias
      await FC.categorias.obter();

      await ABAS[nome].modulo().carregar();
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  // ---------- Perfil pessoal / empresarial ----------

  function definirPerfil(perfil) {
    FC.estado.perfil = perfil;

    document.body.dataset.perfil = perfil;

    document.querySelectorAll(".alternador-btn").forEach(function (botao) {
      botao.setAttribute("aria-pressed", String(botao.dataset.perfil === perfil));
    });

    document.getElementById("topo-sobre").textContent =
      perfil === "empresarial" ? "Perfil empresarial" : "Perfil pessoal";
  }

  async function trocarPerfil(perfil) {
    if (perfil === FC.estado.perfil) {
      return;
    }

    try {
      await api("/api/perfil", { metodo: "PUT", corpo: { perfil: perfil } });

      definirPerfil(perfil);
      FC.categorias.invalidar();

      toast(perfil === "empresarial" ? "Perfil empresarial ativado." : "Perfil pessoal ativado.");

      await mostrarAba(abaAtual);
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  // ---------- Sair ----------

  async function sair() {
    try {
      await api("/api/logout", { metodo: "POST" });
    } catch (falha) {
      // mesmo com erro, volta para o login
    }

    window.location.href = "/login";
  }

  // ---------- Início ----------

  async function iniciar() {
    try {
      const eu = await api("/api/me");

      FC.estado.usuario = eu;

      document.getElementById("usuario-nome").textContent = eu.nome;
      document.getElementById("usuario-email").textContent = eu.email;
      document.getElementById("avatar").textContent = eu.nome.trim().charAt(0).toUpperCase();

      // "Olá, Guilherme!" em cima do nome (e no topo da página, no celular)
      const saudacao = "Olá, " + FC.primeiroNome(eu.nome) + "!";

      document.getElementById("usuario-saudacao").textContent = saudacao;
      document.getElementById("topo-saudacao").textContent = saudacao;

      definirPerfil(eu.perfil);

      // Etapa 2: o link de Funcionários só aparece para o
      // proprietário ou para um gerente com "acessos.gerenciar".
      // A tela /funcionarios confere de novo no servidor.
      const podeVerFuncionarios = eu.papel === "proprietario" ||
        (eu.permissoes || []).indexOf("acessos.gerenciar") !== -1;
      const linkFuncionarios = document.getElementById("menu-funcionarios");
      if (linkFuncionarios && !podeVerFuncionarios) {
        linkFuncionarios.hidden = true;
      }
    } catch (falha) {
      toast(falha.message, "erro");
      return;
    }

    FC.categorias.iniciar();
    FC.movimentacoes.iniciar();
    FC.fundos.iniciar();
    FC.dashboard.iniciar();
    FC.relatorios.iniciar();

    document.querySelectorAll(".alternador-btn").forEach(function (botao) {
      botao.addEventListener("click", function () { trocarPerfil(botao.dataset.perfil); });
    });

    document.querySelectorAll(".js-sair").forEach(function (botao) {
      botao.addEventListener("click", sair);
    });

    document.getElementById("btn-nova").addEventListener("click", function () {
      if (window.location.hash !== "#movimentacoes") {
        window.location.hash = "#movimentacoes";
      }
      FC.movimentacoes.focarNovo();
    });

    window.addEventListener("hashchange", function () {
      mostrarAba(abaDaUrl());
    });

    await mostrarAba(abaDaUrl());
  }

  iniciar();
})();