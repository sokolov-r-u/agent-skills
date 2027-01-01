"""Exercise the installed Pi host, with no configured models or Worker sessions."""

import errno
import fcntl
import json
import os
import pty
import select
import shutil
import struct
import subprocess
import tempfile
import termios
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent
COMMAND = "/agent-loop #101"
OBSERVED_TUI_COMMAND = {"event": "command", "args": "#101", "mode": "tui", "hasUI": True, "idle": True}


class IsolatedPiTest(unittest.TestCase):
    extensions = ()
    def setUp(self):
        pi = shutil.which("pi")
        if pi is None:
            self.fail("Install Pi and put it on PATH to run the provenance probe")
        self.cwd = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.trace = self.cwd / "trace.jsonl"
        self.env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(self.cwd),
            "XDG_CONFIG_HOME": str(self.cwd / "config"),
            "XDG_CACHE_HOME": str(self.cwd / "cache"),
            "TERM": "xterm-256color",
            "PI_OFFLINE": "1",
            "AGENT_LOOP_PROBE_TRACE": str(self.trace),
        }
        self.pi = [
            pi, "--agent-dir", str(self.cwd / "agent"), "--no-session", "--no-extensions",
            "--no-tools", "--no-mcp", "--no-skills", "--no-prompt-templates", "--no-context-files",
            "--no-themes", "--no-approve",
            *(arg for name in self.extensions for arg in ("-e", str(FIXTURE / name))),
        ]

    def events(self):
        if not self.trace.exists():
            return []
        return [json.loads(line) for line in self.trace.read_text().splitlines()]

    @contextmanager
    def tui(self, *args):
        master, slave = pty.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 120, 0, 0))
            with subprocess.Popen(
                [*self.pi, "--tui-mode", "regular", *args], cwd=self.cwd, env=self.env,
                stdin=slave, stdout=slave, stderr=slave,
            ) as process:
                try:
                    yield master, process
                finally:
                    if process.poll() is None:
                        process.kill()
        finally:
            os.close(slave)
            os.close(master)

    def wait_for_event_count(self, master, process, count, *, rendered=None):
        self.wait_until(master, process, lambda rows: len(rows) >= count, rendered=rendered)
        self.assertEqual(len(self.events()), count, self.events())

    def wait_until(self, master, process, predicate, *, rendered=None):
        deadline = time.monotonic() + 10
        output = bytearray()
        while process.poll() is None and time.monotonic() < deadline:
            if predicate(self.events()) and (rendered is None or rendered in output):
                break
            readable, _, _ = select.select([master], [], [], 0.05)
            if readable:
                try:
                    output.extend(os.read(master, 8192))
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
        evidence = f"trace={self.events()}\nTUI tail={output[-4000:]!r}"
        if rendered is not None:
            self.assertTrue(rendered in output, f"Missing rendered marker {rendered!r}. {evidence}")
        self.assertTrue(predicate(self.events()), evidence)


class ProvenanceTest(IsolatedPiTest):
    extensions = ("observe-command.ts", "inject-command.ts")

    def test_terminal_submission_and_extension_expansion_reach_same_handler(self):
        with self.tui() as (master, process):
            self.wait_for_event_count(master, process, 1, rendered=b"Provenance probe ready")
            for count, text in enumerate(
                ("Please prepare Agent Loop for #101", COMMAND, "/probe-inject plain", "/probe-inject expanded"), 2
            ):
                os.write(master, (text + "\r").encode())
                self.wait_for_event_count(master, process, count)

        self.assertEqual(self.events(), [
            {"event": "start", "mode": "tui", "tools": []},
            {"event": "input", "source": "interactive", "text": "Please prepare Agent Loop for #101"},
            OBSERVED_TUI_COMMAND,
            {"event": "input", "source": "extension", "text": COMMAND},
            OBSERVED_TUI_COMMAND,
        ])

    def test_startup_prompt_can_enter_command_handler_in_tui(self):
        with self.tui(COMMAND) as (master, process):
            self.wait_for_event_count(master, process, 2)
        self.assertEqual(self.events(), [
            {"event": "start", "mode": "tui", "tools": []},
            OBSERVED_TUI_COMMAND,
        ])

    def test_print_prompt_can_enter_command_handler_but_is_not_tui(self):
        result = subprocess.run(
            [*self.pi, "--print", COMMAND], cwd=self.cwd, env=self.env,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.events(), [
            {"event": "start", "mode": "print", "tools": []},
            {**OBSERVED_TUI_COMMAND, "mode": "print", "hasUI": False},
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)
