import os
from pathlib import Path

from flask import Flask

from storage import close_db, initialize_database


def create_app(test_config=None):
    app = Flask(__name__, static_folder="frontend", static_url_path="/static")
    default_database = Path(app.instance_path) / "course-todo.sqlite3"
    app.config["DATABASE"] = os.environ.get("COURSE_TODO_DATABASE") or default_database
    if test_config is not None:
        app.config.update(test_config)

    app.teardown_appcontext(close_db)
    with app.app_context():
        initialize_database()

    return app
