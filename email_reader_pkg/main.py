import argparse
import imaplib
import email
import json
import os
import re
from email.header import decode_header
from email.utils import getaddresses


def _dh(value: str) -> str:
    if value is None:
        return ""
    parts = decode_header(value)
    out = ""
    for text, enc in parts:
        if isinstance(text, bytes):
            for enc_try in ([enc] if enc else []) + ["utf-8", "gb18030", "latin1"]:
                try:
                    out += text.decode(enc_try)
                    break
                except Exception:
                    continue
            else:
                out += text.decode(errors="ignore")
        else:
            out += text
    return out


def _normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def extract_text_from_message(msg: email.message.Message) -> str:
    # Prefer text/plain; fallback to stripped text/html
    if msg.is_multipart():
        text_plain = []
        text_html = []
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition", "")).lower()
            if "attachment" in disp:
                continue
            try:
                payload = part.get_payload(decode=True)
            except Exception:
                payload = None
            charset = part.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="ignore") if isinstance(payload, (bytes, bytearray)) else str(payload)
            except Exception:
                decoded = payload.decode("utf-8", errors="ignore") if isinstance(payload, (bytes, bytearray)) else str(payload)
            if ctype == "text/plain" and decoded:
                text_plain.append(decoded)
            elif ctype == "text/html" and decoded:
                # very naive tag strip
                stripped = re.sub(r"<[^>]+>", " ", decoded)
                text_html.append(re.sub(r"\s+", " ", stripped))
        if text_plain:
            return "\n".join(text_plain).strip()
        if text_html:
            return "\n".join(text_html).strip()
        return ""
    else:
        try:
            payload = msg.get_payload(decode=True)
        except Exception:
            payload = None
        charset = msg.get_content_charset() or "utf-8"
        try:
            decoded = payload.decode(charset, errors="ignore") if isinstance(payload, (bytes, bytearray)) else str(payload)
        except Exception:
            decoded = payload.decode("utf-8", errors="ignore") if isinstance(payload, (bytes, bytearray)) else str(payload)
        if msg.get_content_type() == "text/html":
            decoded = re.sub(r"<[^>]+>", " ", decoded)
            decoded = re.sub(r"\s+", " ", decoded)
        return decoded.strip()


def extract_verification_codes(text: str):
    if not text:
        return []
    # Common 6-digit code pattern
    codes = re.findall(r"(?<!\d)(\d{6})(?!\d)", text)
    # Deduplicate, preserve order
    seen = set()
    result = []
    for c in codes:
        if c not in seen:
            seen.add(c)
            result.append(c)
    return result


def read_config():
    cfg_path = os.path.join(os.path.dirname(__file__), "config.json")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    # Env override (optional)
    cfg["email"] = os.getenv("QQ_EMAIL", cfg.get("email"))
    cfg["app_password"] = os.getenv("QQ_EMAIL_APP_PASSWORD", cfg.get("app_password"))
    return cfg


def get_emails_data(limit: int, subject_keyword: str):
    cfg = read_config()
    host = cfg.get("imap_host", "imap.qq.com")
    port = int(cfg.get("imap_port", 993))
    user = cfg.get("email")
    pwd = cfg.get("app_password")

    if not user or not pwd:
        raise RuntimeError("缺少邮箱账号或授权码，请在 config.json 中配置或通过环境变量 QQ_EMAIL/QQ_EMAIL_APP_PASSWORD 提供。")

    norm_keyword = _normalize_ws(subject_keyword or "")

    with imaplib.IMAP4_SSL(host, port) as imap:
        imap.login(user, pwd)
        imap.select("INBOX")
        status, data = imap.search(None, "ALL")
        if status != "OK":
            raise RuntimeError("IMAP 搜索失败")
        ids = data[0].split()
        if not ids:
            return []
        # 仅取最新的 N 封以提升性能
        ids = ids[-limit:]

        matches = []
        for eid in reversed(ids):  # 从新到旧
            _, msg_data = imap.fetch(eid, "(RFC822)")
            if not msg_data or not isinstance(msg_data[0], tuple):
                continue
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)

            subject = _dh(msg.get("Subject"))
            subject_norm = _normalize_ws(subject)
            if norm_keyword and norm_keyword not in subject_norm:
                continue

            tos = []
            to_headers = msg.get_all("To", [])
            for name, addr in getaddresses(to_headers):
                tos.append(addr or name)
            to_joined = ", ".join([t for t in tos if t])

            from_header = _dh(msg.get("From"))
            date_header = _dh(msg.get("Date"))
            body = extract_text_from_message(msg)
            codes = extract_verification_codes(body)

            matches.append({
                "subject": subject,
                "to": to_joined,
                "from": from_header,
                "date": date_header,
                "codes": codes,
                "body": body,
            })

        return matches


def fetch_emails(limit: int, subject_keyword: str, show_all: bool):
    matches = get_emails_data(limit=limit, subject_keyword=subject_keyword)
    if not matches:
        print(f"未找到标题包含 '{subject_keyword}' 的邮件，或邮箱为空。")
        return

    def print_one(item, idx=None):
        prefix = f"[{idx}] " if idx is not None else ""
        print(f"{prefix}Subject: {item['subject']}")
        print(f"{prefix}To: {item['to']}")
        print(f"{prefix}From: {item['from']}")
        print(f"{prefix}Date: {item['date']}")
        if item['codes']:
            print(f"{prefix}Verification Codes: {', '.join(item['codes'])}")
        else:
            print(f"{prefix}Verification Codes: <未解析到>")
        body_preview = (item['body'] or '')[:400]
        print(f"{prefix}Body Preview:\n{body_preview}")
        print("-" * 60)

    if show_all:
        for i, it in enumerate(matches, 1):
            print_one(it, i)
    else:
        print_one(matches[0])  # 打印最新一封


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QQ IMAP 邮件读取 - Augment Code 验证码提取")
    parser.add_argument("--limit", type=int, default=30, help="仅检查最近 N 封邮件（默认 30）")
    parser.add_argument("--show-all", action="store_true", help="打印所有匹配邮件（默认仅打印最新一封）")
    args = parser.parse_args()

    cfg = read_config()
    subject_kw = cfg.get("subject_keyword", "Welcome to Augment Code")
    fetch_emails(limit=args.limit, subject_keyword=subject_kw, show_all=args.show_all)

