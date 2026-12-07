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

完整安装包版本列表未随源码归档提供，不能由兼容范围推断精确版本。
`requirements.txt` 是兼容范围清单，不是依赖锁文件；`requirements-v07.txt`
是历史兼容入口，保留以支持旧命令。配置模板 `config/config.example.json`
属于早期方案，不是现行启动器的输入；当前参考为 `config/app_v10.example.json`，实际配置由启动器保存到 `runtime/app_v10.json`。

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
新机器可用 Python 3.11 x64 安装 `requirements.txt`，然后执行离线回归、
源码 GUI 专项、构建及 EXE 专项；若需要精确复现，再使用审查过的实际环境快照，
并核验操作系统及架构一致。不能仅凭 pip check 证明所有 DLL、GUI 或运行时依赖正常。

Windows 构建步骤和故障恢复见 [发布手册](release_v10.md)。
