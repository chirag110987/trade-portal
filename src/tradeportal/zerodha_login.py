"""Daily Zerodha login without ever handling your Zerodha password.

1. A one-shot HTTP listener starts on 127.0.0.1 (this machine only; port in config).
2. Your browser opens Kite's real login page (kite.zerodha.com).
3. You log in there with your password + 2FA; Kite redirects back to
   http://127.0.0.1:<port>/zerodha/callback?request_token=...&state=...
4. We check the random `state` (blocks forged callbacks), exchange the
   request_token for the day's access_token, save it owner-only, and stop.
"""
from __future__ import annotations

import json
import secrets
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, urlparse

from .connectors.zerodha import IST, SESSION_SECRET
from .secretstore import read_secret, write_secret

from . import config

HOST, PATH = "127.0.0.1", "/zerodha/callback"
PORT = config.load().zerodha_callback_port
TIMEOUT_SECONDS = 300

PAGE = """<!doctype html><meta charset=utf-8><title>Trade Portal</title>
<body style="font:16px system-ui;margin:3rem"><h2>{title}</h2><p>{msg}</p>
<p>You can close this tab.</p></body>"""


def run() -> int:
    from kiteconnect import KiteConnect

    api_key = read_secret("zerodha_api_key")
    api_secret = read_secret("zerodha_api_secret")
    kite = KiteConnect(api_key=api_key)
    state = secrets.token_urlsafe(32)
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # don't print request_token to the terminal
            pass

        def _reply(self, code: int, title: str, msg: str) -> None:
            body = PAGE.format(title=title, msg=msg).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path != PATH:
                return self._reply(404, "Not found", "")
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if not secrets.compare_digest(q.get("state", ""), state):
                result["error"] = "state mismatch (possible forged request)"
                return self._reply(400, "Rejected", "Security check failed. Run the login again.")
            if q.get("status") != "success" or "request_token" not in q:
                result["error"] = "login was not completed"
                return self._reply(400, "Login not completed", "Kite did not return a token.")
            try:
                data = kite.generate_session(q["request_token"], api_secret=api_secret)
                write_secret(SESSION_SECRET, json.dumps({
                    "access_token": data["access_token"],
                    "created_at": datetime.now(IST).isoformat(),
                }))
                result["ok"] = True
                self._reply(200, "Zerodha connected ✓", "Today's read-only session is saved on this Mac.")
            except Exception as exc:  # noqa: BLE001
                result["error"] = type(exc).__name__
                self._reply(500, "Token exchange failed", "See the terminal.")
            finally:
                threading.Thread(target=server.shutdown, daemon=True).start()

    server = HTTPServer((HOST, PORT), Handler)
    server.timeout = TIMEOUT_SECONDS
    login_url = kite.login_url() + "&redirect_params=" + quote(f"state={state}")
    print("Opening Kite login in your browser…")
    print("Check the address bar shows https://kite.zerodha.com before entering anything.")
    webbrowser.open(login_url)

    timer = threading.Timer(TIMEOUT_SECONDS, server.shutdown)
    timer.start()
    try:
        server.serve_forever()
    finally:
        timer.cancel()
        server.server_close()

    if result.get("ok"):
        print("✓ Zerodha session saved (valid until 06:00 IST).")
        return 0
    print(f"✗ Zerodha login failed: {result.get('error', 'timed out after 5 minutes')}")
    return 1
