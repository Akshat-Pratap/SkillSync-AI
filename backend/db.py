import os
import asyncio
from typing import Optional, Dict, Any, List
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

_client: Optional[Client] = None


def get_db_client() -> Client:
    """Return singleton Supabase client using service role key."""
    global _client
    if _client is None:
        if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
            raise RuntimeError("SUPABASE_URL or SUPABASE_SERVICE_KEY is missing in environment")
        _client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
    return _client


# --- Users ---

def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    client = get_db_client()
    res = client.table("users").select("*").eq("email", email.lower().strip()).limit(1).execute()
    return res.data[0] if res.data else None


def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    client = get_db_client()
    res = client.table("users").select("*").eq("id", str(user_id)).limit(1).execute()
    return res.data[0] if res.data else None


def create_user(email: str, password_hash: str, name: str) -> Dict[str, Any]:
    client = get_db_client()
    row = {
        "email": email.lower().strip(),
        "password_hash": password_hash,
        "name": name.strip(),
        "phone": "",
        "college": "",
        "job_preference": "",
        "blueprint": "",
    }
    res = client.table("users").insert(row).execute()
    return res.data[0]


def update_user_profile(
    user_id: str,
    name: str,
    phone: str,
    college: str,
    job_preference: str,
    password_hash: Optional[str] = None,
) -> Dict[str, Any]:
    client = get_db_client()
    updates: Dict[str, Any] = {
        "name": name.strip(),
        "phone": phone.strip(),
        "college": college.strip(),
        "job_preference": job_preference.strip(),
    }
    if password_hash:
        updates["password_hash"] = password_hash
    res = client.table("users").update(updates).eq("id", str(user_id)).execute()
    return res.data[0]


def update_user_blueprint(user_id: str, blueprint: str) -> Dict[str, Any]:
    client = get_db_client()
    res = client.table("users").update({"blueprint": blueprint}).eq("id", str(user_id)).execute()
    return res.data[0]


# --- Interview Sessions & Turns ---

def get_or_create_active_session(user_id: str, role: str = "General SWE") -> Dict[str, Any]:
    client = get_db_client()
    res = (
        client.table("interview_sessions")
        .select("*")
        .eq("user_id", str(user_id))
        .eq("status", "active")
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if res.data:
        return res.data[0]
    new_session = {"user_id": str(user_id), "role": role, "status": "active", "turn_count": 0}
    res = client.table("interview_sessions").insert(new_session).execute()
    return res.data[0]


def close_active_sessions(user_id: str) -> None:
    client = get_db_client()
    client.table("interview_sessions").update({"status": "completed"}).eq("user_id", str(user_id)).eq("status", "active").execute()

def get_session_by_id(session_id: str) -> Optional[Dict[str, Any]]:
    client = get_db_client()
    res = client.table("interview_sessions").select("*").eq("id", str(session_id)).limit(1).execute()
    return res.data[0] if res.data else None


def close_session(session_id: str) -> None:
    client = get_db_client()
    client.table("interview_sessions").update({"status": "completed"}).eq("id", str(session_id)).execute()


def get_session_turns(session_id: str) -> List[Dict[str, Any]]:
    client = get_db_client()
    res = (
        client.table("turns")
        .select("*")
        .eq("session_id", str(session_id))
        .order("turn_order", desc=False)
        .execute()
    )
    return res.data or []


def record_turn(session_id: str, role: str, content: str, turn_order: int, model_used: Optional[str] = None) -> Dict[str, Any]:
    client = get_db_client()
    row: Dict[str, Any] = {
        "session_id": str(session_id),
        "role": role,
        "content": content,
        "turn_order": turn_order,
    }
    if model_used:
        row["model_used"] = model_used

    try:
        res = client.table("turns").insert(row).execute()
    except Exception:
        # Fallback if column not yet added to DB
        if "model_used" in row:
            del row["model_used"]
            res = client.table("turns").insert(row).execute()

    client.table("interview_sessions").update({"turn_count": turn_order}).eq("id", str(session_id)).execute()
    return res.data[0]



# --- Reports ---

def get_user_reports(user_id: str) -> List[Dict[str, Any]]:
    client = get_db_client()
    res = (
        client.table("reports")
        .select("*")
        .eq("user_id", str(user_id))
        .order("created_at", desc=True)
        .execute()
    )
    return res.data or []


def save_report(
    user_id: str,
    session_id: Optional[str],
    title: str,
    overall_score: int,
    content: Dict[str, Any],
    model_used: Optional[str] = None
) -> Dict[str, Any]:
    client = get_db_client()
    # Store model_used inside content jsonb so it is guaranteed persisted across all schemas
    if model_used and isinstance(content, dict):
        content["model_used"] = model_used

    row: Dict[str, Any] = {
        "user_id": str(user_id),
        "session_id": str(session_id) if session_id else None,
        "title": title,
        "overall_score": overall_score,
        "content": content,
    }
    if model_used:
        row["model_used"] = model_used

    try:
        res = client.table("reports").insert(row).execute()
    except Exception:
        # Fallback if column not yet added to DB
        if "model_used" in row:
            del row["model_used"]
            res = client.table("reports").insert(row).execute()

    return res.data[0]



def format_user_response(user_row: Dict[str, Any], reports: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Shape user dict matching frontend expectations: NO password or password_hash."""
    user_id = str(user_row["id"])
    if reports is None:
        reports = get_user_reports(user_id)
    # Shape reports to match frontend { id, title, content }
    shaped_reports = [
        {"id": str(r["id"]), "title": r["title"], "content": r["content"]}
        for r in reports
    ]
    return {
        "id": user_id,
        "name": user_row.get("name", ""),
        "email": user_row.get("email", ""),
        "phone": user_row.get("phone", ""),
        "college": user_row.get("college", ""),
        "job_preference": user_row.get("job_preference", ""),
        "blueprint": user_row.get("blueprint", ""),
        "reports": shaped_reports,
    }
