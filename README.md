## Video Captioning AI

This project now connects the React frontend to a FastAPI backend.

### Run the backend

```bash
uv run uvicorn app:app --reload --port 8000
```

### Run the frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend calls `POST /api/captions`, and Vite proxies that request to the FastAPI server during development.
