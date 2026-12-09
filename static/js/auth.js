/* =========================================================
   auth.js - telas de login e cadastro
   ========================================================= */

(function () {
  "use strict";

  const { api, mostrarErro, limparErro, ocupado } = FC;

  // ---------- Botão "Mostrar / Ocultar" da senha ----------

  document.querySelectorAll("[data-alternar-senha]").forEach(function (botao) {
    botao.addEventListener("click", function () {
      const campo = document.getElementById(botao.dataset.alternarSenha);
      const mostrar = campo.type === "password";

      campo.type = mostrar ? "text" : "password";
      botao.textContent = mostrar ? "Ocultar" : "Mostrar";
      botao.setAttribute("aria-label", mostrar ? "Ocultar senha" : "Mostrar senha");
    });
  });

  // ---------- Login ----------

  const formLogin = document.getElementById("form-login");

  if (formLogin) {
    formLogin.addEventListener("submit", async function (evento) {
      evento.preventDefault();

      const erro = document.getElementById("erro-form");
      const botao = document.getElementById("btn-enviar");

      const email = document.getElementById("email").value.trim();
      const senha = document.getElementById("senha").value;

      limparErro(erro);

      if (!email || !senha) {
        mostrarErro(erro, "Preencha o e-mail e a senha.");
        return;
      }

      ocupado(botao, true, "Entrando…");

      try {
        await api("/api/login", {
          metodo: "POST",
          corpo: { email: email, senha: senha },
          redirecionar401: false
        });

        window.location.href = "/painel";
      } catch (falha) {
        mostrarErro(erro, falha.message);
        ocupado(botao, false);

        // Senha errada (401) ou muitas tentativas (429): oferece recuperar por e-mail
        const linkEsqueci = document.getElementById("esqueci-senha");

        if (linkEsqueci && (falha.status === 401 || falha.status === 429)) {
          linkEsqueci.hidden = false;
        }
      }
    });
  }

  // ---------- Cadastro ----------

  const formCadastro = document.getElementById("form-cadastro");

  if (formCadastro) {
    const campoSenha = document.getElementById("senha");
    const contador = document.getElementById("senha-contador");

    campoSenha.addEventListener("input", function () {
      contador.textContent = campoSenha.value.length + "/12";
    });

    formCadastro.addEventListener("submit", async function (evento) {
      evento.preventDefault();

      const erro = document.getElementById("erro-form");
      const botao = document.getElementById("btn-enviar");

      const nome = document.getElementById("nome").value.trim();
      const email = document.getElementById("email").value.trim();
      const senha = campoSenha.value;
      const confirmar = document.getElementById("confirmar").value;
      const perfil = formCadastro.querySelector('input[name="perfil"]:checked').value;

      limparErro(erro);

      if (nome.length < 2) {
        mostrarErro(erro, "Informe seu nome.");
        return;
      }

      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        mostrarErro(erro, "Informe um e-mail válido.");
        return;
      }

      if (senha.length < 12) {
        mostrarErro(erro, "A senha precisa ter pelo menos 12 caracteres.");
        return;
      }

      if (senha !== confirmar) {
        mostrarErro(erro, "As senhas não conferem.");
        return;
      }

      ocupado(botao, true, "Criando conta…");

      try {
        await api("/api/cadastro", {
          metodo: "POST",
          corpo: { nome: nome, email: email, senha: senha, perfil: perfil },
          redirecionar401: false
        });

        window.location.href = "/painel";
      } catch (falha) {
        mostrarErro(erro, falha.message);
        ocupado(botao, false);
      }
    });
  }

  // ---------- Esqueci minha senha (pede o link por e-mail) ----------

  const formEsqueci = document.getElementById("form-esqueci");

  if (formEsqueci) {
    formEsqueci.addEventListener("submit", async function (evento) {
      evento.preventDefault();

      const erro = document.getElementById("erro-form");
      const aviso = document.getElementById("aviso-form");
      const botao = document.getElementById("btn-enviar");

      const email = document.getElementById("email").value.trim();

      limparErro(erro);
      aviso.hidden = true;

      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        mostrarErro(erro, "Informe um e-mail válido.");
        return;
      }

      ocupado(botao, true, "Enviando…");

      try {
        const dados = await api("/api/esqueci-senha", {
          metodo: "POST",
          corpo: { email: email },
          redirecionar401: false
        });

        let texto = dados.mensagem;

        // Sem servidor de e-mail configurado, o link aparece no terminal
        if (dados.modo_teste) {
          texto +=
            " Modo de teste: nenhum e-mail foi enviado de verdade. " +
            "Veja o link na janela do terminal onde o servidor está rodando.";
        }

        aviso.textContent = texto;
        aviso.hidden = false;
      } catch (falha) {
        mostrarErro(erro, falha.message);
      } finally {
        ocupado(botao, false);
      }
    });
  }

  // ---------- Criar nova senha (página aberta pelo link do e-mail) ----------

  const formRedefinir = document.getElementById("form-redefinir");

  if (formRedefinir) {
    const campoNovaSenha = document.getElementById("senha");
    const contadorNova = document.getElementById("senha-contador");

    campoNovaSenha.addEventListener("input", function () {
      contadorNova.textContent = campoNovaSenha.value.length + "/12";
    });

    formRedefinir.addEventListener("submit", async function (evento) {
      evento.preventDefault();

      const erro = document.getElementById("erro-form");
      const botao = document.getElementById("btn-enviar");

      const senha = campoNovaSenha.value;
      const confirmar = document.getElementById("confirmar").value;

      limparErro(erro);

      if (senha.length < 12) {
        mostrarErro(erro, "A senha precisa ter pelo menos 12 caracteres.");
        return;
      }

      if (senha !== confirmar) {
        mostrarErro(erro, "As senhas não conferem.");
        return;
      }

      ocupado(botao, true, "Salvando…");

      try {
        await api("/api/redefinir-senha", {
          metodo: "POST",
          corpo: { token: formRedefinir.dataset.token, senha: senha },
          redirecionar401: false
        });

        formRedefinir.hidden = true;
        document.getElementById("redefinir-sucesso").hidden = false;
      } catch (falha) {
        mostrarErro(erro, falha.message);
        ocupado(botao, false);
      }
    });
  }
})();