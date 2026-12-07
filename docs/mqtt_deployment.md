# MQTT 命令行部署与测试

本文件保留 v0.3 开始使用的 CLI 路径，当前 GUI/EXE 操作见 [发布手册](release_v10.md)。
使用 Python 3.11、Paho MQTT 2.x、Mosquitto 2.x；所有 CMD 命令在仓库根目录、
已激活虚拟环境的独立终端运行。业务主题和载荷见 [现行接口](interface_v02.md)。

## 合成样例回放

使用独立测试 Broker 或确保没有正式分析端连接回环 Broker。
默认本机 `127.0.0.1:1883`，在不同终端依次启动：

```cmd
mosquitto -c broker/mosquitto.local.conf -v
```

```cmd
python -m subscriber.cli
```

```cmd
python -m analysis.cli --db runtime/smoke_v03.db
```

首次使用不存在的测试数据库路径；若已存在，改用新路径并同步下方核验参数。
两个读者均出现 READY 后，再执行：

```cmd
python -m publisher.cli --data data/sample/mqtt_v03 --limit 0
```

回放完成后关闭测试分析端并核验：

```cmd
python -m scripts.verify_lan_replay_v09 --db runtime/smoke_v03.db --data data/sample/mqtt_v03
```

预期六条记录、三条缺失、逐条值及质量标记一致。重复回放不增加唯一记录数。

## 可选在线集成测试

默认离线 unittest 会跳过此用例。测试使用固定 1883 回环端口并向真实业务主题
发送合成记录，因此应确保只有测试客户端连接该 Broker，不让正式分析库订阅。
不要误将该测试视作局域网认证验收。

```cmd
set MQTT_INTEGRATION=1
python -m unittest discover -s tests -p test_mqtt_integration.py -v
set MQTT_INTEGRATION=
```

## 课程数据与限制

授权数据放入 `data/raw`。独立测试数据库可用 `analysis.cli --db` 指定；
发布 `--limit 0` 表示全部记录，`--interval` 单位为秒，例如：

```cmd
python -m publisher.cli --data data/raw --limit 0 --interval 0.1
```

使用独立空库按实际路径执行 `scripts.verify_lan_replay_v09`。
QoS 1 PUBACK 不是 SQLite 持久化确认；默认临时会话不保证断线期间补齐，
没有断点续传。CLI 认证参数 `--username` 及本地 `MQTT_PASSWORD` 环境变量仅在
可信测试环境使用，勿提交密码或写入共享脚本。
跨主机认证按 [局域网部署指南](lan_deployment_v09.md) 操作。
