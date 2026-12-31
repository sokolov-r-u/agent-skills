"""Small ACP v1 stdio adapter for the Controller."""
from contextlib import contextmanager
import hashlib
import json
import math
import os
import re
import select
import selectors
import signal
import subprocess
import tempfile
import time

from result_contract import Receipt
from result_submission import Channel
from tracker import require


SUBSCRIPTION_LIMIT = "subscription_sharing_usage_limit_exceeded"


class ACPFailure(ValueError):
    def __init__(self, reason, method, kind, **metadata):
        super().__init__(reason)
        self.details = dict(method=method, kind=kind, **metadata)


def request_error(method, error):
    reason = f"ACP request failed during {method}"
    details = {}
    if not isinstance(error, dict):
        return ACPFailure(reason, method, "rpc-error")
    code = error.get("code")
    if type(code) is int and -(2**31) <= code < 2**31:
        details["code"] = code
        reason += f" (JSON-RPC error {code})"
    # Match the known provider identifier without recording host messages or data.
    payload = json.dumps([error.get("message"), error.get("data")])
    if re.search(rf"\b{SUBSCRIPTION_LIMIT}\b", payload):
        details["provider_code"] = SUBSCRIPTION_LIMIT
        reason += (f": Model provider subscription usage limit reached ({SUBSCRIPTION_LIMIT}). "
                   "Restore the model provider's capacity, then resume explicitly.")
    return ACPFailure(reason, method, "rpc-error", **details)


class Interrupted(ValueError):
    def __init__(self, action, acknowledged):
        self.action = action
        self.acknowledged = acknowledged
        super().__init__(f"{action} requested")


class ACP:
    def __init__(self, argv, cwd, tick, event, timeout):
        self.submission_dir = tempfile.TemporaryDirectory(prefix="agent-loop-result-")
        self.submission = Channel(self.submission_dir.name)
        try:
            self.process = subprocess.Popen(
                argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, start_new_session=True,
            )
        except BaseException:
            self.submission_dir.cleanup()
            raise
        self.poller = selectors.DefaultSelector()
        self.poller.register(self.process.stdout, selectors.EVENT_READ)
        os.set_blocking(self.process.stdin.fileno(), False)
        self.tick, self.event, self.timeout = tick, event, timeout
        self.buffer = b""
        self.request_id = 0
        self.selection = None
        self.prompts = 0

    def send(self, deadline, *, watch_stop=False, prompt=False, **message):
        body = json.dumps(dict(jsonrpc="2.0", **message)).encode() + b"\n"
        remaining = memoryview(body)
        fd = self.process.stdin.fileno()
        while remaining:
            action = self.tick()
            if action and watch_stop:
                raise Interrupted(action, not prompt or len(remaining) == len(body))
            left = deadline - time.monotonic()
            require(left > 0, "ACP timed out while writing a request")
            _, writable, _ = select.select([], [fd], [], min(left, 0.1))
            if writable:
                try:
                    remaining = remaining[os.write(fd, remaining):]
                except BlockingIOError:
                    continue

    def request(self, method, params, session=None, *, cancel_assignment=None):
        self.request_id += 1
        deadline = time.monotonic() + self.timeout
        self.send(deadline, watch_stop=True, prompt=session is not None, id=self.request_id,
                  method=method, params=params)
        interruption = None
        denied = False
        while time.monotonic() < deadline:
            action = self.tick()
            if action and interruption is None:
                if session is None:
                    raise Interrupted(action, True)
                interruption = action
                if cancel_assignment is not None:
                    cancel_assignment()
                deadline = min(deadline, time.monotonic() + 2)
                self.send(deadline, method="session/cancel", params={"sessionId": session})
            if b"\n" not in self.buffer:
                if not self.poller.select(0.1):
                    continue
                batch = os.read(self.process.stdout.fileno(), 65536)
                if not batch:
                    raise ACPFailure(f"ACP disconnected during {method}", method, "disconnected")
                self.buffer += batch
                require(len(self.buffer) < 2_000_000, "ACP record exceeds limit")
                continue
            line, self.buffer = self.buffer.split(b"\n", 1)
            try:
                message = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise ACPFailure(f"Invalid ACP message during {method}", method, "invalid-message") from None
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise ACPFailure(f"Malformed ACP envelope during {method}", method, "invalid-message")
            if "method" in message and "id" in message:
                if message["method"] == "session/request_permission":
                    denied = True
                    self.event("permission_denied")
                    self.send(deadline, id=message["id"], result={"outcome": {"outcome": "cancelled"}})
                else:
                    self.send(deadline, id=message["id"], error={"code": -32601, "message": "Unavailable"})
                continue
            if message.get("method") == "session/update":
                params = message.get("params", {})
                require(isinstance(params, dict), "Malformed ACP session update")
                if session is not None and params.get("sessionId") == session:
                    update = params.get("update")
                    require(isinstance(update, dict), "Malformed ACP session update")
                    self.update(update)
                continue
            require(message.get("id") == self.request_id, "Unexpected ACP reply")
            if interruption:
                raise Interrupted(interruption, message.get("result", {}).get("stopReason") == "cancelled")
            require(not denied, "ACP requested permission outside the approved profile")
            if "error" in message:
                raise request_error(method, message["error"])
            require(isinstance(message.get("result"), dict), f"Invalid ACP result during {method}")
            return message["result"]
        if interruption:
            raise Interrupted(interruption, False)
        raise ACPFailure(f"ACP timed out during {method}", method, "timeout")

    def update(self, update):
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            self.event("assistant_chunk")
        elif kind == "config_option_update" and self.selection:
            require(self.options(update.get("configOptions")) == self.selection,
                    "ACP changed the approved model or effort during a prompt")
        elif kind in ("tool_call", "tool_call_update"):
            identifier = update.get("toolCallId")
            status = update.get("status", "pending")
            if isinstance(identifier, str) and status in (
                "pending", "in_progress", "completed", "failed"
            ):
                self.event("tool", tool=hashlib.sha256(identifier.encode()).hexdigest(), status=status)
        elif kind == "usage_update":
            usage = {
                k: update[k] for k in ("used", "size")
                if type(update.get(k)) is int and update[k] >= 0
            }
            if usage:
                self.event("context", provenance="ACP session/update usage_update", **usage)
            cumulative = update.get("cumulativeUsage")
            counters = {}
            if isinstance(cumulative, dict):
                counters = {field: cumulative[field] for field in (
                    "inputTokens", "outputTokens", "cachedReadTokens", "cachedWriteTokens", "thoughtTokens",
                ) if type(cumulative.get(field)) is int and cumulative[field] >= 0}
            cost = update.get("cost")
            if isinstance(cost, dict) and type(cost.get("amount")) in (int, float):
                currency, amount = cost.get("currency"), cost["amount"]
                if (isinstance(currency, str) and len(currency) == 3 and currency.isascii()
                        and currency.isupper() and currency.isalpha() and math.isfinite(amount) and amount >= 0):
                    counters.update(cost={"currency": currency, "amount": amount})
            if counters:
                self.event("usage", provenance="ACP session/update cumulative counters", **counters)

    def open(self, cwd, model, effort, fixture=False):
        initialized = self.request("initialize", {
            "protocolVersion": 1, "clientCapabilities": {},
        })
        require(initialized.get("protocolVersion") == 1, "Unsupported ACP protocol")
        if fixture:
            info = initialized.get("agentInfo")
            require(isinstance(info, dict) and info.get("name") == "agent-loop-test-fixture",
                    "Host did not identify itself as the offline ACP fixture")
        created = self.request("session/new", {"cwd": str(cwd), "mcpServers": [self.submission.config()]})
        session = created["sessionId"]
        require(isinstance(session, str) and session, "Invalid ACP session")
        config = created.get("configOptions", [])
        for category, value in (("model", model), ("thought_level", effort)):
            self.options(config)
            option = next((o for o in config if o.get("category") == category), {})
            require(option.get("type") == "select", f"ACP cannot verify approved {category}")
            if option.get("currentValue") != value:
                configured = self.request("session/set_config_option", {
                    "sessionId": session, "configId": option["id"], "value": value,
                })
                config = configured["configOptions"]
        self.selection = {"model": model, "thought_level": effort}
        require(self.options(config) == self.selection,
                "ACP did not confirm approved model and effort")
        return session

    @staticmethod
    def options(config):
        require(isinstance(config, list) and all(isinstance(item, dict) for item in config),
                "Malformed ACP configuration")
        options = [item for item in config if item.get("category") in ("model", "thought_level")]
        require(len(options) == len({item["category"] for item in options}), "Ambiguous ACP configuration")
        return {item["category"]: item.get("currentValue") for item in options}

    @contextmanager
    def assignment(self, operation, outcomes, token):
        self.submission.bind(operation, outcomes, token)
        try:
            deadline = time.monotonic() + min(5, self.timeout)
            while time.monotonic() < deadline:
                action = self.tick()
                if action:
                    raise Interrupted(action, True)
                with self.submission.locked() as state:
                    if state.get("connected") and state.get("listed_token") == token:
                        break
                time.sleep(0.05)
            else:
                raise ACPFailure("submit_result MCP did not list the current assignment schema",
                                 "session/prompt", "submission-unavailable")
            yield
        finally:
            self.submission.revoke(token)

    def prompt(self, session, payload, token):
        response = self.request("session/prompt", {
            "sessionId": session, "prompt": [{"type": "text", "text": json.dumps(payload)}],
        }, session=session, cancel_assignment=lambda: self.submission.revoke(token))
        require(response.get("stopReason") == "end_turn", "ACP turn did not finish normally")
        state = self.submission.revoke(token)
        return Receipt(state.get("result"), state.get("errors", []), state.get("connected") is not None)

    def close(self):
        self.process.poll()
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(self.process.pid, sig)
            except (ProcessLookupError, PermissionError):
                break
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                continue
        self.process.poll()
        self.poller.close()
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        self.process.stdout.close()
        self.submission_dir.cleanup()
        return group_stopped(self.process.pid)


def group_stopped(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False
