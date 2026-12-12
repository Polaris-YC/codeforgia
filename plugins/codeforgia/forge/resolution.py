"""Finite task transitions. Only the engine can authorize an exception."""

from decimal import Decimal

from .policy import digest, nonempty, require, strings


def trend(history):
    if len(history) < 2:
        return "first"
    old, new = history[-2:]
    if len(history) >= 3 and new["signature"] == history[-3]["signature"] != old["signature"]:
        return "cycle"
    if new["signature"] == old["signature"]:
        return "stalled"
    if new["kind"] == old["kind"] == "budget":
        return "improving" if Decimal(new["value"]) < Decimal(old["value"]) else "regressing"
    return "changed"


def route_failure(t, policy, kind, value):
    event = {"kind": kind, "value": value, "signature": digest([kind, value])}
    history = t["failures"]
    history.append(event)
    event["trend"] = trend(history)
    if kind == "environment":
        t["role"] = "blocked"
        t["reason"] = "Restore the check environment, then recheck the same patch."
        return
    eligible = kind == "budget" and policy.eligible(t["report"], t["spec"])
    if t["attempts"] >= policy.attempts and not eligible:
        t.update(role="blocked", reason="Implementation attempt limit reached")
        return
    conflict = event["trend"] in ("stalled", "cycle", "regressing")
    reviews = sum(f["kind"] == "review" for f in history)
    if eligible or conflict or (kind == "review" and reviews >= 2):
        if len(t["decisions"]) >= policy.interventions:
            t.update(role="blocked", reason="Resolution limit reached")
        else:
            t["role"] = "resolve" if eligible and not conflict else "arbitrate"
    else:
        t["role"] = "engineer"


def measured(t, policy, report):
    t["report"] = report
    for key in ("exception", "review", "accept", "reason"):
        t.pop(key, None)
    if report["hard"]:
        env = all(k.startswith("environment/") for k in report["hard"])
        route_failure(t, policy, "environment" if env else "gate", report["hard"])
    elif report["over"]:
        route_failure(t, policy, "budget", report["weighted"])
    else:
        t["role"] = "review"


def resolve(t, policy, reply, context):
    action, reason = reply["action"], reply["reason"]
    require(
        action in ("exception", "repair", "arbitrate", "replan", "stop")
        and nonempty(reason)
        and nonempty(reply["verify"]),
        "invalid resolution",
    )
    report = t["report"]
    require(len(t["decisions"]) < policy.interventions, "resolution limit")
    key = digest([report, t["failures"][-1]["signature"], action])
    if any(d["key"] == key for d in t["decisions"]):
        t.update(role="blocked", reason="Repeated action without new evidence")
        return
    decision = {
        "key": key,
        "action": action,
        "reason": reason,
        "verify": reply["verify"],
        "tree": report["tree"],
        "failure": t["failures"][-1]["signature"],
    }
    if action == "exception":
        require(
            policy.eligible(report, t["spec"]) and t["failures"][-1]["kind"] == "budget",
            "not eligible for a budget exception",
        )
        t["exception"] = {
            **context,
            "tree": report["tree"],
            "base": report["base"],
            "limit": report["limit"],
            "actual": report["weighted"],
            "reason": reason,
            "approved": False,
        }
        t["role"] = "review"
    elif action == "stop":
        t.update(role="blocked", reason=reason)
    elif t["attempts"] >= policy.attempts:
        t.update(role="blocked", reason="Implementation attempt limit reached")
    else:
        if action == "replan":
            require(strings(reply["steps"]) and reply["steps"], "missing scoped replan steps")
            decision["steps"] = reply["steps"]
        t["role"] = "engineer"
    t["decisions"].append(decision)


def verdict(t, policy, reply):
    role = t["role"]
    require(reply["decision"] in ("approve", "reject") and nonempty(reply["reason"]), "invalid verdict")
    if reply["decision"] == "reject":
        require(nonempty(reply["issue"]), "provide stable issue identifier")
        t["feedback"] = {"issue": reply["issue"], "reason": reply["reason"]}
        t.pop("exception", None)
        route_failure(t, policy, "review", reply["issue"])
        return
    require(not t["report"]["hard"], "hard failure")
    if t["report"]["over"]:
        require("exception" in t and policy.eligible(t["report"], t["spec"]), "missing exception")
        if role == "review":
            require(nonempty(reply.get("exception_evidence")), "independent exception evidence required")
            t["exception"].update(approved=True, evidence=reply["exception_evidence"])
        require(t["exception"]["approved"], "exception not approved")
    if role == "review":
        t.update(review=reply, role="accept")
        return
    evidence = reply["evidence"]
    require(
        isinstance(evidence, dict)
        and set(evidence) == set(t["spec"]["criteria"])
        and all(map(nonempty, evidence.values())),
        "every criterion needs distinct keyed evidence",
    )
    t.update(accept=reply, role="done")
