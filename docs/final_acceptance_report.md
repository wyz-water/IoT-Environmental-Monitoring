# 物联网应用概论期末项目验收与个人总结报告

| 项目 | 内容 |
|---|---|
| 课程 | 2026—2027 学年第一学期《物联网应用概论》 |
| 题目 | 某区域温度、湿度、气压数据发布订阅及分析处理系统 |
| 源码版本 | v1.0.2 维护线（源码提交 25688dd，报告与界面截图提交 be4b4ee） |
| 验收数据 | 课程授权 data/raw：24,666 条；公开合成样例 release_v10：18 条 |
| 验收日期 | 2026-12-19 |
| 团队分工 | A 梁皓诚（2454284）：组长、Broker/局域网/认证/整体联调；B 何轩越（2452642）：数据发布端；C 李佳桐（2451781）：实时监测端；D 王耀增（2451393）：历史分析与温度预测端 |

本报告合并四个角色的实现说明、实际验收记录、截图索引与个人实验总结，面向课程答辩和最终归档。项目以课程历史环境观测模拟传感器数据，实际课程答辩应按逻辑角色分别运行 Broker、Publisher、Subscriber、Analysis 四个终端；其中实时监测端与分析端各自独立订阅 Broker，历史存储和预测只在分析端完成。

## 总体结论

- 现行三个 GUI、统一启动器、MQTT 3.1.1 三主题转发、QoS 1 回放、SQLite 持久化、历史统计、Pearson 相关性、滚动单步与固定起点 24 小时预测均已实现。
- 授权数据读取为 8,222 个时间戳、24,666 条参数记录，其中有效 24,617、缺失 49；协议编解码与 SQLite 入库逐条数量一致，缺失值保存为 NULL，不填零、不插值。
- Mosquitto 2.1.4 真实认证探针 10/10、独立 ACL 矩阵 14/14、启动器托管回环 Broker 6/6、三 CLI 有界真实数据认证联调 100/100 均通过。
- 当前源码干净环境回归 75 项中 74 通过、1 项在线 Broker 测试按设计跳过；三端真实 Qt、四个源码入口、PyInstaller 构建检查及冻结版四 EXE 启动专项均通过。
- 真实数据 24 小时固定起点测试选中 RidgeARClock，测试 MAE 2.0825°C、RMSE 2.6968°C、Bias −1.2627°C；名义 90% 经验区间在测试期覆盖率 96.4%，平均宽度 11.04°C。滚动单小时 LinearAR 的 MAE 0.5175°C、RMSE 0.6558°C，两类任务分别评价。
- 已完成的验证不等同于生产级保证：当前未启用 TLS；真实跨物理主机、Windows Private 防火墙、完整 GUI 跨主机回放与无 Python 新机器业务验收仍需按发布手册在答辩演示环境完成。

# 成员 A（梁皓诚）：Broker 部署、局域网认证与整体联调验收报告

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

发布端原始 12 张截图由 B 完成，保存在 **assets/publisher_acceptance_v102/**；用途如下，本报告不重复嵌入：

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


---

# 成员 B（何轩越）：数据发布端验收、实现说明与个人总结

## 1. 发布端实现说明

### 1.1 模块边界与文件职责

| 文件                       | 职责                                                                                       |
| ------------------------ | ---------------------------------------------------------------------------------------- |
| `publisher/gui.py`       | PySide6 发布端窗口。主要负责目录选择、三张统计卡片、前 200 条预览、逐条间隔、开始/暂停/恢复/停止、进度条、日志与后台任务交互                   |
| `publisher/cli.py`       | 命令行回放：`--data / --limit / --interval / --host / --port / --username`，`--limit 0` 表示全部    |
| `common/data_reader.py`  | 读取三份 TXT 映射格式，校验时间戳、重复键、布尔/空对象/非有限值，缺失转 `None`，按 `(observed_at, metric)` 输出有序记录          |
| `common/protocol_v02.py` | 编码/解码四字段 MQTT JSON，校验主题、时间戳、数值与质量标记的对应关系                                                 |
| `common/runtime_v08.py`  | `BrokerSession`（连接、订阅/发布、状态快照）、`Playback`（逐条 QoS 1 回放、暂停/停止）、`RecentBuffer`（订阅端缓存，发布端不用） |
| `common/gui_v08.py`      | 公共 `Window` 基类：Broker 连接栏、状态轮询（150 ms `QTimer`）、单线程池后台任务、窗口关闭协作                          |
| `common/storage.py`      | 分析端存储（本报告只在独立验收库做端到端落库核验时被测试订阅端复用）                                                       |
| `common/mqtt_client.py`  | 仅供CLI 使用的 paho 连接/参数封装                                                                   |

### 1.2 数据流与线上格式

```text
TXT（每行{"时间":"数值"}JSON）
  → common.data_reader.read_dataset(dir)
  → 解析、去重校验、缺失标记（None / missing）
  → 按 (observed_at, metric) 排序，具体顺序为：humidity → pressure → temperature
  → common.protocol_v02.encode(record) → (topic, payload)
  → Playback.run() 通过 paho publish(qos=1, retain=False) 逐条发布并等待 PUBACK
```

原始数据主题与单位：

|   metric    |             topic             |  单位  |
| :---------: | :---------------------------: | :--: |
| temperature | `iot/environment/temperature` |  °C  |
|  humidity   |  `iot/environment/humidity`   | % RH |
|  pressure   |  `iot/environment/pressure`   | hPa  |

有效观测载荷示例：

```json
{"metric":"temperature","observed_at":"2014-02-13T00:00:00","value":4.0,"quality_flag":"valid"}
```

缺失观测：`value` 为 `null`、`quality_flag` 为 `"missing"`

### 1.3 界面与交互逻辑（`publisher/gui.py`）

- 顶部连接栏：Broker 主机、端口、用户名（可选）、密码（可选）、连接/断开、状态文字（`● 未连接` / `● 已连接 · MQTT 3.1.1` / 错误/重试）。
- 核心参数信息：已加载记录（总数 + 目录名）、有效观测（有效数 + 缺失条数）、Broker 已确认（`ack / total` + “非端到端存储确认”提示）。
- 数据控制区：“选择数据目录”、所选目录路径、逐条发布间隔 `QSpinBox`（0–10000 ms，默认 100 ms）、开始回放 / 暂停（暂停<->恢复） / 停止、进度条。
- 预览表：预览前 200 条数据，列为观测时间、参数、数值（含单位）、数据质量（有效 / 缺失）。
- 日志区：`QPlainTextEdit`，只读、最多 200 行，记录读取路径、加载完成、发布开始、暂停/恢复、停止、Broker 确认数量、异常信息。

### 1.4 线程模型与生命周期

- Qt 主线程完成界面与定时轮询功能
- 文件读取与回放在线程池中完成。
- 界面通过 150 ms 的 `publish/poll_state` 定时器读取状态快照。
- `start_task(kind, fn)` 启动后台任务，`poll_state()` 在 future 完成后调用 `task_result/task_error` 更新控件与日志。
- 关闭窗口时，先关闭发布任务调用器，再等待后台任务结束后停止定时器，断开 MQTT，关闭线程池，再接受该状态，以避免后台线程在控件销毁后回调。
- 回放错误（Broker 断开、PUBACK 超时、publish 返回非 0）以异常结果返回界面日志。
### 1.5 回放控制与连接语义（`common/runtime_v08.py`）

- **开始回放**：清空上一次的暂停/停止状态和“Broker 已确认”计数，并按已加载总条数重置进度条。
- **每条记录的处理顺序**：
  1. 若当前处于暂停状态，就停在原地等待；点“恢复”继续，点“停止”则结束。
  2. 发送前先检查与 Broker 的连接是否仍在；若已断开则中止回放，并提示“MQTT 连接已断开，请重新开始回放”，需要重新开始。
  3. 以 QoS 1 把这条记录发布到对应主题，不设置保留标志（Broker 不会把这条旧消息留给之后的订阅者）。
  4. 等待 Broker 确认（PUBACK）；10 秒内未确认按超时失败处理。确认到达后“Broker 已确认”加 1，进度条前进一步。
  5. 再等待界面上设置的“逐条发布间隔”，随后发送下一条；等待期间仍可响应暂停或停止。
- **结束时的日志**：区分“回放完成” “用户停止（在途消息可能已发送）” “发布异常：具体原因”。
- **连接与认证**：
  - 在界面填写 Broker 地址、端口（以及可选的用户名、密码）后点“连接”，程序在后台建立 MQTT 3.1.1 连接，状态栏实时显示“正在连接 / 连接失败自动重试 / 已连接”。
  - 密码只保存在本次运行的内存和输入框中，不会写入启动器配置文件、运行日志或数据库。
  - 若启动器勾选了“局域网角色认证”，由启动器打开客户端时会自动把用户名填成该角色的固定账号（发布端为 `publisher`），密码仍需手动输入。这种模式用于连接已单独部署的认证 Broker（如局域网 1884）；启动器自带的“启动本机 Broker”只支持本机匿名演示，认证模式下会拒绝启动，避免误起一个开放实例。


---

## 2. 发布端验收 / 测试记录

### 2.1 验收环境与方法

| 项目        | 实际值                                              |
| --------- | ------------------------------------------------ |
| 操作系统      | Windows 11                                       |
| Python    | 3.14.6                                           |
| PySide6   | 6.11.0                                           |
| paho-mqtt | 2.2.0                                            |
| SQLite    | 3.53.2                                           |
| Broker    | Mosquitto 2.1.4，`127.0.0.1:1883`，匿名本机测试配置        |
| 验收数据      | 24,666 条 / 有效 24,617 / 缺失 49；18 条 / 有效 16 / 缺失 2 |


### 2.2 离线自动回归

| 命令                                             | 实际结果                                                                                          | 结论   |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------- | ---- |
| `python -m unittest discover -s tests -v`      | `Ran 87 tests in 14.199s` / `OK (skipped=1)`                                                  | PASS |
| `python -m scripts.smoke_gui_v08`              | `publisher: PASS`、`subscriber: PASS`、`analysis: PASS`                                         | PASS |
| `python -m scripts.smoke_release_v10 --source` | `launcher: PASS`、`publisher: PASS`、`subscriber: PASS`、`analysis: PASS`，`RELEASE_SMOKE_ALL_OK` | PASS |

### 2.3 发布端功能用例记录

| 编号  | 用例与输入                        | 预期                               | 实际结果                                                                                                                                                   | 结论   |
| --- | ---------------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ---- |
| B01 | 启动发布端，未加载数据                  | 显示 0、按钮禁用、状态未连接                  | 与前相同；窗口正常渲染                                                                                                                                            | PASS |
| B02 | 加载 `data/sample/release_v10` | 18 条、有效 16、缺失 2；前 200 预览按序       | 18 / 16（缺失 2）；首行 `2020-01-01 00:00:00 湿度 72 % RH 有效`，末条 `temperature 14.5 @ 00:50:00`                                                                  | PASS |
| B03 | 连接 `127.0.0.1:1883`，匿名       | 状态就绪，可开始回放                       | `ready` / `已连接 · MQTT 3.1.1`，用户名空，连接按钮可用                                                                                                               | PASS |
| B04 | 样例回放（100 ms）                 | 进度/确认计数递增                        | 回放中确认 `8/18`，进度条同步                                                                                                                                     | PASS |
| B05 | 暂停 → 恢复                      | 暂停后计数停增，按钮显示“恢复”；恢复后完成 18/18     | 按钮恢复；日志已暂停；当前在途消息仍可能完成确认→已恢复；完成后 `18/18`，日志回放完成；独立端收到 18、入库 18、缺失 2，库内 18 行                                                                            | PASS |
| B06 | 回放中停止                        | 立即中止，日志标注在途可能已发送                 | 停止时确认 `6/18`；日志已请求停止、Broker 确认 6/18 条；用户停止                                                                                                             | PASS |
| B07 | 加载异常数据（重复时间戳）                | 报错且不影响已加载数据                      | 操作失败日志成功打印：\bad_data\temperature.txt:1: Duplicate timestamp: 2014-02-13T00:00:00；原有 18 条记录保留                                                           | PASS |
| B08 | 加载真实数据                       | 24,666 / 24,617 / 缺失 49；预览 200 行 | 卡片 `24,666`、`24,617（缺失 49 条）`、`0 / 24,666`；预览 200 行；首行 `2014-02-13 00:00:00 湿度 66 % RH`；首条 `humidity 66.0`，末条 `temperature 17.0 @ 2014-06-08T23:50:00` | PASS |
| B09 | 真实数据全量回放                     | 确认 24,666/24,666                 | 耗时 67.5 s；`progress [24666, 24666]`；日志“Broker 确认 24,666/24,666 条；回放完成”                                                                                 | PASS |
| B10 | 独立库端到端落库与逐条核验                | 24,666 条完整且内容一致                  | 接收 24,666、插入 24,666、缺失 49；库 `COUNT(*)=24666`、缺失 49、范围 `2014-02-13T00:00:00`～`2014-06-08T23:50:00`、内容一致校验通过                                             | PASS |
| B11 | 连接不可达端口 `127.0.0.1:1884`     | 显示连接失败并自动重试，不崩溃                  | 状态 `● 连接失败 · 自动重试`；`start_button` 禁用；断开后恢复                                                                                                             | PASS |
| B12 | 关闭窗口                         | 后台任务与连接协作退出                      | `shutdown_done=True`，窗口正常关闭、会话停止                                                                                                                       | PASS |

### 2.4 端到端核验实际输出

```text
=== python -m scripts.verify_lan_replay_v09 --db <独立库> --data data/raw ===
integrity_ok: True
expected: 24666
stored: 24666
missing_keys: 0
unexpected_keys: 0
mismatched_value_or_quality: 0
duplicate_keys: 0
valid: 24617
missing_values: 49
passed: True
REPLAY_EXACT_OK
```

```text
=== python -m scripts.verify_storage --db <独立库> --expect 24666 ===
Integrity: ok Total: 24666
humidity records: 8222 missing: 15
pressure records: 8222 missing: 19
temperature records: 8222 missing: 15
```

数据审计节选：

```text
count: humidity 8207 / pressure 8203 / temperature 8207（有效值）
Missing values: humidity 15 / pressure 19 / temperature 15
Complete timestamps: 8203
Time range: 2014-02-13 00:00:00  2014-06-08 23:50:00
```

---

## 3. 操作截图


### 01 初始界面

![01_startup](assets/publisher_acceptance_v102/01_startup.png)

### 02 加载合成样例

![02_sample_loaded](assets/publisher_acceptance_v102/02_sample_loaded.png)

### 03 连接本机 Broker成功

![03_connected](assets/publisher_acceptance_v102/03_connected.png)

### 04 样例回放中

![04_playing](assets/publisher_acceptance_v102/04_playing.png)

### 05 暂停回放

![05_paused](assets/publisher_acceptance_v102/05_paused.png)

### 06 样例回放完成

![06_sample_completed](assets/publisher_acceptance_v102/06_sample_completed.png)

### 07 回放中停止

![07_stopped](assets/publisher_acceptance_v102/07_stopped.png)

### 08 异常数据加载失败

![08_load_error](assets/publisher_acceptance_v102/08_load_error.png)

### 09 加载原始课程真实数据（24,666 条 / 有效 24,617 / 缺失 49）

![09_real_data_loaded](assets/publisher_acceptance_v102/09_real_data_loaded.png)

### 10 真实数据全量回放中

![10_real_playing](assets/publisher_acceptance_v102/10_real_playing.png)

### 11 真实数据全量回放完成

![11_real_completed](assets/publisher_acceptance_v102/11_real_completed.png)

### 12 连接不可达端口

![12_connect_failure](assets/publisher_acceptance_v102/12_connect_failure.png)

---

## 4. 个人实验总结
### 4.1 负责内容与完成情况

本次负责发布端B的交付工作：理解并说明 `publisher/gui.py`、`publisher/cli.py` 及公共解析/协议/回放代码；在真实课程数据与合成样例上完成发布端功能验收、独立库端到端核验、操作截图和本报告整理。功能代码沿用组内 v1.0.2 实现。

### 4.2 对发布端的理解

发布端主要功能是将原始数据中 `{"时间":"数值"}` 映射文件解析成一条条观测记录：校验时间戳与重复键、把空串/null 标成缺失、按 `(observed_at, metric)` 排序，再编码成带 `metric` 和 `quality_flag` 的四字段 JSON，最后按三个主题维度用 MQTT 3.1.1 QoS 1 逐条发布。

### 4.3 遇到的问题与解决

1. **起始环境缺少 `paho`**：默认 `python` 是 Anaconda 3.14，装了 PySide6 但没有 `paho-mqtt`，启动器用同一个解释器拉起三个客户端后，点连接即报 `No module named 'paho'`。安装 `paho-mqtt` 并验证实际连通后解决。
2. **局域网角色认证导致Broker连接失败**：当时以为要开认证，结果连接Broker时直接被拒绝，附带 TCP 检查超时。读 `release_v10/processes.py` 与 `settings.py` 后明白：一键 Broker 仅支持 `127.0.0.1` 本地连接；局域网认证要连接 A 用 v0.9 部署的 1884 实例。恢复为非认证本机模式后正常。

### 4.4 总结

通过这次验收，我把发布端从界面到数据解析、编码、QoS 1 回放、PUBACK、存储的整条链路梳理清楚，并学会用独立空库、逐条核验脚本和真实日志来证明结论。后续会重点梳理 PUBACK 与入库的区别、缺失值处理以及发布端与 Broker/订阅端/分析端的独立部署关系。

---

## 5. 分工与贡献说明


B 的实际贡献主要如下：

- 完成发布端 12 项验收用例（加载、排序/预览、匿名连接、开始/暂停/恢复/停止、异常数据报错、24,666 条全量回放、不可达连接、窗口关闭）并留存截图；
- 在独立空库上完成“发布端 -> Broker -> 订阅/存储”的端到端 24,666 条逐条一致性核验，全部通过；
- 编写发布端实现说明与个人实验总结，整理 12 张操作截图；

# 成员 C（李佳桐）：实时监测端验收与个人总结

## C.1 模块实现

| 文件 | 职责 |
|---|---|
| subscriber/gui.py | 实时监测中心：连接栏、三张最新值卡片、每参数 200/500/1000/2000 点选择、三参数曲线、清空、复位、日志展开与线程协作关闭 |
| subscriber/cli.py | 命令行独立订阅；解码后按源时间、参数、数值输出，缺失显示 MISSING |
| common/runtime_v08.py | BrokerSession 管理独立 Paho 客户端、连接/订阅/重连状态；RecentBuffer 为每参数最多 2000 个不同时间点的有界缓存；Playback 用于发布端，不参与订阅显示 |
| common/gui_v08.py | 公共窗口与 150 ms 定时轮询；MQTT 回调不直接操作 Qt 控件 |
| common/plot_v08.py、plot_math_v08.py | QWidget/QPainter 自绘曲线、缩放、拖动、悬停读数、缺失断点与区间显示 |

订阅端使用独立 client id 连接 Broker，订阅 iot/environment/#、QoS 1，不依赖发布端进程，也不向分析端转发。paho 网络线程完成协议解码并写入 RecentBuffer；Qt 主线程轮询不可变快照后刷新卡片和曲线。缓存按 (metric, observed_at) 去重并保留首次值，超过容量淘汰最旧接收项；缺失值以 None 保存并在绘图中显示断点，不能当作 0。缓存内重复只对尚未淘汰的时间戳有效，全量持久化由分析端 SQLite 负责。

连接使用 MQTT 3.1.1、keepalive 60 s、Paho 重连间隔 1—15 s；重连成功后重新订阅并在 SUBACK 后进入就绪。当前 clean-session 不保证补发断线期间消息，因此断线期间曲线留空，重连后从新收到的数据继续累计是预期行为。

## C.2 验收记录

| 编号 | 用例 | 实际结果 | 结论 |
|---|---|---|---|
| C01 | 构造并渲染实时监测中心 | QWidget/QPainter 三图、卡片、滚动与日志控件正常 | PASS |
| C02 | 隔离本机 127.0.0.1:18886 匿名回环 Broker | Subscriber 实际连接并显示订阅就绪 QoS 1 | PASS |
| C03 | 发布端实际回放授权 data/raw 前 900 条 | 接收 900、缺失 1、缓存内重复 0；三张卡片与三条曲线同步刷新 | PASS |
| C04 | 每参数缓存与重复处理离线回归 | 收发计数、首值保留、缺失计数、容量淘汰、并发与清空快照一致 | PASS |
| C05 | 绘图纯数学回归 | 缺失断点、排序、区间带、缩放范围、最近点忽略 NaN/区间正确 | PASS |
| C06 | 三端 Qt 与四源码发布入口 | subscriber PASS；冻结版 Subscriber.exe PASS | PASS |

实际截图见 assets/project_ui_v102/02_subscriber_realtime.png：图中温度 3°C、相对湿度 79% RH、气压 1004 hPa；三条曲线分别以橙、蓝、青绘制，显示接收 900、缺失 1、重复 0。

## C.3 个人实验总结

本人负责实时监测端的功能验收、曲线显示、重连机制梳理与实现说明。通过实际回放理解了“网络回调线程只处理协议与缓存、Qt 主线程只绘制”的线程边界，也理解了有界缓存为何不能冒充完整历史库。验证时重点检查三参数是否独立订阅、缺失是否保留断点、同一源时间是否去重以及断线重连后状态是否恢复。

## C.4 分工与贡献

- 负责实时监测端独立订阅、三参数卡片、交互曲线、有限缓存、日志与正常退出。
- 参与三端 Qt、发布入口冒烟和实际 900 条回放验证，整理订阅端验收记录与个人总结。

---

# 成员 D（王耀增）：历史分析、温度预测验收与个人总结

## D.1 模块实现

| 文件 | 职责 |
|---|---|
| common/storage.py | SQLite observations 表；metric/observed_at/value/received_at/quality_flag；UNIQUE(metric,observed_at)，ON CONFLICT DO NOTHING 保留首写；质量标记与 NULL 约束 |
| analysis/cli.py | 独立订阅并写入 SQLite；每次回调使用所属线程连接 |
| analysis/gui.py | 历史分析中心：历史查询、统计、相关矩阵/散点、温度预测、导出；重计算在线程池，图表用 QPainter |
| analysis/v07_data.py | 只读 SQLite 快照、自然日闭区间筛选、完整案例 Pearson、小时均值；不填缺失小时 |
| models/forecast_v07.py | 滚动单步对照；验证选型、独立校准、固定起点 24h 递归预测、经验区间与未来 24h |
| analysis/v07_export.py、analysis/v07_cli.py | CSV、PNG、Markdown 导出与离线复现 |

分析端以只读 URI 打开数据库快照，历史查询两端日期均包含；小时均值按整点小时等权平均，不填补缺失小时。三参数相关性在同一原始时间戳三者均有效时计算，本次 N=8,203。温度预测先构造小时序列；每日 00:00 使用此前连续 48 个有效小时作种子，递归时用自身预测补足未发生小时，不使用当日真实值。LinearAR、RidgeAR、RidgeARClock 使用 lag 1/2/24/48 与过去 24h 均值，Ridge 标准化特征、固定惩罚 10、截距不罚，Clock 另加小时 sin/cos。

默认划分为初始训练至 05-02、验证 05-03 至 05-16、校准 05-17 至 05-23、测试 05-24 至 06-08。验证期按 MAE 选型，随后只用测试前数据重拟合，校准期绝对误差阶统计量确定区间半宽，测试期模型冻结；缺少种子整日跳过，缺少实际目标不评分。滚动单步允许使用此前已经观测的真实温度，与 24h 固定起点任务不直接比较。

## D.2 真实数据验收

使用课程授权 data/raw 建立隔离库，实际快照与原文件均为 24,666 条；描述统计、相关性、预测均从该库重算，并调用 analysis.v07_cli 导出。最终私有提交包附 runtime 导出的 history/correlation/forecast CSV、PNG 与 Markdown（不把含真实观测明细的结果上传公开 GitHub）。

| 数据集/区间 | 记录数与质量 |
|---|---|
| 全库、8,222 个源时间戳 | 温度有效 8,207/缺失 15；湿度 8,207/15；气压 8,203/19；合计 24,617 有效、49 缺失 |
| 时间范围 | 2014-02-13 00:00:00 至 2014-06-08 23:50:00 |
| 完整三参数案例 | N=8,203；温度—湿度 −0.5328，温度—气压 0.0854，湿度—气压 −0.2748 |
| 共同一致性与完整性 | expected=stored=24,666；缺键/多键/错值/重复键=0；SQLite integrity_check=ok |

### D.2.1 滚动单小时对照（共同 N=384、16 天）

| 模型 | MAE(°C) | RMSE(°C) | Bias(°C) |
|---|---:|---:|---:|
| Persistence | 0.8047 | 1.0422 | −0.0087 |
| SeasonalNaive_24h | 2.1966 | 2.7209 | −0.0838 |
| LinearAR | 0.5175 | 0.6558 | −0.0200 |

LinearAR 训练拟合 N=2,128；测试 384 点，MAE/RMSE 均为三者最优。该结果使用滚动真实观测，不能代表一次预测整天。

### D.2.2 固定起点 24 小时（测试共同 N=384、16/16 个起点）

| 模型 | 验证 MAE(°C) | 测试 MAE(°C) | 测试 RMSE(°C) | 测试 Bias(°C) |
|---|---:|---:|---:|---:|
| Persistence | 2.3531 | 3.4102 | 4.2243 | −2.0725 |
| SeasonalNaive_24h | 1.4655 | 2.1966 | 2.7209 | −0.0838 |
| LinearAR | 1.6585 | — | — | — |
| RidgeAR | 1.7299 | — | — | — |
| RidgeARClock | 1.3973 | 2.0825 | 2.6968 | −1.2627 |

验证期 MAE 最优为 RidgeARClock，因此校准/测试只评价选定模型与两基准。相较 Persistence，测试 MAE 降低约 38.9%。名义 90% 经验区间校准 168 小时/7 天，半宽 5.5214°C，测试覆盖率 96.4%、平均宽度 11.04°C；测试误差存在时间相关，区间为描述性历史校准，不保证未来长期覆盖。PPT 第16—18页及分析端截图 06—09 展示这些结果与曲线。

## D.3 个人实验总结

本人负责历史存储核验、统计分析、预测实验和结果整理。验收中确认了三个易错边界：第一，SQLite 缺失必须是 NULL 且重复键保留首写，不能用填零或后值覆盖美化数据；第二，相关矩阵必须取同一时间戳三参数同时有效的完整案例，并声明相关性不是因果；第三，滚动单步、固定起点 24h、验证/校准/测试的样本和用途不同，必须分开报告。

真实实验中 RidgeARClock 优于 Persistence，但仍有负偏差，24h 区间宽度也说明预测存在不确定性；因此报告只陈述实际指标和适用范围，不把回顾性测试包装成未来准确率保证。后续现场答辩应展示分析端实际查询、预测与导出，并保留独立空库回放证据。

## D.4 分工与贡献

- 负责 SQLite 入库与内容核验、历史统计、相关性分析、温度预测训练与评价。
- 完成真实数据 24h 与单步实验、区间覆盖率、曲线和步长误差整理，撰写分析端实现说明与个人总结。

---

# 总结与提交说明

四个角色的功能、真实测试、截图和个人总结已合并于本报告。公开仓库用于保存源码、脚本、脱敏验收文档和项目界面截图；真实课程原始数据、运行数据库、账号密码、最终带个人身份信息的 Readme、个人原始材料和正式打包产物仅按课程要求放入私人提交包，不上传公开 GitHub。演示前须在自备环境正式安装 Mosquitto 2.x，复核四 EXE、三端 GUI、认证/ACL、真实数据回放、统计相关性与预测导出，并按课程指定日期与命名规范提交。
