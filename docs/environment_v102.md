# 构建环境与依赖复现

## 1. 已知验收环境

2026-12-07 的 v1.0.1 Windows 构建日志提供了以下可核验信息：

| 项目 | 已知值 |
|---|---|
| 平台 | Windows x64（日志标识 Windows-10-10.0.26300-SP0） |
| Python | 3.11.6 |
| PyInstaller | 6.22.3 |
| PyInstaller contrib hooks | 2026.10 |
| pip check | No broken requirements found |
| 发布 | BUILD_OK |
| 四 EXE 专项测试 | 据用户反馈全部通过 |

完整安装包版本列表未随早期源码归档提供，不能由兼容范围推断精确版本。
`requirements.txt` 是现行源码树的兼容范围清单，不是依赖锁文件。第三方包只保留：
paho-mqtt、**PySide6-Essentials**、NumPy、pandas、Matplotlib 和发布工具 PyInstaller。
PySide6-Essentials 是 Qt 官方精简分发，提供项目实际使用的 QtCore、QtGui、
QtWidgets；不再安装带 Addons、WebEngine、Pdf 的完整 PySide6 元包。
本轮实测 Qt 相关下载由约 257 MB 降至 82 MB，总大体积 wheel 下载减少约 212 MB；
重建后的项目 `.venv` 约 429 MB，`pip check` 通过且现行 GUI/分析回归全部通过。

仓库瘦身后，SciPy 随 v0.6 诊断包删除，pyqtgraph、statsmodels、scikit-learn
没有调用方也不再声明。旧 `requirements-v07.txt`、早期
`config/config.example.json` 已清理；当前参考为 `config/app_v10.example.json`，
实际配置由启动器保存到 `runtime/app_v10.json`。删除清单和替代入口见
[维护与瘦身记录](maintenance.md)。

## 2. 保存实际构建环境

Windows CMD，激活已验证的 `.venv`，在仓库根执行：

```cmd
if not exist runtime mkdir runtime
python --version
python -m pip check
python -m pip freeze > runtime\requirements-v102-local.txt
python -m PyInstaller --version
git rev-parse HEAD
git status --short
```

`pip freeze` 输出是本机安装快照，不保证跨平台可解，也可能含本地路径、
直接 URL 或私有依赖地址。先审查脱敏；不直接提交整个 runtime 目录或
未经审查的依赖清单。应在完成新版构建及实机测试后保存对应的最终快照。

`BUILD_INFO.json` 自动记录主要依赖版本、构建平台、可用 Git 提交号、
工作区是否有变更及四个入口 SHA-256；与完整 pip freeze 互补。
源码维护应在提交后、干净工作区中生成正式候选包，以便确定来源。
已有 v1.0.1 构建和元数据另存，不能覆盖其运行数据库。

## 3. 复现原则

已有可用 `.venv` 不需重装，也不为追求最新版本随意升级。
Windows 可直接双击根目录 `install.bat`，或运行
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1`。
安装器只使用电脑上已有的 64 位 Python 3.10 或更新版本，绝不下载、安装、
升级或卸载 Python，也不调用 winget 或系统安装器。它先检查项目 `.venv`
能否导入桌面运行依赖；可运行时直接成功退出，不调用 pip。项目没有可运行
`.venv` 时检查已有系统解释器，若它已带可运行依赖，则用
`--system-site-packages --without-pip` 创建轻量 `.venv` 复用现有包。
只有两类可运行环境都不存在时，才用已有兼容解释器创建普通 `.venv`，
从 `requirements.txt` 安装缺失包并执行 `pip check` 与导入自检。

下载失败时可检查网络后通过 `-IndexUrl` 指定可用镜像；需要重建 Python 包环境时
使用 `-Recreate`；`-Python` 可指定优先检查的现有解释器。Mosquitto 由脚本
检测和提示，仍需按官方安装包单独安装。现行预测只通过 `analysis.gui`、
`analysis.v07_cli` 和 `models.forecast_v07` 提供；已删除的旧协议、
旧分析界面及 v0.5/v0.6 独立诊断入口没有替代命令，也不再属于交付功能。

也可手动用 Python 3.11 x64 安装 `requirements.txt`，然后执行离线回归、
源码 GUI 专项、构建及 EXE 专项；若需要精确复现，再使用审查过的实际环境快照，
并核验操作系统及架构一致。不能仅凭 pip check 证明所有 DLL、GUI 或运行时依赖正常。

Windows 构建步骤和故障恢复见 [发布手册](release_v10.md)。
