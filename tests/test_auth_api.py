import os
import tempfile

db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
db_file.close()
os.environ["DATABASE_URL"] = f"sqlite:///./{os.path.basename(db_file.name)}"

from fastapi.testclient import TestClient
from backend.database import engine
from backend.main import app
from backend.models import Base

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def register(name="Alex Morgan", username="alex", email="alex@example.com"):
    return client.post("/api/auth/register", json={
        "full_name": name,
        "username": username,
        "email": email,
        "password": "StrongPass123!",
        "confirm_password": "StrongPass123!",
    })


def test_registration_login_duplicate_and_logout():
    first = register()
    assert first.status_code == 201
    assert first.json()["user"]["public_id"] == "ATM10001"

    duplicate = register()
    assert duplicate.status_code == 409

    wrong = client.post("/api/auth/login", json={"identifier": "alex", "password": "wrongpassword"})
    assert wrong.status_code == 401

    login = client.post("/api/auth/login", json={"identifier": "ATM10001", "password": "StrongPass123!"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_user_data_isolation():
    second = register(name="Jamie Lee", username="jamie", email="jamie@example.com")
    assert second.status_code == 201
    login_a = client.post("/api/auth/login", json={"identifier": "alex", "password": "StrongPass123!"}).json()
    login_b = client.post("/api/auth/login", json={"identifier": "jamie", "password": "StrongPass123!"}).json()

    headers_a = {"Authorization": f"Bearer {login_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {login_b['access_token']}"}
    notifications_a = client.get("/api/notifications", headers=headers_a).json()
    notifications_b = client.get("/api/notifications", headers=headers_b).json()
    assert any(item["title"] == "Welcome to FocusFlow" for item in notifications_a)
    assert any(item["title"] == "Welcome to FocusFlow" for item in notifications_b)
    assert notifications_a[0]["id"] != notifications_b[0]["id"]
    create = client.post("/api/tasks", headers=headers_a, json={"title": "Private task", "duration_minutes": 30})
    assert create.status_code == 201
    task_id = create.json()["id"]

    assert client.get("/api/tasks", headers=headers_b).json() == []
    assert client.patch(f"/api/tasks/{task_id}", headers=headers_b, json={"completed": True}).status_code == 404
    own_notifications = client.get("/api/notifications", headers=headers_a).json()
    other_notifications = client.get("/api/notifications", headers=headers_b).json()
    assert any(item["title"] == "Task added" for item in own_notifications)
    assert not any(item["title"] == "Task added" for item in other_notifications)


def test_task_email_notification_does_not_block_task_operations():
    login = client.post(
        "/api/auth/login",
        json={"identifier": "alex", "password": "StrongPass123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    created = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "title": "Gmail notification task",
            "duration_minutes": 30,
            "email_reminder": True,
        },
    )
    assert created.status_code == 201

    task_id = created.json()["id"]
    completed = client.patch(
        f"/api/tasks/{task_id}",
        headers=headers,
        json={"completed": True},
    )
    assert completed.status_code == 200
    assert completed.json()["completed"] is True
