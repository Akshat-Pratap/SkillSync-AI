import io
import os
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr
import pypdf
from dotenv import load_dotenv

from backend.auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user_claims,
)
from backend import db
from backend import ai

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("proveyours.main")

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
load_dotenv()

ALLOWED_ORIGINS_RAW = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:3000,https://skill-sync-frontend-umber.vercel.app,https://skill-sync-ai-wine-delta.vercel.app"
)
ALLOWED_ORIGINS = [orig.strip() for orig in ALLOWED_ORIGINS_RAW.split(",") if orig.strip()]

app = FastAPI(title="ProveYours API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_PDF_SIZE_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 15
MAX_TURNS_PER_SESSION = 12
DAILY_REQUEST_CAP = 100

_daily_requests: Dict[str, int] = {}


def check_daily_cap(user_id: str) -> None:
    today_key = f"{user_id}:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    current_count = _daily_requests.get(today_key, 0)
    if current_count >= DAILY_REQUEST_CAP:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily request quota reached. Please try again tomorrow.",
        )
    _daily_requests[today_key] = current_count + 1


class UserRegister(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserProfileUpdate(BaseModel):
    name: str
    phone: str = ""
    college: str = ""
    job_preference: str = ""
    new_password: str = ""


class ChatMessage(BaseModel):
    user_message: str
    session_id: Optional[str] = None



class AnalyzeRequest(BaseModel):
    session_id: Optional[str] = None
    transcript: Optional[str] = None



@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "ProveYours API",
        "model": ai.MODEL_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/register")
async def register_user(req: UserRegister):
    email_clean = req.email.lower().strip()
    existing = await run_in_threadpool(db.get_user_by_email, email_clean)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    pwd_hash = await run_in_threadpool(hash_password, req.password)
    new_user = await run_in_threadpool(db.create_user, email_clean, pwd_hash, req.name)
    token = create_access_token(user_id=new_user["id"], email=email_clean)

    user_data = await run_in_threadpool(db.format_user_response, new_user, [])
    return {
        "message": "Success",
        "token": token,
        "user": user_data,
    }


@app.post("/api/login")
async def login_user(req: UserLogin):
    email_clean = req.email.lower().strip()
    user = await run_in_threadpool(db.get_user_by_email, email_clean)
    if not user or not verify_password(req.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(user_id=user["id"], email=email_clean)
    user_data = await run_in_threadpool(db.format_user_response, user)
    return {
        "message": "Success",
        "token": token,
        "user": user_data,
    }


@app.post("/api/update_profile")
async def update_profile(
    profile: UserProfileUpdate,
    claims: Dict[str, Any] = Depends(get_current_user_claims),
):
    user_id = claims["sub"]
    user = await run_in_threadpool(db.get_user_by_id, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    new_hash = None
    if profile.new_password.strip():
        new_hash = await run_in_threadpool(hash_password, profile.new_password)

    updated_user = await run_in_threadpool(
        db.update_user_profile,
        user_id=user_id,
        name=profile.name,
        phone=profile.phone,
        college=profile.college,
        job_preference=profile.job_preference,
        password_hash=new_hash,
    )

    user_data = await run_in_threadpool(db.format_user_response, updated_user)
    return {"message": "Success", "user": user_data}


@app.post("/api/upload_resume")
async def upload_resume(
    file: UploadFile = File(...),
    claims: Dict[str, Any] = Depends(get_current_user_claims),
):
    user_id = claims["sub"]
    check_daily_cap(user_id)

    filename = (file.filename or "").lower()
    if not filename.endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported.",
        )

    content = await file.read()
    if len(content) > MAX_PDF_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size exceeds maximum allowed limit of 5 MB.",
        )

    def _extract_pdf(raw_bytes: bytes) -> str:
        try:
            reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f"PDF exceeds {MAX_PDF_PAGES}-page limit.")
            extracted = []
            for page in reader.pages:
                txt = page.extract_text() or ""
                extracted.append(txt)
            return "\n".join(extracted).strip()
        except Exception as e:
            raise ValueError(str(e))

    try:
        extracted_text = await run_in_threadpool(_extract_pdf, content)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to parse PDF file.")

    if not extracted_text or len(extracted_text) < 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Scanned or empty PDF detected: unable to extract text. Please upload a searchable PDF.",
        )

    try:
        blueprint_text, usage, model_used, finish_reason = await run_in_threadpool(
            ai.generate_resume_blueprint, extracted_text
        )
    except Exception as e:
        logger.error(f"Blueprint generation failed: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to analyze resume.")

    await run_in_threadpool(db.update_user_blueprint, user_id, blueprint_text)
    await run_in_threadpool(db.close_active_sessions, user_id)

    return {
        "message": "Blueprint generated",
        "blueprint": blueprint_text,
        "model_used": model_used,
        "tokens": usage,
    }



@app.post("/api/chat")
async def chat_with_agent(
    message: ChatMessage,
    claims: Dict[str, Any] = Depends(get_current_user_claims),
):
    user_id = claims["sub"]
    check_daily_cap(user_id)

    user = await run_in_threadpool(db.get_user_by_id, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    blueprint = user.get("blueprint", "")
    if message.session_id:
        session = await run_in_threadpool(db.get_session_by_id, message.session_id)
        if not session or str(session.get("user_id")) != str(user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    else:
        session = await run_in_threadpool(
            db.get_or_create_active_session, user_id, user.get("job_preference") or "General SWE"
        )


    turns = await run_in_threadpool(db.get_session_turns, session["id"])
    if len(turns) >= MAX_TURNS_PER_SESSION * 2:
        return {
            "reply": "We have reached the maximum number of turns for this interview session. Please conclude the session to view your feedback report.",
            "status": "success",
            "session_id": str(session["id"]),
            "cap_reached": True,
        }

    next_order = len(turns) + 1
    await run_in_threadpool(
        db.record_turn,
        session_id=session["id"],
        role="user",
        content=message.user_message,
        turn_order=next_order,
    )

    try:
        reply_text, usage, model_used, finish_reason = await run_in_threadpool(
            ai.generate_chat_reply, blueprint, turns, message.user_message
        )
    except Exception as e:
        logger.error(f"Chat generation error: {e}")
        return {"reply": "Sorry, I lost my connection. Could you repeat that?", "status": "error"}

    await run_in_threadpool(
        db.record_turn,
        session_id=session["id"],
        role="model",
        content=reply_text,
        turn_order=next_order + 1,
        model_used=model_used,
    )


    return {
        "reply": reply_text,
        "status": "success",
        "session_id": str(session["id"]),
        "model_used": model_used,
        "tokens": usage,
        "finish_reason": finish_reason,
    }



@app.post("/api/analyze_interview")
async def analyze_interview(
    req: AnalyzeRequest,
    claims: Dict[str, Any] = Depends(get_current_user_claims),
):
    user_id = claims["sub"]
    check_daily_cap(user_id)

    # 1. Determine target session
    session_id = req.session_id
    if session_id:
        session = await run_in_threadpool(db.get_session_by_id, session_id)
        if not session or str(session.get("user_id")) != str(user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    else:
        # Fall back to latest active session for this user
        session = await run_in_threadpool(db.get_or_create_active_session, user_id)
        session_id = session.get("id")

    # 2. Reconstruct transcript strictly from database turns if available
    turns = await run_in_threadpool(db.get_session_turns, session_id)
    if turns:
        transcript_lines = []
        for t in turns:
            speaker = "Interviewer" if t["role"] == "model" else "Candidate"
            transcript_lines.append(f"{speaker}: {t['content']}")
        transcript = "\n\n".join(transcript_lines)
    elif req.transcript and req.transcript.strip():
        transcript = req.transcript.strip()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No interview turns found in session to analyze.",
        )

    try:
        report_obj, usage, model_used, finish_reason = await run_in_threadpool(
            ai.generate_interview_report, transcript
        )
    except Exception as e:
        logger.error(f"Interview analysis failed: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Analysis failed")


    existing_reports = await run_in_threadpool(db.get_user_reports, user_id)
    report_num = len(existing_reports) + 1
    title = f"Mock Interview {report_num:02d}"

    report_dict = report_obj.model_dump()
    report_dict["model_used"] = model_used

    await run_in_threadpool(
        db.save_report,
        user_id=user_id,
        session_id=session_id,
        title=title,
        overall_score=report_obj.overall_score,
        content=report_dict,
        model_used=model_used,
    )


    # Close session
    await run_in_threadpool(db.close_session, session_id)

    all_reports = await run_in_threadpool(db.get_user_reports, user_id)
    shaped_reports = [
        {"id": str(r["id"]), "title": r["title"], "content": r["content"]}
        for r in all_reports
    ]

    return {
        "message": "Report generated",
        "reports": shaped_reports,
        "model_used": model_used,
        "tokens": usage,
    }

