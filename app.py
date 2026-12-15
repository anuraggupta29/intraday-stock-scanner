from dotenv import load_dotenv
from flask import Flask
from ui import ui_bp


def create_app() -> Flask:
    load_dotenv("secret.env")
    flask_app = Flask(__name__)
    flask_app.register_blueprint(ui_bp)
    return flask_app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
