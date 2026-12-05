# v0.4.1 增量更新说明

## 更新范围
- 统一 Subscriber 压力指标卡片及曲线纵轴为 hPa。
- 对历史 GUI 曾以约 1.0 表示的 kPa 压力值，仅在显示层转换为 hPa；发布消息及数据库原始值不做修改。
- 改善 MQTT 连接失败、断开时的按钮状态。
- 改善 Publisher 暂停、恢复、停止及任务结束后的按钮状态。
- 保留 v0.4.0 的三个客户端入口及数据库查询结构。

## 安装
1. 关闭三个 GUI 窗口。
2. 在项目根目录备份 `common/gui_v04.py`、`publisher/gui.py`、`subscriber/gui.py`、`analysis/gui.py`。
3. 将本更新包中的同名文件覆盖到项目目录。
4. 保持 `.venv` 已激活，运行三个入口进行回归测试：
   - `python -m subscriber.gui`
   - `python -m publisher.gui`
   - `python -m analysis.gui`

## 压力单位说明
课程数据集和已验收数据库的气压统计量约为 986–1038 hPa。显示层转换函数仅对绝对值小于 10 的正压力值按 kPa 转换为 hPa；其余值原样显示。发布协议和数据库内容不被改写。请用实际数据确认曲线纵轴约为 986–1038 hPa。

## 回归验收
- Subscriber：压力卡片和曲线纵轴均为 hPa，数值量级与约 1000 hPa 一致。
- Publisher：连接、加载、开始、暂停、恢复、停止均可用。
- Analysis：历史记录总量及缺失值统计不变。
- 数据库检查：`python -m scripts.verify_storage --expect 24666`

## 注意
本更新包基于 v0.4.0 增量文件制作。由于无法直接访问用户电脑上的完整工作树，本次未在用户的 Windows 环境执行 GUI 实机测试；安装后需完成上述回归验收再提交 Git。
