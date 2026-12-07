# v1.0 交付候选版：启动器与 Windows 可执行程序

## 1. 版本定位

以 v0.9.0 为前置版本。v1.0 增加统一启动器、外置配置、日志、应用图标、
Windows x64 构建流程、可执行版启动测试及课程 Readme.txt 模板。
原 MQTT 协议、SQLite 数据库、预测模型和三个 v0.8/v0.9 GUI 入口不变。
本包是增量源码，不含已经编译完成的 EXE。Windows 实机构建、可执行版运行及
跨主机认证验收仍需完成，不能据此声明课程项目全部通过最终验收。

## 2. 更新和启动源码版

关闭已有 GUI。在仓库根目录 Windows CMD，使用原 `.venv`。
确认 v0.9 已提交、合并至 develop；若未合并先保留并完成该步骤。
从干净的 develop 创建 `feature/release-v10`；解压更新包至仓库根目录。
本包全部为新增文件，不覆盖根 README、requirements.txt、数据库或其他客户端代码。

```cmd
git check-ignore runtime/app_v10.json
python -m pip check
python -m unittest discover -s tests -p test_release_v10.py -v
python -m unittest discover -s tests -p test_publish_v101.py -v
python -X faulthandler -u -m scripts.smoke_release_v10 --source
```

第一条必须显示配置路径被忽略。若未忽略，先补齐 `/runtime/`、
`/build/`、`/dist/`（Python 默认 gitignore 通常已有后两项）。
所有运行配置、日志、数据库、构建结果及真实观测值均不提交公开仓库。
v1.0 的15项离线测试、v1.0.1 的7项发布流程回归测试及 v0.7、v0.8、v0.9 各14项，共64项通过（开发环境）。
其中构建产物测试使用模拟可执行文件，不能替代真正的 PyInstaller 构建与 Windows GUI 测试。
源码窗口测试成功后：

```cmd
python -m release_v10.entry
```

也可双击 `run_launcher_v10.bat`。原来的 `python -m publisher.gui` 等命令依然可用，
但只有从新启动器或 `release_v10.entry` 启动的窗口才会加载新配置。

## 3. 启动器操作

- 默认 Broker：127.0.0.1:1883，关闭角色认证。
- 工作目录：默认 `.`，即仓库根目录；客户端在此目录读写 `runtime/`、`results/`。
  已有正式数据库继续使用原位置；修改工作目录会使用不同数据库。
- 原始数据目录：默认 `data/raw`。相对路径相对于应用根目录，而非工作目录。
  该设置是发布端文件选择器的初始目录；仍需手动选择并加载数据。
- Mosquitto 程序：留空自动查找 PATH、标准 Windows 安装目录、D:/Mosquitto 等；
  找不到时选择实际 `mosquitto.exe`。不自动安装或复制第三方软件。
- 保存配置写入应用根目录 `runtime/app_v10.json`。不记录任何 MQTT 密码。
  `config/app_v10.example.json` 只供参考；默认设置由代码提供。
- 环境 / TCP 检查：检查三个数据文件、Mosquitto 路径、TCP 是否可连接；
  TCP 可达不等于 MQTT 认证或消息转发成功。
- 启动本机 Broker：仅允许 127.0.0.1 上的匿名测试实例，
  生成 `工作目录/runtime/broker_v10/mosquitto.conf`；不修改原 broker/。
  如果端口已占用，拒绝启动，不杀死或接管现有服务。
- 打开三个客户端：依次创建订阅端、分析端、发布端独立进程。
  客户端仍需手动连接；先确保两读者订阅就绪，再回放。
- 已由启动器打开的客户端不能重复打开；不要同时启动多个 Launcher。
  外部手工启动的客户端和 Broker 不在其进程管理范围内。
- 启动器只停止自己创建的回环 Broker；该实例不保存离线会话和消息。
  Windows 停止使用进程终止机制，先正常关闭三个客户端，再停止 Broker。
  启动器关闭前也要求关闭其客户端，不强制杀死它们。
- 启动器日志在应用根目录 `runtime/logs`；客户端日志在工作目录 `runtime/logs`；
  Broker 日志在工作目录 `runtime/broker_v10/broker.log`。
  日志可能含本地路径、异常信息，请勿上传公开仓库。

远程部署时勾选局域网角色认证，填写已配置 Broker 的实际地址和端口（通常1884）。
客户端用户名自动预填 publisher/subscriber/analysis，密码仍手工输入。
使用 [v0.9 局域网部署指南](lan_deployment_v09.md) 配置独立认证服务。
本启动器不会自动开放防火墙或配置远程 Broker；未使用 TLS，仅可信测试网络可用。

### 独立合成样例

包中 `data/sample/release_v10/` 含三参数各6条，共18条合成观测，
其中温度和湿度各1条缺失。首次可执行版演示可把工作目录设置为
`runtime/demo_v10`、原始数据目录设置为 `data/sample/release_v10`；
该目录与正式数据库隔离。先打开两读者并连接，再回放18条。
测试结束关闭客户端和 Broker，恢复工作目录 `.` 与 `data/raw`。
合成样例仅检查通信与存储，不足以开展课程预测实验。

## 4. Windows 64 位构建

PyInstaller 不能在 Linux 中直接生成 Windows 可执行程序。请在已通过源码测试的
Windows 64 位 Python 3.11 环境中构建。已有环境无需重建。
若 `python -m PyInstaller --version` 提示未安装，再安装项目已声明的范围：

```cmd
python -m pip install "pyinstaller>=6,<7"
```

执行：

```cmd
python -m scripts.build_release_v10 --check
python -m scripts.build_release_v10
```

第二条也可通过 `build_release_v10.bat` 执行。构建输出为：

```text
dist/IoT-Environmental-Monitoring-v1.0/
├── Launcher.exe
├── Publisher.exe
├── Subscriber.exe
├── Analysis.exe
├── _internal/             # 共享 Python/Qt/NumPy 等运行依赖
├── assets/                # 应用图标
├── config/                # 非秘密配置模板
├── broker/                # Mosquitto 安装提示
├── data/
│   ├── raw/               # 仅放置说明，无课程原始数据
│   └── sample/release_v10/
├── runtime/
├── results/
├── docs/
├── BUILD_INFO.json
└── Readme.txt
```

采用 PyInstaller onedir 构建：四个命名入口是同一可执行镜像的副本，
按自身 EXE 文件名选择角色，分别运行在独立进程中，共享 `_internal`。
不要单独复制某个 EXE、重命名四个入口或删除共享依赖目录。
### v1.0.1 构建工具修订

针对 Windows 在 PyInstaller COLLECT 成功后迁移目录出现的 WinError 5，
构建脚本不再调用整个目录的 rename。正式目录采用独占创建、文件复制、
入口 SHA-256 校验与共享依赖文件清单/大小核对。开始编译前先检测目标目录的
实际写入能力。若复制中断，保留暂存目录以及带 BUILD_INCOMPLETE.txt 标记的
不完整目标，禁止使用该目标进行 EXE 专项测试。不会自动覆盖已有目录。

暂存目录位于 `build/release_v10_*/`，构建控制台日志保存在其 `build.log`。
本次修订不会自动清除暂存目录；最终验收通过后，可自行删除不再需要的暂存构建。
若上次已经准备好完整的暂存构建（四个 EXE、_internal、BUILD_INFO.json 及
指定资源均存在），无需重新编译；将以下命令中的示例目录替换为实际暂存目录：

```cmd
python -m scripts.build_release_v10 --publish-staged "build/release_v10_实际目录名"
```

若正式目录已存在，先关闭其中所有程序，将整个目录移到其他位置保留，
再进行发布；不要合并复制或覆盖已有运行数据。若之前的 TemporaryDirectory
已自动清理暂存文件，则只能重新运行一次构建。新的暂存构建将保留，后续发布
失败时可独立重试，不会复制暂存目录中的运行数据库、凭据或原始数据。

构建产物仅针对本次 Windows 架构，不能假定支持 macOS/Linux 或所有 Windows 版本。

构建工具只复制明确列出的图标、文档、配置模板、合成数据；
不会复制仓库 `runtime/`、`results/`、真实课程数据、已有密码或完整 Git 工作区。
BUILD_INFO.json 记录构建环境、可用 Git 提交号和四个入口的 SHA-256。
若目标目录已存在则拒绝覆盖；将旧版本整体移至其他位置后再构建。
Broker 独立安装，其他运行端不需要安装 Python（但须实机验证）。
构建包不自动分发 Mosquitto 程序及其 DLL、服务和许可证。
正式交付如需附带 Mosquitto，请按官方授权条款使用其官方安装包并提供许可说明。
PyInstaller/Qt 等运行依赖的再分发许可也需在最终提交前核对与保留。

## 5. 可执行版验收

先在项目根目录运行：

```cmd
python -m scripts.smoke_release_v10
```

测试分别启动四个 EXE，使用临时工作目录自动显示、检查并关闭窗口；
不会启动 Broker 或访问正式数据库。通过需同时满足退出码0和日志成功标记。
报告：`runtime/release_smoke_v10.txt`，详细日志：
`dist/IoT-Environmental-Monitoring-v1.0/runtime/logs/`。
之后打开构建目录中的 Launcher.exe，使用已有 1883 服务或启动本机测试 Broker，
按第3节回放合成样例；确认三端接收18条、分析端18条（有效16、缺失2）。
再使用独立空数据库开展授权真实数据完整回放及逐条核验。旧版已有正式数据库
不等于本次可执行版完整回放的证据。

请将整个构建目录复制至另一台未安装 Python 的 Windows 64 位电脑，
验证四个入口能够启动、预测和导出正常。Broker 主机需安装 Mosquitto；
多主机认证、完整回放及断线重连仍按 v0.9 文档验收。
所有程序关闭后再整理交付包。若最终包包括已授权课程数据和运行数据库，
只能通过课程指定方式提交，不上传公开仓库。

## 6. 最终材料

正式提交前填写构建目录 `Readme.txt` 的实际姓名、学号、分工和贡献说明，
另附完整源代码、需求与设计说明、部署操作手册、测试报告和课程要求的个人材料。
课程材料目录使用组长信息 `学号_姓名_项目名称`，归档按教师要求。
当前模板保留空白，不虚构人员身份或测试结论。
本更新不自动将开发版发布到 main；验收通过后再统一修订根 README 并发布。

参考：
- PyInstaller runtime information: https://pyinstaller.org/en/stable/runtime-information.html
- PyInstaller usage: https://pyinstaller.org/en/stable/usage.html
- Mosquitto config: https://mosquitto.org/man/mosquitto-conf-5.html
