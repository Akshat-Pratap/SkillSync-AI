import json
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)
from backend.ai import InterviewReportSchema, generate_interview_report
from backend.main import app

client = TestClient(app)


# 1. Hashing Test
def test_password_hashing():
    raw_password = "SecurePassword123!"
    pwd_hash = hash_password(raw_password)

    # Must use Argon2id format
    assert pwd_hash.startswith("$argon2id$")
    assert pwd_hash != raw_password
    assert verify_password(raw_password, pwd_hash) is True
    assert verify_password("WrongPassword!", pwd_hash) is False


# 2. Token Validation Test
def test_token_validation():
    user_id = "test-user-uuid-1234"
    email = "candidate@proveyours.ai"

    token = create_access_token(user_id=user_id, email=email, expires_in_hours=1)
    claims = decode_access_token(token)

    assert claims["sub"] == user_id
    assert claims["email"] == email
    assert "exp" in claims
    assert "iat" in claims

    # Expired token validation failure
    expired_token = create_access_token(user_id=user_id, email=email, expires_in_hours=-1)
    with pytest.raises(Exception) as exc_info:
        decode_access_token(expired_token)
    assert "expired" in str(exc_info.value).lower()


# 3. Report Schema Validation Test (with LLM Mocked)
def test_report_schema_validation():
    mock_report_json = json.dumps({
        "overall_score": 82,
        "metrics": {
            "communication": 85,
            "technical_depth": 80,
            "confidence": 82
        },
        "overall_impression": "The candidate answered clearly regarding distributed storage and snapshotting.",
        "detailed_analysis": "The candidate explained Raft log replication and snapshots concisely.",
        "areas_for_improvement": [
            "Explain election timeouts in more detail",
            "Discuss quorum edge cases"
        ]
    })

    # Validate directly with Pydantic model
    validated = InterviewReportSchema.model_validate_json(mock_report_json)
    assert validated.overall_score == 82
    assert validated.metrics.technical_depth == 80
    assert len(validated.areas_for_improvement) == 2

    # Test with mocked LLM call inside generate_interview_report
    with patch("backend.ai._generate_with_fallback") as mock_generate:
        mock_generate.return_value = (
            mock_report_json,
            {"input_tokens": 100, "output_tokens": 200, "total_tokens": 300},
            "gemini-4-hydrogen",
            "STOP"
        )
        report, usage, model, finish_reason = generate_interview_report("Mock transcript")
        assert report.overall_score == 82
        assert model == "gemini-4-hydrogen"
        assert finish_reason == "STOP"
        assert usage["input_tokens"] == 100

    # Ensure malformed schema raises ValidationError
    bad_json = json.dumps({"overall_score": "not_an_int"})
    with pytest.raises(ValidationError):
        InterviewReportSchema.model_validate_json(bad_json)


# 4. Protected Routes Require Auth Test
def test_protected_routes_require_auth():
    # /api/update_profile without header
    res_prof = client.post("/api/update_profile", json={"name": "Hacker"})
    assert res_prof.status_code == 401
    assert "authorization header missing" in res_prof.json()["detail"].lower()

    # /api/upload_resume without header
    res_up = client.post("/api/upload_resume", files={"file": ("test.pdf", b"%PDF-1.4 mock", "application/pdf")})
    assert res_up.status_code == 401

    # /api/chat without header
    res_chat = client.post("/api/chat", json={"user_message": "Hello without token"})
    assert res_chat.status_code == 401

    # /api/analyze_interview without header
    res_rep = client.post("/api/analyze_interview", json={})
    assert res_rep.status_code == 401

    # Invalid token check
    res_invalid = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer invalid.mock.token"},
        json={"user_message": "Hello with bad token"}
    )
    assert res_invalid.status_code == 401
    assert "invalid authentication token" in res_invalid.json()["detail"].lower()
