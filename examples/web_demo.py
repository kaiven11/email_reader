"""邮件查询HTTP服务"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from http.server import HTTPServer, BaseHTTPRequestHandler
import json, urllib.parse
from email_reader_pkg import EmailReaderSDK, EmailFilter, FilterRule

SDK = EmailReaderSDK(config={
    "email": "1064187559@qq.com",
    "app_password": "jqwhlmnyhggjbbeb",
    "imap_host": "imap.qq.com",
    "imap_port": 993
}, poll_interval=0.3)

HTML = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>邮件查询</title>
<style>*{margin:0;padding:0;box-sizing:border-box}body{font-family:Arial,sans-serif;background:#f5f5f5;padding:20px}.container{max-width:1200px;margin:0 auto}.header{background:#fff;padding:20px;border-radius:8px;margin-bottom:20px;box-shadow:0 2px 4px rgba(0,0,0,.1)}h1{color:#333;margin-bottom:10px}.controls{display:flex;gap:10px;margin-top:15px}input,button{padding:10px 15px;border:1px solid #ddd;border-radius:4px;font-size:14px}input{flex:1}button{background:#007bff;color:#fff;border:none;cursor:pointer}button:hover{background:#0056b3}.status{margin-top:10px;color:#666;font-size:14px}.email-list{display:grid;gap:15px}.email-card{background:#fff;padding:20px;border-radius:8px;box-shadow:0 2px 4px rgba(0,0,0,.1)}.email-subject{font-size:18px;font-weight:600;color:#333;margin-bottom:10px}.email-meta{color:#666;font-size:14px;margin-bottom:8px}.email-codes{background:#fff3cd;padding:8px 12px;border-radius:4px;display:inline-block;margin-top:8px}.code{font-family:monospace;font-size:20px;font-weight:700;color:#856404}.email-body{color:#666;margin-top:10px;line-height:1.5}.loading{text-align:center;padding:40px;color:#666}</style>
</head><body><div class="container"><div class="header"><h1>📧 邮件查询系统</h1>
<div class="controls"><input type="text" id="searchInput" placeholder="搜索主题关键词...">
<button onclick="searchEmails()">🔍 搜索</button><button onclick="refreshEmails()">🔄 刷新</button></div>
<div class="status" id="status">准备就绪</div></div><div class="email-list" id="emailList">
<div class="loading">正在加载邮件...</div></div></div>
<script>function loadEmails(subject=''){document.getElementById('status').textContent='正在加载...';
const url=subject?`/api/emails?limit=20&subject=${encodeURIComponent(subject)}`:'/api/emails?limit=20';
fetch(url).then(r=>r.json()).then(emails=>{const list=document.getElementById('emailList');
if(emails.length===0){list.innerHTML='<div class="loading">暂无邮件</div>';
document.getElementById('status').textContent='暂无邮件';return}
list.innerHTML=emails.map(email=>`<div class="email-card"><div class="email-subject">${email.subject}</div>
<div class="email-meta">📤 ${email.from}</div><div class="email-meta">📅 ${email.date}</div>
${email.codes.length>0?`<div class="email-codes">🔐 验证码: <span class="code">${email.codes.join(', ')}</span></div>`:''}
${email.body?`<div class="email-body">${email.body}</div>`:''}</div>`).join('');
document.getElementById('status').textContent=`共 ${emails.length} 封邮件`}).catch(err=>{
document.getElementById('emailList').innerHTML='<div class="loading">加载失败</div>';
document.getElementById('status').textContent='加载失败'})}
function searchEmails(){const keyword=document.getElementById('searchInput').value;loadEmails(keyword)}
function refreshEmails(){document.getElementById('status').textContent='正在刷新...';
fetch('/api/refresh').then(r=>r.json()).then(data=>{
document.getElementById('status').textContent=`已刷新 ${data.count} 封邮件`;setTimeout(()=>loadEmails(),500)})}
loadEmails();setInterval(()=>loadEmails(),500)</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/" or parsed.path == "/index.html":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(HTML.encode('utf-8'))

        elif parsed.path == "/api/emails":
            params = urllib.parse.parse_qs(parsed.query)
            limit = int(params.get('limit', ['10'])[0])
            subject = params.get('subject', [''])[0]

            if subject:
                email_filter = EmailFilter(mode="AND", rules=[FilterRule(field="subject", regex=subject)])
                emails = SDK.query(limit=limit, email_filter=email_filter)
            else:
                emails = SDK.query(limit=limit)

            result = [{"subject": e['subject'], "from": e['from'], "date": e['date'],
                      "codes": e['codes'], "body": e['body'][:200] if e['body'] else ""} for e in emails]

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps(result, ensure_ascii=False).encode('utf-8'))

        elif parsed.path == "/api/refresh":
            emails = SDK.fetch_now(limit=10)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"count": len(emails)}, ensure_ascii=False).encode('utf-8'))

        else:
            self.send_response(404)
            self.end_headers()

if __name__ == "__main__":
    PORT = 8080
    print("=" * 60)
    print(f"邮件查询服务: http://localhost:{PORT}")
    print("=" * 60)
    server = HTTPServer(('0.0.0.0', PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n关闭服务...")
        SDK.shutdown()
        server.shutdown()
