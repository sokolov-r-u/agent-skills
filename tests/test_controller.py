"""Public Controller scenarios using the same disposable tracker as the bootstrap."""
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import sys
import time
import unittest

import test_agent_loop


class Controller(unittest.TestCase):
    def setUp(self):
        fixture = test_agent_loop.Loop()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        fixture.env["FIXTURE_PREVIOUS_REVIEW"] = str(fixture.repo.parent / "previous-review.json")
        self.cli = fixture.cli.with_name("controller.py")
        self.host = self.cli.with_name("fixture_acp.py")
        self.observer_bin = fixture.repo.parent / "observer-bin"
        self.observer_bin.mkdir()
        (self.observer_bin / "git").symlink_to(shutil.which("git"))
        for tool in ("opencode", "gh"):
            trap = self.observer_bin / tool
            trap.write_text('#!/bin/sh\n: > "${0%/*}/unexpected-call"\nexit 1\n')
            trap.chmod(0o700)
        fixture.issue(1)
        self.models = {
            role: {"model": "fixture/agent", "effort": "medium"}
            for role in ("worker", "advisor", "standards", "spec",
                         "integration", "final_standards", "final_spec")
        }

    def invoke(self, action, **data):
        f = self.fixture
        return subprocess.run(
            [sys.executable, "-B", str(self.cli), action, f.branch],
            input=json.dumps(data), text=True, capture_output=True,
            cwd=f.repo, env=f.env, timeout=30,
        )

    def call(self, action, expected=True, **data):
        result = self.invoke(action, **data)
        self.assertTrue(result.stdout, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["ok"], expected, output)
        self.assertEqual(result.returncode == 0, expected, output)
        return output

    def plan(self, scenario="success", issues=(1,), checks=None, **limits):
        return self.call(
            "plan", repo="example/demo", base=self.fixture.base, issues=list(issues),
            local_dependencies=True, baseline="existing suite passed",
            checks=checks or [{"argv": ["git", "diff", "--check"], "label": "whitespace"}],
            roles=self.models, coordinator={"model": "fixture/coordinator", "effort": "medium"},
            fixture_acp=scenario,
            limits={"prompts": 30, "timeout_seconds": 10, **limits},
        )

    def observe(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-B", str(self.cli), *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
            cwd=cwd or self.fixture.repo, env=self.observer_env(),
        )

    def observer_env(self):
        return {"PATH": str(self.observer_bin), "HOME": os.environ.get("HOME", str(self.fixture.repo.parent))}

    def test_terminal_discovery_and_selection_across_worktrees(self):
        f = self.fixture
        root = f.repo / ".git" / "agent-loop"
        help_output = self.observe("--help")
        for action in ("list", "status", "watch", "logs", "metrics"):
            self.assertIn(action, help_output.stdout)
        self.assertEqual(json.loads(self.observe("list", "--json").stdout)["runs"], [])
        missing = self.observe("status", "--run", "missing", "--json")
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse(root.exists())

        first = self.plan()
        f.branch = "feature/second"
        second = self.plan()
        linked = f.repo.parent / "linked"
        f.git("worktree", "add", "--detach", str(linked), f.base)
        listing = self.observe("list", "--json", cwd=linked)
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertEqual({run["id"] for run in json.loads(listing.stdout)["runs"]},
                         {first["id"], second["id"]})
        ambiguous = self.observe("status", cwd=linked)
        self.assertNotEqual(ambiguous.returncode, 0)
        self.assertIn("--run", ambiguous.stderr)
        invalid = self.observe("status", "--run", "typo:feature/demo", "--json", cwd=linked)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertFalse(json.loads(invalid.stdout)["ok"])
        self.assertNotIn(first["id"], invalid.stdout)
        self.assertNotIn(second["id"], invalid.stdout)
        selected = self.observe("status", "--run", f.branch, "--json", cwd=linked)
        self.assertEqual(json.loads(selected.stdout)["id"], second["id"])
        selected = self.observe("status", "--run", first["id"], cwd=linked)
        self.assertIn("feature/demo", selected.stdout)
        self.assertIn("planned", selected.stdout)

    def test_terminal_rejects_a_selector_matching_distinct_run_ids_and_branches(self):
        first = self.plan()
        self.fixture.branch = first["id"]
        second = self.plan()

        ambiguous = self.observe("status", "--run", first["id"], "--json")
        self.assertNotEqual(ambiguous.returncode, 0)
        self.assertIn("ambiguous", json.loads(ambiguous.stdout)["error"])
        for selector, expected in ((f'id:{first["id"]}', first["id"]),
                                   (f'branch:{first["id"]}', second["id"])):
            result = self.observe("status", "--run", selector, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["id"], expected)

    def test_terminal_reads_report_measured_and_unknown_usage_without_leaking_evidence(self):
        f = self.fixture
        f.issue(1, [9], body="private ticket body")
        f.issue(2)
        planned = self.plan(issues=(1, 2), checks=[
            {"argv": ["git", "diff", "--check"], "label": "private verification label"}
        ])
        self.call("approve", digest=planned["digest"])
        root = f.repo / ".git" / "agent-loop"

        def artifact_contents():
            return {path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
                    for path in root.rglob("*") if path.is_file()}

        before = artifact_contents()
        head = f.git("rev-parse", "HEAD")
        responses = {}
        for action in ("status", "logs", "metrics"):
            result = self.observe(action, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            for secret in ("private ticket body", "private verification label",
                           "must never be persisted", '"session":', '"reason":'):
                self.assertNotIn(secret, result.stdout)
            responses[action] = json.loads(result.stdout)
            self.assertIn(planned["id"], self.observe(action).stdout)
        status = responses["status"]
        self.assertEqual(status["phase"], "partial")
        self.assertEqual(status["activity"], "inactive")
        self.assertEqual(status["verified"], [2])
        self.assertEqual(status["blocked"], [1])
        self.assertEqual(status["last_progress"]["event"], "controller_stopped")
        events = responses["logs"]["events"]
        self.assertLessEqual(len(events), 20)
        self.assertEqual(events[-1]["event"], "controller_stopped")
        self.assertEqual([event["sequence"] for event in events],
                         sorted(event["sequence"] for event in events))
        metrics = responses["metrics"]["metrics"]
        self.assertEqual(metrics["input_tokens"], 700)
        self.assertEqual(metrics["cost"], {"USD": 7})
        worker = metrics["assignments"]["worker"]
        self.assertEqual(worker["requested"], {
            "model": "fixture/agent", "effort": "medium", "source": "approved Controller dispatch",
        })
        self.assertEqual(worker["observed"], {
            "model": "fixture/agent", "effort": "medium", "source": "ACP session configuration",
        })
        self.assertEqual(worker["context"], {
            "used": 120, "size": 8192, "source": "ACP session/update usage_update",
        })
        logs = json.loads(self.observe("logs", "--limit", "200", "--json").stdout)["events"]
        for kind, field in (("dispatch", "requested"), ("session", "observed"), ("context", "context")):
            event = next(event for event in logs if event["event"] == kind and event.get("role") == "worker")
            self.assertEqual(event[field], worker[field])
        self.assertIsNone(metrics["model_calls"])
        self.assertIsNone(metrics["cache_write_tokens"])
        self.assertIn("unknown", self.observe("metrics").stdout)
        self.assertEqual(artifact_contents(), before)
        self.assertEqual(f.git("rev-parse", "HEAD"), head)
        self.assertFalse((self.observer_bin / "unexpected-call").exists())

    def test_terminal_metrics_distinguish_missing_identifiers_from_no_events(self):
        self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        for prompts, events, expected in (
            (0, [], {"sessions": 0, "resumed_prompts": 0, "tools": 0}),
            (1, [{"event": "dispatch", "role": "worker", "requested": {
                "model": "private value\n", "effort": "medium", "extra": "private value",
            }}, {"event": "tool", "session": "worker"}],
             {"sessions": None, "resumed_prompts": None, "tools": None}),
            (1, [{"event": "session", "session": "worker"},
              {"event": "dispatch", "session": "worker", "resumed": False},
              {"event": "tool", "session": "worker"}],
             {"sessions": 1, "resumed_prompts": 0, "tools": None}),
        ):
            with self.subTest(events=events):
                numbered = [dict(event, sequence=index) for index, event in enumerate(events, 1)]
                checkpoint.write_text(json.dumps({**saved, "prompts": prompts, "events": numbered}))
                result = self.observe("metrics", "--json")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("private value", result.stdout)
                metrics = json.loads(result.stdout)["metrics"]
                self.assertEqual({key: metrics[key] for key in expected}, expected)
        checkpoint.write_text(json.dumps({**saved, "events": [
            {"event": "dispatch", "role": "worker"},
            {"event": "session"}, {"event": "context"},
        ]}))
        metrics = json.loads(self.observe("metrics", "--json").stdout)["metrics"]
        self.assertEqual(metrics["assignments"]["worker"], {
            "requested": None, "observed": None, "context": None,
        })
        logs = json.loads(self.observe("logs", "--json").stdout)["events"]
        for event, field in zip(logs, ("requested", "observed", "context")):
            self.assertIsNone(event[field])

    def test_terminal_metrics_require_usage_for_the_latest_dispatch_of_a_reused_session(self):
        self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        events = [
            {"event": "session", "session": "worker"},
            {"event": "dispatch", "session": "worker", "resumed": False, "role": "worker"},
            {"event": "usage", "session": "worker", "inputTokens": 100, "outputTokens": 10,
             "cost": {"amount": 1, "currency": "USD"}},
            {"event": "dispatch", "session": "worker", "resumed": True, "role": "worker"},
        ]
        for extra, expected in (
            ([], (None, None, None)),
            ([{"event": "usage", "session": "worker", "inputTokens": 125}], (125, None, None)),
        ):
            with self.subTest(extra=extra):
                numbered = [dict(event, sequence=index) for index, event in enumerate(events + extra, 1)]
                checkpoint.write_text(json.dumps({**saved, "prompts": 2, "events": numbered}))
                result = self.observe("metrics", "--json")
                self.assertEqual(result.returncode, 0, result.stderr)
                metrics = json.loads(result.stdout)["metrics"]
                self.assertEqual(metrics["resumed_prompts"], 1)
                self.assertEqual(tuple(metrics[k] for k in ("input_tokens", "output_tokens", "cost")), expected)

    def test_terminal_metrics_do_not_report_partial_dispatch_history_as_run_totals(self):
        self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        events = [
            {"event": "session", "session": "worker", "sequence": 1},
            {"event": "dispatch", "session": "worker", "resumed": False, "sequence": 2},
            {"event": "usage", "session": "worker", "sequence": 3, "inputTokens": 100, "outputTokens": 10,
             "cost": {"amount": 1, "currency": "USD"}},
        ]
        checkpoint.write_text(json.dumps({**saved, "prompts": 2, "events": events}))
        for action in ("metrics", "status"):
            result = self.observe(action, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            metrics = json.loads(result.stdout)["metrics"]
            self.assertEqual(metrics["prompts"], 2)
            for key in ("input_tokens", "output_tokens", "cost", "sessions", "resumed_prompts"):
                self.assertIsNone(metrics[key], key)
        self.assertIn("input_tokens: unknown", self.observe("metrics").stdout)

    def test_terminal_logs_keep_available_records_without_totals_for_event_gaps(self):
        self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        events = [
            {"event": "session", "session": "worker", "sequence": 1},
            {"event": "dispatch", "session": "worker", "resumed": False, "sequence": 2},
            {"event": "usage", "session": "worker", "sequence": 4, "inputTokens": 100},
        ]
        checkpoint.write_text(json.dumps({**saved, "prompts": 1, "events": events}))
        for action in ("metrics", "status"):
            result = self.observe(action, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            metrics = json.loads(result.stdout)["metrics"]
            self.assertEqual(metrics["prompts"], 1)
            for key in ("tools", "assistant_message_chunks", "input_tokens", "sessions", "resumed_prompts"):
                self.assertIsNone(metrics[key], key)
        result = self.observe("logs", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        logs = json.loads(result.stdout)
        self.assertIsNone(logs["total_events"])
        self.assertEqual([event["sequence"] for event in logs["events"]], [1, 2, 4])
        self.assertIn("event history incomplete", self.observe("logs").stdout)

    def test_terminal_preserves_last_progress_around_an_incomplete_event(self):
        self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        events = [
            {"event": "dispatch", "session": "worker", "resumed": False, "sequence": 1},
            {"message": "private malformed payload"},
            {"event": "controller_stopped", "outcome": "interrupted", "sequence": 2},
        ]
        checkpoint.write_text(json.dumps({**saved, "prompts": 1, "events": events}))

        status = self.observe("status", "--json")
        logs = self.observe("logs", "--json")
        for result in (status, logs):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("private malformed payload", result.stdout)
        status, logs = (json.loads(result.stdout) for result in (status, logs))
        self.assertEqual(status["last_progress"], {
            "sequence": 2, "event": "controller_stopped", "outcome": "interrupted",
        })
        self.assertIsNone(status["metrics"]["resumed_prompts"])
        self.assertEqual([event["event"] for event in logs["events"]], ["dispatch", "controller_stopped"])
        self.assertIsNone(logs["total_events"])

    def test_terminal_omits_unusable_event_names_and_leaves_history_totals_unknown(self):
        self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        planned = {"event": "planned", "sequence": 1, "timestamp": 10}
        for name in ("", "private unrecognized event name"):
            with self.subTest(name=name):
                events = [planned, {"event": name, "sequence": 2, "timestamp": 20}]
                checkpoint.write_text(json.dumps({**saved, "prompts": 0, "events": events}))
                views = {}
                for action in ("status", "logs", "metrics"):
                    result = self.observe(action, "--json")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    views[action] = json.loads(result.stdout)

                self.assertEqual(views["status"]["last_progress"], planned)
                self.assertEqual(views["logs"]["events"], [planned])
                self.assertIsNone(views["logs"]["total_events"])
                for action in ("status", "metrics"):
                    metrics = views[action]["metrics"]
                    self.assertEqual(metrics["prompts"], 0)
                    for key in ("tools", "assistant_message_chunks", "sessions", "resumed_prompts",
                                "elapsed_seconds"):
                        self.assertIsNone(metrics[key], key)

    def test_interrupted_status_shows_last_recorded_children_without_changing_ownership(self):
        planned = self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        saved = json.loads(checkpoint.read_text())
        checkpoint.write_text(json.dumps({
            **saved, "phase": "interrupted", "uncertain_stop": True,
            "children": [4123, "private value", False, -1, 0],
        }))
        before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns)
                  for path in checkpoint.parent.iterdir() if path.is_file()}
        result = self.observe("status", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("private value", result.stdout)
        status = json.loads(result.stdout)
        self.assertEqual(status["id"], planned["id"])
        self.assertEqual(status["activity"], "unknown")
        self.assertTrue(status["uncertain_stop"])
        self.assertEqual(status["recorded_child_groups"], [4123])
        self.assertIn("Last recorded child process groups: 4123", self.observe("status").stdout)
        self.assertEqual({path.name: (path.read_bytes(), path.stat().st_mtime_ns)
                          for path in checkpoint.parent.iterdir() if path.is_file()}, before)

    def test_incomplete_checkpoint_and_stale_heartbeat_are_reported_without_claiming_liveness(self):
        planned = self.plan()
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        # A checkpoint from a dead execution host may outlast its owner.
        checkpoint.write_text(json.dumps({
            "version": 1, "id": planned["id"], "branch": self.fixture.branch,
            "phase": "executing", "process": {"heartbeat": 1},
        }))
        lock = checkpoint.with_name("writer.lock")
        lock.unlink()
        result = json.loads(self.observe("status", "--json").stdout)
        self.assertEqual(result["phase"], "executing")
        self.assertEqual(result["activity"], "heartbeat-stale")
        self.assertTrue(result["uncertain_stop"])
        self.assertFalse(result["tasks_complete"])
        self.assertIsNone(result["last_progress"])
        self.assertIsNone(result["metrics"]["prompts"])
        self.assertIsNone(json.loads(self.observe("logs", "--json").stdout)["events"])
        self.assertFalse(lock.exists())
        checkpoint.write_text('{"truncated":')
        corrupt = self.observe("status", "--json")
        self.assertNotEqual(corrupt.returncode, 0)
        self.assertIn("checkpoint", json.loads(corrupt.stdout)["error"])
        self.assertEqual(checkpoint.read_text(), '{"truncated":')
        self.assertFalse(lock.exists())

    def test_terminal_status_marks_missing_approved_tickets_unknown(self):
        self.fixture.issue(2)
        self.plan(issues=(1, 2))
        checkpoint, = (self.fixture.repo / ".git" / "agent-loop").rglob("run.json")
        status = json.loads(self.observe("status", "--json").stdout)
        self.assertTrue(status["tasks_complete"])

        saved = json.loads(checkpoint.read_text())
        del saved["tasks"]["2"]
        checkpoint.write_text(json.dumps(saved))
        status = json.loads(self.observe("status", "--json").stdout)
        self.assertFalse(status["tasks_complete"])
        self.assertEqual(status["tasks"]["1"]["state"], "pending")
        self.assertNotIn("2", status["tasks"])
        result = self.observe("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Blocked: unknown", result.stdout)
        self.assertIn("Ticket data incomplete", result.stdout)

    def test_watch_during_atomic_checkpoints_and_watch_exit_leave_execution_alone(self):
        controller = self.run_held()
        f = self.fixture
        with subprocess.Popen(
            [sys.executable, "-B", str(self.cli), "watch", "--json"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            cwd=f.repo, env=self.observer_env(),
        ) as watcher, selectors.DefaultSelector() as output:
            try:
                output.register(watcher.stdout, selectors.EVENT_READ)
                self.assertTrue(output.select(5), "watch did not emit an initial checkpoint")
                first = json.loads(watcher.stdout.readline())
                self.assertEqual(first["phase"], "executing")
                self.assertEqual(first["active"]["issue"], 1)
                self.assertEqual(first["metrics"]["prompts"], 1)
                self.assertIsNone(first["metrics"]["input_tokens"])

                # The writer replaces the checkpoint as it acknowledges the pause.
                self.call("pause")
                stdout, _ = controller.communicate(timeout=10)
                self.assertEqual(json.loads(stdout)["phase"], "paused")
                deadline = time.monotonic() + 5
                while True:
                    self.assertTrue(output.select(max(0, deadline - time.monotonic())))
                    update = json.loads(watcher.stdout.readline())
                    self.assertEqual(update["id"], first["id"])
                    if update["phase"] == "paused":
                        break
                self.assertEqual(update["activity"], "inactive")
                self.assertEqual(update["metrics"]["prompts"], 1)
            finally:
                if watcher.poll() is None:
                    watcher.send_signal(signal.SIGINT)
                watcher.communicate(timeout=5)

    def test_stopping_watch_while_controller_is_running_does_not_send_control(self):
        controller = self.run_held()
        f = self.fixture
        with subprocess.Popen(
            [sys.executable, "-B", str(self.cli), "watch", "--json"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            cwd=f.repo, env=self.observer_env(),
        ) as watcher, selectors.DefaultSelector() as output:
            try:
                output.register(watcher.stdout, selectors.EVENT_READ)
                self.assertTrue(output.select(5))
                self.assertEqual(json.loads(watcher.stdout.readline())["phase"], "executing")
            finally:
                if watcher.poll() is None:
                    watcher.send_signal(signal.SIGINT)
                watcher.communicate(timeout=5)
        self.assertEqual(watcher.returncode, 0)
        self.assertIsNone(controller.poll())
        self.assertEqual(self.call("status")["phase"], "executing")
        self.assertFalse(list((f.repo / ".git" / "agent-loop").rglob("control.json")))

    def test_digest_refusal_and_reviewed_delivery(self):
        plan = self.plan()
        self.assertIn("may leave", plan["warning"])
        self.assertEqual(plan["controls"], ["status", "pause", "resume", "cancel"])
        self.call("approve", expected=False, digest="stale")
        self.assertEqual(self.fixture.git("branch", "--show-current"), "main")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(self.fixture.git("rev-list", "--count", "HEAD"), "2")
        self.assertEqual(self.fixture.git("log", "-1", "--format=%s"), "Implement #1")
        status = self.call("status")
        self.assertEqual(status["tasks"]["1"]["commit"], self.fixture.git("rev-parse", "HEAD"))
        self.assertEqual(status["metrics"]["prompts"], 7)
        self.assertEqual(status["metrics"]["resumed_prompts"], 1)
        self.assertEqual(status["metrics"]["tools"], 7)
        self.assertEqual(status["metrics"]["input_tokens"], 700)
        self.assertEqual(status["metrics"]["cache_read_tokens"], 140)
        self.assertEqual(status["metrics"]["reasoning_tokens"], 14)
        self.assertEqual(status["metrics"]["cost"], {"USD": 7})
        self.assertIsNone(status["metrics"]["cache_write_tokens"])
        self.assertIsNone(status["metrics"]["model_calls"])
        self.assertNotIn("must never be persisted", json.dumps(status))

    def install_test_opencode(self):
        executable = self.fixture.repo.parent / "opencode"
        executable.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "assert sys.argv[1:] == ['acp']\n"
            "assert os.environ['TEST_PROFILE'] == 'inherited'\n"
            f"os.execl(sys.executable, sys.executable, '-B', {str(self.host)!r}, 'success')\n")
        executable.chmod(0o700)
        self.fixture.env["TEST_PROFILE"] = "inherited"

    def test_installed_skill_default_entry(self):
        self.install_test_opencode()
        self.fixture.git("remote", "add", "origin", "https://github.com/example/demo.git")
        remotes = self.fixture.git("remote", "-v")
        skill = self.cli.parents[1]
        entry = (skill / "SKILL.md").read_text()
        self.assertIn("read `references/controller.md` from disk", entry)
        self.assertNotIn("verification_acp", entry)
        self.assertIn("omit all adapter fields", (skill / "references/controller.md").read_text())
        self.assertIn("[Python Controller](references/controller.md) by default", entry)
        self.assertIn("[Supervisor bootstrap](references/bootstrap.md) only on explicit user request", entry)
        command = re.search(r"`python3 -B <installed-agent-loop>/(\S+) ACTION BRANCH`", entry)
        self.assertIsNotNone(command)
        self.cli = skill / command[1]
        self.assertEqual(self.cli.name, "controller.py")
        for link in re.findall(r"\]\((references/[^)]+)\)", entry):
            self.assertTrue((skill / link).is_file(), link)
        plan = self.call(
            "plan", repo="example/demo", base=self.fixture.base, issues=[1],
            baseline="suite passed", limits={"prompts": 7},
            checks=[{"argv": ["git", "diff", "--check"], "label": "whitespace"}],
            roles=self.models, coordinator={"model": "fixture/coordinator", "effort": "medium"})
        self.assertEqual(plan["host_mode"], "opencode")
        self.assertEqual(plan["metrics"]["prompts"], 0)
        self.assertEqual(self.call("approve", digest=plan["digest"])["phase"], "completed")
        self.assertEqual(self.call("status")["tasks"]["1"]["commit"], self.fixture.git("rev-parse", "HEAD"))
        self.assertEqual(self.fixture.git("remote", "-v"), remotes)
        self.assertEqual(self.fixture.git("rev-parse", "main"), self.fixture.base)
        self.assertEqual(self.fixture.git("branch", "--show-current"), self.fixture.branch)

    def test_linked_worktree_keeps_main_checkout_and_shared_remote(self):
        f = self.fixture
        url = "git@github.com:example/demo.git"
        f.git("remote", "add", "origin", url)
        main = f.repo
        linked = main.parent / "linked"
        f.git("worktree", "add", "--detach", str(linked), f.base)
        f.repo = linked
        plan = self.plan()
        self.assertEqual(self.call("approve", digest=plan["digest"])["phase"], "completed")
        self.assertEqual(f.git("branch", "--show-current"), f.branch)
        f.repo = main
        self.assertEqual(f.git("branch", "--show-current"), "main")
        self.assertEqual(f.git("rev-parse", "HEAD"), f.base)
        self.assertEqual(f.git("remote", "get-url", "origin"), url)

    def test_opencode_requires_explicit_budget_and_matching_remote(self):
        self.install_test_opencode()
        baseline = dict(
            repo="example/demo", base=self.fixture.base, issues=[1], baseline="suite passed",
            checks=[{"argv": ["git", "diff", "--check"], "label": "whitespace"}],
            roles=self.models, coordinator={"model": "fixture/coordinator", "effort": "medium"},
        )
        self.call("plan", expected=False, limits={}, **baseline)
        self.call("plan", expected=False, limits={"prompts": 7}, verification_acp={}, **baseline)
        self.call("plan", expected=False, limits={"prompts": 7}, fixture_acp=None, **baseline)
        planned = self.call("plan", limits={"prompts": 7}, **baseline)
        self.assertEqual(planned["host_mode"], "opencode")
        self.assertEqual(planned["metrics"]["prompts"], 0)
        self.fixture.git("remote", "add", "origin", "git@github.com:example/demo.git")
        planned = self.call("plan", limits={"prompts": 7}, **baseline)
        self.fixture.git("remote", "set-url", "--push", "origin", "git@github.com:example/demo.git")
        self.fixture.git("remote", "set-url", "origin", "git@github.com:example/other.git")
        rejected = self.call("approve", expected=False, digest=planned["digest"])
        self.assertIn("Checkout remote does not match", rejected["error"])
        self.assertEqual(self.fixture.git("branch", "--show-current"), "main")
        self.call("plan", expected=False, limits={"prompts": 7}, **baseline)

    def test_corrected_ticket_order_and_cross_ticket_fix(self):
        self.fixture.issue(2, [1])
        self.fixture.issue(3)
        plan = self.plan("cross", (2, 1, 3))
        self.assertEqual(plan["order"], [1, 2, 3])
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(self.fixture.git("log", "--reverse", "--format=%s").splitlines(),
                         ["base", "Implement #1", "Implement #2", "Implement #3", "Implement #1"])
        self.assertTrue((self.fixture.repo / "cross-fixed").is_file())
        self.assertEqual(result["final"]["fixes"], 1)

    def test_required_ticket_correction_reuses_worker_and_reviews_fresh(self):
        plan = self.plan("correction")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["tasks"]["1"]["fixes"], 1)
        self.assertEqual((self.fixture.repo / "ticket-1").read_text(), "fixed")
        reviews = [e for e in result["events"] if e["event"] == "dispatch"
                   and e["ticket"] == 1 and e["operation"] == "review"]
        self.assertEqual([e["role"] for e in reviews], ["standards", "spec"] * 2)
        self.assertFalse(any(e["resumed"] for e in reviews))

    def test_external_blocker_leaves_independent_ticket_eligible(self):
        self.fixture.issue(1, [9])
        self.fixture.issue(2, [1])
        self.fixture.issue(3)
        plan = self.plan(issues=(1, 2, 3))
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "partial")
        self.assertEqual(result["tasks"]["1"]["state"], "blocked")
        self.assertEqual(result["tasks"]["2"]["state"], "pending")
        self.assertEqual(result["tasks"]["3"]["state"], "integrated")
        self.assertEqual(self.fixture.git("log", "-1", "--format=%s"), "Implement #3")

    def test_satisfied_ticket_needs_no_commit(self):
        plan = self.plan("satisfied")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["tasks"]["1"]["state"], "satisfied")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_final_verification_failure_requires_reviewed_correction(self):
        # A committed marker is visible only after task-level verification has passed.
        check = {"argv": [sys.executable, "-c", "import subprocess; "
                 "raise SystemExit(subprocess.run(['git', 'cat-file', '-e', 'HEAD:fail-final'], "
                 "stderr=subprocess.DEVNULL).returncode == 0 "
                 "and not __import__('pathlib').Path('cross-fixed').exists())"], "label": "integration"}
        plan = self.plan("failed-check", checks=[check])
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertIn("integration failed", result["final"]["failed_checks"])
        self.assertEqual(result["final"]["fixes"], 1)

    def assert_refused_report(self, scenario, message):
        plan = self.plan(scenario)
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn(message, result["reason"])
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_unsolicited_permission_denied(self):
        self.assert_refused_report("permission", "requested permission")

    def test_stale_report_rejected(self):
        self.assert_refused_report("stale", "use the token from the current assignment")

    def test_malformed_report_rejected(self):
        self.assert_refused_report("malformed", "Assignment ended without an accepted structured result")
        status = self.observe("status", "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout)["last_progress"]["failure"], {
            "kind": "invalid-report", "method": "session/prompt",
        })

    def test_missing_structured_review_retries_only_the_failed_axis_and_completes(self):
        plan = self.plan("invalid-review-once")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["tasks"]["1"]["commit"], self.fixture.git("rev-parse", "HEAD"))
        ticket_dispatches = [event for event in result["events"]
                             if event["event"] == "dispatch" and event["ticket"] == 1]
        self.assertEqual([(event["role"], event["operation"]) for event in ticket_dispatches], [
            ("worker", "work"), ("standards", "review"), ("spec", "review"),
            ("spec", "review"), ("worker", "commit"),
        ])
        self.assertEqual(len({event["assignment"] for event in ticket_dispatches}), 5)
        self.assertFalse(any(event["event"] == "review" and event["round"] != 0
                             for event in result["events"]))

    def test_repeated_missing_structured_review_interrupts_without_authorizing_commit(self):
        plan = self.plan("invalid-review-always")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["prompts"], 4)
        self.assertEqual(result["active"]["state"], "reviewing")
        self.assertEqual(result["active"]["tree"], self.fixture.git("write-tree"))
        self.assertEqual(set(result["active"]["review_batch"]["reports"]), {"standards"})
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        self.assertIn("spec review for 1: Assignment ended without an accepted structured result", result["reason"])
        retries = [event for event in result["events"] if event["event"] == "result_retry"]
        self.assertEqual([(event["ticket"], event["role"]) for event in retries], [(1, "spec")])
        resumed = self.call("resume")
        self.assertEqual(resumed["phase"], "interrupted")
        self.assertEqual(resumed["prompts"], result["prompts"])
        self.assertIn("structured result retry already exhausted", resumed["reason"])

    def test_reviewer_corrects_rejected_tool_arguments_in_the_same_turn(self):
        plan = self.plan("review-tool-correction")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["tasks"]["1"]["commit"], self.fixture.git("rev-parse", "HEAD"))
        ticket_spec = [event for event in result["events"] if event["event"] == "dispatch"
                       and event["ticket"] == 1 and event["role"] == "spec"]
        self.assertEqual(len(ticket_spec), 1)
        self.assertFalse(any(event["event"] == "result_retry" for event in result["events"]))

    def test_structured_run_all_roles_without_assistant_text(self):
        self.fixture.issue(2, body="Blocked by: #1")
        plan = self.plan("structured-full", issues=(1, 2))
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["metrics"]["assistant_message_chunks"], 0)
        dispatches = [event for event in result["events"] if event["event"] == "dispatch"]
        self.assertEqual({event["role"] for event in dispatches}, set(self.models))
        self.assertEqual({event["operation"] for event in dispatches}, {"work", "advise", "review", "commit"})
        first_worker = [event for event in dispatches if event["ticket"] == 1 and event["role"] == "worker"]
        self.assertEqual(len({event["session"] for event in first_worker}), 1)
        self.assertGreater(len(first_worker), 2)
        self.assertEqual(result["order"], [1, 2])
        self.assertEqual(result["tasks"]["1"]["fixes"], 1)
        self.assertEqual(result["final"]["fixes"], 1)
        self.assertEqual(self.fixture.git("rev-list", "--count", "HEAD"), "4")

    def test_lost_work_result_requests_only_a_report_and_preserves_implementation(self):
        plan = self.plan("work-result-lost")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        dispatches = [event for event in result["events"] if event["event"] == "dispatch"
                      and event["ticket"] == 1 and event["operation"] == "work"]
        self.assertEqual([event["report_only"] for event in dispatches], [False, True])
        self.assertEqual(len({event["session"] for event in dispatches}), 1)
        self.assertEqual(result["tasks"]["1"]["attempts"], 1)
        self.assertEqual((self.fixture.repo / "ticket-1").read_text(), "initial")

    def test_report_retry_cannot_exceed_approved_prompt_cap(self):
        plan = self.plan("work-result-never", prompts=1)
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["prompts"], 1)
        self.assertEqual(result["active"]["pending_work_result"], self.fixture.git("write-tree"))
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_commit_is_reconciled_when_its_structured_result_is_lost(self):
        plan = self.plan("commit-result-lost")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(self.fixture.git("rev-list", "--count", "HEAD"), "2")
        self.assertEqual(result["tasks"]["1"]["commit"], self.fixture.git("rev-parse", "HEAD"))
        reconciled = [event for event in result["events"] if event["event"] == "integration_recovered"]
        self.assertEqual(len(reconciled), 1)
        self.assertEqual(sum(event["event"] == "dispatch" and event["operation"] == "commit"
                             for event in result["events"]), 1)

    def test_missing_commit_result_with_unchanged_head_requires_reconciliation(self):
        plan = self.plan("unapplied-commit")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["active"]["state"], "authorized")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        refused = self.call("resume", expected=False)
        self.assertIn("inspect hooks and side effects", refused["error"])
        self.assertEqual(self.call("status")["metrics"]["prompts"], result["prompts"])

    def test_in_progress_git_operation_prevents_a_report_retry(self):
        plan = self.plan("git-operation-report-lost")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("Git operation in progress", result["reason"])
        self.assertEqual(result["prompts"], 1)
        self.assertEqual((self.fixture.repo / "ticket-1").read_text(), "initial")

    def test_in_progress_git_operation_in_review_copy_prevents_retry(self):
        plan = self.plan("readonly-git-operation")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("Git operation in progress", result["reason"])
        self.assertEqual(result["prompts"], 3)
        self.assertEqual(set(result["active"]["review_batch"]["reports"]), {"standards"})
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_checked_correction_after_rejected_work_requires_only_a_new_report(self):
        check = {"argv": [sys.executable, "-c", "from pathlib import Path; "
                         "raise SystemExit(Path('ticket-1').read_text() != 'corrected')"],
                 "label": "required content"}
        plan = self.plan(checks=[check])
        rejected = self.call("approve", digest=plan["digest"])
        self.assertEqual(rejected["phase"], "interrupted")
        self.assertIn("Checks must pass", rejected["reason"])
        (self.fixture.repo / "ticket-1").write_text("corrected")
        self.fixture.git("add", "ticket-1")
        self.call("resume", expected=False)
        recovered = self.call("resume", preserve_work=True)
        self.assertEqual(recovered["phase"], "completed")
        work = [event for event in recovered["events"] if event["event"] == "dispatch"
                and event["ticket"] == 1 and event["operation"] == "work"]
        self.assertEqual([event["report_only"] for event in work], [False, True])
        self.assertEqual((self.fixture.repo / "ticket-1").read_text(), "corrected")

    def test_outcome_rejected_by_git_can_be_corrected_without_replaying_work(self):
        plan = self.plan("wrong-work-outcome")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("Confirm existing behavior or stage work", result["reason"])
        self.assertNotIn("received_work", result["active"])
        recovered = self.call("resume")
        self.assertEqual(recovered["phase"], "completed")
        self.assertEqual(recovered["tasks"]["1"]["state"], "satisfied")
        work = [event for event in recovered["events"] if event["event"] == "dispatch"
                and event["ticket"] == 1 and event["operation"] == "work"]
        self.assertEqual([event["report_only"] for event in work], [False, True])
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_structured_human_decision_round_trip(self):
        plan = self.plan("human-decision")
        paused = self.call("approve", digest=plan["digest"])
        self.assertEqual(paused["phase"], "paused")
        self.assertEqual(paused["exception"]["alternatives"], ["first", "second"])
        finished = self.call("resume", decision="first")
        self.assertEqual(finished["phase"], "completed")
        self.assertEqual(finished["decisions"][-1]["choice"], "first")

    def test_missing_tool_is_reported_without_spending_a_prompt(self):
        plan = self.plan("mcp-unavailable", timeout_seconds=2)
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["prompts"], 0)
        self.assertIn("submit_result MCP did not list", result["reason"])

    def test_tool_crash_preserves_state_without_an_automatic_retry(self):
        plan = self.plan("mcp-crash")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["prompts"], 1)
        self.assertIn("submit_result MCP was unavailable", result["reason"])
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        self.assertEqual((self.fixture.repo / "ticket-1").read_text(), "initial")
        recovered = self.call("resume")
        self.assertEqual(recovered["phase"], "completed")
        work = [event for event in recovered["events"] if event["event"] == "dispatch"
                and event["ticket"] == 1 and event["operation"] == "work"]
        self.assertEqual([event["report_only"] for event in work], [False, True])

    def test_invalid_acp_envelope_is_reported_as_an_interruption(self):
        plan = self.plan("invalid-acp-envelope")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["reason"], "Malformed ACP envelope during session/prompt")
        self.assertEqual(result["prompts"], 1)
        self.assertEqual(result["children"], [])
        status = self.observe("status", "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout)["last_progress"]["failure"], {
            "kind": "invalid-message", "method": "session/prompt",
        })

    def test_quota_during_spec_review_preserves_work_without_retry(self):
        self.fixture.issue(2)
        plan = self.plan("quota-during-review", issues=(1, 2))
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("resume explicitly", result["reason"])
        self.assertNotIn("synthetic-secret-provider-detail", json.dumps(result))
        self.assertEqual(result["prompts"], 3)
        self.assertEqual(result["children"], [])
        self.assertFalse(result["uncertain_stop"])
        self.assertEqual(result["tasks"]["2"]["state"], "pending")
        self.assertEqual(result["active"]["state"], "reviewing")
        self.assertEqual(result["active"]["tree"], self.fixture.git("write-tree"))
        self.assertEqual(set(result["active"]["review_batch"]["reports"]), {"standards"})
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        status = self.observe("status", "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout)["last_progress"]["failure"], {
            "kind": "rpc-error", "method": "session/prompt", "code": -32602,
            "provider_code": "subscription_sharing_usage_limit_exceeded",
        })
        self.assertNotIn("synthetic-secret-provider-detail", status.stdout)
        text = self.observe("status")
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("Restore subscription capacity before resuming.", text.stdout)

    def test_unknown_host_error_keeps_safe_diagnostics(self):
        plan = self.plan("unknown-host-error")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("session/prompt", result["reason"])
        self.assertIn("-32603", result["reason"])
        self.assertNotIn("synthetic-secret-provider-detail", json.dumps(result))
        status = self.observe("status", "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(json.loads(status.stdout)["last_progress"]["failure"], {
            "kind": "rpc-error", "method": "session/prompt", "code": -32603,
        })

    def test_out_of_phase_commit_report_rejected(self):
        self.assert_refused_report("out-of-phase", "outcome: choose")

    def test_array_review_evidence_interrupts_without_authorizing_commit(self):
        plan = self.plan("review-arrays")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        self.assertEqual(result["active"]["state"], "reviewing")
        self.assertEqual(result["active"]["tree"], self.fixture.git("write-tree"))
        self.assertIn("standards review for 1", result["reason"])
        self.assertIn("tests: must be a nonempty string", result["reason"])
        self.assertIn("checks: must be a nonempty string", result["reason"])
        self.assertEqual([event["operation"] for event in result["events"]
                          if event["event"] == "dispatch"], ["work", "review", "review"])

    def test_missing_review_evidence_interrupts(self):
        self.assert_refused_report("review-missing", "evidence: required")

    def test_blank_review_evidence_interrupts(self):
        self.assert_refused_report("review-blank", "tests: must be a nonempty string")

    def test_malformed_final_review_evidence_does_not_verify_integration(self):
        plan = self.plan("final-review-malformed")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("final_spec review for final", result["reason"])
        self.assertIn("checks: must be a nonempty string", result["reason"])
        self.assertIn("required: expected an array of nonempty strings", result["reason"])
        self.assertNotIn("final", result)
        self.assertEqual(result["tasks"]["1"]["commit"], self.fixture.git("rev-parse", "HEAD"))
        self.assertEqual(result["active"]["state"], "reviewing")
        self.assertEqual(result["active"]["tree"], self.fixture.git("rev-parse", "HEAD^{tree}"))

    def test_fixture_path_refuses_other_acp_host(self):
        plan = self.plan("not-fixture")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("offline ACP fixture", result["reason"])
        self.assertEqual(result["metrics"]["prompts"], 0)

    def test_fixture_plan_refuses_external_command_before_launch(self):
        result = self.call(
            "plan", expected=False, repo="example/demo", base=self.fixture.base,
            fixture_acp=["opencode", "acp"], limits={},
        )
        self.assertIn("bundled ACP fixture scenario", result["error"])
        self.assertEqual(self.fixture.git("branch", "--show-current"), "main")

    def test_timeout_bounds_write_when_acp_stops_reading(self):
        self.fixture.issue(1, body="Large synthetic requirements " * 40000)
        plan = self.plan("stalled-stdin", timeout_seconds=1)
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("timed out while writing", result["reason"])
        self.assertEqual(result["children"], [])
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_unavailable_assignment_never_prompts(self):
        plan = self.plan("wrong-model")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("approved model and effort", result["reason"])
        self.assertEqual(result["metrics"]["prompts"], 0)

    def test_disconnect_does_not_authorize_progress(self):
        self.assert_refused_report("disconnect", "ACP disconnected")

    def test_disconnect_after_authorized_commit_recovers_once(self):
        plan = self.plan("after-commit")
        incomplete = self.call("approve", digest=plan["digest"])
        self.assertEqual(incomplete["phase"], "interrupted")
        self.assertEqual(incomplete["active"]["state"], "authorized")
        head = self.fixture.git("rev-parse", "HEAD")
        result = self.call("resume")
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["tasks"]["1"]["commit"], head)
        self.assertEqual(self.fixture.git("rev-list", "--count", "HEAD"), "2")
        self.assertEqual(len([e for e in result["events"] if e["event"] == "integration_recovered"]), 1)

    def test_final_correction_does_not_repeat_after_commit_recovery(self):
        plan = self.plan("after-final-commit")
        incomplete = self.call("approve", digest=plan["digest"])
        self.assertEqual(incomplete["phase"], "interrupted")
        self.assertEqual(incomplete["active"]["issue"], "final")
        head = self.fixture.git("rev-parse", "HEAD")
        self.fixture.issue(1, body="Changed after the final commit")
        result = self.call("resume")
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(result["final"]["commit"], head)
        self.assertEqual(result["metrics"]["prompts"], incomplete["metrics"]["prompts"])
        self.assertEqual(result["children"], [])
        self.assertIsNone(result["process"])
        self.assertFalse(result["uncertain_stop"])

    def test_commit_on_other_branch_does_not_count_as_integrated(self):
        plan = self.plan("wrong-branch")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("Wrong Integration Branch", result["reason"])
        self.assertEqual(result["head"], self.fixture.git("rev-parse", self.fixture.branch))
        self.assertNotEqual(result["head"], self.fixture.git("rev-parse", "HEAD"))

    def test_commit_blocker_keeps_the_reviewed_tree_for_recovery(self):
        plan = self.plan("commit-blocked")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(result["reason"], "Approved Git inspection tool unavailable")
        self.assertEqual(result["active"]["state"], "authorized")
        self.assertEqual(result["active"]["tree"], self.fixture.git("write-tree"))
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        refused = self.call("resume", expected=False)
        self.assertIn("inspect hooks and side effects", refused["error"])
        self.assertEqual(self.call("status")["metrics"]["prompts"], result["prompts"])

    def test_worker_blocker_with_unfinished_edits_preserves_the_reason_and_work(self):
        plan = self.plan("blocked-dirty")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("Resolve working changes with the user first", result["reason"])
        self.assertIn("README doctest could not import the fixture module", result["reason"])
        self.assertEqual(result["active"]["state"], "working")
        self.assertEqual((self.fixture.repo / "ticket-1").read_text(), "unfinished")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        self.assertEqual(result["metrics"]["prompts"], 1)

        resumed = self.call("resume", preserve_work=True)
        self.assertEqual(resumed["phase"], "completed")
        self.assertEqual(resumed["tasks"]["1"]["state"], "integrated")
        self.assertNotIn("reason", resumed["tasks"]["1"])
        self.assertTrue(any("README doctest could not import" in event.get("reason", "")
                            for event in resumed["events"] if event["event"] == "controller_stopped"))

    def test_required_fixes_exhausted_needs_attention(self):
        plan = self.plan("exhausted", task_fixes=0)
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "needs-attention")
        self.assertEqual(result["active"]["state"], "exhausted")
        self.call("resume", expected=False)

    def run_held(self, scenario="hold"):
        plan = self.plan(scenario)
        f = self.fixture
        process = subprocess.Popen(
            [sys.executable, "-B", str(self.cli), "approve", f.branch],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=f.repo, env=f.env, text=True,
        )
        self.addCleanup(self.close_process, process)
        process.stdin.write(json.dumps({"digest": plan["digest"]}))
        process.stdin.close()
        process.stdin = None
        deadline = time.monotonic() + 10
        while True:
            if scenario == "hold" and (f.repo / "pending").exists():
                break
            if scenario == "hold-submission" and (f.repo / "ticket-1").exists():
                status = self.call("status")
                if (status["metrics"]["tools"] or 0) >= 2:
                    break
            self.assertIsNone(process.poll())
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        return process

    def test_pause_revokes_submitted_result_and_resume_only_requests_its_report(self):
        process = self.run_held("hold-submission")
        self.call("pause")
        stdout, _ = process.communicate(timeout=10)
        paused = json.loads(stdout)
        self.assertEqual(paused["phase"], "paused")
        self.assertNotIn("received_work", paused["active"])
        result = self.call("resume")
        self.assertEqual(result["phase"], "completed")
        work = [event for event in result["events"] if event["event"] == "dispatch"
                and event["ticket"] == 1 and event["operation"] == "work"]
        self.assertEqual([event["report_only"] for event in work], [False, True])
        self.assertEqual(self.fixture.git("rev-list", "--count", "HEAD"), "2")

    def test_cancel_revokes_submitted_result_without_authorizing_progress(self):
        process = self.run_held("hold-submission")
        self.call("cancel")
        stdout, _ = process.communicate(timeout=10)
        cancelled = json.loads(stdout)
        self.assertEqual(cancelled["phase"], "cancelled")
        self.assertNotIn("received_work", cancelled["active"])
        self.assertEqual(cancelled["prompts"], 1)
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        self.call("resume", expected=False)

    @staticmethod
    def close_process(process):
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=5)

    def test_pause_resume_and_observer_leave_single_commit(self):
        process = self.run_held()
        self.assertEqual(self.call("status")["phase"], "executing")
        self.assertEqual(self.call("status")["metrics"]["prompts"], 1)
        f = self.fixture
        with subprocess.Popen([sys.executable, "-B", str(self.cli), "status", f.branch],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, cwd=f.repo, env=f.env) as observer:
            observer.stdin.write(b"{}")
            observer.stdin.close()
            observer.stdout.close()
            observer.wait(timeout=5)
        self.assertEqual(self.call("status")["phase"], "executing")
        self.assertEqual(self.call("pause")["control"], "pause-pending")
        stdout, _ = process.communicate(timeout=10)
        self.assertEqual(json.loads(stdout)["phase"], "paused")
        self.call("resume", expected=False)
        self.fixture.git("add", "pending")
        result = self.call("resume", preserve_work=True)
        self.assertEqual(result["phase"], "completed")
        self.assertNotIn("reason", result)
        stops = [e for e in result["events"] if e["event"] == "controller_stopped"]
        self.assertEqual(stops[0]["reason"], "pause requested")
        self.assertEqual(result["tasks"]["1"]["attempts"], 1)
        self.assertEqual(self.fixture.git("rev-list", "--count", "HEAD"), "2")
        self.assertEqual((self.fixture.repo / "pending").read_text(), "preserve")

    def test_resume_rechecks_approved_requirements(self):
        process = self.run_held()
        self.call("pause")
        stdout, _ = process.communicate(timeout=10)
        self.assertEqual(json.loads(stdout)["phase"], "paused")
        self.fixture.issue(1, body="Changed after approval")
        rejection = self.call("resume", expected=False, preserve_work=True)
        self.assertIn("Source #1 changed", rejection["error"])
        self.assertEqual(self.call("status")["phase"], "paused")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)

    def test_cancellation_keeps_edits_without_resuming(self):
        process = self.run_held()
        self.assertEqual(self.call("cancel")["control"], "cancel-pending")
        stdout, _ = process.communicate(timeout=10)
        self.assertEqual(json.loads(stdout)["phase"], "cancelled")
        self.call("resume", expected=False, preserve_work=True)
        self.assertEqual((self.fixture.repo / "pending").read_text(), "preserve")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
