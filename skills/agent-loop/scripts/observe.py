"""Read-only terminal views of Controller checkpoints."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from acp import SUBSCRIPTION_LIMIT
from tracker import command, require


ACTIONS = {
    "list": "List Runs in this clone",
    "status": "Show the latest saved progress",
    "watch": "Follow changes to saved progress",
    "logs": "Show recent Run events",
    "metrics": "Show recorded usage and measurements",
}
PHASES = {"planned", "creating", "executing", "paused", "interrupted",
          "completed", "partial", "needs-attention", "cancelled"}
TASK_STATES = {"pending", "active", "working", "reviewing", "authorized", "exhausted",
               "integrated", "satisfied", "blocked", "verified"}
VERIFIED = {"integrated", "satisfied"}
ROLES = {"worker", "advisor", "standards", "spec", "integration", "final_standards", "final_spec"}
EVENTS = {
    "planned", "approved", "controller_started", "assignment_started", "session", "dispatch",
    "assistant_chunk", "tool", "context", "usage", "permission_denied", "result", "check",
    "review_axis", "review_report_retry", "result_retry", "review", "decision", "verification", "blocked", "integration",
    "integration_recovered", "resumed", "controller_stopped",
}
OUTCOMES = PHASES | {
    "ready_for_review", "already_satisfied", "advice_requested", "human_input_required",
    "blocked", "advice_reported", "review_reported", "commit_reported",
}
COUNTERS = {"input_tokens": "inputTokens", "output_tokens": "outputTokens",
            "cache_read_tokens": "cachedReadTokens", "cache_write_tokens": "cachedWriteTokens",
            "reasoning_tokens": "thoughtTokens"}
LOG_LIMIT = 20
HEARTBEAT_STALE_SECONDS = 5


def object_or_empty(value):
    return value if isinstance(value, dict) else {}


def integer(value):
    return value if type(value) is int and value >= 0 else None


def number(value):
    if type(value) is float:
        return value if math.isfinite(value) and value >= 0 else None
    return integer(value)


def timestamp(value):
    value = number(value)
    return value if value is not None and value < 253402300799 else None


def choice(value, allowed):
    return value if isinstance(value, str) and value in allowed else None


def ticket(value):
    return value if value == "final" else integer(value)


def revision(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", value) else None


def run_root(common):
    return common / "agent-loop" / "controller-v1"


def run_folder(root, branch):
    return root / hashlib.sha256(json.dumps(branch).encode()).hexdigest()


def load_object(path):
    try:
        return object_or_empty(json.loads(path.read_text()))
    except (OSError, ValueError):
        return {}


def load_run(path):
    run = load_object(path)
    if (type(run.get("version")) is int and run["version"] == 1
            and isinstance(run.get("id"), str) and re.fullmatch(r"[a-f0-9]{32}", run["id"])
            and isinstance(run.get("branch"), str)
            and run_folder(path.parent.parent, run["branch"]) == path.parent
            and choice(run.get("phase"), PHASES)):
        return run
    return None


def checkpoints(root):
    if not root.is_dir():
        return []
    return sorted(folder / "run.json" for folder in root.iterdir()
                  if re.fullmatch(r"[a-f0-9]{64}", folder.name) and not folder.is_symlink()
                  and (folder / "run.json").is_file())


def select_run(root, selector):
    paths = checkpoints(root)
    if selector is None:
        if len(paths) > 1:
            raise ValueError("Multiple Runs found; use list, then select with --run BRANCH_OR_ID")
        if not paths:
            raise ValueError("No matching Run checkpoint")
        return paths[0], load_run(paths[0])

    namespace, separator, name = selector.partition(":")
    if separator:
        require(namespace in ("branch", "id"), "Unknown Run selector prefix; use id:ID or branch:BRANCH")
    else:
        namespace, name = None, selector
    branch_path = run_folder(root, name) / "run.json" if namespace != "id" else None
    match_id = namespace != "branch" and re.fullmatch(r"[a-f0-9]{32}", name)
    matches = []
    for path in paths:
        if path == branch_path or match_id:
            run = load_run(path)
            if path == branch_path or (run and run["id"] == name):
                matches.append((path, run))
    if len(matches) > 1:
        raise ValueError("Run selector is ambiguous; use --run id:ID or --run branch:BRANCH")
    if not matches:
        raise ValueError("No matching Run checkpoint")
    return matches[0]


def identity(run):
    return {key: run[key] for key in ("id", "branch", "phase")}


def recorded_events(run):
    events = run.get("events")
    if not isinstance(events, list):
        return None, False
    readable = [
        event for event in events
        if isinstance(event, dict) and choice(event.get("event"), EVENTS)
    ]
    complete = (
        len(readable) == len(events)
        and all(integer(event.get("sequence")) == index for index, event in enumerate(readable, 1))
        and sum(event["event"] == "dispatch" for event in readable) == integer(run.get("prompts"))
    )
    return readable, complete


def assignment_selection(value, source):
    fields = {
        key: item for key, item in object_or_empty(value).items()
        if key in ("model", "effort") and isinstance(item, str)
        and re.fullmatch(r"[\w./:#-]{1,150}", item, re.ASCII)
    }
    return {"model": fields.get("model"), "effort": fields.get("effort"), "source": source} if fields else None


def context_measurement(event):
    used, size = integer(event.get("used")), integer(event.get("size"))
    if used is None and size is None:
        return None
    return {"used": used, "size": size, "source": "ACP session/update usage_update"}


def metrics(run):
    events, history_complete = recorded_events(run)
    prompts = integer(run.get("prompts"))
    tools = {}
    sessions = {}
    usage = {}
    assignments = {}
    latest_dispatch = {}
    sessions_complete = resumed_complete = tools_complete = history_complete
    resumed_prompts = 0
    for event in events or []:
        kind, session = event.get("event"), event.get("session")
        session = session if isinstance(session, str) and session else None
        if kind == "session":
            if session is None:
                sessions_complete = False
            else:
                sessions[session] = assignment_selection(event.get("observed"), "ACP session configuration")
        elif kind == "dispatch":
            resumed = event.get("resumed")
            if type(resumed) is bool:
                resumed_prompts += resumed
            else:
                resumed_complete = False
            if session not in sessions:
                sessions_complete = False
            else:
                # The next report is cumulative, but older reports don't cover this dispatch.
                usage[session] = {}
            role = choice(event.get("role"), ROLES)
            if role:
                assignment = {
                    "requested": assignment_selection(event.get("requested"), "approved Controller dispatch"),
                    "observed": sessions.get(session), "context": None,
                }
                assignments[role] = assignment
                if session is not None:
                    latest_dispatch[session] = assignment
            else:
                latest_dispatch.pop(session, None)
        elif kind == "context" and session in latest_dispatch:
            latest_dispatch[session]["context"] = context_measurement(event)
        elif kind == "tool":
            identifier = event.get("tool")
            if session is None or not isinstance(identifier, str) or not identifier:
                tools_complete = False
                continue
            tool = tools.setdefault((session, identifier), {"start": None, "duration": None})
            observed_at = timestamp(event.get("timestamp"))
            if event.get("status") in ("pending", "in_progress") and tool["start"] is None:
                tool["start"] = observed_at
            if (event.get("status") in ("completed", "failed") and tool["duration"] is None
                    and tool["start"] is not None and observed_at is not None):
                tool["duration"] = number(observed_at - tool["start"])
        elif kind == "usage":
            if session not in sessions:
                sessions_complete = False
            if session not in usage:
                continue
            usage[session].update({key: integer(event[key]) for key in COUNTERS.values() if key in event})
            if "cost" in event:
                cost = object_or_empty(event["cost"])
                currency, amount = cost.get("currency"), number(cost.get("amount"))
                usage[session]["cost"] = (
                    (currency, amount) if isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency)
                    and amount is not None else None
                )
    totals = dict.fromkeys(COUNTERS)
    cost = None
    if usage and sessions_complete:
        totals = {
            label: sum(session[field] for session in usage.values())
            if all(session.get(field) is not None for session in usage.values()) else None
            for label, field in COUNTERS.items()
        }
        if all(session.get("cost") is not None for session in usage.values()):
            cost = {}
            for session in usage.values():
                currency, amount = session["cost"]
                cost[currency] = cost.get(currency, 0) + amount
    first = timestamp(events[0].get("timestamp")) if events else None
    last = timestamp(events[-1].get("timestamp")) if events else None
    return dict(
        totals, model_calls=None, assistant_records=None, active_human_seconds=None, cost=cost,
        elapsed_seconds=number(last - first)
        if history_complete and first is not None and last is not None else None,
        prompts=prompts, sessions=len(sessions) if sessions_complete else None,
        resumed_prompts=resumed_prompts if resumed_complete else None,
        assistant_message_chunks=sum(event.get("event") == "assistant_chunk"
                                       for event in events) if history_complete else None,
        tools=len(tools) if tools_complete else None,
        tool_durations=[tool["duration"] for tool in tools.values()] if tools_complete else None,
        assignments=assignments if events is not None else None,
    )


def event_summary(event):
    # Event bodies can contain arbitrary host and tracker text. Expose only typed metadata.
    fields = {
        "sequence": integer(event.get("sequence")),
        "timestamp": timestamp(event.get("timestamp")),
        "event": choice(event.get("event"), EVENTS),
        "ticket": ticket(event.get("ticket")),
        "role": choice(event.get("role"), ROLES),
        "operation": choice(event.get("operation"), {"work", "commit", "review", "advise"}),
        "outcome": choice(event.get("outcome"), OUTCOMES),
        "state": choice(event.get("state"), TASK_STATES),
        "axis": choice(event.get("axis"), {"standards", "spec"}),
        "passed": event["passed"] if type(event.get("passed")) is bool else None,
        "report_only": event["report_only"] if type(event.get("report_only")) is bool else None,
        "status": choice(event.get("status"), {"pending", "in_progress", "completed", "failed"}),
        "required": integer(event.get("required")),
    }
    summary = {key: value for key, value in fields.items() if value is not None}
    if fields["event"] == "dispatch":
        summary["requested"] = assignment_selection(event.get("requested"), "approved Controller dispatch")
    elif fields["event"] == "session":
        summary["observed"] = assignment_selection(event.get("observed"), "ACP session configuration")
    elif fields["event"] == "context":
        summary["context"] = context_measurement(event)
    elif fields["event"] == "controller_stopped":
        failure = object_or_empty(event.get("failure"))
        kind = choice(failure.get("kind"), {
            "rpc-error", "disconnected", "timeout", "invalid-message", "invalid-report", "submission-unavailable",
            "unexpected-controller-error",
        })
        if kind:
            summary["failure"] = {"kind": kind}
            method = choice(failure.get("method"), {
                "initialize", "session/new", "session/set_config_option", "session/prompt",
            })
            if method:
                summary["failure"]["method"] = method
            code = failure.get("code")
            if type(code) is int and -(2**31) <= code < 2**31:
                summary["failure"]["code"] = code
            if failure.get("provider_code") == SUBSCRIPTION_LIMIT:
                summary["failure"]["provider_code"] = SUBSCRIPTION_LIMIT
    return summary


def task_summary(task):
    task = object_or_empty(task)
    info = {"state": choice(task.get("state"), TASK_STATES)}
    for key in ("commit", "tree"):
        if value := revision(task.get(key)):
            info[key] = value
    return info


def status(run, path):
    saved_tasks = run.get("tasks")
    tasks = {
        key: task_summary(task) for key, task in object_or_empty(saved_tasks).items()
        if re.fullmatch(r"[1-9][0-9]{0,17}", key)
    }
    order = run.get("order")
    tasks_known = (
        isinstance(saved_tasks, dict) and isinstance(order, list)
        and len(order) == len(tasks) == len(saved_tasks)
        and all(type(issue) is int and 0 < issue < 10**18 for issue in order)
        and set(order) == {int(key) for key in tasks}
        and all(task["state"] for task in tasks.values())
    )
    events, _ = recorded_events(run)
    last = event_summary(events[-1]) if events else None
    usage = metrics(run)
    usage.pop("tool_durations")
    usage.pop("assignments")
    result = dict(
        identity(run), head=revision(run.get("head")), tasks=tasks,
        verified=sorted(int(n) for n, task in tasks.items() if task["state"] in VERIFIED),
        blocked=sorted(int(n) for n, task in tasks.items() if task["state"] == "blocked"),
        last_progress=last, metrics=usage, tasks_complete=tasks_known,
        decision_required=isinstance(run.get("exception"), dict),
    )
    if isinstance(run.get("active"), dict):
        active = run["active"]
        result["active"] = dict(task_summary(active), issue=ticket(active.get("issue")))
    if isinstance(run.get("final"), dict):
        result["final"] = task_summary(run["final"])

    children = run.get("children")
    result["recorded_child_groups"] = (
        [pid for pid in children if type(pid) is int and 0 < pid < 2**31]
        if isinstance(children, list) else None
    )
    heartbeat = timestamp(object_or_empty(run.get("process")).get("heartbeat"))
    age = time.time() - heartbeat if heartbeat is not None else None
    if run["phase"] == "executing":
        result["activity"] = (
            "heartbeat-unknown" if age is None or age < 0 else
            "heartbeat-stale" if age > HEARTBEAT_STALE_SECONDS else "heartbeat-recent"
        )
        request = load_object(path.with_name("control.json"))
        action = choice(request.get("action"), {"pause", "cancel"})
        if action and run.get("epoch") and request.get("epoch") == run["epoch"]:
            result["control"] = f"{action}-pending"
    else:
        inactive = (
            run["phase"] != "creating" and "process" in run and run["process"] is None
            and run.get("children") == [] and run.get("uncertain_stop") is False
        )
        result["activity"] = "inactive" if inactive else "unknown"
    result["uncertain_stop"] = result["activity"] != "inactive"
    return result


def measured(value):
    return "unknown" if value is None else str(value)


def event_line(event):
    when = event.get("timestamp")
    time_label = (datetime.fromtimestamp(when, timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
                  if when is not None else "time unknown")
    details = " ".join(
        f"{key}={measured(event[key])}" for key in (
            "ticket", "role", "operation", "axis", "outcome", "state", "status", "passed", "required",
            "requested", "observed", "context", "failure", "report_only",
        ) if key in event
    )
    return f'#{event.get("sequence", "?")} {time_label}  {event.get("event", "unknown")} {details}'.rstrip()


def heading(result):
    return f'{ascii(result["branch"])}  {result["id"]}  {result["phase"]}'


def ticket_list(numbers, complete):
    shown = ", ".join(f"#{n}" for n in numbers[:8])
    if len(numbers) > 8:
        return f"{shown} (+{len(numbers) - 8} more recorded)"
    return shown or ("none" if complete else "unknown")


def status_text(result):
    active = result.get("active", {})
    issue = active.get("issue")
    verified = ticket_list(result["verified"], result["tasks_complete"])
    blocked = ticket_list(result["blocked"], result["tasks_complete"])
    lines = [
        heading(result),
        f'Activity: {result["activity"]}' + (" (stop unconfirmed)" if result["uncertain_stop"] else ""),
        f'Active: {issue} ({measured(active.get("state"))})' if issue is not None else "Active: none recorded",
        f"Verified: {verified}  Blocked: {blocked}",
        "Last progress: " + (event_line(result["last_progress"]) if result["last_progress"] else "unknown"),
        "Usage: " + ", ".join(f'{label}={measured(result["metrics"][key])}' for label, key in (
            ("prompts", "prompts"), ("input tokens", "input_tokens"), ("output tokens", "output_tokens"),
            ("cost", "cost"),
        )),
    ]
    if not result["tasks_complete"]:
        lines.append("Ticket data incomplete")
    if result["decision_required"]:
        lines.append("Developer decision required")
    failure = (result["last_progress"] or {}).get("failure", {})
    if failure.get("provider_code") == SUBSCRIPTION_LIMIT:
        lines.append("Model provider subscription usage limit reached. Restore subscription capacity before resuming.")
    if result.get("control"):
        lines.append(f'Control: {result["control"]}')
    if result["recorded_child_groups"]:
        groups = ", ".join(str(pid) for pid in result["recorded_child_groups"])
        lines.append(f"Last recorded child process groups: {groups}")
    return "\n".join(lines)


def parser():
    cli = argparse.ArgumentParser(description="Agent Loop Controller. Inspect or control clone-local Runs.")
    commands = cli.add_subparsers(dest="action", required=True)
    for action, description in ACTIONS.items():
        entry = commands.add_parser(action, help=description, description=description)
        if action != "list":
            entry.add_argument("--run", metavar="BRANCH_OR_ID",
                               help="required for multiple Runs; use id:ID or branch:BRANCH to disambiguate")
        entry.add_argument("--json", action="store_true", help="emit structured JSON")
        if action == "logs":
            entry.add_argument("--limit", type=int, default=LOG_LIMIT, help=f"maximum records (default {LOG_LIMIT})")
    for action in ("plan", "approve", "pause", "resume", "cancel"):
        entry = commands.add_parser(action, help=f"{action.capitalize()} a Run (JSON on stdin)")
        entry.add_argument("branch")
    return cli


def display(result, structured, text):
    print(json.dumps({"ok": True, **result}) if structured else text, flush=True)


def watch(path, initial, structured):
    previous = None
    run = initial
    while True:
        if run is None:
            result = {**identity(initial), "phase": None, "checkpoint": "unavailable"}
            text = "Run checkpoint unavailable; waiting for a readable checkpoint"
        elif run["id"] != initial["id"]:
            raise ValueError("Selected Run was replaced; use list to find the new Run")
        else:
            result = status(run, path)
            text = status_text(result)
        if result != previous:
            display(result, structured, text)
            previous = result
        time.sleep(0.5)
        run = load_run(path)


def logs(run, limit):
    require(limit > 0, "Log limit must be positive")
    events, history_complete = recorded_events(run)
    visible = [event_summary(event) for event in events[-limit:]] if events is not None else None
    total = len(events) if history_complete else None
    return dict(identity(run), events=visible, total_events=total)


def cli(args):
    # Keep the existing status BRANCH invocation usable by scripts, without reading stdin.
    if len(args) == 2 and args[0] == "status" and not args[1].startswith("-"):
        args = ["status", "--run", f"branch:{args[1]}", "--json"]
    options = parser().parse_args(args)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    try:
        try:
            common = command("git", "rev-parse", "--path-format=absolute", "--git-common-dir")
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise ValueError("Cannot locate Git state; run from the target checkout or a linked worktree") from error
        root = run_root(Path(common))
        if options.action == "list":
            runs = [identity(run) if (run := load_run(path)) else {"phase": None}
                    for path in checkpoints(root)]
            display({"runs": runs}, options.json, "\n".join(
                heading(run) if run["phase"] else "Run checkpoint unavailable" for run in runs
            ) or "No Runs in this clone")
        else:
            path, run = select_run(root, options.run)
            if run is None:
                raise ValueError("Run checkpoint is unreadable, incomplete or incompatible")
            if options.action == "watch":
                watch(path, run, options.json)
            if options.action == "status":
                result = status(run, path)
                text = status_text(result)
            elif options.action == "logs":
                result = logs(run, options.limit)
                events = result["events"]
                total = result["total_events"]
                if events is None:
                    summary = "Event history unavailable"
                elif total is None:
                    summary = f"Showing {len(events)} recorded events (event history incomplete)"
                else:
                    summary = f"Showing {len(events)} of {total} events"
                text = "\n".join([
                    heading(result),
                    summary,
                    *(event_line(event) for event in events or []),
                ])
            else:
                result = dict(identity(run), metrics=metrics(run), source="saved Controller events")
                assignments = result["metrics"]["assignments"]
                text = "\n".join([heading(result), "Source: saved Controller events", *(
                    f"{key}: {measured(value)}" for key, value in result["metrics"].items()
                    if key not in ("tool_durations", "assignments")
                ), *(
                    f"{role}: " + ", ".join(f"{key}={measured(value)}" for key, value in assignment.items())
                    for role, assignment in (assignments or {}).items()
                )])
            display(result, options.json, text)
    except KeyboardInterrupt:
        return 0 if options.action == "watch" else 130
    except (OSError, ValueError) as error:
        message = str(error) if isinstance(error, ValueError) else "Cannot read clone-local Run state"
        if options.json:
            print(json.dumps({"ok": False, "error": message}))
        else:
            print(message, file=sys.stderr)
        return 1
    return 0
