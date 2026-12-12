# CodeForgia execution contract

Run the bundled `bin/forgia` with Git 2.38+, uv, a managed Python 3.12+ and a configured Git identity. The engine uses the standard library. Work on trusted local repositories. Checks execute project code with host privileges. Worktrees isolate file changes, not processes or secrets. No automatic push, PR, merge to the original branch or deletion occurs.

## Policy

Use an explicit trusted TOML file such as `.forgia/policy.toml`. The example keeps the budget strict. Replace the sample check with a real project command before use.

```toml
budget = 1200
test_weight = 0.3
allow_exception = false
overflow_percent = 1
overflow_lines = 20
attempts = 5
interventions = 2
integration_budget = 0
timeout = 300
protected = ["deploy"]
src_root = "src"

[checks]
unit = ["uv", "run", "--frozen", "python", "-m", "unittest", "discover", "-s", "tests"]

[[architecture]]
from_module = "domain"
forbid = ["infra"]
forbid_calls = ["subprocess.run"]
```

At least one check is required. Checks run in each fresh checkout and again on integration. A baseline is optional. Use targeted commands if full-suite runs are limited. Use the target project's own uv environment. Do not pass credentials. The engine excludes its own uv environment from check processes.

Added production lines count once, test lines by test_weight. Deletions cost zero. Git renames are evaluated as deletion plus addition. Binary patches, new symlinks, submodules, out-of-scope edits, protected paths, detected secrets, unfinished placeholders, excessive comments and configured architecture or command failures cannot receive exceptions. The built-in protected roots are .forgia, .code-factory, .github, .agents, .codex, .git and AGENTS.md. Secret detection is heuristic. An integration budget of zero disables only the aggregate line check.

If expressly permitted, the maximum excess is the smaller of overflow_lines and budget × overflow_percent / 100. Only the measured tree may receive an exception. Explicit task budgets are always hard. A Resolution Engineer must explain the need and a fresh reviewer must supply independent evidence. The original overage remains recorded. A changed policy requires a new run.

## Input plan

```json
{
  "goal": "Reject negative quantities before writing orders.",
  "tasks": [{
    "id": "quantity",
    "title": "Validate the quantity and add boundary tests",
    "paths": ["src/quantity.py", "tests/test_quantity.py"],
    "after": [],
    "effort": "medium",
    "criteria": {
      "negative": "Negative quantities raise ValueError without a write.",
      "valid": "Zero and positive integers retain their previous totals."
    }
  }]
}
```

Paths are literal files or subtrees relative to the repository. No globs. Parallel tasks must be disjoint. Order tasks with after. Use low for mechanical work. Optional positive integer budget can only tighten the policy.

## Commands

```bash
forgia roles
forgia plan plan.json --policy policy.toml
forgia start plan.json --policy policy.toml --repo . --baseline
forgia status "$RUN"
forgia next "$RUN" quantity
forgia submit "$RUN" quantity reply.json
forgia advance "$RUN"
forgia ratchet "$RUN"
```

RUN is the absolute JSON path returned by start, inside the common Git directory. Each wave starts from its verified predecessor. An engineer modifies only the assigned checkout without committing. The engine stages its snapshot there. Each next response contains a complete prompt and a single-use assignment token. Submit a JSON object matching the prompt. Reject duplicate keys, missing criteria, empty evidence and stale responses. The native host is responsible for agent identity and separate contexts. Tokens prevent accidental stale submissions and are not authentication.

Alternatively `forgia agent "$RUN" quantity` performs one paid or quota-consuming Codex CLI turn with explicit GPT-6.3 Astra effort. Use one invocation per assignment. The CLI fallback uses a fresh context and restricts all non-implementers to read-only. Never run another worker on the same assignment concurrently.

advance integrates an approved wave using Git objects. The final verified commit is exposed on a new codex/forgia-* branch. Verify this branch exists before reporting success. Nonzero exit codes indicate a block or error. After a missing executable or timeout is resolved, use `forgia recheck "$RUN" quantity` on the unchanged patch. A blocked policy or exhausted intervention budget requires a new decision. Failed integration stays unmerged. Preserve the JSON and worktrees for inspection. To inspect all created worktrees use `git worktree list`. Remove only known disposable worktrees after preserving the approved branch and evidence.

Run JSON includes the plan, policy digest, role transitions, gate results, failures, decisions, approved exceptions and acceptance evidence. Treat this local record as trusted and private. The engine never runs code from a plan field. Model judgments are semantic and require independent verification.
