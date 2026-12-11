"""Run the web app with `python -m gym_tracker`."""

import os

from .web import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
