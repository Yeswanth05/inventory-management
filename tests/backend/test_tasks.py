"""
Tests for tasks API endpoints.
"""
import pytest


class TestTasksEndpoints:
    """Test suite for tasks-related endpoints (the "My Tasks" profile dropdown feature)."""

    # ---- GET /api/tasks ----

    def test_get_tasks_empty_list(self, client):
        """Test getting tasks returns a list (empty until a task is created)."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    # ---- POST /api/tasks ----

    def test_create_task_success(self, client):
        """Test creating a task returns 201 with the expected shape."""
        response = client.post("/api/tasks", json={
            "title": "Review safety stock levels",
            "priority": "high",
            "dueDate": "2025-12-31"
        })
        assert response.status_code == 201

        task = response.json()
        assert "id" in task
        assert task["title"] == "Review safety stock levels"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2025-12-31"
        assert task["status"] == "pending"

    def test_create_task_missing_field_returns_422(self, client):
        """Test creating a task without a required field fails validation."""
        response = client.post("/api/tasks", json={
            "title": "Missing priority and due date"
        })
        assert response.status_code == 422

    def test_created_task_appears_in_get_list(self, client):
        """Test a created task is subsequently visible via GET /api/tasks."""
        create_response = client.post("/api/tasks", json={
            "title": "Confirm Tokyo warehouse shipment",
            "priority": "medium",
            "dueDate": "2025-12-20"
        })
        created_id = create_response.json()["id"]

        list_response = client.get("/api/tasks")
        ids = [t["id"] for t in list_response.json()]
        assert created_id in ids

    # ---- PATCH /api/tasks/{task_id} ----

    def test_toggle_task_status(self, client):
        """Test toggling a task flips it between pending and completed."""
        created = client.post("/api/tasks", json={
            "title": "Toggle me",
            "priority": "low",
            "dueDate": "2025-12-25"
        }).json()
        assert created["status"] == "pending"

        toggled_once = client.patch(f"/api/tasks/{created['id']}")
        assert toggled_once.status_code == 200
        assert toggled_once.json()["status"] == "completed"

        toggled_twice = client.patch(f"/api/tasks/{created['id']}")
        assert toggled_twice.json()["status"] == "pending"

    def test_toggle_nonexistent_task_returns_404(self, client):
        """Test toggling a task that doesn't exist returns 404."""
        response = client.patch("/api/tasks/nonexistent-task-999")
        assert response.status_code == 404
        assert "detail" in response.json()

    # ---- DELETE /api/tasks/{task_id} ----

    def test_delete_task_success(self, client):
        """Test deleting a task removes it from subsequent GET requests."""
        created = client.post("/api/tasks", json={
            "title": "Delete me",
            "priority": "medium",
            "dueDate": "2025-12-22"
        }).json()

        delete_response = client.delete(f"/api/tasks/{created['id']}")
        assert delete_response.status_code == 200

        ids = [t["id"] for t in client.get("/api/tasks").json()]
        assert created["id"] not in ids

    def test_delete_nonexistent_task_returns_404(self, client):
        """Test deleting a task that doesn't exist returns 404."""
        response = client.delete("/api/tasks/nonexistent-task-999")
        assert response.status_code == 404
        assert "detail" in response.json()
