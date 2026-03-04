"""
AWS Bedrock adapter for Claude models.

Drop-in replacement for `anthropic.AsyncAnthropic` that routes calls through
AWS Bedrock instead of Anthropic's API directly.

Benefits over direct Anthropic:
- HIPAA BAA covered under standard AWS BAA (no separate Anthropic contract)
- PHI stays inside your AWS VPC/region
- AWS CloudTrail logs every AI call automatically
- No enterprise contract minimum — pure pay-per-token pricing
- IAM-based access control

Usage:
    from app.services.bedrock_client import get_ai_client
    client = get_ai_client()
    response = await client.messages.create(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=4096,
        system="...",
        messages=[{"role": "user", "content": "..."}],
    )
    text = response.content[0].text

The interface is identical to anthropic.AsyncAnthropic so no service code
needs to change — only the client factory.
"""
import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import ClientError

from app.config import settings

logger = logging.getLogger(__name__)

# Map generic model names → Bedrock model IDs
# Update these when AWS makes new Claude versions available on Bedrock.
BEDROCK_MODEL_MAP: Dict[str, str] = {
    # Claude 4 — cross-region inference profiles (required for on-demand invocation)
    "claude-sonnet-4-6": "us.anthropic.claude-sonnet-4-6",
    "claude-opus-4-6": "us.anthropic.claude-opus-4-6-v1",
    "claude-sonnet-4-5": "us.anthropic.claude-sonnet-4-5-20250929-v1:0",
    "claude-haiku-4-5": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    # Claude 3.x — cross-region inference profiles
    "claude-3-5-sonnet-20241022": "us.anthropic.claude-3-5-sonnet-20241022-v2:0",
    "claude-3-5-haiku-20241022": "us.anthropic.claude-3-5-haiku-20241022-v1:0",
    "claude-3-haiku-20240307": "us.anthropic.claude-3-haiku-20240307-v1:0",
}


def _resolve_model_id(model_name: str) -> str:
    """
    Convert a model name to a Bedrock model ID.
    Falls back to the raw name if not in the map (useful for direct Bedrock IDs).
    """
    # If already a Bedrock model ID (contains a dot), use as-is
    if "." in model_name:
        return model_name
    return BEDROCK_MODEL_MAP.get(model_name, BEDROCK_MODEL_MAP["claude-sonnet-4-6"])


# ── Synthetic response types to match anthropic SDK interface ───────────────

class _ContentBlock:
    """Mimics anthropic.types.ContentBlock."""
    def __init__(self, text: str):
        self.type = "text"
        self.text = text


class _Message:
    """Mimics anthropic.types.Message."""
    def __init__(self, content: List[_ContentBlock], model: str, usage: Dict[str, int]):
        self.id = "bedrock-response"
        self.type = "message"
        self.role = "assistant"
        self.content = content
        self.model = model
        self.stop_reason = "end_turn"
        self.usage = type("Usage", (), {
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
        })()


# ── Bedrock Messages Client ─────────────────────────────────────────────────

class _BedrockMessages:
    """
    Async messages interface matching anthropic.AsyncAnthropic.messages.
    Only implements `create` — that's the only method used in this codebase.
    """

    def __init__(self, boto_client):
        self._client = boto_client

    async def create(
        self,
        *,
        model: str,
        max_tokens: int,
        messages: List[Dict[str, Any]],
        system: Optional[str] = None,
        temperature: float = 0.1,
        **kwargs,
    ) -> _Message:
        """
        Async wrapper around boto3 bedrock-runtime.invoke_model.
        Runs the synchronous boto3 call in a thread pool to avoid
        blocking the event loop.
        """
        bedrock_model_id = _resolve_model_id(model)

        body: Dict[str, Any] = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "messages": messages,
            "temperature": temperature,
        }
        if system:
            body["system"] = system

        def _invoke():
            try:
                response = self._client.invoke_model(
                    modelId=bedrock_model_id,
                    contentType="application/json",
                    accept="application/json",
                    body=json.dumps(body),
                )
                return json.loads(response["body"].read())
            except ClientError as e:
                error_code = e.response["Error"]["Code"]
                logger.error("Bedrock ClientError: %s — %s", error_code, e)
                raise ValueError(f"Bedrock API error ({error_code}): {e}") from e

        # Run blocking boto3 call in a thread pool — never block the event loop
        result = await asyncio.to_thread(_invoke)

        content_blocks = [
            _ContentBlock(block["text"])
            for block in result.get("content", [])
            if block.get("type") == "text"
        ]

        if not content_blocks:
            raise ValueError("Bedrock returned empty content")

        usage = result.get("usage", {})
        logger.debug(
            "Bedrock call: model=%s input_tokens=%s output_tokens=%s",
            bedrock_model_id,
            usage.get("input_tokens"),
            usage.get("output_tokens"),
        )

        return _Message(
            content=content_blocks,
            model=bedrock_model_id,
            usage=usage,
        )


# ── Bedrock Client (drop-in for anthropic.AsyncAnthropic) ──────────────────

class BedrockAnthropicAdapter:
    """
    Drop-in replacement for anthropic.AsyncAnthropic using AWS Bedrock.

    Exposes `.messages` with the same interface so all service code
    works without modification.
    """

    def __init__(self):
        self._boto_client = boto3.client(
            service_name="bedrock-runtime",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID or None,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY or None,
        )
        self.messages = _BedrockMessages(self._boto_client)
        logger.info(
            "BedrockAnthropicAdapter initialized (region=%s)", settings.AWS_REGION
        )


# ── Factory ─────────────────────────────────────────────────────────────────

_bedrock_instance: Optional[BedrockAnthropicAdapter] = None
_anthropic_instance = None


def get_ai_client():
    """
    Return the configured AI client — Bedrock or direct Anthropic.

    Set USE_BEDROCK=true in .env to use Bedrock (recommended for HIPAA).
    Falls back to direct Anthropic SDK if USE_BEDROCK is false/unset.

    The returned object has the same interface in both cases:
        client.messages.create(model=..., max_tokens=..., system=..., messages=[...])
    """
    global _bedrock_instance, _anthropic_instance

    if settings.USE_BEDROCK:
        if _bedrock_instance is None:
            _bedrock_instance = BedrockAnthropicAdapter()
        return _bedrock_instance
    else:
        # Direct Anthropic SDK (dev/testing without AWS credentials)
        import anthropic
        if _anthropic_instance is None:
            _anthropic_instance = anthropic.AsyncAnthropic(
                api_key=settings.ANTHROPIC_API_KEY
            )
        return _anthropic_instance
