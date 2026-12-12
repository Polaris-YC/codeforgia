---
name: forge-harden
description: "Prepare or migrate trusted CodeForgia repository checks and line-budget policy before automated development."
---

# Harden a repository

Read [the contract](../../GUIDE.md), local instructions, CI and the existing policy. Check for `.forgia/policy.toml`, earlier `.code-factory/v2.toml` policies and legacy `.code-factory/factory.toml`. Preserve existing files and other user changes. For new policies use `.forgia/policy.toml` or an external trusted file. Never source unknown commands. Use argv arrays, the project's local runtime and reproducible checks of real behavior. Avoid shell wrappers when an executable is available.

Carry over protected paths, architecture rules, tests, budget and weights where equivalent. Surface unsupported settings explicitly. Do not silently discard v1 restrictions. Choose a targeted command when project rules limit full-suite runs. Keep allow_exception false unless policy or the user authorizes a bounded margin. Explicit hard limits belong in the task budget too. Confirm that the plan covers exact ownership and falsifiable criteria, then validate with the bundled bin/forgia plan. Only change repository policy when asked to persist it.
