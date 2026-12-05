# v0.2.0 增量更新说明

先切换 develop 并拉取最新代码。将压缩包内部目录合并到仓库根目录，
不要删除 .git，不要覆盖已有 README、requirements.txt 或 .gitignore。
若 common 下同名文件已有实现，先比较并保留必要的兼容接口。
将原始三份 TXT 放入 data/raw（确认 git 忽略规则有效）。
Python 3.11 建议环境；公共模块仅使用标准库，审计脚本另需 pandas。

```cmd
python -m pip install pandas
python -m unittest discover -s tests -p test_v02.py -v
python -m scripts.audit_v02
git status --short
```

本版本是公共基础，不包含完整 GUI、实际 MQTT 网络客户端或最终预测模型。
旧数据库若已存在，需另行检查 schema 兼容性，不自动迁移。
