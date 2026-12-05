import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app


class CourseTodoTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = {
            "TESTING": True,
            "DATABASE": Path(directory.name) / "todo.sqlite3",
        }
        self.client = create_app(self.config).test_client()

    def test_initial_data_is_seeded_once_even_after_deleting_every_task(self):
        tasks = self.client.get("/api/tasks").json
        self.assertEqual(len(tasks), 10)
        self.assertEqual(tasks[0]["due_time"], "23:59")
        self.assertTrue(tasks[1]["tentative"])
        for task in tasks:
            self.assertEqual(self.client.delete(f"/api/tasks/{task['id']}").status_code, 204)

        restarted = create_app(self.config).test_client()
        self.assertEqual(restarted.get("/api/tasks").json, [])

    def test_changes_persist_across_app_initialization(self):
        fields = {
            "course": "MIS2001",
            "title": "Check local deployment",
            "due_date": "2026-12-07",
        }
        response = self.client.post("/api/tasks", json=fields)
        self.assertEqual(response.status_code, 201)
        task_id = response.json["id"]
        url = f"/api/tasks/{task_id}"
        self.assertTrue(self.client.patch(url, json={"completed": True}).json["completed"])
        updated = self.client.put(url, json={**fields, "title": "Review deployment"})
        self.assertEqual(updated.status_code, 200)
        self.assertTrue(updated.json["completed"])

        restarted = create_app(self.config).test_client()
        task = next(task for task in restarted.get("/api/tasks").json if task["id"] == task_id)
        self.assertEqual(task["title"], "Review deployment")
        self.assertTrue(task["completed"])

    def test_invalid_task_and_missing_task_return_errors(self):
        fields = {
            "course": "MIS2001",
            "title": "Exam",
            "due_date": "2026-12-17",
            "due_time": "16:50",
            "end_time": "15:30",
        }
        self.assertEqual(self.client.post("/api/tasks", json=fields).status_code, 400)
        self.assertEqual(self.client.patch("/api/tasks/1", json={"completed": 1}).status_code, 400)
        self.assertEqual(self.client.delete("/api/tasks/99999").status_code, 404)

    def test_restore_snapshot_replaces_all_changes_and_persists(self):
        self.client.patch("/api/tasks/2", json={"completed": True})
        opening_tasks = self.client.get("/api/tasks").json
        edited, deleted = opening_tasks[:2]
        edited_url = f"/api/tasks/{edited['id']}"
        changed = self.client.put(edited_url, json={
            "course": "NEW101", "title": "Changed", "due_date": "2026-12-20",
            "due_time": "08:30", "end_time": "10:00", "tentative": True,
        })
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.patch(edited_url, json={"completed": True}).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/tasks/{deleted['id']}").status_code, 204)
        added = self.client.post("/api/tasks", json={
            "course": "MIS2001", "title": "New task", "due_date": "2026-12-20",
        })
        self.assertEqual(added.status_code, 201)

        restored = self.client.put("/api/tasks/snapshot", json=opening_tasks)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json, opening_tasks)
        restarted = create_app(self.config).test_client()
        self.assertEqual(restarted.get("/api/tasks").json, opening_tasks)

    def test_restore_empty_snapshot_removes_all_items_without_reseeding(self):
        for task in self.client.get("/api/tasks").json:
            self.assertEqual(self.client.delete(f"/api/tasks/{task['id']}").status_code, 204)
        opening_tasks = self.client.get("/api/tasks").json
        self.assertEqual(opening_tasks, [])
        added = self.client.post("/api/tasks", json={
            "course": "MIS2001", "title": "New task", "due_date": "2026-12-20",
        })
        self.assertEqual(added.status_code, 201)

        restored = self.client.put("/api/tasks/snapshot", json=opening_tasks)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json, [])
        restarted = create_app(self.config).test_client()
        self.assertEqual(restarted.get("/api/tasks").json, [])

    def test_invalid_snapshot_leaves_database_unchanged(self):
        opening_tasks = self.client.get("/api/tasks").json
        first, second = opening_tasks[:2]
        missing_time = dict(second)
        del missing_time["due_time"]
        invalid_snapshots = [
            {}, [first, missing_time], [first, first], [first, {**second, "id": True}],
            [first, {**second, "completed": 1}], [first, {**second, "due_time": "24:00"}],
        ]
        for snapshot in invalid_snapshots:
            with self.subTest(snapshot=snapshot):
                self.assertEqual(self.client.put("/api/tasks/snapshot", json=snapshot).status_code, 400)
                self.assertEqual(self.client.get("/api/tasks").json, opening_tasks)

    def test_restore_rejects_ids_above_the_sequence_and_preserves_next_id(self):
        opening_tasks = self.client.get("/api/tasks").json
        highest_id = max(task["id"] for task in opening_tasks)
        for invalid_id in (highest_id + 1, 2**63 - 1):
            with self.subTest(invalid_id=invalid_id):
                snapshot = [opening_tasks[0], {**opening_tasks[1], "id": invalid_id}]
                restored = self.client.put("/api/tasks/snapshot", json=snapshot)
                self.assertEqual(restored.status_code, 400)
                self.assertIn("历史上限", restored.json["error"])
                self.assertEqual(self.client.get("/api/tasks").json, opening_tasks)

        added = self.client.post("/api/tasks", json={
            "course": "MIS2001", "title": "New task", "due_date": "2026-12-20",
        })
        self.assertEqual(added.status_code, 201)
        self.assertEqual(added.json["id"], highest_id + 1)

    def test_restore_accepts_the_highest_allocated_id_after_deletion(self):
        opening_tasks = self.client.get("/api/tasks").json
        highest_id = max(task["id"] for task in opening_tasks)
        self.assertEqual(self.client.delete(f"/api/tasks/{highest_id}").status_code, 204)

        restored = self.client.put("/api/tasks/snapshot", json=opening_tasks)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json, opening_tasks)
        self.assertEqual(self.client.get("/api/tasks").json, opening_tasks)

    def test_restore_uses_zero_when_the_task_sequence_is_missing(self):
        task = self.client.get("/api/tasks").json[0]
        with closing(sqlite3.connect(self.config["DATABASE"])) as database, database:
            database.execute("DELETE FROM tasks")
            database.execute("DELETE FROM sqlite_sequence WHERE name = 'tasks'")

        invalid = self.client.put("/api/tasks/snapshot", json=[task])
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(self.client.get("/api/tasks").json, [])
        empty = self.client.put("/api/tasks/snapshot", json=[])
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json, [])

    def test_restore_rolls_back_if_an_insert_fails(self):
        opening_tasks = self.client.get("/api/tasks").json
        with closing(sqlite3.connect(self.config["DATABASE"])) as database:
            database.execute("""
                CREATE TRIGGER reject_snapshot_row BEFORE INSERT ON tasks
                WHEN NEW.id = 2
                BEGIN
                    SELECT RAISE(ABORT, 'forced restore failure');
                END
            """)

        with self.assertLogs(self.client.application.logger, level="ERROR"):
            restored = self.client.put("/api/tasks/snapshot", json=opening_tasks[:2])
        self.assertEqual(restored.status_code, 500)
        self.assertEqual(self.client.get("/api/tasks").json, opening_tasks)

    def test_restore_preserves_time_offsets_saved_by_the_previous_api(self):
        with closing(sqlite3.connect(self.config["DATABASE"])) as database, database:
            database.execute("UPDATE tasks SET due_time = '18:00+00:00' WHERE id = 1")
        opening_tasks = self.client.get("/api/tasks").json
        self.assertEqual(self.client.delete("/api/tasks/1").status_code, 204)

        restored = self.client.put("/api/tasks/snapshot", json=opening_tasks)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json, opening_tasks)

    def test_add_and_edit_reject_invalid_time_formats(self):
        fields = {"course": "MIS2001", "title": "Exam", "due_date": "2026-12-17"}
        initial_tasks = self.client.get("/api/tasks").json
        for method, url in [("POST", "/api/tasks"), ("PUT", "/api/tasks/1")]:
            for field in ("due_time", "end_time"):
                for value in ("18:00+00:00", "18:00:00", "24:00", "18:60", "8:30", "0830", 830):
                    with self.subTest(method=method, field=field, value=value):
                        data = {**fields, "due_time": "08:30", field: value}
                        response = self.client.open(url, method=method, json=data)
                        self.assertEqual(response.status_code, 400)
                        self.assertIn("HH:MM", response.json["error"])
        self.assertEqual(self.client.get("/api/tasks").json, initial_tasks)

    def test_add_and_edit_accept_optional_times_and_require_later_end(self):
        fields = {"course": "MIS2001", "title": "Exam", "due_date": "2026-12-17"}
        added = self.client.post("/api/tasks", json={**fields, "due_time": "08:30", "end_time": "23:59"})
        self.assertEqual(added.status_code, 201)
        self.assertEqual((added.json["due_time"], added.json["end_time"]), ("08:30", "23:59"))
        url = f"/api/tasks/{added.json['id']}"
        edited = self.client.put(url, json={**fields, "due_time": "", "end_time": None})
        self.assertEqual(edited.status_code, 200)
        self.assertIsNone(edited.json["due_time"])
        self.assertIsNone(edited.json["end_time"])
        for due_time in (None, "09:00", "10:00"):
            with self.subTest(due_time=due_time):
                data = {**fields, "due_time": due_time, "end_time": "09:00"}
                self.assertEqual(self.client.post("/api/tasks", json=data).status_code, 400)
                self.assertEqual(self.client.put(url, json=data).status_code, 400)
