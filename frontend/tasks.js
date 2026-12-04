"use strict";

const list = document.querySelector("#tasks");
const summary = document.querySelector("#summary");
const emptyState = document.querySelector("#empty-state");
const rowTemplate = document.querySelector("#task-row");
const pageError = document.querySelector("#page-error");
const editor = document.querySelector("#editor");
const form = document.querySelector("#task-form");
const formError = document.querySelector("#form-error");
const submitButton = form.querySelector("button[type=submit]");
const addButton = document.querySelector("#add-task");
const restoreButton = document.querySelector("#restore-tasks");
const cancelButton = document.querySelector("#cancel-edit");

let tasks = [];
let openingSnapshot = null;
let editingId = null;
let saving = false;

async function api(path, method = "GET", data) {
  const options = { method };
  if (method === "GET") options.cache = "no-store";
  if (data !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  if (response.status === 204) return;
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    throw new Error(result?.error || "请求失败，请重试。");
  }
  return result;
}

function showError(element, error) {
  element.textContent = error ? error.message : "";
  element.hidden = !error;
}

function updateSummary() {
  const completed = tasks.filter((task) => task.completed).length;
  summary.textContent = completed + " / " + tasks.length + " 已完成";
  emptyState.hidden = tasks.length > 0;
}

function render() {
  tasks.sort((a, b) =>
    a.due_date.localeCompare(b.due_date)
    || (a.due_time || "").localeCompare(b.due_time || "")
    || a.id - b.id
  );
  list.replaceChildren(...tasks.map(renderTask));
  updateSummary();
}

function renderTask(task) {
  const row = rowTemplate.content.firstElementChild.cloneNode(true);
  const checkbox = row.querySelector(".complete-task");
  const date = row.querySelector(".task-date");
  const editButton = row.querySelector(".edit-task");
  const deleteButton = row.querySelector(".delete-task");

  row.classList.toggle("is-complete", task.completed);
  row.querySelector(".course").textContent = task.course;
  row.querySelector(".task-title").textContent = task.title;
  row.querySelector(".tentative").hidden = !task.tentative;
  date.dateTime = task.due_date + (task.due_time ? "T" + task.due_time + "+08:00" : "");
  date.textContent = task.due_date;
  if (task.due_time) date.append(" " + task.due_time);
  if (task.end_time) date.append("–" + task.end_time);

  checkbox.checked = task.completed;
  checkbox.setAttribute("aria-label", "完成 " + task.course + " " + task.title);
  checkbox.addEventListener("change", () => toggleCompleted(task, row, checkbox));
  editButton.addEventListener("click", () => openEditor(task));
  deleteButton.addEventListener("click", () => deleteTask(task, row));
  return row;
}

function taskPath(id) {
  return "/api/tasks/" + id;
}

function setListBusy(disabled) {
  addButton.disabled = disabled;
  restoreButton.disabled = disabled || openingSnapshot === null;
  list.querySelectorAll("button, input").forEach((control) => {
    control.disabled = disabled;
  });
}

async function restoreTasks() {
  if (!window.confirm("确定恢复到本次打开时的清单？本次打开后保存的修改将被撤销。")) return;
  showError(pageError);
  setListBusy(true);
  try {
    tasks = await api("/api/tasks/snapshot", "PUT", openingSnapshot);
    render();
  } catch (error) {
    showError(pageError, error);
  } finally {
    setListBusy(false);
    restoreButton.focus();
  }
}

async function toggleCompleted(task, row, checkbox) {
  showError(pageError);
  setListBusy(true);
  try {
    const updated = await api(taskPath(task.id), "PATCH", { completed: checkbox.checked });
    task.completed = updated.completed;
    row.classList.toggle("is-complete", task.completed);
    updateSummary();
  } catch (error) {
    checkbox.checked = task.completed;
    showError(pageError, error);
  } finally {
    setListBusy(false);
    if (document.activeElement === document.body) checkbox.focus();
  }
}

async function deleteTask(task, row) {
  if (!window.confirm("删除「" + task.title + "」？")) return;
  showError(pageError);
  setListBusy(true);
  let focusTarget = row.querySelector(".delete-task");
  try {
    await api(taskPath(task.id), "DELETE");
    tasks = tasks.filter((item) => item.id !== task.id);
    const nextRow = row.nextElementSibling || row.previousElementSibling;
    focusTarget = nextRow?.querySelector(".delete-task") || addButton;
    row.remove();
    updateSummary();
  } catch (error) {
    showError(pageError, error);
  } finally {
    setListBusy(false);
    focusTarget.focus();
  }
}

function openEditor(task) {
  editingId = task?.id ?? null;
  document.querySelector("#editor-title").textContent = task ? "编辑待办" : "新增待办";
  form.reset();
  showError(formError);
  if (task) {
    for (const field of ["course", "title", "due_date", "due_time", "end_time"]) {
      form.elements[field].value = task[field] ?? "";
    }
    form.elements.tentative.checked = task.tentative;
  }
  editor.showModal();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (saving) return;
  saving = true;
  submitButton.disabled = true;
  cancelButton.disabled = true;
  showError(formError);

  const fields = Object.fromEntries(new FormData(form));
  fields.tentative = form.elements.tentative.checked;
  try {
    if (editingId === null) {
      tasks.push(await api("/api/tasks", "POST", fields));
    } else {
      const updated = await api(taskPath(editingId), "PUT", fields);
      tasks = tasks.map((task) => task.id === updated.id ? updated : task);
    }
    editor.close();
    render();
  } catch (error) {
    showError(formError, error);
  } finally {
    saving = false;
    submitButton.disabled = false;
    cancelButton.disabled = false;
  }
});

addButton.addEventListener("click", () => openEditor());
restoreButton.addEventListener("click", restoreTasks);
cancelButton.addEventListener("click", () => editor.close());
editor.addEventListener("cancel", (event) => {
  if (saving) event.preventDefault();
});

setListBusy(true);
api("/api/tasks")
  .then((result) => {
    openingSnapshot = result.map((task) => ({ ...task }));
    tasks = result;
    render();
    setListBusy(false);
  })
  .catch((error) => showError(pageError, error));
