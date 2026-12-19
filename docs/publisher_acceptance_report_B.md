# 基于 MQTT 的区域环境监测、历史分析与温度预测系统
### 角色B-数据发布端验收与实现报告

|  项目  |                               内容                                |
| :--: | :-------------------------------------------------------------: |
| 课程项目 |                   某区域温度 、湿度 、 气压数据发布订阅及分析处理系统                   |
|  角色  |                        B（发布端 Publisher）                         |
| 源码版本 |                             v1.0.2                              |
| 验收数据 | 原始数据 `data/raw`（24,666 条）+ 合成样例 `data/sample/release_v10`（18 条） |


---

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


