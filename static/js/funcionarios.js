/* =========================================================
   funcionarios.js - painel de funcionários (Etapa 2)
   Adicionar por e-mail, mudar papel e permissões, remover.
   Quem manda de verdade é o servidor; a tela só mostra botões
   para quem tem permissão (veja /api/me e /api/funcionarios).
   ========================================================= */

(function () {
  "use strict";

  const { api, h, toast, mostrarErro, limparErro, ocupado, primeiroNome } = FC;

  let eu = null;
  let catalogo = null;
  let membros = [];
  let membroEditado = null;

  const CHAVE_GERENCIAR = "acessos.gerenciar";

  function souProprietario() {
    return eu && eu.papel === "proprietario";
  }

  function possoGerenciar() {
    return souProprietario() ||
      (eu && (eu.permissoes || []).indexOf(CHAVE_GERENCIAR) !== -1);
  }

  // ---------- Lista de membros ----------

  function rotuloPermissoes(membro) {
    if (membro.papel === "proprietario") {
      return "Todas (proprietário)";
    }
    if (!membro.permissoes.length) {
      return "Nenhuma";
    }
    return membro.permissoes.join(", ");
  }

  function desenharLista() {
    const corpo = document.getElementById("func-lista");
    corpo.replaceChildren();

    const vazio = document.getElementById("func-vazio");
    vazio.hidden = membros.length > 1;

    membros.forEach(function (membro) {
      const ehEu = eu && membro.usuario_id === eu.id;
      const ehProprietario = membro.papel === "proprietario";

      const acoes = [];

      if (!ehProprietario && possoGerenciar() &&
          (souProprietario() || membro.papel === "funcionario")) {
        acoes.push(h(
          "button",
          {
            type: "button",
            class: "btn btn-contorno btn-pequeno",
            onclick: function () { abrirPermissoes(membro); }
          },
          "Permissões"
        ));
      }

      if (!ehProprietario && souProprietario()) {
        acoes.push(h(
          "button",
          {
            type: "button",
            class: "btn btn-contorno btn-pequeno",
            onclick: function () { trocarPapel(membro); }
          },
          membro.papel === "gerente" ? "Virar funcionário" : "Virar gerente"
        ));
        acoes.push(h(
          "button",
          {
            type: "button",
            class: "btn btn-perigo btn-pequeno",
            onclick: function () { remover(membro); }
          },
          "Remover"
        ));
      }

      corpo.append(h(
        "tr",
        {},
        h("td", {}, membro.nome + (ehEu ? " (você)" : "")),
        h("td", {}, membro.email),
        h("td", {}, membro.rotulo_papel),
        h("td", {}, rotuloPermissoes(membro)),
        h("td", { class: "direita" }, acoes)
      ));
    });
  }

  async function carregar() {
    const dados = await api("/api/funcionarios");
    membros = dados.membros || [];
    desenharLista();
  }

  // ---------- Adicionar ----------

  async function adicionar(evento) {
    evento.preventDefault();

    const erro = document.getElementById("func-erro");
    limparErro(erro);

    const email = document.getElementById("func-email").value.trim();
    const papel = document.getElementById("func-papel").value;
    const botao = document.getElementById("func-adicionar");

    if (!email) {
      mostrarErro(erro, "Informe o e-mail da pessoa.");
      return;
    }

    ocupado(botao, true, "Adicionando…");

    try {
      await api("/api/funcionarios", {
        metodo: "POST",
        corpo: { email: email, papel: papel }
      });
      document.getElementById("func-email").value = "";
      toast("Pessoa adicionada.");
      await carregar();
    } catch (falha) {
      mostrarErro(erro, falha.message);
    } finally {
      ocupado(botao, false);
    }
  }

  // ---------- Papel ----------

  async function trocarPapel(membro) {
    const novoPapel = membro.papel === "gerente" ? "funcionario" : "gerente";

    try {
      await api("/api/funcionarios/" + membro.id + "/papel", {
        metodo: "PUT",
        corpo: { papel: novoPapel }
      });
      toast("Papel alterado. As permissões voltaram ao padrão do novo papel.");
      await carregar();
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  // ---------- Remover ----------

  async function remover(membro) {
    if (!window.confirm("Remover " + membro.nome + " da empresa? Ela volta a ter acesso só aos próprios dados.")) {
      return;
    }

    try {
      await api("/api/funcionarios/" + membro.id, { metodo: "DELETE" });
      toast("Pessoa removida.");
      await carregar();
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  // ---------- Permissões ----------

  function abrirPermissoes(membro) {
    membroEditado = membro;

    document.getElementById("func-perm-titulo").textContent =
      "Permissões de " + membro.nome;
    document.getElementById("func-perm-quem").textContent =
      membro.email + " · " + membro.rotulo_papel;

    const lista = document.getElementById("func-perm-lista");
    lista.replaceChildren();

    catalogo.forEach(function (grupo) {
      const itens = grupo.itens.map(function (item) {
        const soParaGerente = item.chave === CHAVE_GERENCIAR;
        const desativado = soParaGerente && membro.papel !== "gerente";

        return h(
          "label",
          { class: "campo" },
          h("input", {
            type: "checkbox",
            value: item.chave,
            checked: membro.permissoes.indexOf(item.chave) !== -1,
            disabled: desativado
          }),
          h("span", {}, item.descricao + (desativado ? " (só para gerente)" : ""))
        );
      });

      lista.append(h(
        "div",
        {},
        h("h3", {}, grupo.grupo),
        itens
      ));
    });

    limparErro(document.getElementById("func-perm-erro"));
    document.getElementById("func-caixa-permissoes").hidden = false;
    document.getElementById("func-caixa-permissoes").scrollIntoView();
  }

  function fecharPermissoes() {
    membroEditado = null;
    document.getElementById("func-caixa-permissoes").hidden = true;
  }

  async function salvarPermissoes() {
    if (!membroEditado) {
      return;
    }

    const erro = document.getElementById("func-perm-erro");
    limparErro(erro);

    const chaves = Array.prototype.map.call(
      document.querySelectorAll("#func-perm-lista input[type=checkbox]:checked"),
      function (caixa) { return caixa.value; }
    );

    const botao = document.getElementById("func-perm-salvar");
    ocupado(botao, true, "Salvando…");

    try {
      await api("/api/funcionarios/" + membroEditado.id + "/permissoes", {
        metodo: "PUT",
        corpo: { permissoes: chaves }
      });
      toast("Permissões alteradas.");
      fecharPermissoes();
      await carregar();
    } catch (falha) {
      mostrarErro(erro, falha.message);
    } finally {
      ocupado(botao, false);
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
      eu = await api("/api/me");

      document.getElementById("usuario-nome").textContent = eu.nome;
      document.getElementById("usuario-email").textContent = eu.email;
      document.getElementById("avatar").textContent = eu.nome.trim().charAt(0).toUpperCase();

      const saudacao = "Olá, " + primeiroNome(eu.nome) + "!";
      document.getElementById("usuario-saudacao").textContent = saudacao;
      document.getElementById("topo-saudacao").textContent = saudacao;
    } catch (falha) {
      toast(falha.message, "erro");
      return;
    }

    if (!possoGerenciar()) {
      document.getElementById("func-sem-acesso").hidden = false;
      return;
    }

    document.getElementById("view-funcionarios").hidden = false;
    document.getElementById("func-caixa-adicionar").hidden = !souProprietario();

    try {
      const dados = await api("/api/funcionarios/permissoes");
      catalogo = dados.catalogo;
      await carregar();
    } catch (falha) {
      toast(falha.message, "erro");
      return;
    }

    document.getElementById("func-form").addEventListener("submit", adicionar);
    document.getElementById("func-perm-salvar").addEventListener("click", salvarPermissoes);
    document.getElementById("func-perm-cancelar").addEventListener("click", fecharPermissoes);

    document.querySelectorAll(".js-sair").forEach(function (botao) {
      botao.addEventListener("click", sair);
    });
  }

  iniciar();
})();
