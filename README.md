# AI Second Brain (WorkMind)

An AI-powered personal knowledge and productivity assistant. It combines a **FastAPI + PostgreSQL** backend (with vector embeddings for RAG/semantic search), a **React + TypeScript (Vite)** frontend dashboard, and an optional **Windows background activity watcher** that tracks foreground app/window usage and syncs it to the backend.

## Features

- **Auth** — email/password signup & login (JWT-based)
- **Projects** — organize work into projects
- **Documents** — upload files (PDF, DOCX, XLSX, etc.), which are ingested and embedded for retrieval
- **Chat (RAG)** — ask questions and get answers grounded in your ingested documents, powered by Google Gemini (or OpenAI)
- **Sessions & Activities** — track work sessions and (on Windows) automatically log active window/app usage via `watcher.py`
- **Privacy controls** — endpoints for managing what's tracked/stored
- **Settings** — manage provider/API key configuration

## Tech Stack

| Layer      | Technology |
|------------|------------|
| Backend    | FastAPI, SQLAlchemy (async), Alembic, PostgreSQL + `pgvector` |
| AI/RAG     | Google Generative AI (Gemini) — embeddings + chat, PyMuPDF / python-docx / pandas for document parsing |
| Auth       | JWT (`python-jose`), `passlib`/`bcrypt` password hashing |
| Frontend   | React 19, TypeScript, Vite, lucide-react icons |
| Watcher    | Python script using `watchdog` + Win32 APIs (Windows only) |

## Project Structure

```
New folder/
├── backend/
│   ├── app/
│   │   ├── api/v1/        # Route handlers: auth, projects, documents, chat, sessions, activities, privacy, settings
│   │   ├── core/           # config.py (settings/env), database.py, security.py
│   │   ├── models/         # SQLAlchemy models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── services/       # embeddings, ingestion, RAG, search, summarizer
│   │   └── main.py         # FastAPI app entrypoint
│   ├── alembic/             # DB migrations
│   ├── requirements.txt
│   ├── watcher.py           # Windows background activity tracker (optional)
│   ├── test_api.py / test_db.py
├── frontend/
│   ├── src/
│   │   ├── App.tsx          # Main dashboard UI
│   │   ├── main.tsx
│   │   └── ...
│   ├── package.json
│   └── vite.config.ts
```

## Prerequisites

- **Python 3.11+** (project was built/tested with 3.14)
- **Node.js 18+** and npm
- **PostgreSQL** with the **`pgvector`** extension available (a plain PL/pgSQL fallback for cosine similarity is auto-created at startup if `pgvector` isn't set up, but installing the extension is recommended)
- A **Google Gemini API key** (default LLM/embedding provider), or an OpenAI key if you switch providers

## 1. Backend Setup

```bash
cd backend

# Create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Configure environment variables

Create a `backend/.env` file (this project uses `pydantic-settings`, which reads from `.env` automatically):

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/ai_second_brain
SYNC_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ai_second_brain

SECRET_KEY=change_this_to_a_long_random_string
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=10080

GEMINI_API_KEY=your_gemini_api_key_here
OPENAI_API_KEY=your_openai_api_key_here

LLM_PROVIDER=gemini
EMBEDDING_PROVIDER=gemini

ENCRYPTION_KEY=your_32_byte_urlsafe_base64_fernet_key
```

> ⚠️ **Important:** the checked-in `config.py` has hardcoded defaults for `SECRET_KEY` and `ENCRYPTION_KEY`. Replace these with your own secrets before using this beyond local testing — do not deploy with the defaults.

### Create the database

```bash
# Using psql, create the database referenced in DATABASE_URL:
createdb ai_second_brain
# or: psql -U postgres -c "CREATE DATABASE ai_second_brain;"
```

### Run migrations

```bash
alembic upgrade head
```

### Start the backend server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API base URL: `http://localhost:8000/api/v1`
- Interactive API docs (Swagger): `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

This starts the Vite dev server (default `http://localhost:5173`). The frontend is hardcoded to call the API at `http://localhost:8000/api/v1` (see `src/App.tsx`), so make sure the backend is running on port 8000, or update that constant if you change the backend port.

Other useful frontend scripts:

```bash
npm run build     # type-check + production build (outputs to dist/)
npm run preview   # preview the production build locally
npm run lint       # run oxlint
```

## 3. Optional: Activity Watcher (Windows only)

`backend/watcher.py` tracks your active window/process in the background and reports sessions to the API. It relies on Win32 APIs, so it only runs on Windows.

```bash
cd backend
# with your venv activated
python watcher.py --email you@example.com --password yourpassword --url http://localhost:8000
```

## Typical First-Run Checklist

1. Start PostgreSQL and create the `ai_second_brain` database.
2. Set up `backend/.env` with your database URL, secrets, and `GEMINI_API_KEY`.
3. `pip install -r requirements.txt` and `alembic upgrade head` in `backend/`.
4. `uvicorn app.main:app --reload` to start the API on port 8000.
5. `npm install && npm run dev` in `frontend/` to start the UI.
6. Open the frontend URL, sign up for an account, create a project, upload a document, and start chatting.

## Notes

- CORS is currently wide open (`allow_origins=["*"]`) for local development — tighten this before any production deployment.
- The backend auto-creates a `cosine_similarity` SQL function at startup as a fallback for environments without the `pgvector` extension.
- Compiled `__pycache__` and `.venv`/`node_modules` folders were included in the uploaded zip; they are not needed and can be deleted from your working copy (they'll regenerate automatically).

