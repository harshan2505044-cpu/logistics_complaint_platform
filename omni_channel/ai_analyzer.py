"""
ai_analyzer.py — AI-powered complaint analysis using Claude API
================================================================
This module handles:
  1. Complaint category tagging  (delay, damage, lost, billing, service)
  2. Intent detection            (e.g. "wants refund", "wants update")
  3. Priority prediction         (High, Medium, Low)
  4. Suggested agent response

It calls the Anthropic Claude API and returns structured JSON results.
"""

import json
import os
import anthropic

# ── Initialize Anthropic client ──────────────────────────────────────────────
# Reads the ANTHROPIC_API_KEY environment variable automatically
client = anthropic.Anthropic()

# ── The main analysis function ───────────────────────────────────────────────

def analyze_complaint(name: str, complaint_type: str, description: str) -> dict:
    """
    Send a complaint to Claude and get back:
      - category     : one of [delay, damage, lost, billing, service, other]
      - intent       : short phrase, e.g. "wants delivery status update"
      - priority     : High | Medium | Low
      - suggested_response : a ready-to-send reply for the agent

    Returns a dict. On failure, returns safe fallback values.
    """

    # ── Build the prompt ─────────────────────────────────────────────────────
    prompt = f"""
You are an AI assistant for a logistics customer support team.
Analyze the complaint below and return ONLY a valid JSON object — no explanation, no markdown.

Complaint Details:
- Customer Name: {name}
- Complaint Type: {complaint_type}
- Description: {description}

Return this exact JSON structure:
{{
  "category": "<one of: delay | damage | lost | billing | service | other>",
  "intent": "<short phrase describing what the customer wants, max 10 words>",
  "priority": "<High | Medium | Low>",
  "suggested_response": "<a professional, empathetic 2-3 sentence reply the agent can send>"
}}

Priority rules:
- High   → lost package, damaged goods, billing overcharge, urgent language
- Medium → delayed delivery, wrong item, general frustration
- Low    → feedback, minor queries, general inquiries

Respond with JSON only.
"""

    # ── Call Claude API ───────────────────────────────────────────────────────
    try:
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",   # Fast + cheap — perfect for this use case
            max_tokens=512,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        # Extract text response
        raw = message.content[0].text.strip()

        # Remove markdown code fences if Claude added them
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        # Parse JSON
        result = json.loads(raw)

        # Validate all expected keys are present
        required_keys = ["category", "intent", "priority", "suggested_response"]
        for key in required_keys:
            if key not in result:
                result[key] = _fallback()[key]

        return result

    except json.JSONDecodeError:
        # Claude returned something we couldn't parse — use fallback
        return _fallback()

    except anthropic.APIError as e:
        # API error (auth, rate limit, etc.)
        print(f"[AI Analyzer] API error: {e}")
        return _fallback()

    except Exception as e:
        print(f"[AI Analyzer] Unexpected error: {e}")
        return _fallback()


def _fallback() -> dict:
    """
    Safe default values when AI analysis fails.
    This ensures the app never crashes due to AI errors.
    """
    return {
        "category": "other",
        "intent": "unclear — review manually",
        "priority": "Medium",
        "suggested_response": (
            "Thank you for reaching out. We have received your complaint "
            "and our team will review it shortly. We apologize for any inconvenience caused."
        )
    }
