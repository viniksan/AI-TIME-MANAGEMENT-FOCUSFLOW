from datetime import date, datetime, timedelta, timezone
import os
import smtplib
import asyncio
from email.message import EmailMessage
from pathlib import Path
from contextlib import asynccontextmanager

import joblib
import pandas as pd
from dotenv import load_dotenv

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
    get_current_user,
    hash_password,
    verify_password,
)
from .database import Base, engine, get_db, SessionLocal
from .models import AppNotification, RevokedToken, Schedule, Task, TimeEntry, User
from .schemas import (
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

load_dotenv(Path(__file__).resolve().parent.parent / ".env.local")


@asynccontextmanager
async def lifespan(application: FastAPI):
    reminder_worker = asyncio.create_task(run_gmail_reminder_worker())
    try:
        yield
    finally:
        reminder_worker.cancel()
        try:
            await reminder_worker
        except asyncio.CancelledError:
            pass


app = FastAPI(title="FocusFlow Time Management API", version="1.0.0", lifespan=lifespan)
bearer_scheme = HTTPBearer(auto_error=False)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

if str(engine.url).startswith("sqlite"):
    with engine.begin() as connection:
        columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(tasks)")).fetchall()
        }
        if "email_reminder" not in columns:
            connection.execute(text("ALTER TABLE tasks ADD COLUMN email_reminder BOOLEAN DEFAULT 0"))
        if "reminder_sent_at" not in columns:
            connection.execute(text("ALTER TABLE tasks ADD COLUMN reminder_sent_at DATETIME"))

MODEL_PATH = Path(__file__).resolve().parent.parent / "ml" / "models" / "productivity_model.joblib"
ml_model = joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None

MODEL_PATH = Path(__file__).resolve().parent.parent / "ml" / "models" / "productivity_model.joblib"
ml_model = joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None


def send_gmail(to_email: str, subject: str, body: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    placeholders = {"your-account@gmail.com", "your-gmail-app-password"}
    if (
        not smtp_user
        or not smtp_password
        or smtp_user in placeholders
        or smtp_password in placeholders
    ):
        raise HTTPException(
            status_code=503,
            detail="Gmail notifications are not configured. Set SMTP_USER and SMTP_PASSWORD in the server .env.local file.",
        )
    message = EmailMessage()
    message["From"] = smtp_user
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as smtp:
        smtp.starttls()
        smtp.login(smtp_user, smtp_password)
        smtp.send_message(message)


async def run_gmail_reminder_worker() -> None:
    while True:
        db = SessionLocal()
        try:
            today = date.today()
            tasks = db.query(Task).filter(
                Task.completed.is_(False),
                Task.email_reminder.is_(True),
                Task.reminder_sent_at.is_(None),
                Task.due_date.is_not(None),
                Task.due_date >= today,
            ).all()
            for task in tasks:
                owner = db.query(User).filter(User.id == task.user_id).first()
                if not owner or not owner.email:
                    continue
                if task.due_date > today + timedelta(days=1):
                    continue
                try:
                    send_gmail(
                        owner.email,
                        f"FocusFlow task due: {task.title}",
                        (
                            f"Hello {owner.full_name},\n\n"
                            f"Your task '{task.title}' is due on {task.due_date.isoformat()}.\n"
                            f"Priority: {task.priority}\n"
                            f"Duration: {task.duration_minutes} minutes\n\n"
                            "Open FocusFlow to complete or update this task."
                        ),
                    )
                    task.reminder_sent_at = datetime.utcnow()
                    db.commit()
                except (HTTPException, OSError, smtplib.SMTPException):
                    continue
        finally:
            db.close()
        await asyncio.sleep(300)


def get_next_public_id(db: Session) -> str:
    highest = db.query(func.max(User.id)).scalar() or 0
    return f"ATM{10000 + highest + 1:05d}"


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
    try:
        send_gmail(
            user.email,
            "Welcome to FocusFlow - Your AI Time Management Workspace",
            (
                f"Hello {user.full_name},\n\n"
                "Welcome to FocusFlow! Your account has been created successfully.\n\n"
                f"Your User ID: {user.public_id}\n"
                f"Username: {user.username}\n\n"
                "You can now organize tasks, view productivity insights, track schedules, "
                "and receive task reminders in Gmail.\n\n"
                "Stay focused!\n"
                "FocusFlow Team"
            ),
        )
        welcome_message = "Registration successful. A welcome email was sent."
    except HTTPException:
        welcome_message = "Registration successful. Gmail welcome email is not configured."
    except (OSError, smtplib.SMTPException):
        welcome_message = "Registration successful. Welcome email could not be sent."
    return {"message": welcome_message, "user": UserResponse.model_validate(user)}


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


@app.get("/api/notifications/status")
def notification_status(current_user: User = Depends(get_current_user)):
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    placeholders = {"your-account@gmail.com", "your-gmail-app-password"}
    configured = bool(
        smtp_user
        and smtp_password
        and smtp_user not in placeholders
        and smtp_password not in placeholders
    )
    return {
        "configured": configured,
        "recipient": current_user.email,
        "message": (
            "Gmail notifications are configured."
            if configured
            else "Gmail notifications require SMTP_USER and SMTP_PASSWORD in the server .env.local file."
        ),
    }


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
            "email_reminder": task.email_reminder,
            "reminder_sent_at": task.reminder_sent_at.isoformat() if task.reminder_sent_at else None,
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
    if task.email_reminder:
        try:
            send_gmail(
                current_user.email,
                f"New FocusFlow task: {task.title}",
                (
                    f"Hello {current_user.full_name},\n\n"
                    f"A new task was added: {task.title}\n"
                    f"Priority: {task.priority}\n"
                    f"Duration: {task.duration_minutes} minutes\n"
                    f"Due date: {task.due_date.isoformat() if task.due_date else 'No due date'}\n\n"
                    "Open FocusFlow to manage or complete this task."
                ),
            )
        except (HTTPException, OSError, smtplib.SMTPException):
            pass
    return {
        "id": task.id,
        "title": task.title,
        "category": task.category,
        "priority": task.priority,
        "duration_minutes": task.duration_minutes,
        "completed": task.completed,
        "due_date": task.due_date,
        "email_reminder": task.email_reminder,
        "reminder_sent_at": task.reminder_sent_at.isoformat() if task.reminder_sent_at else None,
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
    if marked_completed and task.email_reminder:
        try:
            send_gmail(
                current_user.email,
                f"Task completed: {task.title}",
                (
                    f"Hello {current_user.full_name},\n\n"
                    f"Great work! The task '{task.title}' has been completed.\n"
                    f"Priority: {task.priority}\n"
                    f"Duration: {task.duration_minutes} minutes\n\n"
                    "Keep up the momentum in FocusFlow."
                ),
            )
        except (HTTPException, OSError, smtplib.SMTPException):
            pass
    return {
        "id": task.id,
        "title": task.title,
        "category": task.category,
        "priority": task.priority,
        "duration_minutes": task.duration_minutes,
        "completed": task.completed,
        "due_date": task.due_date,
        "email_reminder": task.email_reminder,
        "reminder_sent_at": task.reminder_sent_at.isoformat() if task.reminder_sent_at else None,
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


@app.post("/api/tasks/{task_id}/notify")
def notify_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    send_gmail(
        current_user.email,
        f"FocusFlow reminder: {task.title}",
        (
            f"Hello {current_user.full_name},\n\n"
            f"This is a reminder for: {task.title}\n"
            f"Priority: {task.priority}\n"
            f"Duration: {task.duration_minutes} minutes\n"
            f"Due date: {task.due_date.isoformat() if task.due_date else 'No due date'}\n\n"
            "Open FocusFlow to manage or complete this task."
        ),
    )
    return {"message": f"Reminder sent to {current_user.email}"}


@app.post("/api/notifications/test")
def test_notification(current_user: User = Depends(get_current_user)):
    send_gmail(
        current_user.email,
        "FocusFlow notification test",
        f"Hello {current_user.full_name}, Gmail notifications are working for your FocusFlow account.",
    )
    return {"message": f"Test email sent to {current_user.email}"}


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
