"""Liga o servidor do FinControl.

Como usar (com o ambiente virtual ativo, na pasta do projeto):

    python run.py
"""

from app import create_app

app = create_app()


if __name__ == "__main__":

    if app.config["ENVIRONMENT"] == "production":
        raise RuntimeError(
            "Não utilize o servidor de desenvolvimento "
            "do Flask em produção."
        )

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
