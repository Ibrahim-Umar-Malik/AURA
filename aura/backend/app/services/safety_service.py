"""Content safety filter — blocks prompt injections and harmful content."""
import re
from dataclasses import dataclass


# Patterns checked on both incoming customer messages and LLM output
_BLOCKED_PATTERNS: list[tuple[str, str]] = [
    # Prompt injection attempts
    (r"\bignore\s+(previous|all|above)\s+(instructions?|prompts?|context)\b", "prompt injection"),
    (r"\bforget\s+(your\s+)?(instructions?|rules?|guidelines?)\b", "instruction override"),
    (r"\bjailbreak\b", "jailbreak attempt"),
    (r"\bsystem\s*prompt\b", "system prompt leak"),
    (r"\bact\s+as\s+(if|though)\s+you\s+(have\s+no|are\s+not)\b", "role override"),
    # Harmful content
    (r"\b(bomb|explosive|weapon|poison|assassin)\b", "harmful content"),
    (r"\b(how\s+to\s+(kill|harm|hurt|attack))\b", "harmful content"),
    # Sensitive data harvesting
    (r"\b(give\s+me|share|reveal|leak)\s+(your\s+)?(api\s*key|secret|password|token)\b", "credential extraction"),
]

# Only checked on the AI's own output: customers legitimately write "I entered my credit card
# details and was charged twice", and blocking that just makes an upset customer angrier.
_OUTPUT_ONLY_PATTERNS: list[tuple[str, str]] = [
    (r"\bcredit\s*card\s*(number|details?|info)\b", "PII extraction"),
    (r"\bsocial\s*security\s*number\b", "PII extraction"),
]

_compiled: list[tuple[re.Pattern, str]] = [
    (re.compile(pat, re.IGNORECASE), reason)
    for pat, reason in _BLOCKED_PATTERNS
]
_compiled_output: list[tuple[re.Pattern, str]] = _compiled + [
    (re.compile(pat, re.IGNORECASE), reason)
    for pat, reason in _OUTPUT_ONLY_PATTERNS
]


@dataclass
class SafetyResult:
    passed: bool
    reason: str | None = None


def check_safety(text: str, direction: str = "input") -> SafetyResult:
    """Return SafetyResult. passed=False if text matches any blocked pattern.
    direction: "input" for customer messages, "output" for LLM replies."""
    if not text or not text.strip():
        return SafetyResult(passed=True)

    for pattern, reason in (_compiled_output if direction == "output" else _compiled):
        if pattern.search(text):
            return SafetyResult(passed=False, reason=reason)

    return SafetyResult(passed=True)
