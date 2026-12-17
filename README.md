# JUSTICE-GPT Cyber

A modular FastAPI and React cybersecurity AI platform with remote model integration, persistent ChromaDB retrieval, guarded reconnaissance, and defensive vulnerability analysis.

## Local development

### Backend

```powershell
cd C:\Users\ADMIN\JUSTICE-GPT
.\venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8001
```

### Frontend

```powershell
cd C:\Users\ADMIN\JUSTICE-GPT\frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The local API runs on `http://127.0.0.1:8001`.

## Configuration and sign-in

Copy `.env.example` to `.env`, then configure the model provider and Supabase Auth settings. The frontend signs users in through Supabase; it never asks for or stores a shared API token. The backend validates each Supabase session and only grants API access to IDs listed in `SUPABASE_ALLOWED_USER_IDS`.

Create a Supabase project, enable email/password sign-in, and add its project URL and **anon/public** key to the backend environment. Set `SUPABASE_ALLOWED_USER_IDS` to a comma-separated list of approved Supabase user UUIDs. Public account registration is available in the UI, but new accounts remain blocked from the API until an administrator adds their UUID. Never expose a Supabase service-role key in the frontend.

For local development, create `frontend/.env.local` from `frontend/.env.example` and set `VITE_API_BASE`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`. The API origin must be included in `CORS_ALLOWED_ORIGINS`; `https://johnjusticeee.github.io` is allowed by default.

For GitHub Pages, add these repository Actions secrets so the published build can connect to the API and Supabase:

- `VITE_API_BASE`
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`

Set the backend's `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_ALLOWED_USER_IDS`, `MODEL_API_KEY`, and other provider values as private deployment environment variables. The Supabase anon key is designed for browser use; the model provider key and any service-role key must remain server-side.

The existing `.env` and ChromaDB files are ignored and are not rewritten by application setup.

## API endpoints

- `GET /health`
- `GET /api/v1/auth/session`
- `POST /api/v1/chat`
- `GET /api/v1/knowledge/status`
- `POST /api/v1/security/reconnaissance`
- `POST /api/v1/security/vulnerability-analysis`
- `POST /api/v1/terminal/execute`

All `/api/` routes require a valid Supabase access session and an approved user ID. Security operations also require explicit authorization confirmation in the request body.

## Docker

```powershell
copy .env.example .env
# Replace placeholder credentials in .env
docker compose up --build
```

Frontend: `http://localhost:5173`  
Backend: `http://localhost:8000`

## Tests

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Security boundary

JUSTICE-GPT is a general-purpose assistant with guarded defensive security tools. Passive reconnaissance is limited to public targets and performs DNS resolution only. The terminal runs arbitrary PowerShell commands on the backend host after account approval and explicit authorization; it is unavailable in the hosted Linux image. Approve only trusted user UUIDs, keep model provider credentials private, and review target authorization before using security operations.
