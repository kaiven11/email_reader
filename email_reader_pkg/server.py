import json
import os
import queue
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
try:
    from http.server import ThreadingHTTPServer
except Exception:
    ThreadingHTTPServer = None
from pathlib import Path

from sdk import EmailReaderSDK, EmailFilter, FilterRule

try:
    from .main import read_config
except Exception:
    from main import read_config


ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"

SDK = EmailReaderSDK(fetch_limit=50, poll_interval=0.3)


def _build_filter(subject_kw: str, recipient: str) -> EmailFilter:
    recipient = (recipient or "").strip().lower()
    if not recipient:
        raise ValueError("recipient is required")
    subject_kw = (subject_kw or "").strip()
    rules = [FilterRule(field="recipients", equals=recipient)]
    if subject_kw:
        rules.append(FilterRule(field="subject", regex=re.escape(subject_kw)))
    return EmailFilter(mode="AND", rules=rules)


def _format_items(items, limit):
    payload = []
    for msg in items[:limit]:
        body = msg.get("body") or ""
        payload.append({
            "subject": msg.get("subject", ""),
            "to": msg.get("to", ""),
            "from": msg.get("from", ""),
            "date": msg.get("date", ""),
            "codes": msg.get("codes", []),
            "body": body[:800],
        })
    return payload


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        try:
            return super().log_message(format, *args)
        except Exception:
            pass

    def _send(self, code=200, content=b"", content_type="text/plain; charset=utf-8"):
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            if content:
                self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:
            pass

    def _write_sse_event(self, items):
        payload = json.dumps({"items": items}).encode("utf-8")
        try:
            self.wfile.write(b"data: ")
            self.wfile.write(payload)
            self.wfile.write(b"\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            raise

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path or "/"
        if path in ("/", "/index.html"):
            index_path = WEB_DIR / "index.html"
            if not index_path.exists():
                self._send(404, b"index.html not found")
                return
            self._send(200, index_path.read_bytes(), "text/html; charset=utf-8")
            return

        if path == "/api/emails":
            try:
                qs = urllib.parse.parse_qs(parsed.query or "")
                limit = int(qs.get("limit", [10])[0])
                limit = max(1, min(50, limit))
                cfg = read_config()
                subject_kw = qs.get("subject", [cfg.get("subject_keyword", "Welcome to Augment Code")])[0]
                recipient = qs.get("recipient", [""])[0]
                email_filter = _build_filter(subject_kw, recipient)
                items = SDK.query(limit=limit, email_filter=email_filter)
                payload = json.dumps({"items": _format_items(items, limit)}).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
            except ValueError as exc:
                self._send(400, json.dumps({"error": str(exc)}).encode("utf-8"), "application/json; charset=utf-8")
            except Exception as exc:
                self._send(500, json.dumps({"error": str(exc)}).encode("utf-8"), "application/json; charset=utf-8")
            return

        if path == "/api/stream":
            try:
                qs = urllib.parse.parse_qs(parsed.query or "")
                limit = int(qs.get("limit", [10])[0])
                limit = max(1, min(50, limit))
                cfg = read_config()
                subject_kw = qs.get("subject", [cfg.get("subject_keyword", "Welcome to Augment Code")])[0]
                recipient = qs.get("recipient", [""])[0]
                email_filter = _build_filter(subject_kw, recipient)

                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return

                event_queue, release = SDK.event_queue(email_filter=email_filter)
                try:
                    snapshot = _format_items(SDK.query(limit=limit, email_filter=email_filter), limit)
                    self._write_sse_event(snapshot)
                    while True:
                        try:
                            event_queue.get(timeout=SDK.poll_interval)
                        except queue.Empty:
                            try:
                                self.wfile.write(b": keep-alive\n\n")
                                self.wfile.flush()
                            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                                break
                            continue
                        snapshot = _format_items(SDK.query(limit=limit, email_filter=email_filter), limit)
                        try:
                            self._write_sse_event(snapshot)
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            break
                finally:
                    release()
            except ValueError as exc:
                self._send(400, json.dumps({"error": str(exc)}).encode("utf-8"), "application/json; charset=utf-8")
            except Exception:
                pass
            return

        self._send(404, b"Not Found")


class QuietServer(ThreadingHTTPServer if ThreadingHTTPServer else HTTPServer):
    def handle_error(self, request, client_address):
        etype, exc, tb = sys.exc_info()
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        return super().handle_error(request, client_address)


def run_server(host="127.0.0.1", port=8765):
    httpd = QuietServer((host, port), Handler)
    print(f"Server running at http://{host}:{port}")
    httpd.serve_forever()


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8765"))
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    run_server(host, port)
