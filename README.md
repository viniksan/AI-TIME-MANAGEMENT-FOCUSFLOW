# FocusFlow — AI Time Management

FocusFlow is a personalized task and productivity dashboard with a Next.js frontend and a FastAPI backend. It includes account registration and login, user-isolated tasks and schedules, productivity analytics, an in-app notification center, and integration with the project's pretrained productivity model.

## Requirements

- Node.js 20+
- Python 3.12

## Run locally

Install frontend dependencies:

```powershell
npm install
```

Install backend dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Start the API in one terminal:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Start the web app in a second terminal:

```powershell
npm run dev
```

Open http://localhost:3000. The API documentation is available at http://127.0.0.1:8000/docs.

## Configuration

The app uses SQLite by default and creates `time_management.db` in the project directory. Keep local database files and environment files private; they are excluded by `.gitignore`.

Copy `.env.example` to `.env.local` to configure the API URL, a strong `JWT_SECRET_KEY`, or optional Gmail SMTP notifications. Gmail uses a server-side Gmail App Password. In-app notifications work without Gmail.

## Productivity model

The API loads `ml/models/productivity_model.joblib` when present. Its training source and dataset are under `ml/`.

## Validation

Run backend tests:

```powershell
python -m pytest -q
```

Build the frontend:

```powershell
npm run build
```
