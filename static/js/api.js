/* =========================================================
   api.js - comunicação com o Flask e funções de apoio
   Todos os outros arquivos JS usam o objeto global FC.
   ========================================================= */

(function () {
  "use strict";

  const FC = (window.FC = window.FC || {});

  // ---------------------------------------------------------
  // Chamadas à API (com token CSRF automático)
  // ---------------------------------------------------------

  let tokenCsrf = null;

  class ErroApi extends Error {
    constructor(mensagem, status) {
      super(mensagem);
      this.name = "ErroApi";
      this.status = status;
    }
  }

  FC.ErroApi = ErroApi;

  async function obterToken() {
    if (!tokenCsrf) {
      const resposta = await fetch("/api/csrf-token", {
        credentials: "same-origin"
      });
      const dados = await resposta.json();
      tokenCsrf = dados.csrf_token;
    }
    return tokenCsrf;
  }

  /**
   * FC.api("/api/rota", { metodo: "POST", corpo: {...} })
   * - Devolve o JSON da resposta.
   * - Se der erro, lança ErroApi com a mensagem do servidor.
   * - Se a sessão expirou (401), manda o usuário para o login.
   */
  FC.api = async function api(url, opcoes = {}, tentativa = 1) {
    const { metodo = "GET", corpo, redirecionar401 = true } = opcoes;

    const configuracao = {
      method: metodo,
      credentials: "same-origin",
      headers: { Accept: "application/json" }
    };

    if (metodo !== "GET") {
      configuracao.headers["X-CSRFToken"] = await obterToken();
    }

    if (corpo !== undefined) {
      configuracao.headers["Content-Type"] = "application/json";
      configuracao.body = JSON.stringify(corpo);
    }

    let resposta;

    try {
      resposta = await fetch(url, configuracao);
    } catch (erro) {
      throw new ErroApi(
        "Sem conexão com o servidor. Verifique sua internet.",
        0
      );
    }

    let dados = {};

    try {
      dados = await resposta.json();
    } catch (erro) {
      // resposta sem JSON: segue com objeto vazio
    }

    // Login e cadastro devolvem um token novo
    if (dados.csrf_token) {
      tokenCsrf = dados.csrf_token;
    }

    // Token vencido: pede um novo e tenta uma única vez de novo
    if (
      resposta.status === 400 &&
      /CSRF/.test(dados.mensagem || "") &&
      tentativa === 1
    ) {
      tokenCsrf = null;
      return FC.api(url, opcoes, 2);
    }

    // Sessão expirada: volta para o login
    if (resposta.status === 401 && redirecionar401) {
      window.location.href = "/login";
      return new Promise(function () {}); // interrompe quem chamou
    }

    if (!resposta.ok) {
      throw new ErroApi(
        dados.mensagem || "Erro inesperado. Tente novamente.",
        resposta.status
      );
    }

    return dados;
  };

  // ---------------------------------------------------------
  // Criar elementos HTML com segurança (sem innerHTML)
  // ---------------------------------------------------------

  /**
   * FC.h("button", { class: "btn", onclick: funcao }, "Texto")
   * Textos entram como texto puro, então nada digitado pelo
   * usuário vira HTML (proteção contra XSS).
   */
  FC.h = function h(tag, propriedades, ...filhos) {
    const elemento = document.createElement(tag);

    Object.entries(propriedades || {}).forEach(function ([chave, valor]) {
      if (valor === null || valor === undefined || valor === false) {
        return;
      }

      if (chave === "class") {
        elemento.className = valor;
      } else if (chave === "dataset") {
        Object.assign(elemento.dataset, valor);
      } else if (chave.startsWith("on") && typeof valor === "function") {
        elemento.addEventListener(chave.slice(2), valor);
      } else if (chave in elemento) {
        elemento[chave] = valor;
      } else {
        elemento.setAttribute(chave, valor);
      }
    });

    filhos.flat().forEach(function (filho) {
      if (filho === null || filho === undefined || filho === false) {
        return;
      }
      elemento.append(
        filho instanceof Node ? filho : document.createTextNode(String(filho))
      );
    });

    return elemento;
  };

  // ---------------------------------------------------------
  // Formatação
  // ---------------------------------------------------------

  FC.MESES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
  ];

  FC.MESES_CURTOS = [
    "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez"
  ];

  const formatadorMoeda = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL"
  });

  FC.moeda = function (numero) {
    return formatadorMoeda.format(numero || 0);
  };

  FC.percentual = function (numero) {
    if (numero === null || numero === undefined) {
      return "—";
    }
    return (
      numero.toLocaleString("pt-BR", {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1
      }) + "%"
    );
  };

  // Como a movimentação entrou (receita) ou saiu (despesa)
  FC.FORMAS_PAGAMENTO = { pix: "Pix", cartao: "Cartão", dinheiro: "Dinheiro" };

  // "pix" -> "Pix". Movimentações antigas (sem forma) viram "Não informado".
  FC.rotuloForma = function (forma) {
    return Object.prototype.hasOwnProperty.call(FC.FORMAS_PAGAMENTO, forma)
      ? FC.FORMAS_PAGAMENTO[forma]
      : "Não informado";
  };

  // "guilherme louredo de souza" -> "Guilherme"
  FC.primeiroNome = function (nome) {
    const primeiro = String(nome || "").trim().split(/\s+/)[0] || "";

    return primeiro.charAt(0).toLocaleUpperCase("pt-BR") + primeiro.slice(1);
  };

  // "2026-11-21" -> "21/11/2026" (sem usar Date, para evitar erro de fuso)
  FC.dataBR = function (iso) {
    const [ano, mes, dia] = String(iso).split("-");
    return dia + "/" + mes + "/" + ano;
  };

  FC.hojeISO = function () {
    const d = new Date();
    return (
      d.getFullYear() + "-" +
      String(d.getMonth() + 1).padStart(2, "0") + "-" +
      String(d.getDate()).padStart(2, "0")
    );
  };

  /**
   * Converte o que a pessoa digitou ("1.234,56", "10,5", "10.50")
   * num texto que o servidor entende ("1234.56"). Devolve null se inválido.
   */
  FC.parseValor = function (texto) {
    let t = String(texto).replace(/[R$\s]/g, "");

    if (!t) {
      return null;
    }

    if (t.includes(",")) {
      // 1.234,56 -> 1234.56
      t = t.replace(/\./g, "").replace(",", ".");
    } else if (/^[1-9]\d{0,2}(\.\d{3})+$/.test(t)) {
      // 1.234 ou 1.234.567 (pontos como separador de milhar)
      t = t.replace(/\./g, "");
    }

    if (!/^\d{1,12}(\.\d+)?$/.test(t)) {
      return null;
    }

    return t;
  };

  // ---------------------------------------------------------
  // Avisos e mensagens de erro
  // ---------------------------------------------------------

  let temporizadorToast = null;

  FC.toast = function (mensagem, tipo) {
    const el = document.getElementById("toast");

    if (!el) {
      return;
    }

    el.textContent = mensagem;
    el.className = "toast" + (tipo === "erro" ? " toast-erro" : "");
    el.hidden = false;

    clearTimeout(temporizadorToast);
    temporizadorToast = setTimeout(function () {
      el.hidden = true;
    }, 4500);
  };

  FC.mostrarErro = function (elemento, mensagem) {
    elemento.textContent = mensagem;
    elemento.hidden = false;
  };

  FC.limparErro = function (elemento) {
    elemento.textContent = "";
    elemento.hidden = true;
  };

  // Desabilita o botão enquanto a requisição está em andamento
  FC.ocupado = function (botao, ocupado, textoOcupado) {
    if (!botao.dataset.rotulo) {
      botao.dataset.rotulo = botao.textContent;
    }
    botao.disabled = ocupado;
    botao.textContent = ocupado
      ? textoOcupado || "Aguarde…"
      : botao.dataset.rotulo;
  };

  // ---------------------------------------------------------
  // Seletores de mês e ano
  // ---------------------------------------------------------

  FC.preencherSelect = function (select, opcoes, selecionado) {
    select.replaceChildren(
      ...opcoes.map(function (o) {
        return FC.h("option", { value: String(o.valor), textContent: o.rotulo });
      })
    );

    if (selecionado !== undefined && selecionado !== null) {
      select.value = String(selecionado);
    }
  };

  // rotuloTodos: texto da opção vazia (ex.: "Todos os meses"); omita para não ter
  FC.preencherMeses = function (select, rotuloTodos, selecionado) {
    const opcoes = FC.MESES.map(function (nome, i) {
      return { valor: i + 1, rotulo: nome };
    });

    if (rotuloTodos) {
      opcoes.unshift({ valor: "", rotulo: rotuloTodos });
    }

    FC.preencherSelect(select, opcoes, selecionado);
  };

  FC.preencherAnos = function (select, anos, rotuloTodos, selecionado) {
    const opcoes = anos.map(function (ano) {
      return { valor: ano, rotulo: String(ano) };
    });

    if (rotuloTodos) {
      opcoes.unshift({ valor: "", rotulo: rotuloTodos });
    }

    FC.preencherSelect(select, opcoes, selecionado);
  };

  // Do ano atual para trás (e o próximo ano, para lançamentos futuros)
  FC.listaDeAnos = function () {
    const atual = new Date().getFullYear();
    const anos = [];

    for (let ano = atual + 1; ano >= atual - 5; ano--) {
      anos.push(ano);
    }

    return anos;
  };

  // ---------------------------------------------------------
  // Cores das categorias de despesa (cada gasto com a sua cor)
  // ---------------------------------------------------------

  // Cores bem diferentes entre si; funcionam no tema claro e no escuro
  FC.PALETA = [
    "#3b82f6", "#f97316", "#22c55e", "#a855f7", "#ef4444", "#06b6d4",
    "#eab308", "#ec4899", "#84cc16", "#6366f1", "#14b8a6", "#78716c"
  ];

  // "despesa:Alimentação" -> "#3b82f6"
  const coresDasCategorias = {};

  /**
   * Recebe a lista de /api/categorias e dá uma cor para cada categoria,
   * na ordem em que foram criadas (id). Assim a categoria nova ganha a
   * próxima cor e a cor de cada categoria é a mesma em todas as telas.
   */
  FC.registrarCores = function (categorias) {
    const contagem = {};

    Object.keys(coresDasCategorias).forEach(function (chave) {
      delete coresDasCategorias[chave];
    });

    categorias
      .slice()
      .sort(function (a, b) { return a.id - b.id; })
      .forEach(function (categoria) {
        const posicao = contagem[categoria.tipo] || 0;

        coresDasCategorias[categoria.tipo + ":" + categoria.nome] =
          FC.PALETA[posicao % FC.PALETA.length];

        contagem[categoria.tipo] = posicao + 1;
      });
  };

  // Se a categoria ainda não foi registrada, escolhe uma cor pelo nome
  function corPeloNome(nome) {
    let soma = 0;

    for (let i = 0; i < nome.length; i++) {
      soma = (soma * 31 + nome.charCodeAt(i)) >>> 0;
    }

    return FC.PALETA[soma % FC.PALETA.length];
  }

  FC.corDaCategoria = function (tipo, nome) {
    return coresDasCategorias[tipo + ":" + nome] || corPeloNome(String(nome));
  };

  // Quadradinho colorido que aparece antes do nome da categoria
  FC.pontoDeCor = function (cor) {
    const ponto = FC.h("i", { class: "ponto ponto-cat", "aria-hidden": "true" });
    ponto.style.setProperty("--cor", cor);
    return ponto;
  };

  // Barra de progresso (a largura vem de uma variável CSS).
  // Se vier uma cor, a barra usa essa cor em vez da cor padrão do tipo.
  FC.barra = function (percentual, tipo, cor) {
    const preenchimento = FC.h("span");
    preenchimento.style.setProperty("--p", Math.max(0, Math.min(100, percentual)) + "%");

    if (cor) {
      preenchimento.style.setProperty("--cor", cor);
    }

    return FC.h(
      "div",
      { class: "barra barra-" + tipo + (cor ? " barra-colorida" : ""), "aria-hidden": "true" },
      preenchimento
    );
  };

  // Lista de barras "categoria + valor + %" usada no painel e nos relatórios.
  // Nas despesas, cada categoria aparece com uma cor diferente.
  FC.desenharBarras = function (container, itens, tipo, mensagemVazia) {
    container.replaceChildren();

    if (!itens.length) {
      container.append(FC.h("p", { class: "vazio" }, mensagemVazia));
      return;
    }

    const colorido = tipo === "despesa";

    itens.forEach(function (item) {
      const cor = colorido ? FC.corDaCategoria(tipo, item.categoria) : null;

      container.append(
        FC.h(
          "div",
          { class: "barra-linha" },
          FC.h(
            "div",
            { class: "barra-topo" },
            FC.h("span", { class: "barra-nome" }, cor ? FC.pontoDeCor(cor) : null, item.categoria),
            FC.h("span", {}, FC.moeda(item.total) + " · " + FC.percentual(item.percentual))
          ),
          FC.barra(item.percentual, tipo, cor)
        )
      );
    });
  };
})();
