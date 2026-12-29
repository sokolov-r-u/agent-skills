"""Small ACP v1 stdio adapter for the Controller."""
import hashlib
import json
import math
import os
import select
import selectors
import signal
import subprocess
import time

from tracker import require


class Interrupted(ValueError):
    def __init__(self, action, acknowledged):
        self.action = action
        self.acknowledged = acknowledged
        super().__init__(f"{action} requested")


class ACP:
    def __init__(self, argv, cwd, tick, event, timeout):
        self.process = subprocess.Popen(
            argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, start_new_session=True,
        )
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

    def request(self, method, params, session=None):
        self.request_id += 1
        deadline = time.monotonic() + self.timeout
        self.send(deadline, watch_stop=True, prompt=session is not None, id=self.request_id,
                  method=method, params=params)
        interruption = None
        chunks = []
        denied = False
        while time.monotonic() < deadline:
            action = self.tick()
            if action and interruption is None:
                if session is None:
                    raise Interrupted(action, True)
                interruption = action
                deadline = min(deadline, time.monotonic() + 2)
                self.send(deadline, method="session/cancel", params={"sessionId": session})
            if b"\n" not in self.buffer:
                if not self.poller.select(0.1):
                    continue
                batch = os.read(self.process.stdout.fileno(), 65536)
                require(batch, "ACP disconnected")
                self.buffer += batch
                require(len(self.buffer) < 2_000_000, "ACP record exceeds limit")
                continue
            line, self.buffer = self.buffer.split(b"\n", 1)
            message = json.loads(line)
            require(isinstance(message, dict) and message.get("jsonrpc") == "2.0",
                    "Malformed ACP envelope")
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
                    self.update(update, chunks)
                continue
            require(message.get("id") == self.request_id, "Unexpected ACP reply")
            if interruption:
                raise Interrupted(interruption, message.get("result", {}).get("stopReason") == "cancelled")
            require(not denied, "ACP requested permission outside the approved profile")
            require("error" not in message and isinstance(message.get("result"), dict),
                    "ACP request failed")
            return message["result"], "".join(chunks)
        if interruption:
            raise Interrupted(interruption, False)
        raise ValueError(f"ACP timed out during {method}")

    def update(self, update, chunks):
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            content = update.get("content", {})
            if isinstance(content, dict) and content.get("type") == "text":
                body = content.get("text")
                require(isinstance(body, str), "Malformed ACP assistant output")
                chunks.append(body)
                require(sum(map(len, chunks)) < 1_000_000, "ACP assignment report too large")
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
        initialized, _ = self.request("initialize", {
            "protocolVersion": 1, "clientCapabilities": {},
        })
        require(initialized.get("protocolVersion") == 1, "Unsupported ACP protocol")
        if fixture:
            info = initialized.get("agentInfo")
            require(isinstance(info, dict) and info.get("name") == "agent-loop-test-fixture",
                    "Host did not identify itself as the offline ACP fixture")
        created, _ = self.request("session/new", {"cwd": str(cwd), "mcpServers": []})
        session = created["sessionId"]
        require(isinstance(session, str) and session, "Invalid ACP session")
        config = created.get("configOptions", [])
        for category, value in (("model", model), ("thought_level", effort)):
            self.options(config)
            option = next((o for o in config if o.get("category") == category), {})
            require(option.get("type") == "select", f"ACP cannot verify approved {category}")
            if option.get("currentValue") != value:
                configured, _ = self.request("session/set_config_option", {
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

    def prompt(self, session, payload):
        response, output = self.request("session/prompt", {
            "sessionId": session, "prompt": [{"type": "text", "text": json.dumps(payload)}],
        }, session=session)
        require(response.get("stopReason") == "end_turn", "ACP turn did not finish normally")
        return json.loads(output)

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
        return group_stopped(self.process.pid)


def group_stopped(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False
