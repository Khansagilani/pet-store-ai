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
