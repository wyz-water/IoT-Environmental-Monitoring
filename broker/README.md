# MQTT Broker

安装 Mosquitto 后，在仓库根目录运行 `mosquitto -c broker/mosquitto.local.conf -v`。

该配置仅监听本机，供初步开发使用。局域网部署时需另行配置监听地址、账号认证及防火墙，并进行跨主机测试。不要公开密码文件，不要将匿名服务暴露到互联网。
