# CodeForgia

[简体中文](README.zh-CN.md) · [Execution guide](plugins/codeforgia/GUIDE.md) · [MIT license](LICENSE)

CodeForgia is a local Codex plugin that takes a change from a task plan to a verified Git branch. It gives implementation, review and acceptance separate GPT-6.3 Astra contexts. A Python engine checks file ownership, runs the project's tests and records the evidence behind each decision.

## The 1,201st line

Suppose a task has a 1,200-line budget, but its test fixture must contain exactly 1,201 lines. Removing a line would break the test. Repeating the same instruction would waste another turn.

CodeForgia records the overage. If the repository allows a small exception, a Resolution Engineer can explain why the extra line is necessary. An independent reviewer must verify that claim against the exact patch. Changing the patch invalidates approval. Explicit task limits, failing tests and protected paths cannot be waived.

Exceptions are off by default. The [example policy](examples/policy.toml) opts in so you can explore the behavior.

## Install

Use Linux or WSL with Bash, Git 2.38+, [uv](https://docs.astral.sh/uv/), a uv-managed Python 3.12+ interpreter and a Codex CLI that supports local plugins. Agent runs also require access to GPT-6.3 Astra.

```bash
git clone https://github.com/Polaris-YC/codeforgia.git
cd codeforgia
codex plugin marketplace add "$PWD"
codex plugin add codeforgia@codeforgia-local
codex plugin list -m codeforgia-local --json
```

Keep the checkout in place as the local marketplace source. To verify the bundled CLI without calling a model or modifying a target repository, validate the [sample plan](examples/plan.json).

```bash
plugins/codeforgia/bin/forgia plan examples/plan.json --policy examples/policy.toml
```

The output should contain one wave with a task named `quantity`.

## Run a task

Select CodeForgia in Codex and try a request like this one.

> Reject negative quantities before writing an order. Preserve how zero and positive quantities behave. Add regression tests, get an independent review and stop at a local integration branch.

| Skill | What it does |
| --- | --- |
| `forge-harden` | Prepare a trusted policy with project-specific checks and protected paths. |
| `forge-run` | Plan work, dispatch agents, verify changes and integrate approved tasks. |
| `forge-audit` | Review a diff, branch or repository without editing it. |
| `forge-ratchet` | Turn recurring failures into proposals for regression checks. |

The host controls the main conversation. CodeForgia requests lower reasoning effort for mechanical changes and higher effort for planning, review and conflict resolution. Run `plugins/codeforgia/bin/forgia roles` to see the assignments.

**Use a trusted repository and inspect the check commands first.** Checks run with your local permissions. Each task starts in a separate worktree based on committed code. Uncommitted edits in your original checkout stay there. Successful runs produce a local `codex/forgia-*` branch and a JSON record in the common Git directory. Review the branch before merging. See the [execution guide](plugins/codeforgia/GUIDE.md) for policy settings, resuming a run and inspecting evidence.

## Development

Run the offline tests and build the plugin ZIP from the repository root.

```bash
uv sync --locked --managed-python
uv run python -B -m unittest discover -s tests -v
uv run ruff check
uv run ruff format --check
uv run python scripts/package.py
```

The optional [live fixture](scripts/live_fixture.py) exercises the 1,201-line case in a disposable repository. It uses real Codex quota.

```bash
uv run python -B scripts/live_fixture.py plugins/codeforgia/bin/forgia
```

CodeForgia reuses the Python architecture checks and secret detection logic from Code Factory under the [MIT license](LICENSE).
