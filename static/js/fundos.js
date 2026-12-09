/* =========================================================
   fundos.js - dinheiro guardado em "potinhos" (fundos)
   Cada fundo tem um nome e vários depósitos (os valores que você
   guarda). Dá para guardar mais, apagar um depósito errado ou
   apagar o fundo inteiro.
   ========================================================= */

(function () {
  "use strict";

  const {
    api, h, moeda, dataBR, parseValor, toast,
    mostrarErro, limparErro, ocupado
  } = FC;

  // Formulário "Novo fundo"
  const formNovo = document.getElementById("form-fundo");
  const campoNome = document.getElementById("fundo-nome");
  const erroNovo = document.getElementById("fundo-erro");
  const botaoNovo = document.getElementById("fundo-criar");

  // Resumo e lista
  const textoTotal = document.getElementById("fundos-total");
  const textoNota = document.getElementById("fundos-nota");
  const lista = document.getElementById("fundos-lista");
  const textoVazio = document.getElementById("fundos-vazio");

  // Fundos com a lista de depósitos aberta (para ela não fechar sozinha
  // toda vez que a tela é atualizada)
  const abertos = new Set();

  function textoDepositos(quantidade) {
    if (quantidade === 0) {
      return "Nenhum valor guardado ainda";
    }

    return quantidade + (quantidade === 1 ? " depósito" : " depósitos");
  }

  function textoFundos(quantidade) {
    if (quantidade === 0) {
      return "Nenhum fundo criado";
    }

    return quantidade + (quantidade === 1 ? " fundo" : " fundos");
  }

  function recarregar() {
    carregar().catch(function (falha) { toast(falha.message, "erro"); });
  }

  // ---------- Desenho da tela ----------

  function desenharDeposito(fundo, deposito) {
    return h(
      "li",
      {},
      h("span", { class: "dep-data" }, dataBR(deposito.data)),
      h("strong", { class: "dep-valor" }, "+ " + moeda(deposito.valor)),
      h(
        "button",
        {
          type: "button",
          class: "btn btn-perigo btn-pequeno",
          "aria-label":
            "Apagar o depósito de " + moeda(deposito.valor) +
            " feito em " + dataBR(deposito.data),
          onclick: function () { apagarDeposito(fundo, deposito); }
        },
        "Apagar"
      )
    );
  }

  function desenharHistorico(fundo) {
    if (fundo.quantidade === 0) {
      return null;
    }

    return h(
      "details",
      {
        class: "fundo-historico",
        open: abertos.has(fundo.id),
        ontoggle: function (evento) {
          if (evento.currentTarget.open) {
            abertos.add(fundo.id);
          } else {
            abertos.delete(fundo.id);
          }
        }
      },
      h("summary", {}, "Ver depósitos (" + fundo.quantidade + ")"),
      h(
        "ul",
        { class: "lista-dep" },
        fundo.depositos.map(function (deposito) {
          return desenharDeposito(fundo, deposito);
        })
      ),
      fundo.limitado
        ? h("p", { class: "dica" }, "Mostrando os " + fundo.depositos.length + " mais recentes.")
        : null
    );
  }

  function desenharFundo(fundo) {
    const campoValor = h("input", {
      type: "text",
      inputMode: "decimal",
      placeholder: "Valor a guardar (R$)",
      autocomplete: "off",
      maxLength: 20,
      "aria-label": "Valor a guardar em " + fundo.nome
    });

    const botaoGuardar = h(
      "button",
      { type: "submit", class: "btn btn-primario" },
      "Guardar valor"
    );

    const erro = h("div", { class: "alerta alerta-erro", role: "alert", hidden: true });

    const formGuardar = h(
      "form",
      {
        class: "form-linha form-guardar",
        novalidate: true,
        onsubmit: function (evento) {
          evento.preventDefault();
          guardar(fundo, campoValor, erro, botaoGuardar);
        }
      },
      campoValor,
      botaoGuardar
    );

    return h(
      "article",
      { class: "fundo" },
      h(
        "div",
        { class: "fundo-topo" },
        h(
          "div",
          { class: "fundo-info" },
          h("h3", { class: "fundo-nome" }, fundo.nome),
          h("p", { class: "fundo-valor" }, moeda(fundo.total)),
          h("small", { class: "fundo-nota" }, textoDepositos(fundo.quantidade))
        ),
        h(
          "button",
          {
            type: "button",
            class: "btn btn-perigo btn-pequeno",
            "aria-label": "Apagar o fundo " + fundo.nome,
            onclick: function () { apagarFundo(fundo); }
          },
          "Apagar fundo"
        )
      ),
      formGuardar,
      erro,
      desenharHistorico(fundo)
    );
  }

  // ---------- Ações ----------

  async function guardar(fundo, campoValor, erro, botao) {
    limparErro(erro);

    const valor = parseValor(campoValor.value);

    if (valor === null || Number(valor) <= 0) {
      mostrarErro(erro, "Informe um valor válido, maior que zero. Ex.: 150,00");
      campoValor.focus();
      return;
    }

    ocupado(botao, true, "Guardando…");

    try {
      await api("/api/fundos/" + fundo.id + "/depositos", {
        metodo: "POST",
        corpo: { valor: valor }
      });
    } catch (falha) {
      mostrarErro(erro, falha.message);
      ocupado(botao, false);
      return;
    }

    toast("Valor guardado em " + fundo.nome + ".");
    recarregar();
  }

  async function apagarDeposito(fundo, deposito) {
    const texto =
      "o depósito de " + moeda(deposito.valor) + " (" + dataBR(deposito.data) + ")";

    if (!window.confirm('Apagar ' + texto + ' do fundo "' + fundo.nome + '"?')) {
      return;
    }

    try {
      await api("/api/fundos/" + fundo.id + "/depositos/" + deposito.id, {
        metodo: "DELETE"
      });
    } catch (falha) {
      toast(falha.message, "erro");
      return;
    }

    toast("Depósito apagado.");
    recarregar();
  }

  async function apagarFundo(fundo) {
    let aviso = 'Apagar o fundo "' + fundo.nome + '"?';

    if (fundo.quantidade > 0) {
      aviso += " Os " + moeda(fundo.total) + " guardados nele deixam de ser contados.";
    }

    if (!window.confirm(aviso)) {
      return;
    }

    try {
      await api("/api/fundos/" + fundo.id, { metodo: "DELETE" });
    } catch (falha) {
      toast(falha.message, "erro");
      return;
    }

    abertos.delete(fundo.id);
    toast("Fundo apagado.");
    recarregar();
  }

  async function criarFundo(evento) {
    evento.preventDefault();
    limparErro(erroNovo);

    const nome = campoNome.value.trim();

    if (!nome) {
      mostrarErro(erroNovo, "Digite o nome do fundo.");
      campoNome.focus();
      return;
    }

    ocupado(botaoNovo, true, "Criando…");

    try {
      await api("/api/fundos", { metodo: "POST", corpo: { nome: nome } });
    } catch (falha) {
      mostrarErro(erroNovo, falha.message);
      ocupado(botaoNovo, false);
      return;
    }

    ocupado(botaoNovo, false);

    campoNome.value = "";
    toast("Fundo criado.");
    recarregar();
  }

  // ---------- Carregar a aba ----------

  async function carregar() {
    const dados = await api("/api/fundos");

    textoTotal.textContent = moeda(dados.total_guardado);
    textoNota.textContent = textoFundos(dados.itens.length);

    lista.replaceChildren(...dados.itens.map(desenharFundo));
    textoVazio.hidden = dados.itens.length > 0;
  }

  function iniciar() {
    formNovo.addEventListener("submit", criarFundo);
  }

  FC.fundos = { iniciar: iniciar, carregar: carregar };
})();
