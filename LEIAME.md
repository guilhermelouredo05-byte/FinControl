# FinControl

## Como rodar (Windows)
1. Renomeie o seu arquivo `_env` para `.env` (use o `.env.example` como modelo).
2. `python -m venv .venv` e `.venv\Scripts\activate`
3. `pip install -r requirements.txt`
4. `python run.py` e abra http://127.0.0.1:5000
5. Testes: `pytest -v`

## Estrutura
- run.py                  liga o servidor (`python run.py`)
- config.py               lê o .env e entrega as configurações
- app/
  - __init__.py           create_app(): monta o sistema
  - extensions.py         banco, proteção CSRF, limite de tentativas, migrations
  - models/               tabelas: usuario, categoria, movimentacao, fundo,
                          membro (Etapa 2)
  - services/             regras: comum, financeiro, seguranca, senha, emails, banco,
                          permissoes (Etapa 2)
  - routes/               rotas, um arquivo por assunto: paginas, autenticacao,
                          categorias, movimentacoes, dashboard, relatorios,
                          fundos, funcionarios (Etapa 2), erros
- templates/              páginas HTML (login, cadastro, painel,
                          esqueci_senha, redefinir_senha, funcionarios)
- static/css/estilo.css   todo o visual
- static/js/              api.js, auth.js, categorias.js, dashboard.js,
                          movimentacoes.js, fundos.js, relatorios.js, painel.js,
                          funcionarios.js
- migrations/             histórico das mudanças do banco (Flask-Migrate)
- instance/               banco SQLite (fincontrol.db), criado pelo sistema
- test_app.py             testes automáticos
- legado/                 versões antigas (app.py em um arquivo só, versão em terminal)

## Banco de dados e migrations
Hoje: SQLite local (`instance/fincontrol.db`). Para trocar por outro banco
(ex.: PostgreSQL) basta definir `DATABASE_URL` no `.env` (e instalar o driver).

As *migrations* guardam o histórico das mudanças do banco. Ao abrir, o sistema
aplica sozinho as que faltam, sem apagar dados (para desligar: `AUTO_MIGRAR=0`
no `.env`).

Para mudar o banco (exemplo: nova coluna):
1. Altere o modelo em `app/models/`.
2. `flask --app run db migrate -m "descrição da mudança"` cria um arquivo em
   `migrations/versions/`. Abra e confira o arquivo.
3. `python run.py` aplica a mudança (ou `flask --app run db upgrade`).
Para ver a versão atual do banco: `flask --app run db current`.
Faça uma cópia do `instance/fincontrol.db` antes de qualquer mudança.

## Etapa 2: empresa com várias pessoas
- Quem se cadastra vira proprietário da própria empresa.
- Na página "Funcionários" (menu do Painel, só para o proprietário ou
  para um gerente autorizado), o proprietário adiciona pessoas pelo
  e-mail da conta delas, escolhe o papel (gerente ou funcionário) e
  decide o que cada uma pode ver e alterar. Gerente pode ter também o
  poder "Escolher o que os funcionários podem ver e alterar".
- A pessoa adicionada precisa já ter uma conta no FinControl. O
  convite por e-mail ainda não existe: peça para ela se cadastrar
  primeiro.
- Gerentes e funcionários sempre trabalham no caixa da empresa
  (perfil empresarial) e só veem o que foi liberado para eles. Quem
  só tem "ver movimentações" vê só os próprios lançamentos; quem tem
  "ver todas" vê os de todos. O proprietário pode tudo e só ele
  troca de perfil.
- Ao remover alguém, a pessoa volta a ser proprietária de si mesma e
  volta a ver só os próprios dados.
- Login continua por sessão (Flask-Login ainda não foi feito).

## Movimentações
Cada movimentação (receita ou despesa) tem a forma de pagamento: Pix, Cartão
ou Dinheiro. As movimentações criadas antes desse campo aparecem como
"Não informado" (use o filtro "Pagamento" para encontrá-las).

## Fundos (dinheiro guardado)
Aba "Fundos": crie "potinhos" (reserva de emergência, viagem...), guarde
valores neles e apague um depósito ou o fundo inteiro. O saldo do Painel
não muda: os fundos só mostram o que você já separou.

## Esqueci minha senha (opcional)
- Na tela de login, depois de errar a senha, aparece "Esqueci minha senha".
- O link enviado vale 30 minutos e só funciona uma vez. Nada é guardado no
  banco: o link é assinado com a SECRET_KEY.
- Sem MAIL_SERVER no `.env` (padrão), nenhum e-mail sai de verdade: o link
  aparece no terminal onde o servidor está rodando.
- Para enviar e-mails reais, preencha as linhas MAIL_* do `.env.example`
  no seu `.env` (no Gmail, use uma "senha de app").
- Em produção, ajuste também o `BASE_URL` para o endereço real do site.
