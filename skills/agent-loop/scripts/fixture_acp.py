"""Model-free ACP v1 fixture. Only synthetic tickets and disposable repos."""
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
import threading
import time
import uuid


scenario = sys.argv[1]
session = uuid.uuid4().hex
config = [
    dict(id="model", category="model", type="select", currentValue="fixture/agent"),
    dict(id="effort", category="thought_level", type="select", currentValue="medium"),
]
prompts = 0
result_server = None
result_request = 0
previous_submission = None
result_lock = threading.Lock()
result_waiters = {}
listed_schema = None


def emit(**reply):
    print(json.dumps(dict(jsonrpc="2.0", **reply)), flush=True)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def finish(request, **result):
    emit(id=request["id"], result=result)


def update(kind, **details):
    emit(method="session/update",
         params=dict(sessionId=session, update={"sessionUpdate": kind, **details}))


def send_tool(method, params, waiter=None):
    global result_request
    with result_lock:
        result_request += 1
        if waiter is not None:
            result_waiters[result_request] = waiter
        result_server.stdin.write(json.dumps(dict(jsonrpc="2.0", id=result_request, method=method, params=params)) + "\n")
        result_server.stdin.flush()


def tool_request(method, **params):
    waiter = Queue()
    send_tool(method, params, waiter)
    return waiter.get(timeout=5)


def read_tool_replies():
    global listed_schema
    for line in result_server.stdout:
        message = json.loads(line)
        if message.get("method") == "notifications/tools/list_changed":
            try:
                send_tool("tools/list", {})
            except (BrokenPipeError, ValueError):
                return
        elif "result" in message:
            result = message["result"]
            if "tools" in result:
                tool, = result["tools"]
                assert tool["name"] == "submit_result"
                listed_schema = tool["inputSchema"]
            with result_lock:
                waiter = result_waiters.pop(message["id"], None)
            if waiter is not None:
                waiter.put(result)


def stop_tool():
    if result_server and result_server.poll() is None:
        with result_lock:
            result_server.stdin.close()
        result_server.wait(timeout=5)


def submit_result(arguments):
    return tool_request("tools/call", name="submit_result", arguments=arguments)


def prompt(request):
    global prompts, previous_submission, result_server
    prompts += 1
    payload = json.loads(request["params"]["prompt"][0]["text"])
    operation, sources = payload["operation"], payload["sources"]
    ticket, role = payload["ticket"], payload["role"]
    if scenario == "disconnect":
        stop_tool()
        raise SystemExit(0)
    if scenario == "quota-during-review" and operation == "review" and role == "spec":
        emit(id=request["id"], error={
            "code": -32602,
            "message": "Provider rejected the request",
            "data": {"error": {
                "code": "subscription_sharing_usage_limit_exceeded",
                "message": "synthetic-secret-provider-detail",
            }},
        })
        return
    if scenario == "unknown-host-error":
        emit(id=request["id"], error={"code": -32603, "message": "synthetic-secret-provider-detail"})
        return
    if scenario == "invalid-acp-envelope":
        print("[]", flush=True)
        return
    if scenario == "unapplied-commit" and operation == "commit":
        finish(request, stopReason="end_turn")
        return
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
    report = {"evidence": "synthetic evidence"}
    if operation == "commit" and scenario == "commit-blocked":
        report.update(outcome="blocked", evidence="Approved Git inspection tool unavailable")
    elif operation == "commit":
        assert "commit_reported" in sources["guide"] and Path(sources["cwd"]) == Path.cwd()
        reference = ticket if ticket != "final" else sources["affected"][0]
        if scenario == "wrong-branch" and ticket == "final":
            git("switch", "-c", "unexpected")
        git("commit", "-m", f"Implement #{reference}")
        if scenario == "after-commit" or (scenario == "after-final-commit" and ticket == "final"):
            stop_tool()
            raise SystemExit(0)
        report = {"outcome": "commit_reported"}
    elif operation == "review":
        required = []
        if scenario == "readonly-git-operation" and role == "spec":
            Path(git("rev-parse", "--git-path", "MERGE_HEAD")).write_text(git("rev-parse", "HEAD") + "\n")
        if scenario in ("correction", "structured-full") and ticket == 1 and role == "spec":
            if Path("ticket-1").read_text() != "fixed":
                required.append("Correct synthetic defect")
        if scenario == "exhausted" and ticket == 1 and role == "spec":
            required.append("Unresolved synthetic defect")
        if (scenario in ("cross", "after-final-commit", "wrong-branch", "structured-full")
                and ticket == "final" and role == "final_spec"):
            if not Path("cross-fixed").exists():
                required.append("Fix cross-ticket interaction")
        report.update(outcome="review_reported", required=required,
                      tests="asserted observed behavior", checks="independent check passed")
        if scenario == "review-arrays" and role == "standards":
            report.update(tests=["asserted observed behavior"], checks=["independent check passed"])
        elif scenario == "review-missing" and role == "standards":
            del report["evidence"]
        elif scenario == "review-blank" and role == "standards":
            report["tests"] = " \t"
        elif scenario == "final-review-malformed" and role == "final_spec":
            report.update(checks={"passed": True}, required=[False])
    elif operation == "advise":
        report.update(outcome="advice_reported", evidence="Use the synthetic approach")
    elif scenario == "structured-full" and ticket == 1 and not sources.get("advice") and not sources["required"]:
        report.update(outcome="advice_requested", question="Which synthetic approach should we take?")
    elif scenario == "human-decision" and ticket == 1 and not sources["decision_log"]:
        report.update(outcome="human_input_required", question="Which value is approved?",
                      alternatives=["first", "second"], recommendation="first", consequences="Changes the value")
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
        if ticket != "final" and scenario not in ("satisfied", "wrong-work-outcome") and not payload["report_only"]:
            if scenario == "hold":
                git("add", "pending")
            Path(f"ticket-{ticket}").write_text("fixed" if sources["required"] else "initial")
            git("add", f"ticket-{ticket}")
            if scenario == "git-operation-report-lost":
                Path(git("rev-parse", "--git-path", "MERGE_HEAD")).write_text(git("rev-parse", "HEAD") + "\n")
        if ticket == "final" and (sources["required"] or sources["failed_checks"]):
            if Path("fail-final").exists():
                Path("fail-final").unlink()
            Path("cross-fixed").touch()
            git("add", "-A")
        elif ticket == 1 and scenario == "failed-check":
            Path("fail-final").touch()
            git("add", "fail-final")
        satisfied = ticket != "final" and (
            scenario == "satisfied" or scenario == "wrong-work-outcome" and payload["report_only"]
        )
        report.update(outcome="already_satisfied" if satisfied else "ready_for_review")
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
    if scenario == "mcp-crash" and operation == "work" and role == "worker" and not payload["report_only"]:
        with result_lock:
            result_server.kill()
            result_server.wait()
        finish(request, stopReason="end_turn")
        return
    skips_submission = scenario in ("malformed", "mcp-unavailable", "git-operation-report-lost") or (
        scenario == "readonly-git-operation" and role == "spec"
    ) or (
        operation == "review" and role == "spec" and
        (scenario == "invalid-review-always" or scenario == "invalid-review-once" and not payload["report_only"])
    ) or (operation == "work" and role == "worker"
          and (scenario == "work-result-lost" and not payload["report_only"] or scenario == "work-result-never")
    ) or (operation == "commit" and scenario == "commit-result-lost")
    if result_server:
        deadline = time.monotonic() + 2
        while listed_schema != payload["submission"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert listed_schema == payload["submission"], "Host did not refresh the active assignment schema"
    if not skips_submission:
        schema = payload["submission"]
        allowed = schema.get("oneOf", [schema])
        token = allowed[0]["properties"]["submission_token"]["const"]
        if len(allowed) == 1:
            del report["outcome"]
        fields = {**report, "submission_token": token}
        if scenario == "stale":
            fields["submission_token"] = "previous-assignment"
        elif scenario == "out-of-phase":
            fields["outcome"] = "commit_reported"
        if scenario == "review-tool-correction" and role == "spec":
            rejected = submit_result({**fields, "tests": []})
            assert rejected["isError"] and "tests: must be a nonempty string" in rejected["content"][0]["text"]
            rejected = submit_result({key: value for key, value in fields.items() if key != "checks"})
            assert rejected["isError"] and "checks: required" in rejected["content"][0]["text"]
            rejected = submit_result({**fields, "private_unexpected_key": "do not log"})
            assert rejected["isError"] and "Unexpected fields" in rejected["content"][0]["text"]
            assert "private_unexpected_key" not in rejected["content"][0]["text"]
        if scenario == "structured-full" and previous_submission and operation == "commit":
            rejected = submit_result(previous_submission)
            assert rejected["isError"] and "current assignment" in rejected["content"][0]["text"]
        if scenario == "structured-full" and operation == "review":
            prior_review = Path(os.environ["FIXTURE_PREVIOUS_REVIEW"])
            if prior_review.is_file():
                rejected = submit_result(json.loads(prior_review.read_text()))
                assert rejected["isError"] and "current assignment" in rejected["content"][0]["text"]
            prior_review.write_text(json.dumps(fields))
        result = submit_result(fields)
        if scenario in ("structured-full", "review-tool-correction"):
            assert not result["isError"]
            assert submit_result(fields)["isError"]
        previous_submission = fields
        if scenario == "hold-submission" and operation == "work" and role == "worker" and not payload["report_only"]:
            update("tool_call", toolCallId="waiting-with-submission", status="in_progress")
            cancellation = json.loads(input())
            assert cancellation["method"] == "session/cancel", cancellation
            assert submit_result(fields)["isError"]
            finish(request, stopReason="cancelled")
            return
    if scenario != "structured-full":
        update("agent_message_chunk", content=dict(type="text", text='Markdown and malformed JSON: { "report": '))
    finish(request, stopReason="end_turn")


for line in sys.stdin:
    message = json.loads(line)
    match message.get("method"):
        case "initialize":
            name = "other-host" if scenario == "not-fixture" else "agent-loop-test-fixture"
            finish(message, protocolVersion=1, agentCapabilities={},
                   agentInfo={"name": name, "version": "1"})
        case "session/new":
            server, = message["params"]["mcpServers"]
            if scenario != "mcp-unavailable":
                result_server = subprocess.Popen([server["command"], *server["args"]], text=True,
                                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                threading.Thread(target=read_tool_replies, daemon=True).start()
                tool_request("initialize", protocolVersion="2025-11-25")
                with result_lock:
                    result_server.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
                    result_server.stdin.flush()
                tool_request("tools/list")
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
