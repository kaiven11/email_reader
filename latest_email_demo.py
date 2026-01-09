"""实时邮件展示 - 单条最新邮件"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from http.server import HTTPServer, BaseHTTPRequestHandler
import json, urllib.parse, secrets
from email_reader_pkg import EmailReaderSDK

EMAIL_CONFIG = {
    "email": "your_email@qq.com",
    "app_password": "your_app_password_here",
    "imap_host": "imap.qq.com",
    "imap_port": 993
}
PORT = 8080

SDK = EmailReaderSDK(config=EMAIL_CONFIG)
active_tokens = {}
user_emails = {}  # 存储用户查询的邮箱

HTML = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>📬 实时邮件</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px}
.container{max-width:600px;width:100%}
.card{background:rgba(255,255,255,.95);border-radius:20px;padding:40px;box-shadow:0 20px 60px rgba(0,0,0,.3);backdrop-filter:blur(10px)}
.logo{text-align:center;font-size:48px;margin-bottom:10px}
h1{text-align:center;color:#333;font-size:28px;margin-bottom:10px}
.subtitle{text-align:center;color:#6b7280;font-size:14px;margin-bottom:30px}
.input-group{position:relative;margin-bottom:20px}
.input-group input{width:100%;padding:16px 20px;border:2px solid #e5e7eb;border-radius:12px;font-size:16px;transition:all .3s}
.input-group input:focus{outline:none;border-color:#667eea;box-shadow:0 0 0 4px rgba(102,126,234,.1)}
.btn{width:100%;padding:16px;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:#fff;border:none;border-radius:12px;font-size:16px;font-weight:600;cursor:pointer;transition:all .3s}
.btn:hover{transform:translateY(-2px);box-shadow:0 8px 20px rgba(102,126,234,.4)}
.btn:active{transform:translateY(0)}
.error{color:#ef4444;font-size:14px;margin-top:10px;text-align:center;display:none}
.email-card{margin-top:30px;padding:24px;background:linear-gradient(135deg,#f5f7fa 0%,#c3cfe2 100%);border-radius:16px;animation:slideIn .5s ease-out;display:none}
@keyframes slideIn{from{opacity:0;transform:translateY(20px)}to{opacity:1;transform:translateY(0)}}
.email-subject{font-size:20px;font-weight:700;color:#1f2937;margin-bottom:12px;line-height:1.4}
.email-meta{color:#6b7280;font-size:14px;margin-bottom:8px;display:flex;align-items:center;gap:8px}
.email-codes{background:linear-gradient(135deg,#fef3c7 0%,#fde68a 100%);padding:16px 20px;border-radius:12px;margin-top:16px;border:3px solid #fbbf24;box-shadow:0 4px 12px rgba(251,191,36,.3)}
.code{font-family:'Courier New',monospace;font-size:32px;font-weight:700;color:#92400e;letter-spacing:4px;text-align:center;display:block;text-shadow:1px 1px 2px rgba(146,64,14,.2)}
.email-body{margin-top:12px;padding:16px;background:rgba(255,255,255,.6);border-radius:10px;line-height:1.6;color:#374151;font-size:14px;max-height:0;overflow:hidden;transition:max-height .3s ease;white-space:pre-wrap;word-wrap:break-word}
.email-body.expanded{max-height:2000px;overflow-y:auto}
.expand-btn{margin-top:12px;padding:8px 16px;background:rgba(102,126,234,.1);color:#667eea;border:none;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer;transition:all .3s;width:100%}
.expand-btn:hover{background:rgba(102,126,234,.2)}
.status{text-align:center;color:#6b7280;font-size:14px;margin-top:15px;display:flex;align-items:center;justify-content:center;gap:8px}
.pulse{width:8px;height:8px;border-radius:50%;background:#10b981;animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
.hidden{display:none}
.logout{text-align:center;margin-top:20px}
.logout button{background:none;border:none;color:#6b7280;font-size:14px;cursor:pointer;text-decoration:underline}
.logout button:hover{color:#374151}
.no-email{text-align:center;padding:40px;color:#6b7280;font-size:16px}
</style>
</head><body>
<div class="container">
<div class="card">
<div class="logo">📬</div>
<h1>实时邮件监控</h1>
<div class="subtitle">输入邮箱地址查看发送给该邮箱的最新邮件</div>
<div id="loginForm">
<div class="input-group">
<input type="email" id="emailInput" placeholder="请输入要查询的邮箱地址" autocomplete="email">
</div>
<button class="btn" onclick="login()">开始监控</button>
<div id="error" class="error">请输入有效的邮箱地址</div>
</div>
<div id="emailContent" class="hidden">
<div class="email-card" id="emailCard">
<div class="email-subject" id="subject">-</div>
<div class="email-meta">📤 <span id="from">-</span></div>
<div class="email-meta">📅 <span id="date">-</span></div>
<div id="codesBox" class="email-codes hidden">
🔐 验证码: <div class="code" id="codes">-</div>
</div>
<div class="email-body" id="body"></div>
<button class="expand-btn" id="expandBtn" onclick="toggleBody()">展开邮件内容</button>
</div>
<div id="noEmail" class="no-email hidden">📭 暂无发送给该邮箱的邮件</div>
<div class="status"><span class="pulse"></span><span id="status">实时监控中...</span></div>
<div class="logout"><button onclick="logout()">退出登录</button></div>
</div>
</div>
</div>
<script>
let token='';
let interval=null;
let lastEmailId='';

function toggleBody(){
const body=document.getElementById('body');
const btn=document.getElementById('expandBtn');
if(body.classList.contains('expanded')){
body.classList.remove('expanded');
btn.textContent='展开邮件内容';
}else{
body.classList.add('expanded');
btn.textContent='收起邮件内容';
}
}

function login(){
const email=document.getElementById('emailInput').value.trim();
if(!email||!email.includes('@')){document.getElementById('error').style.display='block';return}
fetch('/api/auth',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email})})
.then(r=>r.json()).then(data=>{
if(data.success){
token=data.token;
document.getElementById('loginForm').classList.add('hidden');
document.getElementById('emailContent').classList.remove('hidden');
loadLatest();
interval=setInterval(loadLatest,500);
}else{
document.getElementById('error').style.display='block';
}
}).catch(()=>document.getElementById('error').style.display='block');
}

function loadLatest(){
if(!token)return;
fetch('/api/latest?token='+token)
.then(r=>r.json()).then(data=>{
if(data.email){
const e=data.email;
document.getElementById('noEmail').classList.add('hidden');
document.getElementById('emailCard').style.display='block';
if(e.id!==lastEmailId){
lastEmailId=e.id;
document.getElementById('emailCard').style.animation='none';
setTimeout(()=>{document.getElementById('emailCard').style.animation='slideIn .5s ease-out'},10);
document.getElementById('body').classList.remove('expanded');
document.getElementById('expandBtn').textContent='展开邮件内容';
}
document.getElementById('subject').textContent=e.subject;
document.getElementById('from').textContent=e.from;
document.getElementById('date').textContent=e.date;
const body=e.body||'无邮件内容';
const bodyEl=document.getElementById('body');
if(body.includes('<')){bodyEl.innerHTML=body.replace(/<script[\\s\\S]*?<\\/script>/gi,'');}
else{bodyEl.innerHTML=body.replace(/\\n/g,'<br>').replace(/\\s\\s/g,'&nbsp;&nbsp;');}
if(e.codes&&e.codes.length>0){
document.getElementById('codes').textContent=e.codes.join(' ');
document.getElementById('codesBox').classList.remove('hidden');
}else{
document.getElementById('codesBox').classList.add('hidden');
}
document.getElementById('status').textContent='实时监控中 · 最后更新: '+new Date().toLocaleTimeString();
}else{
document.getElementById('emailCard').style.display='none';
document.getElementById('noEmail').classList.remove('hidden');
document.getElementById('status').textContent='暂无邮件 · '+new Date().toLocaleTimeString();
}
}).catch(()=>document.getElementById('status').textContent='连接失败');
}

function logout(){
if(interval)clearInterval(interval);
token='';
lastEmailId='';
document.getElementById('loginForm').classList.remove('hidden');
document.getElementById('emailContent').classList.add('hidden');
document.getElementById('emailInput').value='';
document.getElementById('error').style.display='none';
}

document.getElementById('emailInput').addEventListener('keypress',e=>{
if(e.key==='Enter')login();
});
</script>
</body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass

    def do_POST(self):
        if self.path == "/api/auth":
            content_length = int(self.headers['Content-Length'])
            body = self.rfile.read(content_length)
            data = json.loads(body.decode('utf-8'))
            email = data.get('email', '').strip().lower()

            if email and '@' in email:
                token = secrets.token_urlsafe(32)
                active_tokens[token] = email
                user_emails[token] = email  # 存储用户要查询的邮箱
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"success": True, "token": token}).encode('utf-8'))
            else:
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"success": False}).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/" or parsed.path == "/index.html":
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(HTML.encode('utf-8'))

        elif parsed.path == "/api/latest":
            params = urllib.parse.parse_qs(parsed.query)
            token = params.get('token', [''])[0]

            if token not in active_tokens:
                self.send_response(401)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Unauthorized"}).encode('utf-8'))
                return

            # 获取用户要查询的邮箱
            target_email = user_emails.get(token, '')

            # 从所有邮件中查找发送给该邮箱的邮件
            from email_reader_pkg import EmailFilter, FilterRule
            email_filter = EmailFilter(mode="OR", rules=[
                FilterRule(field="to", regex=target_email),
                FilterRule(field="recipients", regex=target_email)
            ])

            emails = SDK.query(limit=50, email_filter=email_filter)
            if emails:
                e = emails[0]
                result = {
                    "email": {
                        "id": e.get('message_id', ''),
                        "subject": e['subject'],
                        "from": e['from'],
                        "date": e['date'],
                        "codes": e['codes'],
                        "body": e.get('body', '')  # 返回完整内容
                    }
                }
            else:
                result = {"email": None}

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps(result, ensure_ascii=False).encode('utf-8'))

        else:
            self.send_response(404)
            self.end_headers()

if __name__ == "__main__":
    print("=" * 60)
    print(f"🚀 实时邮件监控服务")
    print(f"📡 访问: http://localhost:{PORT}")
    print("=" * 60)
    server = HTTPServer(('0.0.0.0', PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n关闭服务...")
        SDK.shutdown()
        server.shutdown()
