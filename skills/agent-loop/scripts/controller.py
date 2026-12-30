"""Experimental sequential Controller. See references/controller.md."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

import loop
from acp import ACP, Interrupted, group_stopped
from tracker import fetch, require, revalidate


ROLES = {"worker", "advisor", "standards", "spec", "integration", "final_standards", "final_spec"}
CONTROLS = ["status", "pause", "resume", "cancel"]
WARNING = "Closing the tab or application may leave work running and consuming the approved budget."
TERMINAL = {"completed", "partial", "needs-attention", "cancelled"}
COUNTERS = {"input_tokens": "inputTokens", "output_tokens": "outputTokens",
            "cache_read_tokens": "cachedReadTokens", "cache_write_tokens": "cachedWriteTokens",
            "reasoning_tokens": "thoughtTokens"}
TOKEN = re.compile(r"[\w./:#-]{1,150}", re.ASCII)


def read(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def strings(value):
    return isinstance(value, list) and loop.all_strings(value)


def check_repository(repo):
    require(isinstance(repo, str) and re.fullmatch(r"[\w.-]+/[\w.-]+", repo),
            "Expected owner/repository")
    require(loop.command("gh", "repo", "view", repo, "--json", "nameWithOwner",
                         "--jq", ".nameWithOwner") == repo, "Repository identity mismatch")
    remotes = loop.git("remote", "-v")
    if remotes:
        require(any(re.search(rf"[:/]{re.escape(repo)}(?:\.git)?\s+\(fetch\)$", line, re.I)
                    for line in remotes.splitlines()), "Checkout remote does not match repository")


def host_command(data):
    require("verification_acp" not in data,
            "Legacy verification_acp plan: review local OpenCode permissions and create a new plan")
    if "fixture_acp" in data:
        fixture = data["fixture_acp"]
        require(isinstance(fixture, str) and re.fullmatch(r"[a-z][a-z-]{0,40}", fixture),
                "Supply a bundled ACP fixture scenario name")
        script = Path(__file__).with_name("fixture_acp.py").resolve()
        require(script.is_file(), "Reinstall the bundled ACP fixture")
        return "fixture", [sys.executable, "-IB", str(script), fixture]
    require(type(data["limits"].get("prompts")) is int and data["limits"]["prompts"] > 0,
            "Set an explicit approved prompt cap for OpenCode")
    executable = shutil.which("opencode")
    require(executable, "OpenCode is missing from PATH; install it before planning")
    return "opencode", [str(Path(executable).absolute()), "acp"]


def make_plan(data, branch):
    loop.clean()
    require(isinstance(data.get("limits"), dict), "Expected an execution limits object")
    require(loop.git("rev-parse", "HEAD") == data["base"], "Check out the approved base")
    require(not loop.git("branch", "--list", branch), "Choose a new Integration Branch")
    check_repository(data["repo"])
    mode, argv = host_command(data)
    require(all(Path(__file__).resolve().parents[1].joinpath("references", name).is_file()
                for name in ("controller.md", "controller-roles.md")), "Reinstall the complete Controller skill")
    roles = data["roles"]
    require(isinstance(roles, dict) and set(roles) == ROLES, "Select a model and effort for every role")
    for role in [data["coordinator"], *roles.values()]:
        require(isinstance(role, dict) and set(role) == {"model", "effort"}
                and all(isinstance(v, str) and TOKEN.fullmatch(v) for v in role.values()),
                "Invalid model or effort")
    require(loop.all_strings([data["baseline"]]), "Record baseline results")
    checks = data["checks"]
    require(isinstance(checks, list) and checks and all(
        isinstance(check, dict) and set(check) == {"argv", "label"}
        and strings(check["argv"]) and loop.all_strings([check["label"]]) for check in checks
    ), "Approve labeled verification commands")
    limits = {**loop.LIMITS, "prompts": 30, "timeout_seconds": 120, **data["limits"]}
    require(set(limits) == set(loop.LIMITS) | {"prompts", "timeout_seconds"}
            and all(type(v) is int and v >= 0 for v in limits.values())
            and all(limits[k] for k in ("attempts", "failures", "prompts", "timeout_seconds")),
            "Invalid execution limits")
    snapshots, deps, order = loop.freeze(data, retain_external=True)
    return dict(branch=branch, request=data, host_mode=mode, argv=argv,
                installation=loop.installation(), snapshots=snapshots,
                dependencies=deps, order=order, limits=limits)


class Controller:
    def __init__(self, path, state):
        self.path, self.run = path, state
        self.control = path.with_name("control.json")
        self.signal = None
        self.context = {}
        self.session = None
        self.last_heartbeat = 0

    def checkpoint(self):
        loop.save(self.path, self.run)

    def event(self, event_type, **details):
        events = self.run["events"]
        correlation = {**self.context, **details}
        if self.session and "session" not in correlation:
            correlation["session"] = self.session
        events.append(dict(sequence=len(events) + 1, timestamp=time.time(),
                           run=self.run["id"], event=event_type, **correlation))
        self.checkpoint()

    def tick(self):
        now = time.time()
        if now - self.last_heartbeat >= 0.5:
            self.run["process"]["heartbeat"] = now
            self.last_heartbeat = now
            self.checkpoint()
        if self.control.exists():
            request = read(self.control)
            if request["epoch"] == self.run["epoch"]:
                return request["action"]
        return self.signal

    def check_stop(self):
        require(not self.run["uncertain_stop"], "Previous child activity is uncertain")
        action = self.tick()
        if action:
            raise Interrupted(action, True)

    def start_host(self, role, task, cwd=None):
        self.check_stop()
        require(self.run["prompts"] < self.run["limits"]["prompts"], "Prompt budget exhausted")
        request = self.run["request"]
        cwd = cwd or Path.cwd()
        host = ACP(self.run["argv"], cwd, self.tick, self.event,
                   self.run["limits"]["timeout_seconds"])
        self.run["children"].append(host.process.pid)
        self.checkpoint()
        try:
            session = host.open(cwd, **request["roles"][role], fixture=self.run["host_mode"] == "fixture")
        except BaseException:
            self.close_host(host)
            raise
        key = uuid.uuid4().hex
        self.event("session", session=key, ticket=task["issue"], role=role,
                   attempt=task["attempts"], round=task["fixes"], observed=request["roles"][role])
        return host, session, key

    def close_host(self, host):
        if host.close():
            self.run["children"].remove(host.process.pid)
        else:
            self.run["uncertain_stop"] = True
        self.checkpoint()

    def dispatch(self, role, task, operation, sources, expected, handle=None, cwd=None):
        self.check_stop()
        self.verify_git(task)
        require(self.run["prompts"] < self.run["limits"]["prompts"], "Prompt budget exhausted")
        self.context = dict(ticket=task["issue"], assignment=uuid.uuid4().hex,
                            role=role, attempt=task["attempts"], round=task["fixes"])
        identity = dict(run=self.run["id"], **self.context)
        new = handle is None
        host, session, self.session = self.start_host(role, task, cwd) if new else handle
        try:
            self.check_stop()
            self.run["prompts"] += 1
            self.event("dispatch", operation=operation, resumed=host.prompts > 0,
                       requested=self.run["request"]["roles"][role])
            host.prompts += 1
            started = time.monotonic()
            report = host.prompt(session, dict(identity=identity, operation=operation,
                                               sources=sources, outcomes=expected))
            require(isinstance(report, dict) and report.get("identity") == identity,
                    "Stale or unauthorized assignment report")
            outcome = report.get("outcome")
            require(isinstance(outcome, str) and outcome in expected, "Out-of-phase assignment report")
            self.event("result", outcome=outcome, duration_seconds=time.monotonic() - started)
            return report
        finally:
            if new:
                self.close_host(host)
            self.context = {}
            self.session = None

    def verify_git(self, task):
        require(loop.git("branch", "--show-current") == self.run["branch"], "Wrong Integration Branch")
        require(loop.git("rev-parse", "HEAD") == self.run["head"], "Unexpected HEAD; preserve work")
        if task["state"] in ("reviewing", "authorized"):
            require(loop.staged_tree() == task["tree"], "Submitted tree changed")

    def checks(self, task):
        self.verify_git(task)
        before = loop.staged_tree()
        results = []
        for check in self.run["request"]["checks"]:
            self.check_stop()
            started = time.monotonic()
            with subprocess.Popen(check["argv"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  start_new_session=True) as process:
                self.run["children"].append(process.pid)
                self.checkpoint()
                try:
                    while process.poll() is None:
                        self.check_stop()
                        require(time.monotonic() - started < self.run["limits"]["timeout_seconds"],
                                "Verification command timed out")
                        time.sleep(0.05)
                finally:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                    process.wait(timeout=2)
                    if group_stopped(process.pid):
                        self.run["children"].remove(process.pid)
                    else:
                        self.run["uncertain_stop"] = True
                    self.checkpoint()
            passed = process.returncode == 0
            self.event("check", ticket=task["issue"], label=check["label"], passed=passed,
                       duration_seconds=time.monotonic() - started)
            results.append((check["label"], passed))
        self.verify_git(task)
        require(loop.staged_tree() == before, "Verification commands changed the staged tree")
        return all(passed for _, passed in results), ", ".join(
            f"{label} {'passed' if passed else 'failed'}" for label, passed in results
        )

    def sources(self, task):
        keys = self.run["snapshots"] if task["issue"] == "final" else (
            str(task["issue"]), *self.run["spec_keys"]
        )
        return {
            "requirements": [self.run["snapshots"][k] for k in keys],
            "checks": self.run["request"]["checks"],
            "base": self.run["request"]["base"] if task["issue"] == "final" else task["start"],
            "cwd": str(Path.cwd()),
        }

    def guide(self, name):
        return (Path(__file__).resolve().parents[1] / "references" / name).read_text()

    def skill(self, name):
        return (Path(__file__).resolve().parents[2] / name / "SKILL.md").read_text()

    def review(self, task):
        batch = task.get("review_batch", {})
        if batch.get("tree") != task["tree"] or batch.get("round") != task["fixes"]:
            batch = {"tree": task["tree"], "round": task["fixes"], "reports": {}}
            task["review_batch"] = batch
        reports = batch["reports"]
        for axis in ("standards", "spec"):
            if axis in reports:
                continue
            role = f"final_{axis}" if task["issue"] == "final" else axis
            with tempfile.TemporaryDirectory(prefix="agent-loop-review-") as workdir:
                root = Path(workdir)
                self.review_checkout(root, task)
                sources = dict(self.sources(task), cwd=str(root), tree=task["tree"],
                               axis=axis, guide=self.guide("controller-roles.md"),
                               shared_review=self.skill("code-review"), command_results=task["checks"])
                report = self.dispatch(role, task, "review", sources, ["review_reported"], cwd=root)
            errors = [
                f"{key} must be a nonempty string"
                for key in ("evidence", "tests", "checks")
                if not loop.all_strings([report.get(key)])
            ]
            required = report.get("required")
            if required != [] and not strings(required):
                errors.append("required must be an array of nonempty strings (use [] for no findings)")
            scope = "final integration" if task["issue"] == "final" else f"ticket #{task['issue']}"
            require(not errors, f"Invalid {axis.title()} review for {scope}: {'; '.join(errors)}")
            self.verify_git(task)
            reports[axis] = {key: report[key] for key in ("evidence", "tests", "checks", "required")}
            self.event("review_axis", ticket=task["issue"], axis=axis, tree=task["tree"],
                       round=task["fixes"], required=len(report["required"]))
        loop.review(self.run, task, dict(
            tree=task["tree"], standards=reports["standards"]["evidence"],
            spec=reports["spec"]["evidence"], tests=" / ".join(
                f"{r['tests']} ({r['checks']})" for r in reports.values()),
            required=reports["standards"]["required"] + reports["spec"]["required"],
        ))
        self.event("review", ticket=task["issue"], round=task["fixes"],
                   state=task["state"], tree=task["tree"])

    def review_checkout(self, root, task):
        self.verify_git(task)
        patch = subprocess.check_output(["git", "diff", "--cached", "--binary", "--no-ext-diff"])
        loop.git("clone", "--no-local", "--no-checkout", ".", str(root))
        loop.git("-C", str(root), "remote", "remove", "origin")
        loop.git("-C", str(root), "switch", "--detach", self.run["head"])
        if patch:
            subprocess.run(["git", "-C", str(root), "apply", "--index"], input=patch,
                           capture_output=True, check=True, timeout=60)
        require(loop.git("-C", str(root), "write-tree") == task["tree"], "Review copy differs from submitted tree")

    def work(self, task, handle, role):
        sources = dict(self.sources(task), guide=self.guide("controller-roles.md"),
                       shared_implementation=self.skill("implement"), shared_tdd=self.skill("tdd"),
                       required=task["reviews"][-1]["required"] if task["reviews"] else [],
                       decision_log=self.run["decisions"],
                       failed_checks=task.get("failed_checks", []))
        if task["issue"] == "final":
            sources["integration"] = {
                "mode": "correction" if task["fixes"] else "verification",
                "head": self.run["head"],
                "ticket_outcomes": {
                    number: {key: delivery[key] for key in ("state", "commit") if key in delivery}
                    for number, delivery in self.run["tasks"].items()
                },
            }
        outcomes = ["ready_for_review", "already_satisfied", "advice_requested",
                    "human_input_required", "blocked"]
        while True:
            result = self.dispatch(role, task, "work", sources, outcomes, handle)
            outcome = result["outcome"]
            require(loop.all_strings([result["evidence"]]), "Supply applicable Worker evidence")
            if outcome == "advice_requested":
                require(loop.all_strings([result["question"]]), "Supply a technical question")
                loop.record(self.run, task, "consult", {"question": result["question"]})
                self.checkpoint()
                tree = loop.staged_tree()
                with tempfile.TemporaryDirectory(prefix="agent-loop-advice-") as workdir:
                    root = Path(workdir)
                    self.review_checkout(root, dict(task, state="reviewing", tree=tree))
                    advice = self.dispatch("advisor", task, "advise", dict(
                        self.sources(task), cwd=str(root), guide=self.guide("controller-roles.md"),
                        question=result["question"],
                    ), ["advice_reported"], cwd=root)
                require(loop.all_strings([advice["evidence"]]), "Supply the recommendation and evidence")
                loop.record(self.run, task, "decision", dict(
                    scope="task", choice="Return advisory recommendation to Worker",
                    reason=advice["evidence"],
                ))
                sources["advice"] = advice["evidence"]
                self.event("decision", ticket=task["issue"], decision=self.run["decisions"][-1]["id"])
                continue
            if outcome == "human_input_required":
                require(loop.all_strings([result["question"]]) and strings(result["alternatives"])
                        and loop.all_strings([result["consequences"], result["recommendation"]]),
                        "A human decision requires alternatives, recommendation and consequences")
                loop.record(self.run, task, "ask", {"question": result["question"]})
                self.run["exception"] = {k: result[k] for k in (
                    "question", "alternatives", "consequences", "recommendation", "evidence")}
                raise Interrupted("pause", True)
            if outcome == "blocked":
                try:
                    loop.clean()
                except ValueError as error:
                    raise ValueError(f"{error}. Worker blocker: {result['evidence']}") from error
                task["reason"] = result["evidence"]
                loop.finish(self.run, task, "blocked")
                return
            passed, evidence = self.checks(task)
            task["worker_evidence"] = result["evidence"]
            loop.submit(self.run, task, dict(passed=passed, checks=evidence,
                                           satisfied=outcome == "already_satisfied"))
            self.event("verification", ticket=task["issue"], state=task["state"])
            return

    def execute_task(self, task):
        role = "integration" if task["issue"] == "final" else "worker"
        handle = None
        try:
            while self.run.get("active") is task:
                if task["state"] == "reviewing":
                    self.review(task)
                    continue
                if task["state"] == "exhausted":
                    self.run.update(phase="needs-attention", reason="Required corrections exhausted")
                    return
                if handle is None:
                    handle = self.start_host(role, task)
                if task["state"] == "working":
                    self.work(task, handle, role)
                    self.checkpoint()
                    continue
                require(task["state"] == "authorized", "Unexpected task state")
                report = self.dispatch(role, task, "commit", dict(
                    tree=task["tree"], parent=task["start"], ticket=task["issue"],
                    affected=self.run["order"], cwd=str(Path.cwd()),
                    guide=self.guide("controller-roles.md"),
                ), ["commit_reported", "blocked"], handle)
                if report["outcome"] == "blocked":
                    self.verify_git(task)
                    require(loop.all_strings([report.get("evidence")]), "Explain the commit blocker")
                    raise ValueError(report["evidence"])
                head = loop.git("rev-parse", "HEAD")
                require(report.get("commit") == head, "Commit report differs from local HEAD")
                loop.integrate(self.run, task, head)
                self.event("integration", ticket=task["issue"], commit=head, tree=task["tree"])
        finally:
            if handle:
                self.close_host(handle[0])

    def execute(self):
        run = self.run
        run.pop("reason", None)
        run.update(process={"pid": os.getpid(), "started": time.time(), "heartbeat": time.time()},
                   epoch=uuid.uuid4().hex, phase="executing")
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: setattr(self, "signal", "pause"))
        self.event("controller_started")
        try:
            for ticket in run["order"]:
                task = run["tasks"][str(ticket)]
                external = sorted(set(run["dependencies"][str(ticket)]) - set(run["order"]))
                if external and task["state"] == "pending":
                    task.update(state="blocked", reason="Open blockers outside plan: " + ", ".join(
                        f"#{number}" for number in external
                    ))
                    self.event("blocked", ticket=ticket, blockers=external)
            while run["phase"] == "executing":
                self.check_stop()
                if "active" not in run:
                    ready = loop.ready_issues(run)
                    if ready:
                        ticket = ready[0]
                        try:
                            revalidate(run, ticket)
                        except ValueError as error:
                            if str(error).startswith("Source #"):
                                raise
                            loop.begin(run, "block", {"issue": ticket, "reason": str(error)})
                            self.event("blocked", ticket=ticket)
                            continue
                        loop.begin(run, "start", {"issue": ticket})
                    else:
                        loop.begin(run, "final", {})
                    self.event("assignment_started", ticket=run["active"]["issue"])
                self.execute_task(run["active"])
                require(not run["uncertain_stop"], "Previous child activity is uncertain")
        except Interrupted as error:
            safe = error.acknowledged and not run["children"] and not run["uncertain_stop"]
            run["phase"] = {"pause": "paused", "cancel": "cancelled"}[error.action] if safe else "interrupted"
            run["uncertain_stop"] = not safe
            run["reason"] = str(error)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            run["phase"] = "interrupted"
            run["reason"] = str(error)
            run["uncertain_stop"] |= bool(run["children"])
        finally:
            run["process"] = None
            stop = {"reason": run["reason"]} if "reason" in run else {}
            self.event("controller_stopped", outcome=run["phase"], **stop)


def report(run):
    result = loop.summary(run, full=True)
    result.pop("request", None)
    result.pop("argv", None)
    if run["phase"] == "planned":
        result.update(
            plan=run["request"],
            requirements=run["snapshots"],
            warning=WARNING, controls=CONTROLS,
        )
        if run["host_mode"] == "opencode":
            result["command"] = run["argv"]
            result["warning"] += " OpenCode uses your current environment and permissions without additional isolation."
    events = run["events"]
    tools = {}
    usage = {event["session"]: {} for event in events if event["event"] == "session"}
    for event in events:
        if event["event"] == "tool":
            key = event["session"], event["tool"]
            tool = tools.setdefault(key, {"start": None, "duration": None})
            if event["status"] in ("pending", "in_progress") and tool["start"] is None:
                tool["start"] = event["timestamp"]
            if event["status"] in ("completed", "failed") and tool["duration"] is None:
                if tool["start"] is not None:
                    tool["duration"] = event["timestamp"] - tool["start"]
        if event["event"] == "usage":
            usage[event["session"]].update({
                key: event[key] for key in (*COUNTERS.values(), "cost") if key in event
            })
    totals = {
        label: sum(session[field] for session in usage.values())
        if usage and all(field in session for session in usage.values()) else None
        for label, field in COUNTERS.items()
    }
    cost = None
    if usage and all("cost" in session for session in usage.values()):
        costs = [session["cost"] for session in usage.values()]
        currencies = {entry["currency"] for entry in costs}
        cost = {currency: sum(e["amount"] for e in costs if e["currency"] == currency)
                for currency in currencies}
    result["metrics"] = dict(
        totals, model_calls=None, assistant_records=None, active_human_seconds=None, cost=cost,
        elapsed_seconds=events[-1]["timestamp"] - events[0]["timestamp"]
        if events else None, prompts=run["prompts"],
        sessions=sum(event["event"] == "session" for event in events),
        resumed_prompts=sum(event["event"] == "dispatch" and event["resumed"] for event in events),
        assistant_message_chunks=sum(event["event"] == "assistant_chunk" for event in events),
        tools=len(tools), tool_durations=[tool["duration"] for tool in tools.values()],
    )
    return result


def control(folder, action):
    with (folder / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / "run.json"
        run = read(path)
        require(run["phase"] not in TERMINAL and run["phase"] != "planned", "No active Run")
        pid = run["process"]
        require(pid and run["phase"] == "executing", "No active Controller")
        try:
            with (folder / "writer.lock").open("a") as writer:
                fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise ValueError("Controller is no longer running; inspect status")
        loop.save(folder / "control.json", {"epoch": run["epoch"], "action": action})
        return {"id": run["id"], "phase": run["phase"], "control": f"{action}-pending"}


def main():
    require(sys.version_info >= (3, 11), "Python 3.11+ required")
    _, action, branch = sys.argv
    data = json.load(sys.stdin)
    require(isinstance(data, dict), "Expected JSON object")
    os.chdir(loop.git("rev-parse", "--show-toplevel"))
    require(loop.git("check-ref-format", "--branch", branch) == branch
            and branch not in ("main", "master") and not branch.startswith("-"),
            "Choose a valid Integration Branch")
    common = Path(loop.git("rev-parse", "--git-common-dir")).resolve()
    folder = common / "agent-loop" / "controller-v1" / digest(branch)
    if action == "status":
        run = read(folder / "run.json")
        result = report(run)
        if run["phase"] == "executing":
            age = max(0, time.time() - run["process"]["heartbeat"])
            result["heartbeat_age_seconds"] = age
            try:
                with (folder / "writer.lock").open("a") as writer:
                    fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if age > 5:
                    result["activity"] = "heartbeat-stale"
                pending = folder / "control.json"
                if pending.exists():
                    request = read(pending)
                    if request["epoch"] == run["epoch"]:
                        result["control"] = f"{request['action']}-pending"
            else:
                result.update(phase="interrupted", uncertain_stop=True, activity="writer-not-running")
        return result
    if action == "pause" or (action == "cancel" and read(folder / "run.json")["phase"] == "executing"):
        return control(folder, action)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "run.json"
    with (folder / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # One Controller per worktree, even when callers choose different branch names.
        gitdir = Path(loop.git("rev-parse", "--absolute-git-dir"))
        with (gitdir / "agent-loop-controller.lock").open("a") as checkout:
            fcntl.flock(checkout, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return write(action, branch, path, data)


def write(action, branch, path, data):
    if action == "plan":
        require(not path.exists() or read(path)["phase"] == "planned", "Run already exists")
        plan = make_plan(data, branch)
        run = dict(plan, version=1, digest=digest(plan), id=uuid.uuid4().hex, phase="planned",
                   head=data["base"], spec_keys=sorted(set(plan["snapshots"]) - set(map(str, plan["order"]))),
                   tasks={str(n): {"state": "pending"} for n in plan["order"]}, decisions=[], failures=0,
                   events=[], prompts=0, children=[], process=None, uncertain_stop=False)
        controller = Controller(path, run)
        controller.event("planned")
        return report(run)
    run = read(path)
    require(run["version"] == 1 and run["branch"] == branch, "Incompatible Run")
    controller = Controller(path, run)
    require(run["installation"] == loop.installation(), "Restore approved installation")
    if action == "approve":
        require(run["phase"] == "planned" and run["digest"] == data.get("digest"), "Unapproved plan")
        require(digest(make_plan(run["request"], branch)) == run["digest"], "Plan changed; renew approval")
        run["phase"] = "creating"
        controller.event("approved")
        loop.git("switch", "-c", branch, run["head"])
    elif action == "resume":
        require(run["phase"] in ("creating", "paused", "interrupted", "executing"), "Run cannot resume")
        check_repository(run["request"]["repo"])
        require(not run["children"] or all(group_stopped(pid) for pid in run["children"]),
                "Previous child activity is uncertain")
        require(not (run["uncertain_stop"] or run["phase"] == "executing")
                or data.get("confirm_stopped") is True,
                "Confirm previous child activity stopped")
        if run["phase"] == "creating" and not loop.git("branch", "--list", branch):
            loop.clean()
            require(loop.git("rev-parse", "HEAD") == run["head"], "Base changed")
            loop.git("switch", "-c", branch, run["head"])
        require(loop.git("branch", "--show-current") == branch, "Return to Integration Branch")
        task = run.get("active")
        head = loop.git("rev-parse", "HEAD")
        if head != run["head"]:
            require(task and task["state"] == "authorized", "Unexpected HEAD; preserve work")
            loop.integrate(run, task, head)
            run.update(children=[], uncertain_stop=False, process=None)
            run.pop("reason", None)
            if run["phase"] == "executing":
                run["phase"] = "interrupted"
            controller.event("integration_recovered", ticket=task["issue"], commit=head, tree=task["tree"])
            if run["phase"] in TERMINAL:
                return report(run)
        if task and run.get("active") is task:
            if task["issue"] == "final":
                for key, snapshot in run["snapshots"].items():
                    require(fetch(run["request"]["repo"], int(key)) == snapshot,
                            f"Source #{key} changed; compare and seek approval")
            else:
                revalidate(run, task["issue"])
            controller.verify_git(task)
            if task["state"] == "working":
                if data.get("preserve_work") is not True:
                    loop.clean()
                if any(e["event"] == "dispatch" and e["ticket"] == task["issue"]
                       and e["attempt"] == task["attempts"] and e["operation"] == "work"
                       for e in run["events"]):
                    loop.record(run, task, "retry", {"reason": "Explicit recovery of interrupted work"})
        if run.get("exception"):
            require(loop.all_strings([data.get("decision")]), "Resolve the pending human decision")
            loop.record(run, task, "decision", dict(scope="task", choice=data["decision"],
                                                    reason="Approved during explicit resume"))
            run.pop("exception")
        run.update(children=[], uncertain_stop=False)
        controller.event("resumed")
    elif action == "cancel":
        require(run["phase"] == "paused" and not run["uncertain_stop"] and not run["children"],
                "Only a confirmed paused Run can be cancelled offline")
        run["phase"] = "cancelled"
        controller.event("controller_stopped", outcome="cancelled")
        return report(run)
    else:
        raise ValueError("Unknown Controller action")
    controller.execute()
    return report(run)


if __name__ == "__main__":
    try:
        print(json.dumps({"ok": True, **main()}))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        sys.exit(1)
