"""
Email Reader SDK - 配置管理
"""
import os
import json
from typing import Dict, Any, Optional


class Config:
    """SDK配置类"""

    def __init__(self, config_dict: Optional[Dict[str, Any]] = None, config_file: Optional[str] = None):
        self._config = {}

        # 优先级：传入字典 > 配置文件 > 环境变量 > 默认值
        self._load_defaults()

        if config_file:
            self._load_from_file(config_file)

        if config_dict:
            self._config.update(config_dict)

        self._load_from_env()

    def _load_defaults(self):
        """加载默认配置"""
        self._config = {
            "imap_host": "imap.qq.com",
            "imap_port": 993,
            "email": None,
            "app_password": None,
            "fetch_limit": 50,
            "poll_interval": 0.3,
            "cache_size": 200,
            "backoff_min": 0.5,
            "backoff_max": 5.0,
        }

    def _load_from_file(self, config_file: str):
        """从文件加载配置"""
        if os.path.exists(config_file):
            with open(config_file, "r", encoding="utf-8") as f:
                file_config = json.load(f)
                self._config.update(file_config)

    def _load_from_env(self):
        """从环境变量加载配置"""
        env_mapping = {
            "EMAIL_READER_HOST": "imap_host",
            "EMAIL_READER_PORT": "imap_port",
            "EMAIL_READER_EMAIL": "email",
            "EMAIL_READER_PASSWORD": "app_password",
            "EMAIL_READER_FETCH_LIMIT": "fetch_limit",
            "EMAIL_READER_POLL_INTERVAL": "poll_interval",
        }

        for env_key, config_key in env_mapping.items():
            value = os.getenv(env_key)
            if value:
                if config_key in ["imap_port", "fetch_limit"]:
                    self._config[config_key] = int(value)
                elif config_key == "poll_interval":
                    self._config[config_key] = float(value)
                else:
                    self._config[config_key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置项"""
        return self._config.get(key, default)

    def set(self, key: str, value: Any):
        """设置配置项"""
        self._config[key] = value

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return self._config.copy()
