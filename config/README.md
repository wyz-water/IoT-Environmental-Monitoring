# 配置文件说明

| 文件 | 用途 |
|---|---|
| `app_v10.example.json` | 现行启动器设置结构的参考示例 |
| `config.example.json` | v0.1 初期配置设计，保留历史字段，不是可加载的现行配置 |

现行启动器通过 `release_v10/settings.py` 读取应用根目录的
`runtime/app_v10.json`。启动器「保存配置」生成该文件；
不自动读取 `config/` 中的示例，也不保存密码。

默认工作目录为应用根目录，数据库为该工作目录下的
`runtime/observations.db`。`data_dir` 相对于应用根解析。
历史示例中的 `database_path`、`broker_host`、`qos` 等字段
不属于现行 Settings 格式；不要将旧示例直接复制为运行配置。
独立 CLI 使用各自的命令行参数，直接打开三个 GUI 需要在界面填写连接信息。

详见 [操作手册](../docs/release_v10.md)。
