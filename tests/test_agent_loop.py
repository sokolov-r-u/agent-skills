"""Public CLI scenarios. Only the GitHub transport is simulated."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class Loop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.repo = home / "checkout"
        self.repo.mkdir()
        self.env = dict(os.environ, OPENCODE_SESSION_ID="owner",
                        PATH=str(home) + os.pathsep + os.environ["PATH"],
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(key, None)
        for name in ("agent-loop", "implement", "tdd", "code-review"):
            shutil.copytree(ROOT / "skills" / name, home / "installed" / name)
        self.cli = home / "installed/agent-loop/scripts/loop.py"
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "dev@example.org")
        self.git("commit", "--allow-empty", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.branch = "feature/demo"
        self.host = dict(repo="example/demo", delegation=True, models=[
            "openai/gpt-6.3-astra#medium"])
        self.gh = home / "gh"
        self.gh.write_text("""#!/bin/sh
case "$1" in
repo) echo example/demo ;;
issue) cat "$0.$3" ;;
*) exit 1 ;;
esac
""")
        self.gh.chmod(0o700)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo,
                                       env=self.env, text=True).strip()

    def call(self, action, ok=True, **payload):
        p = subprocess.run(["python3", str(self.cli), action, self.branch],
                           input=json.dumps(payload), text=True, capture_output=True,
                           env=self.env, cwd=self.repo)
        self.assertTrue(p.stdout, p.stderr)
        result = json.loads(p.stdout)
        self.assertEqual(p.returncode == 0, ok, result)
        self.assertEqual(result["ok"], ok)
        return result

    def test_doctor_checks_installation_and_host(self):
        self.call("doctor", **self.host)
        self.call("doctor", ok=False, **dict(self.host, delegation=False))
        self.call("doctor", ok=False, **dict(self.host, models=[]))
        self.call("doctor", ok=False, **dict(self.host, repo="other/repo"))
        self.assertFalse(self.git("status", "--porcelain"))

    def test_incomplete_installation(self):
        (self.cli.parents[1] / "references/worker.md").unlink()
        self.call("doctor", ok=False, **self.host)

    def test_empty_installed_skill(self):
        (self.cli.parents[2] / "implement/SKILL.md").write_text("  \n")
        result = self.call("doctor", ok=False, **self.host)
        self.assertIn("implement", result["error"])

    def test_missing_tracker_helper_reports_structured_error(self):
        self.cli.with_name("tracker.py").unlink()
        result = self.call("doctor", ok=False, **self.host)
        self.assertIn("tracker.py", result["error"])

    def issue(self, number, blockers=(), **extra):
        nodes = [dict(number=b, state="OPEN", url=f"https://github.com/example/demo/issues/{b}")
                 for b in blockers]
        issue = dict(number=number, title=f"Task {number}", body="Verify behavior",
                     state="OPEN", comments=[], parent=None, labels=[dict(name="ready-for-agent")],
                     blockedBy=dict(totalCount=len(nodes), nodes=nodes))
        Path(f"{self.gh}.{number}").write_text(json.dumps(dict(issue, **extra)))

    def plan(self, ok=True, **extra):
        roles = {key: self.host["models"][0] for key in
                 ("supervisor", "worker", "advisor", "reviewer", "final_reviewer")}
        return self.call("plan", ok=ok, **dict(dict(self.host, roles=roles, base=self.base,
                         issues=[2, 1, 3], baseline="suite passed", local_dependencies=True), **extra))

    def approve(self):
        self.issue(1, parent=dict(number=4))
        self.issue(4, comments=[dict(body="Spec clarification")])
        self.issue(2, [1])
        self.issue(3)
        plan = self.plan()
        return self.call("approve", digest=plan["digest"])

    def test_plan_rejects_role_list_with_structured_error(self):
        self.issue(1)
        roles = ["supervisor", "worker", "advisor", "reviewer", "final_reviewer"]
        result = self.plan(ok=False, issues=[1], roles=roles)
        self.assertIn("roles", result["error"])

    def test_cycle(self):
        self.issue(1, [2])
        self.issue(2, [1])
        self.issue(3)
        self.plan(ok=False)

    def test_external_blocker(self):
        self.issue(1, [7])
        self.issue(2)
        self.issue(3)
        self.plan(ok=False)

    def test_reopened_textual_blocker(self):
        self.issue(1, body="Blocked by: #7")
        self.issue(7, state="CLOSED")
        self.issue(2, [1])
        self.issue(3)
        plan = self.plan()
        self.call("approve", digest=plan["digest"])
        self.issue(7)
        self.call("start", issue=1, ok=False)
        self.call("block", issue=3, reason="out of order", ok=False)
        blocked = self.call("block", issue=1, reason="#7 reopened")
        self.assertEqual(blocked["tasks"]["1"]["reason"], "#7 reopened")
        self.assertEqual(blocked["ready"], [3])
        self.call("start", issue=2, ok=False)
        self.call("start", issue=3)
        self.call("block", issue=1, reason="wrong issue", ok=False)

    def test_policy_requires_opt_in(self):
        self.issue(1)
        self.issue(2, [1])
        self.issue(3)
        self.plan(ok=False, local_dependencies=False)

    def test_approval_is_bound_to_ordered_plan(self):
        self.issue(1)
        self.issue(2, [1])
        self.issue(3)
        self.assertEqual(self.plan()["order"], [1, 2, 3])
        self.call("approve", ok=False, digest="stale")
        self.assertEqual(self.git("branch", "--show-current"), "main")

    def test_approved_order(self):
        result = self.approve()
        self.assertEqual(result["ready"], [1, 3])
        self.call("start", ok=False, issue=3)

    def test_parent_snapshot(self):
        self.approve()
        self.assertEqual(self.call("snapshot", issue=4)["issue"]["comments"][0]["body"],
                         "Spec clarification")

    def test_exclusive_ownership(self):
        self.approve()
        self.assertFalse(self.git("status", "--porcelain"))
        self.env["OPENCODE_SESSION_ID"] = "another"
        self.call("start", ok=False, issue=1)

    def stage(self, text="new"):
        (self.repo / "feature").write_text(text)
        self.git("add", "feature")
        return self.call("submit", checks="suite passed", passed=True)["active"]["tree"]

    def review(self, tree, findings=None):
        return self.call("review", tree=tree, standards="conforms", spec="checked behavior",
                         tests="asserts outcomes", required=findings or [])

    def test_delivery(self):
        self.approve()
        self.call("start", ok=False, issue=2)
        self.call("start", issue=1)
        self.call("integrate", ok=False)
        tree = self.stage()
        self.review(tree, ["missing test"])
        self.call("integrate", ok=False)
        fixed = self.stage("corrected")
        self.assertEqual(self.review(fixed)["active"]["state"], "authorized")
        self.git("commit", "-m", "Build A (#1)")
        result = self.call("integrate")
        self.assertEqual(result["ready"], [2, 3])
        self.call("start", issue=2)
        tree = self.call("submit", checks="existing test passed", passed=True,
                         satisfied=True)["active"]["tree"]
        self.review(tree)
        self.call("start", issue=3)
        self.review(self.stage("C"))
        self.git("commit", "-m", "Build C (#3)")
        self.call("integrate")
        self.call("final")
        tree = self.call("submit", passed=True, checks="all passed")["active"]["tree"]
        result = self.review(tree)
        self.assertEqual(result["phase"], "completed")
        self.assertEqual(self.git("rev-list", "--count", "main..HEAD"), "2")
        self.assertEqual(result["tasks"]["2"]["state"], "satisfied")

    def test_review_requires_test_assessment(self):
        self.approve()
        self.call("start", issue=1)
        tree = self.stage()
        self.call("review", ok=False, tree=tree, standards="ok", spec="ok", required=[])

    def test_interruption_after_commit(self):
        self.approve()
        self.call("start", issue=1)
        tree = self.stage()
        self.review(tree)
        self.git("commit", "-m", "Build (#1)")
        self.env["OPENCODE_SESSION_ID"] = "restart"
        self.call("resume", ok=False)
        state = self.call("resume", takeover=True)
        self.assertEqual(state["tasks"]["1"]["commit"], self.git("rev-parse", "HEAD"))
        self.assertIn("already", self.call("integrate", ok=False)["error"])
        self.call("resume")

    def test_new_supervisor_recovers_working_task_after_host_limit(self):
        self.approve()
        self.call("start", issue=1)
        self.call("decision", scope="run", choice="zero", reason="empty sum")
        for n in (1, 2):
            self.review(self.stage(str(n)))
            self.git("commit", "-m", f"Task #{n}")
            self.call("integrate")
            self.call("start", issue=n+1)
        self.env["OPENCODE_SESSION_ID"] = "fresh-session"
        resumed = self.call("resume", takeover=True)
        self.assertEqual(resumed["active"]["issue"], 3)
        self.assertEqual(resumed["head"], self.git("rev-parse", "HEAD"))
        self.assertEqual(self.call("status")["decisions"][0]["id"], "D1")
        self.call("retry", reason="previous host stopped")
        self.env["OPENCODE_SESSION_ID"] = "owner"
        self.call("block", ok=False, reason="late response from previous session")
        self.assertEqual(self.git("rev-list", "--count", "main..HEAD"), "2")

    def test_missing_ticket_reference(self):
        self.approve()
        self.call("start", issue=1)
        self.review(self.stage("B"))
        self.git("commit", "-m", "Missing reference")
        self.call("integrate", ok=False)
        self.call("resume", ok=False)

    def test_qualified_ticket_reference_must_match_repository(self):
        self.approve()
        self.call("start", issue=1)
        self.review(self.stage())
        self.git("commit", "-m", "Build (other/demo#1)")
        self.call("integrate", ok=False)
        self.call("resume", ok=False)
        self.git("commit", "--amend", "-m", "Build (example/demo#1)")
        self.assertIn(2, self.call("integrate")["ready"])

    def test_retry_limit(self):
        self.approve()
        self.call("start", issue=1)
        self.call("retry", reason="interrupted")
        self.call("retry", ok=False, reason="again")

    def test_consultation_budget(self):
        self.approve()
        self.call("start", issue=1)
        self.call("consult", question="scope")
        self.call("clarify", question="why")
        self.call("clarify", ok=False, question="again")
        self.call("consult", question="test boundary")
        self.call("consult", ok=False, question="again")

    def test_escalation_limit(self):
        self.approve()
        self.call("start", issue=1)
        for _ in range(2):
            self.call("ask", question="permissions")
        self.call("ask", ok=False, question="more")

    def test_partial_run_after_integration_correction(self):
        self.approve()
        self.call("start", issue=1)
        self.call("decision", scope="run", choice="defer", reason="requires approval")
        self.call("block", reason="needs human")
        self.call("start", ok=False, issue=2)
        self.call("start", issue=3)
        self.review(self.stage("C"))
        self.git("commit", "-m", "Build C (#3)")
        self.call("integrate")
        self.call("final")
        tree = self.call("submit", passed=True, checks="all passed")["active"]["tree"]
        self.review(tree, ["missing interaction"])
        self.review(self.stage("fixed"))
        self.git("commit", "-m", "Correct #3")
        result = self.call("integrate")
        self.assertEqual(result["phase"], "partial")
        self.assertEqual(result["decisions"][0]["choice"], "defer")

    def test_refuse_dirty_work(self):
        self.git("config", "status.showUntrackedFiles", "no")
        for n in (1, 2, 3):
            self.issue(n)
        path = self.repo / "user"
        path.write_text("unrelated")
        self.plan(ok=False)
        self.assertEqual(path.read_text(), "unrelated")

    def test_changed_sources_before_branch_creation(self):
        for n in (1, 2, 3):
            self.issue(n)
        plan = self.plan()
        self.issue(2, comments=[dict(body="Agent Brief: new contract")])
        self.call("approve", ok=False, digest=plan["digest"])
        self.assertEqual(self.git("branch", "--show-current"), "main")

    def test_reject_edited_installation(self):
        self.approve()
        self.call("start", issue=1)
        path = self.cli.parents[2] / "implement/SKILL.md"
        path.write_text("changed")
        self.call("retry", ok=False, reason="changed instructions")

    def test_development_copy_cannot_change_installed_instructions(self):
        self.approve()
        self.call("start", issue=1)
        path = self.repo / "skills/implement/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("new development instructions")
        self.git("add", "skills")
        self.call("submit", passed=True, checks="verified")
        self.assertNotEqual(path.read_bytes(), (self.cli.parents[2] / "implement/SKILL.md").read_bytes())

    def test_stale_review(self):
        self.approve()
        self.call("start", issue=1)
        tree = self.stage()
        (self.repo / "feature").write_text("stale")
        self.git("add", "feature")
        self.call("review", ok=False, tree=tree, standards="ok", spec="ok", tests="ok", required=[])
        self.call("resume", ok=False)
        self.assertEqual((self.repo / "feature").read_text(), "stale")

    def test_review_exhaustion(self):
        self.approve()
        self.call("start", issue=1)
        self.review(self.stage(), ["missing case"])
        state = self.review(self.stage("retry"), ["still missing"])
        self.assertEqual(state["active"]["state"], "exhausted")
        self.call("submit", ok=False, passed=True, checks="suite")
        self.call("integrate", ok=False)

    def test_failed_final_verification_needs_reviewed_correction(self):
        self.issue(1)
        plan = self.plan(issues=[1])
        self.call("approve", digest=plan["digest"])
        self.call("start", issue=1)
        self.review(self.stage())
        self.git("commit", "-m", "Build #1")
        self.call("integrate")
        self.call("final")
        self.call("submit", passed=False, checks="integration regression")
        self.review(self.stage("corrected"))
        self.git("commit", "-m", "Correct #1")
        self.assertEqual(self.call("integrate")["phase"], "completed")
