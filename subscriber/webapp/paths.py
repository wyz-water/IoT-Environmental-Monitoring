"""项目内路径常量。

本模块作为 ``subscriber.webapp`` 的子包被导入时，``PACKAGE_ROOT`` 指向
``subscriber/webapp``，因此可以同时兼容 ``python -m subscriber.webapp`` 与
任意工作目录下的启动方式。
"""

from __future__ import annotations

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
WEB_ROOT = PACKAGE_ROOT / "web"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data" / "sample" / "mqtt_v03"
