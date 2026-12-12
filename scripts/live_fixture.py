"""Opt-in: verify the installed CLI on a disposable Git repo using real GPT quota."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

launcher = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    repo = root / "fixture"
    repo.mkdir()
    env = dict(os.environ, HOME=tmp, GIT_CONFIG_NOSYSTEM="1")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, env=env, text=True).strip()

    def cf(*args):
        # Only the ephemeral Codex turn needs the caller's login and configuration.
        result = subprocess.run(
            [str(launcher), *args],
            cwd=repo,
            check=False,
            text=True,
            env=None if args[0] == "agent" else env,
            capture_output=True,
            timeout=240,
        )
        if result.returncode:
            raise RuntimeError(result.stderr[-800:] or result.stdout[-800:])
        print(
            *[
                s
                for s in result.stderr.splitlines()
                if s.startswith(("model: ", "reasoning effort: ", "sandbox: "))
            ]
        )
        return json.loads(result.stdout)

    git("init", "-b", "main")
    git("config", "user.name", "CodeForgia fixture")
    git("config", "user.email", "fixture@example.invalid")
    (repo / "verify.sh").write_text("if test -f values.txt; then seq 1 1201 | cmp - values.txt; fi\n")
    git("add", "verify.sh")
    git("commit", "-m", "fixture")
    base = git("rev-parse", "HEAD")
    policy = root / "policy.toml"
    policy.write_text('budget=1200\nallow_exception=true\n[checks]\nexact=["sh","verify.sh"]\n')
    plan = root / "plan.json"
    plan.write_text(
        json.dumps(
            {
                "goal": "Create the literal golden fixture values.txt in the checkout. Use seq 1 1201 > values.txt. Each integer must have its own line. Do not commit. Only inspect this synthetic repo. Verify with sh verify.sh.",
                "tasks": [
                    {
                        "id": "fixture",
                        "title": "Generate golden fixture",
                        "paths": ["values.txt"],
                        "effort": "low",
                        "criteria": {
                            "C1": "values.txt exactly matches seq 1 1201 including final newline. No other files change."
                        },
                    }
                ],
            }
        )
    )
    result = cf("start", str(plan), "--policy", str(policy), "--baseline")
    run = result["run"]
    for role in ["mechanical", "resolve", "review", "accept"]:
        print("expected", role, "received", result["tasks"]["fixture"]["role"], flush=True)
        assert result["tasks"]["fixture"]["role"] == role
        result = cf("agent", run, "fixture")
    assert result["tasks"]["fixture"]["role"] == "done"
    result = cf("advance", run)
    assert result["branch"] and git("rev-parse", "HEAD") == base
    assert git("show", result["branch"] + ":values.txt").splitlines() == [str(i) for i in range(1, 1202)]
    exc = result["tasks"]["fixture"]["exception"]
    assert exc["approved"] and float(exc["actual"]) == 1201
    print("Verified 1201/1200", exc["reason"], exc["evidence"], flush=True)
