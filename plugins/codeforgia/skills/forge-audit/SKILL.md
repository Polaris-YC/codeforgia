---
name: forge-audit
description: "Run a read-only CodeForgia audit of a Git diff, branch or repository with independent GPT reviewers."
---

# Audit

Read repository instructions. Establish exact base and scope. For small diffs use one independent GPT-6.3 Astra high reviewer. For a broad audit request fresh read-only subagents with fork_turns=none. Use an xhigh lead to partition risk areas, then high reviewers with disjoint responsibilities. Give each the original request and source location without the implementer's defense. Report any unavailable model settings.

Check the original criteria first. Search for regressions, counterexamples, test gaps, unnecessary abstractions, out-of-scope changes and evidence of rule gaming. Reproduce findings with targeted checks when authorized. Verify issues independently before reporting. For conflicting reviews use a fresh xhigh Resolution Engineer to seek a discriminating test. Do not edit files, waive hard rules, or convert stylistic preferences into blockers.

Report findings by severity with exact file locations, triggering conditions and impact. List missing evidence separately. If no actionable defects remain, say so and identify residual risk.
