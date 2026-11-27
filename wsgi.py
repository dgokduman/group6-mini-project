"""Entry point.

docker / cloud run:  gunicorn wsgi:app
local:               flask --app wsgi run
"""

from dotenv import load_dotenv

# reads .env if there is one (there isn't on cloud run)
load_dotenv()

from app import create_app  # noqa: E402  (has to come after load_dotenv)

app = create_app()
