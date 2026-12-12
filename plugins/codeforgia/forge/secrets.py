"""Zero-dependency deterministic secret and credential leak gate."""

from __future__ import annotations

import math
import re
from pathlib import Path

from .policy import GateCheckResult, SecretGateConfig

_BUILTIN_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private-key",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
    ),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("openai-key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("stripe-live-key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}\b")),
)

_SECRET_ASSIGNMENT_RE = re.compile(
    r"""(?i)\b(?:api[_-]?key|secret(?:[_-]?key)?|access[_-]?token|auth[_-]?token|"""
    r"""client[_-]?secret|private[_-]?key|password|passwd|bearer[_-]?token)\b"""
    r"""\s*[:=]\s*["']([^"'\s]{20,})["']"""
)

_PLACEHOLDER_MARKERS = (
    "example",
    "placeholder",
    "changeme",
    "dummy",
    "sample",
    "your_",
    "your-",
    "replace_me",
    "xxxx",
    "test_",
    "${",
    "{{",
)

_SAFE_ENV_NAMES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})
_BLOCKED_FILE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx")
_BLOCKED_FILE_NAMES = frozenset({"id_rsa", "id_ed25519", "id_ecdsa", "credentials.json"})


def _is_blocked_secret_file(rel_path: str) -> bool:
    name = Path(rel_path).name.lower()
    if name in _SAFE_ENV_NAMES:
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    if name in _BLOCKED_FILE_NAMES:
        return True
    return name.endswith(_BLOCKED_FILE_SUFFIXES)


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(value)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_placeholder(value: str) -> bool:
    low = value.lower()
    if any(marker in low for marker in _PLACEHOLDER_MARKERS):
        return True
    if value.startswith("<") and value.endswith(">"):
        return True
    return len(set(value)) <= 4


def _redact(secret: str) -> str:
    if len(secret) <= 8:
        return "***"
    return f"{secret[:4]}...{secret[-2:]}"


def run_secret_gate(
    *,
    changed_files: list[str],
    additions: list[tuple[str, str]],
    config: SecretGateConfig,
) -> GateCheckResult:
    """Scan changed filenames and added diff lines for leaked secrets and credentials."""
    violations = [
        f"Blocked secret file: {path}" for path in changed_files if _is_blocked_secret_file(path)
    ]
    scanned_lines = 0
    for current_file, content in additions:
        scanned_lines += 1
        matched_builtin = False
        for label, regex in _BUILTIN_SECRET_PATTERNS:
            m = regex.search(content)
            if m:
                matched_builtin = True
                violations.append(
                    f"Potential {label} secret in {current_file}: `{_redact(m.group(0))}`."
                )
                break

        if not matched_builtin and config.entropy_threshold > 0:
            assign = _SECRET_ASSIGNMENT_RE.search(content)
            if assign:
                candidate = assign.group(1)
                if not _is_placeholder(candidate):
                    entropy = _shannon_entropy(candidate)
                    if entropy >= config.entropy_threshold:
                        violations.append(
                            f"High-entropy credential assignment (H={entropy:.2f}) "
                            f"in {current_file}: `{_redact(candidate)}`."
                        )

    if violations:
        return GateCheckResult(
            name="secret-gate",
            passed=False,
            exit_code=1,
            summary=f"Secret gate failed with {len(violations)} potential leak(s).",
            excerpt="\n".join(f"- {v}" for v in violations[:25]),
        )

    return GateCheckResult(
        name="secret-gate",
        passed=True,
        exit_code=0,
        summary=f"Secret gate passed ({len(changed_files)} file(s), {scanned_lines} added line(s) scanned).",
    )
