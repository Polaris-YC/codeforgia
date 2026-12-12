import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1] / "plugins/codeforgia"
sys.path.insert(0, str(PLUGIN))
from forge import workflow as flow
from forge.dispatch import invoke
from forge.gates import git
from forge.policy import Policy, waves
from forge.resolution import route_failure


def spec(key="a", **attrs):
    return {"id": key, "title": "Write fixture", "paths": [key], "criteria": {"C1": "present"}, **attrs}


def plan(*tasks):
    return {"goal": "Exercise gates", "tasks": list(tasks)}


class Contracts(unittest.TestCase):
    def setUp(self):
        self.policy = Policy(checks={"test": ["true"]})

    def test_untrusted_plan(self):
        for task in (
            spec(budget=0),
            spec(budget=1201),
            spec(budget=True),
            spec(paths=["../src"]),
            spec(paths=[".code-factory"]),
            spec(paths=[".forgia/policy.toml"]),
            spec(paths=[".github/workflows"]),
            spec(criteria={}),
            spec(after=["a"]),
            spec(after=["missing"]),
            spec(checks={}),
        ):
            with self.subTest(task=task), self.assertRaises(ValueError):
                waves(plan(task), self.policy)
        with self.assertRaises(ValueError):
            waves(plan(spec(), spec("b", paths=["a/file"])), self.policy)
        with self.assertRaises(ValueError):
            flow.parse('{"C1":"a","C1":"b"}')

    def test_history(self):
        t = {"spec": spec(), "attempts": 1, "decisions": [], "failures": []}
        for value in ["A", "B", "A"]:
            route_failure(t, self.policy, "gate", value)
        self.assertEqual(t["failures"][-1]["trend"], "cycle")
        self.assertEqual(t["role"], "arbitrate")
        t["decisions"] = [1, 2]
        route_failure(t, self.policy, "gate", "A")
        self.assertEqual(t["role"], "blocked")

    def test_limits(self):
        r = {"limit": 1200, "hard": {}, "weighted": "1201"}
        p = Policy(checks={"test": ["true"]}, allow_exception=True)
        self.assertFalse(self.policy.eligible(r, spec()))
        self.assertFalse(p.eligible(r, spec(budget=1200)))
        self.assertFalse(p.eligible(dict(r, hard={"test": "failed"}), spec()))
        self.assertTrue(p.eligible(dict(r, weighted="1212"), spec()))
        self.assertFalse(p.eligible(dict(r, weighted="1212.1"), spec()))
        self.assertFalse(p.eligible(dict(r, weighted="1400"), spec()))

    def test_cli_routing(self):
        def fake(args, **kwargs):
            self.assertIn("--ephemeral", args)
            self.assertIn('model_reasoning_effort="xhigh"', args)
            self.assertIn("gpt-6.3-astra", args)
            self.assertIn("read-only", args)
            Path(args[args.index("-o") + 1]).write_text('{"token":"one"}')
            return subprocess.CompletedProcess(args, 0)

        with patch("forge.dispatch.subprocess.run", side_effect=fake):
            self.assertEqual(invoke({"role": "arbitrate", "cwd": "."}), {"token": "one"})


class Run(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        env = patch.dict(os.environ, HOME=str(root), GIT_CONFIG_NOSYSTEM="1")
        env.start()
        self.addCleanup(env.stop)
        self.repo = root / "fixture"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Fixture")
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        git(self.repo, "commit", "--allow-empty", "-m", "base")
        self.policy = root / "policy.toml"
        self.policy.write_text('allow_exception=true\n[checks]\nsuite=["true"]\n')

    def start(self, *tasks, baseline=False):
        self.path = flow.start(self.repo, plan(*(tasks or [spec()])), self.policy, baseline)

    @property
    def state(self):
        return flow.parse(self.path.read_text())

    def task(self, key="a"):
        return self.state["tasks"][key]

    def write(self, n, key="a", path=None):
        target = Path(self.task(key)["cwd"]) / (path or key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n" * n)

    def send(self, key="a", **fields):
        with flow.locked(self.path) as (state, policy):
            packet = flow.ticket(state, key)
            flow.submit(state, policy, key, {"token": packet["token"], **fields})

    def approve(self, key="a"):
        self.send(
            key, decision="approve", reason="checked", exception_evidence="needed boundary assertion"
        )
        self.send(key, decision="approve", reason="checked", evidence={"C1": "verified line 1"})

    def advance(self):
        with flow.locked(self.path) as (state, policy):
            flow.advance(state, policy)

    def exception(self):
        self.send(action="exception", reason="necessary assertion", verify="retain edge behavior")

    def test_1201_end_to_end(self):
        self.start(baseline=True)
        self.write(1300)
        self.send()
        self.write(1201)
        self.send()
        t = self.task()
        self.assertEqual(t["role"], "resolve")
        self.assertEqual(t["failures"][-1]["trend"], "improving")
        self.exception()
        with self.assertRaises(ValueError):
            self.send(decision="approve", reason="no evidence")
        self.approve()
        self.advance()
        self.assertTrue(self.task()["exception"]["approved"])
        self.assertTrue(self.state["branch"].startswith("codex/forgia-"))
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.state["base"])
        self.assertEqual(len(git(self.repo, "show", self.state["branch"] + ":a").splitlines()), 1201)

    def test_exact_and_missing_criteria(self):
        self.start()
        self.write(1200)
        self.send()
        self.assertEqual(self.task()["role"], "review")
        self.send(decision="approve", reason="ok")
        for bad in ({}, {"C1": ""}, {"other": "OK"}, {"C1": "yes", "extra": "yes"}):
            with self.assertRaises(ValueError):
                self.send(decision="approve", reason="ok", evidence=bad)
        self.assertEqual(self.task()["role"], "accept")

    def test_exception_invalidated(self):
        self.start()
        self.write(1201)
        self.send()
        self.exception()
        self.write(1202)
        self.send(decision="approve", reason="ok", exception_evidence="old")
        self.assertNotIn("exception", self.task())
        self.assertEqual(self.task()["role"], "engineer")
        self.policy.write_text('budget=1400\n[checks]\nsuite=["true"]\n')
        with self.assertRaisesRegex(ValueError, "policy changed"):
            self.send()

    def test_task_and_integration_differ(self):
        self.policy.write_text('integration_budget=1\n[checks]\nsuite=["true"]\n')
        self.start()
        self.write(2)
        self.send()
        self.approve()
        self.advance()
        self.assertTrue(self.state["integration"]["over"])
        self.assertNotIn("branch", self.state)

    def test_hard_failure(self):
        self.policy.write_text('allow_exception=true\n[checks]\nsuite=["false"]\n')
        self.start()
        self.write(1201)
        self.send()
        self.send()
        self.assertIn("check/suite", self.task()["report"]["hard"])
        self.assertEqual(self.task()["role"], "arbitrate")
        with self.assertRaises(ValueError):
            self.exception()

    def test_repeated_action(self):
        self.start()
        self.write(1201)
        self.send()
        for _ in range(2):
            self.send(action="repair", reason="simplify", verify="run suite")
            if self.task()["role"] == "engineer":
                self.send()
        self.assertEqual(self.task()["role"], "blocked")
        self.assertEqual(len(self.task()["decisions"]), 1)

    def test_parallel_and_dependency(self):
        self.start(spec(effort="low"), spec("b"), spec("c", after=["a", "b"]))
        self.assertEqual(self.task()["role"], "mechanical")
        for key in "ab":
            self.write(1, key)
            self.send(key)
            self.approve(key)
        self.advance()
        self.assertTrue((Path(self.task("c")["cwd"]) / "b").exists())
        self.write(2, "c")
        self.send("c")
        self.approve("c")
        self.advance()
        self.assertEqual(git(self.repo, "ls-tree", "--name-only", self.state["branch"]), "a\nb\nc")

    def test_security_and_counts(self):
        self.start(spec(paths=["src", "tests"]))
        self.write(3, path="tests/test_a.py")
        self.write(1, path="src/.env")
        self.write(1, path="outside")
        self.send()
        report = self.task()["report"]
        self.assertEqual(report["weighted"], "2.9")
        self.assertEqual(set(report["hard"]), {"secret", "permissions"})

    def test_review_conflict(self):
        self.start()
        for n in (1, 2):
            self.write(n)
            self.send()
            self.send(decision="reject", issue=f"style-{n}", reason="opposing requests")
        self.assertEqual(self.task()["role"], "arbitrate")

    def test_environment(self):
        self.policy.write_text('[checks]\nsuite=["./check"]\n')
        self.start()
        self.write(1)
        self.send()
        self.assertEqual(self.task()["role"], "blocked")
        with flow.locked(self.path) as (state, policy):
            flow.recheck(state, policy, "a")
        self.assertEqual(self.task()["attempts"], 1)

    def test_replan_retains_limits(self):
        self.start()
        self.write(1400)
        self.send()
        self.send()
        self.send(
            action="replan",
            reason="avoid duplicate mapping",
            verify="test lookup",
            steps=["Reuse current mapping", "Exercise the new keys"],
        )
        packet = flow.ticket(self.state, "a")
        self.assertEqual(packet["budget"], 1200)
        self.assertEqual(packet["task"], spec())
        self.assertEqual(len(packet["resolutions"][0]["steps"]), 2)
        self.assertEqual(self.task()["attempts"], 2)

    def test_replay_and_postapproval_change(self):
        self.start()
        token = flow.ticket(self.state, "a")["token"]
        self.write(2)
        self.send()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.send(token=token, decision="approve", reason="old")
        self.approve()
        self.write(3)
        with self.assertRaisesRegex(ValueError, "changed after approval"):
            self.advance()
        self.assertNotIn("branch", self.state)

    def test_architecture(self):
        self.policy.write_text(
            '[checks]\nsuite=["true"]\n[[architecture]]\nfrom_module="core"\nforbid=["ui"]\n'
        )
        self.start(spec(paths=["src"]))
        (Path(self.task()["cwd"]) / "src").mkdir()
        (Path(self.task()["cwd"]) / "src/core.py").write_text("import ui\n")
        self.send()
        self.assertIn("architecture", self.task()["report"]["hard"])

    def test_no_symlink(self):
        self.start()
        (Path(self.task()["cwd"]) / "a").symlink_to("other")
        self.send()
        self.assertIn("unsupported", self.task()["report"]["hard"])
