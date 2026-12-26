import os
import logging
from typing import Optional, List, Dict, Any, Tuple
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
load_dotenv()

logger = logging.getLogger("proveyours.ai")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-4-hydrogen").strip()
# Note: gemini-2.5-flash was sunset by Google for new users (404); using gemini-3.5-flash-lite as active fallback
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "gemini-2.5-flash").strip()
if FALLBACK_MODEL == "gemini-2.5-flash":
    # Ensure fallback points to active flash model if 2.5-flash is sunset
    FALLBACK_MODEL = "gemini-3.5-flash-lite"


_client: Optional[genai.Client] = None


def get_genai_client() -> genai.Client:
    global _client
    if _client is None:
        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


# Pydantic schema for interview feedback report
class ReportMetrics(BaseModel):
    communication: int = Field(..., ge=0, le=100)
    technical_depth: int = Field(..., ge=0, le=100)
    confidence: int = Field(..., ge=0, le=100)


class InterviewReportSchema(BaseModel):
    overall_score: int = Field(..., ge=0, le=100)
    metrics: ReportMetrics
    overall_impression: str
    detailed_analysis: str
    areas_for_improvement: List[str]


INTERVIEW_BASE_PROMPT = """
You are a rigorous but fair Software Engineering Mock Interviewer for ProveYours.
Your goal is to test the candidate's knowledge based on their specific resume and background.
CRITICAL RULES:
1. Do not break character.
2. ASK ONLY ONE QUESTION AT A TIME. Never bundle multiple questions together.
3. Keep your responses EXTREMELY concise. Maximum 2 to 3 short sentences per response.
4. Make it feel like a real, spoken back-and-forth conversation.
5. If the user's answer is vague, politely ask them to clarify or provide a specific example.
"""

def _generate_with_fallback(
    contents: Any,
    system_instruction: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    response_mime_type: Optional[str] = None,
    response_schema: Optional[Any] = None,
    thinking_budget: Optional[int] = None,
) -> Tuple[str, Dict[str, Any], str, str]:
    """
    Attempt call with target model + optional thinking budget.
    Returns: (text, usage_dict, active_model_name, finish_reason)
    """
    client = get_genai_client()
    models_to_try = [MODEL_NAME]
    if MODEL_NAME != FALLBACK_MODEL:
        models_to_try.append(FALLBACK_MODEL)

    last_error: Optional[Exception] = None

    for target_model in models_to_try:
        config_kwargs: Dict[str, Any] = {}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if max_output_tokens:
            config_kwargs["max_output_tokens"] = max_output_tokens
        if response_mime_type:
            config_kwargs["response_mime_type"] = response_mime_type
        if response_schema:
            config_kwargs["response_schema"] = response_schema

        # Apply low thinking budget (default 128 tokens for chat, or passed value)
        budget = thinking_budget if thinking_budget is not None else 128
        if "hydrogen" in target_model.lower():
            try:
                config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=budget)
            except Exception as e:
                logger.warning(f"ThinkingConfig init failed for {target_model}: {e}")

        try:
            config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
            response = client.models.generate_content(
                model=target_model,
                contents=contents,
                config=config,
            )

            usage = {}
            if getattr(response, "usage_metadata", None):
                meta = response.usage_metadata
                prompt_cnt = getattr(meta, "prompt_token_count", 0) or 0
                total_cnt = getattr(meta, "total_token_count", 0) or 0
                output_cnt = max(0, total_cnt - prompt_cnt)
                thoughts_cnt = getattr(meta, "thoughts_token_count", 0) or 0
                usage = {
                    "input_tokens": prompt_cnt,
                    "output_tokens": output_cnt,
                    "thoughts_tokens": thoughts_cnt,
                    "total_tokens": total_cnt,
                }

            finish_reason = "STOP"
            if response.candidates and response.candidates[0].finish_reason:
                finish_reason = str(response.candidates[0].finish_reason)

            # If fallback model is used, log explicit warning with reason
            if target_model == FALLBACK_MODEL and target_model != MODEL_NAME:
                logger.warning(
                    f"FALLBACK MODEL TRIGGERED: Primary model '{MODEL_NAME}' failed due to error: {last_error}. "
                    f"Falling back to '{FALLBACK_MODEL}'."
                )

            return (response.text or "").strip(), usage, target_model, finish_reason
        except Exception as err:
            logger.error(f"Call failed on '{target_model}'. Error: {err}")
            last_error = err
            if "thinking" in str(err).lower() and "thinking_config" in config_kwargs:
                try:
                    del config_kwargs["thinking_config"]
                    config = types.GenerateContentConfig(**config_kwargs)
                    response = client.models.generate_content(
                        model=target_model, contents=contents, config=config
                    )
                    usage = {}
                    if getattr(response, "usage_metadata", None):
                        meta = response.usage_metadata
                        prompt_cnt = getattr(meta, "prompt_token_count", 0) or 0
                        total_cnt = getattr(meta, "total_token_count", 0) or 0
                        output_cnt = max(0, total_cnt - prompt_cnt)
                        usage = {
                            "input_tokens": prompt_cnt,
                            "output_tokens": output_cnt,
                            "total_tokens": total_cnt,
                        }
                    finish_reason = "STOP"
                    if response.candidates and response.candidates[0].finish_reason:
                        finish_reason = str(response.candidates[0].finish_reason)
                    if target_model == FALLBACK_MODEL and target_model != MODEL_NAME:
                        logger.warning(
                            f"FALLBACK MODEL TRIGGERED: Primary model '{MODEL_NAME}' failed due to error: {last_error}. "
                            f"Falling back to '{FALLBACK_MODEL}'."
                        )
                    return (response.text or "").strip(), usage, target_model, finish_reason
                except Exception as inner_err:
                    last_error = inner_err

    raise RuntimeError(f"All AI model attempts failed. Last error: {last_error}")



def generate_resume_blueprint(resume_text: str) -> Tuple[str, Dict[str, Any], str, str]:
    prompt = (
        f"Analyze this resume and create a brief 'Interview Blueprint'. "
        f"List the candidate's top 3 skills and suggest 3 difficult interview questions "
        f"to ask them based on their projects.\n\nRESUME:\n{resume_text}"
    )
    return _generate_with_fallback(contents=prompt, max_output_tokens=1000, thinking_budget=256)


def generate_chat_reply(
    blueprint: str, turns: List[Dict[str, Any]], new_user_message: str
) -> Tuple[str, Dict[str, Any], str, str]:
    system_prompt = (
        f"{INTERVIEW_BASE_PROMPT}\n\n"
        f"CANDIDATE BLUEPRINT (Use this to guide your questions):\n"
        f"{blueprint or 'No specific background provided.'}"
    )

    contents: List[types.Content] = []
    for turn in turns:
        role = "user" if turn["role"] == "user" else "model"
        contents.append(
            types.Content(
                role=role,
                parts=[types.Part.from_text(text=turn["content"])],
            )
        )
    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=new_user_message)],
        )
    )

    # Allow 1000 output tokens so thinking budget doesn't truncate the reply
    return _generate_with_fallback(
        contents=contents,
        system_instruction=system_prompt,
        max_output_tokens=1000,
        thinking_budget=128,  # low thinking level for spoken conversational flow
    )


def generate_interview_report(transcript: str) -> Tuple[InterviewReportSchema, Dict[str, Any], str, str]:
    prompt = (
        f"You are an expert technical interviewer and auditor for ProveYours.\n"
        f"Analyze this mock interview transcript with STRICT GROUNDING in candidate answers.\n\n"
        f"GROUNDING & EVALUATION RULES:\n"
        f"1. STRICT FACTUAL ACCURACY: Every claim in 'detailed_analysis' and 'overall_impression' MUST cite or be directly supported by something the candidate specifically stated in the transcript.\n"
        f"2. DO NOT HALLUCINATE OR CREDIT UNMENTIONED TOPICS: If a candidate did not explicitly mention a concept, protocol, library, or technique, you MUST NOT claim they explained it or know it.\n"
        f"3. UNADDRESSED TOPICS ARE GAPS: Any question or aspect asked by the interviewer that the candidate failed to address or answer must be classified as an unaddressed gap in 'areas_for_improvement' or critique, NEVER credited.\n"
        f"4. SCORING INTEGRITY: Calibrate overall_score and metrics strictly based on what was actually said, not inferred.\n\n"
        f"TRANSCRIPT:\n{transcript}"
    )
    last_exc = None
    for attempt in range(2):
        try:
            raw_text, usage, model_used, finish_reason = _generate_with_fallback(
                contents=prompt,
                response_mime_type="application/json",
                response_schema=InterviewReportSchema,
                max_output_tokens=2000,
                thinking_budget=512,
            )
            validated = InterviewReportSchema.model_validate_json(raw_text)
            return validated, usage, model_used, finish_reason
        except Exception as e:
            logger.warning(f"Report generation attempt {attempt + 1} failed: {e}")
            last_exc = e

    raise RuntimeError(f"Report analysis failed after 2 attempts: {last_exc}")


