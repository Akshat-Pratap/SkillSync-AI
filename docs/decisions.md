# Architectural Decisions & Incident Log

- 2026-12-26: Created branch feat/foundation for ProveYours baseline hardening; preserving tag v1-baseline untouched.
- 2026-12-26: Created db/schema.sql defining users, claims, evidence, audits, interview_sessions, turns, reports with UUID PKs, timestamps, FKs, indexes, and RLS enabled.
- 2026-12-26: Implemented Argon2id password hashing and PyJWT token generation with 24-hour expiry in backend/auth.py.
- 2026-12-26: Created backend/db.py Supabase service-role client persisting users, sessions, turns, and reports with RLS.
- 2026-12-26: Secured /api/update_profile, /api/upload_resume, /api/chat, /api/analyze_interview with Bearer JWT tokens.
- 2026-12-26: Handled duplicate email with clear 400 error and invalid login with generic 401 error.


- 2026-12-26: Created backend/.env template and synchronized .env.example with SUPABASE_URL, SUPABASE_SERVICE_KEY, JWT_SECRET, GEMINI_API_KEY, MODEL_NAME, and ALLOWED_ORIGINS.
