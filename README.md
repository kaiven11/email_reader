# Email Reader SDK

一个基于 IMAP IDLE 的实时邮件监听 SDK，支持自动提取验证码。

## 特性

- ⚡ **实时监听** - 基于 IMAP IDLE 协议，新邮件 1-2 秒内即可获取
- 🔐 **验证码提取** - 智能识别邮件中的 4-8 位验证码
- 🔍 **邮件过滤** - 支持按主题、发件人等字段过滤
- 🔔 **Webhook 支持** - 可配置 Webhook 推送新邮件通知
- 🔒 **线程安全** - 内置线程安全机制，可在多线程环境使用
- ⚙️ **灵活配置** - 支持配置文件、字典、环境变量

## 安装

```bash
pip install -e .
```

或安装打包后的版本：

```bash
pip install dist/email_reader_sdk-1.0.0-py3-none-any.whl
```

## 快速开始

### 基础用法

```python
from email_reader_pkg import EmailReaderSDK

# 创建 SDK 实例（自动启动 IMAP IDLE 监听）
sdk = EmailReaderSDK(config={
    "email": "your_email@qq.com",
    "app_password": "your_app_password",
    "imap_host": "imap.qq.com",
    "imap_port": 993
})

# 查询最近 10 封邮件
emails = sdk.query(limit=10)
for email in emails:
    print(f"主题: {email['subject']}")
    print(f"发件人: {email['from']}")
    print(f"验证码: {email['codes']}")

# 关闭 SDK
sdk.shutdown()
```

### 实时监听新邮件

```python
def on_new_email(email):
    print(f"新邮件: {email['subject']}")
    if email['codes']:
        print(f"验证码: {email['codes']}")

# 订阅新邮件通知
handle = sdk.subscribe(on_new_email)

# 取消订阅
sdk.unsubscribe(handle)
```

## 高级用法

### 邮件过滤

```python
from email_reader_pkg import EmailFilter, FilterRule

# 过滤包含"验证码"的邮件
email_filter = EmailFilter(mode="AND", rules=[
    FilterRule(field="subject", regex="验证码")
])
emails = sdk.query(limit=10, email_filter=email_filter)

# 过滤特定发件人
email_filter = EmailFilter(mode="AND", rules=[
    FilterRule(field="from", regex="noreply@")
])
emails = sdk.query(limit=10, email_filter=email_filter)
```

### Webhook 推送

```python
# 注册 Webhook
webhook_id = sdk.register_webhook(
    url="https://your-server.com/webhook",
    event="new_email",
    secret="your_secret_key"
)

# 取消 Webhook
sdk.unregister_webhook(webhook_id)
```

## 核心 API

### EmailReaderSDK

**初始化参数：**

- `config` (dict): 邮箱配置
  - `email`: 邮箱地址
  - `app_password`: 应用专用密码
  - `imap_host`: IMAP 服务器地址（默认 `imap.qq.com`）
  - `imap_port`: IMAP 端口（默认 `993`）
- `fetch_limit` (int): 每次获取邮件数量上限（默认 50）
- `cache_size` (int): 缓存邮件数量（默认 200）

**方法：**

- `query(limit, email_filter)` - 从缓存查询邮件
- `fetch_now(limit, email_filter)` - 立即从服务器获取邮件
- `subscribe(callback, email_filter)` - 订阅新邮件通知，返回订阅句柄
- `unsubscribe(handle)` - 取消订阅
- `register_webhook(url, event, secret, email_filter)` - 注册 Webhook，返回 webhook_id
- `unregister_webhook(webhook_id)` - 取消 Webhook
- `shutdown()` - 关闭 SDK

### EmailFilter

邮件过滤器，支持 AND/OR 模式。

```python
EmailFilter(mode="AND", rules=[
    FilterRule(field="subject", regex="验证码"),
    FilterRule(field="from", equals="noreply@example.com")
])
```

### FilterRule

过滤规则，支持精确匹配和正则匹配。

- `field` - 字段名（subject, from, body, codes 等）
- `equals` - 精确匹配
- `regex` - 正则匹配

## 示例代码

查看 `examples/` 目录获取更多示例：

- `basic_usage.py` - 基础用法
- `realtime_monitor.py` - 实时监听
- `filter_emails.py` - 邮件过滤
- `web_demo.py` - Web 界面演示

## QQ 邮箱配置

1. 登录 QQ 邮箱
2. 设置 → 账户 → POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV服务
3. 开启 IMAP/SMTP 服务
4. 生成授权码（应用专用密码）
5. 使用授权码作为 `app_password`

## 技术原理

本 SDK 使用 **IMAP IDLE** 协议实现实时邮件监听：

- 服务器有新邮件时会主动推送 EXISTS 通知
- 无需频繁轮询，降低服务器负载
- 响应延迟 < 2 秒，接近实时

## 性能指标

- **实时监听延迟**: 1-2 秒
- **缓存查询**: < 10ms
- **内存占用**: ~10MB（缓存 200 封邮件）

## 许可证

MIT License
