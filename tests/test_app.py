import unittest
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
