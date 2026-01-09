"""实时监听新邮件示例"""
from email_reader_pkg import EmailReaderSDK
import time

def on_new_email(email):
    print(f"\n[新邮件] {email['subject']}")
    print(f"发件人: {email['from']}")
    if email['codes']:
        print(f"验证码: {email['codes']}")

# 创建SDK实例（自动启动IMAP IDLE监听）
sdk = EmailReaderSDK(config={
    "email": "your_email@qq.com",
    "app_password": "your_app_password",
    "imap_host": "imap.qq.com",
    "imap_port": 993
})

# 订阅新邮件通知
handle = sdk.subscribe(on_new_email)

print("正在监听新邮件... (Ctrl+C 退出)")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    sdk.unsubscribe(handle)
    print("\n已停止监听")
