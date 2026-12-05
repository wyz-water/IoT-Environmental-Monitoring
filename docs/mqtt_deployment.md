# v0.3.0 基础通信部署

依赖 v0.2.0 的 common/data_reader.py、protocol_v02.py、storage.py。
使用 Python 3.11 与 Paho MQTT 2.x。所有命令在仓库根目录 CMD 执行。
保持 Broker 运行；停止旧命令行订阅端。三个 Python 终端分别激活 .venv。

## 合成样例验收
终端 2：python -m subscriber.cli
终端 4：python -m analysis.cli --db runtime/smoke_v03.db
等待两端 READY。终端 3：
python -m publisher.cli --data data/sample/mqtt_v03 --limit 0
python -m scripts.verify_storage --db runtime/smoke_v03.db --expect 6

预期每类两条，其中一条缺失。再次发布应显示 DUPLICATE，数据库仍为六条。
使用新数据库进行首次测试；不要删除正式数据库。
停止分析端后可执行独立网络测试：
set MQTT_INTEGRATION=1
python -m unittest discover -s tests -p test_mqtt_integration.py -v
set MQTT_INTEGRATION=

## 真实数据
重新启动分析端：python -m analysis.cli
发布：python -m publisher.cli --limit 30
完整回放：python -m publisher.cli --limit 0 --interval 0.01
检查：python -m scripts.verify_storage
默认每条固定间隔，不模拟原始时间差；0 表示全部记录。
QoS 1 确认仅表示 Broker 确认，不保证分析端已持久化。
本版本使用自动 MQTT ACK、临时会话；断线期间可能丢失消息，
尚不提供端到端可靠交付或断点续传。
跨主机部署需另行配置监听地址、认证、防火墙；不公开暴露端口。
原始数据、数据库、凭据、虚拟环境不得提交公开仓库。
