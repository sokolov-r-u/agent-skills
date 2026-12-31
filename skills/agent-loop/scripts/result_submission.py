"""Bind the local submit_result MCP tool to one live Controller assignment."""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import sys
import threading

import result_contract


SERVER = "agent_loop"
TOOL = "submit_result"


class Channel:
    def __init__(self, path):
        self.path = Path(path)

    def config(self):
        return {"name": SERVER, "command": sys.executable,
                "args": ["-B", str(Path(__file__).resolve()), str(self.path)], "env": []}

    @contextmanager
    def locked(self, write=False):
        with (self.path / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = self.path / "assignment.json"
            state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            yield state
            if write:
                # The lock also serializes assignment rotation, cancellation and submission.
                pending = path.with_suffix(".pending")
                pending.write_text(json.dumps(state), encoding="utf-8")
                pending.replace(path)

    def bind(self, operation, outcomes, token):
        with self.locked(write=True) as state:
            connected = state.get("connected")
            state.clear()
            state.update(operation=operation, outcomes=outcomes, token=token, connected=connected, owner=os.getpid())

    def revoke(self, token):
        with self.locked(write=True) as state:
            if state.get("token") != token:
                return {}
            receipt = dict(state)
            if receipt.get("connected") and not alive(receipt["connected"]):
                receipt["connected"] = None
            state.clear()
            state["connected"] = receipt.get("connected")
            return receipt

    def submit(self, arguments):
        with self.locked(write=True) as state:
            token = state.get("token")
            if not token or not alive(state["owner"]):
                return "No active assignment. Wait for the next Controller instruction."
            if not isinstance(arguments, dict) or arguments.get("submission_token") != token:
                if "result" not in state:
                    state["errors"] = [result_contract.TOKEN_ERROR]
                return result_contract.TOKEN_ERROR
            if "result" in state:
                return "A result was already accepted for this assignment."
            _, errors = result_contract.validate(state["operation"], state["outcomes"], token, arguments)
            if errors:
                state["errors"] = errors
                return "Result rejected. Correct these fields and submit again: " + " ".join(errors)
            state["result"] = arguments
            return None


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def serve(channel):
    stop = threading.Event()
    output_lock = threading.Lock()

    def send(message):
        with output_lock:
            print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)

    def watch_tools():
        previous = None
        while not stop.wait(0.05):
            with channel.locked() as state:
                token = state.get("token")
            if token != previous:
                previous = token
                try:
                    send({"method": "notifications/tools/list_changed"})
                except BrokenPipeError:
                    return

    watcher = None
    try:
        for line in sys.stdin:
            request = json.loads(line)
            method, params = request.get("method"), request.get("params", {})
            if method == "notifications/initialized" and watcher is None:
                watcher = threading.Thread(target=watch_tools, daemon=True)
                watcher.start()
            if "id" not in request:
                continue
            reply = {"id": request["id"]}
            if method == "initialize":
                version = params.get("protocolVersion")
                reply["result"] = {
                    "protocolVersion": version if version in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
                    else "2025-11-25",
                    "capabilities": {"tools": {"listChanged": True}},
                    "serverInfo": {"name": SERVER, "version": "1"},
                }
            elif method == "tools/list":
                with channel.locked(write=True) as state:
                    state["connected"] = os.getpid()
                    token = state.get("token")
                    state["listed_token"] = token
                    fields = result_contract.schema(state["operation"], state["outcomes"], token) if token else {
                        "type": "object", "properties": {}, "additionalProperties": False,
                    }
                reply["result"] = {"tools": [{
                    "name": TOOL, "description": "Submit the result for the current Controller assignment.",
                    "inputSchema": fields,
                }]}
            elif method == "tools/call" and params.get("name") == TOOL:
                error = channel.submit(params.get("arguments"))
                reply["result"] = {"isError": error is not None, "content": [{
                    "type": "text", "text": error or "Result accepted. End the assignment turn.",
                }]}
            elif method == "ping":
                reply["result"] = {}
            else:
                reply["error"] = {"code": -32601, "message": "Method not available"}
            send(reply)
    finally:
        stop.set()
        if watcher is not None:
            watcher.join()
        with channel.locked(write=True) as state:
            if state.get("connected") == os.getpid():
                state["connected"] = None


if __name__ == "__main__":
    serve(Channel(sys.argv[1]))
