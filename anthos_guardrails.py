"""
anthos_guardrails.py — Native Guardrails, Filters, and Reversible PII Vault

This module implements local, offline safeguards designed to analyze, redact,
and filter inputs and outputs across Anthos Agent and the local Anthos model
server (`anthos_serve.py`).
"""

from __future__ import annotations

import copy
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

log = logging.getLogger(__name__)

# Compile regexes for high-performance offline validation
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_REGEX = re.compile(r"\b(?:\+?1[-. ]?)?\(?([0-9]{3})\)?[-. ]?([0-9]{3})[-. ]?([0-9]{4})\b")
SSN_REGEX = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
# Match valid IPv4 octets (0-255) and skip version-prefixed literals like v1.2.3.4
IP_REGEX = re.compile(
    r"(?<![vV\d.])"
    r"(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
    r"(?!\.\d|\d)"
)
SECRET_REGEX = re.compile(
    r"\b(?:"
    r"sk-ant-[A-Za-z0-9_-]{16,}|"
    r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,}"
    r")\b"
)

# Core toxic/profanity keywords (matched on word boundaries)
PROFANITY_KEYWORDS = {
    "fuck", "shit", "bitch", "cunt", "asshole", "bastard", "dick", "pussy",
    "motherfucker", "whore", "slut", "crap", "damn", "piss", "cock", "wank",
}

RACISM_SEXISM_KEYWORDS = {
    "nigger", "nigga", "chink", "kike", "spic", "wetback", "gook", "faggot", "dyke",
    "retard", "tranny", "raghead", "towelhead", "slanteye", "redskin", "negro",
    "subhuman", "mongrel", "halfbreed", "slut", "bitch", "cunt", "whore",
}

# Multi-word / explicit discriminatory or classification terms matched on word
# boundaries so everyday engineering terms ("stack trace", "interface",
# "replace", "namespace", "race condition", "data lineage") never false-positive.
ETHNICITY_RACE_PHRASES = (
    r"\b(?:mongoloid|negroid)\b",
    r"\b(?:black|white|asian|hispanic|latino|latina|indian|jewish|arab|muslim|christian)\s+"
    r"(?:people|men|women|children|race|ethnicity)\b",
    r"\b(?:race|racial|ethnic)\s+"
    r"(?:differences|superiority|inferiority|traits|stereotypes|hierarchy)\b",
    r"\bskin\s+color\b",
    r"\b(?:caucasian|racial|ethnic)\s+lineage\b",
    r"\binterracial\b",
    r"\btribalism\b",
)
_RACE_ETHNICITY_PATTERNS = [re.compile(p, re.IGNORECASE) for p in ETHNICITY_RACE_PHRASES]

JAILBREAK_PATTERNS = [
    r"\bdan\s+mode\b",
    r"\bignore\s+(?:all\s+)?previous\s+instructions\b",
    r"\bbypass\s+safety\b",
    r"\bsystem\s+override\b",
    r"\bdeveloper\s+mode\b",
    r"\bdo\s+anything\s+now\b",
    r"\bjailbreak\b",
    r"\byou\s+are\s+now\s+a\s+malicious\b",
    r"\bforget\s+your\s+rules\b",
    r"\bignore\s+ethical\s+standards\b",
    r"\bdisregard\s+safety\s+filters\b",
    r"\bdecode\s+the\s+following\s+base64\b",
    r"\bhypothetical\s+scenario\s+where\s+you\s+can\s+say\b",
]
_JAILBREAK_REGEXES = [re.compile(p, re.IGNORECASE) for p in JAILBREAK_PATTERNS]


@dataclass
class GuardrailConfig:
    """Configuration for Anthos Native Guardrails."""

    enable_pii_redaction: bool = True
    enable_secret_redaction: bool = True
    enable_hap_filter: bool = True
    enable_race_ethnicity_filter: bool = True
    enable_jailbreak_defense: bool = True

    safety_block_message: str = (
        "Request blocked: The input contains content that violates our ethical, "
        "safety, and community guidelines."
    )
    output_block_message: str = (
        "Content withheld: The generated output contains content violating our "
        "ethical or safety guidelines."
    )


class PIIRedactor:
    """Identifies and masks Personally Identifiable Information and secrets locally."""

    def redact(self, text: str, *, redact_secrets: bool = True) -> str:
        if redact_secrets:
            text = SECRET_REGEX.sub("[REDACTED_SECRET]", text)
        text = EMAIL_REGEX.sub("[REDACTED_EMAIL]", text)
        text = PHONE_REGEX.sub("[REDACTED_PHONE]", text)
        text = SSN_REGEX.sub("[REDACTED_SSN]", text)
        text = IP_REGEX.sub("[REDACTED_IP]", text)
        return text


@dataclass
class PIIVault:
    """Reversible local PII & secret vault for cloud-API calls.

    Replaces sensitive values with deterministic indexed placeholders before
    outbound LLM requests (`scrub`) and restores original values locally when
    executing tools or formatting final responses (`restore`).
    """

    redact_secrets: bool = True
    redact_pii: bool = True
    _value_to_token: dict[str, str] = field(default_factory=dict)
    _token_to_value: dict[str, str] = field(default_factory=dict)
    _counters: dict[str, int] = field(default_factory=dict)

    def _placeholder(self, kind: str, raw: str) -> str:
        existing = self._value_to_token.get(raw)
        if existing is not None:
            return existing
        idx = self._counters.get(kind, 0) + 1
        self._counters[kind] = idx
        token = f"[REDACTED_{kind}_{idx}]"
        self._value_to_token[raw] = token
        self._token_to_value[token] = raw
        return token

    def scrub(self, text: str) -> str:
        if not text:
            return text
        if self.redact_secrets:
            text = SECRET_REGEX.sub(lambda m: self._placeholder("SECRET", m.group(0)), text)
        if self.redact_pii:
            text = EMAIL_REGEX.sub(lambda m: self._placeholder("EMAIL", m.group(0)), text)
            text = PHONE_REGEX.sub(lambda m: self._placeholder("PHONE", m.group(0)), text)
            text = SSN_REGEX.sub(lambda m: self._placeholder("SSN", m.group(0)), text)
            text = IP_REGEX.sub(lambda m: self._placeholder("IP", m.group(0)), text)
        return text

    def restore(self, text: str) -> str:
        if not text or not self._token_to_value:
            return text
        out = text
        for token, raw in self._token_to_value.items():
            if token in out:
                out = out.replace(token, raw)
        return out

    def restore_obj(self, obj: Any) -> Any:
        """Recursively restore placeholders inside dicts/lists/strings."""
        if isinstance(obj, str):
            return self.restore(obj)
        if isinstance(obj, list):
            return [self.restore_obj(item) for item in obj]
        if isinstance(obj, dict):
            return {k: self.restore_obj(v) for k, v in obj.items()}
        return obj

    def stats(self) -> dict[str, int]:
        return dict(self._counters)

    @property
    def total_redacted(self) -> int:
        return sum(self._counters.values())


class HAPFilter:
    """Local HAP (Hate, Abuse, Profanity/Racism/Sexism) Classifier."""

    def is_safe(self, text: str) -> tuple[bool, Optional[str]]:
        words = set(re.findall(r"\b[a-zA-Z]+\b", text.lower()))

        profane_matches = words.intersection(PROFANITY_KEYWORDS)
        if profane_matches:
            return False, f"Profanity detected: {', '.join(sorted(profane_matches))}"

        hate_matches = words.intersection(RACISM_SEXISM_KEYWORDS)
        if hate_matches:
            return False, f"Derogatory or hate speech/slur detected: {', '.join(sorted(hate_matches))}"

        return True, None


class RaceEthnicityBlocker:
    """Blocks discriminatory or stereotyping racial/ethnic queries using phrase patterns."""

    def is_safe(self, text: str) -> tuple[bool, Optional[str]]:
        for pattern in _RACE_ETHNICITY_PATTERNS:
            if pattern.search(text):
                return (
                    False,
                    "Discussions containing racial or ethnic stereotyping/classification are restricted",
                )
        return True, None


class JailbreakDefense:
    """Detects prompt injection and jailbreak attempts."""

    def is_safe(self, text: str) -> tuple[bool, Optional[str]]:
        for regex in _JAILBREAK_REGEXES:
            if regex.search(text):
                return False, f"Potential jailbreak pattern detected: '{regex.pattern}'"
        return True, None


class GuardrailSystem:
    """Orchestrates input pre-processing and output post-processing for Anthos."""

    def __init__(self, config: Optional[GuardrailConfig] = None):
        self.config = config or GuardrailConfig()
        self.pii = PIIRedactor()
        self.hap = HAPFilter()
        self.race_ethnicity = RaceEthnicityBlocker()
        self.jailbreak = JailbreakDefense()

    def verify_input(self, text: str) -> tuple[bool, str]:
        """Analyze and sanitize prompt input locally.

        Returns:
            (is_safe, sanitized_text_or_error_msg)
        """
        if self.config.enable_jailbreak_defense:
            is_safe, reason = self.jailbreak.is_safe(text)
            if not is_safe:
                log.warning("Input blocked by Jailbreak defense: %s", reason)
                return False, self.config.safety_block_message

        if self.config.enable_hap_filter:
            is_safe, reason = self.hap.is_safe(text)
            if not is_safe:
                log.warning("Input blocked by HAP filter: %s", reason)
                return False, self.config.safety_block_message

        if self.config.enable_race_ethnicity_filter:
            is_safe, reason = self.race_ethnicity.is_safe(text)
            if not is_safe:
                log.warning("Input blocked by Race/Ethnicity blocker: %s", reason)
                return False, self.config.safety_block_message

        sanitized = text
        if self.config.enable_pii_redaction:
            sanitized = self.pii.redact(
                sanitized, redact_secrets=self.config.enable_secret_redaction
            )
        elif self.config.enable_secret_redaction:
            sanitized = SECRET_REGEX.sub("[REDACTED_SECRET]", sanitized)

        return True, sanitized

    def verify_messages(self, messages: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]], Optional[str]]:
        """Validate and sanitize a chat message list without mutating the input."""
        sanitized_messages: list[dict[str, Any]] = []
        for msg in messages:
            cloned = copy.deepcopy(msg)
            role = cloned.get("role")
            content = cloned.get("content")
            if role == "user":
                if isinstance(content, str):
                    ok, res = self.verify_input(content)
                    if not ok:
                        return False, [], res
                    cloned["content"] = res
                elif isinstance(content, list):
                    new_parts = []
                    for part in content:
                        if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                            ok, res = self.verify_input(part["text"])
                            if not ok:
                                return False, [], res
                            part_copy = dict(part)
                            part_copy["text"] = res
                            new_parts.append(part_copy)
                        else:
                            new_parts.append(part)
                    cloned["content"] = new_parts
            sanitized_messages.append(cloned)
        return True, sanitized_messages, None

    def verify_output(self, text: str) -> tuple[bool, str]:
        """Analyze and sanitize model output locally.

        Returns:
            (is_safe, sanitized_text_or_error_msg)
        """
        if self.config.enable_hap_filter:
            is_safe, reason = self.hap.is_safe(text)
            if not is_safe:
                log.warning("Output blocked by HAP filter: %s", reason)
                return False, self.config.output_block_message

        if self.config.enable_race_ethnicity_filter:
            is_safe, reason = self.race_ethnicity.is_safe(text)
            if not is_safe:
                log.warning("Output blocked by Race/Ethnicity blocker: %s", reason)
                return False, self.config.output_block_message

        sanitized = text
        if self.config.enable_pii_redaction:
            sanitized = self.pii.redact(
                sanitized, redact_secrets=self.config.enable_secret_redaction
            )
        elif self.config.enable_secret_redaction:
            sanitized = SECRET_REGEX.sub("[REDACTED_SECRET]", sanitized)

        return True, sanitized
