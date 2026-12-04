import os
import sqlite3
from datetime import date, time
from pathlib import Path

from flask import Flask, jsonify, request

import storage


def create_app(test_config=None):
    app = Flask(__name__, static_folder="frontend", static_url_path="/static")
    default_database = Path(app.instance_path) / "course-todo.sqlite3"
    app.config["DATABASE"] = os.environ.get("COURSE_TODO_DATABASE") or default_database
    if test_config is not None:
        app.config.update(test_config)

    app.teardown_appcontext(storage.close_db)
    with app.app_context():
        storage.initialize_database()

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/tasks")
    def list_tasks():
        return jsonify(storage.list_tasks())

    @app.post("/api/tasks")
    def add_task():
        try:
            fields = read_task_fields(request.get_json(silent=True))
        except ValueError as error:
            return {"error": str(error)}, 400
        return storage.add_task(fields), 201

    @app.put("/api/tasks/<int:task_id>")
    def edit_task(task_id):
        try:
            fields = read_task_fields(request.get_json(silent=True))
        except ValueError as error:
            return {"error": str(error)}, 400
        return task_response(storage.update_task(task_id, fields))

    @app.put("/api/tasks/snapshot")
    def restore_snapshot():
        try:
            snapshot = read_snapshot(request.get_json(silent=True))
        except ValueError as error:
            return {"error": str(error)}, 400
        try:
            restored = storage.restore_tasks(snapshot)
        except storage.SnapshotIdOutOfRange:
            return {"error": "快照中的待办编号超过已分配编号的历史上限。"}, 400
        except sqlite3.Error:
            app.logger.exception("Could not restore the task snapshot")
            return {"error": "恢复清单失败，请重试。"}, 500
        return jsonify(restored)

    @app.patch("/api/tasks/<int:task_id>")
    def change_completed(task_id):
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("completed"), bool):
            return {"error": "请选择有效的完成状态。"}, 400
        return task_response(storage.set_completed(task_id, data["completed"]))

    @app.delete("/api/tasks/<int:task_id>")
    def delete_task(task_id):
        if not storage.delete_task(task_id):
            return {"error": "待办不存在。"}, 404
        return "", 204

    return app


def task_response(task):
    if task is None:
        return {"error": "待办不存在。"}, 404
    return task


def read_task_fields(data, *, allow_legacy_offsets=False):
    if not isinstance(data, dict):
        raise ValueError("请输入有效的待办信息。")

    course = required_text(data, "course", "课程", 24)
    title = required_text(data, "title", "事项", 120)
    try:
        raw_date = data.get("due_date")
        due_date = date.fromisoformat(raw_date).isoformat()
        if due_date != raw_date:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("请选择有效的日期。") from None

    due_time = optional_time(data.get("due_time"), allow_legacy_offsets=allow_legacy_offsets)
    end_time = optional_time(data.get("end_time"), allow_legacy_offsets=allow_legacy_offsets)
    if end_time and (not due_time or end_time <= due_time):
        raise ValueError("结束时间须晚于开始时间。")

    tentative = data.get("tentative", False)
    if not isinstance(tentative, bool):
        raise ValueError("请选择有效的暂定状态。")
    return {
        "course": course,
        "title": title,
        "due_date": due_date,
        "due_time": due_time,
        "end_time": end_time,
        "tentative": tentative,
    }


def read_snapshot(data):
    if not isinstance(data, list):
        raise ValueError("请选择有效的待办快照。")

    required_fields = {
        "id", "course", "title", "due_date", "due_time", "end_time", "tentative", "completed",
    }
    snapshot = []
    seen_ids = set()
    for task in data:
        if not isinstance(task, dict) or not required_fields.issubset(task):
            raise ValueError("快照中的待办信息不完整。")
        task_id = task["id"]
        if type(task_id) is not int or not 0 < task_id < 2**63 or task_id in seen_ids:
            raise ValueError("快照中的待办编号无效或重复。")
        completed = task["completed"]
        if not isinstance(completed, bool):
            raise ValueError("请选择有效的完成状态。")
        # Snapshots can contain offsets already saved by older versions of the API.
        fields = read_task_fields(task, allow_legacy_offsets=True)
        snapshot.append({**fields, "id": task_id, "completed": completed})
        seen_ids.add(task_id)
    return snapshot


def required_text(data, field, label, max_length):
    value = data.get(field)
    if isinstance(value, str):
        value = value.strip()
        if 0 < len(value) <= max_length:
            return value
    raise ValueError(f"{label}须填写 1–{max_length} 个字符。")


def optional_time(value, *, allow_legacy_offsets=False):
    if value is None or value == "":
        return None
    try:
        normalized = time.fromisoformat(value).isoformat(timespec="minutes")
        if normalized == value and (len(normalized) == 5 or allow_legacy_offsets):
            return normalized
    except (ValueError, TypeError):
        pass
    raise ValueError("时间须使用 24 小时制 HH:MM 格式。")
