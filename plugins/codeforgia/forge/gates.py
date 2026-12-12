"""Measure added lines and verify an exact tree in a dedicated checkout."""

import os
import re
import subprocess
from decimal import Decimal
from pathlib import Path

from .arch import run_arch_gate
from .policy import PROTECTED, SecretGateConfig, require, under
from .secrets import run_secret_gate


def child_env():
    env = os.environ.copy()
    env.pop("UV_PROJECT_ENVIRONMENT", None)
    venv = env.pop("VIRTUAL_ENV", None)
    if venv:
        env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep) if p != f"{venv}/bin")
    return env


def git(repo, *args):
    result = subprocess.run(
        ["git", "--literal-pathspecs", *args],
        cwd=repo,
        env=child_env(),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode:
        raise ValueError(f"git {args[0]} failed: {(result.stderr or result.stdout)[-1200:]}")
    return result.stdout.removesuffix("\n")


def checkout(repo, name, commit):
    target = Path.home() / ".codex/worktrees" / name / repo.name
    git(repo, "worktree", "add", "--detach", str(target), commit)
    return str(target)


def snapshot(directory, expected):
    require(git(directory, "rev-parse", "HEAD") == expected, "checkout HEAD moved")
    require(git(directory, "rev-parse", "--show-toplevel") == str(directory), "wrong checkout")
    git(directory, "add", "-A")
    return git(directory, "write-tree")


def additions(repo, base, tree):
    args = ("diff", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv")
    names = git(repo, *args, "--name-only", "-z", base, tree).split("\0")[:-1]
    patch = git(repo, *args, "--unified=0", base, tree)
    lines, invalid = [], []
    index, in_hunk = -1, False
    for line in patch.split("\n"):
        if line.startswith("diff --git "):
            index += 1
            in_hunk = False
        elif line.startswith("@@ "):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            lines.append((names[index], line[1:]))
        elif not in_hunk and (
            line.startswith("Binary files ") or re.match(r"(?:new file|new) mode (120000|160000)", line)
        ):
            invalid.append(names[index])
    require(index + 1 == len(names), "incomplete patch")
    return names, lines, invalid


def is_test(path):
    p = Path(path)
    return (
        bool({"tests", "test"} & set(p.parts[:-1]))
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
        or ".test." in p.name
        or ".spec." in p.name
    )


def check(repo, base, head, policy, task=None, baseline=False):
    tree = snapshot(repo, head)
    names, lines, invalid = additions(repo, base, tree)
    hard, passed = {}, []
    if not baseline and not names:
        hard["empty"] = "No changed files"
    if invalid:
        hard["unsupported"] = invalid
    blocked = [
        p
        for p in names
        if any(under(p, q) for q in (*PROTECTED, *policy.protected))
        or (task and not any(under(p, q) for q in task["paths"]))
    ]
    if blocked:
        hard["permissions"] = blocked
    secrets = run_secret_gate(changed_files=names, additions=lines, config=SecretGateConfig())
    if not secrets.passed:
        hard["secret"] = secrets.excerpt
    code = [
        line.strip()
        for p, line in lines
        if line.strip()
        and Path(p).suffix.lower() not in {".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".rst"}
    ]
    if (
        code
        and sum(x.startswith(("#", "//", "/*", "*", "--")) for x in code)
        > len(code) * policy.max_comment_ratio
    ):
        hard["comments"] = "Excessive comment ratio"
    if any(re.search(r'(?:TODO|FIXME)\(agent\)|NotImplementedError\("todo', x) for x in code):
        hard["placeholder"] = "Unfinished implementation"
    tests = sum(is_test(p) for p, _ in lines)
    weighted = len(lines) - tests + tests * Decimal(str(policy.test_weight))
    limit = task.get("budget", policy.budget) if task else policy.integration_budget
    if not hard:
        arch = run_arch_gate(Path(repo), policy.arch)
        if not arch.passed:
            hard["architecture"] = arch.excerpt or arch.summary
        for name, argv in policy.checks.items():
            try:
                proc = subprocess.run(
                    argv,
                    cwd=repo,
                    env=child_env(),
                    timeout=policy.timeout,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    check=False,
                )
                if proc.returncode:
                    hard[f"check/{name}"] = f"exit {proc.returncode}"
                else:
                    passed.append(name)
            except (OSError, subprocess.TimeoutExpired) as exc:
                hard[f"environment/{name}"] = type(exc).__name__
        require(snapshot(repo, head) == tree, "check modified the patch, inspect before retrying")
    return {
        "tree": tree,
        "base": base,
        "paths": names,
        "weighted": str(weighted),
        "limit": limit,
        "over": bool(limit and weighted > limit),
        "test_lines": tests,
        "hard": hard,
        "passed": passed,
    }
