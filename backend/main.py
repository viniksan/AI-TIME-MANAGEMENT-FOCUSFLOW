from datetime import date, datetime, timedelta, timezone
import logging
import os
from pathlib import Path

import joblib
import pandas as pd
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env.local")

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from .auth import (
    SECRET_KEY,
    ALGORITHM,
    create_access_token,
    create_reset_token,
    get_current_admin,
    get_current_user,
    hash_password,
    verify_password,
)
from .database import Base, engine, get_db, SessionLocal
from .models import AppNotification, RevokedToken, Schedule, Task, TimeEntry, User
from .schemas import (
    AdminRegisterRequest,
    AdminUserStatusUpdate,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ScheduleCreate,
    ScheduleResponse,
    TaskCreate,
    TaskResponse,
    TaskUpdate,
    TimeEntryCreate,
    TokenResponse,
    UserResponse,
)

app = FastAPI(title="FocusFlow Time Management API", version="1.0.0")
bearer_scheme = HTTPBearer(auto_error=False)
allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

if str(engine.url).startswith("sqlite"):
    with engine.begin() as connection:
        user_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(users)")).fetchall()
        }
        if "is_admin" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT 0"))
        if "phone" not in user_columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN phone VARCHAR(20)"))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "viniksan").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "jarvis")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "viniksan@example.com").strip().lower()
AUTO_SEED_ADMIN = os.getenv("AUTO_SEED_ADMIN", "true").strip().lower() == "true"


def seed_single_admin() -> None:
    if not AUTO_SEED_ADMIN:
        return
    db = SessionLocal()
    try:
        existing_admin = db.query(User).filter(User.is_admin.is_(True)).first()
        if existing_admin:
            updated = False
            if existing_admin.username != ADMIN_USERNAME:
                existing_admin.username = ADMIN_USERNAME
                updated = True
            if existing_admin.public_id != "ADMIN001":
                existing_admin.public_id = "ADMIN001"
                updated = True
            if not existing_admin.is_active:
                existing_admin.is_active = True
                updated = True
            if not verify_password(ADMIN_PASSWORD, existing_admin.password_hash):
                existing_admin.password_hash = hash_password(ADMIN_PASSWORD)
                updated = True
            if updated:
                db.commit()
            return
        existing_user = db.query(User).filter(
            or_(User.username == ADMIN_USERNAME, User.email == ADMIN_EMAIL)
        ).first()
        if existing_user:
            existing_user.is_admin = True
            existing_user.username = ADMIN_USERNAME
            existing_user.password_hash = hash_password(ADMIN_PASSWORD)
            existing_user.public_id = "ADMIN001"
            existing_user.is_active = True
            db.commit()
            return
        admin = User(
            public_id="ADMIN001",
            full_name="Viniksan",
            username=ADMIN_USERNAME,
            email=ADMIN_EMAIL,
            password_hash=hash_password(ADMIN_PASSWORD),
            is_admin=True,
            is_active=True,
        )
        db.add(admin)
        db.commit()
    finally:
        db.close()


seed_single_admin()

MODEL_PATH = PROJECT_ROOT / "ml" / "models" / "productivity_model.joblib"
try:
    ml_model = joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None
except (ImportError, ModuleNotFoundError, TypeError, ValueError) as exc:
    # A model trained with another scikit-learn version must not prevent the API
    # from starting; recommendations have a non-ML fallback below.
    logging.warning("Could not load productivity model at %s: %s", MODEL_PATH, exc)
    ml_model = None


def get_next_public_id(db: Session) -> str:
    ids = [row[0] for row in db.query(User.public_id).filter(User.public_id.like("ATM%")).all()]
    highest = 10000
    for public_id in ids:
        suffix = public_id[3:]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return f"ATM{highest + 1:05d}"


def add_app_notification(db: Session, user_id: int, title: str, message: str) -> None:
    db.add(AppNotification(user_id=user_id, title=title, message=message))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    if db.query(User).filter(or_(User.username == payload.username.lower(), User.email == payload.email.lower())).first():
        raise HTTPException(status_code=409, detail="Username or email is already registered")

    user = User(
        public_id=get_next_public_id(db),
        full_name=payload.full_name.strip(),
        username=payload.username.lower(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    add_app_notification(
        db,
        user.id,
        "Welcome to FocusFlow",
        f"Hi {user.full_name}, your account is ready. Your User ID is {user.public_id}.",
    )
    db.commit()
    return {"message": "Registration successful.", "user": UserResponse.model_validate(user)}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    identifier = payload.identifier.strip().lower()
    user = db.query(User).filter(
        or_(User.public_id == payload.identifier.strip().upper(), User.username == identifier, User.email == identifier)
    ).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token, expires_in = create_access_token(user, payload.remember_me)
    return {
        "access_token": token,
        "expires_in": expires_in,
        "user": UserResponse.model_validate(user),
    }


@app.post("/api/auth/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user:
        token = create_reset_token(user)
        return {"message": "If the email exists, a password reset token was generated", "reset_token": token}
    return {"message": "If the email exists, a password reset token was generated"}


@app.post("/api/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    try:
        claims = jwt.decode(payload.token, SECRET_KEY, algorithms=[ALGORITHM])
        if claims.get("purpose") != "password-reset":
            raise JWTError()
        user = db.query(User).filter(User.id == int(claims["sub"])).first()
    except (JWTError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    if not user:
        raise HTTPException(status_code=400, detail="Invalid reset token")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password reset successful"}


@app.get("/api/auth/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@app.get("/api/notifications")
def list_app_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifications = (
        db.query(AppNotification)
        .filter(AppNotification.user_id == current_user.id)
        .order_by(AppNotification.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": item.id,
            "title": item.title,
            "message": item.message,
            "created_at": item.created_at.isoformat(),
            "read": item.read_at is not None,
        }
        for item in notifications
    ]


@app.patch("/api/notifications/{notification_id}/read")
def mark_app_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(AppNotification).filter(
        AppNotification.id == notification_id,
        AppNotification.user_id == current_user.id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found")
    if item.read_at is None:
        item.read_at = datetime.utcnow()
        db.commit()
    return {"message": "Notification marked as read"}


@app.post("/api/auth/logout")
def logout(
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        jti = payload.get("jti")
        expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).replace(tzinfo=None)
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
        db.commit()
    return {"message": "Logged out"}


@app.get("/api/tasks", response_model=list[TaskResponse])
def list_tasks(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = db.query(Task).filter(Task.user_id == current_user.id).order_by(Task.created_at.desc()).all()
    return [
        {
            "id": task.id,
            "title": task.title,
            "category": task.category,
            "priority": task.priority,
            "duration_minutes": task.duration_minutes,
            "completed": task.completed,
            "due_date": task.due_date,
            "created_at": task.created_at.isoformat(),
        }
        for task in tasks
    ]


@app.post("/api/tasks", response_model=TaskResponse, status_code=201)
def create_task(payload: TaskCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = Task(user_id=current_user.id, **payload.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    add_app_notification(
        db,
        current_user.id,
        "Task added",
        f"'{task.title}' was added to your task list.",
    )
    db.commit()
    return {
        "id": task.id,
        "title": task.title,
        "category": task.category,
        "priority": task.priority,
        "duration_minutes": task.duration_minutes,
        "completed": task.completed,
        "due_date": task.due_date,
        "created_at": task.created_at.isoformat(),
    }


@app.patch("/api/tasks/{task_id}", response_model=TaskResponse)
def update_task(task_id: int, payload: TaskUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    changes = payload.model_dump(exclude_unset=True)
    marked_completed = False
    if "completed" in changes:
        marked_completed = not task.completed and changes["completed"] is True
        task.completed = changes["completed"]
        task.completed_at = datetime.utcnow() if task.completed else None
        changes.pop("completed")
    for key, value in changes.items():
        setattr(task, key, value)
    db.commit()
    db.refresh(task)
    if marked_completed:
        add_app_notification(
            db,
            current_user.id,
            "Task completed",
            f"Great work! '{task.title}' is complete.",
        )
        db.commit()
    return {
        "id": task.id,
        "title": task.title,
        "category": task.category,
        "priority": task.priority,
        "duration_minutes": task.duration_minutes,
        "completed": task.completed,
        "due_date": task.due_date,
        "created_at": task.created_at.isoformat(),
    }


@app.delete("/api/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
    return None


@app.get("/api/schedules", response_model=list[ScheduleResponse])
def list_schedules(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    return db.query(Schedule).filter(
        Schedule.user_id == current_user.id,
        Schedule.schedule_date >= today,
    ).order_by(Schedule.schedule_date, Schedule.start_time).all()


@app.post("/api/schedules", response_model=ScheduleResponse, status_code=201)
def create_schedule(payload: ScheduleCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="End time must be after start time")
    schedule = Schedule(user_id=current_user.id, **payload.model_dump())
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


@app.post("/api/time-entries")
def add_time_entry(payload: TimeEntryCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.task_id is not None:
        owned_task = db.query(Task).filter(Task.id == payload.task_id, Task.user_id == current_user.id).first()
        if not owned_task:
            raise HTTPException(status_code=404, detail="Task not found")
    entry = TimeEntry(user_id=current_user.id, **payload.model_dump())
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return {"id": entry.id, "minutes": entry.minutes, "entry_date": entry.entry_date}


@app.get("/api/dashboard")
def dashboard(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    tasks = db.query(Task).filter(Task.user_id == current_user.id).all()
    total = len(tasks)
    completed = sum(1 for task in tasks if task.completed)
    pending = total - completed
    overdue = sum(
        1 for task in tasks
        if not task.completed and task.due_date is not None and task.due_date < today
    )
    productivity = round((completed / total * 100) if total else 68)

    weekly = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_tasks = [task for task in tasks if task.created_at.date() <= day]
        day_completed = sum(1 for task in day_tasks if task.completed and task.completed_at and task.completed_at.date() <= day)
        weekly.append({
            "date": day.isoformat(),
            "label": day.strftime("%a"),
            "score": round((day_completed / len(day_tasks) * 100) if day_tasks else 62),
        })

    schedules = db.query(Schedule).filter(
        Schedule.user_id == current_user.id,
        Schedule.schedule_date == today,
    ).order_by(Schedule.start_time).all()
    today_minutes = sum(
        entry.minutes for entry in db.query(TimeEntry).filter(
            TimeEntry.user_id == current_user.id,
            TimeEntry.entry_date == today,
        ).all()
    )

    recommendations = []
    if overdue:
        recommendations.append(f"Reschedule {overdue} overdue task{'s' if overdue != 1 else ''} before adding new work.")
    if pending:
        recommendations.append("Start with one high-priority task using a 25-minute focus block.")
    recommendations.append("Protect a distraction-free block and track actual focus time.")

    return {
        "user": UserResponse.model_validate(current_user),
        "date": today.isoformat(),
        "productivity_score": productivity,
        "total_tasks": total,
        "completed_tasks": completed,
        "pending_tasks": pending,
        "overdue_tasks": overdue,
        "today_minutes": today_minutes,
        "today_schedule": [
            {
                "id": item.id,
                "title": item.title,
                "start_time": item.start_time.isoformat(),
                "end_time": item.end_time.isoformat(),
                "notes": item.notes,
            }
            for item in schedules
        ],
        "weekly_productivity": weekly,
        "recommendations": recommendations,
    }


@app.get("/api/predictions/productivity")
def predict_productivity(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pending_tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.completed.is_(False)).count()
    completed_tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.completed.is_(True)).count()
    features = pd.DataFrame([{
        "user_role": "Employee",
        "department": "General",
        "work_start_hour": 9,
        "work_end_hour": 17,
        "preferred_focus_period": "Morning",
        "daily_work_capacity_hours": 7,
        "task_type": "General",
        "task_priority": "High" if pending_tasks >= completed_tasks else "Medium",
        "task_complexity_1_to_5": 3,
        "planned_duration_minutes": 60,
    }])
    if ml_model is not None:
        try:
            level = str(ml_model.predict(features)[0])
            probabilities = ml_model.predict_proba(features)[0]
            score = int(round(max(probabilities) * 100))
        except Exception:
            level = "Medium"
            score = 68
    else:
        level = "Medium"
        score = 68
    return {
        "level": level,
        "confidence": score,
        "model": "Random Forest Productivity Model",
        "training_accuracy": 0.59,
    }


@app.get("/api/admin/status")
def admin_status(db: Session = Depends(get_db)):
    exists = db.query(User).filter(User.is_admin.is_(True)).first() is not None
    return {"admin_exists": exists}


@app.post("/api/admin/register", status_code=status.HTTP_403_FORBIDDEN)
def register_admin(_payload: AdminRegisterRequest):
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Admin registration is disabled. Sign in with the configured admin credentials.",
    )


@app.get("/api/admin/overview")
def admin_overview(_admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active.is_(True)).count()
    total_tasks = db.query(Task).count()
    completed_tasks = db.query(Task).filter(Task.completed.is_(True)).count()
    total_schedules = db.query(Schedule).count()
    total_notifications = db.query(AppNotification).count()
    total_minutes = db.query(func.coalesce(func.sum(TimeEntry.minutes), 0)).scalar() or 0
    return {
        "total_users": total_users,
        "active_users": active_users,
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "pending_tasks": total_tasks - completed_tasks,
        "total_schedules": total_schedules,
        "total_notifications": total_notifications,
        "total_focus_minutes": int(total_minutes),
    }


@app.get("/api/admin/users")
def admin_list_users(_admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.is_admin.desc(), User.created_at.desc()).all()
    results = []
    for user in users:
        task_count = db.query(Task).filter(Task.user_id == user.id).count()
        completed_count = db.query(Task).filter(Task.user_id == user.id, Task.completed.is_(True)).count()
        schedule_count = db.query(Schedule).filter(Schedule.user_id == user.id).count()
        focus_minutes = db.query(func.coalesce(func.sum(TimeEntry.minutes), 0)).filter(TimeEntry.user_id == user.id).scalar() or 0
        results.append({
            "id": user.id,
            "public_id": user.public_id,
            "full_name": user.full_name,
            "username": user.username,
            "email": user.email,
            "phone": user.phone,
            "is_admin": user.is_admin,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat(),
            "task_count": task_count,
            "completed_tasks": completed_count,
            "schedule_count": schedule_count,
            "focus_minutes": int(focus_minutes),
        })
    return results


@app.get("/api/admin/users/{user_id}")
def admin_user_detail(user_id: int, _admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    tasks = db.query(Task).filter(Task.user_id == user.id).order_by(Task.created_at.desc()).all()
    schedules = db.query(Schedule).filter(Schedule.user_id == user.id).order_by(Schedule.schedule_date.desc(), Schedule.start_time).all()
    notifications = db.query(AppNotification).filter(AppNotification.user_id == user.id).order_by(AppNotification.created_at.desc()).limit(50).all()
    entries = db.query(TimeEntry).filter(TimeEntry.user_id == user.id).order_by(TimeEntry.entry_date.desc()).limit(50).all()
    return {
        "user": {
            "id": user.id,
            "public_id": user.public_id,
            "full_name": user.full_name,
            "username": user.username,
            "email": user.email,
            "phone": user.phone,
            "is_admin": user.is_admin,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat(),
        },
        "tasks": [
            {
                "id": task.id,
                "title": task.title,
                "category": task.category,
                "priority": task.priority,
                "duration_minutes": task.duration_minutes,
                "completed": task.completed,
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "created_at": task.created_at.isoformat(),
            }
            for task in tasks
        ],
        "schedules": [
            {
                "id": item.id,
                "title": item.title,
                "schedule_date": item.schedule_date.isoformat(),
                "start_time": item.start_time.isoformat(),
                "end_time": item.end_time.isoformat(),
                "notes": item.notes,
            }
            for item in schedules
        ],
        "notifications": [
            {
                "id": item.id,
                "title": item.title,
                "message": item.message,
                "created_at": item.created_at.isoformat(),
                "read": item.read_at is not None,
            }
            for item in notifications
        ],
        "time_entries": [
            {
                "id": entry.id,
                "task_id": entry.task_id,
                "minutes": entry.minutes,
                "entry_date": entry.entry_date.isoformat(),
            }
            for entry in entries
        ],
    }


@app.get("/api/admin/tasks")
def admin_list_tasks(_admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(Task, User)
        .join(User, Task.user_id == User.id)
        .order_by(Task.created_at.desc())
        .all()
    )
    return [
        {
            "id": task.id,
            "title": task.title,
            "category": task.category,
            "priority": task.priority,
            "duration_minutes": task.duration_minutes,
            "completed": task.completed,
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "created_at": task.created_at.isoformat(),
            "owner_id": owner.id,
            "owner_public_id": owner.public_id,
            "owner_username": owner.username,
            "owner_name": owner.full_name,
        }
        for task, owner in rows
    ]


@app.get("/api/admin/schedules")
def admin_list_schedules(_admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(Schedule, User)
        .join(User, Schedule.user_id == User.id)
        .order_by(Schedule.schedule_date.desc(), Schedule.start_time)
        .all()
    )
    return [
        {
            "id": item.id,
            "title": item.title,
            "schedule_date": item.schedule_date.isoformat(),
            "start_time": item.start_time.isoformat(),
            "end_time": item.end_time.isoformat(),
            "notes": item.notes,
            "owner_id": owner.id,
            "owner_public_id": owner.public_id,
            "owner_username": owner.username,
            "owner_name": owner.full_name,
        }
        for item, owner in rows
    ]


@app.get("/api/admin/notifications")
def admin_list_notifications(_admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(AppNotification, User)
        .join(User, AppNotification.user_id == User.id)
        .order_by(AppNotification.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": item.id,
            "title": item.title,
            "message": item.message,
            "created_at": item.created_at.isoformat(),
            "read": item.read_at is not None,
            "owner_id": owner.id,
            "owner_public_id": owner.public_id,
            "owner_username": owner.username,
            "owner_name": owner.full_name,
        }
        for item, owner in rows
    ]


@app.patch("/api/admin/users/{user_id}/status")
def admin_update_user_status(
    user_id: int,
    payload: AdminUserStatusUpdate,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.is_admin or target.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate the admin account")
    target.is_active = payload.is_active
    db.commit()
    return {"message": "User status updated", "is_active": target.is_active}


@app.delete("/api/admin/users/{user_id}", status_code=204)
def admin_delete_user(
    user_id: int,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.is_admin or target.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete the admin account")
    db.delete(target)
    db.commit()
    return None
