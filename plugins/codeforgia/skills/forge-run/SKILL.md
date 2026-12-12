---
name: forge-run
description: "Use CodeForgia for GPT-only development, bounded repair, independent review and evidence-based acceptance in a local Git repository. Select when requested by name or via this plugin."
---

# CodeForgia

Act as Foreman. Resolve `forgia` to `../../bin/forgia` from this skill directory. Run it by absolute path. Keep the target repo as cwd. Use [the contract](../../GUIDE.md) for command and data formats.

## Plan with the smallest suitable team

Read applicable AGENTS.md and inspect Git status, checks and scope. Preserve uncommitted changes. Runs start from committed HEAD. If local edits are needed, explicitly account for them before selecting a base. Never commit them implicitly.

Use GPT-6.3 Astra only. Check availability. Read `forgia roles` for exact efforts. For new subagents use fresh context (fork_turns=none), explicit model, effort and self-contained instructions. This skill requests delegation for independent work. Do not spawn recursively. The host controls its own model and effort. If a different host model is active, delegate Foreman to GPT-6.3 Astra high if supported, or report the mismatch. Do not claim an unavailable setting.

- Quick, strictly mechanical work goes directly to a low worker with a compact contract.
- Standard work uses medium engineering. Delegate substantial decomposition to Planner at xhigh.
- For deep architectural choices dispatch Architect at max first. Delegate independent test design at high when behavior is risky. Use those counterexamples as acceptance criteria. Partition parallel writes by disjoint paths.
- Use high for judgment, medium for read-only exploration. Do not allocate roles without a concrete deliverable.

## Run the workflow

1. Read the trusted policy or use forge-harden. Never implicitly enable exceptions or change a hard user limit. Write the plan outside the target checkout. Validate with `forgia plan PLAN --policy POLICY`. Start via `forgia start PLAN --policy POLICY --repo REPO --baseline` when baseline checks are appropriate. Respect project test budgets. Keep the returned absolute run path.
2. Attach each newly created persistent worktree to the chat when the host supports worktree attachments. Use `forgia status RUN` to resume. For each active task run `forgia next RUN TASK`. Dispatch that exact prompt in the indicated cwd to a fresh agent with the returned model and effort. Tell the agent to use the absolute cwd for every operation. Independent tasks in the same wave may run concurrently. Keep one active worker per task. All roles except engineer and mechanical are read-only.
3. Submit the agent's actual JSON via stdin to `forgia submit RUN TASK`. Never fabricate judgments. If native routing cannot set model or effort, use `forgia agent RUN TASK` instead of next/submit for one fresh Codex CLI turn. Do not run both paths for one assignment. If neither works, preserve the state and explain the limitation.
4. Follow the returned role until done. Resolution Engineer handles repeated or contradictory failures. Keep scoped replans within the same task. No reset loops, policy edits, test removal or minification to hit a line count. Recheck environmental failures only after fixing the precondition. If blocked, finish independent work, then report the smallest missing decision.
5. Once every task in the current wave is done, run `forgia advance RUN`. Repeat for downstream waves. Stop on a failed integration and preserve the evidence. Never merge, publish, push, or remove user work without authorization.
6. Report branch, SHA, checks, criterion evidence, exception reasons, unresolved issues and run path. For recurring problems use forge-ratchet. Distinguish actual execution from planned efforts.
