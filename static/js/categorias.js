/* =========================================================
   categorias.js - criar, renomear e excluir categorias
   ========================================================= */

(function () {
  "use strict";

  const { api, h, toast, mostrarErro, limparErro } = FC;

  let cache = null; // lista de categorias já carregada
  let categoriaEditada = null; // categoria aberta na janela "Renomear"

  const dialogo = document.getElementById("dlg-renomear");
  const campoNome = document.getElementById("dlg-nome");
  const erroDialogo = document.getElementById("dlg-erro");

  // Outros arquivos pedem a lista por aqui (evita chamadas repetidas)
  async function obter(forcar) {
    if (!cache || forcar) {
      cache = await api("/api/categorias");

      // As cores dos gráficos dependem desta lista
      FC.registrarCores(cache);
    }
    return cache;
  }

  function invalidar() {
    cache = null;
  }

  // ---------- Desenho da lista ----------

  function desenhar(tipo, categorias) {
    const lista = document.getElementById("cat-lista-" + tipo);

    lista.replaceChildren();

    if (!categorias.length) {
      lista.append(h("li", { class: "vazio" }, "Nenhuma categoria ainda."));
      return;
    }

    categorias.forEach(function (categoria) {
      const emUso = categoria.lancamentos > 0;

      const textoUso = emUso
        ? categoria.lancamentos + (categoria.lancamentos === 1 ? " lançamento" : " lançamentos")
        : "sem uso";

      lista.append(
        h(
          "li",
          {},
          h("span", { class: "cat-nome" }, categoria.nome),
          h("span", { class: "etiqueta" }, textoUso),
          h(
            "button",
            {
              type: "button",
              class: "btn btn-contorno btn-pequeno",
              onclick: function () { abrirRenomear(categoria); }
            },
            "Renomear"
          ),
          h(
            "button",
            {
              type: "button",
              class: "btn btn-perigo btn-pequeno",
              disabled: emUso,
              title: emUso ? "Em uso: altere ou exclua os lançamentos antes." : "",
              onclick: function () { excluir(categoria); }
            },
            "Excluir"
          )
        )
      );
    });
  }

  async function carregar() {
    const categorias = await obter(true);

    ["despesa", "receita"].forEach(function (tipo) {
      desenhar(tipo, categorias.filter(function (c) { return c.tipo === tipo; }));
    });
  }

  // ---------- Ações ----------

  async function adicionar(evento) {
    evento.preventDefault();

    const formulario = evento.currentTarget;
    const campo = formulario.querySelector("input");
    const nome = campo.value.trim();

    if (!nome) {
      toast("Digite o nome da categoria.", "erro");
      campo.focus();
      return;
    }

    try {
      await api("/api/categorias", {
        metodo: "POST",
        corpo: { nome: nome, tipo: formulario.dataset.tipo }
      });

      campo.value = "";
      toast("Categoria criada.");
      await carregar();
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  function abrirRenomear(categoria) {
    categoriaEditada = categoria;
    campoNome.value = categoria.nome;
    limparErro(erroDialogo);
    dialogo.showModal();
    campoNome.select();
  }

  async function salvarNovoNome(evento) {
    evento.preventDefault();

    const nome = campoNome.value.trim();

    if (!nome) {
      mostrarErro(erroDialogo, "Digite o novo nome.");
      return;
    }

    try {
      await api("/api/categorias/" + categoriaEditada.id, {
        metodo: "PUT",
        corpo: { nome: nome }
      });

      dialogo.close();
      toast("Categoria renomeada.");
      await carregar();
    } catch (falha) {
      mostrarErro(erroDialogo, falha.message);
    }
  }

  async function excluir(categoria) {
    if (!window.confirm('Excluir a categoria "' + categoria.nome + '"?')) {
      return;
    }

    try {
      await api("/api/categorias/" + categoria.id, { metodo: "DELETE" });
      toast("Categoria excluída.");
      await carregar();
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  // ---------- Inicialização ----------

  function iniciar() {
    document.querySelectorAll(".form-categoria").forEach(function (formulario) {
      formulario.addEventListener("submit", adicionar);
    });

    document.getElementById("form-renomear").addEventListener("submit", salvarNovoNome);

    document.getElementById("dlg-cancelar").addEventListener("click", function () {
      dialogo.close();
    });
  }

  FC.categorias = {
    iniciar: iniciar,
    carregar: carregar,
    obter: obter,
    invalidar: invalidar
  };
})();