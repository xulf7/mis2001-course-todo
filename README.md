# Course Todo
A simple course task tracker for MIS2001 Individual Assignment 3.

## Run with Docker Compose

Start Docker Desktop with the Linux engine, then run these commands from the cloned repository.

```sh
docker compose up -d --build --wait
docker compose ps
```

Open <http://127.0.0.1:8080>. Compose starts three services on its private network.

- `frontend` serves the page, CSS and JavaScript with Nginx. It forwards `/api/` to `backend:8000` with the original path, so the browser uses one address.
- `backend` runs the Flask API. It starts after the database health check passes and connects to `db:5432` using the `COURSE_TODO_DATABASE` URL supplied by Compose.
- `db` runs PostgreSQL 17 and stores its data in the named `todo-data` volume. The backend loads `seed_tasks.csv` when it creates the tasks table.

Only Nginx publishes a host port, bound to `127.0.0.1`. If port `8080` is in use, choose another port with `COURSE_TODO_PORT`. In PowerShell, run the following and open <http://127.0.0.1:8081>.

```powershell
$env:COURSE_TODO_PORT = '8081'
docker compose up -d --build --wait
```

In Bash or Zsh, run `COURSE_TODO_PORT=8081 docker compose up -d --build --wait`.

Run `docker compose down` to stop and remove the containers. The named volume survives, so the next `docker compose up -d --wait` keeps saved changes and empty lists. `docker compose down -v` also deletes the PostgreSQL data. The Compose database starts with its own seed data and uses a separate volume from the SQLite file below.

## GitHub Actions

The [CI/CD workflow](.github/workflows/ci-cd.yml) runs on pull requests targeting `main` and pushes to `main`, including merges. It runs the SQLite tests, builds and starts the three Compose services, then checks the home page and creates and reads back a task through Nginx. It prints Compose logs on failure and removes the run's containers and test volume after the Compose step.

For a local check, start Compose with a fresh project name (`-p`) and a free `COURSE_TODO_PORT`. Run `python scripts/compose_smoke.py http://127.0.0.1:<port>` with that port, then use `docker compose -p <project> down --volumes` to remove the test instance.

## Run locally with SQLite

From the repository root, with Python 3.11 or newer:

```sh
python -m pip install -r requirements.txt
python -m flask --app app run
```

Open <http://127.0.0.1:5000>. The page lets you view, add, edit, complete and delete tasks. Times use Beijing time. Tentative dates or times are marked on the list.

If Windows cannot bind to the default port, run Flask with a system-assigned port.

```sh
python -m flask --app app run --port 0
```

Open the actual address printed in the terminal.

Flask serves the page and its JSON API from one local process. SQLite stores changes in `instance/course-todo.sqlite3`. A fresh database loads the frozen coursework dates from `seed_tasks.csv` once. Restarting Flask preserves edits, completion status, and deletions, including an empty list.

## Verify persistence

Add a task, edit its title, mark it complete, then stop Flask with Ctrl+C and start it again. The edited title and completion status should still be visible. Run the automated tests with:

```sh
python -m unittest discover -s tests
```
