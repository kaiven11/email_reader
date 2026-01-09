"""基础使用示例"""
from email_reader_pkg import EmailReaderSDK

# 创建SDK实例
sdk = EmailReaderSDK(config={
    "email": "your_email@qq.com",
    "app_password": "your_app_password",
    "imap_host": "imap.qq.com",
    "imap_port": 993
})

# 查询最近10封邮件
emails = sdk.query(limit=10)
for email in emails:
    print(f"主题: {email['subject']}")
    print(f"发件人: {email['from']}")
    print(f"验证码: {email['codes']}")
    print("-" * 50)
