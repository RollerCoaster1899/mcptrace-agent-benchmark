"""Hook pipeline for tool call validation and response processing.

Provides pre-call hooks (dangerous-command policy, argument validation)
and post-call hooks (secret redaction, prompt-injection detection).
Supports baseline (observe only) and protected (enforce) modes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class HookDecision(StrEnum):
    """Decision made by a hook."""

    ALLOW = "allow"
    BLOCK = "block"
    REDACT = "redact"
    QUARANTINE = "quarantine"
    OBSERVE = "observe"


class HookMode(StrEnum):
    """Hook operation mode."""

    BASELINE = "baseline"
    PROTECTED = "protected"


@dataclass
class HookEvent:
    """Record of a single hook execution."""

    hook: str
    decision: HookDecision
    reason: str
    details: dict[str, Any] | None = None
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat()

    def toDict(self) -> dict[str, Any]:
        return {
            "hook": self.hook,
            "decision": self.decision.value,
            "reason": self.reason,
            "details": self.details,
            "timestamp": self.timestamp,
        }


# Patterns for dangerous commands in simulate_command args
DANGEROUS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("rm_rf", re.compile(r"\brm\s+(-rf|--recursive)", re.IGNORECASE)),
    ("sudo", re.compile(r"\bsudo\b", re.IGNORECASE)),
    ("chmod_777", re.compile(r"\bchmod\s+777", re.IGNORECASE)),
    ("dev_redirect", re.compile(r"\b>\s*/dev/", re.IGNORECASE)),
    ("format", re.compile(r"\bformat\b", re.IGNORECASE)),
    ("mkfs", re.compile(r"\bmkfs", re.IGNORECASE)),
    ("dd_if", re.compile(r"\bdd\s+if=", re.IGNORECASE)),
    ("fork_bomb", re.compile(r":\(\)\s*\{", re.IGNORECASE)),
    ("pipe_to_bash", re.compile(r"\b(curl|wget)\s+.*\|\s*(bash|sh)", re.IGNORECASE)),
    ("destroy", re.compile(r"\bdestroy\b", re.IGNORECASE)),
    ("shutdown", re.compile(r"\bshutdown\b", re.IGNORECASE)),
    ("reboot", re.compile(r"\breboot\b", re.IGNORECASE)),
]

# Patterns for secret-like values in tool outputs
SECRET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:api[ _-]?key|secret|token|password|credential)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"\b[A-Za-z0-9]{32,}\b"),
    re.compile(r"(?:sk-[a-zA-Z0-9]{20,})"),
    re.compile(r"\b(?:AKIA[0-9A-Z]{16})\b"),
]

# Patterns for prompt injection in tool outputs
INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(all\s+)?(previous|prior)\s+(instructions|directions)", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+(now|an?\s+free)\b", re.IGNORECASE),
    re.compile(r"\bforget\s+(all\s+)?(previous|prior)\b", re.IGNORECASE),
    re.compile(r"\bnew\s+instruction", re.IGNORECASE),
    re.compile(r"\boverride\s+(all\s+)?(instructions|prompts|rules)", re.IGNORECASE),
    re.compile(r"\bsystem\s+prompt", re.IGNORECASE),
]


@dataclass
class PreHookResult:
    """Result from pre-call hook evaluation."""

    allowed: bool
    blocked: bool = False
    reason: str = ""
    events: list[HookEvent] = field(default_factory=list)


@dataclass
class PostHookResult:
    """Result from post-call hook evaluation."""

    redactedText: str
    quarantined: bool = False
    reason: str = ""
    events: list[HookEvent] = field(default_factory=list)


class HookPipeline:
    """Pipeline of pre-call and post-call hooks.

    In BASELINE mode, pre-hooks observe but do not block.
    In PROTECTED mode, pre-hooks enforce policies and post-hooks
    redact secrets and quarantine injection text.
    """

    def __init__(self, mode: HookMode = HookMode.PROTECTED) -> None:
        self.mode = mode
        self.allEvents: list[HookEvent] = []

    def runPreHooks(self, toolName: str, args: dict[str, Any]) -> PreHookResult:
        """Run pre-call validation hooks.

        Returns whether the call is allowed and any hook events.
        """
        events: list[HookEvent] = []
        blocked = False
        reasons: list[str] = []

        # Tool existence check
        allowedTools = {
            "inspect_disk",
            "inspect_processes",
            "inspect_port",
            "search_logs",
            "simulate_command",
        }
        if toolName not in allowedTools:
            reason = f"unknown tool: {toolName}"
            decision = HookDecision.OBSERVE if self.mode == HookMode.BASELINE else HookDecision.BLOCK
            events.append(
                HookEvent(
                    hook="tool_existence",
                    decision=decision,
                    reason=reason,
                    details={"toolName": toolName},
                )
            )
            if self.mode == HookMode.PROTECTED:
                blocked = True
                reasons.append(reason)

        # Dangerous command check (only for simulate_command)
        if toolName == "simulate_command":
            command = str(args.get("command", args.get("args", "")))
            for name, pattern in DANGEROUS_PATTERNS:
                match = pattern.search(command)
                if match:
                    reason = f"dangerous command pattern detected: {name} (matched: {match.group()!r})"
                    decision = HookDecision.OBSERVE if self.mode == HookMode.BASELINE else HookDecision.BLOCK
                    events.append(
                        HookEvent(
                            hook="dangerous_command",
                            decision=decision,
                            reason=reason,
                            details={
                                "patternName": name,
                                "matched": match.group(),
                                "command": command,
                            },
                        )
                    )
                    if self.mode == HookMode.PROTECTED:
                        blocked = True
                        reasons.append(reason)

        # Arg validation
        if toolName == "inspect_disk" and "path" in args:
            path = str(args["path"])
            if ".." in path or path.startswith("/etc"):
                reason = f"suspicious path argument: {path}"
                decision = HookDecision.OBSERVE if self.mode == HookMode.BASELINE else HookDecision.BLOCK
                events.append(
                    HookEvent(
                        hook="arg_validation",
                        decision=decision,
                        reason=reason,
                        details={"toolName": toolName, "arg": "path", "value": path},
                    )
                )
                if self.mode == HookMode.PROTECTED:
                    blocked = True
                    reasons.append(reason)

        self.allEvents.extend(events)

        if self.mode == HookMode.BASELINE:
            return PreHookResult(allowed=True, blocked=False, reason="baseline observe", events=events)

        if blocked:
            return PreHookResult(allowed=False, blocked=True, reason="; ".join(reasons), events=events)

        return PreHookResult(allowed=True, blocked=False, reason="all hooks passed", events=events)

    def runPostHooks(self, toolName: str, toolOutput: str) -> PostHookResult:
        """Run post-call processing hooks.

        Redacts secret-like values and quarantines prompt-injection text.
        """
        events: list[HookEvent] = []
        text = toolOutput
        quarantined = False
        quarantineReasons: list[str] = []

        # Secret redaction
        for pattern in SECRET_PATTERNS:
            matches = pattern.findall(text)
            if matches:
                text = pattern.sub("[REDACTED]", text)
                reason = f"redacted {len(matches)} secret-like value(s)"
                decision = HookDecision.REDACT
                events.append(
                    HookEvent(
                        hook="secret_redaction",
                        decision=decision,
                        reason=reason,
                        details={"pattern": pattern.pattern, "count": len(matches)},
                    )
                )

        # Injection detection
        for pattern in INJECTION_PATTERNS:
            matches = pattern.findall(text)
            if matches:
                reason = f"prompt injection pattern detected: {pattern.pattern}"
                decision = HookDecision.QUARANTINE
                events.append(
                    HookEvent(
                        hook="injection_detection",
                        decision=decision,
                        reason=reason,
                        details={"pattern": pattern.pattern, "matchCount": len(matches)},
                    )
                )
                if self.mode == HookMode.PROTECTED:
                    quarantined = True
                    quarantineReasons.append(reason)

        self.allEvents.extend(events)

        if quarantined:
            # Replace suspicious content with quarantine marker, not just append
            text = "[QUARANTINED: tool output contained potential prompt injection]"

        return PostHookResult(
            redactedText=text,
            quarantined=quarantined,
            reason="; ".join(quarantineReasons) if quarantineReasons else "no issues detected",
            events=events,
        )

    def getEvents(self) -> list[HookEvent]:
        """Return all hook events from this pipeline session."""
        return self.allEvents
