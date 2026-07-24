# Pet Store AI

Pet-care RAG chatbot with a public chat interface, FastAPI backend, and a local-only developer dashboard.

## Phase 0

Run the backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then check `http://localhost:8010/health`.

Create or verify the development Pinecone index (after copying `.env.example` to
`.env` and adding `PINECONE_API_KEY`):

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\check_pinecone.py
```

Run either frontend with `npm run dev` from its own directory.

## Free deployment (Phase 6)

Deploy only `backend/` to a **Render Free** web service using `render.yaml`.
Set `PINECONE_API_KEY` and `GEMINI_API_KEY` as secrets. After the Vercel chat
URL is known, set `CORS_ORIGINS` to that exact URL.

Deploy only `chat-ui/` to Vercel, set its `BACKEND_URL` build environment
variable to the Render API URL, then redeploy the frontend.

`dev-dashboard/` has no Render or Vercel configuration and stays local-only.
Uploaded documents and their dashboard metadata are stored in Pinecone alongside their vectors, so they persist across Render Free restarts. No local SQLite or PostgreSQL database is required.
