"""Sequential Run checkpoints. Only the Supervisor invokes this command."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

try:
    import fcntl
    if not Path(__file__).with_name("tracker.py").is_file():
        raise ImportError("Missing tracker.py; reinstall the complete Agent Loop skill")
    from tracker import blockers, command, fetch, require, revalidate
except ImportError as error:
    print(json.dumps({"ok": False, "error": str(error)}))
    sys.exit(1)


def git(*args):
    return command("git", *args)


def installation():
    root = Path(__file__).resolve().parents[2]
    checkout = Path(git("rev-parse", "--show-toplevel")).resolve()
    digest = hashlib.sha256()
    for role in ("worker", "advisor", "review", "cli"):
        guide = root / "agent-loop" / "references" / f"{role}.md"
        require(guide.is_file() and guide.read_text().strip(), f"Missing instructions: {role}")
    for skill in ("agent-loop", "implement", "tdd", "code-review"):
        folder = root / skill
        entry = folder / "SKILL.md"
        require(entry.is_file() and entry.read_text().strip(), f"Missing installed skill: {skill}")
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.suffix not in (".md", ".py", ".yaml"):
                continue
            require(checkout not in path.resolve().parents, "Install a stable copy outside the checkout")
            digest.update(str(path.relative_to(root)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def doctor(data, common):
    require(sys.version_info >= (3, 10), "Python 3.10+ required")
    require(data["delegation"] is True, "Host delegation unavailable")
    require(isinstance(data["models"], list) and all_strings(data["models"]), "No selectable models")
    repo = data["repo"]
    require(re.fullmatch(r"[\w.][\w.-]*/[\w.][\w.-]*", repo), "Expected owner/repository")
    actual = command("gh", "repo", "view", repo, "--json", "nameWithOwner", "--jq", ".nameWithOwner")
    require(repo == actual, "Check GitHub repository access and identity")
    with tempfile.TemporaryFile(dir=common):
        pass
    return {"installation": installation(), "repo": actual, "git": git("--version")}


def all_strings(items):
    return bool(items) and all(isinstance(s, str) and s.strip() for s in items)


LIMITS = dict(attempts=2, questions=2, consultations=2, clarifications=1,
              task_fixes=1, final_fixes=2, failures=3)
ROLES = {"supervisor", "worker", "advisor", "reviewer", "final_reviewer"}
SUCCESS = {"integrated", "satisfied"}


def clean():
    require(not git("status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none"),
            "Resolve working changes with the user first")
    no_git_operation()


def no_git_operation(cwd=None):
    location = ("-C", str(cwd)) if cwd is not None else ()
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer"):
        path = Path(git(*location, "rev-parse", "--git-path", marker))
        require(not ((Path(cwd) if cwd is not None else Path.cwd()) / path).exists(), "Git operation in progress")


def freeze(data, retain_external=False):
    numbers = data["issues"]
    specs = data.get("specs", [])
    require(isinstance(numbers, list) and numbers and isinstance(specs, list)
            and all(type(n) is int and n > 0 for n in numbers + specs)
            and len(set(numbers)) == len(numbers), "Expected distinct positive issue numbers")
    repo = data["repo"]
    snapshots = {str(n): fetch(repo, n) for n in numbers}
    dependencies = {}
    for n in numbers:
        issue = snapshots[str(n)]
        labels = {label["name"] for label in issue["labels"]}
        require(issue["state"] == "OPEN" and data.get("ready_label", "ready-for-agent") in labels,
                f"Check eligibility of #{n}")
        if issue.get("parent"):
            specs = specs + [issue["parent"]["number"]]
        dependencies[str(n)] = blockers(repo, issue)
        internal = set(dependencies[str(n)]) & set(numbers)
        require(not (internal if retain_external else dependencies[str(n)])
                or data.get("local_dependencies") is True,
                "Project must explicitly allow run-local dependencies")
        for blocker in dependencies[str(n)]:
            require(retain_external or blocker in numbers, f"Open blocker outside plan: #{blocker}")
    for n in set(specs):
        if str(n) not in snapshots:
            snapshots[str(n)] = fetch(repo, n)
    order = []
    while len(order) < len(numbers):
        eligible = [n for n in numbers if n not in order
                    and set(dependencies[str(n)]) & set(numbers) <= set(order)]
        require(eligible, "Circular dependency")
        order.append(eligible[0])
    return snapshots, dependencies, order


def save(path, state):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(state, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def plan(data, branch, owner, common):
    clean()
    require(git("rev-parse", "HEAD") == data["base"], "Base must be checked out at exact SHA")
    require(branch not in ("main", "master") and not branch.startswith("-"), "Choose a feature branch")
    require(not git("branch", "--list", branch), "Choose a new Integration Branch")
    info = doctor(data, common)
    roles = data["roles"]
    require(isinstance(roles, dict), "Expected roles to map role names to model IDs")
    require(set(roles) == ROLES and set(roles.values()) <= set(data["models"]), "Verify all five models")
    require(all_strings([data["baseline"]]), "Record baseline results")
    limits = {**LIMITS, **data.get("limits", {})}
    require(limits.keys() == LIMITS.keys() and all(type(v) is int and v >= 0 for v in limits.values())
            and limits["attempts"] and limits["failures"], "Invalid limits")
    snapshots, deps, order = freeze(data)
    frozen = dict(branch=branch, installation=info["installation"], request=data,
                  snapshots=snapshots, dependencies=deps, order=order, limits=limits)
    digest = hashlib.sha256(json.dumps(frozen, sort_keys=True).encode()).hexdigest()
    return dict(frozen, version=1, owner=owner, digest=digest, phase="planned", head=data["base"],
                tasks={str(n): {"state": "pending"} for n in order}, decisions=[], failures=0)


def ready_issues(run):
    done = {int(n) for n, t in run["tasks"].items() if t["state"] in SUCCESS}
    return [n for n in run["order"] if run["tasks"][str(n)]["state"] == "pending"
            and set(run["dependencies"][str(n)]) <= done]


def summary(run, full=False):
    result = {k: v for k, v in run.items() if k not in ("snapshots", "owner")}
    if not full and run["phase"] == "executing":
        result = {k: result[k] for k in ("phase", "head", "active") if k in result}
        result["tasks"] = {
            n: {k: v for k, v in task.items() if k in ("state", "commit", "reason")}
            for n, task in run["tasks"].items()
        }
        result["decision_count"] = len(run["decisions"])
    result["ready"] = ready_issues(run)
    return result


def staged_tree():
    no_git_operation()
    require(not git("ls-files", "--others", "--exclude-standard"), "Untracked changes")
    git("diff", "--quiet", "--ignore-submodules=none")
    return git("write-tree")


def begin(run, action, data):
    clean()
    require("active" not in run, "Finish current assignment first")
    ready = ready_issues(run)
    if action in ("start", "block"):
        n = data["issue"]
        require(type(n) is int and ready and n == ready[0], "Expected first eligible approved task")
        if action == "block":
            require(all_strings([data["reason"]]), "Explain blocker")
            return finish(run, dict(issue=n, attempts=0, reason=data["reason"]), "blocked")
        revalidate(run, n)
        # A closed external issue is not proof of available behavior; the Worker checks that.
        run["tasks"][str(n)]["state"] = "active"
    else:
        require(not ready, "Finish eligible tasks first")
        n = "final"
    run["active"] = dict(issue=n, state="working", start=run["head"], attempts=1,
                         questions=0, consultations=0, fixes=0, reviews=[])


def correction(run, task):
    limit = run["limits"]["final_fixes" if task["issue"] == "final" else "task_fixes"]
    if task["fixes"] >= limit:
        task["state"] = "exhausted"
    else:
        task.update(state="working", fixes=task["fixes"] + 1)


def submit(run, task, data):
    require(task["state"] == "working", "No verification expected")
    require(all_strings([data["checks"]]), "Supply check results")
    if data["passed"] is False and task["issue"] == "final":
        task.setdefault("failed_checks", []).append(data["checks"])
        return correction(run, task)
    require(data["passed"] is True, "Checks must pass")
    tree = staged_tree()
    unchanged = tree == git("rev-parse", "HEAD^{tree}")
    if task["issue"] == "final":
        require(unchanged == (task["fixes"] == 0), "Check the integration correction scope")
    else:
        require(unchanged == (data.get("satisfied") is True), "Confirm existing behavior or stage work")
    task.update(state="reviewing", tree=tree, checks=data["checks"], unchanged=unchanged)


def finish(run, task, state):
    task["state"] = state
    run.pop("active", None)
    if task["issue"] == "final":
        run["final"] = task
        complete = all(t["state"] in SUCCESS for t in run["tasks"].values())
        run["phase"] = "needs-attention" if state == "blocked" else (
            "completed" if complete else "partial")
    else:
        run["tasks"][str(task["issue"])] = task
        run["failures"] = 0 if state != "blocked" else run["failures"] + 1
        if run["failures"] >= run["limits"]["failures"]:
            run["phase"] = "paused"


def review(run, task, data):
    require(task["state"] == "reviewing", "Submit checks first")
    require(staged_tree() == task["tree"] == data["tree"], "Review snapshot changed")
    require(all_strings([data[k] for k in ("standards", "spec", "tests")]), "Incomplete review")
    findings = data["required"]
    require(isinstance(findings, list) and (not findings or all_strings(findings)), "Invalid findings")
    task["reviews"].append(dict(data, checks=task["checks"]))
    final = task["issue"] == "final"
    if findings:
        correction(run, task)
    elif task["unchanged"]:
        finish(run, task, "verified" if final else "satisfied")
    else:
        task["state"] = "authorized"


def integrate(run, task, head):
    require(task["state"] == "authorized", "No authorized commit")
    require(git("branch", "--show-current") == run["branch"], "Wrong Integration Branch")
    require(git("rev-parse", f"refs/heads/{run['branch']}") == head, "Commit is not on the Integration Branch")
    clean()
    require(git("show", "-s", "--format=%P", head) == run["head"], "Expected one new child commit")
    require(git("rev-parse", "HEAD^{tree}") == task["tree"], "Commit differs from reviewed tree")
    repo = re.escape(run["request"]["repo"])
    message = git("show", "-s", "--format=%B", head)
    refs = set(re.findall(rf"(?<![\w./-])(?:{repo})?#(\d+)\b", message, re.IGNORECASE))
    if task["issue"] == "final":
        require(any(run["tasks"].get(n, {}).get("state") in SUCCESS
                    for n in refs), "Reference an affected ticket")
    else:
        require(str(task["issue"]) in refs, "Missing ticket reference")
    run["head"] = task["commit"] = head
    finish(run, task, "integrated")


def record(run, task, action, data):
    if action == "decision":
        require(data["scope"] in ("task", "run", "project") and
                all_strings([data["choice"], data["reason"]]), "Explain decision and scope")
        run["decisions"].append(dict(data, issue=task["issue"], id=f"D{len(run['decisions'])+1}"))
        return
    require(task["state"] in ("working", "reviewing"), "No active investigation")
    key = {"ask": "questions", "retry": "attempts", "consult": "consultations",
           "clarify": "clarifications"}[action]
    if action == "clarify":
        require(task["consultations"], "No Advisor consultation")
    if action == "retry":
        require(task["state"] == "working", "Cannot restart during review")
    require(all_strings([data["reason" if action == "retry" else "question"]]), "Explain request")
    count = task.get(key, 0) + 1
    require(count <= run["limits"][key], f"Limit exhausted: {key}")
    task[key] = count
    if action == "consult":
        task["clarifications"] = 0
    task.setdefault("events", []).append(dict(data, action=action))


def resume(run, owner, data):
    require(owner == run["owner"] or data.get("takeover") is True, "Confirm previous Supervisor stopped")
    branch = run["branch"]
    require(run["phase"] in ("creating", "executing", "paused"), "No interrupted execution")
    if run["phase"] == "creating" and not git("branch", "--list", branch):
        clean()
        require(git("rev-parse", "HEAD") == run["head"], "Base changed")
        git("switch", "-c", branch, run["head"])
    require(git("branch", "--show-current") == branch, "Return to approved branch")
    head = git("rev-parse", "HEAD")
    task = run.get("active")
    if run["phase"] == "paused":
        require(data.get("resolved") is True, "Resolve repeated failures first")
        run["failures"] = 0
    run.update(owner=owner, phase="executing")
    if head != run["head"]:
        require(task and task["state"] == "authorized", "Unexpected HEAD; preserve work")
        integrate(run, task, head)
    elif task and task["state"] in ("reviewing", "authorized"):
        require(staged_tree() == task["tree"], "Unexpected edits; preserve work")
    elif not task or data.get("preserve_work") is not True:
        clean()


def transition(run, action, data):
    require(run["phase"] == "executing", "Run is not executing")
    require(git("branch", "--show-current") == run["branch"], "Wrong Integration Branch")
    head = git("rev-parse", "HEAD")
    if action == "integrate":
        require("active" in run, "No active task; resume may have already integrated it. Check status.")
        return integrate(run, run["active"], head)
    require(head == run["head"], "HEAD changed; reconcile first")
    if action in ("start", "final") or (action == "block" and "issue" in data):
        return begin(run, action, data)
    require("active" in run, "Start a task or final verification first")
    task = run["active"]
    if action == "submit":
        submit(run, task, data)
    elif action == "review":
        review(run, task, data)
    elif action in ("ask", "consult", "clarify", "decision", "retry"):
        record(run, task, action, data)
    elif action == "block":
        require(all_strings([data["reason"]]), "Explain blocker")
        if task["issue"] != "final":
            clean()
        task["reason"] = data["reason"]
        finish(run, task, "blocked")
    else:
        raise ValueError("Unknown action")


def dispatch(action, branch, data, common, path):
    owner = os.environ.get("OPENCODE_SESSION_ID")
    require(owner, "Missing OpenCode session identity")
    if action == "plan":
        if path.exists():
            previous = json.loads(path.read_text())
            require(previous["phase"] == "planned" and previous["owner"] == owner, "Branch reserved")
        run = plan(data, branch, owner, common)
        run["spec_keys"] = sorted(set(run["snapshots"]) - set(run["tasks"]))
        save(path, run)
        return summary(run, full=True)
    run = json.loads(path.read_text())
    require(run["version"] == 1 and run["branch"] == branch, "Incompatible Run")
    if action == "status":
        return summary(run, full=True)
    if action == "snapshot":
        return {"issue": run["snapshots"][str(data["issue"])]}
    require(installation() == run["installation"], "Restore approved installation")
    if action == "resume":
        resume(run, owner, data)
    elif owner != run["owner"]:
        raise ValueError("Another Supervisor owns this Run")
    elif action == "approve":
        require(run["phase"] == "planned" and data["digest"] == run["digest"], "Unapproved plan")
        # Validate the frozen sources, capabilities and checkout before any branch mutation.
        current = plan(run["request"], branch, owner, common)
        require(current["digest"] == run["digest"], "Plan changed; review and approve a fresh plan")
        run["phase"] = "creating"
        save(path, run)
        git("switch", "-c", branch, run["head"])
        run["phase"] = "executing"
    else:
        transition(run, action, data)
    save(path, run)
    return summary(run)


def main():
    _, action, branch = sys.argv
    data = json.load(sys.stdin)
    require(isinstance(data, dict), "Expected JSON object")
    os.chdir(git("rev-parse", "--show-toplevel"))
    common = Path(git("rev-parse", "--git-common-dir")).resolve()
    if action == "doctor":
        return doctor(data, common)
    require(git("check-ref-format", "--branch", branch) == branch, "Invalid branch")
    folder = common / "agent-loop" / "sessions" / hashlib.sha256(branch.encode()).hexdigest()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return dispatch(action, branch, data, common, folder / "run.json")


if __name__ == "__main__":
    try:
        print(json.dumps({"ok": True, **main()}))
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        sys.exit(1)
