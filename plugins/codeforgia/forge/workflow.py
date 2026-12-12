"""Durable wave execution. Never modify the caller's checkout or branch."""

import fcntl
import json
import uuid
from contextlib import contextmanager
from pathlib import Path

from .gates import check, checkout, git, snapshot
from .policy import MODEL, ROLES, digest, load_policy, require, waves
from .resolution import measured, resolve, verdict


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def save(path, state):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


@contextmanager
def locked(path):
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = parse(path.read_text())
        policy = load_policy(Path(state["policy"]))
        require(digest(vars(policy)) == state["policy_hash"], "policy changed, start a new run")
        yield state, policy
        save(path, state)


def start(repo, plan, policy_path, baseline):
    repo = Path(git(repo, "rev-parse", "--show-toplevel"))
    policy = load_policy(policy_path)
    batches = waves(plan, policy)
    base = git(repo, "rev-parse", "HEAD")
    uid = "forgia-" + uuid.uuid4().hex[:12]
    root = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "forgia"
    root.mkdir(exist_ok=True)
    path = root / f"{uid}.json"
    state = {
        "id": uid,
        "repo": str(repo),
        "goal": plan["goal"],
        "policy": str(policy_path.resolve()),
        "policy_hash": digest(vars(policy)),
        "base": base,
        "head": base,
        "batches": batches,
        "wave": 0,
        "tasks": {},
        "events": [],
    }
    for spec in plan["tasks"]:
        state["tasks"][spec["id"]] = {
            "spec": spec,
            "role": "pending",
            "attempts": 0,
            "failures": [],
            "decisions": [],
            "revision": 0,
        }
    save(path, state)
    try:
        if baseline:
            state["baseline_dir"] = checkout(repo, uid + "-baseline", base)
            state["baseline"] = check(state["baseline_dir"], base, base, policy, baseline=True)
            require(not state["baseline"]["hard"], "baseline failed")
        open_wave(state)
    except Exception as exc:
        save(path, state)
        raise ValueError(f"{exc}. Preserved state {path}") from exc
    save(path, state)
    return path


def open_wave(state):
    for key in state["batches"][state["wave"]]:
        t = state["tasks"][key]
        if t["role"] == "pending":
            directory = checkout(Path(state["repo"]), f"{state['id']}-task-{key}", state["head"])
            role = "mechanical" if t["spec"].get("effort") == "low" else "engineer"
            t.update(role=role, cwd=directory, base=state["head"])


def ticket(state, key):
    t = state["tasks"][key]
    role = t["role"]
    require(role in ROLES, f"task is {role}")
    token = digest([state["id"], key, t["revision"], role, state["policy_hash"]])
    packet = {
        "token": token,
        "role": role,
        "model": MODEL,
        "effort": ROLES[role],
        "cwd": t["cwd"],
        "goal": state["goal"],
        "task": t["spec"],
        "base": t["base"],
    }
    if "report" in t:
        packet["report"] = t["report"]
    if "exception" in t:
        packet["exception"] = t["exception"]
    if role in ("engineer", "resolve", "arbitrate"):
        packet.update(failures=t["failures"], resolutions=t["decisions"], feedback=t.get("feedback"))
    policy = load_policy(Path(state["policy"]))
    packet.update(
        checks=policy.checks,
        budget=t["spec"].get("budget", policy.budget),
        test_weight=policy.test_weight,
    )
    if role in ("resolve", "arbitrate"):
        packet["eligible"] = t["failures"][-1]["kind"] == "budget" and policy.eligible(
            t["report"], t["spec"]
        )
    return packet


def submit(state, policy, key, response):
    t = state["tasks"][key]
    role = t["role"]
    packet = ticket(state, key)
    require(response["token"] == packet["token"], "stale or wrong assignment")
    context = {"run": state["id"], "task": key, "policy": state["policy_hash"]}
    if role in ("mechanical", "engineer"):
        require(t["attempts"] < policy.attempts, "implementation attempt limit")
        t["attempts"] += 1
        measured(t, policy, check(t["cwd"], t["base"], t["base"], policy, t["spec"]))
    elif snapshot(t["cwd"], t["base"]) != t["report"]["tree"]:
        t.pop("exception", None)
        t.pop("review", None)
        t.update(role="engineer", feedback={"reason": "Patch changed during verification. Recheck."})
        if t["attempts"] >= policy.attempts:
            t.update(role="blocked", reason="Patch changed at attempt limit")
    elif role in ("resolve", "arbitrate"):
        resolve(t, policy, response, context)
    else:
        verdict(t, policy, response)
    t["revision"] += 1
    state["events"].append(
        {
            "task": key,
            "role": role,
            "effort": ROLES[role],
            "next": t["role"],
            "report": t.get("report"),
            "exception": t.get("exception"),
        }
    )


def recheck(state, policy, key):
    t = state["tasks"][key]
    require(
        t["role"] == "blocked" and t["failures"][-1]["kind"] == "environment",
        "only infrastructure failures can resume with recheck",
    )
    require(snapshot(t["cwd"], t["base"]) == t["report"]["tree"], "patch changed")
    measured(t, policy, check(t["cwd"], t["base"], t["base"], policy, t["spec"]))
    t["revision"] += 1


def advance(state, policy):
    require("branch" not in state, "already integrated")
    repo = Path(state["repo"])
    batch = state["batches"][state["wave"]]
    require(all(state["tasks"][k]["role"] == "done" for k in batch), "unverified tasks")
    head = state["head"]
    for k in batch:
        t = state["tasks"][k]
        tree = t["report"]["tree"]
        require(snapshot(t["cwd"], t["base"]) == tree, f"{k} changed after approval")
        commit = git(repo, "commit-tree", tree, "-p", t["base"], "-m", f"{k}: {t['spec']['title']}")
        if head == t["base"]:
            head = commit
        else:
            merged = git(repo, "merge-tree", "--write-tree", head, commit)
            head = git(repo, "commit-tree", merged, "-p", head, "-p", commit, "-m", "Integrate " + k)
        t["commit"] = commit
    if state["wave"] + 1 < len(state["batches"]):
        state["head"] = head
        state["wave"] += 1
        open_wave(state)
        return
    directory = checkout(repo, state["id"] + "-verify-" + uuid.uuid4().hex[:6], head)
    state["integration_dir"] = directory
    report = check(directory, state["base"], head, policy)
    state["integration"] = report
    if report["hard"] or report["over"] or report["tree"] != git(repo, "rev-parse", head + "^{tree}"):
        return
    branch = "codex/" + state["id"]
    git(repo, "update-ref", "refs/heads/" + branch, head, "0" * len(head))
    state.update(branch=branch, head=head)
