import argparse
import json
from urllib.request import Request, urlopen


def request_json(url, *, body=None, expected_status=200):
    request = Request(url, headers={"Accept": "application/json"})
    if body is not None:
        request.add_header("Content-Type", "application/json")
        request.data = json.dumps(body).encode("utf-8")

    with urlopen(request, timeout=10) as response:
        if response.status != expected_status or response.headers.get_content_type() != "application/json":
            raise RuntimeError(f"Expected HTTP {expected_status} with JSON from {url}")
        return json.load(response)


def list_tasks(url):
    tasks = request_json(url)
    if not isinstance(tasks, list) or not all(isinstance(task, dict) for task in tasks):
        raise RuntimeError(f"Expected a JSON list of tasks from {url}")
    return tasks


def main():
    parser = argparse.ArgumentParser(description="Smoke-test an isolated Course Todo Compose project.")
    parser.add_argument("base_url", help="Address of the isolated Nginx frontend")
    base_url = parser.parse_args().base_url.rstrip("/")

    with urlopen(base_url + "/", timeout=10) as response:
        if response.status != 200 or response.headers.get_content_type() != "text/html":
            raise RuntimeError(f"Expected an HTML home page from {base_url}")
        if b'id="tasks"' not in response.read():
            raise RuntimeError(f"Course Todo list is missing from the home page at {base_url}")
    print(f"Home page OK at {base_url}")

    task_url = base_url + "/api/tasks"
    tasks = list_tasks(task_url)
    print(f"GET /api/tasks OK ({len(tasks)} tasks)")

    fields = {"course": "MIS2001", "title": "Compose smoke test", "due_date": "2026-12-31"}
    created = request_json(task_url, body=fields, expected_status=201)
    if not isinstance(created, dict) or type(created.get("id")) is not int:
        raise RuntimeError("POST /api/tasks did not return a task ID")

    task_id = created["id"]
    saved = next((task for task in list_tasks(task_url) if task.get("id") == task_id), None)
    if saved is None or any(saved.get(key) != value for key, value in fields.items()):
        raise RuntimeError(f"Task {task_id} was not read back with the submitted fields")
    print(f"POST /api/tasks and read-back OK (task ID {task_id})")


if __name__ == "__main__":
    main()
