# Local Educational Centre Scheduler

Local browser app for generating a recurring weekly schedule for individual educational-centre sessions.

## What it does

- Stores students, staff, rooms, availability windows, and required sessions locally in SQLite.
- Generates a reusable weekly schedule with OR-Tools CP-SAT.
- Enforces 40-minute sessions, staff availability, student availability, exact room assignments, and no double-booking.
- Supports hard back-to-back chains for students who need consecutive sessions.
- Lets admins lock generated sessions and regenerate the rest.

## Stack

- Backend: FastAPI, SQLite, OR-Tools
- Frontend: Vite, React, TypeScript
- Tests: pytest

## Run locally

Install backend dependencies:

```powershell
uv sync
```

Install frontend dependencies:

```powershell
npm --prefix frontend install
```

Start the backend API:

```powershell
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend:

```powershell
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`.

## Test

```powershell
uv run pytest
npm --prefix frontend run build
```

## License

MIT
