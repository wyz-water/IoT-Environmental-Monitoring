# 基于 MQTT 的区域环境监测、历史分析与温度预测系统

## 角色 A：Broker 部署、局域网认证与整体联调验收报告

| 项目 | 内容 |
|---|---|
| 课程项目 | 某区域温度、湿度、气压数据发布订阅及分析处理系统 |
| 角色 | A（组长：Broker 部署、局域网通信、账号认证、整体联调） |
| 源码版本 | v1.0.2 维护线，基于提交 **25688dd** |
| 验收日期 | 2026-12-19 |
| 验收数据 | 授权 data/raw 24,666 条；公开合成样例 release_v10 18 条 |
| 实测 Broker | Eclipse Mosquitto 2.1.4 Windows x64（官方 mosquitto.org 文件站） |

---

## 1. Broker 与局域网认证实现说明

### 1.1 模块边界与文件职责

| 文件 | 职责 |
|---|---|
| broker/mosquitto.local.conf | 最小本机开发配置：仅监听 127.0.0.1:1883，允许匿名，不用于远程或公网 |
| release_v10/processes.py | 启动器自有进程管理；生成回环临时配置、查找 Mosquitto、检测端口、启动/停止 Broker、TCP 探测、隔离外部程序 DLL 搜索路径 |
| release_v10/settings.py | 非秘密配置 host、port、role_auth、workspace、data_dir、mosquitto_exe；不保存 MQTT 密码 |
| release_v10/launcher.py | 统一启动器界面；检查三个数据文件/TCP/Mosquitto，管理本机 Broker 与三个客户端进程，展示日志与退出保护 |
| scripts/lan_v09.py | 生成隔离的局域网认证实例；校验 RFC1918 地址/端口、交互设置三个账号、生成 ACL 与配置、启动 Broker；2026-12-19 修复默认包级日志刷屏 |
| scripts/lan_probe_v09.py | 合成诊断探测：匿名/错密码拒绝、三角色认证、订阅确认、QoS 1 发布及两读者精确收包 |
| scripts/run_analysis_isolated_v09.py | 为 LAN/GUI 验收启动全新隔离工作目录与空数据库，防止复用正式库 |
| scripts/verify_lan_replay_v09.py | 只读检查 SQLite 完整性，并按 (metric, observed_at) 逐条比对 value 与 quality_flag |
| common/runtime_v08.py | 客户端 BrokerSession：Paho MQTT 3.1.1、自动重连、订阅确认、线程安全状态；客户端不直接由 Broker 脚本控制 |

### 1.2 两种运行模式

| 模式 | 默认监听 | 认证 | 用途与边界 |
|---|---|---|---|
| 本机演示 | 127.0.0.1:1883 | 匿名 | 启动器 OwnedProcesses 仅管理自己创建的回环进程；失败时不结束外部服务 |
| 认证局域网 | 指定 RFC1918 IPv4:1884 或测试端口 | 三角色独立密码 + ACL | 仅可信、隔离测试网络；当前未启用 TLS，不开放公网、不做端口映射 |

局域网工具只接受 10/8、172.16/12、192.168/16 中的 IPv4，拒绝 0.0.0.0、127/8、公网地址、链路本地地址、IPv6、100.64/10 及包含换行注入的输入。测试实例与原 1883 实例相互独立。

### 1.3 局域网配置生成流程

    python -m scripts.lan_v09 setup --bind <本机实际RFC1918 IPv4> --port 1884

1. 校验地址与端口；用本机 socket bind 确认该 IP 属于 Broker 主机。
2. 查找 mosquitto 与 mosquitto_passwd；允许通过 --mosquitto-dir 指定安装目录。
3. 在 runtime 下的临时目录依次为 publisher、subscriber、analysis 设置独立密码，密码交互输入，不出现在命令行或报告中。
4. 生成 passwords、access.acl、mosquitto.conf，确保成功后整体迁移到 runtime/lan_v09。
5. 目标已存在时拒绝覆盖，避免误删旧密码散列。配置、ACL、密码散列均被 .gitignore 的 /runtime/ 规则排除。

当前 Mosquitto 2.1.4 实测生成的是 Argon2id 格式散列（版本前缀 $7$2）。每个账号独立，不在配置中保存明文。

### 1.4 ACL 最小权限设计

| 账号 | 允许 write | 允许 read | 明确不允许 |
|---|---|---|---|
| publisher | iot/environment/temperature、humidity、pressure；iot/diagnostics/v09/+ | 无 | 读取业务主题、读取诊断主题、写入其他业务主题或更深层诊断主题 |
| subscriber | 无 | iot/environment/#；iot/diagnostics/v09/+ | 写入任何主题、读取其他命名空间或 $SYS |
| analysis | 无 | iot/environment/#；iot/diagnostics/v09/+ | 写入任何主题、读取其他命名空间或 $SYS |

---

## 2. 实际测试与验收记录

### 2.1 验收环境

| 项目 | 实际值 |
|---|---|
| 操作系统 | Windows 11 家庭中文版 10.0.26300，x64 |
| 项目 Python | 3.12.8，项目独立 .venv |
| paho-mqtt | 2.2.0 |
| GUI 运行库 | PySide6-Essentials 6.12.1（仓库瘦身后的干净环境） |
| SQLite | 3.45.3 |
| pandas / NumPy / Matplotlib | 2.3.3 / 2.5.5 / 3.11.2 |
| Mosquitto | 2.1.4 Windows x64，官方安装包 SHA-256 034017C8F8E3B5B86BDBD971F6C5184370311058E4DE7B96A0F10204BBB9E7C8 |
| 测试实例 | 172.20.224.1:18884，使用本机虚拟网卡 RFC1918 地址做单机隔离实测 |

为保证系统环境可恢复，Mosquitto 仅临时安装到被忽略的 runtime 测试目录；测试结束后调用自带卸载程序清理，临时密码、配置和数据库不进入报告或版本库。日常演示机仍需按官方安装包正式安装 Mosquitto。

### 2.2 验收用例

| 编号 | 用例 | 预期 | 实际结果 | 结论 |
|---|---|---|---|---|
| A01 | 官方 Mosquitto 测试包启动与版本检查 | 可查询 2.1.4、mqtt 支持 | mosquitto.exe 与 mosquitto_passwd 可运行 | PASS |
| A02 | Windows 上真实执行 lan_v09 setup | 三角色交互加盐、ACL/配置生成、目录迁移成功 | 生成 passwords 591 B、access.acl 407 B、mosquitto.conf 277 B；三个 $7$2 散列；未复现已知 rename 风险 | PASS |
| A03 | 认证探针基础拒绝 | 匿名、错密码均收到明确拒绝 CONNACK | 两项均 PASS，Broker 日志为 not authorised | PASS |
| A04 | 三角色正确认证 | publisher/subscriber/analysis CONNACK 成功 | 三项均 PASS | PASS |
| A05 | 诊断命名空间 QoS 1 往返 | 两读者收到同一随机合成载荷 | SUBACK/PUBACK 成功，两个 exact synthetic payload PASS | PASS |
| A06 | 业务三主题正向发布 | 温度、湿度、气压均被 subscriber 与 analysis 收到 | 三主题均实际投递，QoS 1、非 retained | PASS |
| A07 | publisher 读取隔离 | publisher 连接不能读取业务或诊断主题 | 订阅后未收到任何业务/诊断消息 | PASS |
| A08 | 错误角色/越界主题写入隔离 | subscriber、analysis 越权发布及 publisher 越界写入均不被转发 | 六组越权写入实际 delivered=False，Broker 记录 Denied PUBLISH | PASS |
| A09 | 系统主题隔离 | 项目账号不能读取 $SYS | 等待 11.5 秒跨过默认 10 秒发布周期，publisher/subscriber/analysis 均收到 0 条 | PASS |
| A10 | 拒绝尝试后的合法路径 | ACL 拒绝不影响正常 publisher 发布 | 后续 pressure 消息仍被两读者收到 | PASS |
| A11 | 启动器托管回环 Broker | 创建、TCP 可达、匿名连接、订阅、三主题往返、停止 | 6/6 PASS，停止后无本项目 Broker 进程 | PASS |
| A12 | 现行三 CLI 认证联调 | 两读者 READY，发布者确认，分析端磁盘落库 | publisher exit=0，确认 100/100；analysis SQLite 100 行、missing=0、integrity=ok | PASS（有界100条） |
| A13 | 授权全量数据读取/协议/入库 | 24,666 条保持有效/缺失与内容 | input=24666、stored=24666、valid=24617、missing=49、integrity=ok | PASS（全量逻辑核验） |
| A14 | 瘦身后的现行回归 | 删除历史冗余后现行功能不变 | 75 项：74 通过、1 在线 Broker 测试正常跳过；三端 Qt、四源码入口、构建检查全部通过 | PASS |

### 2.3 仓库探针实际输出

    anonymous rejected: PASS
    wrong password rejected: PASS
    publisher authenticated: PASS
    subscriber authenticated: PASS
    analysis authenticated: PASS
    subscriber SUBACK: PASS
    analysis SUBACK: PASS
    publisher PUBACK: PASS
    subscriber exact synthetic payload: PASS
    analysis exact synthetic payload: PASS
    LAN_PROBE_OK

修复“start 默认强制 -v 导致全量回放刷出海量包级日志”后，默认日志级别再次运行探针仍为上述 10/10 PASS；只有显式 --verbose 才开启逐包追踪，并有回归测试锁定。

### 2.4 独立 ACL 矩阵实际输出

    允许的 subscriber/analysis 订阅：PASS
    允许的 publisher 三业务主题写入及两读者收包：PASS
    允许的 publisher 诊断写入及两读者收包：PASS
    publisher 读取业务/诊断主题隔离：PASS
    subscriber/analysis/publisher 未授权写入均未投递：PASS
    四连接订阅 $SYS/# 后跨周期收到 0 条：PASS
    拒绝尝试后合法 publisher 路径仍正常：PASS
    ACL_MATRIX_SUMMARY: 14/14 passed

### 2.5 启动器回环与三端有界联调

    启动器 OwnedProcesses 创建回环 Broker：PASS
    TCP 可达：PASS
    匿名客户连接：PASS
    env wildcard 订阅：PASS
    temperature / humidity / pressure QoS 1 往返：各 PASS
    owned broker stopped cleanly
    LOCAL_BROKER_SUMMARY: 6/6 passed

    subscriber+analysis CLI launched and subscribed
    publisher exit=0 elapsed=0.33s tail=['Acknowledged: 100/100']
    analysis CLI persisted rows=100 missing=0
    integrity=ok
    REPLAY_100_OK

### 2.6 问题时序与边界观察

1. **SUBACK/PUBACK 不是授权的充分证据。** Mosquitto 2.1.4 对部分越权订阅仍返回授予 QoS，越权 PUBLISH 也可能先收到传输层回执，但 Broker 随后按 ACL 丢弃。验收以实际是否投递、SQLite 是否出现内容及 Broker Denied 日志为准。
2. **无节流压力回放不等于完整验收。** interval=0 时发布端约 7.6 秒获得 24,666/24,666 Broker 回执，但分析端每条一次 SQLite 提交产生背压；中途停止时落盘 2,768 行，因此该次只作为性能观察，不作为完整通过记录。按文档采用保守回放间隔，由 D 在独立空库完成全量 GUI 回放与逐条验收。
3. **当前不能替代物理双机验收。** 当前物理 WLAN 地址属于 100.64/10，不是工具允许的 RFC1918 私网地址；上述真实认证/ACL 使用同一主机上虚拟网卡的 RFC1918 地址完成。两台物理主机、Windows Private/LocalSubnet 防火墙规则、完整 GUI 跨主机回放仍需现场彩排并留存目标机证据。
4. **尚无新版无 Python 环境证据。** 当前 .venv 与源码回归通过；v1.0.2 EXE 需最终重新构建，并在未安装项目依赖的 Windows x64 机器上验证四入口和完整业务。

---

## 3. 项目界面截图覆盖

### 3.1 B 已完成的发布端 12 张

发布端截图由 B 完成并已纳入 **docs/publisher_acceptance_report_B.md**，本报告不重复保存：

| 编号 | 内容 |
|---|---|
| B01–B04 | 初始界面、加载合成样例、连接本机 Broker、回放中 |
| B05–B07 | 暂停、样例完成 18/18、回放中停止 |
| B08 | 重复时间戳异常数据加载失败 |
| B09–B11 | 加载真实数据 24,666 条、真实全量回放中、回放完成 24,666/24,666 |
| B12 | 连接不可达端口及自动重试状态 |

### 3.2 A 本次补齐的 9 张

以下图片均实际启动提交 **25688dd** 的现行窗口并由 Qt 抓取：

- Launcher：默认启动器首页，展示非秘密配置、四逻辑终端和运行检查。
- Subscriber：使用临时隔离匿名回环 Broker，实际连接并订阅，回放本地授权数据前 900 条；截图显示订阅就绪、接收 900、缺失 1、三参数最新值及三条完整曲线。
- Analysis：使用授权 data/raw 的 24,666 条记录建立隔离截图库，实际运行查询与预测后抓取。预测页面用于展示现行界面与集成结果，正式预测实验结论由 D 的验收报告说明。
- 截图数据库、临时脚本、临时 Broker 软件与日志仅用于本地抓取，完成后均已清理，不进入版本库或报告附件。

### 01 统一启动器首页

![01_launcher_home](assets/project_ui_v102/01_launcher_home.png)

### 02 实时监测端：已连接并接收 900 条授权数据

![02_subscriber_realtime](assets/project_ui_v102/02_subscriber_realtime.png)

### 03 分析端：历史查询与描述统计

![03_analysis_history_statistics](assets/project_ui_v102/03_analysis_history_statistics.png)

### 04 分析端：三参数小时均值趋势

![04_analysis_history_trends](assets/project_ui_v102/04_analysis_history_trends.png)

### 05 分析端：完整案例 Pearson 相关矩阵与散点

![05_analysis_correlation](assets/project_ui_v102/05_analysis_correlation.png)

### 06 分析端：预测模型评价与经验区间摘要

![06_analysis_forecast_models](assets/project_ui_v102/06_analysis_forecast_models.png)

### 07 分析端：滚动单小时预测

![07_analysis_forecast_one_step](assets/project_ui_v102/07_analysis_forecast_one_step.png)

### 08 分析端：固定起点 24 小时测试

![08_analysis_forecast_24h](assets/project_ui_v102/08_analysis_forecast_24h.png)

### 09 分析端：最后观测小时后的下一时段 24 小时

![09_analysis_forecast_future](assets/project_ui_v102/09_analysis_forecast_future.png)

### 3.3 全项目截图覆盖结论

| 逻辑终端/模块 | 截图 | 覆盖情况 |
|---|---|---|
| Launcher | 01_launcher_home | 默认配置、四终端入口、检查与日志，已覆盖 |
| Publisher | B 的 12 张 | 初始、加载、连接、回放、暂停、停止、异常、真实数据、断路，已覆盖 |
| Subscriber | 02_subscriber_realtime | 连接订阅、三指标卡、三曲线、计数与缓存统计，已覆盖主界面 |
| Analysis 历史/相关 | 03–05 | 描述统计、小时趋势、相关矩阵与散点，已覆盖 |
| Analysis 预测/导出界面 | 06–09 | 模型评价、单步、24h、未来、区间与图表，已覆盖主要标签页 |

合计 **21 张**，覆盖本机 v1.0.2 的统一启动器和全部三个 GUI 客户端。命令行界面、Mosquitto 终端日志、可选且尚未合入 main 的 Web 仪表盘不属于本套桌面 GUI 截图；A 的认证/ACL 实测以脱敏文本证据为主。

---

## 4. 个人实验总结

### 4.1 负责内容与完成情况

本人在组内负责 A 角色，围绕 MQTT Broker、局域网部署、账号认证和整体联调完成了以下工作：

- 阅读理解 release_v10 的 settings/processes/launcher 与 common/runtime_v08，明确本机匿名演示和局域网认证实例是两套边界不同的运行模式。
- 使用官方 Mosquitto 2.1.4 在隔离环境真实执行 lan_v09 setup，检查密码散列、ACL、配置生成与 Windows 目录迁移。
- 执行仓库自带认证探针，并补充独立 ACL 正反向矩阵，实际验证三主题转发、错误角色写入丢弃、publisher 读取隔离和 $SYS 不泄露。
- 验证启动器 OwnedProcesses 对回环 Broker 的创建、TCP 探测、匿名订阅发布和停止；再以三个现行 CLI 对认证 Broker 完成 100 条真实数据磁盘入库联调。
- 发现并修复 lan_v09 start 强制 -v 导致大量包级日志的问题，新增 verbose 回归，并同步更新部署文档。
- 完善一键依赖安装与仓库瘦身，删除无现行调用方的历史模块/文档/样例；保留现行功能，最终以干净 PySide6-Essentials 环境完成回归并补齐全项目截图。

### 4.2 对 Broker、认证与 QoS 的理解

Broker 是发布者和订阅者之间的消息路由中心，本身不是 GUI 服务的附属功能。本机演示为了便于课堂单机运行采用回环匿名实例；局域网测试则必须绑定明确的私网接口、关闭匿名、为角色建立独立密码并配置最小权限 ACL。

MQTT 连接阶段与发布阶段是两道不同检查：CONNECT/CONNACK 决定账号能否登录；发布和投递时 Broker 还要按 ACL 判定读写权限。QoS 1 的 PUBACK 只说明 Broker 收到了对应 QoS 流程的消息，既不代表数据库已落盘，也不能单独证明越权消息已转发。验证权限必须观察实际订阅者是否收到、分析库是否写入；这也解释了为什么测试要同时保留探针输出、ACL 矩阵和落库核验。

### 4.3 遇到的问题、原因与处理

1. **初始环境没有 Mosquitto。** 我将官方 Windows 包临时安装到项目忽略目录，仅用于本轮测试，既获得真实 Broker 行为，也能在结束后卸载恢复系统状态。
2. **默认启动日志过多。** 原 start 固定传入 -v，Mosquitto 会记录逐包收发，真实全量回放产生约 270 万 token 的日志。修改为默认使用配置中的连接/认证/警告日志，--verbose 显式开启；默认再次运行探针仍 10/10 通过。
3. **越权操作的回执容易误判。** 初版 ACL 测试曾把 SUBACK 或 PUBACK 当作授权证据，实测发现回执成功但消息被丢弃。随后改为以实际投递为唯一判据，并利用允许的 publisher 写入、未授权读者订阅来测试读取隔离。
4. **Windows 目录迁移风险。** 历史文档记录过 setup 的 staging rename 可能失败；在本次 Windows 11 + Mosquitto 2.1.4 临时目录实测成功，未复现问题，因此保持已验证的认证生成逻辑不变。
5. **物理 WLAN 不符合工具网段。** 当前 WLAN 为 100.64/10，工具按设计拒绝；我没有放宽安全校验，也没有关闭防火墙，而是明确将本次结果限定为单机虚拟 RFC1918 接口上的真实 MQTT/认证/ACL 验证。
6. **无节流回放造成分析背压。** 我观察到发布端很快得到全部回执，但分析端逐条 SQLite 提交无法以同样速度落盘；没有为 A 的验收擅自改为批量事务，而是记录为性能边界，建议演示采用文档中的保守间隔，由 D 做最终全量数据库验收。

### 4.4 不足与后续计划

- 在最终演示网络中找到实际 RFC1918 私网地址的两台主机，配置最小范围 Private/LocalSubnet 防火墙规则，执行真实跨主机认证、回放、重连和逐条核验，并保存脱敏日志与截图。
- 在演示机正式安装 Mosquitto 2.x，按发布手册启动认证实例或受控回环实例，确保现场不依赖临时测试目录。
- 基于当前精简源码重新构建 v1.0.2 Windows EXE，完成四入口、无 Python 环境、完整业务及跨机验收。
- 与 D 对齐真实数据的多步预测报告，与 C 对齐订阅端三指标/断线截图，与 B 的发布端记录合并成最终小组材料。

### 4.5 总结

本轮工作让我从“能启动 Broker”推进到能用真实认证、ACL 负向结果、QoS 轨迹和数据库内容分别说明每一层究竟证明了什么。最关键的经验是不能把连接成功、Broker 回执、实际转发和持久化混成一个结论。现有 A 范围功能没有发现认证或 ACL 正确性缺陷，已修复日志级别这个实际使用问题；物理双机和新版 EXE 仍需在最终演示环境中完成验收。

---

## 5. 分工与贡献说明

本人 A 的主要贡献如下：

- 负责 Broker 配置、局域网认证与 ACL 验证、启动器进程联调；
- 执行官方 Mosquitto 2.1.4 认证探针、ACL 矩阵、回环器与三 CLI 有界联调，整理脱敏证据；
- 发现并修复 LAN 启动包级日志刷屏，补充回归测试与部署文档；
- 参与一键安装、依赖精简、仓库瘦身和现行回归，补齐 Launcher、Subscriber、Analysis 共 9 张项目截图并撰写本报告。
