---
name: forge-ratchet
description: "Analyze recurring CodeForgia failures, review disagreements and approved exceptions to propose regression checks."
---

# Ratchet

Resolve bin/forgia two levels above this skill. For the requested runs execute `forgia ratchet RUN` and inspect the associated JSON evidence. Group failures by rule and cause across distinct tasks. Separate infrastructure, real defects, misleading checks and authorized exceptions. A repeated retry from one task is one incident.

Propose the smallest deterministic regression case for each recurring defect. Explain what must fail before the fix and what should still pass afterward. For repeated exceptions compare necessary changes against avoidable churn before suggesting a policy change. Never raise thresholds automatically. Leave rules unchanged unless the user authorized edits. Preserve the original evidence.
