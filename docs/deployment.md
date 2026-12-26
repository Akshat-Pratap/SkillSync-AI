# Deployment Notes for ProveYours

## 1. Backend Deployment on Render

- **Service Type**: Web Service
- **Environment**: Python 3
- **Root Directory**: `backend`
- **Build Command**:
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command**:
  ```bash
  uvicorn main:app --host 0.0.0.0 --port $PORT
  ```
- **Environment Variables**:
  | Variable Name | Purpose | Example Value |
  |---|---|---|
  | `SUPABASE_URL` | Supabase Postgres project URL | `https://fgfialnxbtkxnhlmopje.supabase.co` |
  | `SUPABASE_SERVICE_KEY` | Supabase service_role secret key (bypass RLS for API) | `eyJhbGciOi...` |
  | `JWT_SECRET` | Strong secret key for signing HS256 auth tokens | `[64-char random string]` |
  | `GEMINI_API_KEY` | Google AI Studio Gemini API key | `AIzaSy...` |
  | `MODEL_NAME` | Primary LLM model name | `gemini-4-hydrogen` |
  | `ALLOWED_ORIGINS` | Comma-separated allowed frontend CORS origins | `https://your-frontend.vercel.app,http://localhost:3000` |

---

## 2. Frontend Deployment on Vercel

- **Framework Preset**: Create React App
- **Root Directory**: `frontend`
- **Build Command**: `npm run build`
- **Output Directory**: `build`
- **Install Command**: `npm install`
- **Environment Variables**:
  | Variable Name | Purpose | Example Value |
  |---|---|---|
  | `REACT_APP_API_URL` | Base URL of deployed Render backend | `https://proveyours-backend.onrender.com` |

> Note: Ensure `REACT_APP_API_URL` does NOT have a trailing slash (e.g., `https://proveyours-backend.onrender.com`).
