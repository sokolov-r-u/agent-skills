"""Public Controller scenarios using the same disposable tracker as the bootstrap."""
import json
import re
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
        self.cli = fixture.cli.with_name("controller.py")
        self.host = self.cli.with_name("fixture_acp.py")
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
        self.assert_refused_report("stale", "Stale or unauthorized")

    def test_malformed_report_rejected(self):
        self.assert_refused_report("malformed", "Expecting value")

    def test_out_of_phase_commit_report_rejected(self):
        self.assert_refused_report("out-of-phase", "Out-of-phase assignment report")

    def test_array_review_evidence_interrupts_without_authorizing_commit(self):
        plan = self.plan("review-arrays")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertEqual(self.fixture.git("rev-parse", "HEAD"), self.fixture.base)
        self.assertEqual(result["active"]["state"], "reviewing")
        self.assertEqual(result["active"]["tree"], self.fixture.git("write-tree"))
        self.assertIn("Standards review for ticket #1", result["reason"])
        self.assertIn("tests must be a nonempty string", result["reason"])
        self.assertIn("checks must be a nonempty string", result["reason"])
        self.assertEqual([event["operation"] for event in result["events"]
                          if event["event"] == "dispatch"], ["work", "review"])

    def test_missing_review_evidence_interrupts(self):
        self.assert_refused_report("review-missing", "evidence must be a nonempty string")

    def test_blank_review_evidence_interrupts(self):
        self.assert_refused_report("review-blank", "tests must be a nonempty string")

    def test_malformed_final_review_evidence_does_not_verify_integration(self):
        plan = self.plan("final-review-malformed")
        result = self.call("approve", digest=plan["digest"])
        self.assertEqual(result["phase"], "interrupted")
        self.assertIn("Spec review for final integration", result["reason"])
        self.assertIn("checks must be a nonempty string", result["reason"])
        self.assertIn("required must be an array of nonempty strings", result["reason"])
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

    def run_held(self):
        plan = self.plan("hold")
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
        while not (f.repo / "pending").exists():
            self.assertIsNone(process.poll())
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        return process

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
        result = self.call("resume", preserve_work=True)
        self.assertEqual(result["phase"], "completed")
        self.assertNotIn("reason", result)
        stops = [e for e in result["events"] if e["event"] == "controller_stopped"]
        self.assertEqual(stops[0]["reason"], "pause requested")
        self.assertEqual(result["tasks"]["1"]["attempts"], 2)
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
