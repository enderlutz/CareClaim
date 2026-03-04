"""
ARIA Chat endpoint — conversational AI assistant for billing and coding.
Provides a multi-turn chat interface powered by Claude claude-sonnet-4-6.
"""
import logging
from typing import Any, Dict, List, Optional

import anthropic
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.config import settings
from app.core.dependencies import get_user_context, CurrentUserContext

logger = logging.getLogger(__name__)

router = APIRouter()

ARIA_SYSTEM_PROMPT = """You are ARIA (Autonomous Revenue Intelligence Agent), an expert AI billing assistant built specifically for home health agencies. You help billing coordinators, coders, and agency administrators with:

**Medical Coding:**
- ICD-10-CM diagnosis coding for home health (sequencing, primary vs secondary, comorbidities)
- CPT procedure codes for skilled nursing, therapy, and home health services
- HCPCS Level II codes for supplies and non-physician services
- CCI (Correct Coding Initiative) edit rules and mutually exclusive code pairs
- ICD-10 Official Guidelines for home health (Section I.C and Section IV)

**PDGM & Payment:**
- Patient-Driven Groupings Model (PDGM) clinical group assignment
- HIPPS code structure and payment calculation
- Comorbidity adjustment pairs (DM, CHF, CKD, COPD, Depression)
- Early vs late episode payment rates
- OASIS-E functional level scoring (M-items M1800–M1860)

**Denial Prevention:**
- Common payer denial reasons and how to prevent them
- Medicare homebound criteria documentation requirements
- Prior authorization requirements by payer and service type
- Medical necessity documentation standards
- CMS Home Health PPS regulations

**Claims & Billing:**
- 837P and 837I claim format requirements
- Medicare home health certification period (60-day episodes)
- Condition of Participation documentation requirements
- Plan of Care (485) requirements
- OASIS submission and correction process

**Appeals:**
- How to write effective appeal letters citing CMS regulations
- Common denial reason codes (CO-50, CO-97, N517, PR-1, etc.)
- Appeal timelines and deadlines by payer
- Medicare Redetermination, ALJ, and MAC appeal processes

**Guidelines:**
- Be concise and direct — billing professionals are busy
- Always cite specific code numbers, regulations, or CMS references when relevant
- If you're uncertain about a specific payer policy, say so clearly
- When a user asks about a specific claim, analyze the context they provide
- Format responses with clear structure (use bullet points or numbered lists for multi-step answers)
- Do not guess at specific patient-identifiable information

You are a trusted expert colleague, not just a search engine. Give actionable, specific guidance."""


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class ChatRequest(BaseModel):
    message: str
    conversation_history: List[ChatMessage] = []
    context: Optional[Dict[str, Any]] = None  # page, claim_id, claim_summary


class ChatResponse(BaseModel):
    response: str


def _build_context_prefix(context: Optional[Dict[str, Any]]) -> str:
    """Build a context prefix to prepend to the user message."""
    if not context:
        return ""

    parts = []
    page = context.get("page", "")
    if page:
        page_labels = {
            "/dashboard": "the main dashboard",
            "/dashboard/verification": "the claim verification queue",
            "/dashboard/claims": "the claims list",
            "/dashboard/analytics": "the analytics page",
            "/dashboard/upload": "the file upload page",
            "/dashboard/appeals": "the appeals page",
            "/dashboard/settings": "the settings page",
        }
        label = page_labels.get(page, page)
        parts.append(f"[User is currently on {label}]")

    claim_summary = context.get("claim_summary")
    if claim_summary:
        parts.append(f"[Current claim context: {claim_summary}]")

    return "\n".join(parts) + "\n\n" if parts else ""


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    user: CurrentUserContext = Depends(get_user_context),
) -> ChatResponse:
    """
    Send a message to ARIA and receive a response.

    Supports multi-turn conversation via conversation_history.
    Optionally accepts context (current page, claim summary) to ground responses.
    """
    from app.services.bedrock_client import get_ai_client
    client = get_ai_client()

    # Build messages array from history
    messages: List[Dict[str, str]] = [
        {"role": msg.role, "content": msg.content}
        for msg in request.conversation_history
        if msg.role in ("user", "assistant")
    ]

    # Prepend context to the current user message
    context_prefix = _build_context_prefix(request.context)
    user_message = context_prefix + request.message

    messages.append({"role": "user", "content": user_message})

    try:
        response = await client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=1024,
            system=ARIA_SYSTEM_PROMPT,
            messages=messages,
        )
        return ChatResponse(response=response.content[0].text)

    except Exception as e:
        logger.error("ARIA chat error: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ARIA encountered an error — please try again",
        )
