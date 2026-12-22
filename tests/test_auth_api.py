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
    assert "gmail" not in first.json()["message"].lower()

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


def test_task_create_and_complete_with_in_app_notifications():
    login = client.post(
        "/api/auth/login",
        json={"identifier": "alex", "password": "StrongPass123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    created = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "title": "Focus session task",
            "duration_minutes": 30,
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
    notifications = client.get("/api/notifications", headers=headers).json()
    assert any(item["title"] == "Task completed" for item in notifications)


def test_single_admin_access_and_user_db_view():
    status_res = client.get("/api/admin/status")
    assert status_res.status_code == 200
    assert status_res.json()["admin_exists"] is True

    # Admin registration is permanently disabled
    reg_res = client.post("/api/admin/register", json={
        "full_name": "Second Admin",
        "username": "secondadmin",
        "email": "second@example.com",
        "password": "StrongPassword123",
        "confirm_password": "StrongPassword123",
    })
    assert reg_res.status_code == 403

    # Regular user is blocked from admin endpoints
    user_login = client.post(
        "/api/auth/login",
        json={"identifier": "alex", "password": "StrongPass123!"},
    ).json()
    user_headers = {"Authorization": f"Bearer {user_login['access_token']}"}
    assert client.get("/api/admin/overview", headers=user_headers).status_code == 403
    assert client.get("/api/admin/users", headers=user_headers).status_code == 403

    # Admin login with viniksan / jarvis
    admin_login = client.post(
        "/api/auth/login",
        json={"identifier": "viniksan", "password": "jarvis"},
    )
    assert admin_login.status_code == 200
    admin_data = admin_login.json()
    assert admin_data["user"]["is_admin"] is True
    assert admin_data["user"]["public_id"] == "ADMIN001"
    admin_headers = {"Authorization": f"Bearer {admin_data['access_token']}"}

    # Admin can view overview, all users, and individual user database
    overview = client.get("/api/admin/overview", headers=admin_headers)
    assert overview.status_code == 200
    assert overview.json()["total_users"] >= 3

    users = client.get("/api/admin/users", headers=admin_headers)
    assert users.status_code == 200
    assert all("password_hash" not in u for u in users.json())

    admin_id = admin_data["user"]["id"]
    assert client.delete(f"/api/admin/users/{admin_id}", headers=admin_headers).status_code == 400
    assert client.patch(
        f"/api/admin/users/{admin_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    ).status_code == 400

    jamie = next(u for u in users.json() if u["username"] == "jamie")
    detail = client.get(f"/api/admin/users/{jamie['id']}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["user"]["username"] == "jamie"

    tasks = client.get("/api/admin/tasks", headers=admin_headers)
    assert tasks.status_code == 200
    assert any(t["owner_username"] == "alex" for t in tasks.json())

