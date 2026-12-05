import csv
import sqlite3
from pathlib import Path

from flask import current_app, g


class SnapshotIdOutOfRange(ValueError):
    """A snapshot contains an ID beyond the task allocation history."""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(error):
    database = g.pop("db", None)
    if database is not None:
        database.close()


def initialize_database():
    path = Path(current_app.config["DATABASE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    database = get_db()

    # Hold the write lock while checking the version so concurrent starts seed once.
    with database:
        database.execute("BEGIN IMMEDIATE")
        version = database.execute("PRAGMA user_version").fetchone()[0]
        if version != 0:
            return

        database.execute("""
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course TEXT NOT NULL,
                title TEXT NOT NULL,
                due_date TEXT NOT NULL,
                due_time TEXT,
                end_time TEXT,
                tentative INTEGER NOT NULL CHECK (tentative IN (0, 1)),
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
                CHECK (end_time IS NULL OR (due_time IS NOT NULL AND end_time > due_time))
            )
        """)
        seed_path = Path(__file__).with_name("seed_tasks.csv")
        with seed_path.open(encoding="utf-8", newline="") as seed_file:
            rows = [
                (
                    row["course"], row["title"], row["due_date"],
                    row["due_time"] or None, row["end_time"] or None, int(row["tentative"]),
                )
                for row in csv.DictReader(seed_file)
            ]
        database.executemany("""
            INSERT INTO tasks (course, title, due_date, due_time, end_time, tentative)
            VALUES (?, ?, ?, ?, ?, ?)
        """, rows)

        # Store the initialization marker separately from the list contents.
        database.execute("PRAGMA user_version = 1")


def task_dict(row):
    if row is None:
        return None
    task = dict(row)
    task["tentative"] = bool(task["tentative"])
    task["completed"] = bool(task["completed"])
    return task


def list_tasks():
    rows = get_db().execute("""
        SELECT * FROM tasks ORDER BY due_date, due_time, id
    """)
    return [task_dict(row) for row in rows]


def restore_tasks(snapshot):
    database = get_db()
    with database:
        database.execute("BEGIN IMMEDIATE")
        sequence = database.execute("SELECT seq FROM sqlite_sequence WHERE name = 'tasks'").fetchone()
        highest_id = sequence["seq"] if sequence is not None else 0
        if any(task["id"] > highest_id for task in snapshot):
            raise SnapshotIdOutOfRange

        database.execute("DELETE FROM tasks")
        database.executemany("""
            INSERT INTO tasks (id, course, title, due_date, due_time, end_time, tentative, completed)
            VALUES (:id, :course, :title, :due_date, :due_time, :end_time, :tentative, :completed)
        """, snapshot)
        return list_tasks()


def add_task(fields):
    database = get_db()
    with database:
        row = database.execute("""
            INSERT INTO tasks (course, title, due_date, due_time, end_time, tentative)
            VALUES (:course, :title, :due_date, :due_time, :end_time, :tentative)
            RETURNING *
        """, fields).fetchone()
    return task_dict(row)


def update_task(task_id, fields):
    database = get_db()
    with database:
        row = database.execute("""
            UPDATE tasks
            SET course = :course, title = :title, due_date = :due_date,
                due_time = :due_time, end_time = :end_time, tentative = :tentative
            WHERE id = :id
            RETURNING *
        """, {**fields, "id": task_id}).fetchone()
    return task_dict(row)


def set_completed(task_id, completed):
    database = get_db()
    with database:
        row = database.execute("""
            UPDATE tasks SET completed = ? WHERE id = ? RETURNING *
        """, (completed, task_id)).fetchone()
    return task_dict(row)


def delete_task(task_id):
    database = get_db()
    with database:
        return database.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount > 0
