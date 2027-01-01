#!/usr/bin/env python3
"""Local-only Steam OpenID companion. Binds exclusively to 127.0.0.1."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlencode, urlparse, parse_qs
from urllib.request import Request, urlopen
import json
import re
import secrets
import time

HOST = "127.0.0.1"
PORT = 8767
STEAM_OPENID = "https://steamcommunity.com/openid/login"
STEAM_ID_RE = re.compile(r"^7656119\d{10}$")
_state = None
_state_created = 0.0
STATE_TTL_SECONDS = 300
_result = {"status": "idle"}

def verify_assertion(params, expected_return_to):
    required = ("openid.ns", "openid.mode", "openid.op_endpoint", "openid.claimed_id",
                "openid.identity", "openid.return_to", "openid.response_nonce", "openid.assoc_handle")
    if any(not params.get(k) for k in required):
        raise ValueError("Missing OpenID response fields.")
    if params["openid.ns"] != "http://specs.openid.net/auth/2.0" or params["openid.mode"] != "id_res":
        raise ValueError("Unexpected OpenID response mode or namespace.")
    if params["openid.op_endpoint"] != STEAM_OPENID:
        raise ValueError("Unexpected OpenID provider.")
    if params["openid.return_to"] != expected_return_to:
        raise ValueError("OpenID callback URL mismatch.")
    claimed = params["openid.claimed_id"]
    identity = params["openid.identity"]
    match = re.fullmatch(r"https://steamcommunity\.com/openid/id/(7656119\d{10})", claimed)
    if not match or claimed != identity:
        raise ValueError("Steam account identifier is invalid.")
    steamid = match.group(1)
    body = dict(params)
    body["openid.mode"] = "check_authentication"
    data = urlencode(body).encode("utf-8")
    req = Request(STEAM_OPENID, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urlopen(req, timeout=15) as response:
        verification = response.read(8192).decode("utf-8", "replace")
    if "is_valid:true" not in verification:
        raise ValueError("Steam could not verify the OpenID response.")
    return steamid

class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        global _state, _state_created, _result
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            return self.send_json(200, {"ok": True})
        if parsed.path == "/auth/start":
            _state = secrets.token_urlsafe(24)
            _state_created = time.monotonic()
            _result = {"status": "pending"}
            callback = f"http://{HOST}:{PORT}/auth/callback"
            fields = {
                "openid.ns": "http://specs.openid.net/auth/2.0",
                "openid.mode": "checkid_setup",
                "openid.return_to": callback + "?state=" + _state,
                "openid.realm": f"http://{HOST}:{PORT}/",
                "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
                "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select"
            }
            return self.send_json(200, {"auth_url": STEAM_OPENID + "?" + urlencode(fields)})
        if parsed.path == "/auth/callback":
            query = parse_qs(parsed.query, keep_blank_values=True)
            state = query.get("state", [""])[0]
            if not _state or state != _state or time.monotonic() - _state_created > STATE_TTL_SECONDS:
                _state = None
                _state_created = 0.0
                _result = {"status": "error", "message": "Authentication state mismatch."}
                return self.send_html("Authentication rejected. You can close this tab.")
            expected_return_to = f"http://{HOST}:{PORT}/auth/callback?state={_state}"
            try:
                params = {k: v[0] for k, v in query.items() if k.startswith("openid.")}
                steamid = verify_assertion(params, expected_return_to)
                _result = {"status": "authenticated", "steamid": steamid}
                _state = None
                _state_created = 0.0
                return self.send_html("Steam account verified. Return to the extension popup.")
            except Exception as exc:
                _result = {"status": "error", "message": str(exc)[:180]}
                _state = None
                _state_created = 0.0
                return self.send_html("Steam verification failed. Return to the extension popup.")
        if parsed.path == "/auth/status":
            return self.send_json(200, _result)
        return self.send_json(404, {"error": "not found"})

    def do_POST(self):
        global _state, _state_created, _result
        if urlparse(self.path).path != "/auth/logout":
            return self.send_json(404, {"error": "not found"})
        _state = None
        _state_created = 0.0
        _result = {"status": "idle"}
        return self.send_json(200, {"ok": True})

    def send_html(self, message):
        raw = ("<!doctype html><meta charset=utf-8><title>Steam Helper</title><p>" + message + "</p>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        print("[steam-helper] " + (fmt % args))

if __name__ == "__main__":
    print(f"NASA Steam Helper companion listening on http://{HOST}:{PORT}")
    HTTPServer((HOST, PORT), Handler).serve_forever()
