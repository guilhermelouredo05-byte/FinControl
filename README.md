# FinControl

Sistema financeiro pessoal e empresarial em Flask + SQLite.

- Cadastro e login com senha criptografada, proteção CSRF e limite de
  tentativas.
- Movimentações (receita/despesa) com categoria, forma de pagamento
  (Pix, Cartão ou Dinheiro), filtros, busca e exportação CSV.
- Fundos (“potinhos”): reserva de emergência, viagem etc.
- Perfil pessoal e perfil empresarial, com caixas separados.
- **Etapa 2 — empresa com várias pessoas:** o proprietário adiciona
  pessoas pelo e-mail da conta delas, escolhe o papel (gerente ou
  funcionário) e decide o que cada uma pode ver e alterar. Gerentes e
  funcionários trabalham no caixa da empresa e só veem o que foi
  liberado para eles. Veja a seção “Etapa 2” do `LEIAME.md`.

Detalhes completos (estrutura, banco, migrations, “esqueci minha
senha”): [`LEIAME.md`](LEIAME.md).

## Como rodar

```bash
cp .env.example .env        # e troque a SECRET_KEY por uma longa e aleatória
python3 -m venv .venv
source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py               # abre http://127.0.0.1:5000
```

Testes:

```bash
pytest -q                   # 166 passed
```

## O que não vai para o repositório

- `.env` (segredos: `SECRET_KEY`, senhas de e-mail) — use o
  `.env.example` como modelo e nunca suba o `.env`.
- `instance/` (o banco SQLite `fincontrol.db`, criado sozinho na
  primeira execução) e `__pycache__`.
- `.venv/`.

O banco é criado sozinho e a migração é aplicada na abertura, sem
apagar dados. Um banco antigo (só com a migração 0001) ganha as
tabelas da Etapa 2 automaticamente.

## O que ainda falta

- **Convite por e-mail:** adicionar por e-mail só funciona para quem já
  tem conta no FinControl. Nenhum e-mail de convite é enviado ainda.
- **Flask-Login:** o login continua por sessão, como no código base.
