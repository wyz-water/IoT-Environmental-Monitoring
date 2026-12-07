# MQTT Broker

Broker 由 Eclipse Mosquitto 2.x 提供，需在代理主机独立安装。

## 本机演示

```cmd
mosquitto -c broker/mosquitto.local.conf -v
```

默认仅监听 `127.0.0.1:1883`，匿名访问仅用于本机测试。
启动器也可创建独立回环实例，配置和日志位于工作目录 `runtime/broker_v10/`。
若已有服务占用端口，不重复启动；启动器不会接管外部服务。

## 认证局域网

使用 [v0.9 部署指南](../docs/lan_deployment_v09.md) 的 `scripts.lan_v09` 工具，
绑定实际 RFC1918 IPv4、默认 TCP 1884、独立 publisher/subscriber/analysis 账号和 ACL。
生成配置及密码散列保存在 `runtime/lan_v09/`；不提交 Git。
客户端未启用 TLS，不开放公网，不关闭防火墙。
跨主机及真实认证验收尚待完成。
