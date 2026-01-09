"""Email Reader SDK - 可复用的邮件读取组件"""

from .sdk import EmailReaderSDK, EmailFilter, FilterRule, WebhookRegistry
from .config import Config

__version__ = "1.0.0"
__all__ = ["EmailReaderSDK", "EmailFilter", "FilterRule", "WebhookRegistry", "Config"]
