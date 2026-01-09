import email as pyemail
import hashlib
import hmac
import imaplib
import json
import queue
import re
import socket
import threading
import time
import urllib.request
import uuid
from collections import deque
from dataclasses import dataclass, field
from email.message import Message
from email.utils import getaddresses
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

try:
    from .main import extract_text_from_message, extract_verification_codes, _dh
except ImportError:
    from main import extract_text_from_message, extract_verification_codes, _dh

try:
    from .config import Config
except ImportError:
    try:
        from config import Config
    except ImportError:
        Config = None

__all__ = ["EmailReaderSDK", "EmailFilter", "FilterRule", "WebhookRegistry"]


@dataclass(frozen=True)
class FilterRule:
    field: str
    equals: Optional[str] = None
    regex: Optional[str] = None

    def matches(self, candidate: Dict[str, Any]) -> bool:
        raw_value = candidate.get(self.field, "")
        if isinstance(raw_value, (list, tuple, set)):
            values = [str(v or "").strip() for v in raw_value]
        else:
            values = [str(raw_value or "").strip()]
        haystack = " ".join(values)
        if self.equals is not None:
            target = self.equals.strip().lower()
            if target and all(target != v.lower() for v in values):
                return False
        if self.regex:
            return re.search(self.regex, haystack, re.IGNORECASE) is not None
        return True


@dataclass
class EmailFilter:
    mode: str = "AND"
    rules: List[FilterRule] = field(default_factory=list)

    def matches(self, candidate: Dict[str, Any]) -> bool:
        if not self.rules:
            return True
        results = [rule.matches(candidate) for rule in self.rules]
        if self.mode.upper() == "OR":
            return any(results)
        return all(results)


@dataclass
class WebhookRegistration:
    url: str
    event: str
    secret: str
    email_filter: Optional[EmailFilter] = None
    max_attempts: int = 3
    timeout: float = 5.0
    backoff: float = 1.0
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


class WebhookRegistry:
    def __init__(self):
        self._hooks: Dict[str, List[WebhookRegistration]] = {}
        self._lock = threading.Lock()

    def register(self, url: str, event: str, secret: str, email_filter: Optional[EmailFilter] = None, **kwargs: Any) -> str:
        registration = WebhookRegistration(
            url=url, event=event, secret=secret, email_filter=email_filter,
            max_attempts=int(kwargs.get("max_attempts", 3)),
            timeout=float(kwargs.get("timeout", 5.0)),
            backoff=float(kwargs.get("backoff", 1.0)),
        )
        with self._lock:
            self._hooks.setdefault(event, []).append(registration)
        return registration.id

    def unregister(self, registration_id: str) -> None:
        with self._lock:
            for event, regs in list(self._hooks.items()):
                self._hooks[event] = [r for r in regs if r.id != registration_id]
                if not self._hooks[event]:
                    self._hooks.pop(event, None)

    def dispatch(self, event: str, payload: Dict[str, Any]) -> None:
        with self._lock:
            registrations = list(self._hooks.get(event, []))
        for registration in registrations:
            if registration.email_filter and not registration.email_filter.matches(payload):
                continue
            self._deliver(registration, payload)

    def _deliver(self, registration: WebhookRegistration, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        secret = registration.secret.encode("utf-8")
        signature = hmac.new(secret, body, hashlib.sha256).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "X-EmailReader-Event": registration.event,
            "X-EmailReader-Signature": signature,
        }
        for attempt in range(1, registration.max_attempts + 1):
            try:
                req = urllib.request.Request(registration.url, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=registration.timeout):
                    return
            except Exception:
                time.sleep(registration.backoff * attempt)


class EmailReaderSDK:
    EVENT_NEW_EMAIL = "email.received"

    def __init__(self, config=None, fetch_limit: int = 50, poll_interval: float = 0.3, cache_size: int = 200, backoff: Tuple[float, float] = (0.5, 5.0)):
        # 支持Config对象或字典
        if config is None:
            config = {}
        elif Config and isinstance(config, Config):
            config = config.to_dict()
        elif not isinstance(config, dict):
            raise TypeError("config must be Config object or dict")

        self.config = config
        self.fetch_limit = max(1, fetch_limit)
        self.poll_interval = max(0.2, float(poll_interval))
        self._cache: Deque[Dict[str, Any]] = deque(maxlen=max(10, cache_size))
        self._lock = threading.Lock()
        self._subscribers: Dict[str, Tuple[Callable[[Dict[str, Any]], None], Optional[EmailFilter]]] = {}
        self._sub_lock = threading.Lock()
        self._webhooks = WebhookRegistry()
        self._running = threading.Event()
        self._running.set()
        self._imap = None
        self._last_uid = 0
        self._backoff = (max(0.2, backoff[0]), max(backoff[0], backoff[1]))
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="EmailPoller")
        self._thread.start()

    def query(self, limit: int = 10, email_filter: Optional[EmailFilter] = None) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._cache)
        if email_filter:
            items = [item for item in items if email_filter.matches(item)]
        return items[:max(1, int(limit))]

    def fetch_now(self, limit: int = 10, email_filter: Optional[EmailFilter] = None) -> List[Dict[str, Any]]:
        """立即同步获取邮件，不依赖缓存"""
        try:
            new_messages = self._fetch_new_messages()
            if new_messages:
                self._ingest(new_messages)
        except Exception:
            pass
        return self.query(limit=limit, email_filter=email_filter)

    def subscribe(self, callback: Callable[[Dict[str, Any]], None], email_filter: Optional[EmailFilter] = None) -> str:
        handle = uuid.uuid4().hex
        with self._sub_lock:
            self._subscribers[handle] = (callback, email_filter)
        return handle

    def unsubscribe(self, handle: str) -> None:
        with self._sub_lock:
            self._subscribers.pop(handle, None)

    def event_queue(self, email_filter: Optional[EmailFilter] = None):
        event_q: queue.Queue = queue.Queue()
        def _push(message: Dict[str, Any]) -> None:
            event_q.put(message)
        handle = self.subscribe(_push, email_filter=email_filter)
        def _release() -> None:
            self.unsubscribe(handle)
        return event_q, _release

    def register_webhook(self, url: str, secret: str, event: str = EVENT_NEW_EMAIL, email_filter: Optional[EmailFilter] = None, **kwargs: Any) -> str:
        return self._webhooks.register(url=url, event=event, secret=secret, email_filter=email_filter, **kwargs)

    def unregister_webhook(self, webhook_id: str) -> None:
        self._webhooks.unregister(webhook_id)

    def shutdown(self) -> None:
        self._running.clear()
        self._safe_disconnect()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _poll_loop(self) -> None:
        idle_timeout = int(self.config.get("idle_timeout", 29 * 60))
        max_wait = 5  # 改为5秒，更快响应
        backoff = self._backoff[0]

        while self._running.is_set():
            try:
                if not self._imap:
                    self._connect()
                    self._imap.select("INBOX")
                    try:
                        initial = self._fetch_new_messages()
                        if initial:
                            self._ingest(initial)
                    except Exception:
                        pass
                    backoff = self._backoff[0]

                imap = self._imap
                if not imap:
                    continue

                idle_tag = None
                got_activity = False
                sock = getattr(imap, "sock", None)
                previous_timeout = sock.gettimeout() if sock else None

                try:
                    idle_tag = imap._new_tag()
                    imap.send(f"{idle_tag} IDLE\r\n".encode("ascii"))
                    resp = imap._get_line()
                    if not resp.startswith(b"+"):
                        raise imaplib.IMAP4.error("IDLE command rejected")

                    idle_started = time.monotonic()
                    while self._running.is_set():
                        remaining = idle_timeout - (time.monotonic() - idle_started)
                        if remaining <= 0:
                            break
                        if sock:
                            sock.settimeout(min(max_wait, remaining) + 1.0)
                        try:
                            line = imap._get_line()
                        except socket.timeout:
                            break
                        if not line:
                            continue
                        upper_line = line.upper()
                        if b"EXISTS" in upper_line or b"EXPUNGE" in upper_line:
                            got_activity = True
                            break
                finally:
                    if sock:
                        sock.settimeout(previous_timeout)
                    if idle_tag:
                        try:
                            imap.send(b"DONE\r\n")
                            imap._get_tagged_response(idle_tag)
                        except Exception:
                            self._safe_disconnect()
                            raise

                if got_activity:
                    new_messages = self._fetch_new_messages()
                    if new_messages:
                        self._ingest(new_messages)
                        backoff = self._backoff[0]
                else:
                    continue

            except (imaplib.IMAP4.abort, imaplib.IMAP4.error, OSError, ConnectionResetError, EOFError):
                self._safe_disconnect()
                if not self._running.is_set():
                    break
                time.sleep(backoff)
                backoff = min(self._backoff[1], backoff * 2)
            except Exception:
                self._safe_disconnect()
                if not self._running.is_set():
                    break
                time.sleep(backoff)
                backoff = min(self._backoff[1], backoff * 2)

    def _connect(self) -> None:
        host = self.config.get("imap_host", "imap.qq.com")
        port = int(self.config.get("imap_port", 993))
        user = self.config.get("email")
        password = self.config.get("app_password")
        if not user or not password:
            raise RuntimeError("邮箱配置缺失")
        imap = imaplib.IMAP4_SSL(host, port)
        imap.login(user, password)
        self._imap = imap

    def _safe_disconnect(self) -> None:
        try:
            if self._imap:
                self._imap.logout()
        except Exception:
            pass
        self._imap = None

    def _fetch_new_messages(self) -> List[Dict[str, Any]]:
        if not self._imap:
            self._connect()
        imap = self._imap
        imap.select("INBOX")
        typ, data = imap.uid("SEARCH", None, "ALL")
        if typ != "OK" or not data or not data[0]:
            return []
        try:
            uids = [int(x) for x in data[0].split()]
        except Exception:
            return []
        if not uids:
            return []
        newest_uid = max(uids)
        if self._last_uid <= 0:
            target_uids = uids[-self.fetch_limit:]
        else:
            target_uids = [uid for uid in uids if uid > self._last_uid]
            if len(target_uids) > self.fetch_limit:
                target_uids = target_uids[-self.fetch_limit:]
        messages: List[Dict[str, Any]] = []
        for uid in reversed(target_uids):
            try:
                typ, msg_data = imap.uid("FETCH", str(uid), "(RFC822)")
                if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                raw = msg_data[0][1]
                msg = pyemail.message_from_bytes(raw)
                messages.append(self._parse_message(msg))
            except Exception:
                continue
        if messages:
            self._last_uid = newest_uid
        return messages

    def _parse_message(self, msg: Message) -> Dict[str, Any]:
        subject = _dh(msg.get("Subject"))
        to_headers = msg.get_all("To", [])
        cc_headers = msg.get_all("Cc", [])
        extra_headers = []
        for header in ("Delivered-To", "X-Original-To", "Envelope-To"):
            extra_headers.extend(msg.get_all(header, []))
        recipients = []
        for name, addr in getaddresses(to_headers + cc_headers + extra_headers):
            if addr:
                recipients.append(addr.strip().lower())
        recipients = sorted(set([r for r in recipients if r]))
        to_text = ", ".join([addr or name for name, addr in getaddresses(to_headers + cc_headers)])
        from_header = _dh(msg.get("From"))
        date_header = _dh(msg.get("Date"))
        body = extract_text_from_message(msg)
        codes = extract_verification_codes(body)
        return {
            "subject": subject,
            "to": to_text,
            "from": from_header,
            "date": date_header,
            "codes": codes,
            "body": body,
            "recipients": recipients,
        }

    def _ingest(self, messages: List[Dict[str, Any]]) -> None:
        if not messages:
            return
        with self._lock:
            for item in reversed(messages):
                self._cache.appendleft(item)
        self._notify_subscribers(messages)
        for message in messages:
            self._webhooks.dispatch(self.EVENT_NEW_EMAIL, message)

    def _notify_subscribers(self, messages: List[Dict[str, Any]]) -> None:
        with self._sub_lock:
            subscribers = list(self._subscribers.values())
        for callback, email_filter in subscribers:
            for message in messages:
                if email_filter and not email_filter.matches(message):
                    continue
                try:
                    callback(message)
                except Exception:
                    continue
