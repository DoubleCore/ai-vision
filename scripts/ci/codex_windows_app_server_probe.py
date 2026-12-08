"""Probe an installer-managed hook through the pinned Windows Codex app server."""

import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import platform
from queue import Empty, Queue
import re
import subprocess
import sys
import tempfile
from threading import Thread
import time
from uuid import uuid4


MODEL = "ci-synthetic-model"
HOOK_EVENTS = {"userPromptSubmit", "preToolUse", "postToolUse", "stop", "sessionEnd"}
MODEL_KEY = "AIV_CODEX_PROBE_MODEL_KEY"
MODEL_TOKEN = "local-probe-fixture"
LATEST_TESTED_CLI = "0.174.0"
LATEST_TESTED_CLI_SHA512 = "mtEih+wFTZwiWqY+zpuf7PIknEDUUAob5s3Cr5uRu4YeNYUZr9kJrNEZGLmYLs23gUj4Xu4kja1MpKiEr7DlEQ=="


def require(condition, stage, reason):
    if not condition:
        raise RuntimeError(f"{stage}: {reason}")


@contextmanager
def responses_fixture(server_class, prompt, reply):
    observations = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            if self.path != "/v1/responses" or self.headers.get("Authorization") != f"Bearer {MODEL_TOKEN}":
                self.send_error(404)
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size < 2**20:
                self.send_error(400)
                return
            body = json.loads(self.rfile.read(size))
            observations.append(body.get("model") == MODEL and prompt in json.dumps(body.get("input")))
            message = {
                "id": "msg_windows_probe", "type": "message", "role": "assistant",
                "status": "completed", "content": [{"type": "output_text", "text": reply, "annotations": []}],
            }
            response = {
                "id": "resp_windows_probe", "object": "response", "created_at": int(time.time()),
                "model": MODEL, "status": "completed", "output": [message],
                "usage": {"input_tokens": 30, "output_tokens": 9, "total_tokens": 39},
            }
            items = [
                ("response.created", {"response": {**response, "status": "in_progress", "output": []}}),
                ("response.output_item.added", {"output_index": 0, "item": {**message, "status": "in_progress", "content": []}}),
                ("response.output_item.done", {"output_index": 0, "item": message}),
                ("response.completed", {"response": response}),
            ]
            stream = "".join(
                f"event: {kind}\ndata: " + json.dumps({"type": kind, "sequence_number": n, **fields}) + "\n\n"
                for n, (kind, fields) in enumerate(items)
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(stream)))
            self.end_headers()
            self.wfile.write(stream)

    with server_class(Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", observations
        finally:
            server.shutdown()
            thread.join(timeout=5)


class AppServer:
    def __init__(self, proc):
        self.proc = proc
        self.messages = Queue()
        self.notifications = []
        self.next_id = 0
        Thread(target=self.read_stdout, daemon=True).start()

    def read_stdout(self):
        try:
            for line in self.proc.stdout:
                if line.strip():
                    self.messages.put(json.loads(line))
        finally:
            self.messages.put(None)

    def send(self, method, params, request_id=None):
        payload = {"method": method, "params": params}
        if request_id is not None:
            payload["id"] = request_id
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def until(self, stage, matches, timeout=35):
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            require(remaining > 0, stage, "deadline exceeded")
            try:
                message = self.messages.get(timeout=remaining)
            except Empty:
                raise RuntimeError(f"{stage}: deadline exceeded") from None
            require(isinstance(message, dict), stage, "app-server closed its protocol stream")
            require(not ("method" in message and "id" in message), stage, "unexpected server request")
            if "method" in message:
                self.notifications.append(message)
            if matches(message):
                return message

    def request(self, method, params):
        self.next_id += 1
        request_id = self.next_id
        self.send(method, params, request_id)
        response = self.until(method, lambda message: message.get("id") == request_id)
        if "error" in response:
            raise RuntimeError(f"{method}: app-server RPC error {response['error'].get('code')}")
        return response["result"]


@contextmanager
def app_server(host, workspace, env):
    with subprocess.Popen([str(host), "app-server", "--listen", "stdio://"], cwd=workspace, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8") as proc:
        try:
            yield AppServer(proc)
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


def discover(app, workspace, native, command, trust_status):
    result = app.request("hooks/list", {"cwds": [str(workspace)]})["data"]
    require(len(result) == 1 and not result[0]["errors"], "hooks/list", "unexpected workspace or discovery errors")
    managed = {}
    unmanaged_stop = []
    for hook in result[0]["hooks"]:
        source = Path(hook["sourcePath"]).resolve()
        require(source == (native / "hooks.json").resolve() and hook["source"] == "user",
                "hooks/list", "hook source is outside the isolated installer configuration")
        if hook.get("command") == "cmd /d /c exit 0" and hook["eventName"] == "stop":
            unmanaged_stop.append(hook["trustStatus"])
            continue
        require(hook.get("handlerType") == "command" and hook.get("command") == command
                and hook["enabled"] and hook["trustStatus"] == trust_status and hook["currentHash"],
                "hooks/list", "unexpected installer command or trust state")
        event = hook["eventName"]
        require(event in HOOK_EVENTS and event not in managed, "hooks/list", "unexpected or duplicate hook")
        managed[event] = (hook["key"], hook["currentHash"])
    require(set(managed) == HOOK_EVENTS and unmanaged_stop == ["untrusted"], "hooks/list",
            "installer hooks are incomplete or the unrelated Stop hook is not isolated")
    require(len({key for key, _ in managed.values()}) == len(managed), "hooks/list", "duplicate trust key")
    return managed


def configure_trust(app, workspace, native, command):
    app.request("initialize", {"clientInfo": {"name": "aivision-windows-probe", "version": "1"}})
    app.send("initialized", {})
    before = discover(app, workspace, native, command, "untrusted")
    app.request("config/batchWrite", {
        "edits": [{"keyPath": "hooks.state", "mergeStrategy": "upsert",
                   "value": {key: {"trusted_hash": digest} for key, digest in before.values()}}],
        "reloadUserConfig": True,
    })
    require(discover(app, workspace, native, command, "trusted") == before,
            "config/batchWrite", "trust readback returned different hook identities")


def app_server_turn(host, workspace, native, env, command, prompt, reply):
    with app_server(host, workspace, env) as app:
        configure_trust(app, workspace, native, command)
        thread = app.request("thread/start", {
            "cwd": str(workspace), "model": MODEL, "modelProvider": "aiv-probe",
            "approvalPolicy": "never", "sandbox": "read-only", "ephemeral": False,
        })["thread"]["id"]
        turn = app.request("turn/start", {"threadId": thread, "input": [
            {"type": "text", "text": prompt, "text_elements": []}
        ]})["turn"]["id"]
        completed = app.until("turn/completed", lambda event: (
            event.get("method") == "turn/completed" and event["params"]["threadId"] == thread
            and event["params"]["turn"]["id"] == turn
        ))["params"]["turn"]
        require(completed["status"] == "completed", "turn/completed", "Codex did not complete the turn")
        require(any(event.get("method") == "item/completed" and event["params"]["threadId"] == thread
                    and event["params"]["turnId"] == turn and event["params"]["item"].get("type") == "agentMessage"
                    and event["params"]["item"].get("text") == reply for event in app.notifications),
                "turn/completed", "completed assistant reply did not match fixture")
        def matching_hook(event):
            return (event.get("method") == "hook/completed" and event["params"]["threadId"] == thread
                    and event["params"].get("turnId") == turn and event["params"]["run"]["eventName"] == "stop"
                    and event["params"]["run"]["status"] == "completed"
                    and Path(event["params"]["run"]["sourcePath"]).resolve() == (native / "hooks.json").resolve())

        if not any(map(matching_hook, app.notifications)):
            app.until("hook/completed", matching_hook, timeout=10)
        return thread


def cli_turn(host, workspace, native, env, command, prompt, reply, execute):
    with app_server(host, workspace, env) as app:
        configure_trust(app, workspace, native, command)
    result = execute("Codex exec", [str(host), "exec", "--json", "--color", "never",
                                   "--skip-git-repo-check", prompt], env, workspace)
    events = [json.loads(line) for line in result.splitlines() if line.strip()]
    threads = [event["thread_id"] for event in events if event.get("type") == "thread.started"]
    require(len(threads) == 1 and sum(event.get("type") == "turn.completed" for event in events) == 1,
            "Codex exec", "expected exactly one native thread and completed turn")
    require(any(event.get("type") == "item.completed" and event["item"].get("type") == "agent_message"
                and event["item"].get("text") == reply for event in events),
            "Codex exec", "completed assistant reply did not match fixture")
    return threads[0]


def probe(repository, cli, hook, driver, codex_release, desktop_host):
    # These modules only use the supplied checkout and ephemeral loopback state.
    sys.path[:0] = [str(repository / "scripts/ci"),
                    str(repository / "ai-vision/agent-plugins/tests/native_agent_e2e")]
    from loopback_http import LoopbackHTTPServer
    from windows_codex_onboarding import SourceOnboardingServer
    import windows_codex_source_smoke as smoke

    with tempfile.TemporaryDirectory(prefix="AIV Codex Server ", ignore_cleanup_errors=True) as temp:
        root = Path(temp).resolve()
        if desktop_host is None:
            if codex_release == LATEST_TESTED_CLI:
                smoke.CODEX_VERSION = codex_release
                smoke.CODEX_ARCHIVE = (
                    f"https://registry.npmjs.org/@openai/codex/-/codex-{codex_release}-win32-x64.tgz"
                )
                smoke.CODEX_ARCHIVE_SHA512 = LATEST_TESTED_CLI_SHA512
            host = smoke.official_codex(root / "codex.exe")
        else:
            host = desktop_host.resolve(strict=True)
        native, workspace, home = (root / name for name in ("Isolated Codex profile", "Workspace", "User profile"))
        for directory in (workspace, home):
            directory.mkdir()
        env = smoke.smoke_env(root, host)
        for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            path = home / key
            path.mkdir()
            env[key] = str(path)
        env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(native))
        env[MODEL_KEY] = MODEL_TOKEN
        version = smoke.execute("official Windows Codex version", [str(host), "--version"], env, root).strip()
        detected = re.fullmatch(r"codex(?:-cli)? (\d+\.\d+\.\d+(?:[+-][\w.+-]+)?)", version)
        require(detected and (desktop_host is not None or detected[1] == smoke.CODEX_VERSION),
                "Codex version", "unexpected runtime revision")
        token = uuid4().hex
        prompt, reply = f"Reply once with Windows integration marker {token}.", f"Windows Codex probe {token}"
        with SourceOnboardingServer(smoke.PLUGINS, hook) as collector, \
                responses_fixture(LoopbackHTTPServer, prompt, reply) as (model_endpoint, observations):
            previous = smoke.seed_existing_registration(native)
            smoke.execute("installer", [str(cli), "connect", "codex", "--base-url", collector.endpoint,
                          "--space-id", collector.space_id, "--agent-uuid", collector.agent_uuid,
                          "--config-dir", str(native), "--python", sys.executable,
                          "--installation-token", collector.installation_token], env, root)
            command = smoke.installed_command(native, hook, previous)
            require(collector.counts["exchanges"] == 1 and collector.counts["confirmations"] == 1
                    and collector.counts["reports"] == 0, "installer", "grant or pre-turn telemetry mismatch")
            hook_file = native / "hooks.json"
            hook_digest = hashlib.sha256(hook_file.read_bytes()).digest()
            config = native / "config.toml"
            config.write_text(
                'model_provider = "aiv-probe"\napproval_policy = "never"\nsandbox_mode = "read-only"\n'
                + config.read_text(encoding="utf-8")
                + '\n[model_providers.aiv-probe]\nname = "Local fixture"\n'
                + f"base_url = {json.dumps(model_endpoint)}\nenv_key = {json.dumps(MODEL_KEY)}\n"
                + 'wire_api = "responses"\nrequires_openai_auth = false\nsupports_websockets = false\n'
                + "request_max_retries = 0\nstream_max_retries = 0\n", encoding="utf-8",
            )
            if driver == "app-server":
                thread = app_server_turn(host, workspace, native, env, command, prompt, reply)
            else:
                thread = cli_turn(host, workspace, native, env, command, prompt, reply, smoke.execute)
            require(any(observations), "model", "fixture did not receive the matching real model request")
            require(hashlib.sha256(hook_file.read_bytes()).digest() == hook_digest,
                    "registration", "Codex request changed the registered launcher")
            deadline = time.monotonic() + 35
            matched = set()
            while time.monotonic() < deadline:
                matched = {
                    span["trace_id"] for span in collector.spans
                    if re.fullmatch(r"[0-9a-f]{32}", span.get("trace_id") or "")
                    and not span.get("parent_span_id")
                    and span["attributes"].get("gen_ai.conversation.id") == thread
                    and token in json.dumps(span["attributes"])
                }
                if matched:
                    break
                time.sleep(0.1)
            require(len(matched) == 1, "authenticated OTLP", "expected one Trace for the Codex thread and marker")
            return {"codex_version": detected[1], "surface": driver,
                    "codex_distribution": "desktop-package" if desktop_host is not None else "official-cli",
                    "host": "windows-x64", "installer": "source", "trusted_hooks": len(HOOK_EVENTS),
                    "trace_count": len(matched), "provider": "loopback-responses",
                    "turn_completed": True, "stop_hook_notification_verified": driver == "app-server"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--hook", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--driver", choices=("app-server", "cli"), required=True)
    runtime = parser.add_mutually_exclusive_group()
    runtime.add_argument("--codex-release", choices=("0.161.0", LATEST_TESTED_CLI), default="0.161.0")
    runtime.add_argument("--desktop-host", type=Path)
    args = parser.parse_args()
    receipt = {"surface": args.driver, "result": "failure",
               "codex_distribution": "desktop-package" if args.desktop_host is not None else "official-cli"}
    try:
        require(platform.system() == "Windows" and platform.machine().upper() in {"AMD64", "X86_64"},
                "host", "requires native Windows x64")
        if revision := os.environ.get("GITHUB_SHA"):
            require(re.fullmatch(r"[0-9a-f]{40}", revision), "source", "invalid checkout identity")
            receipt["source_sha"] = revision
        receipt.update(probe(args.repo.resolve(strict=True), args.cli.resolve(strict=True),
                             args.hook.resolve(strict=True), args.driver, args.codex_release, args.desktop_host))
        receipt["result"] = "success"
    except RuntimeError as error:
        receipt["failure"] = str(error)
        raise
    except Exception as error:
        receipt["failure"] = type(error).__name__
        raise
    finally:
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
