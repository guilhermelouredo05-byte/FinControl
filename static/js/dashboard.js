/* =========================================================
   dashboard.js - aba Painel
   ========================================================= */

(function () {
  "use strict";

  const { api, h, moeda, percentual, dataBR } = FC;

  const seletorMes = document.getElementById("dash-mes");
  const seletorAno = document.getElementById("dash-ano");

  function definirTexto(id, texto, classe) {
    const el = document.getElementById(id);

    el.textContent = texto;
    el.classList.remove("valor-positivo", "valor-negativo");

    if (classe) {
      el.classList.add(classe);
    }
  }

  function classeDoResultado(numero) {
    if (numero > 0) { return "valor-positivo"; }
    if (numero < 0) { return "valor-negativo"; }
    return "";
  }

  function desenharUltimas(itens) {
    const lista = document.getElementById("dash-ultimas");

    lista.replaceChildren();

    if (!itens.length) {
      lista.append(
        h("li", { class: "vazio" }, "Nenhuma movimentação ainda. Use o botão “Nova movimentação”.")
      );
      return;
    }

    itens.forEach(function (item) {
      const sinal = item.tipo === "receita" ? "+ " : "− ";

      lista.append(
        h(
          "li",
          {},
          h(
            "div",
            { class: "mov-info" },
            h("strong", {}, item.descricao),
            h("small", {}, item.categoria + " · " + dataBR(item.data))
          ),
          h("span", { class: "mov-valor " + item.tipo }, sinal + moeda(item.valor))
        )
      );
    });
  }

  async function carregar() {
    const dados = await api(
      "/api/resumo?ano=" + seletorAno.value + "&mes=" + seletorMes.value
    );

    const empresarial = dados.perfil === "empresarial";

    definirTexto("card-saldo", moeda(dados.saldo_total), classeDoResultado(dados.saldo_total));
    definirTexto("card-receitas", moeda(dados.mes.receitas));
    definirTexto("card-despesas", moeda(dados.mes.despesas));

    // Mesma conta, nome diferente conforme o perfil
    document.getElementById("card-pct-rotulo").textContent =
      empresarial ? "Margem de lucro" : "Economia do mês";

    definirTexto(
      "card-pct",
      percentual(dados.mes.percentual),
      dados.mes.percentual === null ? "" : classeDoResultado(dados.mes.percentual)
    );

    document.getElementById("card-resultado").textContent =
      (empresarial ? "Lucro do mês: " : "Sobrou no mês: ") + moeda(dados.mes.resultado);

    FC.desenharBarras(
      document.getElementById("dash-categorias"),
      dados.despesas_por_categoria,
      "despesa",
      "Nenhuma despesa neste mês."
    );

    desenharUltimas(dados.ultimas);
  }

  function aoMudarPeriodo() {
    carregar().catch(function (falha) { FC.toast(falha.message, "erro"); });
  }

  function iniciar() {
    const hoje = new Date();

    FC.preencherMeses(seletorMes, null, hoje.getMonth() + 1);
    FC.preencherAnos(seletorAno, FC.listaDeAnos(), null, hoje.getFullYear());

    seletorMes.addEventListener("change", aoMudarPeriodo);
    seletorAno.addEventListener("change", aoMudarPeriodo);
  }

  FC.dashboard = { iniciar: iniciar, carregar: carregar };
})();