/* =========================================================
   movimentacoes.js - receitas e despesas
   ========================================================= */

(function () {
  "use strict";

  const {
    api, h, moeda, dataBR, hojeISO, parseValor, toast,
    mostrarErro, limparErro, ocupado
  } = FC;

  // Elementos do formulário
  const form = document.getElementById("form-mov");
  const campoDescricao = document.getElementById("mov-descricao");
  const campoValor = document.getElementById("mov-valor");
  const campoCategoria = document.getElementById("mov-categoria");
  const campoForma = document.getElementById("mov-forma");
  const rotuloForma = document.getElementById("mov-forma-rotulo");
  const campoData = document.getElementById("mov-data");
  const botaoSalvar = document.getElementById("mov-salvar");
  const botaoCancelar = document.getElementById("mov-cancelar");
  const tituloForm = document.getElementById("mov-form-titulo");
  const erroForm = document.getElementById("mov-erro");

  // Elementos dos filtros e da tabela
  const filtroMes = document.getElementById("fil-mes");
  const filtroAno = document.getElementById("fil-ano");
  const filtroTipo = document.getElementById("fil-tipo");
  const filtroCategoria = document.getElementById("fil-categoria");
  const filtroForma = document.getElementById("fil-forma");
  const filtroBusca = document.getElementById("fil-busca");
  const corpoTabela = document.getElementById("mov-corpo");
  const textoVazio = document.getElementById("mov-vazio");
  const textoResumo = document.getElementById("mov-resumo");
  const linkExportar = document.getElementById("mov-exportar");

  let editando = null; // movimentação sendo editada (ou null)
  let categorias = []; // categorias do perfil atual
  let temporizadorBusca = null;
  let numeroDaConsulta = 0; // evita que uma resposta antiga sobrescreva a nova

  function tipoSelecionado() {
    return form.querySelector('input[name="tipo"]:checked').value;
  }

  // Receita entrou, despesa saiu: o rótulo acompanha o tipo escolhido
  function atualizarRotuloDaForma() {
    rotuloForma.textContent =
      tipoSelecionado() === "receita" ? "Forma de recebimento" : "Forma de pagamento";
  }

  // ---------- Selects de categoria ----------

  function preencherCategoriasDoFormulario(manter) {
    const doTipo = categorias.filter(function (c) { return c.tipo === tipoSelecionado(); });

    FC.preencherSelect(
      campoCategoria,
      doTipo.map(function (c) { return { valor: c.nome, rotulo: c.nome }; }),
      manter
    );
  }

  function preencherCategoriasDoFiltro() {
    const anterior = filtroCategoria.value;
    const nomes = [];

    categorias.forEach(function (c) {
      if (!nomes.includes(c.nome)) {
        nomes.push(c.nome);
      }
    });

    FC.preencherSelect(
      filtroCategoria,
      [{ valor: "", rotulo: "Todas" }].concat(
        nomes.map(function (n) { return { valor: n, rotulo: n }; })
      ),
      nomes.includes(anterior) ? anterior : ""
    );
  }

  // ---------- Formulário ----------

  function limparFormulario() {
    editando = null;
    form.reset();
    campoData.value = hojeISO();
    tituloForm.textContent = "Nova movimentação";
    botaoSalvar.textContent = "Salvar movimentação";
    botaoSalvar.dataset.rotulo = "";
    botaoCancelar.hidden = true;
    limparErro(erroForm);
    preencherCategoriasDoFormulario();
    atualizarRotuloDaForma();
  }

  function iniciarEdicao(item) {
    editando = item;

    form.querySelector('input[name="tipo"][value="' + item.tipo + '"]').checked = true;
    preencherCategoriasDoFormulario(item.categoria);

    campoDescricao.value = item.descricao;
    campoValor.value = item.valor.toFixed(2).replace(".", ",");
    campoForma.value = item.forma_pagamento || "";
    campoData.value = item.data;
    atualizarRotuloDaForma();

    tituloForm.textContent = "Editar movimentação";
    botaoSalvar.textContent = "Salvar alterações";
    botaoSalvar.dataset.rotulo = "";
    botaoCancelar.hidden = false;
    limparErro(erroForm);

    form.scrollIntoView({ behavior: "smooth", block: "center" });
    campoDescricao.focus();
  }

  async function salvar(evento) {
    evento.preventDefault();
    limparErro(erroForm);

    const descricao = campoDescricao.value.trim();
    const valor = parseValor(campoValor.value);

    if (!descricao) {
      mostrarErro(erroForm, "Informe uma descrição.");
      campoDescricao.focus();
      return;
    }

    if (valor === null || Number(valor) <= 0) {
      mostrarErro(erroForm, "Informe um valor válido, maior que zero. Ex.: 49,90");
      campoValor.focus();
      return;
    }

    if (!campoCategoria.value) {
      mostrarErro(erroForm, "Escolha uma categoria (ou crie uma na aba Categorias).");
      return;
    }

    if (!campoForma.value) {
      mostrarErro(erroForm, "Escolha a forma de pagamento: Pix, Cartão ou Dinheiro.");
      campoForma.focus();
      return;
    }

    if (!campoData.value) {
      mostrarErro(erroForm, "Informe a data.");
      campoData.focus();
      return;
    }

    const corpo = {
      descricao: descricao,
      valor: valor,
      tipo: tipoSelecionado(),
      categoria: campoCategoria.value,
      forma_pagamento: campoForma.value,
      data: campoData.value
    };

    const url = editando ? "/api/movimentacoes/" + editando.id : "/api/movimentacoes";

    ocupado(botaoSalvar, true, "Salvando…");

    try {
      await api(url, { metodo: editando ? "PUT" : "POST", corpo: corpo });

      toast(editando ? "Movimentação atualizada." : "Movimentação salva.");

      const tipoAnterior = corpo.tipo;
      const formaAnterior = corpo.forma_pagamento;
      const dataAnterior = corpo.data;

      limparFormulario();

      // Mantém tipo, forma de pagamento e data para facilitar vários lançamentos seguidos
      form.querySelector('input[name="tipo"][value="' + tipoAnterior + '"]').checked = true;
      campoForma.value = formaAnterior;
      campoData.value = dataAnterior;
      preencherCategoriasDoFormulario();
      atualizarRotuloDaForma();

      await listar();
    } catch (falha) {
      mostrarErro(erroForm, falha.message);
    } finally {
      ocupado(botaoSalvar, false);
    }
  }

  // ---------- Lista ----------

  function parametrosDosFiltros() {
    const parametros = new URLSearchParams();

    // O servidor exige o ano quando o mês é informado
    if (filtroMes.value && filtroAno.value) {
      parametros.set("mes", filtroMes.value);
    }
    if (filtroAno.value) {
      parametros.set("ano", filtroAno.value);
    }
    if (filtroTipo.value) {
      parametros.set("tipo", filtroTipo.value);
    }
    if (filtroCategoria.value) {
      parametros.set("categoria", filtroCategoria.value);
    }
    if (filtroForma.value) {
      parametros.set("forma", filtroForma.value);
    }
    if (filtroBusca.value.trim()) {
      parametros.set("busca", filtroBusca.value.trim());
    }

    return parametros;
  }

  function desenharLinha(item) {
    const sinal = item.tipo === "receita" ? "+ " : "− ";
    const forma = FC.rotuloForma(item.forma_pagamento);

    return h(
      "tr",
      {},
      h("td", { class: "td-data" }, dataBR(item.data)),
      h(
        "td",
        { class: "td-desc" },
        item.descricao,
        h("span", { class: "data-mobile" }, dataBR(item.data) + " · " + forma)
      ),
      h("td", { class: "td-cat" }, h("span", { class: "etiqueta" }, item.categoria)),
      h(
        "td",
        { class: "td-forma" },
        h("span", { class: "etiqueta" + (item.forma_pagamento ? "" : " etiqueta-vazia") }, forma)
      ),
      h("td", { class: "td-valor " + item.tipo }, sinal + moeda(item.valor)),
      h(
        "td",
        { class: "td-acoes" },
        h(
          "button",
          {
            type: "button",
            class: "btn btn-contorno btn-pequeno",
            "aria-label": "Editar " + item.descricao,
            onclick: function () { iniciarEdicao(item); }
          },
          "Editar"
        ),
        h(
          "button",
          {
            type: "button",
            class: "btn btn-perigo btn-pequeno",
            "aria-label": "Excluir " + item.descricao,
            onclick: function () { excluir(item); }
          },
          "Excluir"
        )
      )
    );
  }

  async function listar() {
    const consulta = ++numeroDaConsulta;
    const parametros = parametrosDosFiltros();

    linkExportar.href = "/api/movimentacoes/exportar?" + parametros.toString();

    const dados = await api("/api/movimentacoes?" + parametros.toString());

    if (consulta !== numeroDaConsulta) {
      return; // chegou uma resposta mais nova; ignora esta
    }

    corpoTabela.replaceChildren(...dados.itens.map(desenharLinha));
    textoVazio.hidden = dados.itens.length > 0;

    if (!dados.quantidade) {
      textoResumo.textContent = "";
      return;
    }

    let resumo =
      dados.quantidade + (dados.quantidade === 1 ? " movimentação" : " movimentações") +
      " · Receitas " + moeda(dados.total_receitas) +
      " · Despesas " + moeda(dados.total_despesas);

    if (dados.limitado) {
      resumo += " · mostrando as " + dados.itens.length + " mais recentes (use os filtros)";
    }

    textoResumo.textContent = resumo;
  }

  async function excluir(item) {
    const texto = '"' + item.descricao + '" (' + moeda(item.valor) + ')';

    if (!window.confirm("Excluir " + texto + "?")) {
      return;
    }

    try {
      await api("/api/movimentacoes/" + item.id, { metodo: "DELETE" });

      if (editando && editando.id === item.id) {
        limparFormulario();
      }

      toast("Movimentação excluída.");
      await listar();
    } catch (falha) {
      toast(falha.message, "erro");
    }
  }

  // ---------- Carregar a aba ----------

  async function carregar() {
    categorias = await FC.categorias.obter();

    preencherCategoriasDoFormulario(editando ? editando.categoria : undefined);
    preencherCategoriasDoFiltro();

    await listar();
  }

  function aoMudarFiltro() {
    listar().catch(function (falha) { toast(falha.message, "erro"); });
  }

  function limparFiltros() {
    filtroMes.value = "";
    filtroAno.value = "";
    filtroTipo.value = "";
    filtroCategoria.value = "";
    filtroForma.value = "";
    filtroBusca.value = "";
    aoMudarFiltro();
  }

  // Chamado pelo botão "+ Nova movimentação" do topo
  function focarNovo() {
    limparFormulario();
    campoDescricao.focus();
  }

  function iniciar() {
    const hoje = new Date();

    FC.preencherMeses(filtroMes, "Todos os meses", hoje.getMonth() + 1);
    FC.preencherAnos(filtroAno, FC.listaDeAnos(), "Todos os anos", hoje.getFullYear());

    campoData.value = hojeISO();

    form.addEventListener("submit", salvar);
    botaoCancelar.addEventListener("click", limparFormulario);

    form.querySelectorAll('input[name="tipo"]').forEach(function (radio) {
      radio.addEventListener("change", function () {
        preencherCategoriasDoFormulario();
        atualizarRotuloDaForma();
      });
    });

    [filtroMes, filtroAno, filtroTipo, filtroCategoria, filtroForma].forEach(function (campo) {
      campo.addEventListener("change", aoMudarFiltro);
    });

    filtroBusca.addEventListener("input", function () {
      clearTimeout(temporizadorBusca);
      temporizadorBusca = setTimeout(aoMudarFiltro, 300);
    });

    document.getElementById("fil-limpar").addEventListener("click", limparFiltros);
  }

  FC.movimentacoes = { iniciar: iniciar, carregar: carregar, focarNovo: focarNovo };
})();