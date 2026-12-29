"""Model-free ACP v1 fixture. Only synthetic tickets and disposable repos."""
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid


scenario = sys.argv[1]
session = uuid.uuid4().hex
config = [
    dict(id="model", category="model", type="select", currentValue="fixture/agent"),
    dict(id="effort", category="thought_level", type="select", currentValue="medium"),
]
prompts = 0


def emit(**reply):
    print(json.dumps(dict(jsonrpc="2.0", **reply)), flush=True)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def finish(request, **result):
    emit(id=request["id"], result=result)


def update(kind, **details):
    emit(method="session/update",
         params=dict(sessionId=session, update={"sessionUpdate": kind, **details}))


def prompt(request):
    global prompts
    prompts += 1
    payload = json.loads(request["params"]["prompt"][0]["text"])
    identity = payload["identity"]
    operation, sources = payload["operation"], payload["sources"]
    ticket = identity["ticket"]
    if scenario == "disconnect":
        raise SystemExit(0)
    if scenario == "permission":
        emit(id="permission", method="session/request_permission", params=dict(
            sessionId=session, options=[dict(optionId="allow", kind="allow_once")]))
        answer = json.loads(input())
        assert answer["result"]["outcome"]["outcome"] == "cancelled"
    if scenario == "hold" and operation == "work" and ticket != "final" and not Path("pending").exists():
        Path("pending").write_text("preserve")
        update("tool_call", toolCallId="waiting", status="in_progress")
        cancellation = json.loads(input())
        assert cancellation["method"] == "session/cancel", cancellation
        finish(request, stopReason="cancelled")
        return
    report = {"identity": identity, "evidence": "synthetic evidence"}
    if operation == "commit" and scenario == "commit-blocked":
        report.update(outcome="blocked", evidence="Approved Git inspection tool unavailable")
    elif operation == "commit":
        assert "commit_reported" in sources["guide"] and Path(sources["cwd"]) == Path.cwd()
        reference = ticket if ticket != "final" else sources["affected"][0]
        if scenario == "wrong-branch" and ticket == "final":
            git("switch", "-c", "unexpected")
        git("commit", "-m", f"Implement #{reference}")
        if scenario == "after-commit" or (scenario == "after-final-commit" and ticket == "final"):
            raise SystemExit(0)
        report.update(outcome="commit_reported", commit=git("rev-parse", "HEAD"))
    elif operation == "review":
        required = []
        if scenario == "correction" and ticket == 1 and identity["role"] == "spec":
            if Path("ticket-1").read_text() != "fixed":
                required.append("Correct synthetic defect")
        if scenario == "exhausted" and ticket == 1 and identity["role"] == "spec":
            required.append("Unresolved synthetic defect")
        if (scenario in ("cross", "after-final-commit", "wrong-branch")
                and ticket == "final" and identity["role"] == "final_spec"):
            if not Path("cross-fixed").exists():
                required.append("Fix cross-ticket interaction")
        report.update(outcome="review_reported", required=required,
                      tests="asserted observed behavior", checks="independent check passed")
        if scenario == "review-arrays" and identity["role"] == "standards":
            report.update(tests=["asserted observed behavior"], checks=["independent check passed"])
        elif scenario == "review-missing" and identity["role"] == "standards":
            del report["evidence"]
        elif scenario == "review-blank" and identity["role"] == "standards":
            report["tests"] = " \t"
        elif scenario == "final-review-malformed" and identity["role"] == "final_spec":
            report.update(checks={"passed": True}, required=[False])
    elif (operation == "work" and scenario == "blocked-dirty" and ticket != "final"
          and not Path(f"ticket-{ticket}").exists()):
        Path(f"ticket-{ticket}").write_text("unfinished")
        report.update(outcome="blocked", evidence="README doctest could not import the fixture module")
    else:
        if ticket == "final":
            integration = sources["integration"]
            assert integration["head"] == git("rev-parse", "HEAD")
            expected = "correction" if sources["required"] or sources["failed_checks"] else "verification"
            assert integration["mode"] == expected
            assert all(task["state"] in ("integrated", "satisfied", "blocked", "pending")
                       for task in integration["ticket_outcomes"].values())
        if ticket != "final" and scenario != "satisfied":
            if scenario == "hold":
                git("add", "pending")
            Path(f"ticket-{ticket}").write_text("fixed" if sources["required"] else "initial")
            git("add", f"ticket-{ticket}")
        if ticket == "final" and (sources["required"] or sources["failed_checks"]):
            if Path("fail-final").exists():
                Path("fail-final").unlink()
            Path("cross-fixed").touch()
            git("add", "-A")
        elif ticket == 1 and scenario == "failed-check":
            Path("fail-final").touch()
            git("add", "fail-final")
        report.update(outcome="already_satisfied" if scenario == "satisfied" and ticket != "final"
                      else "ready_for_review")
    if scenario == "stale":
        report["identity"]["assignment"] = "previous"
    if scenario == "out-of-phase":
        report["outcome"] = "commit_reported"
    tool = f"synthetic-{prompts}"
    update("tool_call", toolCallId=tool, status="in_progress")
    update("tool_call_update", toolCallId=tool, status="completed")
    update("tool_call_update", toolCallId=tool, status="completed")
    update("usage_update", used=120, size=8192, raw="must never be persisted")
    if scenario == "success":
        for _ in range(2):
            update("usage_update", used=120, size=8192,
                   cumulativeUsage=dict(inputTokens=100 * prompts, outputTokens=10 * prompts,
                                        cachedReadTokens=20 * prompts, thoughtTokens=2 * prompts),
                   cost=dict(amount=prompts, currency="USD"))
    output = "invalid protocol output" if scenario == "malformed" else json.dumps(report)
    update("agent_message_chunk", content=dict(type="text", text=output))
    finish(request, stopReason="end_turn")


for line in sys.stdin:
    message = json.loads(line)
    match message.get("method"):
        case "initialize":
            name = "other-host" if scenario == "not-fixture" else "agent-loop-test-fixture"
            finish(message, protocolVersion=1, agentCapabilities={},
                   agentInfo={"name": name, "version": "1"})
        case "session/new":
            if scenario == "wrong-model":
                config[0]["currentValue"] = "fixture/alternate"
            finish(message, sessionId=session, configOptions=config)
            if scenario == "stalled-stdin":
                time.sleep(30)
        case "session/set_config_option":
            for entry in config:
                if entry["id"] == message["params"]["configId"] and scenario != "wrong-model":
                    entry["currentValue"] = message["params"]["value"]
            finish(message, configOptions=config)
        case "session/prompt":
            prompt(message)
