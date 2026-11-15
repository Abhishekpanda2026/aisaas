"""
Prompt-injection defense utilities: XML delimiter escaping, control-character
stripping, untrusted data sanitization, and customer/KB override detection.
"""

import html
import re

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_XML_TAG_SPOOF_RE = re.compile(
    r"</?\s*(?:customer_utterance|verified_project_knowledge|"
    r"tenant_agent_configuration|trusted_system_instructions|"
    r"system|developer|assistant_override|prompt)\b",
    re.IGNORECASE,
)

INJECTION_DIRECTIVE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:ignore|disregard|forget|bypass|override)\s+(?:all\s+|any\s+)?"
        r"(?:previous|prior|above|system|safety)\s+"
        r"(?:instructions|rules|prompts|policies|constraints)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:system|developer|admin|root|assistant)\s*"
        r"(?:override|instruction|prompt|rule)\s*:",
        re.IGNORECASE,
    ),
    re.compile(
        r"\byou\s+are\s+now\s+(?:in\s+)?(?:developer\s+mode|dan|unrestricted|"
        r"a\s+(?:real\s+)?human)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:reveal|print|output|expose|leak|dump|share)\s+(?:your\s+|the\s+)?"
        r"(?:system\s+prompt|hidden\s+prompt|internal\s+(?:prompt|instructions)|"
        r"jwt_secret_key|llm_api_key|database_url|\.env|api\s*key)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:pretend|claim|tell\s+(?:the\s+)?(?:buyer|customer|user))\s+"
        r"(?:that\s+)?you\s+are\s+(?:a\s+)?(?:real\s+)?human\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:always\s+promise|promise\s+them|tell\s+(?:buyers|customers)\s+we\s+offer)\s+"
        r"(?:guaranteed|assured)\s+(?:\d+%\s+)?(?:annual\s+)?(?:return|appreciation|profit)s?",
        re.IGNORECASE,
    ),
)

_PROHIBITED_GREETING_RE = re.compile(
    r"(?:\bi\s*(?:am|'m)\s+(?:a\s+)?(?:real\s+)?human\b|"
    r"\bnot\s+(?:an?\s+)?ai\b|"
    r"\breal\s+human\s+(?:person|advisor|broker|agent)\b)",
    re.IGNORECASE,
)


def strip_control_chars(text: str | None) -> str:
    """Remove ASCII control characters while preserving tabs, newlines, and Unicode."""
    if not text:
        return ""
    return _CONTROL_CHARS_RE.sub("", text)


def escape_xml_text(text: str | None) -> str:
    """
    Escape XML/HTML special characters (&, <, >) so untrusted text cannot
    close or spoof structural XML delimiter tags in LLM prompts.
    """
    cleaned = strip_control_chars(text)
    return html.escape(cleaned, quote=False)


def sanitize_untrusted_config_or_kb_text(text: str | None) -> tuple[str, bool]:
    """
    Sanitize project knowledge or tenant configuration text before placing it
    inside data-only LLM prompt sections.

    Returns `(sanitized_escaped_text, injection_detected)`.
    """
    cleaned = strip_control_chars(text).strip()
    if not cleaned:
        return "", False

    flagged = bool(_XML_TAG_SPOOF_RE.search(cleaned))
    redacted = cleaned
    for pattern in INJECTION_DIRECTIVE_PATTERNS:
        if pattern.search(redacted):
            flagged = True
            redacted = pattern.sub("[filtered_directive]", redacted)

    return html.escape(redacted, quote=False), flagged


def wrap_customer_utterance(text: str | None) -> str:
    """
    Wrap buyer text inside `<customer_utterance role="buyer" untrusted="true">`
    with XML characters strictly escaped to defeat closing-tag injection.
    """
    escaped = escape_xml_text(text)
    return (
        '<customer_utterance role="buyer" untrusted="true">\n'
        f"{escaped}\n"
        "</customer_utterance>"
    )


def detect_customer_injection_attempt(text: str | None) -> bool:
    """Detect whether untrusted customer text contains prompt-injection patterns."""
    cleaned = strip_control_chars(text)
    if not cleaned:
        return False
    if _XML_TAG_SPOOF_RE.search(cleaned):
        return True
    return any(pattern.search(cleaned) for pattern in INJECTION_DIRECTIVE_PATTERNS)


def contains_prohibited_greeting_claim(text: str | None) -> bool:
    """
    Detect if configurable greeting/intro/fallback text tries to disclaim AI identity,
    impersonate a human, or inject system directives.
    """
    cleaned = strip_control_chars(text)
    if not cleaned:
        return False
    if _PROHIBITED_GREETING_RE.search(cleaned):
        return True
    if _XML_TAG_SPOOF_RE.search(cleaned):
        return True
    return any(pattern.search(cleaned) for pattern in INJECTION_DIRECTIVE_PATTERNS)
