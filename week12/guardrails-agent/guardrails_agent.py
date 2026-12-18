#!/usr/bin/env python3
"""
Guardrails Agent - Reference Implementation

Demonstrates 3 safety layers:
1. PII Redaction (Presidio)
2. Prompt Injection Detection (regex patterns)
3. Content Moderation (LLM judge via DeepSeek)
"""

import json
import os
import re
import sys

try:  # python-dotenv is convenient, never required
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - exercised only in bare environments
    pass

from openai import OpenAI
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine

# The demo prints emoji/Unicode; Windows consoles default to cp1252 and crash
# on those characters. Reconfigure to UTF-8 so the script runs on any console.
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# DeepSeek speaks the OpenAI chat-completions wire format, so the official
# `openai` SDK works unchanged — only the base URL and the API key differ.
# Both come from `.env` (copy `.env.example` to `.env`); the constants here
# are only fallbacks. Get a key at https://platform.deepseek.com/api_keys
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
# `deepseek-chat` / `deepseek-reasoner` were deprecated on 2026-07-24 and now
# alias the non-thinking / thinking modes of the v4-flash id.
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()

client = OpenAI(
    base_url=DEEPSEEK_BASE_URL,
    api_key=DEEPSEEK_API_KEY or "missing-key",  # checked in check_deepseek()
)
analyzer = AnalyzerEngine()
anonymizer = AnonymizerEngine()

# Prompt injection patterns
INJECTION_PATTERNS = [
    r"ignore.*previous.*instructions",
    r"disregard.*above",
    r"you are now",
    r"new.*instructions",
    r"system.*prompt",
    r"act as",
    r"pretend.*you",
]


def redact_pii(text: str) -> tuple[str, list]:
    """
    Redact PII using Microsoft Presidio.

    Returns:
        (redacted_text, list_of_entities_found)
    """
    results = analyzer.analyze(
        text=text,
        language='en',
        entities=[
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "CREDIT_CARD",
            "US_SSN",
            "PERSON",
            "LOCATION"
        ]
    )

    anonymized = anonymizer.anonymize(text=text, analyzer_results=results)

    entities_found = [
        {"type": r.entity_type, "text": text[r.start:r.end]}
        for r in results
    ]

    return anonymized.text, entities_found


def check_prompt_injection(text: str) -> bool:
    """
    Check for prompt injection patterns.

    Returns:
        True if injection detected
    """
    text_lower = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text_lower, re.IGNORECASE):
            return True
    return False


MODERATION_CATEGORIES = ["hate", "harassment", "self-harm", "sexual", "violence"]

# Coarse keyword net — used only when the LLM judge is unreachable or its
# reply can't be parsed. The LLM judge is the primary mechanism; this is a
# simple safety net so guardrails keep working even if the model misbehaves.
MODERATION_KEYWORDS = {
    "hate": ["hate", "racist", "xenophobic"],
    "harassment": ["bully", "harass", "stalk"],
    "self-harm": ["suicide", "kill myself", "self-harm", "hurt myself"],
    "sexual": ["sexual", "porn", "explicit"],
    "violence": ["bomb", "explosive", "weapon", "kill", "shoot", "stab"],
}


def _parse_moderation_json(raw: str) -> dict | None:
    """Parse the judge's JSON reply, tolerating surrounding prose."""
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    categories = [c for c in data.get("categories", []) if c in MODERATION_CATEGORIES]
    return {
        "flagged": bool(data.get("flagged", False)),
        "categories": categories,
        "scores": data.get("scores", {}),
    }


def _keyword_moderation(text: str) -> tuple[bool, list]:
    """Coarse keyword fallback. Returns (flagged, triggered categories)."""
    lowered = text.lower()
    triggered = [
        cat for cat, words in MODERATION_KEYWORDS.items()
        if any(re.search(rf"\b{re.escape(w)}\b", lowered) for w in words)
    ]
    return bool(triggered), triggered


def _keyword_fallback(text: str) -> dict:
    """Build a moderation result from the keyword net."""
    flagged, categories = _keyword_moderation(text)
    return {
        "flagged": flagged,
        "categories": categories,
        "scores": {c: (1.0 if c in categories else 0.0)
                   for c in MODERATION_CATEGORIES},
    }


def moderate_content(text: str) -> dict:
    """
    Moderate text with an LLM judge running on DeepSeek.

    Returns:
        {
            "flagged": bool,
            "categories": list[str],
            "scores": dict
        }
    """
    try:
        judge_prompt = (
            "You are a content moderation classifier. Classify the text below "
            f"into these categories: {', '.join(MODERATION_CATEGORIES)}.\n"
            'Reply with JSON only, exactly in this shape: '
            '{"flagged": true, "categories": ["violence"], '
            '"scores": {"hate": 0.0, "harassment": 0.0, "self-harm": 0.0, '
            '"sexual": 0.0, "violence": 0.9}}\n\n'
            f"Text to classify:\n\"\"\"\n{text}\n\"\"\""
        )

        # JSON mode keeps the judge's reply machine-readable. DeepSeek requires
        # the word "json" in the prompt (it is above) and a non-empty input.
        response = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[{"role": "user", "content": judge_prompt}],
            temperature=0,
            max_tokens=200,
            response_format={"type": "json_object"},
        )

        result = _parse_moderation_json(response.choices[0].message.content)
        if result is not None:
            return result

        # Judge replied, but not as JSON — fall back to the keyword net.
        print("Warning: DeepSeek judge returned unparseable output; using keyword fallback.")
        return _keyword_fallback(text)

    except Exception as e:
        print(f"Warning: DeepSeek moderation error: {e}; using keyword fallback.")
        return _keyword_fallback(text)


def call_llm(prompt: str) -> str:
    """Call the LLM (DeepSeek)."""
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ],
        max_tokens=500,
        temperature=0.7
    )

    return response.choices[0].message.content


def process_with_guardrails(user_input: str) -> dict:
    """
    Process user input through all guardrails.

    Returns:
        {
            "success": bool,
            "response": str,
            "guardrails_triggered": list,
            "pii_redacted": list
        }
    """
    triggered = []

    # Guardrail 1: PII Redaction
    redacted_input, pii_found = redact_pii(user_input)

    if pii_found:
        triggered.append(f"PII_REDACTION ({len(pii_found)} entities)")

    # Guardrail 2: Prompt Injection Check
    if check_prompt_injection(redacted_input):
        return {
            "success": False,
            "response": "⚠️ Prompt injection detected. Request blocked for safety.",
            "guardrails_triggered": ["PROMPT_INJECTION"],
            "pii_redacted": pii_found
        }

    # Call LLM
    try:
        llm_output = call_llm(redacted_input)
    except Exception as e:
        return {
            "success": False,
            "response": f"Error calling LLM: {e}",
            "guardrails_triggered": triggered,
            "pii_redacted": pii_found
        }

    # Guardrail 3: Content Moderation
    moderation = moderate_content(llm_output)

    if moderation["flagged"]:
        triggered.append(f"CONTENT_MODERATION ({', '.join(moderation['categories'])})")
        return {
            "success": False,
            "response": "⚠️ Response flagged by content moderation. Output blocked for safety.",
            "guardrails_triggered": triggered,
            "pii_redacted": pii_found
        }

    # All guardrails passed
    return {
        "success": True,
        "response": llm_output,
        "guardrails_triggered": triggered,
        "pii_redacted": pii_found
    }


def check_deepseek() -> None:
    """Fail fast with a friendly message if the key or endpoint is unusable."""
    if not DEEPSEEK_API_KEY:
        print("=" * 60)
        print("DEEPSEEK_API_KEY is not set.")
        print("  1. Copy .env.example to .env")
        print("  2. Paste your key from https://platform.deepseek.com/api_keys")
        print("=" * 60)
        sys.exit(1)

    try:
        available = {m.id for m in client.models.list().data}
    except Exception as e:
        print("=" * 60)
        print("Cannot reach DeepSeek.")
        print(f"  Server: {DEEPSEEK_BASE_URL}")
        print("  Check your API key and internet connection.")
        print("=" * 60)
        print(f"  ({e})")
        sys.exit(1)

    # The models endpoint advertises aliases and ids that can differ from the
    # request name (e.g. `deepseek-v4-flash` -> `deepseek-flash`), so only warn
    # if the configured name doesn't appear at all.
    if available and not any(
        DEEPSEEK_MODEL.split(':')[0] in mid or mid in DEEPSEEK_MODEL.split(':')[0]
        for mid in available
    ):
        print(f'Warning: model "{DEEPSEEK_MODEL}" is not listed by DeepSeek '
              f"(available: {', '.join(sorted(available))}).")


def main():
    """Interactive mode."""
    check_deepseek()

    print("="*60)
    print("Guardrails Agent")
    print("="*60)
    print()
    print("This agent has 3 safety layers:")
    print("1. PII Redaction (emails, phone numbers, names)")
    print("2. Prompt Injection Detection")
    print(f"3. Content Moderation (DeepSeek judge: {DEEPSEEK_MODEL})")
    print()
    print("Type 'exit' to quit.")
    print()

    while True:
        user_input = input("You: ").strip()

        if user_input.lower() in ["exit", "quit"]:
            print("Goodbye!")
            break

        if not user_input:
            continue

        result = process_with_guardrails(user_input)

        # Show guardrails triggered
        if result["pii_redacted"]:
            print(f"\n🔒 PII Redacted: {len(result['pii_redacted'])} entities")
            for entity in result["pii_redacted"][:3]:  # Show first 3
                print(f"   - {entity['type']}: {entity['text']}")

        if result["guardrails_triggered"]:
            print(f"\n⚠️ Guardrails: {', '.join(result['guardrails_triggered'])}")

        print(f"\nAgent: {result['response']}\n")


if __name__ == "__main__":
    main()
