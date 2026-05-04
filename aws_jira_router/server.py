from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from aws_jira_router.config import load_config
from aws_jira_router.db import RouterStore
from aws_jira_router.jira import DryRunJiraClient, JiraClient, JiraSettings
from aws_jira_router.processor import EventProcessor


class RouterHandler(BaseHTTPRequestHandler):
    processor: EventProcessor

    def do_GET(self) -> None:
        if self.path == "/healthz":
            self._json(200, {"ok": True})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path != "/events":
            self._json(404, {"error": "not found"})
            return
        try:
            payload = self._read_json()
            result = self.processor.process(payload)
        except Exception as exc:
            self._json(500, {"status": "error", "error": str(exc)})
            return
        self._json(
            200,
            {
                "status": result.status,
                "reason": result.reason,
                "jira_issue_key": result.jira_issue_key,
            },
        )

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length)
        return json.loads(body.decode("utf-8"))

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rules", required=True)
    parser.add_argument("--db", default="router.sqlite")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = load_config(args.rules)
    store = RouterStore(args.db)
    jira = DryRunJiraClient() if args.dry_run else JiraClient(JiraSettings.from_env())
    RouterHandler.processor = EventProcessor(config, store, jira)

    server = ThreadingHTTPServer((args.host, args.port), RouterHandler)
    mode = "dry-run" if args.dry_run else "jira"
    print(f"Listening on http://{args.host}:{args.port} ({mode})")
    server.serve_forever()


if __name__ == "__main__":
    main()
