"""邮件过滤示例"""
from email_reader_pkg import EmailReaderSDK, EmailFilter, FilterRule

sdk = EmailReaderSDK(config={
    "email": "your_email@qq.com",
    "app_password": "your_app_password",
    "imap_host": "imap.qq.com",
    "imap_port": 993
})

# 过滤包含"验证码"的邮件
filter1 = EmailFilter(mode="AND", rules=[
    FilterRule(field="subject", regex="验证码")
])
emails = sdk.query(limit=10, email_filter=filter1)
print(f"找到 {len(emails)} 封验证码邮件")

# 过滤特定发件人
filter2 = EmailFilter(mode="AND", rules=[
    FilterRule(field="from", regex="noreply@")
])
emails = sdk.query(limit=10, email_filter=filter2)
print(f"找到 {len(emails)} 封系统邮件")
