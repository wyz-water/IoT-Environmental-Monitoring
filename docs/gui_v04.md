# v0.4.0 GUI 基础框架

在 develop 分支合并本包；保留原有 CLI。依赖 v0.2/v0.3 公共模块。
在项目根目录激活 .venv，安装 PySide6、PyQtGraph（若 requirements.txt 已包含则无需重复安装）。
分别运行 python -m publisher.gui、python -m subscriber.gui、python -m analysis.gui。
Broker 继续运行。停止旧 CLI 分析端，避免同时写库。
发布端选择 data/sample/mqtt_v03 或 data/raw 目录；先连接订阅端与分析端，再开始回放。
注意：分析 GUI 默认写 runtime/observations.db。为避免合成数据污染正式数据库，正式数据库存在时仅用真实数据测试；样例测试可在独立仓库副本执行。
分析端点击刷新查看统计与最近100条。已有完整数据时重复回放不增加记录数。
订阅端曲线仅保留最近500条到达记录；历史时间按原始无时区时间显示。
发布间隔为固定毫秒数。连接断开时可能丢失消息；没有断点续传。
本包仅为基础框架，尚需本地 GUI 和网络验收。
分工：组长维护 common/gui_v04.py 与部署；B 扩展 publisher/gui.py；C 扩展 subscriber/gui.py；D 扩展 analysis/gui.py（时间筛选、相关性、预测）。
