# ZeroReject

AI pre-checker for PM-KISAN applications used by CSC operators in Gujarat, India.

## Run the API

Open a terminal at the repository root.

### Windows PowerShell

```powershell
cd api
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

### macOS / Linux

```sh
cd api
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The API health check is at `http://127.0.0.1:8000/health`. Run tests from `api/` with
`python -m pytest -q`.

## Run the web app

In a second terminal at the repository root:

### Windows PowerShell

```powershell
cd web
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

### macOS / Linux

```sh
cd web
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open `http://localhost:3000`.

All external-service connectors are MOCK-only in this phase; they do not query government or
banking systems. The API requests external verification rather than treating mock responses as
official results.
