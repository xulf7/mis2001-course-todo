# Course Todo
A simple course task tracker for MIS2001 Individual Assignment 3.

## Run locally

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
