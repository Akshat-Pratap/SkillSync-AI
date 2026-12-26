# Architectural Decisions & Incident Log

- 2026-12-26: Created branch feat/foundation for ProveYours baseline hardening; preserving tag v1-baseline untouched.
- 2026-12-26: Created db/schema.sql defining users, claims, evidence, audits, interview_sessions, turns, reports with UUID PKs, timestamps, FKs, indexes, and RLS enabled.
- 2026-12-26: Implemented Argon2id password hashing and PyJWT token generation with 24-hour expiry in backend/auth.py.
- 2026-12-26: Created backend/db.py Supabase service-role client persisting users, sessions, turns, and reports with RLS.
- 2026-12-26: Secured /api/update_profile, /api/upload_resume, /api/chat, /api/analyze_interview with Bearer JWT tokens.
- 2026-12-26: Handled duplicate email with clear 400 error and invalid login with generic 401 error.
- 2026-12-26: Migrated from google-generativeai to google-genai SDK using gemini-4-hydrogen with fallback to gemini-2.5-flash and low thinking budget (1024 tokens).
- 2026-12-26: Hardened resume upload: 5 MB limit, 15-page limit, pypdf safe text extraction, never storing raw file, returning 400 on scanned/empty PDFs; blueprint temporarily stored on users table until future structured claims step.
- 2026-12-26: Made interview chat stateless by storing turns in turns table and reconstructing conversation history on each request; enforced 12 turn session cap and output token cap.
- 2026-12-26: Standardized report generation using google-genai structured JSON output validated via Pydantic InterviewReportSchema with 1 automatic retry.
- 2026-12-26: Offloaded blocking SDK, PDF, and database calls from async event loop using run_in_threadpool.
- 2026-12-26: Added ALLOWED_ORIGINS CORS configuration, /api/health endpoint, daily request rate cap (100 req/user), sanitized error responses, and pinned backend/requirements.txt.
- 2026-12-26: Grounded interview report generation strictly in stored database turns: client passes only session_id, and server builds transcript from turns table.
- 2026-12-26: Refined prompt so unaddressed interviewer questions are penalised as gaps, and topics not mentioned by candidate are never credited.
- 2026-12-26: Corrected token accounting across all calls: input_tokens = prompt_tokens, output_tokens = total_tokens - prompt_tokens (including thinking tokens).
- 2026-12-26: Resolved truncation in chat calls by increasing max_output_tokens to 1000 and setting low thinking_budget (128 tokens), ensuring models terminate with FinishReason.STOP and full sentences.
- 2026-12-26: Enforced multi-tenant isolation on sessions: requesting chat or reports across foreign session IDs validates ownership against authenticated token sub and returns 404.
- 2026-12-26: Updated frontend/src/App.js to persist signed JWT in localStorage, pass Bearer header on protected API calls, reset session on logout or 401 response, pass active session_id on /api/chat and /api/analyze_interview, and rebranded visible app titles to ProveYours.
- 2026-12-26: Executed full Playwright end-to-end browser walkthrough: verified user registration, token storage, PDF resume upload, multi-turn interview with clarification prompt for vague answers, report generation grounded in database turns, and detailed analytics rendering with 0 network failures.
- 2026-12-26: Created unit test suite in backend/tests/test_foundation.py verifying password hashing, token validation, report schema validation with mocked LLM, and protected route authorization.
- 2026-12-26: Authored deployment guides for Render (backend) and Vercel (frontend) in docs/deployment.md.
- 2026-12-26: Fixed frontend error handling so user is only signed out on HTTP 401; 404, 429, and 500 errors now render clear in-app error messages while keeping user signed in.
- 2026-12-26: Upgraded fallback logic: logged explicit WARNING whenever fallback model is invoked, persisted model_used in database report rows and chat records, and surfaced model_used in the report response.








- 2026-12-26: Created backend/.env template and synchronized .env.example with SUPABASE_URL, SUPABASE_SERVICE_KEY, JWT_SECRET, GEMINI_API_KEY, MODEL_NAME, and ALLOWED_ORIGINS.
