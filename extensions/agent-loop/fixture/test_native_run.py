"""Local synthetic plans, real Pi sessions and disposable Git worktrees."""

import os
import subprocess
import unittest

from test_provenance import IsolatedPiTest


class NativeRunTest(IsolatedPiTest):
    extensions = ("native-run.ts",)

    def setUp(self):
        super().setUp()
        self.repo = self.cwd / "repo"
        self.repo.mkdir()
        self.env.update({
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            "AGENT_LOOP_FIXTURE_ROOT": str(self.cwd),
        })
        self.git("init", "-q")
        (self.repo / "seed.txt").write_text("synthetic seed\n")
        self.git("add", "seed.txt")
        self.git("commit", "-qm", "Baseline")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args, cwd=None):
        return subprocess.check_output(
            ["git", *args], env=self.env, cwd=cwd or self.repo, text=True, timeout=5,
        ).strip()

    def assert_final_history(self):
        worktree = self.cwd / "worktree"
        self.assertEqual(self.git("branch", "--show-current", cwd=worktree), "agent-loop-fixture")
        self.assertEqual(self.git("log", "--format=%s", f"{self.base}..HEAD", cwd=worktree),
                         "Fixture A2\nFixture B\nFixture A1")

    def send(self, master, text):
        os.write(master, (text + "\r").encode())

    def wait_for(self, master, process, event, *, rendered=None):
        self.wait_until(master, process, lambda rows: any(row["event"] == event for row in rows), rendered=rendered)

    def approve(self, master, process):
        self.send(master, "/agent-loop")
        self.wait_for_event_count(master, process, 2, rendered=b"Synthetic plan A1, B, A2")
        self.send(master, "approve")

    def test_cancel_before_approval_leaves_no_worktree_or_dispatch(self):
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Native fixture ready")
            self.send(master, "/agent-loop")
            self.wait_for_event_count(master, process, 2, rendered=b"Synthetic plan A1, B, A2")
            self.send(master, "cancel")
            self.wait_for_event_count(master, process, 3)
        self.assertEqual([row["event"] for row in self.events()], ["ready", "plan", "cancelled"])
        self.assertFalse((self.cwd / "worktree").exists())

    def test_approved_run_pauses_answers_and_reuses_worker_across_b(self):
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Native fixture ready")
            self.approve(master, process)
            self.wait_for(master, process, "holding", rendered=b"B running")
            before_question = self.events()
            self.send(master, "What is running?")
            self.wait_for(master, process, "answer", rendered=b"B is running")
            self.assertEqual(self.events()[len(before_question):], [{"event": "answer", "ticket": "B", "phase": "running"}])
            self.send(master, "/agent-loop pause")
            self.wait_for(master, process, "paused", rendered=b"Paused before B")
            self.send(master, "/agent-loop resume")
            self.wait_for(master, process, "complete", rendered=b"Fixture complete")
            os.write(master, b"\x04")
            self.assertEqual(process.wait(timeout=8), 0)

        rows = self.events()
        committed = [row for row in rows if row["event"] == "commit"]
        self.assertEqual([row["ticket"] for row in committed], ["A1", "B", "A2"])
        self.assertEqual(committed[0]["worker"], committed[2]["worker"])
        self.assertNotEqual(committed[0]["worker"], committed[1]["worker"])
        phases = [row["event"] for row in rows]
        self.assertLess(phases.index("pause-requested"), phases.index("paused"))
        advisory = [row for row in rows if row["event"] == "advice"]
        self.assertEqual(len(advisory), 3)
        self.assertEqual(len({row["session"] for row in advisory}), 1)
        reviews = [row for row in rows if row["event"] == "review"]
        self.assertEqual(len(reviews), 6)
        self.assertEqual(len({row["session"] for row in reviews}), 6)
        expected_tools = {
            "worker-a": ["ask_advisor", "request_review", "write_candidate"],
            "worker-b": ["ask_advisor", "request_review", "write_candidate"],
            "advisor": ["read_seed"], "standards": ["read_candidate"], "spec": ["read_candidate"],
        }
        roles = [row for row in rows if row["event"] == "role"]
        self.assertEqual({row["name"] for row in roles}, set(expected_tools))
        for role in roles:
            self.assertEqual(role["tools"], expected_tools[role["name"]])
        closed = [row["session"] for row in rows if row["event"] == "role-closed"]
        self.assertCountEqual(closed, [row["session"] for row in roles])
        terminal_events = rows[phases.index("complete") + 1:]
        self.assertCountEqual(
            [row["session"] for row in terminal_events if row["event"] == "role-closed"],
            [row["session"] for row in roles if row["name"] in ("worker-a", "worker-b", "advisor")],
        )
        self.assertEqual(phases[-1], "shutdown")
        self.assertEqual(len({row["pid"] for row in rows if "pid" in row}), 1)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assert_final_history()
        self.assertTrue(all((self.cwd / "worktree" / f"{ticket}.txt").is_file() for ticket in ("A1", "B", "A2")))

    def test_explicit_recovery_adopts_committed_effect_and_replaces_lost_sessions(self):
        self.env["AGENT_LOOP_FIXTURE_INTERRUPT"] = "1"
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Native fixture ready")
            self.approve(master, process)
            self.wait_for(master, process, "after-commit", rendered=b"Commit saved, checkpoint pending")
            os.write(master, b"\x04")
            self.assertEqual(process.wait(timeout=8), 0)
        self.assertIn("shutdown", [row["event"] for row in self.events()])
        old_worker = next(row["worker"] for row in self.events() if row["event"] == "commit")
        self.trace.unlink()
        del self.env["AGENT_LOOP_FIXTURE_INTERRUPT"]
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Native fixture ready")
            self.assertEqual([row["event"] for row in self.events()], ["ready"])
            self.send(master, "/agent-loop resume")
            self.wait_for(master, process, "holding")
            self.send(master, "/agent-loop pause")
            self.wait_for(master, process, "paused", rendered=b"Paused before B")
            self.send(master, "/agent-loop resume")
            self.wait_for(master, process, "complete", rendered=b"Fixture complete")
        recovery = [row for row in self.events() if row["event"] == "recovered"]
        self.assertEqual([row["ticket"] for row in recovery], ["A1"])
        new_worker = next(row["worker"] for row in self.events() if row.get("ticket") == "A2" and row["event"] == "commit")
        self.assertNotEqual(old_worker, new_worker)
        self.assert_final_history()

    def test_exit_aborts_active_worker_and_recovery_refuses_ambiguous_worktree(self):
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Native fixture ready")
            self.approve(master, process)
            self.wait_for(master, process, "holding", rendered=b"B running")
            os.write(master, b"\x04")
            self.assertEqual(process.wait(timeout=8), 0)
        self.assertEqual([row["ticket"] for row in self.events() if row["event"] == "commit"], ["A1"])
        self.assertEqual(self.events()[-1]["event"], "shutdown")
        self.trace.unlink()
        worktree = self.cwd / "worktree"
        (worktree / "unexpected.txt").write_text("leave untouched\n")
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Native fixture ready")
            self.send(master, "/agent-loop resume")
            self.wait_for(master, process, "blocked", rendered=b"Fixture blocked")
        self.assertEqual([row["event"] for row in self.events()], ["ready", "blocked"])
        self.assertEqual((worktree / "unexpected.txt").read_text(), "leave untouched\n")
        self.assertEqual(self.git("log", "--format=%s", f"{self.base}..HEAD", cwd=worktree), "Fixture A1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
