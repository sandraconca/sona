"""Vercel Python Function: POST /api/sync, autenticado con CRON_SECRET."""

import json
from http.server import BaseHTTPRequestHandler

from sona_ingest.sync_http import handle_sync


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        status, result = handle_sync(self.headers.get("Authorization"))
        self._respond(status, result)

    def do_GET(self):
        self._respond(405, {"error": "Usa POST"})

    def _respond(self, status, result):
        body = json.dumps(result).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if status == 405:
            self.send_header("Allow", "POST")
        self.end_headers()
        self.wfile.write(body)
