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

## Configuration

Copy `.env.example` to `.env`, then configure the model and embedding provider credentials. Set `JUSTICE_API_TOKEN` to a long random secret; the frontend asks for it on first API use and keeps it in browser storage. API routes return `503` until a token is configured.

Generate a token in PowerShell with:

```powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
```

The existing `.env` and ChromaDB files are ignored and are not rewritten by the application setup.

## API endpoints

- `GET /health`
- `POST /api/v1/chat`
- `GET /api/v1/knowledge/status`
- `POST /api/v1/security/reconnaissance`
- `POST /api/v1/security/vulnerability-analysis`
- `POST /api/v1/terminal/execute`

All `/api/` routes require `Authorization: Bearer <JUSTICE_API_TOKEN>`. The security endpoints also require explicit authorization confirmation in the request body.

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

## Live global server census

Global server search is passive and requires credentials for Censys or Shodan:

```dotenv
GLOBAL_ASSET_PROVIDER=censys
CENSYS_API_ID=replace-with-censys-id
CENSYS_API_SECRET=replace-with-censys-secret
GLOBAL_ASSET_LIMIT=100
```

Or:

```dotenv
GLOBAL_ASSET_PROVIDER=shodan
SHODAN_API_KEY=replace-with-shodan-key
GLOBAL_ASSET_LIMIT=100
```

The Global Operations search displays provider-returned public hosts with location metadata. It does not claim to enumerate every server on the Internet, perform an unrestricted world scan, or provide server load or traffic measurements.

## Security boundary

JUSTICE-GPT is intended for authorized cybersecurity work. Passive reconnaissance is limited to public targets and performs DNS resolution only. The API token is an administrator credential: keep it private and share it only with trusted operators. The dashboard terminal accepts arbitrary PowerShell commands after API authentication and authorization confirmation; the hosted Linux image does not include PowerShell, so terminal commands are unavailable there. Set `JUSTICE_API_TOKEN` and the model credentials as private Render environment variables before deploying the blueprint.
