# v0.9：监测界面细节修订与局域网认证部署

> 现行认证部署参考。工具已合入源码基线，离线模拟测试已通过；2026-12-19 在单机隔离环境使用 Mosquitto 2.1.4 完成真实认证及 ACL 正反向实测，物理跨主机、防火墙与完整跨主机回放仍待验收。适用于当前已集成的 v1.0.2 源码，无需创建历史开发分支。

## 1. 版本范围与部署原则

以 v0.8.0 本机验收版为基线，修订订阅端的绘图区域高度、重复工具栏和日期显示。
日志可展开/收起，小屏幕下图表允许纵向滚动；单图仍支持滚轮缩放、拖动平移、
悬停读数、双击复位，另提供全图复位按钮。

局域网部署采用额外的 Mosquitto 2.x 测试实例，默认 TCP 1884，绑定指定的 RFC1918
IPv4 地址，仅允许三个测试角色认证。原 127.0.0.1:1883 实例及配置不受影响。
角色 `publisher` 仅写入三项业务主题，`subscriber` 和 `analysis` 仅订阅读取业务主题。
三个角色也具有测试命名空间的相应权限，仅用于合成消息探测。
`password_file` 和 `acl_file` 使用 Mosquitto 2.x 的传统文件配置接口。

**安全边界：** MQTT 3.1.1 在当前 GUI 中未启用 TLS，用户名、密码和观测内容
可能被同一网络中的第三方截获。仅使用可信、隔离的课程测试局域网和独立临时密码；
不得使用个人常用密码，不得在公网开放端口，不做路由器端口映射。
校园网若隔离终端，应使用合规的同组测试网络，不能绕过管理策略。
防火墙仅允许 Private 网络的 LocalSubnet 入站，测试结束后删除该专用规则。
正式生产部署需要另行实现 TLS、权限与证书管理。本次不宣称已达到生产安全要求。

配置及密码散列、测试数据库、结果全部位于本地 `runtime/`，不得进入公开仓库。
局域网工具不修改已有回环 Broker 配置、原始数据或正式数据库。

## 2. 推荐拓扑

| 设备 | 运行角色 | 连接地址 |
|---|---|---|
| 梁皓诚（组长） | Mosquitto Broker | 本机局域网 IPv4:1884 |
| 何轩越 | 数据发布中心 | 梁皓诚主机的局域网 IPv4:1884 |
| 李佳桐 | 实时监测中心 | 梁皓诚主机的局域网 IPv4:1884 |
| 王耀增 | 历史分析中心 | 梁皓诚主机的局域网 IPv4:1884 |

四台主机不是必须条件。先两台主机验证：A 运行 Broker 与发布端；B 运行实时
监测端与分析端。随后有条件时再扩展为四台。四个逻辑角色始终独立运行。

## 3. 源码与环境准备（所有客户端主机）

Windows CMD，仓库根目录，激活此前正常使用的 `.venv`。
使用已包含本工具的源码，关闭旧 GUI。已有可用虚拟环境不必重建；如需更新，先确认 Git 工作区与成员协作状态。

```cmd
git check-ignore runtime/lan_v09/passwords
python -m unittest discover -s tests -p test_lan_v09.py -v
python -m unittest discover -s tests -p test_gui_v08_core.py -v
python -m unittest discover -s tests -p test_analysis_v07.py -v
python -X faulthandler -u -m scripts.smoke_gui_v08
```

第一条应输出该密码文件路径；如未输出，先确认 `/runtime/` 在 `.gitignore` 中。
GUI 测试使用合成数据，无需 Broker，正式数据库不受影响。

## 4. Broker 主机 A：生成独立配置

在 CMD 执行 `ipconfig`，查找当前实际使用的 Wi-Fi 或以太网 IPv4。
以下 `192.168.1.10` 为**示例，必须替换成梁皓诚主机的实际地址**。
不要使用 127.0.0.1、0.0.0.0、VPN 地址或虚拟机网卡地址。

```cmd
python -m scripts.lan_v09 setup --bind 192.168.1.10
```

如 Mosquitto 未找到，补充真实安装目录（示例）：

```cmd
python -m scripts.lan_v09 setup --bind 192.168.1.10 --mosquitto-dir "C:\Program Files\mosquitto"
```

工具调用 `mosquitto_passwd` 的交互输入，依次设置 publisher、subscriber、analysis
三个独立密码，不通过命令行参数传递密码。记住测试密码，不写进 README。
已有 `runtime/lan_v09/` 时脚本拒绝覆盖。若 IP 变动，停止测试 Broker 后将其整个
目录改名归档至 runtime 下，再使用实际新 IP 重新生成（原密码散列不公开）。
生成的密码文件、ACL 和配置必须保留在一起。
维护审查发现 setup 仍有一次暂存目录 rename；Windows 上可能出现迁移失败，目前没有复现证据。
2026-12-19 在当前 Windows 主机以本机虚拟网卡地址和 Mosquitto 2.1.4 实测时，
`setup` 完整生成密码散列、ACL 与配置并成功完成目录迁移；该结果不等同于所有
Windows 文件系统或物理跨主机部署均已验收。
若失败，保存脱敏错误日志并检查目标目录和文件占用；不关闭安全软件或覆盖既有密码。
本次维护未改变认证配置生成机制。配置文件的相对路径依赖启动工作目录，
请使用下方 `start` 命令启动，不要从其他目录直接执行 mosquitto 配置。

## 5. 防火墙与启动（A）

只在可信的 Private 网络上配置防火墙。若为受管校园网络，请遵守管理员要求。
以下示例使用管理员 PowerShell，仅允许本机指定局域网 IP、TCP 1884、
Private 配置文件及本地子网。把实际 IP 填入：

```powershell
New-NetFirewallRule -DisplayName "IoT Course MQTT 1884" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 1884 -LocalAddress 192.168.1.10 -RemoteAddress LocalSubnet -Profile Private
```

普通 CMD（仓库根目录）启动：

```cmd
python -m scripts.lan_v09 start
```

默认仅输出配置中的连接、认证和警告级日志，适合正常回放与验收；不会逐条打印
全部 PUBLISH/PUBACK。确需排查订阅、授权或转发细节时，临时使用包级追踪：

```cmd
python -m scripts.lan_v09 start --verbose --mosquitto-dir "C:\Program Files\mosquitto"
```

`--verbose` 会为每条 MQTT 报文写日志，完整课程数据回放时输出量很大，仅建议用于
少量合成消息的短时诊断。

如果 setup 时指定了安装目录，start 同样指定：

```cmd
python -m scripts.lan_v09 start --mosquitto-dir "C:\Program Files\mosquitto"
```

正常应显示监听地址和端口。如果端口冲突，使用其他测试端口重新生成配置，
同时调整防火墙、客户端和探测命令。不要强行结束陌生进程或关闭防火墙。
原有 1883 服务可保留，但本次测试必须明确使用 1884。

## 6. 客户端 B：先探测认证与真实 MQTT 消息

两台设备加入同一可信局域网。何轩越所在客户端的仓库根目录 CMD（已激活 `.venv`）执行：

```cmd
python -m scripts.lan_probe_v09 --host 192.168.1.10
```

该命令要求三个测试密码，检查 TCP、匿名和错误密码拒绝、三个正确账户认证、
订阅确认、QoS 1 发布确认以及两个读者收到同一随机合成消息。探测使用
`iot/diagnostics/v09/<random>`，不会进入现有业务客户端的 `iot/environment/#`。
成功输出 `LAN_PROBE_OK`，失败非零退出。它不检验所有 ACL 的负向写入限制：
MQTT 3.1.1 的 PUBACK 不能单独证明消息已被授权转发。
Mosquitto 2.1.4 实测还表明，未授权订阅在 SUBACK 中仍可能返回授予的 QoS，
越权发布也可能先得到传输层回执；授权是否生效必须以 Broker 是否实际投递、
ACL 是否丢弃消息为准，不能把 SUBACK 或客户端 PUBACK 单独当作授权证据。
如无连接，可在客户端 PowerShell 执行：

```powershell
Test-NetConnection 192.168.1.10 -Port 1884
```

检查 A 是否实际监听、地址是否正确、Private 防火墙规则以及网络终端隔离。
不要关闭系统防火墙或使用公网地址测试。

## 7. 两台设备 GUI 真实回放

A（或另一发布主机）打开发布端：

```cmd
python -m publisher.gui
```

B 打开实时监测端：

```cmd
python -m subscriber.gui
```

B 另开一个已激活虚拟环境的 CMD，启动全新隔离数据库的分析端：

```cmd
python -m scripts.run_analysis_isolated_v09 --name lan01
```

该工具拒绝复用已存在的测试目录，分析端应首先显示 0 条。不会修改原来的
`runtime/observations.db`。三端 Broker 输入均为梁皓诚主机的实际 IP、端口 1884，
用户名分别是 publisher、subscriber、analysis，并填对应密码。
先连接两个读者，确认订阅就绪，再连接发布者。发布者选择其本机课程授权数据目录
（`data/raw`）。首次测试可选择较保守的回放间隔，例如 100 ms，再根据实际接收和写入状态调整；不要以预设间隔保证吞吐量。
完整回放后，在分析端点击查询/刷新。预期三端记录数均为 24,666，
有效记录 24,617，缺失 49。订阅端缓存只保留最近部分观测，不是完整数据库。

**独立内容核验**：回放结束、分析端刷新并关闭后，在 B 项目根目录执行：

```cmd
python -m scripts.verify_lan_replay_v09 --db runtime\lan_tests\lan01\runtime\observations.db --data data\raw
```

B 需要有课程授权的同一份原始数据文件才能逐条核对。该脚本只读查询，
检查 SQLite 完整性、每个 `(metric, observed_at)` 键以及 `value` 和 `quality_flag`。
预期 `expected=stored=24666`、`missing_keys=unexpected_keys=mismatched_value_or_quality=duplicate_keys=0`、
`integrity_ok=True`，最终 `REPLAY_EXACT_OK`。仅有 PUBACK 或记录数相等不足以替代此核验。

## 8. 重连、去重和退出

完整回放结束后，可在测试实例断开一端再重连，或停止再重新启动 1884 Broker，
观察两个订阅端是否重新进入订阅就绪。重新回放课程数据后隔离库仍应匹配原数据。
QoS 1 和现有 clean-session 配置不能保证断线期间的观测自动补齐，不能将
重连成功等同于离线消息恢复。断线测试应与完整回放验收分开。
三个客户端关闭后分别在其 CMD 检查 `echo %ERRORLEVEL%`。
测试完成后 Ctrl+C 停止 1884 Broker；在管理员 PowerShell 删除专用规则：

```powershell
Remove-NetFirewallRule -DisplayName "IoT Course MQTT 1884"
```

## 9. 证据与 Git

建议保存本地报告：不同主机及角色（公开材料不要放真实账号密码或 IP）、
GUI 截图、探测结果、逐条核验结果、正常退出与重连结果。
v0.9 历史阶段42项离线测试已通过；当前回归与精简结果见 [维护记录](maintenance.md)。
2026-12-19 梁皓诚负责范围的本机实测已验证真实认证、三主题转发、错误角色写入丢弃、
publisher 读取隔离、`$SYS` 不泄漏及有界真实数据入库，脱敏摘要位于本地被忽略的
`runtime/a_broker_acceptance/evidence/`。该环境使用本机虚拟网卡地址，不构成
两台物理主机、Private 防火墙规则或完整课程数据 GUI 回放的验收证据。

参考：
- Eclipse Mosquitto, `mosquitto.conf(5)`:
  https://mosquitto.org/man/mosquitto-conf-5.html
- Eclipse Mosquitto, `mosquitto_passwd(1)`:
  https://mosquitto.org/man/mosquitto_passwd-1.html
