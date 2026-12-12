"""Trusted repository policy and untrusted task contracts."""

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import PurePosixPath

MODEL = "gpt-6.3-astra"
ROLES = {
    "architect": "max",
    "planner": "xhigh",
    "foreman": "high",
    "explorer": "medium",
    "engineer": "medium",
    "mechanical": "low",
    "test": "high",
    "review": "high",
    "accept": "high",
    "resolve": "high",
    "arbitrate": "xhigh",
}
PROTECTED = (".forgia", ".code-factory", ".github", ".codex", ".agents", ".git", "AGENTS.md")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def ident(value):
    return nonempty(value) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value)


def strings(values):
    return isinstance(values, list) and all(map(nonempty, values))


def positive(value):
    return type(value) is int and value > 0


@dataclass(frozen=True)
class GateCheckResult:
    name: str
    passed: bool
    exit_code: int
    summary: str
    excerpt: str = ""


@dataclass(frozen=True)
class SecretGateConfig:
    entropy_threshold: float = 4.5


@dataclass(frozen=True)
class ArchRule:
    from_module: str
    forbid: list = field(default_factory=list)
    forbid_calls: list = field(default_factory=list)


@dataclass(frozen=True)
class ArchGateConfig:
    rules: list
    src_root: str = "src"
    enabled: bool = True


@dataclass(frozen=True)
class Policy:
    checks: dict
    budget: int = 1200
    test_weight: float = 0.3
    integration_budget: int = 0
    allow_exception: bool = False
    overflow_percent: float = 1
    overflow_lines: int = 20
    interventions: int = 2
    attempts: int = 5
    max_comment_ratio: float = 0.35
    timeout: int = 300
    protected: list = field(default_factory=list)
    src_root: str = "src"
    architecture: list = field(default_factory=list)

    def __post_init__(self):
        require(
            isinstance(self.checks, dict)
            and self.checks
            and all(ident(k) and strings(v) and v for k, v in self.checks.items()),
            "checks must map names to nonempty argv arrays",
        )
        for x in (self.budget, self.overflow_lines, self.interventions, self.attempts, self.timeout):
            require(positive(x), "expected positive integer limit")
        require(type(self.allow_exception) is bool, "allow_exception must be boolean")
        require(
            type(self.integration_budget) is int and self.integration_budget >= 0, "integration budget"
        )
        for x in (self.test_weight, self.max_comment_ratio, self.overflow_percent / 100):
            require(type(x) in (int, float) and 0 < x <= 1, "invalid weight, ratio or percent")
        require(strings(self.protected), "invalid protected paths")
        for path in [self.src_root, *self.protected]:
            safe_path(path)
        for rule in self.arch.rules:
            require(
                nonempty(rule.from_module) and strings(rule.forbid) and strings(rule.forbid_calls),
                "invalid architecture rule",
            )

    @property
    def arch(self):
        return ArchGateConfig([ArchRule(**r) for r in self.architecture], self.src_root)

    def eligible(self, report, task):
        delta = Decimal(report["weighted"]) - self.budget
        cap = min(self.overflow_lines, Decimal(str(self.overflow_percent)) * self.budget / 100)
        return (
            self.allow_exception
            and "budget" not in task
            and not report["hard"]
            and report["limit"] == self.budget
            and 0 < delta <= cap
        )


def load_policy(path):
    return Policy(**tomllib.loads(path.read_text()))


def safe_path(path):
    require(
        nonempty(path)
        and not path.startswith("/")
        and "\\" not in path
        and not set(path).intersection("*?[]\n\r\t")
        and ".." not in path.split("/")
        and str(PurePosixPath(path)) == path
        and path != ".",
        f"unsafe path {path!r}",
    )


def under(path, root):
    return path == root or path.startswith(root + "/")


def overlaps(a, b):
    return under(a, b) or under(b, a)


def waves(plan, policy):
    require(nonempty(plan["goal"]) and isinstance(plan["tasks"], list) and plan["tasks"], "empty plan")
    pending = {}
    for task in plan["tasks"]:
        require(
            not set(task) - {"id", "title", "paths", "after", "criteria", "effort", "budget"},
            "unknown task field",
        )
        key = task["id"]
        require(
            ident(key) and key not in pending and nonempty(task["title"]), "invalid task or duplicate ID"
        )
        require(task.get("effort", "medium") in ("medium", "low"), "invalid effort")
        require(
            strings(task["paths"]) and task["paths"] and strings(task.get("after", [])),
            "invalid paths/deps",
        )
        for p in task["paths"]:
            safe_path(p)
            require(
                not any(overlaps(p, x) for x in (*PROTECTED, *policy.protected)), f"protected path {p}"
            )
        budget = task.get("budget", policy.budget)
        require(positive(budget) and budget <= policy.budget, "task cannot relax budget")
        criteria = task["criteria"]
        require(
            isinstance(criteria, dict)
            and criteria
            and all(ident(k) and nonempty(v) for k, v in criteria.items()),
            "missing acceptance criteria",
        )
        pending[key] = task
    result, done = [], set()
    while pending:
        batch = [k for k, t in pending.items() if set(t.get("after", [])) <= done]
        require(batch, "cycle or unknown dependency")
        used = []
        for k in batch:
            paths = pending.pop(k)["paths"]
            require(not any(overlaps(p, q) for p in paths for q in used), "overlapping parallel tasks")
            used.extend(paths)
        done.update(batch)
        result.append(batch)
    return result
