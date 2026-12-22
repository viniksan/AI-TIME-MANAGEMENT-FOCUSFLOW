from datetime import date, time
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1)
    password: str
    remember_me: bool = False


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserResponse"


class UserResponse(BaseModel):
    id: int
    public_id: str
    full_name: str
    username: str
    email: str
    phone: str | None = None
    is_admin: bool = False
    is_active: bool = True

    model_config = {"from_attributes": True}


class AdminRegisterRequest(BaseModel):
    full_name: str = Field(default="Viniksan", min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    confirm_password: str


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    category: str = Field(default="General", max_length=80)
    priority: str = Field(default="Medium", pattern=r"^(High|Medium|Low)$")
    duration_minutes: int = Field(default=60, ge=5, le=1440)
    due_date: date | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, max_length=80)
    priority: str | None = Field(default=None, pattern=r"^(High|Medium|Low)$")
    duration_minutes: int | None = Field(default=None, ge=5, le=1440)
    due_date: date | None = None
    completed: bool | None = None


class TaskResponse(BaseModel):
    id: int
    title: str
    category: str
    priority: str
    duration_minutes: int
    completed: bool
    due_date: date | None
    created_at: str

    model_config = {"from_attributes": True}


class ScheduleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    schedule_date: date
    start_time: time
    end_time: time
    notes: str | None = None


class ScheduleResponse(BaseModel):
    id: int
    title: str
    schedule_date: date
    start_time: time
    end_time: time
    notes: str | None

    model_config = {"from_attributes": True}


class TimeEntryCreate(BaseModel):
    task_id: int | None = None
    minutes: int = Field(ge=1, le=1440)
    entry_date: date


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)
