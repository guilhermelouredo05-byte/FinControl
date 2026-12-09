/* =========================================================
   relatorios.js - gráfico, totais por categoria e histórico
   O gráfico é desenhado em SVG puro (sem biblioteca externa,
   que o servidor bloquearia pela política de segurança).
   ========================================================= */

(function () {
  "use strict";

  const { api, h, moeda, percentual } = FC;

  const NS_SVG = "http://www.w3.org/2000/svg";

  const seletorMes = document.getElementById("rel-mes");
  const seletorAno = document.getElementById("rel-ano");
  const areaGrafico = document.getElementById("rel-grafico");

  let ultimosDados = null;
  let temporizadorRedimensionar = null;

  // ---------- Gráfico ----------

  function svg(tag, atributos, texto) {
    const el = document.createElementNS(NS_SVG, tag);

    Object.entries(atributos || {}).forEach(function ([chave, valor]) {
      el.setAttribute(chave, valor);
    });

    if (texto !== undefined) {
      el.textContent = texto;
    }

    return el;
  }

  // Escolhe uma escala "redonda" (0, 500, 1.000, 1.500...) para o eixo
  function escalaDoEixo(maximo) {
    const bruto = Math.max(maximo, 1) / 4;
    const potencia = Math.pow(10, Math.floor(Math.log10(bruto)));
    const normal = bruto / potencia;
    const passo = (normal <= 1 ? 1 : normal <= 2 ? 2 : normal <= 5 ? 5 : 10) * potencia;

    return { passo: passo, topo: passo * 4 };
  }

  function abreviar(numero) {
    const opcoes = { maximumFractionDigits: 1 };

    if (numero >= 1000000) { return (numero / 1000000).toLocaleString("pt-BR", opcoes) + " mi"; }
    if (numero >= 1000) { return (numero / 1000).toLocaleString("pt-BR", opcoes) + " mil"; }
    return numero.toLocaleString("pt-BR", opcoes);
  }

  function desenharGrafico(mensal) {
    const largura = Math.max(areaGrafico.clientWidth, 300);
    const altura = largura < 520 ? 240 : 300;
    const margem = { topo: 12, direita: 8, base: 30, esquerda: 48 };

    const areaLargura = largura - margem.esquerda - margem.direita;
    const areaAltura = altura - margem.topo - margem.base;

    const maximo = Math.max(
      0,
      ...mensal.map(function (m) { return Math.max(m.receitas, m.despesas); })
    );

    const escala = escalaDoEixo(maximo);

    const grafico = svg("svg", {
      viewBox: "0 0 " + largura + " " + altura,
      "aria-hidden": "true"
    });

    // Linhas de grade e valores do eixo vertical
    for (let i = 0; i <= 4; i++) {
      const valor = escala.passo * i;
      const y = margem.topo + areaAltura - (valor / escala.topo) * areaAltura;

      grafico.append(
        svg("line", {
          x1: margem.esquerda, x2: largura - margem.direita, y1: y, y2: y,
          class: i === 0 ? "eixo-linha" : "grade-linha"
        }),
        svg("text", { x: margem.esquerda - 6, y: y + 4, "text-anchor": "end" }, abreviar(valor))
      );
    }

    // Barras: duas por mês (receita e despesa)
    const larguraGrupo = areaLargura / 12;
    const larguraBarra = Math.max(4, Math.min(22, larguraGrupo * 0.34));

    mensal.forEach(function (m, i) {
      const inicioGrupo = margem.esquerda + i * larguraGrupo;
      const centro = inicioGrupo + larguraGrupo / 2;
      const nomeMes = FC.MESES[i];

      [
        { chave: "receitas", classe: "grafico-receita", x: centro - larguraBarra - 1, rotulo: "Receitas" },
        { chave: "despesas", classe: "grafico-despesa", x: centro + 1, rotulo: "Despesas" }
      ].forEach(function (barra) {
        const valor = m[barra.chave];
        const alturaBarra = (valor / escala.topo) * areaAltura;

        const retangulo = svg("rect", {
          x: barra.x,
          y: margem.topo + areaAltura - alturaBarra,
          width: larguraBarra,
          height: Math.max(alturaBarra, valor > 0 ? 1 : 0),
          rx: 2,
          class: "grafico-barra " + barra.classe
        });

        // Texto que aparece ao passar o mouse
        retangulo.append(svg("title", {}, nomeMes + " · " + barra.rotulo + ": " + moeda(valor)));
        grafico.append(retangulo);
      });

      grafico.append(
        svg("text", { x: centro, y: altura - 10, "text-anchor": "middle" }, FC.MESES_CURTOS[i])
      );
    });

    areaGrafico.replaceChildren(grafico);
  }

  // ---------- Tabela de histórico ----------

  function classeDoValor(numero) {
    if (numero > 0) { return "valor-positivo"; }
    if (numero < 0) { return "valor-negativo"; }
    return "";
  }

  function desenharHistorico(dados) {
    const corpo = document.getElementById("rel-historico");

    corpo.replaceChildren();

    let totalReceitas = 0;
    let totalDespesas = 0;

    dados.mensal.forEach(function (m) {
      totalReceitas += m.receitas;
      totalDespesas += m.despesas;

      const botaoMes = h(
        "button",
        {
          type: "button",
          class: "link-mes",
          title: "Ver só este mês",
          onclick: function () {
            seletorMes.value = String(m.mes);
            aoMudarPeriodo();
          }
        },
        FC.MESES[m.mes - 1]
      );

      corpo.append(
        h(
          "tr",
          { class: dados.mes === m.mes ? "linha-selecionada" : null },
          h("td", {}, botaoMes),
          h("td", {}, moeda(m.receitas)),
          h("td", {}, moeda(m.despesas)),
          h("td", { class: classeDoValor(m.resultado) }, moeda(m.resultado))
        )
      );
    });

    // Soma de centavos inteiros para não acumular erro de arredondamento
    const totalR = Math.round(totalReceitas * 100) / 100;
    const totalD = Math.round(totalDespesas * 100) / 100;
    const saldo = Math.round((totalR - totalD) * 100) / 100;

    corpo.append(
      h(
        "tr",
        {},
        h("td", {}, "Total de " + dados.ano),
        h("td", {}, moeda(totalR)),
        h("td", {}, moeda(totalD)),
        h("td", { class: classeDoValor(saldo) }, moeda(saldo))
      )
    );

    // A última linha é o total: destaque via classe
    corpo.lastElementChild.classList.add("linha-total");
  }

  // ---------- Carregar a aba ----------

  async function carregar() {
    const parametros = new URLSearchParams();

    parametros.set("ano", seletorAno.value || String(new Date().getFullYear()));

    if (seletorMes.value) {
      parametros.set("mes", seletorMes.value);
    }

    const dados = await api("/api/relatorios?" + parametros.toString());

    ultimosDados = dados;

    // A lista de anos vem do servidor (anos com movimentação)
    FC.preencherAnos(seletorAno, dados.anos_disponiveis, null, dados.ano);

    const nomePeriodo = dados.mes ? FC.MESES[dados.mes - 1] + " de " + dados.ano : "Ano de " + dados.ano;
    const empresarial = dados.perfil === "empresarial";
    const resultado = dados.periodo.resultado;

    document.getElementById("rel-receitas").textContent = moeda(dados.periodo.receitas);
    document.getElementById("rel-despesas").textContent = moeda(dados.periodo.despesas);

    const elResultado = document.getElementById("rel-resultado");
    elResultado.textContent = moeda(resultado);
    elResultado.classList.remove("valor-positivo", "valor-negativo");
    if (classeDoValor(resultado)) {
      elResultado.classList.add(classeDoValor(resultado));
    }

    document.getElementById("rel-percentual").textContent =
      nomePeriodo + " · " +
      (empresarial ? "Margem de lucro: " : "Economia: ") +
      percentual(dados.periodo.percentual);

    FC.desenharBarras(
      document.getElementById("rel-cat-despesas"),
      dados.despesas_por_categoria,
      "despesa",
      "Nenhuma despesa neste período."
    );

    FC.desenharBarras(
      document.getElementById("rel-cat-receitas"),
      dados.receitas_por_categoria,
      "receita",
      "Nenhuma receita neste período."
    );

    document.getElementById("rel-grafico-titulo").textContent =
      "Receitas × despesas por mês, " + dados.ano;

    desenharGrafico(dados.mensal);
    desenharHistorico(dados);
  }

  function aoMudarPeriodo() {
    carregar().catch(function (falha) { FC.toast(falha.message, "erro"); });
  }

  function iniciar() {
    const hoje = new Date();

    FC.preencherMeses(seletorMes, "Ano inteiro", "");
    FC.preencherAnos(seletorAno, [hoje.getFullYear()], null, hoje.getFullYear());

    seletorMes.addEventListener("change", aoMudarPeriodo);
    seletorAno.addEventListener("change", aoMudarPeriodo);

    // Redesenha o gráfico quando a janela muda de tamanho
    window.addEventListener("resize", function () {
      clearTimeout(temporizadorRedimensionar);
      temporizadorRedimensionar = setTimeout(function () {
        if (ultimosDados && areaGrafico.clientWidth > 0) {
          desenharGrafico(ultimosDados.mensal);
        }
      }, 150);
    });
  }

  FC.relatorios = { iniciar: iniciar, carregar: carregar };
})();