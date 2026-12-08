"""Two-device coordinator. Publish only through private HTTPS (see README)."""
import argparse
import hmac
import json
import os
import sys
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from headset import MacHeadset, WindowsHeadset

PORT = 18762


class Coordinator:
    def __init__(self, headset):
        self.headset = headset
        self.cv = threading.Condition()
        self.job = None
        self.result = None
        self.last_poll = float("-inf")
        self.gate = threading.Lock()

    def peer_step(self, action):
        with self.cv:
            job = {"id": secrets.token_hex(16), "action": action}
            self.job, self.result = job, None
            try:
                if not self.cv.wait_for(lambda: self.result is not None, 35):
                    raise RuntimeError("Peer did not confirm " + action)
                if self.result != "ok":
                    raise RuntimeError(self.result)
            finally:
                self.job = None

    def pull(self, target):
        if not self.gate.acquire(blocking=False):
            raise RuntimeError("Another pull is running")
        try:
            if time.monotonic() - self.last_poll > 12:
                raise RuntimeError("Peer offline. Check its helper and network.")
            if target == "host":
                self.peer_step("release")
                self.headset.change(True)
            else:
                self.headset.change(False)
                self.peer_step("acquire")
            return {"status": "ok"}
        finally:
            self.gate.release()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + self.server.token):
            return self.reply(401, {"error": "Authentication failed"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 <= n <= 2048:
                return self.reply(400, {"error": "Invalid body length"})
            data = json.loads(self.rfile.read(n) or b"{}")
            state = self.server.state
            if self.path == "/poll":
                with state.cv:
                    state.last_poll = time.monotonic()
                    out = state.job or {}
            elif self.path == "/ack":
                with state.cv:
                    if not state.job or data.get("id") != state.job["id"]:
                        return self.reply(409, {"error": "Expired action"})
                    state.result = str(data["result"])[:500]
                    state.cv.notify_all()
                    out = {}
            elif self.path in ("/pull/peer", "/pull/host"):
                out = state.pull(self.path.split("/")[-1])
            else:
                return self.reply(404, {})
            self.reply(200, out)
        except Exception as exc:
            self.reply(409, {"error": str(exc)})

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["init", "serve", "pull", "restore", "window"])
    parser.add_argument("--address")
    parser.add_argument("--endpoint", help="Exact SoundVolumeView Item ID")
    parser.add_argument("--profiles", default="110B,111E")
    args = parser.parse_args()
    config = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "Q20iPull" / "settings.json"
    if args.action == "window":
        import window
        sys.exit(0)
    if args.action == "init":
        if not args.address or not args.endpoint:
            parser.error("Supply --address and --endpoint")
        config.parent.mkdir(exist_ok=True)
        with config.open("x") as f:
            token = secrets.token_urlsafe(32)
            json.dump(dict(address=args.address, endpoint=args.endpoint,
                           profiles=args.profiles.split(","), token=token), f)
        print("Peer setup token:", token)
    else:
        settings = json.loads(config.read_text())
        if args.action == "restore":
            (MacHeadset(settings) if sys.platform == "darwin" else WindowsHeadset(settings)).change(True)
        elif args.action == "serve":
            server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
            server.token = settings["token"]
            server.state = Coordinator(MacHeadset(settings) if sys.platform == "darwin" else WindowsHeadset(settings))
            server.serve_forever()
        else:
            req = Request(f"http://127.0.0.1:{PORT}/pull/host", data=b"{}",
                          headers={"Authorization": "Bearer " + settings["token"]})
            from urllib.error import HTTPError
            try:
                with urlopen(req, timeout=90) as response:
                    print(response.read().decode())
            except HTTPError as error:
                parser.exit(1, error.read().decode() + "\n")



